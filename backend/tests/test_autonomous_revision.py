"""Fresh users exercise revision design, regeneration and validation through the API."""
import os
import pytest

from app.agents.llm.mock import MockLLMProvider
from app.agents.prototype import PrototypeAgent, interaction_gaps
from app.schemas.prototype import JourneyDesign
from tests.conftest import submit_requirement

REQUEST = "Build a rehearsal room desk. Let a musician view the available rooms by clicking Show rooms. Include Studio A."
CHANGE = "Let users choose a time slot for Studio A, confirm their booking and cancel it. Offer 09:00 and 14:00."


def enter_review(client, headers, name, request, feedback):
    project = client.post("/api/projects", headers=headers, json={"name": name}).raise_for_status().json()
    base = f"/api/projects/{project['id']}"
    submit_requirement(client, headers, project["id"], request)
    for endpoint in ("requirements/analyze", "planning", "prototype/generate", "prototype/feedback"):
        body = {"feedback": feedback} if endpoint.endswith("feedback") else {}
        client.post(base + "/" + endpoint, headers=headers, json=body).raise_for_status()
        state = client.get(base + "/workflow", headers=headers).raise_for_status().json()
        if os.getenv("VERIFY_LIVE_REVISION") == "1":
            # The synchronous test worker has no scheduler to wake delayed jobs.
            import time
            from app.workers.jobs import dispatch
            for _ in range(3):
                wait = state.get("provider_wait")
                if not wait:
                    break
                time.sleep(max(0, wait["until"] - time.time()) + 0.1)
                dispatch(state["active_job"])
                state = client.get(base + "/workflow", headers=headers).raise_for_status().json()
        print(endpoint, state["status"], flush=True)
        assert state["status"] != "FAILED", state.get("last_error")
        if "prototype" in endpoint:
            assert state["status"] == "AWAITING_REVIEW"
            proto = client.get(base + "/prototype", headers=headers).raise_for_status().json()
            assert proto["validation"]["verdict"] == "pass"
    assert proto["version"] == 2
    assert [p["version"] for p in client.get(base + "/prototype/versions", headers=headers).json()] == [1, 2]
    return proto["spec"]


def booking():
    return dict(name="Reserve a room", criteria=[1], steps=[
        dict(action="select", target="time-slot", value="14:00", choices=["09:00", "14:00"]),
        dict(action="click", target="reserve"),
        dict(action="expect", target="confirmation", value="Booked 14:00"),
        dict(action="click", target="cancel"),
        dict(action="expect", target="confirmation", value="Cancelled 14:00")],
        local_actions=[dict(button=key, operation=key, fields=["time-slot"], result="confirmation")
                       for key in ("reserve", "cancel")])


def test_unrelated_selector_does_not_verify_booking():
    j = booking()
    j["steps"][0] = dict(action="select", target="status", value="Pending", choices=["Pending","Done"])
    j["local_actions"] = []
    assert interaction_gaps({"feedback": CHANGE}, JourneyDesign(journeys=[j]))


@pytest.mark.parametrize("schedule", [True, False])
def test_new_account_auto_revision(monkeypatch, client, user_headers, schedule):
    from app.agents import base
    from app.agents.llm.mock_handlers import HANDLERS
    class Fixture(MockLLMProvider):
        name = "free_pool"
    get = base.get_llm_provider
    monkeypatch.setattr(base, "get_llm_provider", lambda agent_name: Fixture() if agent_name == PrototypeAgent.name else get(agent_name))
    designs, scripts = [], []
    def design(payload):
        i = payload["input"]
        designs.append(i)
        first = dict(name="List options", criteria=list(i["numbered_criteria"]), steps=[
            dict(action="click", target="list"), dict(action="expect", target="results", value="Studio A" if schedule else "Amber")])
        all_cases = [first]
        if i.get("missing_interactions"):
            if schedule:
                all_cases.append(booking())
            else:
                all_cases.append(dict(name="Filter stock", criteria=[1], steps=[
                    dict(action="fill", target="query", value="Blue"),
                    dict(action="click", target="filter"),
                    dict(action="expect", target="filtered-list", value="Blue")]))
        return {"journeys": all_cases} if len(first["criteria"]) > 1 else first
    def implement(payload):
        i = payload["input"]
        scripts.append(i)
        code = """const stock = ['Amber','Blue'];
        preview.get('list').onclick = () => preview.render(stock);"""
        if schedule:
            code = """preview.get('list').onclick = () => preview.render(['Studio A']);"""
        elif i.get("repair_strategy") == "rebuild":
            assert "previous_source" not in i
            code += """preview.get('filter').onclick = () => preview.render(stock.filter(
                        x => x.includes(preview.get('query').value)));"""
        return {"javascript": code}
    monkeypatch.setitem(HANDLERS, "design_prototype_journeys", design)
    monkeypatch.setitem(HANDLERS, "implement_working_prototype", implement)
    request = REQUEST if schedule else "Show stock colors Amber and Blue in a stock list."
    feedback = CHANGE if schedule else "Add a filter for inventory colors."
    spec = enter_review(client, user_headers, "Studio" if schedule else "Stock", request, feedback)
    assert len(designs) == 3 and designs[-1]["missing_interactions"]
    assert len(spec["journeys"]) == 2
    if not schedule:
        assert [i.get("repair_strategy") for i in scripts[-2:]] == ["patch","rebuild"]
        assert all(i.get("feedback") == feedback for i in scripts[-2:])


