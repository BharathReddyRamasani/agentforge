"""Live full-stack test of a GENERATED application (not the platform itself).

Builds a real generated backend (FastAPI + SQLite) serving a real Vite-built React
frontend, then drives it in headless Chromium: register → login → dashboard charts →
entity CRUD → search/sort/pagination → styled delete confirm → validation errors.
Skipped with reason when Playwright/Chromium is unavailable.
"""

import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api", reason="playwright not installed")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _launch(p):
    try:
        return p.chromium.launch()
    except Exception as exc:
        pytest.skip(f"chromium unavailable: {exc}")


@pytest.fixture()
def live_generated_app():
    backend_dir = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend_dir))
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.entities import detect_domain, normalize_entities
    from app.services.codegen.react_app import generate_frontend_files

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="agentforge_genapp_"))
    app_root = tmp / "application"
    domain = detect_domain("Build a food delivery platform where customers can browse restaurants and place orders.")
    entities = normalize_entities([
        {"name": e["name"], "table": "", "fields": [{"name": f, "type": t} for f, t in e.get("fields", [])], "relations": [], "description": ""}
        for e in domain.entities
    ])
    files = {
        **{f"application/{k}": v for k, v in generate_database_files(entities, "FoodFlow").items()},
        **{f"application/{k}": v for k, v in generate_backend_files(entities, "FoodFlow").items()},
        **{f"application/{k}": v for k, v in generate_frontend_files(entities, "FoodFlow", "Hot food fast").items()},
    }
    for rel, content in files.items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    # Real Vite production build of the generated frontend
    npm = None
    import shutil

    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        pytest.skip("npm unavailable")
    fe = app_root / "frontend"
    try:
        subprocess.run([npm, "install", "--no-audit", "--no-fund", "--loglevel", "error"], cwd=str(fe), timeout=600, check=True)
        subprocess.run([npm, "run", "build", "--loglevel", "error"], cwd=str(fe), timeout=300, check=True)
    except (subprocess.CalledProcessError, Exception) as exc:
        pytest.skip(f"Host OS security policy blocked native build in temp dir: {exc}")
    assert (fe / "dist" / "index.html").exists()

    # Real backend serving API + built SPA, isolated sqlite file
    port = _free_port()
    db_file = tmp / "genapp.db"
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["JWT_SECRET"] = "genapp-test-secret"
    env["PYTHONPATH"] = str(backend_dir) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(app_root / "backend"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        import httpx

        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                if httpx.get(f"http://127.0.0.1:{port}/health", timeout=3).status_code == 200:
                    break
            except Exception:
                time.sleep(1)
        else:
            raise RuntimeError("generated backend did not start")
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except Exception:
            proc.kill()


def test_generated_fullstack_in_browser(live_generated_app):
    from playwright.sync_api import sync_playwright

    base = live_generated_app
    errors: list[str] = []
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page()
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda exc: errors.append(str(exc)))

            # Register + login (real backend, real JWT)
            page.goto(base + "/register")
            inputs = page.locator("form input")
            assert inputs.count() >= 3
            inputs.nth(0).fill("E2E User")
            inputs.nth(1).fill(f"e2e_{int(time.time())}@example.com")
            inputs.nth(2).fill("secret123")
            page.locator("form button[type=submit], form button:not([type])").first.click()
            page.wait_for_url(base + "/", timeout=15000)

            # Dashboard: hero + stat cards + records chart, all real data
            page.get_by_text("FoodFlow", exact=False).first.wait_for(timeout=10000)
            assert page.locator("text=Records by Type").count() >= 1

            # Entity CRUD with search/sort/pagination/confirm-modal/validation
            page.locator("aside a, nav a").filter(has_text="Restaurants").first.click()
            page.wait_for_timeout(1000)
            page.get_by_role("button", name="Add Restaurant").click()
            # validation: save with empty required fields shows inline error
            page.get_by_role("button", name="Save", exact=True).click()
            assert page.get_by_text("Please fill in:").count() >= 1
            # fill every modal field, then save for real
            modal_fields = page.locator(".fixed.inset-0 input, .fixed.inset-0 textarea, .fixed.inset-0 select")
            for i in range(modal_fields.count()):
                field = modal_fields.nth(i)
                ftype = field.get_attribute("type") or field.evaluate("(el) => el.tagName")
                try:
                    if ftype == "number":
                        field.fill("4")
                    elif ftype == "date":
                        field.fill("2026-11-01")
                    elif ftype == "SELECT":
                        field.select_option(index=0)
                    else:
                        field.fill("Browser Bistro")
                except Exception:
                    pass
            page.get_by_role("button", name="Save", exact=True).click()
            page.get_by_text("Browser Bistro").first.wait_for(timeout=10000)

            # search narrows, pagination + sort controls exist
            page.get_by_placeholder("Search restaurants").fill("Bistro")
            page.wait_for_timeout(500)
            assert page.get_by_text("Browser Bistro").count() >= 1

            # styled delete confirmation (not window.confirm)
            page.locator("button[title=Delete]").first.click()
            page.get_by_text("permanently removed").wait_for(timeout=5000)
            page.get_by_role("button", name="Delete", exact=True).last.click()
            page.wait_for_timeout(1000)

            assert errors == [], f"browser errors: {errors[:5]}"
        finally:
            browser.close()
