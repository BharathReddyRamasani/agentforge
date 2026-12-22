"""Cancellation tests use only disposable leases, local transport doubles and isolated fixtures."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import time

import httpx
import pytest

from app.agents.llm import http
from app.agents.llm.base import BaseLLMProvider
from app.core.database import SessionLocal
from app.models.execution import AgentTask
from app.models.project import WorkflowJob, WorkflowState
from app.workers.jobs import dispatch
from tests.conftest import auth_headers_for


def pending(client, headers, monkeypatch):
    from app.api import projects
    from types import SimpleNamespace
    monkeypatch.setattr(projects, "get_job_queue", lambda: SimpleNamespace(enqueue=lambda job: None))
    project = client.post("/api/projects", headers=headers, json={
        "name": "Cancellation test", "description": "Generate a collaborative drawing board with live chat."
    }).json()
    url = f"/api/projects/{project['id']}"
    assert client.post(url + "/requirements/analyze", headers=headers).status_code == 202
    lease = client.get(url + "/workflow", headers=headers).json()["active_job"]
    return url, lease


@pytest.mark.parametrize("status", ["pending", "waiting"])
def test_queue_stops_without_worker(client, user_headers, monkeypatch, status):
    url, lease = pending(client, user_headers, monkeypatch)
    with SessionLocal.begin() as db:
        job = db.get(WorkflowJob, lease)
        job.status = status
        if status == "waiting":
            job.params = {"provider_wait": {"until": time.time() + 3600}}
    cancel = url + "/cancel?lease_id=" + lease
    assert client.post(cancel, headers=auth_headers_for(client, "other@example.org")).status_code == 403
    assert client.post(cancel + "-old", headers=user_headers).status_code == 409
    assert client.post(cancel, headers=user_headers).json()["status"] == "cancelled"
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "CANCELLED"
    assert not state["active_job"] and not state["provider_wait"] and not state["cancel_requested"]
    dispatch(lease)
    assert client.post(url + "/requirements/analyze", headers=user_headers).status_code == 202
    assert client.post(cancel, headers=user_headers).status_code == 409
    with SessionLocal() as db:
        assert db.get(WorkflowJob, lease).status == "cancelled"
        assert db.query(WorkflowState).one().cancel_requested is False


def test_api_cancels_during_slow_http(client, user_headers, monkeypatch):
    from app.agents import base
    url, lease = pending(client, user_headers, monkeypatch)
    started, closed = Event(), Event()
    calls = []

    async def slow(*args, **kwargs):
        calls.append(1)
        started.set()
        try:
            await asyncio.sleep(12)
        finally:
            closed.set()

    class Provider(BaseLLMProvider):
        name = "fixture"

        def complete(self, system, user, **kwargs):
            return http.post_json("https://example.invalid", headers={}, payload={},
                                  provider="fixture", model="demo", timeout=30, max_retries=2)

    monkeypatch.setattr(httpx.AsyncClient, "post", slow)
    monkeypatch.setattr(base, "get_llm_provider", lambda **kw: Provider())
    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = executor.submit(dispatch, lease)
        assert started.wait(10)
        assert client.post(url + "/cancel?lease_id=" + lease, headers=user_headers).status_code == 200
        worker.result(timeout=5)
    assert closed.is_set() and len(calls) == 1
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "CANCELLED"
    assert not state["active_job"] and not state["cancel_requested"] and not state["last_error"]
    assert state["stages"][0]["status"] == "cancelled"
    with SessionLocal() as db:
        assert db.get(WorkflowJob, lease).status == "cancelled"
        assert db.query(AgentTask).one().status == "cancelled"


def test_cancel_recovered_worker_stays_cancelled(client, user_headers, monkeypatch):
    url, lease = pending(client, user_headers, monkeypatch)
    with SessionLocal.begin() as db:
        db.get(WorkflowJob, lease).status = "running"
    assert client.post(url + "/cancel", headers=user_headers).status_code == 200
    dispatch(lease)
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "CANCELLED" and not state["active_job"]


@pytest.mark.skipif(not os.getenv("AF_CANCEL_DOCKER"), reason="requires sandbox image")
def test_cancel_running_docker(client, user_headers, monkeypatch):
    from app.agents.llm.mock import MockLLMProvider
    from app.tools import isolated
    import subprocess

    url, lease = pending(client, user_headers, monkeypatch)
    names = []
    real = isolated._execute

    def record(command, data, timeout, name):
        names.append(name)
        return real(command, data, timeout, name)

    def sandbox(*args, **kwargs):
        isolated.run_isolated("tests", {"files": {"tests/test_slow.py":
            "import time\ndef test_wait(): time.sleep(45)"}}, 60)
        pytest.fail("Sandbox did not stop")

    monkeypatch.setattr(isolated, "_execute", record)
    monkeypatch.setattr(MockLLMProvider, "complete_json", sandbox)
    with ThreadPoolExecutor(max_workers=1) as executor:
        worker = executor.submit(dispatch, lease)
        for _ in range(50):
            if names and subprocess.run(["docker", "inspect", names[0]], capture_output=True).returncode == 0:
                break
            time.sleep(.2)
        else:
            pytest.fail("Sandbox never started")
        assert client.post(url + "/cancel", headers=user_headers).status_code == 200
        worker.result(timeout=15)
    assert client.get(url + "/workflow", headers=user_headers).json()["status"] == "CANCELLED"
    assert not subprocess.check_output(["docker", "ps", "-aq", "--filter", "name=" + names[0]]).strip()


@pytest.mark.skipif(not os.getenv("AF_CANCEL_BROWSER"), reason="requires built frontend and Chrome")
def test_cancel_in_browser(client, user_headers, monkeypatch):
    import socket
    import subprocess
    from pathlib import Path
    from urllib.parse import urlsplit

    from playwright.sync_api import expect, sync_playwright

    url, lease = pending(client, user_headers, monkeypatch)
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(["node", "node_modules/next/dist/bin/next", "start",
                               "-H", "127.0.0.1", "-p", str(port)], cwd=frontend)
    try:
        for _ in range(100):
            try:
                if httpx.get(origin + "/login").is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(.1)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.set_default_timeout(10000)
            sent = []

            def api(route):
                request = route.request
                target = urlsplit(request.url)
                headers = {"access-control-allow-origin": origin, "access-control-allow-credentials": "true",
                           "access-control-allow-headers": "authorization, content-type",
                           "access-control-allow-methods": "GET, POST, OPTIONS"}
                if request.method == "OPTIONS" or target.path.endswith("/stream"):
                    return route.fulfill(status=204, headers=headers)
                if target.path.endswith("/cancel"):
                    sent.append(target.query)
                response = client.request(request.method, target.path + "?" + target.query,
                                          headers={"Authorization": request.headers.get("authorization", "")})
                route.fulfill(status=response.status_code, headers=headers,
                              body=response.content, content_type="application/json")

            page.route("**/api/**", api)
            page.goto(origin + "/login")
            page.evaluate("token => localStorage.setItem('agentforge_token', token)",
                          user_headers["Authorization"].split()[1])
            page.goto(origin + url.removeprefix("/api"))
            button = page.get_by_role("button", name="Cancel workflow")
            button.click()
            page.get_by_role("button", name="Keep running").click()
            assert not sent
            button.click()
            page.get_by_role("button", name="Confirm cancellation").click()
            expect(page.get_by_text("Workflow cancelled.", exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="Retry Workflow")).to_be_visible()
            assert sent == ["lease_id=" + lease]
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
