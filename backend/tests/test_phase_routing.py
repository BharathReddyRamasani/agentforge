from types import SimpleNamespace as Obj

import pytest

from app.agents.llm import free
from app.agents.llm.base import LLMTimeoutError
from app.agents.llm.mock import MockLLMProvider
from app.agents.llm.policy import policy
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.project import WorkflowJob
from app.workers.jobs import dispatch


def test_phase_limits_and_operator_caps(monkeypatch):
    monkeypatch.setattr(settings, "llm_timeout", 180)
    monkeypatch.setattr(settings, "free_pool_budget_seconds", 540)
    assert policy("design_frontend", 30000).total == 360
    assert policy("design_backend", 30000).attempt == 150
    assert policy("implement_working_prototype", 30000).attempt == 120
    assert policy("design_prototype_journeys", 100).attempt == 45
    assert free.ROLES["FRONTEND_AGENT"] != free.ROLES["PRODUCT_UX_PROTOTYPE_AGENT"]
    monkeypatch.setattr(settings, "llm_timeout", 20)
    monkeypatch.setattr(settings, "free_pool_budget_seconds", 70)
    assert policy("design_backend", 30000).attempt == 20
    assert policy("design_backend", 30000).total == 70


def test_health_across_workers_is_task_specific():
    routes = [Obj(name=p, model=m, api_key="fake", base_url="https://invalid") for p, m in [free.FLINT, free.LIGHTNING]]
    free.record_health(routes[0], 100, True, "design_frontend")
    free._health.clear()
    assert free.rank(routes, "design_frontend")[0] == routes[1]
    assert free.rank(routes, "design_backend")[0] == routes[0]
    from io import StringIO
    from app.agents.llm.benchmark import report
    stream = StringIO()
    report(stream)
    assert "design_frontend,openrouter,recursive/flint-v1.1:free,1,1,0.0,100.0" in stream.getvalue()


def test_queue_engineering_retry(client, project, user_headers, monkeypatch):
    from app.agents import base
    from tests.test_engineering import _drive_to_approval
    pid = project["id"]
    url = f"/api/projects/{pid}"
    _drive_to_approval(client, user_headers, pid)
    monkeypatch.setattr(settings, "llm_free_only", True)
    monkeypatch.setattr(base, "get_llm_provider", lambda **kw: MockLLMProvider())
    original = MockLLMProvider.complete_json
    calls = []

    def outage(self, system, payload, schema, task_name, **kw):
        calls.append(task_name)
        if task_name == "design_frontend" and calls.count(task_name) == 1:
            raise LLMTimeoutError("slow", details={"pool_timeout": True, "retry_after": 600})
        return original(self, system, payload, schema, task_name, **kw)

    monkeypatch.setattr(MockLLMProvider, "complete_json", outage)
    client.post(url + "/engineering/start", headers=user_headers).raise_for_status()
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["provider_wait"], state.get("last_error")
    lease = state["active_job"]
    dispatch(lease)
    assert calls.count("design_frontend") == 1
    with SessionLocal.begin() as db:
        job = db.get(WorkflowJob, lease)
        assert job.status == "waiting"
        job.params = {**job.params, "provider_wait": {**job.params["provider_wait"], "until": 0}}
    dispatch(lease)
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "COMPLETED", state.get("last_error")
    for task in ("design_architecture", "design_database", "design_backend"):
        assert calls.count(task) == 1
    assert calls.count("design_frontend") == 2 and state["harness"]["tests_passed"] > 0
