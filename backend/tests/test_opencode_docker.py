"""Opt-in integration tests. Only inference is scripted, never SDK events or results."""
import asyncio
import json
import os
import secrets
import subprocess
import time
import uuid

import httpx
import pytest
import sqlalchemy as sa

from app.agents import base
from app.agents.llm.mock import MockLLMProvider
from app.agents.llm.openrouter import OpenRouterProvider
from app.core import database
from app.core.config import settings
from app.services.opencode import runtime
from app.workers import jobs
from tests.test_engineering import _drive_to_approval

pytestmark = pytest.mark.skipif(os.getenv("VERIFY_OPENCODE") != "1", reason="requires SDK and validator images")


@pytest.fixture
def postgres(monkeypatch):
    # Never run reset_db on an external URL. Only use a new local disposable database.
    name = "af-test-" + uuid.uuid4().hex
    password = secrets.token_hex(24)
    subprocess.run(["docker", "run", "--pull=never", "--rm", "-d", "--name", name,
                    "-p", "127.0.0.1::5432", "-e", "POSTGRES_PASSWORD",
                    "postgres:16-alpine"], env={**os.environ, "POSTGRES_PASSWORD": password},
                   check=True, capture_output=True)
    try:
        port = subprocess.check_output(["docker", "port", name, "5432/tcp"], text=True).strip().split(":")[-1]
        url = f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/postgres"
        engine = sa.create_engine(url)
        for _ in range(60):
            try:
                with engine.connect():
                    break
            except sa.exc.OperationalError:
                time.sleep(0.5)
        monkeypatch.setattr(settings, "database_url", url)
        database.run_migrations()
        monkeypatch.setattr(jobs, "engine", engine)
        database.SessionLocal.configure(bind=engine)
        yield engine
    finally:
        database.SessionLocal.configure(bind=database.engine)
        if "engine" in locals():
            engine.dispose()
        subprocess.run(["docker", "rm", "-f", name], check=True, capture_output=True)


class SplitResponse(httpx.AsyncByteStream):
    """Exercise split JSON and a late stream terminator after tool delivery."""

    def __init__(self, data):
        self.data = data

    async def __aiter__(self):
        yield self.data[:27]
        yield self.data[27:]
        await asyncio.sleep(0.2)
        yield b"data: [DONE]\n\n"


def stream(delta, reason):
    chunks = [
        {"id": "chatcmpl-example", "model": "test", "created": 1737031000,
         "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": d, "finish_reason": r}]}
        for d, r in [(delta, None), ({}, reason)]
    ]
    data = "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks)
    return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=SplitResponse(data.encode()))


def write_response(path, content):
    return stream({"role": "assistant", "tool_calls": [{
        "index": 0, "type": "function", "id": "call_1",
        "function": {"name": "write", "arguments": json.dumps({"path": path, "content": content})},
    }]}, "tool_calls")


def test_free_ledger_postgres(postgres, monkeypatch):
    from app.agents.llm.free import window
    from app.agents.llm.base import LLMRateLimitError
    monkeypatch.setattr(settings, "free_router_daily", 1)
    window("openrouter", consume=True)
    with pytest.raises(LLMRateLimitError):
        window("openrouter", consume=True)


