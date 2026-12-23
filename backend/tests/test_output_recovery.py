"""Regression coverage for output cutoffs across the shared agent pipeline."""
import json

import httpx
import pytest
from pydantic import BaseModel

from app.agents.llm.base import LLMValidationError
from app.agents.llm.factory import FreePool
from app.agents.llm.openrouter import OpenRouterProvider
from app.core.config import settings


class Answer(BaseModel):
    answer: str


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    monkeypatch.setattr(settings, "llm_max_tokens", 4096)
    monkeypatch.setattr(settings, "llm_plan_max_tokens", 8192)
    monkeypatch.setattr(settings, "llm_structured_max_tokens", 8192)
    monkeypatch.setattr(settings, "llm_codegen_max_tokens", 16384)


@pytest.mark.parametrize("task,initial", [
    ("plan_application", 8192), ("revise_plan", 8192),
    ("analyze_requirement", 8192), ("generate_tests", 16384),
])
@pytest.mark.parametrize("reason", ["length", "MAX_TOKENS"])
def test_recovery(task, initial, reason):
    calls = []

    def reply(request):
        calls.append(json.loads(request.content))
        # Even a parseable response must be rejected when explicitly truncated.
        return httpx.Response(200, json={"choices": [{
            "message": {"content": '{"answer":"partial"}' if len(calls) == 1 else '{"answer":"complete"}'},
            "finish_reason": reason if len(calls) == 1 else "stop",
        }]})

    provider = OpenRouterProvider(api_key="test", model="m", transport=httpx.MockTransport(reply))
    result, usage = provider.complete_json("sys", {}, Answer, task)
    assert result.answer == "complete" and usage["attempt"] == 2
    assert [c["max_tokens"] for c in calls] == [initial, min(initial * 2, 16384)]
    assert "Regenerate" in calls[-1]["messages"][1]["content"]


@pytest.mark.parametrize("recover", [True, False])
def test_pool_shares_budget_and_keeps_partial_output_private(monkeypatch, recover):
    monkeypatch.setattr("app.agents.llm.free.rank", lambda candidates, task: list(candidates))
    calls = []

    def reply(request):
        body = json.loads(request.content)
        calls.append((body["model"], body["max_tokens"]))
        assert "private-fragment" not in str(body)
        ok = recover and len(calls) == 3
        return httpx.Response(200, json={"choices": [{
            "message": {"content": '{"answer":"ok"}' if ok else '{"answer":"private-fragment'},
            "finish_reason": "stop" if ok else "length",
        }]})

    pool = FreePool([OpenRouterProvider(api_key="test", model=m, transport=httpx.MockTransport(reply))
                     for m in ("first", "second", "third")])
    if recover:
        result, usage = pool.complete_json("sys", {}, Answer, "plan_application")
        assert result.answer == "ok" and usage["attempt"] == 3
    else:
        with pytest.raises(LLMValidationError, match="3 attempts across 2") as failure:
            pool.complete_json("sys", {}, Answer, "plan_application")
        assert failure.value.details["attempts"] == 3
        assert "private-fragment" not in str(failure.value)
    assert calls == [("first", 8192), ("first", 16384), ("second", 16384)]

@pytest.mark.parametrize("task", ["plan_application", "revise_plan"])
def test_real_plan_recovery_preserves_requirement_mapping(task):
    from app.agents.planning import PlanningAgent
    from app.schemas.plan import TracedPlanningResult

    analysis = {"functional_requirements": [{"id": "F1"}], "non_functional_requirements": [{"id": "N1"}]}
    plan = {
        "prototype_scope": {"screens": [{"name": "Search"}], "acceptance_criteria": ["Find a record"],
                            "representative_data": ["Record A"]},
        "full_application_plan": {"phases": [{"name": "Search", "tasks": ["Index records"],
                                             "completion_criteria": ["Query in 100ms"]}]},
        "requirement_delivery": [{"requirement_id": "F1", "engineering_phase": "Search", "prototype_criteria": [1]}],
    }
    missing = json.dumps(plan)
    plan["requirement_delivery"].append({"requirement_id": "N1", "engineering_phase": "Search",
                                         "deferred_reason": "Measure latency on deployment"})
    replies = iter([(missing[:80], "length"), (missing, "stop"), (json.dumps(plan), "stop")])

    def reply(request):
        content, finish = next(replies)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}]})

    provider = OpenRouterProvider(api_key="test", model="m", transport=httpx.MockTransport(reply))
    agent = PlanningAgent(provider=provider)
    agent.task = task
    agent._bind_requirements(analysis)
    result, usage = provider.complete_json(agent.system_prompt(), {"input": {"analysis": analysis}},
                                           agent.output_schema, task)
    assert isinstance(result, TracedPlanningResult)
    assert usage["attempt"] == 3
    assert [entry.requirement_id for entry in result.requirement_delivery] == ["F1", "N1"]


