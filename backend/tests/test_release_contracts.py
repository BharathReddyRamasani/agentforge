"""Regression checks for generated applications before and after repair."""
import pytest

from app.agents.integration import IntegrationAgent
from app.services import workspace
from app.services.codegen.backend_app import generate_backend_files
from app.services.codegen.react_app import generate_frontend_files


@pytest.mark.parametrize("original,replacement,issue", [
    ('@app.post("/api/books", status_code=201)', "@app.post('/api/books', status_code=201)", None),
    ('@app.post("/api/books",', '@app.patch("/api/books",', 'POST /api/books'),
    ('@app.delete("/api/books/{item_id}"', '@app.delete("/api/wrong/{item_id}"', 'DELETE /api/books'),
    ('@app.post("/api/auth/register",', '@app.get("/api/auth/register",', 'POST /api/auth/register'),
    ('@app.get("/api/auth/me")', '@app.post("/api/auth/me")', 'GET /api/auth/me'),
])
def test_route_contract(project, original, replacement, issue):
    entities = [dict(name="Book", fields=[dict(name="title")])]
    files = {**generate_backend_files(entities, "Books"), **generate_frontend_files(entities, "Books", "Catalog")}
    assert original in files["backend/main.py"]
    files["backend/main.py"] = files["backend/main.py"].replace(original, replacement)
    fs = workspace.workspace_fs(project["id"])
    for path, content in files.items():
        fs.write_file("application/" + path, content)
    report = IntegrationAgent().check_contracts(project["id"], entities)
    if issue:
        assert issue in " ".join(report["issues"])
    else:
        assert not report["issues"]


def test_planning_recovery_preserves_trace_and_refuses_auth_failure(monkeypatch):
    from types import SimpleNamespace
    from app.agents.base import BaseAgent
    from app.agents.llm.base import LLMTimeoutError, LLMAuthError
    from app.agents.planning import PlanningAgent
    analysis = dict(project_name="Bookings", purpose="Reserve a room",
                    primary_user_flow=["Choose a room", "Confirm"],
                    functional_requirements=[dict(id="F1", title="Choose a room"),
                                             dict(id="F2", title="Persist reservations")],
                    non_functional_requirements=[dict(id="N1", title="Limit latency")],
                    acceptance_criteria=["Show reservation status", "Keep reservations across reloads"])
    planner = PlanningAgent(SimpleNamespace(name="free_pool"))
    planner.task = "plan_application"
    planner._bind_requirements(analysis)
    payload = dict(analysis=analysis, requirement="Build a room booking site")
    def offline(*args):
        raise LLMTimeoutError("timeout", provider="trial", details={"attempts": 2})
    monkeypatch.setattr(BaseAgent, "_execute", offline)
    plan, usage = planner._execute(None, None, None, payload)
    assert usage["provider"] == "local" and usage["attempt"] == 3
    assert [row.requirement_id for row in plan.requirement_delivery] == ["F1","F2","N1"]
    assert plan.requirement_delivery[0].prototype_criteria == [1]
    assert all(row.deferred_reason for row in plan.requirement_delivery[1:])
    assert "Keep reservations across reloads" in plan.full_application_plan.phases[0].completion_criteria
    with pytest.raises(LLMTimeoutError):
        planner._execute(None, None, None, dict(payload, analysis={}))
    planner.task = "revise_plan"
    with pytest.raises(LLMTimeoutError):
        planner._execute(None, None, None, payload)
    planner.task = "plan_application"
    def invalid_key(*args):
        raise LLMAuthError("invalid credentials")
    monkeypatch.setattr(BaseAgent, "_execute", invalid_key)
    with pytest.raises(LLMAuthError):
        planner._execute(None, None, None, payload)


