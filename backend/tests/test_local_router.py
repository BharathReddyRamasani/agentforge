from types import SimpleNamespace as Obj
import httpx
import pytest

from app.agents.llm import local_queue as queue, local_router as router
from app.agents.requirement_analysis import RequirementAnalysisAgent
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.execution import ProviderWindow, RoutePerformance
from app.orchestrator.cancellation import Cancelled
from app.schemas.analysis import RequirementAnalysisResult
from app.schemas.engineering import DebugDiagnosis, BackendImplementationResult, SourceEdit


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    for key in ("llm_free_only", "ollama_hybrid", "ollama_repair"):
        monkeypatch.setattr(settings, key, True)
    monkeypatch.setattr(settings, "ollama_queue_seconds", 0)


def test_agent_cloud_only_on_rejection(monkeypatch):
    brief = "Track incoming shipments"
    result = RequirementAnalysisResult(project_name="Shipments", purpose=brief,
        essential_features=[dict(name="Track")], primary_user_flow=["Track shipment"],
        functional_requirements=[dict(id="FR1", title=brief)], acceptance_criteria=[brief])
    calls = []
    def cloud(*args, **kwargs):
        calls.append("cloud")
        return result, {"provider": "free_pool"}
    agent = RequirementAnalysisAgent(provider=Obj(name="free_pool", complete_json=cloud))
    monkeypatch.setattr(agent, "build_context", lambda *args: {})
    def run():
        return agent._execute(None, Obj(owner_id=42), None, {"requirement": brief})[1]["provider"]
    monkeypatch.setattr(router, "ollama_response", lambda *a, **kw: result.model_dump_json())
    assert run() == "ollama" and not calls
    monkeypatch.setattr(router, "ollama_response", lambda *a, **kw: "{}")
    assert run() == "free_pool" and calls == ["cloud"]
    with SessionLocal() as db:
        perf = db.get(RoutePerformance, ("analyze_requirement", "ollama", router.SMALL))
        assert (perf.samples, perf.failures) == (2, 1)
        assert db.get(ProviderWindow, "ollama:1.5b").blocked_until == 0
        assert not db.get(ProviderWindow, "ollama:queue").requests


def test_routing_boundaries():
    choose = router.choose
    for task in ("security_audit", "review_project", "validate_integration", "plan_application"):
        assert choose(task, {}, DebugDiagnosis, 1000) is None
    inputs = {"source_files": {"backend/main.py": "x"}}
    assert choose("diagnose_failure", inputs, DebugDiagnosis, 3000).model == router.SMALL
    assert choose("diagnose_failure", inputs, DebugDiagnosis, 8000).model == router.LARGE
    assert choose("design_backend", inputs, BackendImplementationResult, 9001) is None
    assert choose("design_backend", inputs, BackendImplementationResult, 3000).model == router.LARGE
    assert choose("design_backend", dict(inputs, edit_error="failed"), BackendImplementationResult, 3000) is None
    assert choose("analyze_requirement", {"requirement": "a"*451}, RequirementAnalysisResult, 4000) is None


def test_gpu_queue_fifo_and_expiry(monkeypatch):
    now = [1000]
    monkeypatch.setattr(queue, "time", Obj(time=lambda: now[0]))
    def take(ticket, owner):
        return queue._take(ticket, owner, 2, 30, router.SMALL)
    assert take("a", "u") == "run"
    assert take("b", "u") == "skip"
    assert take("c", "v") == "wait"
    assert take("d", "w") == "wait"
    queue._finish("a", router.SMALL, None)
    assert take("d", "w") == "wait"
    assert take("c", "v") == "run"
    now[0] += 36
    assert take("z", "u") == "run"
    queue._finish("c", router.SMALL, None)
    assert take("y", "v") == "wait"


def test_cancellation_and_timeout(monkeypatch):
    calls = []
    def send(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise Cancelled("stop")
        raise httpx.ReadTimeout("timeout")
    monkeypatch.setattr(router, "ollama_response", send)
    def run():
        return router.try_local("diagnose_failure", "fix", {"input": {
            "source_files": {"backend/main.py": "a=1"}}}, DebugDiagnosis, 7)
    with pytest.raises(Cancelled):
        run()
    assert run() is None and run() is None
    assert len(calls) == 2
    with queue.gpu_slot(8, router.LARGE, 10) as state:
        assert state is not None


@pytest.mark.parametrize("path,after", [("backend/main.py", "1"), ("backend/main.py", "("),
                                         ("backend/other.py", "2")])
def test_reject_unsafe_or_empty_changes(path, after):
    patch = SourceEdit(path=path, before="1", after=after)
    with pytest.raises(ValueError):
        router.validate("design_backend", {"source_files": {"backend/main.py": "x=1"}},
                        BackendImplementationResult(edits=[patch]))



def test_dashboard_escapes_aggregate_labels():
    from io import StringIO
    from app.agents.llm.benchmark import dashboard
    with SessionLocal.begin() as db:
        db.add(RoutePerformance(task="<unsafe>", provider="ollama", model=router.LARGE,
                                samples=3, failures=1, latency=4, penalty=0, updated=123))
    stream = StringIO()
    dashboard(stream)
    assert "&lt;unsafe&gt;" in stream.getvalue() and "66.7%" in stream.getvalue()


def test_bad_task_does_not_block_other_tasks(monkeypatch):
    calls = []
    def bad(*a, **kw):
        calls.append(1)
        return "{}"
    monkeypatch.setattr(router, "ollama_response", bad)
    for _ in range(4):
        assert router.try_local("diagnose_failure", "fix", {"input": {
            "source_files": {"backend/main.py": "a=1"}}}, DebugDiagnosis, 7) is None
    assert len(calls) == 3
    router.try_local("analyze_requirement", "extract", {"input": {
        "requirement": "Generate a calendar"}}, RequirementAnalysisResult, 7)
    assert len(calls) == 4


def test_parallel_workers_serialize():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    start = Barrier(3)
    def request(i):
        start.wait(timeout=5)
        return queue._take(str(i), str(i), 2, 25, router.SMALL)
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert sorted(pool.map(request, range(3))) == ["run", "wait", "wait"]
