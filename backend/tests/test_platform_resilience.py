"""Platform regressions. No live keys, projects, or provider traffic."""
from types import SimpleNamespace as Obj

from app.agents.llm import free
from app.agents.llm.base import LLMTimeoutError
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.project import Project, WorkflowJob
from app.models.user import User
from app.orchestrator import recovery
from app.services.codegen.records import parse
from app.services.codegen.repair_context import diagnostic_sources
from app.workers.jobs import pending_leases


def test_multi_owner_rounds():
    with SessionLocal.begin() as db:
        for owner in (1, 2):
            db.add(User(id=owner, email=f"{owner}@example.invalid", name="Test", password_hash="unused"))
        db.flush()
        for i, owner in enumerate([1, 1, 1, 2, 2], 1):
            project = Project(owner_id=owner, name="Example")
            db.add(project)
            db.flush()
            db.add(WorkflowJob(project_id=project.id, lease=str(i), kind="prototype"))
    assert pending_leases() == ["1", "4", "2", "5", "3"]


def test_repair_uses_whole_modules_and_preserves_unlocated_errors():
    files = {"frontend/src/pages/New.tsx": 'import { Card } from "../ui"',
             "frontend/src/ui.tsx": "export const Card = 1",
             "frontend/src/Other.tsx": "x" * 25000}
    assert list(diagnostic_sources(files, r"src\pages\New.tsx(1): TS2305")) == list(files)[:2]
    assert diagnostic_sources(files, "unknown error") == files


def test_recovery_budget_is_shared_but_each_task_can_recover(monkeypatch):
    monkeypatch.setattr(settings, "provider_recovery_attempts", 2)
    monkeypatch.setattr(recovery, "emit_event", lambda *args, **kwargs: None)
    db = Obj(refresh=lambda wf: None)
    wf = Obj(job_id="j", cancel_requested=False)
    job = Obj(kind="engineering", params={}, lease="j", project_id=1)
    error = LLMTimeoutError("slow", details={"pool_timeout": True})
    for task, expected in [(1, True), (1, False), (2, True), (3, False)]:
        job.params["active_task_id"] = task
        assert recovery.schedule(db, wf, job, error, release=False) is expected


def test_route_health_decays(monkeypatch):
    route = Obj(name=free.FLINT[0], model=free.FLINT[1])
    now = [0]
    monkeypatch.setattr(free, "time", Obj(monotonic=lambda: now[0]))
    free.record_health(route, 80, True)
    penalty = free.health_penalty(free.FLINT)
    assert penalty > 2
    now[0] = 300
    assert free.health_penalty(free.FLINT) == penalty / 2


def test_final_ranking_after_task_overrides():
    routes = [Obj(name=name, model=str(i)) for i, name in enumerate(
        ["gemini", "gemini", "groq", "nvidia", "openrouter"])]
    assert [r.name for r in free.select_routes(routes)] == ["gemini", "groq", "nvidia"]
    assert [r.name for r in free.select_routes(routes, large=True)] == ["gemini", "nvidia", "openrouter"]


def test_local_operations_require_exact_coverage():
    brief = "Create a sample register with fields code, label. Support add, edit, delete and search records."
    assert parse(brief).fields == ("code", "label")
    assert parse(brief + " Also send weekly reports.") is None
    assert parse(brief.replace("search", "export")) is None


def test_all_routes_blocked_wait_for_earliest_usable_model(monkeypatch):
    import pytest
    import time
    from app.agents.llm.base import LLMRateLimitError
    from app.agents.llm.resilience import circuits
    now = time.time()
    free.window("openrouter", block=now + 30)
    free.window(free.model_key(free.FLINT), block=now + 90)
    monkeypatch.setattr(circuits, "delay", lambda c: 60 if c.model == free.LIGHTNING[1] else 0)
    candidates = [Obj(name=p, model=m) for p, m in (free.FLINT, free.LIGHTNING)]
    with pytest.raises(LLMRateLimitError) as caught:
        free.rank(candidates)
    assert caught.value.details == {"attempts": 0, "retry_after": 60}
    assert caught.value.model == free.LIGHTNING[1]
