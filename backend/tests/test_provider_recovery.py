import httpx
import pytest

from app.agents.llm.base import LLMAPIError, LLMRequestError
from app.agents.llm.http import post_json
from app.agents.llm.resilience import circuits
from app.agents.llm.mock import MockLLMProvider
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.project import WorkflowJob
from app.workers.jobs import dispatch
from tests.conftest import submit_requirement


def test_circuit_respects_retry_after_and_one_probe(monkeypatch):
    calls = []

    def handle(request):
        calls.append(1)
        return httpx.Response(503, headers={"Retry-After": "90"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        for _ in range(2):
            with pytest.raises(LLMAPIError) as caught:
                post_json("https://example.invalid", headers={}, payload={}, timeout=1,
                          max_retries=2, provider="example", model="test", client=client)
            assert caught.value.details["retry_after"] == 90
    assert len(calls) == 1
    key = next(iter(circuits.states))
    circuits.states[key][0] = 0
    probe = circuits.enter("example", "test", "https://example.invalid", {})
    with pytest.raises(LLMAPIError):
        circuits.enter("example", "test", "https://example.invalid", {})
    circuits.finish(probe, None)
    assert not circuits.states


def test_permanent_error_never_retried():
    calls = []

    def handle(request):
        calls.append(1)
        return httpx.Response(400)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(LLMRequestError):
            post_json("https://example.invalid", headers={}, payload={}, timeout=1,
                      max_retries=2, provider="example", model="test", client=client)
    assert len(calls) == 1 and not circuits.states


@pytest.mark.parametrize("outcome", ["success", "cancel", "exhausted"])
def test_durable_provider_wait(client, project, user_headers, monkeypatch, outcome):
    monkeypatch.setattr(settings, "provider_recovery_attempts", 1)
    pid = project["id"]
    url = f"/api/projects/{pid}"
    submit_requirement(client, user_headers, pid)
    calls = []
    original = MockLLMProvider.complete_json

    def flaky(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 1 or outcome == "exhausted":
            raise LLMAPIError("provider down", provider="example")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(MockLLMProvider, "complete_json", flaky)
    assert client.post(url + "/requirements/analyze", headers=user_headers).status_code == 202
    def status():
        return client.get(url + "/workflow", headers=user_headers).json()
    state = status()
    assert state["provider_wait"]["attempt"] == 1
    lease = state["active_job"]
    dispatch(lease)
    assert len(calls) == 1
    if outcome == "cancel":
        assert client.post(url + "/cancel", headers=user_headers).status_code == 200
    else:
        with SessionLocal() as db:
            job = db.get(WorkflowJob, lease)
            job.params = {**job.params, "provider_wait": {**job.params["provider_wait"], "until": 0}}
            db.commit()
    dispatch(lease)
    dispatch(lease)
    state = status()
    assert not state["active_job"] and not state["provider_wait"]
    assert state["status"] == {"success": "PLANNING", "cancel": "CANCELLED", "exhausted": "FAILED"}[outcome]
    assert len(calls) == (1 if outcome == "cancel" else 2)


def test_saved_browser_repair_resumes_once(client, project, user_headers, monkeypatch, tmp_path):
    from app.agents.prototype import PrototypeAgent, PrototypeImplementationAgent
    from app.models.artifacts import PlanVersion, Prototype, RequirementVersion
    from app.models.project import Project, ProjectStatus
    from app.orchestrator.state import get_or_create_workflow
    from app.schemas.prototype import WorkingPrototype
    from app.services import prototype_validation as checks

    pid = project["id"]
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    spec = WorkingPrototype.model_validate(dict(
        app_name="Catalog", screens=[dict(name="catalog", title="Catalog")],
        acceptance_criteria=["Search"], source=dict(markup="initial", css="body{}", javascript="void 0"),
        journeys=[dict(name="Search", criteria=[1], steps=[
            dict(action="click", target="search"), dict(action="expect", target="result", value="Product")])]))
    with SessionLocal() as db:
        item = db.get(Project, pid)
        item.status = ProjectStatus.PROTOTYPE_BUILDING
        wf = get_or_create_workflow(db, item)
        wf.job_id = "saved-repair"
        db.add_all([RequirementVersion(project_id=pid, version=1, content="Search", analysis={}),
                    PlanVersion(project_id=pid, version=1, plan={"prototype_scope": {}}),
                    WorkflowJob(lease=wf.job_id, project_id=pid, kind="prototype", status="pending")])
        db.commit()
    builds, repairs = [], []

    def build(*args, **kwargs):
        builds.append(1)
        return spec, str(tmp_path / str(pid) / "prototype/v1/index.html")

    def repair(self, db, project, inputs):
        repairs.append(inputs["previous_source"]["markup"])
        if len(repairs) == 2:
            raise LLMAPIError("temporary outage", provider="test")
        return spec.source.model_copy(update={"markup": "first" if len(repairs) == 1 else "ready"})

    def validate(path, data):
        return checks.ValidationReport("pass" if data["source"]["markup"] == "ready" else "fail")

    monkeypatch.setattr(PrototypeAgent, "build", build)
    monkeypatch.setattr(PrototypeImplementationAgent, "implement", repair)
    monkeypatch.setattr(checks, "validate_review_candidate", validate)
    dispatch("saved-repair")
    with SessionLocal() as db:
        job = db.get(WorkflowJob, "saved-repair")
        assert job.status == "waiting" and job.params["repairs_done"] == 1
        job.params = {**job.params, "provider_wait": {**job.params["provider_wait"], "until": 0}}
        db.commit()
    dispatch("saved-repair")
    with SessionLocal() as db:
        assert db.query(Prototype).filter_by(project_id=pid).one().status == "ready"
        assert db.get(Project, pid).status == ProjectStatus.AWAITING_REVIEW
    assert builds == [1] and repairs == ["initial", "first", "first"]


def test_pool_timeout_allows_one_recovery(client, project, user_headers, monkeypatch):
    from app.agents.llm.base import LLMTimeoutError
    monkeypatch.setattr(settings, "provider_recovery_attempts", 3)
    pid = project["id"]
    url = f"/api/projects/{pid}"
    submit_requirement(client, user_headers, pid)
    calls = []

    def timeout(self, *args, **kwargs):
        calls.append(1)
        raise LLMTimeoutError("pool timed out", provider="test", details={"pool_timeout": True, "attempts": 3})

    monkeypatch.setattr(MockLLMProvider, "complete_json", timeout)
    assert client.post(url + "/requirements/analyze", headers=user_headers).status_code == 202
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["provider_wait"]["limit"] == 1
    lease = state["active_job"]
    with SessionLocal() as db:
        job = db.get(WorkflowJob, lease)
        job.params = {**job.params, "provider_wait": {**job.params["provider_wait"], "until": 0}}
        db.commit()
    dispatch(lease)
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "FAILED" and len(calls) == 2 and not state["provider_wait"]


def test_split_journey_resumes_saved_group(monkeypatch):
    from types import SimpleNamespace
    from app.agents.prototype import JourneyAgent
    from app.agents.llm.base import LLMTimeoutError, LLMValidationError

    job = SimpleNamespace(params={})
    db = SimpleNamespace(commit=lambda: None)
    agent = JourneyAgent(MockLLMProvider())
    calls = []

    def run(db, project, inputs):
        ids = list(inputs["numbered_criteria"])
        calls.append(ids)
        if len(ids) > 1:
            raise LLMValidationError("invalid")
        if len(calls) == 3:
            raise LLMTimeoutError("slow")
        return agent.output_schema.model_validate({"name": "Save", "criteria": ids, "steps": [
            {"action": "click", "target": "save"}, {"action": "expect", "target": "status", "value": "Saved"}]})

    monkeypatch.setattr(agent, "run", run)
    with pytest.raises(LLMTimeoutError):
        agent.design(db, None, {}, ["A", "B"], job=job)
    job.params["timeout_recovered"] = True
    result = agent.design(db, None, {}, ["A", "B"], job=job)
    assert calls == [[1, 2], [1], [2], [2]]
    assert [j.criteria for j in result.journeys] == [[1], [2]]


def test_deadline_cancels_slow_response(monkeypatch):
    import asyncio
    import time
    from app.agents.llm.http import _bounded_post
    closed = []

    async def slow(self, *args, **kwargs):
        try:
            while True:
                await asyncio.sleep(.01)
        finally:
            closed.append(True)

    monkeypatch.setattr(httpx.AsyncClient, "post", slow)
    async def exercise():
        with pytest.raises(httpx.ReadTimeout):
            await _bounded_post("https://example.invalid", {}, {}, 90, time.monotonic() + 1)
    asyncio.run(exercise())
    assert closed == [True]


def test_source_timeout_resumes_only_unfinished_component(monkeypatch):
    from types import SimpleNamespace
    from app.agents.prototype import PrototypeImplementationAgent
    from app.agents.llm.base import LLMTimeoutError
    from app.schemas.prototype import PrototypeSource

    job = SimpleNamespace(params={})
    db = SimpleNamespace(commit=lambda: None)
    calls = []
    components = {"markup": "<main>Tasks</main>", "css": "main{display:block}", "javascript": "void 0;"}
    def generate(self, db, project, inputs):
        field = inputs["requested_component"]
        calls.append(field)
        if field == "javascript":
            assert inputs["completed_components"] == {"markup": components["markup"]}
            if len(calls) == 2:
                raise LLMTimeoutError("timeout")
        return self.output_schema.model_validate({field: components[field]})
    monkeypatch.setattr(PrototypeImplementationAgent, "run", generate)
    def build():
        agent = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
        try:
            return agent.implement(db, None, {}, job=job)
        finally:
            assert agent.output_schema is PrototypeSource

    with pytest.raises(LLMTimeoutError):
        build()
    assert set(job.params["source_parts"]) == {"markup"}
    result = build()
    assert result.markup == components["markup"] and result.javascript == components["javascript"]
    assert ".grid" in result.css
    assert calls == ["markup", "javascript", "javascript"]


@pytest.mark.parametrize("status,versions,should_resume", [
    ("failed", [1, 1], True), ("interrupted", [1, 1], True), ("failed", [1, 2], False),
])
def test_manual_retry_pins_journeys_to_versions(client, project, user_headers, monkeypatch, status, versions, should_resume):
    from app.api import projects
    from app.models.artifacts import PlanVersion, RequirementVersion
    from app.models.project import Project, ProjectStatus

    pid = project["id"]
    with SessionLocal() as db:
        db.get(Project, pid).status = ProjectStatus.FAILED
        db.add_all([RequirementVersion(project_id=pid, version=1, content="Search", analysis={}),
                    PlanVersion(project_id=pid, version=1, plan={"prototype_scope": {}}),
                    WorkflowJob(lease="failed-source", project_id=pid, kind="prototype", status=status,
                                params={"prototype_inputs": versions, "provider_recoveries": 1,
                                        "timeout_recovered": True, "journey_design": {"journeys": ["sample"]},
                                        "source_parts": {"markup": "<main>Tasks</main>"}})])
        db.commit()
    resumed = {}
    def capture(db, project, kind, params, force):
        assert kind == "prototype"
        resumed.update(params)
    monkeypatch.setattr(projects, "_trigger", capture)
    assert client.post(f"/api/projects/{pid}/retry", headers=user_headers).status_code == 202
    assert set(resumed) == ({"prototype_inputs", "journey_design", "source_parts"} if should_resume else set())


def test_local_prototype_styles_restrict_theme_values():
    from app.services.codegen.working_prototype import prototype_styles
    css = prototype_styles({"primary_color": "#012345", "accent_color": "</style><script>", "background_color": "#000000"})
    assert "--brand:#012345" in css and "--ink:#fff" in css
    assert "<" not in css and "@media" in css


def test_duplicate_and_wrong_controls_rejected_before_script(monkeypatch):
    from types import SimpleNamespace
    from pydantic import ValidationError
    from app.agents.prototype import PrototypeImplementationAgent, _markup_schema

    schema = _markup_schema({"title": {"fill"}, "post": {"click"}})
    with pytest.raises(ValidationError, match="exactly one"):
        schema(markup='<input data-testid="title"><button data-testid="title"></button>')
    with pytest.raises(ValidationError, match="textarea"):
        schema(markup='<button data-testid="title"></button><button data-testid="post"></button>')

    calls = []
    agent = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    def run(db, project, inputs):
        field = inputs["requested_component"]
        calls.append(field)
        if field == "markup":
            assert "journeys" not in inputs
            assert "sample title" not in str(inputs)
            return agent.output_schema(markup='<input data-testid="title"><button data-testid="post"></button>')
        return agent.output_schema(javascript="""document.querySelector('[data-testid="post"]').onclick = () => {
            document.querySelector('[data-testid="title"]').value = '';
        };""")
    monkeypatch.setattr(agent, "run", run)
    agent.implement(None, None, {"journeys": [{"steps": [
        {"target": "title", "action": "fill", "value": "sample title"}, {"target": "post", "action": "click"}]}]})
    assert calls == ["markup", "javascript"]


def test_timeout_recovery_requires_new_durable_progress(monkeypatch):
    from types import SimpleNamespace
    from app.orchestrator import recovery
    from app.agents.llm.base import LLMTimeoutError
    monkeypatch.setattr(settings, "provider_recovery_attempts", 2)
    monkeypatch.setattr(recovery, "emit_event", lambda *a, **kw: None)
    db = SimpleNamespace(refresh=lambda x: None)
    wf = SimpleNamespace(job_id="lease",cancel_requested=False)
    job = SimpleNamespace(kind="prototype",params={},lease="lease",project_id=1)
    error = LLMTimeoutError("timeout", details={"pool_timeout":True})
    assert recovery.schedule(db, wf, job, error, release=True)
    assert not recovery.schedule(db, wf, job, error, release=True)
    job.params["journey_design"] = {"journeys":[{}]}
    assert recovery.schedule(db, wf, job, error, release=True)
    job.params["behavior_parts"] = {"save":"saved"}
    assert not recovery.schedule(db, wf, job, error, release=True)