def test_contract_delivery_with_scripted_analysis_and_reviews(monkeypatch, client, user_headers):
    from app.agents.llm.mock_handlers import HANDLERS
    from app.agents.llm.mock import MockLLMProvider
    from app.agents.planning import PlanningAgent
    from app.agents.prototype import PrototypeAgent
    from tests.test_lending_live import BRIEF
    from tests.test_engineering import _drive_to_approval

    class FreeFixture(MockLLMProvider):
        name = "free_pool"

    def analysis(payload):
        return dict(project_name="Studio", purpose="Manage equipment loans",
                    primary_user_flow=["Lend equipment", "Search", "Return"],
                    functional_requirements=[dict(id="F1", title="Lend equipment by tag"),
                        dict(id="F2", title="Block duplicate loans"), dict(id="F3", title="Return a loan")],
                    acceptance_criteria=["Search by tag to see the borrower", "Persist loans after reload"])

    # A temporary outage during review must retry only the interrupted inference.
    from app.agents.llm.base import LLMTimeoutError
    from app.core.config import settings
    from app.orchestrator import recovery

    calls = []
    def interrupt_review(payload):
        calls.append(dict(payload["input"]["source_files"]))
        if len(calls) == 1:
            raise LLMTimeoutError("review unavailable", provider="test", details={"pool_timeout": True})
        return review(payload)

    review = HANDLERS["review_project"]
    monkeypatch.setattr(settings, "provider_recovery_attempts", 1)
    monkeypatch.setattr(recovery, "recovery_delay", lambda count, exc: 0)
    monkeypatch.setitem(HANDLERS, "review_project", interrupt_review)
    monkeypatch.setitem(HANDLERS, "analyze_requirement", analysis)
    for cls in (PlanningAgent, PrototypeAgent):
        monkeypatch.setattr(cls, "__init__", lambda self, *args, **kwargs: setattr(self, "provider", FreeFixture()))
    pid = client.post("/api/projects", headers=user_headers, json={"name":"Studio"}).json()["id"]
    _drive_to_approval(client, user_headers, pid, BRIEF)
    base = f"/api/projects/{pid}"
    client.post(base + "/engineering/start", headers=user_headers).raise_for_status()
    state = client.get(base + "/workflow", headers=user_headers).json()
    assert state["status"] == "COMPLETED", state.get("last_error")
    assert len(calls) == 2 and calls[0] == calls[1]
    assert state["harness"]["journeys_passed"] > 0
    assert state["harness"]["decisions"][0]["reason"] == "Approved active-loan contract"
    assert client.get(base + "/download?type=application", headers=user_headers).status_code == 200


@pytest.mark.parametrize("failure,replay", [("TimeoutError", True), ("AssertionError: Timeout", False),
                                             ("Wrong result", False)])
def test_journey_retry_only_for_deadlines(monkeypatch, tmp_path, failure, replay):
    from app.tools import isolated
    dist = tmp_path / "frontend/dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("entry")
    attempts = []
    def run(*args, **kwargs):
        attempts.append(args)
        if len(attempts) == 1:
            raise RuntimeError(failure)
        return "Account and session checks passed\nverified"
    monkeypatch.setattr(isolated, "run_isolated", run)
    if replay:
        assert "replay" in isolated.verify_application_journeys(tmp_path, [dict(name="x")])
        assert len(attempts) == 2
    else:
        with pytest.raises(RuntimeError):
            isolated.verify_application_journeys(tmp_path, [dict(name="x")])
        assert len(attempts) == 1


def test_audit_verdict_requires_decision():
    from app.schemas.engineering import SecurityResult
    from pydantic import ValidationError
    checks = [{"area": "Auth", "status": "PASS"}]
    with pytest.raises(ValidationError):
        SecurityResult(checks=checks, critical_issues=0, verdict="All checks appear fine.")
    assert SecurityResult(checks=checks, critical_issues=0, verdict=" FAIL ").verdict == "fail"


def test_generated_auth_roundtrip(monkeypatch):
    import secrets
    from app.services.codegen.backend_app import generate_security_py
    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    generated = {}
    exec(generate_security_py("Fixture"), generated)
    token = generated["create_token"](13)
    assert generated["decode_token"](token) == 13
    assert generated["decode_token"]("invalid") is None
    password = "a" * 80
    stored = generated["hash_password"](password)
    assert generated["verify_password"](password, stored)
    assert not generated["verify_password"](password + "b", stored)

def _contract_fixture(project):
    from app.services.codegen.database_sql import generate_database_files
    entities = [{"name": "OrderItem", "table": "order_items",
                 "fields": [{"name": "label"}, {"name": "owner_id", "type": "integer"}]},
                {"name": "ShipmentLine", "table": "shipment_lines", "fields": [{"name": "code"}]}]
    files = {**generate_backend_files(entities, "Example"), **generate_frontend_files(entities, "Example"),
             **generate_database_files(entities, "Example")}
    fs = workspace.workspace_fs(project["id"])
    for path, content in files.items():
        fs.write_file("application/" + path, content)
    return fs, dict(entities=entities, scaffold=files,
                    source_files={k: v for k, v in files.items() if k.startswith(("backend/", "frontend/"))
                                  and not k.endswith(".txt")})