def test_every_live_agent_rejects_cutoffs_and_empty_results():
    from app.agents.architecture import ArchitectureAgent
    from app.agents.builders import BackendAgent, DatabaseAgent, FrontendAgent
    from app.agents.debugging import DebuggingAgent
    from app.agents.integration import IntegrationAgent
    from app.agents.llm.mock_handlers import HANDLERS
    from app.agents.prototype import JourneyAgent, PrototypeAgent, PrototypeImplementationAgent
    from app.agents.quality import ReviewAgent, SecurityAgent
    from app.agents.requirement_analysis import RequirementAnalysisAgent
    from app.agents.testing_agent import TestingAgent

    edit = {"path": "app.py", "before": "a = 0", "after": "a = 1"}
    steps = [{"action": "click", "target": "submit"},
             {"action": "expect", "target": "result", "value": "Saved"}]
    cases = [
        (RequirementAnalysisAgent, None), (ArchitectureAgent, None), (DatabaseAgent, None),
        (PrototypeAgent, {"app_name": "Tasks", "screens": [{"name": n, "title": n} for n in ("Home", "Tasks")]}),
        (IntegrationAgent, None), (ReviewAgent, None), (SecurityAgent, None),
        (JourneyAgent, {"journeys": [{"name": "Save", "criteria": [1], "steps": steps}]}),
        (PrototypeImplementationAgent, {"markup": "<main>Tasks</main>", "css": "main{color:black}",
                                        "javascript": "document.title='Tasks'"}),
        (BackendAgent, {"edits": [edit]}), (FrontendAgent, {"edits": [edit]}),
        (TestingAgent, {"source": "def test_save(client):\n    assert client.post('/tasks', json={'name':'A'}).status_code == 201"}),
        (DebuggingAgent, {"root_cause": "Wrong counter", "edits": [edit]}),
        (BackendAgent, {"notes": "Implement POST /tasks in backend/main.py"}),
        (FrontendAgent, {"notes": "Connect task form to POST /tasks"}),
    ]
    for index, (agent_type, valid) in enumerate(cases):
        calls = []

        def reply(request):
            calls.append(json.loads(request.content))
            content = ['{"private":"unfinished', '{}', json.dumps(valid)][len(calls) - 1]
            return httpx.Response(200, json={"choices": [{"message": {"content": content},
                                                        "finish_reason": "length" if len(calls) == 1 else "stop"}]})

        provider = OpenRouterProvider(api_key="test", model="m", transport=httpx.MockTransport(reply))
        options = {"use_opencode": True} if valid and "notes" in valid else {}
        agent = agent_type(provider=provider, **options)
        if valid is None:
            valid = HANDLERS[agent.task]({"input": {"requirement": "Build a task tracker"}})
        result, usage = provider.complete_json(agent.system_prompt(), {}, agent.output_schema, agent.task)
        assert isinstance(result, agent.output_schema)
        assert usage["attempt"] == 3, agent.task
        assert [c["max_tokens"] for c in calls] == [8192 if index < 7 else 16384, 16384, 16384], agent.task
        assert "unfinished" not in str(calls[1:])


def test_missing_finish_reason_still_recovers_incomplete_json():
    calls = []
    def reply(request):
        calls.append(json.loads(request.content))
        content = '{"answer":"unfinished' if len(calls) == 1 else '{"answer":"complete"}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = OpenRouterProvider(api_key="test", model="m", transport=httpx.MockTransport(reply))
    result, _ = provider.complete_json("sys", {}, Answer, "design_database")
    assert result.answer == "complete"
    assert [body["max_tokens"] for body in calls] == [8192, 16384]
    assert "unfinished" not in str(calls[1])
