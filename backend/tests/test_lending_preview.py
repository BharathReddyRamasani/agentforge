"""Exercise a stateful workflow in one browser session."""
from types import SimpleNamespace

from app.agents.prototype import PrototypeImplementationAgent
from app.schemas.prototype import JourneyDesign, WorkingPrototype
from app.services.codegen.working_prototype import html_digest, render_working_prototype
from app.services.prototype_validation import validate_review_candidate


def test_checkout_rejects_duplicates_preserves_borrower_and_allows_reuse(tmp_path):
    steps = []

    def act(button, expected, **values):
        steps.extend(dict(action="fill", target=k, value=v) for k, v in values.items())
        steps.append(dict(action="click", target=button))
        steps.append(dict(action="expect", target="status", value=expected))

    act("lend", "Saved CAM-8 · Mira", tag="CAM-8", borrower="Mira")
    act("lend", "Already exists", tag=" cam-8 ", borrower="Kai")
    act("lookup", "1 result: CAM-8 · Mira", query="cam-8")
    act("check-in", "Deleted CAM-8 · Mira", query="CAM-8")
    act("lookup", "0 results", query="CAM-8")
    act("lend", "Saved CAM-8 · Kai", tag="CAM-8", borrower="Kai")
    actions = [
        dict(button="lend", fields=["tag", "borrower"], operation="add", unique_key=True),
        dict(button="lookup", fields=["query"], operation="search"),
        dict(button="check-in", fields=["query"], operation="delete"),
    ]
    journey = dict(name="Checkout and return", criteria=[1], steps=steps,
                   local_actions=[dict(**a, result="status", collection="Loans") for a in actions])
    journeys = JourneyDesign(journeys=[journey]).model_dump()["journeys"]
    screens = [dict(name="Loans", title="Loans")]
    author = PrototypeImplementationAgent(SimpleNamespace(name="free_pool"))
    source = author.implement(None, None, dict(project_name="Studio", prototype_scope=dict(screens=screens),
                                               journeys=journeys))
    html = render_working_prototype("Studio", source)
    path = tmp_path / "index.html"
    path.write_text(html, encoding="utf8")
    spec = WorkingPrototype(app_name="Studio", screens=screens, journeys=journeys,
                            acceptance_criteria=["Prevent double booking"], source=source, html_sha256=html_digest(html))
    report = validate_review_candidate(path, spec.model_dump())
    assert report.verdict == "pass", report.summary()


def test_generated_loan_api_enforces_unique_tag():
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.schemas.database import EntityDef
    from app.tools.isolated import run_isolated

    entity = EntityDef(name="Loan", fields=[dict(name="tag", unique_key=True), dict(name="borrower")])
    entities = [entity.model_dump()]
    files = {**generate_database_files(entities, "Studio"), **generate_backend_files(entities, "Studio")}
    from app.services.codegen.tests_gen import generate_tests_files
    files.update(generate_tests_files(entities, "Studio"))
    files["tests/test_loans.py"] = """
from fastapi.testclient import TestClient
from main import app

def test_loans():
    with TestClient(app) as client:
        user = dict(name="Studio", email="studio@example.org", password="longpassword123")
        client.post("/api/auth/register", json=user).raise_for_status()
        token = client.post("/api/auth/login", json=user).json()["access_token"]
        client.headers.update({"Authorization": "Bearer " + token})
        def checkout(tag):
            return client.post("/api/loans", json={"tag": tag, "borrower": "Mira"})

        first = checkout("CAM-8")
        assert first.status_code == 201
        assert checkout(" cam-8 ").status_code == 409
        assert checkout("  ").status_code == 422
        second = checkout("CAM-9")
        assert second.status_code == 201
        path = "/api/loans/" + str(second.json()["id"])
        assert client.put(path, json={"tag":"CAM-8","borrower":"Ana"}).status_code == 409
        assert client.get(path).json()["tag"] == "CAM-9"
        assert client.delete("/api/loans/" + str(first.json()["id"])).status_code == 204
        assert checkout("CAM-8").status_code == 201
"""
    assert "8 passed" in run_isolated("tests", {"files": files}, timeout=90)
    assert "CREATE UNIQUE INDEX" in files["database/schema.sql"]


def test_planning_structured_samples_preserve_values():
    import json
    import pytest
    from app.schemas.plan import PrototypeScope

    scope = dict(screens=[{"name": "Loans"}], acceptance_criteria=["Track loans"])
    sample = {"tag": "CAM-8", "borrower": "Mira", "returned": False, "notes": None}
    rows = PrototypeScope(**scope, representative_data=[sample, ["Tripod", 4], "Desk", 0]).representative_data
    assert json.loads(rows[0]) == sample
    assert json.loads(rows[1]) == ["Tripod", 4]
    assert rows[2:] == ["Desk", "0"]
    for row in [None, " ", {}, [], False]:
        with pytest.raises(ValueError):
            PrototypeScope(**scope, representative_data=[row])


