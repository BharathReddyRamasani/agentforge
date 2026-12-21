"""Fast guard, protocol, lifecycle and recovery coverage without a provider account."""
import asyncio
import json
import os
import uuid

import httpx
import pytest

from app.agents.builders import BackendAgent
from app.agents.llm.nvidia import NvidiaProvider
from app.agents.llm.openrouter import OpenRouterProvider
from app.agents.llm.opencode_zen import OpenCodeZenProvider
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.artifacts import Approval
from app.models.events import ProjectEvent
from app.models.execution import EngineeringExecution
from app.models.project import Project, WorkflowJob
from app.api.workflow import _sse_payload
from app.orchestrator.state import get_or_create_workflow
from app.services.opencode import runtime
from app.services.opencode.adapter import OpenCodeExecutionAdapter, recover, validate_changes, verify_workspace
from app.services.opencode.runtime import ExecutionError
from tests.conftest import auth_headers_for


@pytest.mark.parametrize("provider_class,host", [
    (OpenRouterProvider, "openrouter.ai"), (NvidiaProvider, "integrate.api.nvidia.com"),
    (OpenCodeZenProvider, "opencode.ai"),
])
def test_streaming_route(monkeypatch, provider_class, host):
    provider = provider_class(api_key="private", model="org/model")
    assert httpx.URL(provider.base_url).host == host
    monkeypatch.setattr(settings, "opencode_models", {provider.name + "/org/model": (64000, 2048)})
    monkeypatch.setattr(settings, "llm_max_retries", 1)
    sent, events, requests = [], [], []

    def serve(req):
        requests.append(req)
        assert str(req.url) == provider.base_url + "/chat/completions"
        assert req.headers["Authorization"] == "Bearer private"
        data = json.loads(req.content)
        assert data["model"] == "org/model" and data["stream"] and data["max_tokens"] == 2048
        assert len(data["tools"]) == 1 and "api_key" not in data
        if len(requests) == 1:
            return httpx.Response(429)
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n")

    async def send(frame):
        sent.append(frame)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            await runtime.relay(client, provider, {
                "stream": True, "messages": [], "model": "other", "api_key": "other",
                "tools": [{"function": {"name": name}} for name in ("read", "shell")],
            }, send, lambda event, **kw: events.append(event))

    asyncio.run(go())
    assert [s["type"] for s in sent] == ["chunk", "end"]
    assert len(requests) == 2 and events == ["retry"]


@pytest.mark.parametrize("status,code", [(401, "provider_auth"), (400, "model_rejected"),
                                          (429, "rate_limited"), (200, "provider_stream_interrupted")])
def test_provider_failure_no_partial_replay(monkeypatch, status, code):
    provider = OpenRouterProvider(api_key="private", model="m")
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/m": (64000, 4096)})
    monkeypatch.setattr(settings, "llm_max_retries", 0)
    calls = []

    def serve(req):
        calls.append(req)
        return httpx.Response(status, headers={"Content-Type": "text/event-stream"}, content=b"data: private")

    async def send(frame):
        assert frame["type"] != "end"

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            await runtime.relay(client, provider, {"stream": True, "messages": [],
                                "tools": [{"function": {"name": "write"}}]}, send, None)

    with pytest.raises(ExecutionError, match="^" + code + "$"):
        asyncio.run(go())
    assert len(calls) == 1


@pytest.mark.parametrize("path", ["../other.py", "backend/../../other.py", "backend\\x.py", "backend/con.py",
                                  "backend/a:alt.py", "backend/.config.py", "backend/.env", "tests/t.py",
                                  "frontend/src/Page.tsx", "backend/MAIN.py", "backend/node_modules/a.py"])
def test_scoped_result(path):
    with pytest.raises(ExecutionError):
        validate_changes({"backend/main.py": "x=1"}, {path: "x=2"}, ("backend",))


