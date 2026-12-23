"""Compile or test only the source transferred into this disposable container."""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

root = Path("/tmp/app")
root.mkdir()
payload = json.load(sys.stdin)
for name, content in payload["files"].items():
    target = (root / name).resolve()
    if root not in target.parents:
        raise ValueError("Invalid source filename")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

os.chdir(root)
if sys.argv[1] == "tests":
    os.environ["JWT_SECRET"] = os.urandom(32).hex()
    sys.exit(subprocess.call([sys.executable, "-B", "-m", "pytest", "tests", "-q",
                              "-p", "no:cacheprovider", "--tb=short"]))

if sys.argv[1] == "application_journeys":
    import runpy
    import secrets
    import time
    import httpx
    from playwright.sync_api import sync_playwright

    browser_checks = runpy.run_path("/opt/agentforge/browser_check.py")
    dist = root / "frontend" / "dist"
    for name, data in payload["assets"].items():
        target = (dist / name).resolve()
        if dist not in target.parents:
            raise ValueError("Invalid compiled asset")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(data, validate=True))
    url = "http://127.0.0.1:8100"
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", "8100"],
                              cwd=root / "backend", env=dict(os.environ, JWT_SECRET=secrets.token_hex(32)),
                              stdout=sys.stderr)
    try:
        for attempt in range(80):
            if server.poll() is not None:
                raise RuntimeError("Generated API exited at startup")
            try:
                if httpx.get(url + "/health").is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError("Generated API did not become ready")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            def open_page(journey, token, errors):
                import re
                path = journey.get("start_path", "/")
                if not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]*", path) or len(path) > 160:
                    raise ValueError("Invalid journey entry path")
                page = browser.new_page()
                page.set_default_timeout(10000)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("response", lambda r: errors.append("Unauthorized application API request")
                        if r.status == 401 and r.url.startswith(url + "/api/")
                        and not r.url.startswith(url + "/api/auth/") else None)
                if token:
                    # Seed once, without signing the user back in after logout.
                    page.goto(url + "/health")
                    page.evaluate("(token) => localStorage.setItem('app_token', token)", token)
                page.goto(url + path)
                return page

            # Exercise the shipped UI without injected credentials, including
            # the preview's memory router. Use the same compiled files and API.
            def check_accounts(preview):
                page = browser.new_page()
                page.set_default_timeout(6500)
                try:
                    if preview:
                        page.add_init_script("window.__AGENTFORGE_PREVIEW__ = true")
                    page.goto(url + ("/login" if not preview else "/"))
                    if preview and any(j.get("session") == "anonymous" and j.get("start_path", "/") == "/"
                                       for j in payload["journeys"]):
                        # Public landing pages need not render a login link.
                        page.evaluate("localStorage.setItem('app_token', 'expired')")
                        page.reload()
                    page.locator('a[href="/register"]').click()
                    page.get_by_label("Name", exact=True).fill("Account check")
                    email, password = secrets.token_hex(10) + "@example.org", secrets.token_hex(12)
                    page.get_by_label("Email", exact=True).fill(email)
                    page.locator('input[type="password"]').fill(password)
                    with page.expect_response(url + "/api/auth/register") as signup:
                        page.get_by_role("button", name="Create Account", exact=True).click()
                    if signup.value.status != 201:
                        raise ValueError("Account creation must return 201")
                    page.wait_for_function("!!localStorage.getItem('app_token')")
                    token = page.evaluate("localStorage.getItem('app_token')")
                    if httpx.get(url + "/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code != 200:
                        raise ValueError("Signup did not establish a valid session")
                    page.evaluate("localStorage.setItem('app_token', 'invalid-session')")
                    page.reload()
                    page.wait_for_function("!localStorage.getItem('app_token')")
                    page.locator('a[href="/register"]').wait_for()
                    if not preview:
                        page.wait_for_url(url + "/login")
                    page.get_by_label("Email", exact=True).fill(email)
                    page.locator('input[type="password"]').fill(password)
                    with page.expect_response(url + "/api/auth/login") as login_response:
                        page.get_by_role("button", name="Login", exact=True).click()
                    if login_response.value.status != 200:
                        raise ValueError("Account login failed after session expiry")
                    page.wait_for_function("!!localStorage.getItem('app_token')")
                    if not preview:
                        page.wait_for_url(url + "/")
                except Exception as exc:
                    raise ValueError(f"Account signup/session recovery failed (preview={preview}). "
                                     "Restore Login, Register, AuthContext and apiFetch. " + str(exc)[:240]) from None
                finally:
                    page.close()

            check_accounts(False)
            check_accounts(True)
            public = {j.get("start_path", "/") for j in payload["journeys"] if j.get("session") == "anonymous"}
            protected = {j.get("start_path", "/") for j in payload["journeys"] if j.get("session") != "anonymous"}
            for path in sorted((protected | {"/profile"}) - public - {"/login", "/register"}):
                page = open_page({"start_path": path}, None, [])
                page.wait_for_url(url + "/login")
                page.close()
            print("Account and session checks passed", flush=True)
            for journey in payload["journeys"]:
                session = journey.get("session", "authenticated")
                if session not in ("authenticated", "anonymous"):
                    raise ValueError("Unknown session")
                token = None
                if session == "authenticated":
                    credentials = {"email": secrets.token_hex(8) + "@example.org", "password": secrets.token_hex(12)}
                    httpx.post(url + "/api/auth/register", json={**credentials, "name": "Journey tester"}).raise_for_status()
                    login = httpx.post(url + "/api/auth/login", json=credentials)
                    login.raise_for_status()
                    token = login.json()["access_token"]
                errors = []
                page = open_page(journey, token, errors)
                writes = []
                page.on("response", lambda response: writes.append(response.status)
                        if response.url.startswith(url + "/api/") and not response.url.startswith(url + "/api/auth/") and response.request.method in
                        {"POST", "PUT", "PATCH", "DELETE"} and response.ok else None)
                try:
                    browser_checks["exercise"](page, journey)
                except ValueError as exc:
                    from urllib.parse import urlsplit
                    raise ValueError(f"session={session} entry={journey.get('start_path', '/')} "
                                     f"actual={urlsplit(page.url).path[:120]} {exc}") from None
                if journey.get("persists_record"):
                    if not writes:
                        raise ValueError(f"{journey['name']}: no successful application API write")
                    session_token = page.evaluate("localStorage.getItem('app_token')")
                    page.close()
                    # A fresh browser context clears client-side state. Keep only identity.
                    page = open_page(journey, session_token, errors)
                    browser_checks["run_steps"](page, journey["after_reload"])
                if errors:
                    raise ValueError("Application browser errors: " + str(errors[:3])[:400])
                page.close()
            browser.close()
        print("Verified approved application journeys:", ", ".join(j["name"] for j in payload["journeys"]))
    finally:
        server.terminate()
        server.wait(timeout=10)
    sys.exit(0)

frontend = root / "frontend"
(frontend / "node_modules").symlink_to("/opt/toolchain/node_modules", target_is_directory=True)
for tool, args in [("tsc", ["--noEmit"]), ("vite", ["build"])]:
    subprocess.run([f"/opt/toolchain/node_modules/.bin/{tool}", *args],
                   cwd=frontend, stdout=sys.stderr, check=True)
dist = frontend / "dist"
files = {file.relative_to(dist).as_posix(): base64.b64encode(file.read_bytes()).decode()
         for file in dist.rglob("*") if file.is_file() and not file.is_symlink()}
if "index.html" not in files:
    raise ValueError("Missing application entry point")
print(json.dumps(files))
