from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas.prototype import PrototypeJourney
from app.services.codegen.interactions import interaction_contract, preflight, react_controls, repair_strategy


def journey(**changes):
    return PrototypeJourney.model_validate(dict(name="Submit", criteria=[1], steps=[
        dict(action="fill", target="subject", value="Item"),
        dict(action="click", target="send"),
        dict(action="expect", target="message", value="Submission accepted")], **changes)).model_dump()


def test_control_identity_and_persistence():
    data = journey(session="anonymous", screen="Compose", start_path="/compose",
                   prerequisites=["public access"], persists_record=True,
                   after_reload=[dict(action="expect", target="history", value="Item")])
    ui = interaction_contract([data])
    assert ui["entries"][0] == dict(journey=0, session="anonymous", screen="Compose",
        start_path="/compose", first="subject", prerequisites=["public access"],
        sequence=["subject", "send", "message"], outcomes=[2], requires_write=True, reload=["history"])
    jsx = react_controls(ui)
    assert set(jsx) == {"subject", "send", "message", "history"}
    assert "Submission accepted" not in str(jsx)
    assert 'data-testid="subject"' in jsx["subject"]


@pytest.mark.parametrize("path", ["//outside", "/../outside", "https://outside", "/%2F", "/a?test=1", "/a\\b"])
def test_disallow_external_and_ambiguous_entry_paths(path):
    with pytest.raises(ValidationError):
        journey(start_path=path)


def test_preflight_binds_only_unambiguous_controls():
    contract = interaction_contract([journey()])
    path = "frontend/src/Form.tsx"
    for attrs in ('name="subject"', 'id="subject" data-testid="typo"'):
        files = {path: f'<input {attrs} /><button data-testid="send" /><output data-testid="message"/>'}
        assert not preflight(files, contract, bind=True)
        assert 'data-testid="subject"' in files[path]
        assert not preflight(files, contract)
    files = {path: '<input name="subject"/><input name="subject"/><input data-testid="message"/>'}
    before = files.copy()
    assert len(preflight(files, contract, bind=True)) == 3
    assert files == before
    assert len({repair_strategy("Timeout target=x", n) for n in range(1, 4)}) == 3


def test_component_cache_is_scoped_and_revalidated(monkeypatch):
    from app.orchestrator import components
    monkeypatch.setattr(components, "emit_event", lambda *a, **kw: None)
    cache = object.__new__(components.ComponentResults)
    cache.job = SimpleNamespace(params={})
    cache.harness = SimpleNamespace(checkpoint=lambda: None, compiler=None, versions={"prototype": 1}, mode="auto")
    cache.db = SimpleNamespace(commit=lambda: None)
    cache.previous, cache.pending = {}, {}
    calls = []

    def run(db, project, inputs):
        calls.append(1)
        return PrototypeJourney.model_validate(journey())

    agent = SimpleNamespace(task="design", stage="frontend", provider=SimpleNamespace(name="fixture"),
                            output_schema=PrototypeJourney, run=run)
    project = SimpleNamespace(id=42)
    cache.accept(agent, cache.run(agent, project, {}))
    cache.previous = cache.job.params["components"]
    cache.run(agent, project, {})
    assert len(calls) == 1
    cache.run(agent, project, {"changed": True})
    cache.run(agent, SimpleNamespace(id=43), {})
    cache.run(agent, project, {}, retry=True)
    cache.previous["design"]["value"] = {}
    cache.run(agent, project, {})
    assert len(calls) == 5
    cache.clear()
    assert "components" not in cache.job.params


