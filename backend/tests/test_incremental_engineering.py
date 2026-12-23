from types import SimpleNamespace as Obj

import pytest

from app.agents.llm import free
from app.agents.llm.base import LLMTimeoutError
from app.core.config import settings
from app.orchestrator import recovery
from app.orchestrator.generation import generate, groups_for
from app.schemas.engineering import BackendImplementationResult, FrontendImplementationResult, SourceEdit
from app.services.codegen.source_edits import apply_edits


def cache():
    return Obj(job=Obj(params={}), harness=Obj(checkpoint=lambda: None), db=Obj(commit=lambda: None))


def agent(stage, run):
    schema = FrontendImplementationResult if stage == "frontend" else BackendImplementationResult
    return Obj(stage=stage, task="design_" + stage, provider=Obj(name="free_pool"), output_schema=schema, run=run)


def test_incremental_first_request_and_multiple_recoveries():
    path = "backend/main.py"
    seed = {path: "".join(f"{name} = 0\n" for name in "abcd")}
    data = {"source_files": seed, "approved_prototype": {"journeys": [{"name": x} for x in "abcd"]},
            "requirement": "x" * 25000}
    calls = []
    state = cache()

    def run(db, project, inputs):
        journey, = inputs["approved_prototype"]["journeys"]
        name = journey["name"]
        calls.append(name)
        if name in "bd" and calls.count(name) == 1:
            raise LLMTimeoutError("offline")
        source = "missing" if name == "c" and calls.count(name) == 1 else name + " = 0"
        if name == "c" and calls.count(name) == 2:
            assert "edit_error" in inputs
        return BackendImplementationResult(edits=[SourceEdit(path=path, before=source, after=name + " = 1")])

    for expected in (1, 3):
        with pytest.raises(LLMTimeoutError):
            generate(state, agent("backend", run), None, data, seed, "key")
        assert len(state.job.params["generation_part"]["parts"]) == expected
    fresh = cache()
    fresh.previous_part = state.job.params["generation_part"]
    result = generate(fresh, agent("backend", run), None, data, seed, "key")
    assert calls == list("abbccdd")
    assert apply_edits(seed, result.edits, "backend")[path] == seed[path].replace("0", "1")
    assert seed[path].count("0") == 4
    generate(fresh, agent("backend", run), None, data, seed, "other-version")
    assert calls[-4:] == list("abcd")


def test_long_single_flow_keeps_all_steps():
    steps = [{"action": action} for action in ["fill", "fill", "click", "expect"] * 2]
    original = {"steps": steps, "after_reload": [{"action": "expect"}]}
    first, last = groups_for([original])
    assert first[0]["steps"] + last[0]["steps"] == steps
    assert not first[0]["after_reload"] and last[0]["after_reload"] == original["after_reload"]
    assert len(groups_for([original] * 16)) == 1
    assert len(groups_for([{**original, "screen": str(i)} for i in range(16)])) == 4


def test_bounded_code_deferral(monkeypatch):
    monkeypatch.setattr(settings, "provider_recovery_attempts", 3)
    monkeypatch.setattr(recovery, "emit_event", lambda *a, **kw: None)
    monkeypatch.setattr(recovery, "recovery_delay", lambda *a: 1)
    wf = Obj(job_id="j", cancel_requested=False)
    job = Obj(kind="engineering", params={"active_task_id": "frontend"}, lease="j", project_id=1)
    error = LLMTimeoutError("slow", details={"pool_timeout": True})
    db = Obj(refresh=lambda *a: None)
    assert recovery.schedule(db, wf, job, error, release=True)
    now = recovery.time.time()
    assert recovery.schedule(db, wf, job, error, release=True)
    assert job.params["provider_wait"]["until"] >= now + settings.free_timeout_cooldown_seconds
    assert not recovery.schedule(db, wf, job, error, release=True)
    job.params["generation_part"] = {"stage": "frontend", "fingerprint": "v", "parts": [{}]}
    assert recovery.schedule(db, wf, job, error, release=True)
    assert not recovery.schedule(db, wf, job, error, release=True)


