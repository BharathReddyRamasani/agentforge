from types import SimpleNamespace

import httpx
import pytest

from app.agents.llm.base import LLMRateLimitError, LLMRequestError
from app.agents.llm.free import FLINT, ENDPOINTS, window
from app.agents.llm.http import pool_call, post_json
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.project import WorkflowJob, Project
from app.orchestrator.budget import budget_info, charge_attempt
from app.orchestrator.recovery import infer
from app.orchestrator.state import get_or_create_workflow


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    for key, value in dict(free_job_initial_requests=60, free_repair_initial_requests=15,
                           free_job_max_requests=120, free_repair_max_requests=30).items():
        monkeypatch.setattr(settings, key, value)


@pytest.mark.parametrize("constrained,increment,repair_step", [(False, 20, 5), (True, 10, 3)])
def test_growth_requires_new_completed_stage(constrained, increment, repair_step):
    job = SimpleNamespace(kind="engineering", params=dict(native_requests=60, repair_requests=15))
    def attempt(*progress):
        charge_attempt(None, job, True, completed=progress, constrained=constrained, commit=False)
    with pytest.raises(LLMRequestError, match="No new completed stage"):
        attempt("debugging")
    attempt("architecture")
    first = budget_info(job)
    assert (first["limit"], first["repair_limit"]) == (60 + increment, 15 + repair_step)
    job.params["repair_requests"] = first["repair_limit"]
    with pytest.raises(LLMRequestError, match="repair request limit"):
        attempt("architecture")
    attempt("architecture", "database")
    assert budget_info(job)["repair_limit"] == 15 + 2 * repair_step


@pytest.mark.parametrize("repair", [False, True])
def test_absolute_ceiling_cannot_be_overridden(repair):
    job = SimpleNamespace(kind="engineering", params=dict(native_requests=30 if repair else 120,
        repair_requests=30, allowance={"total": 120, "repair": 30}))
    with pytest.raises(LLMRequestError, match="Hard limit") as exc:
        charge_attempt(None, job, repair, completed=["integration"], commit=False)
    assert exc.value.details["budget_kind"] == ("repair" if repair else "total")


def test_atomic_dispatch_and_status(client, project, user_headers, monkeypatch):
    monkeypatch.setattr(settings, "llm_free_only", True)
    monkeypatch.setattr(settings, "openrouter_api_key", "fake")
    monkeypatch.setattr(settings, "free_router_daily", 100)
    monkeypatch.setattr(settings, "free_model_rpm", 1)
    calls = []
    def send(request):
        calls.append(request)
        return httpx.Response(200, json={"ok": True})

    with SessionLocal() as db, httpx.Client(transport=httpx.MockTransport(send)) as transport:
        pid = project["id"]
        entity = db.get(Project, pid)
        wf = get_or_create_workflow(db, entity)
        job = WorkflowJob(project_id=pid, lease="test-budget", status="running", kind="engineering",
                          params={"native_requests": 60, "repair_requests": 15, "components": {"design": "private"}})
        db.add(job)
        wf.job_id = job.lease
        db.commit()

        def attempt():
            return post_json(ENDPOINTS[FLINT[0]] + "/chat/completions",
                             headers={"Authorization": "Bearer fake"}, payload={"model": FLINT[1]},
                             provider=FLINT[0], model=FLINT[1], timeout=5, max_retries=0, client=transport)
        def dispatch():
            token = pool_call.set(True)
            try:
                return infer(db, entity, SimpleNamespace(id=1), attempt, repair=True)
            finally:
                pool_call.reset(token)

        with pytest.raises(LLMRequestError, match="total request limit"):
            dispatch()
        assert window("openrouter")["day"] == 0 and not calls
        wf.stage_states = {"architecture": "completed"}
        db.commit()
        assert dispatch()["ok"]
        assert job.params["native_requests"] == 61 and job.params["repair_requests"] == 16
        # Prevent the real worker from waiting on this simulated quota.
        monkeypatch.setattr(settings, "provider_recovery_attempts", 0)
        with pytest.raises(LLMRateLimitError):
            dispatch()
        assert len(calls) == 1 and window("openrouter")["day"] == 1
        status = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()["free_budget"]
        assert status == dict(kind="engineering", used=61, limit=80, maximum=120, repairs=16,
                              repair_limit=20, repair_maximum=30, extensions=2, checkpoints=1)


def test_other_owner_reduces_extension_and_cancel_stops_dispatch(project):
    from app.models.user import User
    from app.orchestrator.budget import reserve_job
    from app.services.opencode.runtime import Cancelled

    with SessionLocal.begin() as db:
        other = User(email="next@example.invalid", name="Next", password_hash="unused")
        db.add(other)
        db.flush()
        queued = Project(owner_id=other.id, name="Separate work")
        db.add(queued)
        db.flush()
        db.add(WorkflowJob(lease="other", project_id=queued.id, kind="prototype"))
        pid = project["id"]
        job = WorkflowJob(lease="current", project_id=pid, kind="engineering", status="running",
                          params={"native_requests": 60})
        wf = get_or_create_workflow(db, db.get(Project, pid))
        wf.job_id = job.lease
        wf.stage_states = {"backend": "completed"}
        db.add(job)
        db.flush()
        reserve_job(db, job.lease, pid, False, {"daily": 100, "day": 1})
        assert budget_info(job)["limit"] == 70
        wf.cancel_requested = True
        db.flush()
        with pytest.raises(Cancelled):
            reserve_job(db, job.lease, pid, False, {"daily": 100, "day": 2})
        assert budget_info(job)["used"] == 61