@pytest.mark.skipif(os.getenv("VERIFY_LIVE_REVISION") != "1", reason="uses real free accounts and Docker")
def test_live_fresh_revision(client, user_headers, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "llm_free_only", True)
    monkeypatch.setattr(settings, "app_env", "development")
    spec = enter_review(client, user_headers, "Rehearsal rooms", REQUEST, CHANGE)
    assert not interaction_gaps({"feedback": CHANGE}, JourneyDesign(journeys=spec["journeys"]))


def test_single_script_literal_newlines_are_reencoded_without_accepting_truncation():
    import json
    from app.agents.llm.base import _repair_script_escapes
    raw = '{"javascript":"const rows = [];\npreview.render(rows);"}'
    assert json.loads(_repair_script_escapes(raw))["javascript"] == 'const rows = [];\npreview.render(rows);'
    for bad in [raw[:-1], raw.replace("rows", "\x00"), raw[:-1]+',"extra":true}']:
        assert _repair_script_escapes(bad) == bad


def test_reject_repeated_revision_when_change_is_ignored(monkeypatch):
    from app.agents.prototype import JourneyAgent
    from app.agents.llm.base import LLMValidationError
    agent = JourneyAgent(MockLLMProvider())
    old = JourneyDesign(journeys=[booking()])
    calls = []
    def ignored(db, project, inputs, criteria, **kwargs):
        calls.append(inputs)
        return old
    monkeypatch.setattr(agent, "_design", ignored)
    with pytest.raises(LLMValidationError, match="repeat"):
        agent.design(None, None, {"feedback":"Add a filter by location",
                     "previous_journeys":old.model_dump()["journeys"]}, ["Book"])
    assert len(calls) == 2 and calls[-1]["missing_interactions"]
    assert not interaction_gaps({"feedback":"Use a lighter background", "previous_journeys":old.model_dump()["journeys"]}, old)


def test_invalid_binding_informs_next_provider(monkeypatch):
    from app.agents.llm.factory import FreePool
    from app.agents.llm.base import LLMValidationError
    from app.agents.llm import free
    from types import SimpleNamespace
    monkeypatch.setattr(free, "rank", lambda routes, task: routes)
    def invalid(*args, **kwargs):
        raise LLMValidationError("Bind only existing non-password fill/select controls")
    def valid(system, payload, schema, task, **kwargs):
        assert payload["input"]["binding_recovery"]
        return schema(journeys=[booking()]), {}
    pool = FreePool([SimpleNamespace(name="a",model="one",complete_json=invalid),
                     SimpleNamespace(name="b",model="two",complete_json=valid)])
    original = {"input":{"feedback":CHANGE}}
    _, usage = pool.complete_json("system", original, JourneyDesign, "design_prototype_journeys")
    assert usage["attempt"] == 2 and original == {"input":{"feedback":CHANGE}}


def test_alternate_time_does_not_modify_saved_steps():
    from app.services.prototype_validation import alternate_reservation_checks
    original = booking()
    check, = alternate_reservation_checks([original])
    assert check["steps"][0]["value"] == "09:00"
    assert check["steps"][-1]["value"] == "Cancelled 09:00"
    assert original == booking()
    original["steps"][2]["value"] = "Awaiting manager approval"
    assert not list(alternate_reservation_checks([original]))


@pytest.mark.parametrize("count", [1, 2])
def test_generated_control_ids_across_steps_and_bindings(count, monkeypatch):
    from app.agents.prototype import JourneyAgent
    agent = JourneyAgent(MockLLMProvider())
    def run(db, project, inputs):
        journey = dict(name="Save stock", criteria=list(range(1, count+1)), persists_record=True,
            steps=[dict(action="click", target="af-internal-nav-1"),
                   dict(action="fill", target="1 item name", value="Lamp"),
                   dict(action="click", target="#save"),
                   dict(action="expect", target='[data-testid="result"]', value="Saved Lamp")],
            after_reload=[dict(action="expect", target="result", value="Lamp")],
            local_actions=[dict(button="save", result="result", operation="add", fields=["1 item name"])])
        return agent.output_schema.model_validate(journey if count == 1 else {"journeys":[journey]})
    monkeypatch.setattr(agent, "run", run)
    inputs = {"prototype_scope":{"screens":[{"name":"Home"}, {"name":"Stock"}]}}
    result = agent.design(None, None, inputs, ["Stock"]*count)
    j = result.journeys[0]
    assert j.screen == "Stock" and len(j.steps) == 3
    assert j.steps[0].target == j.local_actions[0].fields[0]
    assert j.steps[1].target == j.local_actions[0].button == "save"
    assert j.steps[-1].target == j.after_reload[0].target == j.local_actions[0].result == "result"


