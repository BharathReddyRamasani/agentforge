from types import SimpleNamespace

import pytest

from app.agents.builders import RejectedEdits, _validated_files
from app.agents.llm.base import LLMRequestError
from app.core.config import settings
from app.orchestrator.recovery import charge_attempt
from app.orchestrator.repair import candidate_checkpoint
from app.schemas.engineering import SourceEdit


def test_inline_delimiter_is_corrected_before_publication():
    seed = {"backend/main.py": "def result():\n    return {}\n"}
    patch = SourceEdit(path="backend/main.py", before="return {}", after='return {"key": "#}x"  # note')
    output = _validated_files(seed, [patch], "backend")
    assert 'return {"key": "#}x"}  # note' in output["backend/main.py"]
    assert seed["backend/main.py"].endswith("return {}\n")


@pytest.mark.parametrize("broken", ["return {", "return {'x':", "return (1 +", "return [{'x': 1"])
def test_ambiguous_edits_are_recoverable(broken):
    patch = SourceEdit(path="backend/main.py", before="", after="def f():\n    " + broken)
    with pytest.raises(RejectedEdits, match="backend/main.py:2"):
        _validated_files({}, [patch], "backend")


def test_repair_must_pass_safety_checks():
    patch = SourceEdit(path="backend/main.py", before="", after="def f():\n    return eval('123'")
    with pytest.raises(RejectedEdits, match="safety"):
        _validated_files({}, [patch], "backend")


def test_rollback_removes_failed_candidate_and_preserves_accepted_files(tmp_path):
    target = tmp_path / "frontend/dist/index.html"
    target.parent.mkdir(parents=True)
    target.write_text("verified")
    with candidate_checkpoint(tmp_path):
        target.write_text("broken")
        (tmp_path / "backend").mkdir()
    assert target.read_text() == "verified"
    assert not (tmp_path / "backend").exists()
    with candidate_checkpoint(tmp_path) as accept:
        target.write_text("fixed")
        accept()
    assert target.read_text() == "fixed"


def test_nested_retries_cannot_exceed_job_budget(monkeypatch):
    monkeypatch.setattr(settings, "free_job_max_requests", 2)
    monkeypatch.setattr(settings, "free_repair_max_requests", 1)
    job = SimpleNamespace(params={"saved": True})
    db = SimpleNamespace(commit=lambda: None)
    charge_attempt(db, job, True)
    with pytest.raises(LLMRequestError):
        charge_attempt(db, job, True)
    charge_attempt(db, job, False)
    with pytest.raises(LLMRequestError):
        charge_attempt(db, job, False)
    assert job.params == {"saved": True, "native_requests": 2, "repair_requests": 1}


def test_invalid_source_then_missing_route_heals_in_same_job(client, project, user_headers, monkeypatch):
    from app.agents.llm.mock_handlers import HANDLERS
    from tests.test_engineering import _drive_to_approval
    original = HANDLERS["design_backend"]
    calls = []

    def backend(payload):
        data = payload["input"]
        calls.append(data)
        result = original(payload)
        result["edits"] = [dict(path="backend/main.py", before='@app.get("/api/auth/me")',
                                after="def broken(:" if len(calls) == 1 else '@app.get("/api/auth/incorrect")')]
        return result

    monkeypatch.setitem(HANDLERS, "design_backend", backend)
    pid = project["id"]
    _drive_to_approval(client, user_headers, pid)
    url = f"/api/projects/{pid}"
    client.post(url + "/engineering/start", headers=user_headers).raise_for_status()
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "COMPLETED", state.get("last_error")
    assert len(calls) == 2 and "backend/main.py" in calls[1]["edit_error"]
    assert any(d["assignment"] == "integration-fix-1" for d in state["harness"]["decisions"])
    assert state["harness"]["tests_passed"] > 0


def test_large_free_design_resumes_only_unfinished_group(monkeypatch):
    from app.agents.prototype import JourneyAgent
    agent = JourneyAgent(provider=SimpleNamespace(name="free_pool"))
    db = SimpleNamespace(commit=lambda: None)
    job = SimpleNamespace(params={})
    calls = []

    def generate(db, project, inputs):
        ids = list(inputs["numbered_criteria"])
        calls.append(ids)
        if len(calls) == 2:
            raise TimeoutError()
        return agent.output_schema.model_validate({"journeys": [{
            "name": f"Save {ids[0]}", "criteria": ids, "steps": [
                {"action": "click", "target": f"save{ids[0]}"},
                {"action": "expect", "target": f"out{ids[0]}", "value": "Saved"}]}]})

    monkeypatch.setattr(agent, "run", generate)
    criteria = [f"Action {n}" for n in range(7)]
    with pytest.raises(TimeoutError):
        agent._design(db, None, {}, criteria, job=job)
    result = agent._design(db, None, {}, criteria, job=job)
    assert len(result.journeys) == 2
    assert calls == [[1, 2, 3, 4], [5, 6, 7], [5, 6, 7]]


def test_long_wait_only_for_released_job(monkeypatch):
    from app.orchestrator import recovery
    from app.agents.llm.base import LLMAPIError
    monkeypatch.setattr(recovery, "emit_event", lambda *a, **kw: None)
    monkeypatch.setattr(settings, "provider_recovery_attempts", 1)
    db = SimpleNamespace(refresh=lambda wf: None)
    wf = SimpleNamespace(job_id="lease", cancel_requested=False)
    job = SimpleNamespace(lease="lease", params={}, kind="analysis", project_id=1)
    error = LLMAPIError("down", details={"retry_after": 3600})
    assert not recovery.schedule(db, wf, job, error, release=False)
    assert recovery.schedule(db, wf, job, error, release=True)
    assert job.status == "waiting"
    assert not recovery.due(job, wf)


def test_runtime_failure_is_fixed_and_retested(client, project, user_headers, monkeypatch):
    from app.agents.llm.mock_handlers import HANDLERS
    from tests.test_engineering import _drive_to_approval
    original = HANDLERS["design_backend"]

    def backend(payload):
        result = original(payload)
        anchor = '@app.get("/api/auth/me")'
        result["edits"] = [dict(path="backend/main.py", before=anchor,
                                after='raise RuntimeError("synthetic initialization failure")\n' + anchor)]
        return result

    monkeypatch.setitem(HANDLERS, "design_backend", backend)
    pid = project["id"]
    _drive_to_approval(client, user_headers, pid)
    url = f"/api/projects/{pid}"
    client.post(url + "/engineering/start", headers=user_headers).raise_for_status()
    state = client.get(url + "/workflow", headers=user_headers).json()
    assert state["status"] == "COMPLETED", state.get("last_error")
    assert any(d["assignment"] == "test-fix-1" for d in state["harness"]["decisions"])
    assert state["harness"]["tests_passed"] > 0