def test_recent_success_moves_eligible_route_up():
    routes = [Obj(name=p, model=m, api_key="fixture", base_url="https://invalid") for p, m in (free.FLINT, free.GEMINI_ALT)]
    for _ in range(3):
        free.record_health(routes[1], 4, False, "design_backend")
    assert free.rank(routes, "design_backend")[0] == routes[1]
    assert free.rank(routes, "design_frontend")[0] == routes[0]


def test_incremental_frontend_build_and_browser(tmp_path):
    from app.services.codegen.react_app import generate_frontend_files
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.tools.frontend_build import build_frontend
    from app.tools.isolated import verify_application_journeys

    entities = [{"name": "Note", "table": "notes", "fields": [{"name": "text", "type": "string"}]}]
    seed = generate_frontend_files(entities, "Studio")
    path = "frontend/src/pages/Dashboard.tsx"
    journeys = [
        dict(name="Product", local_actions=[dict(button="multiply", operation="product", fields=["x", "y"], result="amount")],
             steps=[dict(action="fill", target="x", value="6"), dict(action="fill", target="y", value="7"),
                    dict(action="click", target="multiply"), dict(action="expect", target="amount", value="42")]),
        dict(name="Browse", steps=[dict(action="click", target="show"),
                                   dict(action="expect", target="summary", value="Ready")])]
    data = {"approved_prototype": {"journeys": journeys}, "source_files": seed, "requirement": "x" * 25000}
    calls = []

    def run(db, project, inputs):
        calls.append(inputs)
        assert "ApprovedCalculations" in inputs["source_files"][path]
        assert "frontend/src/api/client.ts" not in inputs["source_files"]
        assert inputs["approved_prototype"]["journeys"] == journeys[1:]
        return FrontendImplementationResult(edits=[SourceEdit(path=path, before="<ApprovedCalculations />",
                                                              after='<button data-testid="show" onClick={() => setVisible(true)}>Show</button><output data-testid="summary">{visible ? "Ready" : ""}</output><ApprovedCalculations />'),
            SourceEdit(path=path, before="export default function Dashboard() {",
                       after="export default function Dashboard() { const [visible, setVisible] = useState(false);")])

    result = generate(cache(), agent("frontend", run), None, data, seed, "key")
    assert len(calls) == 1
    files = apply_edits(seed, result.edits, "frontend/src")
    files.update(generate_database_files(entities, "Studio"))
    files.update(generate_backend_files(entities, "Studio"))
    for name, text in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf8")
    build = build_frontend(tmp_path)
    assert build.ok, build.output
    assert "Product" in verify_application_journeys(tmp_path, journeys)


def test_later_component_cannot_remove_an_earlier_control():
    page = "frontend/src/pages/View.tsx"
    seed = {page: "export default function View() {return <div></div>}"}
    journeys = [{"steps": [{"action": "click", "target": key}]} for key in ("first", "second")]
    data = {"approved_prototype": {"journeys": journeys}, "source_files": seed, "requirement": "x" * 25000}
    calls = []

    def run(db, project, inputs):
        key = inputs["approved_prototype"]["journeys"][0]["steps"][0]["target"]
        calls.append(key)
        old = inputs["source_files"][page]
        if len(calls) == 2:
            new = old.replace("first", "second")
        else:
            if len(calls) == 3:
                assert "first" in inputs["edit_error"]
            new = old.replace("</div>", f'<button data-testid="{key}">Open</button></div>')
        return FrontendImplementationResult(edits=[SourceEdit(path=page, before=old, after=new)])

    result = generate(cache(), agent("frontend", run), None, data, seed, "key")
    assert calls == ["first", "second", "second"]
    assert apply_edits(seed, result.edits, "frontend/src")[page].count("data-testid") == 2
