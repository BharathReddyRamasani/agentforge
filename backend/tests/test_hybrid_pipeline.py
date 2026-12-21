"""Exercise the real hybrid approval and engineering path with deterministic model responses."""
import json

from app.agents.llm.mock import MockLLMProvider
from app.agents.llm.mock_handlers import HANDLERS, handle_design_frontend, handle_plan_application
from app.agents.prototype import PrototypeAgent
from app.services import workspace
from tests.test_engineering import _drive_to_approval


def test_hybrid_approved_journey_reaches_built_application(monkeypatch, client, user_headers, project):
    class FixtureProvider(MockLLMProvider):
        name = "fixture"

    def plan(payload):
        data = handle_plan_application(payload)
        data["prototype_scope"]["acceptance_criteria"] = ["Calculate the total cost of a hospital stay"]
        return data

    def journey(payload):
        return dict(name="Stay estimate", criteria=[1], local_actions=[
            dict(button="estimate", fields=["days", "rate"], operation="product", result="total")
        ], steps=[dict(action="fill", target="days", value="3"),
                  dict(action="fill", target="rate", value="25"),
                  dict(action="click", target="estimate"),
                  dict(action="expect", target="total", value="75")])

    def frontend(payload):
        result = handle_design_frontend(payload)
        anchor = '<div className="animate-fade-up">'
        result["edits"] = [dict(path="frontend/src/pages/Dashboard.tsx", before=anchor, after=anchor + """
          <form onSubmit={event => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const total = Number(data.get("days")) * Number(data.get("rate"));
            event.currentTarget.querySelector("output")!.textContent = String(total);
          }}>
            <input name="days" data-testid="days" />
            <input name="rate" data-testid="rate" />
            <button data-testid="estimate">Estimate</button>
            <output data-testid="total" />
          </form>""")]
        return result

    build = PrototypeAgent.build

    def build_with_fixture(self, *args, **kwargs):
        self.provider = FixtureProvider()
        return build(self, *args, **kwargs)

    monkeypatch.setattr(PrototypeAgent, "build", build_with_fixture)
    monkeypatch.setitem(HANDLERS, "design_prototype_journeys", journey)
    monkeypatch.setitem(HANDLERS, "plan_application", plan)
    monkeypatch.setitem(HANDLERS, "design_frontend", frontend)
    pid = project["id"]
    _drive_to_approval(client, user_headers, pid, "Build a hospital dashboard that estimates the cost of a stay from days and daily rate.")
    assert client.post(f"/api/projects/{pid}/engineering/start", headers=user_headers).status_code == 202
    state = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()
    assert state["status"] == "COMPLETED", state.get("last_error")
    assert state["harness"]["journeys_passed"] == 1
    docs = workspace.application_dir(pid) / "docs"
    assert json.loads((docs / "acceptance.json").read_text())["journeys"][0]["name"] == "Stay estimate"
    assert 'data-af-hybrid=&quot;1&quot;' in (docs / "approved-prototype.html").read_text(encoding="utf8")