def test_generated_names_are_stable_and_keep_navigation_protected():
    from app.agents.prototype import normalize_generated_targets
    def draft(target):
        return dict(steps=[dict(action="click",target=target),dict(action="expect",target="status",value="Saved")],
                    criteria=[1], name="Test")
    def normalized(target):
        return normalize_generated_targets(draft(target), [{"name":"Home"}])
    for raw in ("af-internal-back","#af-internal-nav-99","", "//button","<script>"):
        with pytest.raises(ValueError):
            normalized(raw)
    with pytest.raises(ValueError):
        JourneyDesign(journeys=[normalized("af-internal-nav-0")])
    with pytest.raises(ValueError):
        JourneyDesign(journeys=[draft("1 numeric label")])
    for name in ("1 numeric label", "a"*92, "保存", "account.email"):
        item = normalized(name)
        assert item == normalized(name) and len(item["steps"][0]["target"]) <= 64
        JourneyDesign(journeys=[item])
    assert normalized("first name") != normalized("first.name")


def test_reserved_navigation_guidance_reaches_next_model(monkeypatch):
    from app.agents.llm.factory import FreePool
    from app.agents.llm.base import LLMValidationError
    from app.agents.llm import free
    from types import SimpleNamespace
    monkeypatch.setattr(free, "rank", lambda routes, task: routes)
    def invalid(*args, **kwargs):
        raise LLMValidationError("Navigation IDs are reserved")
    def valid(system, payload, schema, task, **kwargs):
        assert "screen" in payload["input"]["target_recovery"]
        return schema(journeys=[booking()]), {}
    pool = FreePool([SimpleNamespace(name="a",model="one",complete_json=invalid),
                     SimpleNamespace(name="b",model="two",complete_json=valid)])
    original = {"input":{"feedback":CHANGE}}
    _, usage = pool.complete_json("system", original, JourneyDesign, "design_prototype_journeys")
    assert usage["attempt"] == 2 and original == {"input":{"feedback":CHANGE}}


def test_visibility_placeholder_rejected_for_generated_lists():
    from app.agents.prototype import normalize_generated_targets
    step = {"action": "expect", "target": "catalog-panel", "value": "visible"}
    with pytest.raises(ValueError, match="visibility placeholder"):
        normalize_generated_targets({"steps": [step]}, [])
    step["value"] = "3 entries"
    assert normalize_generated_targets({"steps": [step]}, [])["steps"] == [step]


def test_design_recovery_uses_available_fast_backup(monkeypatch):
    from app.agents.llm.factory import FreePool
    from app.agents.llm.base import LLMValidationError
    from app.agents.llm import free
    from types import SimpleNamespace
    monkeypatch.setattr(free, "rank", lambda routes, task: routes)
    def invalid(*args, **kwargs):
        raise LLMValidationError("Use concrete result text instead of a visibility placeholder")
    def valid(system, payload, schema, task, **kwargs):
        assert "concrete" in payload["input"]["target_recovery"]
        return schema(journeys=[booking()]), {}
    pool = FreePool([SimpleNamespace(name=name, model="test", complete_json=fn) for name, fn in
                     [("a", invalid), ("b", invalid), ("sandbase", invalid), ("gemini", valid)]])
    _, usage = pool.complete_json("system", {"input": {}}, JourneyDesign, "design_prototype_journeys")
    assert usage["attempt"] == 2 and usage["provider"] == "gemini"


def test_complex_script_has_fast_independent_backup(monkeypatch):
    from app.agents.llm.factory import FreePool
    from app.agents.llm.base import LLMTimeoutError
    from app.agents.llm import free
    from app.agents.prototype import PreviewBehavior
    from types import SimpleNamespace
    monkeypatch.setattr(free, "rank", lambda routes, task: routes)
    def slow(*args, **kwargs):
        raise LLMTimeoutError("slow")
    def valid(system, payload, schema, task, **kwargs):
        return schema(javascript="preview.render([]);"), {}
    pool = FreePool([SimpleNamespace(name=name, model="test", complete_json=fn) for name, fn in
                     [("a", slow), ("b", slow), ("sandbase", slow), ("gemini", valid)]])
    _, usage = pool.complete_json("system", {"input": {"journeys": [{}, {}, {}]}},
                                  PreviewBehavior, "implement_working_prototype")
    assert usage["attempt"] == 2 and usage["provider"] == "gemini"


def test_conflicting_submission_triggers_require_redesign():
    def journey(name, click):
        steps = [dict(action="click", target="open-form"),
                 dict(action="select", target="size", value="XL", choices=["M", "XL"])]
        if click:
            steps.append(dict(action="click", target="submit"))
        steps.append(dict(action="expect", target="receipt", value="Order placed"))
        return dict(name=name, criteria=[1], steps=steps)
    design = JourneyDesign(journeys=[journey("Place order", True), journey("Pick size", False)])
    assert interaction_gaps({"requirement": "Choose size and confirm order"}, design)
    assert not interaction_gaps({"requirement": "Automatically order on change"}, design)
