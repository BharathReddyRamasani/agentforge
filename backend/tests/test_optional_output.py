"""Recovery must not change requirement coverage or invent passing results."""
import json

import httpx
import pytest

from app.agents.llm.openrouter import OpenRouterProvider
from app.agents.planning import PlanningAgent
from app.schemas.engineering import ArchitectureResult, SecurityResult
from app.schemas.plan import TracedPlanningResult
from app.schemas.prototype import PrototypeSpec
from app.tools.validation import validate_output


def plan_with(reasons):
    return {
        "prototype_scope": {"screens": [{"name": "Search", "sections": None}],
                            "acceptance_criteria": ["Find a record"], "representative_data": ["Example"]},
        "full_application_plan": {"phases": [{"name": "Search", "tasks": ["Index records"],
                                             "completion_criteria": ["Run query"]}]},
        "requirement_delivery": [
            {"requirement_id": f"F{i}", "engineering_phase": "Search", "prototype_criteria": [1],
             "deferred_reason": reason} for i, reason in enumerate(reasons)
        ],
    }


@pytest.mark.parametrize("task", ["plan_application", "revise_plan"])
def test_covered_requirements_recover_in_one_call(task):
    plan = plan_with([None, False, [], {}, "N/A", "none", "null", ""])
    plan["requirement_delivery"].append({
        "requirement_id": "N1", "engineering_phase": "Search", "prototype_criteria": None,
        "deferred_reason": ["Needs a deployed index.", "Measure latency after rollout."],
    })
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(plan)},
                                                     "finish_reason": "stop"}]})

    provider = OpenRouterProvider(api_key="test", model="test", transport=httpx.MockTransport(reply))
    agent = PlanningAgent(provider=provider)
    agent.task = task
    agent._bind_requirements({"functional_requirements": [{"id": f"F{i}"} for i in range(8)],
                              "non_functional_requirements": [{"id": "N1"}]})
    result, usage = provider.complete_json(agent.system_prompt(), {}, agent.output_schema, task, max_retries=0)
    assert len(calls) == usage["attempt"] == 1
    assert len(result.requirement_delivery) == 9
    assert all(r.deferred_reason == "" and r.prototype_criteria == [1] for r in result.requirement_delivery[:-1])
    assert result.requirement_delivery[-1].deferred_reason == "Needs a deployed index. Measure latency after rollout."
    assert result.prototype_scope.screens[0].sections == []


def test_no_fabricated_deferrals_or_coverage():
    for reason in (None, False, True, [], {}, " ", "N/A", "null", 123, {"x": "private"}, [1]):
        plan = plan_with([reason])
        plan["requirement_delivery"][0]["prototype_criteria"] = []
        result, error = validate_output(json.dumps(plan), TracedPlanningResult)
        assert result is None and "deferred_reason" in error and "private" not in error
    for key, value in (("engineering_phase", "Unknown"), ("prototype_criteria", [2]), ("requirement_id", None)):
        plan = plan_with([None])
        plan["requirement_delivery"][0][key] = value
        assert validate_output(json.dumps(plan), TracedPlanningResult)[0] is None


def test_null_defaults_across_agents_preserve_user_data_and_security():
    spec = {"app_name": "Tasks", "screens": [{"name": x, "title": x, "sections": None} for x in ("A", "B")],
            "sample_data": {"unknown": None}, "features": None}
    model, _ = validate_output(json.dumps(spec), PrototypeSpec)
    assert model.features == [] and model.sample_data == {"unknown": None}
    assert all(s.sections == [] for s in model.screens)
    arch = {"summary": "API", "modules": None, "api_endpoints": [{"method": "GET", "path": "/", "description": None}]}
    model, _ = validate_output(json.dumps(arch), ArchitectureResult)
    assert model.modules == [] and model.api_endpoints[0].description == ""
    arch["api_endpoints"][0]["auth_required"] = None
    assert validate_output(json.dumps(arch), ArchitectureResult)[0] is None
    security = {"verdict": None, "critical_issues": None, "checks": [{"area": "auth", "status": None, "detail": None}]}
    result, error = validate_output(json.dumps(security), SecurityResult)
    assert result is None and "verdict" in error and "critical_issues" in error and "status" in error


def test_repeated_errors_are_grouped():
    result, error = validate_output(json.dumps(plan_with([{"private": 1}] * 8)), TracedPlanningResult)
    assert result is None and error.count("deferred_reason") == 1
    assert "8 occurrences" in error and "private" not in error