def test_compiled_duplicate_keeps_form_and_persists_correction(tmp_path):
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.react_app import generate_frontend_files
    from app.tools.frontend_build import build_frontend
    from app.tools.isolated import verify_application_journeys

    entities = [dict(name="Loan", fields=[dict(name="asset_id", unique_key=True), dict(name="borrower")])]
    files = {**generate_database_files(entities, "Studio"), **generate_backend_files(entities, "Studio"),
             **generate_frontend_files(entities, "Studio", "Camera loans")}
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf8")
    build = build_frontend(tmp_path)
    assert build.ok, build.output

    def step(action, target, value=""):
        return dict(action=action, target=target, value=value)

    journey = dict(name="Correct a duplicate", persists_record=True, steps=[
        step("click", "af-entity-loan"), step("click", "af-create"), step("fill", "af-field-asset_id", "CAM-8"),
        step("fill", "af-field-borrower", "Mira"), step("click", "af-save"), step("expect", "af-rows", "Mira"),
        step("click", "af-create"), step("fill", "af-field-asset_id", "cam-8"), step("fill", "af-field-borrower", "Kai"),
        step("click", "af-save"), step("expect", "af-form-error", "Already exists"),
        step("fill", "af-field-asset_id", "CAM-9"), step("click", "af-save"), step("expect", "af-rows", "Kai")
    ], after_reload=[step("click", "af-entity-loan"), step("expect", "af-rows", "CAM-9"), step("expect", "af-rows", "Kai")])
    assert journey["name"] in verify_application_journeys(tmp_path, [journey])


def test_sample_context_and_preview_storage_guard():
    import json
    from pathlib import Path
    import pytest
    from app.agents.prototype import PreviewBehavior, sample_context

    case = json.loads(Path(__file__).with_name("lending_case.json").read_text(encoding="utf8"))
    hints = sample_context(case["scope"], case["journeys"])
    assert hints[1]["matching_plan_samples"] == ["Camera asset tag: CAM-002, Borrower: Bob"]
    for call in ["window.localStorage.getItem('loans')", "sessionStorage.clear()", "indexedDB.open('data')"]:
        with pytest.raises(ValueError, match="storage is blocked"):
            PreviewBehavior(javascript=call)
    assert PreviewBehavior(javascript="const rows = preview.records.slice();")


def test_script_envelope_repair_preserves_regex_and_rejects_partial_json():
    import pytest
    from app.agents.llm.base import BaseLLMProvider, LLMValidationError
    from app.agents.prototype import PreviewBehavior

    class ScriptProvider(BaseLLMProvider):
        def complete(self, *args, **kwargs):
            return self.reply

    provider = ScriptProvider()
    args = ("Author", {"input": {"requested_component": "javascript"}},
            PreviewBehavior, "implement_working_prototype", 0)
    provider.reply = r'{"javascript":"const pattern = /CAM-\d+\s*/; const label = \"tag\";"}'
    result, _ = provider.complete_json(*args)
    assert result.javascript == r'const pattern = /CAM-\d+\s*/; const label = "tag";'
    provider.reply = r'{"javascript":"const pattern = /CAM-\d+/'
    with pytest.raises(LLMValidationError):
        provider.complete_json(*args)

def test_script_provider_without_native_json_preserves_javascript():
    from app.agents.llm.base import BaseLLMProvider
    from app.agents.prototype import PreviewBehavior

    script = 'const loan = {"tag":"CAM-8"}; preview.render([loan.tag]);'

    class ScriptProvider(BaseLLMProvider):
        def complete(self, system, user, **kwargs):
            assert "one fenced javascript block" in user
            assert "Return ONLY one JSON object" not in user
            return "```javascript\n" + script + "\n```"

    result, _ = ScriptProvider().complete_json("Author", {"input": {"requested_component": "javascript"}},
                                               PreviewBehavior, "implement_working_prototype", 0)
    assert result.javascript == script


def test_checkout_uses_plan_data_without_copying_expected_answers(tmp_path):
    import json
    from pathlib import Path
    from app.services.codegen.checkout import checkout

    case = json.loads(Path(__file__).with_name("lending_case.json").read_text(encoding="utf8"))
    scope = case["scope"]
    scope["representative_data"] = [
        '{"equipment_code":"BIKE-12","member":"Kai"}',
        '{"equipment_code":"BIKE-17","member":"Indra"}',
    ]
    journeys = case["journeys"]
    for journey in journeys:
        for step in journey["steps"] + journey["after_reload"]:
            if step["action"] == "expect":
                step["value"] = "unrelated assertion"
            elif step["action"] == "fill":
                step["value"] = step["value"].replace("CAM-001", "BIKE-12")
    inputs = dict(project_name="Bike library", prototype_scope=scope, journeys=journeys)
    controls = {step["target"] for j in journeys for step in j["steps"] + j["after_reload"]}
    assert checkout(inputs, controls)["initial"] == [["BIKE-17", "Indra"]]
    assert checkout(inputs, controls | {"approve-payment"}) is None
    source = PrototypeImplementationAgent(SimpleNamespace(name="free_pool")).implement(None, None, inputs)
    assert "unrelated assertion" not in source.javascript
    assert "BIKE-12" not in source.javascript
    assert "Indra" in source.javascript


def test_script_cannot_replace_navigation_with_body_fallback():
    import pytest
    from app.agents.prototype import PreviewBehavior

    with pytest.raises(ValueError, match="navigation shell"):
        PreviewBehavior(javascript="const host = document.getElementById('missing') || document.body;")


def test_reference_samples_stay_out_of_loan_state():
    from app.services.codegen.checkout import checkout_design
    from tests.test_lending_live import BRIEF
    scope = dict(screens=[{"name": "Loans"}], representative_data=["<img src=x> unfinished sample"])
    inputs = dict(requirement=BRIEF, prototype_scope=scope, project_name="Item tracker")
    design = checkout_design(inputs, ["Lend, search and return by tag"])
    source = PrototypeImplementationAgent(SimpleNamespace(name="free_pool")).implement(
        None, None, {**inputs, **design.model_dump()})
    assert "reference only" in source.markup and "&lt;img src=x&gt;" in source.markup
    assert "<img src=x>" not in source.markup
    assert checkout_design(inputs, ["Search by tag using preloaded samples"]) is None
    assert checkout_design(inputs, ["Return by tag with payment"]) is None
    assert checkout_design(inputs, ["Synchronize loan changes in two tabs"]) is None
