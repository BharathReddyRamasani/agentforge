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
            for journey in payload["journeys"]:
                credentials = {"email": secrets.token_hex(8) + "@example.org", "password": secrets.token_hex(12)}
                httpx.post(url + "/api/auth/register", json={**credentials, "name": "Journey tester"}).raise_for_status()
                login = httpx.post(url + "/api/auth/login", json=credentials)
                login.raise_for_status()
                page = browser.new_page()
                page.set_default_timeout(3500)
                if journey.get("session", "authenticated") == "authenticated":
                    page.add_init_script("localStorage.setItem('app_token'," + json.dumps(login.json()["access_token"]) + ")")
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                writes = []
                page.on("response", lambda response: writes.append(response.status)
                        if response.url.startswith(url + "/api/") and response.request.method in
                        {"POST", "PUT", "PATCH", "DELETE"} and response.ok else None)
                browser_checks["exercise"](page, journey)
                if journey.get("persists_record"):
                    if not writes:
                        raise ValueError(f"{journey['name']}: no successful application API write")
                    session_token = page.evaluate("localStorage.getItem('app_token')")
                    page.close()
                    # A fresh browser context clears client-side state. Keep only identity.
                    page = browser.new_page()
                    page.set_default_timeout(3500)
                    if session_token:
                        page.add_init_script("localStorage.setItem('app_token'," + json.dumps(session_token) + ")")
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(url)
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