def test_server_owned_compound_entities_do_not_need_inference(project):
    from types import SimpleNamespace
    fs, payload = _contract_fixture(project)
    agent = IntegrationAgent(provider=SimpleNamespace(name="free_pool"))
    assert "class OrderItemCreate(" in payload["source_files"]["backend/schemas.py"]
    assert "owner_id" not in payload["source_files"]["backend/schemas.py"]
    assert "owner_id" not in payload["source_files"]["frontend/src/entities.ts"]
    result, usage = agent._execute(None, SimpleNamespace(**project), None, payload)
    assert usage["tokens"] == 0
    assert result.api_connectivity == result.data_flow == result.auth_flow == "pass"
    assert any("POST /api/order_items constructs OrderItem with owner_id=user_id" in c.detail for c in result.checks)


@pytest.mark.parametrize("path,old,new,reason", [
    ("backend/schemas.py", "class OrderItemCreate(BaseModel):",
     "class OrderItemCreate(BaseModel):\n    owner_id: int", "requires client ownership"),
    ("backend/main.py", "OrderItem(owner_id=user_id", "OrderItem(owner_id=payload.owner_id", "request body"),
    ("frontend/src/entities.ts", '"plural": "order_items"', '"plural": "shipment_lines"', "expected /api/order_items"),
    ("backend/main.py", '@app.get("/api/order_items/{item_id}")', '@app.get("/api/broken/{item_id}")', "Missing backend route GET /api/order_items/{}"),
])
def test_real_contract_breaks_fail_before_inference(project, path, old, new, reason):
    from types import SimpleNamespace
    fs, payload = _contract_fixture(project)
    assert old in payload["source_files"][path]
    payload["source_files"][path] = payload["source_files"][path].replace(old, new)
    fs.write_file("application/" + path, payload["source_files"][path])
    result, usage = IntegrationAgent(provider=SimpleNamespace(name="free_pool"))._execute(
        None, SimpleNamespace(**project), None, payload)
    assert any(c.status == "fail" and reason in c.detail for c in result.checks)
    assert usage["tokens"] == 0


def test_custom_review_receives_facts_and_can_still_block_delivery(project):
    from types import SimpleNamespace
    from app.schemas.engineering import IntegrationResult
    fs, payload = _contract_fixture(project)
    payload["source_files"]["frontend/src/Extra.ts"] = 'fetch("/api/missing")'

    def review(system, prompt, *args, **kwargs):
        data = prompt["input"]
        assert "scaffold" not in data
        assert data["contract_evidence"][0]["owner_binding"] == "owner_id=user_id from Depends(require_auth)"
        assert data["contract_evidence"][0]["declared_body_fields"] == ["label"]
        assert data["contract_evidence"][0]["collection"] == "/api/order_items"
        assert "frontend/src/Extra.ts" in data["source_files"]
        return IntegrationResult(api_connectivity="fail", data_flow="pass", auth_flow="pass",
                                 checks=[dict(area="Custom endpoint", status="fail", detail="/api/missing")]), {}

    provider = SimpleNamespace(name="free_pool", complete_json=review)
    result, _ = IntegrationAgent(provider=provider)._execute(None, SimpleNamespace(**project), None, payload)
    assert result.api_connectivity == "fail"
    assert result.checks[0].detail == "/api/missing"


def test_compound_entities_reject_ownership_spoofing_in_sandbox(project):
    from app.services.codegen.tests_gen import generate_tests_files
    from app.tools.testing import run_pytest_tests

    fs, payload = _contract_fixture(project)
    for path, source in generate_tests_files(payload["entities"], "Example").items():
        fs.write_file("application/" + path, source)
    root = workspace.application_dir(project["id"])
    suite = run_pytest_tests(str(root / "tests"), str(root))
    assert suite.status == "passed", suite.output
    assert suite.passed >= 10


def test_snake_case_foreign_key_targets_explicit_compound_table():
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.entities import normalize_entities
    entities = [{"name": "PricePlan", "table": "price_plans", "fields": [("title", "string")]},
                {"name": "Line", "fields": [("price_plan_id", "integer")]}]
    first = normalize_entities(entities)
    assert normalize_entities(first) == first
    files = generate_database_files(entities, "Example")
    assert "ForeignKey('price_plans.id')" in files["backend/models.py"]
    assert "FOREIGN KEY (price_plan_id) REFERENCES price_plans(id)" in files["database/schema.sql"]