def test_shared_components_and_mixed_entry_sessions(tmp_path):
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.react_app import generate_frontend_files
    from app.tools.frontend_build import build_frontend
    from app.tools.isolated import verify_application_journeys

    entities = [{"name": "Note", "table": "notes", "fields": [{"name": "body", "type": "string"}]}]
    files = {**generate_backend_files(entities, "Studio"), **generate_database_files(entities, "Studio"),
             **generate_frontend_files(entities, "Studio")}
    calc = PrototypeJourney(name="Multiply", criteria=[1], local_actions=[
        dict(button="compute", operation="product", fields=["width", "height"], result="area")],
        steps=[dict(action="fill", target="width", value="12"), dict(action="fill", target="height", value="13"),
               dict(action="click", target="compute"), dict(action="expect", target="area", value="156")]).model_dump()
    ui = interaction_contract([calc])
    assert not preflight(files, ui, bind=True)
    assert "156" not in files["frontend/src/pages/Dashboard.tsx"]
    login = "frontend/src/pages/Login.tsx"
    files[login] = files[login].replace('<Link to="/register"', '<Link data-testid="join" to="/register"')
    signup = "frontend/src/pages/Register.tsx"
    files[signup] = files[signup].replace('<Link to="/login"', '<Link data-testid="back" to="/login"')
    public = journey(session="anonymous", start_path="/login")
    public["steps"] = [dict(action="click", target="join"), dict(action="expect", target="back", value="Login")]
    for name, source in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf8")
    build = build_frontend(tmp_path)
    assert build.ok, build.output
    report = verify_application_journeys(tmp_path, [calc, public])
    assert "Multiply" in report and "Submit" in report


def test_retry_reuses_backend_and_recovers_after_noop(client, user_headers, project, monkeypatch):
    from app.agents.debugging import DebuggingAgent
    from app.agents.llm.mock_handlers import HANDLERS
    from app.tools import isolated
    from tests.test_engineering import _drive_to_approval
    backend, frontend, diagnosis = (HANDLERS[k] for k in ("design_backend", "design_frontend", "diagnose_failure"))
    checks = isolated.verify_application_journeys
    calls, repairs = [], []

    def design_backend(payload):
        calls.append("backend")
        return backend(payload)

    def design_frontend(payload):
        data = frontend(payload)
        data["edits"] = [dict(path="frontend/src/pages/EntityPage.tsx",
                              before='data-testid="af-create"', after='data-testid="wrong-id"')]
        return data

    def browser(root, journeys):
        if "wrong-id" in (root / "frontend/src/pages/EntityPage.tsx").read_text(encoding="utf8"):
            raise RuntimeError("Timeout target='af-create'")
        return checks(root, journeys)

    regenerate = DebuggingAgent.apply_fix

    def patch(self, *args, **kwargs):
        if len(repairs) == 1:
            return []  # Explicit no-op, independent of generated dependencies or metadata.
        return regenerate(self, *args, **kwargs)

    monkeypatch.setattr(DebuggingAgent, "apply_fix", patch)

    def debug(payload):
        repairs.append(payload["input"])
        result = diagnosis(payload)
        result["responsible_component"] = "frontend"
        return result

    monkeypatch.setitem(HANDLERS, "design_backend", design_backend)
    def unavailable(payload):
        raise ValueError("offline")

    monkeypatch.setitem(HANDLERS, "design_frontend", unavailable)
    monkeypatch.setitem(HANDLERS, "diagnose_failure", debug)
    monkeypatch.setattr(isolated, "verify_application_journeys", browser)
    pid = project["id"]
    _drive_to_approval(client, user_headers, pid)
    url = f"/api/projects/{pid}"
    client.post(url + "/engineering/start", headers=user_headers).raise_for_status()
    assert client.get(url + "/workflow", headers=user_headers).json()["status"] == "FAILED"
    monkeypatch.setitem(HANDLERS, "design_frontend", design_frontend)
    client.post(url + "/retry", headers=user_headers).raise_for_status()
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "COMPLETED", state.get("last_error")
    assert calls == ["backend"]
    assert len(repairs) == 2 and "no source changes" in repairs[1]["previous_rejection"]
    assert repairs[0]["summary"] != repairs[1]["summary"]


def test_compiled_dynamic_controls_preserve_exact_local_source():
    from app.services.codegen.records import parse
    from app.services.codegen.react_app import generate_frontend_files
    spec = parse("Build a parcel tracker with fields code, destination, status")
    files = generate_frontend_files(spec.entities, spec.title)
    for edit in spec.frontend_edits():
        files[edit["path"]] = edit["after"]
    ui = interaction_contract(spec.design().model_dump()["journeys"])
    before = files.copy()
    assert not preflight(files, ui, bind=True)
    assert files == before


def test_missing_entry_route_is_reported():
    contract = interaction_contract([journey(start_path="/compose")])
    files = {"frontend/src/App.tsx": '<Route path="/" /><Route path="*" />'}
    assert any("Missing entry route /compose" in s for s in preflight(files, contract))