def test_recover_lost_worker_and_replay_events(postgres, client, user_headers, project, monkeypatch):
    """Leave the actual SDK container behind after session creation, then redispatch."""
    from app.agents.builders import BackendAgent
    from app.models.artifacts import Approval
    from app.models.project import Project, ProjectStatus, WorkflowJob
    from app.orchestrator.state import get_or_create_workflow
    from app.services.opencode.adapter import OpenCodeExecutionAdapter

    monkeypatch.setattr(settings, "opencode_models", {"openrouter/test": (64000, 4096)})
    monkeypatch.setattr(settings, "opencode_enabled", True)
    lease = uuid.uuid4().hex
    pid = project["id"]
    provider = OpenRouterProvider(api_key="synthetic", model="test")
    with database.SessionLocal() as db:
        p = db.get(Project, pid)
        wf = get_or_create_workflow(db, p)
        p.approved_prototype_version = 1
        p.status = ProjectStatus.BACKEND_DEVELOPMENT
        wf.job_id = lease
        db.add(WorkflowJob(lease=lease, project_id=pid, kind="engineering", status="running"))
        db.add(Approval(project_id=pid, approved_by=p.owner_id, prototype_version=1))
        db.commit()
        adapter = OpenCodeExecutionAdapter(db, p, BackendAgent(provider))

        class LostWorker(BaseException):
            pass

        async def abandon(name, request, provider, report, check):
            # Emulate a worker dying between session creation and the first inference.
            nonlocal process
            process = await asyncio.to_thread(subprocess.Popen, runtime.command(name),
                                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            process.stdin.write(json.dumps(request).encode() + b"\n")
            process.stdin.flush()
            line = await asyncio.wait_for(asyncio.to_thread(process.stdout.readline), 60)
            message = json.loads(line)
            assert message["type"] == "session"
            report("session", session_id=message["sessionID"])
            raise LostWorker()

        process = None
        monkeypatch.setattr(runtime, "execute", abandon)
        try:
            with pytest.raises(LostWorker):
                adapter.assign("backend", {"backend/main.py": "x = 0"}, {}, ("backend",))
            assert process.poll() is None
            db.close()
            jobs.dispatch(lease)
            process.wait(timeout=15)
            jobs.dispatch(lease)
            assert db.get(WorkflowJob, lease).status == "interrupted"
        finally:
            if process and process.poll() is None:
                runtime.cleanup(adapter.run.workspace_id)
            if process:
                process.stdin.close()
                process.stdout.close()
    url = f"/api/projects/{pid}"
    result, = client.get(url + "/executions", headers=user_headers).json()
    assert result["error"] == "worker_interrupted" and result["status"] == "failed"
    response = client.get(url + "/events/stream", headers=user_headers)
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [event["event"] for event in events if event["payload"].get("execution_id") == result["id"]] == [
        "opencode_running", "opencode_session", "opencode_failed",
    ]


@pytest.mark.parametrize("mode", ["auto", "advanced"])
def test_approved_workflow_sdk_debug_postgres(mode, postgres, client, user_headers, project, monkeypatch, tmp_path):
    pid = project["id"]
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    from tests.conftest import HOSPITAL_REQUIREMENT
    _drive_to_approval(client, user_headers, pid, HOSPITAL_REQUIREMENT + " Include real-time updates.")
    monkeypatch.setattr(settings, "opencode_enabled", True)
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/test": (64000, 4096)})
    mock = MockLLMProvider()
    mock.primary = OpenRouterProvider(api_key="synthetic", model="test", base_url="https://example.invalid")
    monkeypatch.setattr(base, "get_llm_provider", lambda **kwargs: mock)
    execute = runtime.execute
    failure = '\nraise RuntimeError("deliberate integration failure")\n'

    async def controlled(name, request, provider, report, check):
        assert "synthetic" not in json.dumps(request)
        if request["patterns"][0].startswith("frontend"):
            path = "frontend/src/App.tsx"
            output = request["files"][path] + "\nexport const productTitle = 'Appointments'\n"
        else:
            path = "backend/main.py"
            original = request["files"][path]
            output = original.replace(failure, "") if failure in original else original + failure
        calls = 0

        def respond(req):
            nonlocal calls
            calls += 1
            assert {t["function"]["name"] for t in json.loads(req.content)["tools"]} <= runtime.TOOLS
            if calls == 1:
                return write_response(path, output)
            return stream({"role": "assistant", "content": "Done"}, "stop")

        return await execute(name, request, provider, report, check, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(runtime, "execute", controlled)
    url = f"/api/projects/{pid}"
    assert client.post(url + "/engineering/start", json={"execution_mode": mode}, headers=user_headers).status_code == 202

    def get(route):
        return client.get(url + route, headers=user_headers).json()
    runs = get("/executions")
    workflow = get("/workflow")
    assert workflow["status"] == "COMPLETED", (workflow["last_error"], runs)
    assert workflow["execution_mode"] == mode
    assert [d["engine"] for d in workflow["harness"]["decisions"]] == ["OpenCode"] * 3
    assert [r["assignment"] for r in runs] == ["test-fix-1", "frontend", "backend"]
    assert len({r["session_id"] for r in runs}) == len({r["workspace_id"] for r in runs}) == 3
    assert all(r["tools"][-1]["state"] == "success" and r["artifacts"] for r in runs)
    assert [r["status"] for r in get("/testing")] == ["failed", "passed"]
    assert get("/debugging") and get("/security") and get("/review")
    assert len(get("/downloads")) == 5
    assert any(row["event"] == "opencode_tool" for row in get("/logs"))
    with postgres.connect() as connection:
        assert connection.scalar(sa.text("select count(*) from engineering_executions where status='completed'")) == 3


@pytest.mark.parametrize("stop", ["cancelled", "execution_timeout"])
def test_stop_during_provider_wait(monkeypatch, stop):
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/test": (64000, 4096)})
    monkeypatch.setattr(settings, "opencode_timeout", 15 if stop == "execution_timeout" else 90)
    provider = OpenRouterProvider(api_key="synthetic", model="test")
    name = "af-oc-" + uuid.uuid4().hex
    request = dict(files={"backend/main.py": "x = 1"}, prompt="Read backend/main.py",
                   patterns=["backend/*.py"], context=64000, output=4096, timeout=60)
    waiting = False

    async def block(req):
        nonlocal waiting
        waiting = True
        await asyncio.sleep(60)

    def check():
        if waiting and stop == "cancelled":
            raise runtime.Cancelled("cancelled")

    with pytest.raises(runtime.ExecutionError, match=stop):
        asyncio.run(runtime.execute(name, request, provider, lambda *a, **kw: None, check,
                                    transport=httpx.MockTransport(block)))
    assert not subprocess.check_output(["docker", "ps", "-aq", "--filter", "name=" + name]).strip()


def test_parallel_hosts_and_permissions(monkeypatch):
    """Attempt a forbidden edit, then give both hosts the same relative target."""
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/test": (64000, 4096)})
    provider = OpenRouterProvider(api_key="synthetic", model="test")

    async def one(value):
        request = dict(files={"backend/main.py": "x = 0"}, prompt="Change backend/main.py",
                       patterns=["backend/*.py"], context=64000, output=4096, timeout=90)
        events = []
        calls = 0

        def respond(req):
            nonlocal calls
            calls += 1
            if calls == 1:
                return write_response("frontend/src/App.tsx", "export const injected = true")
            if calls == 2:
                return write_response("backend/main.py", "x = " + str(value))
            return stream({"role": "assistant", "content": "Done"}, "stop")

        files = await runtime.execute("af-oc-" + uuid.uuid4().hex, request, provider,
                                      lambda event, **fields: events.append((event, fields)),
                                      lambda: None, transport=httpx.MockTransport(respond))
        assert files == {"backend/main.py": "x = " + str(value)}
        assert [d["state"] for e, d in events if e == "tool"] == ["started", "failed", "started", "success"]
        return events[0][1]["session_id"]

    async def both():
        assert len(set(await asyncio.gather(one(1), one(2)))) == 2

    asyncio.run(both())


@pytest.mark.skipif(not os.getenv("VERIFY_OPENCODE_LIVE"), reason="explicit live provider opt-in required")
def test_live_change_and_independent_tests(project, tmp_path, monkeypatch):
    """Only a synthetic function is sent. Use an explicitly approved model and limits."""
    from app.agents.builders import BackendAgent
    from app.agents.llm.factory import get_llm_provider
    from app.agents.testing_agent import TestingAgent
    from app.models.artifacts import Approval
    from app.models.project import Project, WorkflowJob
    from app.orchestrator.state import get_or_create_workflow
    from app.services import workspace
    from app.services.codegen.source_edits import apply_edits
    from app.services.opencode.adapter import OpenCodeExecutionAdapter

    monkeypatch.setattr(settings, "opencode_enabled", True)
    provider, model = os.environ["VERIFY_OPENCODE_LIVE"].split("/", 1)
    if os.getenv("VERIFY_FREE_ROUTING") == "1":
        monkeypatch.setattr(settings, "llm_free_only", True)
        if provider == "nvidia":
            monkeypatch.setattr(settings, "app_env", "development")
        monkeypatch.setattr(settings, "free_nvidia_build", provider == "nvidia")
    monkeypatch.setenv("LLM_PROVIDER_BACKEND_AGENT", provider)
    monkeypatch.setenv("LLM_MODEL_BACKEND_AGENT", model)
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    monkeypatch.setattr(settings, "opencode_max_calls", 6)
    with database.SessionLocal() as db:
        p = db.get(Project, project["id"])
        wf = get_or_create_workflow(db, p)
        p.approved_prototype_version = 1
        wf.job_id = uuid.uuid4().hex
        db.add(WorkflowJob(lease=wf.job_id, project_id=p.id, kind="engineering", status="running"))
        db.add(Approval(project_id=p.id, approved_by=p.owner_id, prototype_version=1))
        db.commit()
        source = {"backend/value.py": "def double(x): return x\n"}
        agent = BackendAgent(get_llm_provider("Backend Agent"))
        adapter = OpenCodeExecutionAdapter(db, p, agent)
        assert (adapter.provider.name, adapter.provider.model) == (provider, model)
        edits = adapter.assign(
            "backend", source, {"requirement": "Fix double(x) in backend/value.py to return twice any number."},
            ("backend",),
        )
        result = apply_edits(source, edits, "backend")
        assert set(result) == set(source)
        fs = workspace.workspace_fs(p.id)
        fs.write_file("application/backend/value.py", result["backend/value.py"])
        fs.write_file("application/tests/test_double.py",
                      "from backend.value import double\n\ndef test_double():\n"
                      "    assert [double(v) for v in (3,-2,0,1.5)] == [6,-4,0,3]\n")
        suite = TestingAgent().run_tests(db, p, "sdk-canary", 1)
        assert suite.status == "passed" and suite.passed == 1
