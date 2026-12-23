"""Opt-in integration test with the real browser bridge, Docker and a disposable app."""
import os
import socket
import threading
import time

import pytest


@pytest.mark.skipif(not os.getenv("AF_BROWSER_TEST"), reason="requires local Chrome and Docker")
def test_preview_continuity(client, project, user_headers):
    import uvicorn
    from playwright.sync_api import sync_playwright, expect
    from app.main import app
    from app.core.database import SessionLocal
    from app.models.project import Project, ProjectStatus
    from app.services import workspace
    from app.services.codegen.react_app import generate_frontend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.backend_app import generate_backend_files
    from app.tools.frontend_build import build_frontend
    from app.services.application_preview import ACTIVE

    pid = project["id"]
    with SessionLocal.begin() as db:
        db.get(Project, pid).status = ProjectStatus.COMPLETED
    entities = [dict(name="Note", table="notes", fields=[dict(name="title", type="string")])]
    root = workspace.application_dir(pid)
    for generator in (generate_database_files, generate_backend_files, generate_frontend_files):
        for name, source in generator(entities, "Studio").items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf8")
    from app.core.config import settings
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "sandbox_timeout", 420)
        build = build_frontend(root)
    assert build.ok, build.output

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    base = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(.05)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            context = browser.new_context()
            path = f"{base}/api/projects/{pid}/application/preview/"
            def open_preview(page, url):
                page.on("pageerror", lambda error: print(str(error)[:220]))
                page.goto(url)
                expect(page.get_by_role("status")).to_contain_text("Live sandbox", timeout=55000)
                assert "token=" not in page.url
                return page.frame_locator("iframe")
            p = context.new_page()
            app_frame = open_preview(p, path + "?token=" + user_headers["Authorization"].split()[1])
            app_frame.get_by_role("link", name="Register").click(timeout=12000)
            for i, text in enumerate(["Demo", "demo@example.org", "sample-password"]):
                app_frame.locator("form input").nth(i).fill(text)
            app_frame.locator("form button").last.click()
            expect(app_frame.locator("aside")).to_be_visible(timeout=15000)
            body = app_frame.locator("body")
            assert body.evaluate("""async () => (await fetch('/api/notes', {method:'POST',
                headers:{'Content-Type':'application/json',Authorization:'Bearer '+localStorage.getItem('app_token')},
                body:JSON.stringify({title:'persistent sample'})})).ok""")
            q = context.new_page()
            second = open_preview(q, path)
            expect(second.locator("aside")).to_be_visible(timeout=12000)
            assert len(ACTIVE) == 1
            q.evaluate("socket.close()")
            expect(q.get_by_role("status")).to_contain_text("Reconnecting", timeout=5000)
            expect(q.get_by_role("status")).to_contain_text("Live sandbox", timeout=15000)
            expect(second.locator("aside")).to_be_visible()
            p.close()
            q.close()
            r = context.new_page()
            restored = open_preview(r, path)
            expect(restored.locator("aside")).to_be_visible(timeout=12000)
            restored.get_by_test_id("af-entity-note").click()
            expect(restored.get_by_test_id("af-rows")).to_contain_text("persistent sample")
            r.reload()
            expect(r.frame_locator("iframe").locator("aside")).to_be_visible(timeout=15000)
            expired = r.frame_locator("iframe")
            expired.locator("body").evaluate("() => localStorage.setItem('app_token', 'expired')")
            expired.get_by_test_id("af-entity-note").click()
            expect(expired.get_by_role("link", name="Register")).to_be_visible(timeout=12000)
            assert not expired.locator("body").evaluate("() => localStorage.getItem('app_token')")
            expect(r.get_by_role("status")).to_contain_text("Live sandbox")
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=25)
        sock.close()


def test_session_reuse_is_scoped_to_owner_build_and_login(tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from fastapi import WebSocketDisconnect
    from app.services import application_preview as preview

    index = tmp_path / "frontend/dist/index.html"
    index.parent.mkdir(parents=True)
    index.write_text("fixture")
    monkeypatch.setattr(preview, "ACTIVE", {})
    monkeypatch.setattr(preview, "GRACE", 0.05)

    async def start(runtime, root):
        runtime.proc = SimpleNamespace(returncode=0)
        runtime.started = True

    class Socket:
        async def accept(self):
            pass

        async def receive_text(self):
            raise WebSocketDisconnect()

        async def send_json(self, data):
            self.name = data["runtime"]

        async def close(self, code):
            self.code = code

    monkeypatch.setattr(preview.Runtime, "start", start)

    async def scenario():
        async def connect(owner, login, valid=True):
            async def authorize():
                return valid
            sock = Socket()
            await preview.session(sock, tmp_path, owner, login, authorize)
            return sock

        first = await connect(1, "session-a")
        assert first.name == (await connect(1, "session-a")).name
        assert first.name != (await connect(2, "session-a")).name
        assert first.name != (await connect(1, "session-b")).name
        denied = await connect(1, "session-a", False)
        assert denied.code == 4401 and not hasattr(denied, "name")
        os.utime(index, (1000, 1000))
        assert first.name != (await connect(1, "session-a")).name
        await asyncio.sleep(.12)
        assert not preview.ACTIVE
    asyncio.run(scenario())