def test_invalid_output_and_links(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    for changes in ({}, {"backend/app.py": "def broken(:"}, {"backend/app.py": "x=1"}):
        with pytest.raises(ExecutionError):
            validate_changes({"backend/app.py": "x=1"}, changes, ("backend",))
    root = tmp_path / "1/application/backend"
    root.mkdir(parents=True)
    secret = tmp_path / "other"
    secret.write_text("private")
    os.link(secret, root / "main.py")
    with pytest.raises(ExecutionError, match="unsafe_workspace"):
        verify_workspace(1)


@pytest.fixture
def assignment(monkeypatch, project, tmp_path):
    monkeypatch.setattr(settings, "opencode_enabled", True)
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/m": (64000, 4096)})
    with SessionLocal() as db:
        p = db.get(Project, project["id"])
        p.approved_prototype_version = 1
        wf = get_or_create_workflow(db, p)
        wf.job_id = uuid.uuid4().hex
        db.add(WorkflowJob(lease=wf.job_id, project_id=p.id, kind="engineering", status="running"))
        db.add(Approval(project_id=p.id, approved_by=p.owner_id, prototype_version=1))
        db.commit()
        provider = OpenRouterProvider(api_key="private", model="m")
        yield OpenCodeExecutionAdapter(db, p, BackendAgent(provider))


def assign(adapter):
    return adapter.assign("backend", {"backend/app.py": "x=1"}, {"notes": "private-input"}, ("backend",))


def test_policy_enforced_at_adapter(assignment, monkeypatch):
    monkeypatch.setattr(settings, "opencode_enabled", False)
    with pytest.raises(ExecutionError, match="disabled"):
        assign(assignment)
    monkeypatch.setattr(settings, "opencode_enabled", True)
    assignment.db.get(WorkflowJob, assignment.lease).params = {"execution_mode": "standard"}
    assignment.db.commit()
    with pytest.raises(ExecutionError, match="standard_mode"):
        assign(assignment)


def test_job_budget_counts_retries(assignment, monkeypatch):
    monkeypatch.setattr(settings, "opencode_job_max_requests", 2)

    async def execute(name, request, provider, report, check):
        report("inference", calls=1)
        report("retry", reason="provider_unavailable")
        report("inference", calls=2)
        pytest.fail("budget bypassed")

    monkeypatch.setattr(runtime, "execute", execute)
    with pytest.raises(ExecutionError, match="job_request_budget_exhausted"):
        assign(assignment)


def test_execution_status_and_idempotency(assignment, monkeypatch, client, user_headers):
    async def execute(name, request, provider, report, check):
        report("session", session_id="ses_test")
        report("tool", tool="edit", state="success")
        return {"backend/app.py": "x=2"}

    monkeypatch.setattr(runtime, "execute", execute)
    assert assign(assignment)[0].after == "x=2"
    with pytest.raises(ExecutionError, match="duplicate_assignment"):
        assign(assignment)
    path = f"/api/projects/{assignment.project.id}/executions"
    result = client.get(path, headers=user_headers)
    assert result.status_code == 200 and "private" not in result.text
    run, = result.json()
    assert run["status"] == "completed" and run["finished_at"] and run["session_id"] == "ses_test"
    assert len(run["artifacts"]["backend/app.py"]) == 64
    event = assignment.db.query(ProjectEvent).filter_by(event="opencode_tool").one()
    assert _sse_payload(event)["payload"]["execution_id"] == run["id"]
    other = auth_headers_for(client, "other@example.com")
    assert client.get(path, headers=other).status_code in (403, 404)


@pytest.mark.parametrize("failure,status", [
    ("startup_failed", "failed"), ("session_failed", "failed"), ("permission_denied", "failed"),
    ("worker_disconnected", "failed"), ("execution_timeout", "timed_out"), ("cancelled", "cancelled"),
])
def test_failed_lifecycle(assignment, monkeypatch, failure, status):
    async def execute(name, request, provider, report, check):
        if failure == "cancelled":
            with SessionLocal() as db:
                db.merge(assignment.workflow).cancel_requested = True
                db.commit()
            check()
        if failure == "permission_denied":
            report("waiting_for_permission")
        raise ExecutionError(failure)

    monkeypatch.setattr(runtime, "execute", execute)
    with pytest.raises(ExecutionError, match=failure):
        assign(assignment)
    record = assignment.db.query(EngineeringExecution).one()
    assert record.status == status and record.finished_at and record.error == failure
    if failure == "permission_denied":
        assert assignment.db.query(ProjectEvent).filter_by(status="waiting_for_permission").count() == 1


def test_recovery_and_approval(assignment, monkeypatch):
    class WorkerCrash(BaseException):
        pass

    async def crash(*args):
        raise WorkerCrash()

    monkeypatch.setattr(runtime, "execute", crash)
    with pytest.raises(WorkerCrash):
        assign(assignment)
    monkeypatch.setattr(runtime, "cleanup", lambda name: name == assignment.run.workspace_id)
    recover(assignment.db, assignment.lease)
    assert assignment.run.error == "worker_interrupted"
    assignment.db.query(Approval).delete()
    assignment.db.commit()
    with pytest.raises(ExecutionError, match="unapproved_assignment"):
        assign(assignment)


def test_unknown_model_blocked(assignment, monkeypatch):
    monkeypatch.setattr(settings, "opencode_models", {})
    with pytest.raises(ExecutionError, match="unverified_model"):
        assign(assignment)


def test_unassigned_database_file_protected(assignment, monkeypatch, tmp_path):
    target = tmp_path / str(assignment.project.id) / "application/backend/models.py"
    target.parent.mkdir(parents=True)
    target.write_text("x=1")

    async def execute(name, request, provider, report, check):
        report("tool", tool="write", state="success")
        return {"backend/models.py": "x=2"}

    monkeypatch.setattr(runtime, "execute", execute)
    with pytest.raises(ExecutionError, match="unassigned_existing_file"):
        assign(assignment)
    assert target.read_text() == "x=1"


@pytest.mark.parametrize("payload,error", [
    (b'data: {"error":{"message":"private"}}\n\ndata: [DONE]\n\n', "model_failed"),
    (b'data: {"choices":[{"finish_reason":"length"}]}\n\ndata: [DONE]\n\n', "provider_output_truncated"),
    (b'data: {"choices":[{"finish_reason":"MAX_TOKENS"}]}\n\ndata: [DONE]\n\n', "provider_output_truncated"),
    (b'data: {"choices":[{"finish_reason":"max_output_tokens"}]}\n\ndata: [DONE]\n\n', "provider_output_truncated"),
    (b'data: {"text":"data: [DONE]"}\n\n', "provider_stream_interrupted"),
])
def test_sse_errors(monkeypatch, payload, error):
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/m": (64000, 4096)})
    provider = OpenRouterProvider(api_key="private", model="m")

    def serve(req):
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=payload)

    async def send(frame):
        assert frame["type"] != "end"

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            await runtime.relay(client, provider, {"stream": True, "messages": [],
                                "tools": [{"function": {"name": "write"}}]}, send, None)

    with pytest.raises(ExecutionError, match=error):
        asyncio.run(go())
