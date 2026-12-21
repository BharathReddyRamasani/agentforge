"""Opt-in free-tier smoke test. Uses only the isolated test database and synthetic data."""
import os
import time

import pytest

from app.core.config import settings
from tests.conftest import submit_requirement


BRIEF = ("Build a shared equipment loan tracker for a small studio. Staff can lend a camera "
             "by entering a unique asset tag and borrower name. Block a second loan for an "
             "already checked-out tag. Search by tag to see the borrower and return the item "
             "so it becomes available again. Keep loans across reloads.")


def configure_free_routes(monkeypatch):
    monkeypatch.setattr(settings, "llm_free_only", True)
    monkeypatch.setattr(settings, "llm_primary_provider", "openrouter")
    # Keep the test DB, worker and workspace. Exercise NVIDIA only with explicit dev opt-in.
    if os.getenv("VERIFY_DEVELOPMENT_ROUTES") == "1" and settings.free_nvidia_build:
        monkeypatch.setattr(settings, "app_env", "development")


@pytest.mark.skipif(os.getenv("VERIFY_LENDING") != "1", reason="requires free providers and Docker")
def test_lending_live(client, user_headers, monkeypatch):
    configure_free_routes(monkeypatch)
    monkeypatch.setattr(settings, "provider_recovery_attempts", 0)
    brief = BRIEF
    project = client.post("/api/projects", headers=user_headers,
                          json={"name": "Studio Loans", "description": brief})
    assert project.status_code == 201
    pid = project.json()["id"]
    base = f"/api/projects/{pid}"
    submit_requirement(client, user_headers, pid, brief)
    for endpoint in ["requirements/analyze", "planning", "prototype/generate"]:
        start = time.monotonic()
        response = client.post(f"{base}/{endpoint}", headers=user_headers)
        state = client.get(f"{base}/workflow", headers=user_headers).json()
        print(endpoint, state["status"], round(time.monotonic() - start, 1), flush=True)
        assert response.status_code == 202, response.status_code
        assert state["status"] != "FAILED", state.get("last_error")
    assert state["status"] == "AWAITING_REVIEW"
    if os.getenv("VERIFY_LIVE_DELIVERY") != "1":
        return

    # Exercise the user-facing approval route on this disposable synthetic project only.
    prototype = client.get(base + "/prototype", headers=user_headers).raise_for_status().json()
    assert prototype["validation"]["verdict"] == "pass"
    client.post(base + "/prototype/approve", headers=user_headers,
                json={"prototype_version": prototype["version"]}).raise_for_status()
    client.post(base + "/engineering/start", headers=user_headers).raise_for_status()
    state = client.get(base + "/workflow", headers=user_headers).raise_for_status().json()
    evidence = client.get(base + "/evidence", headers=user_headers).raise_for_status().json()
    for call in evidence["agent_history"]:
        print(call["agent"], call["provider"], call["status"], call["duration_ms"], flush=True)
        assert call["provider"] != "mock"
    assert state["status"] == "COMPLETED", state.get("last_error")
    assert evidence["latest_engineering"]["journeys_passed"] > 0
    import hashlib
    import io
    import zipfile

    package = client.get(base + "/download?type=application", headers=user_headers).raise_for_status()
    assert hashlib.sha256(package.content).hexdigest() == evidence["latest_engineering"]["packages"]["application"]
    with zipfile.ZipFile(io.BytesIO(package.content)) as bundle:
        assert bundle.testzip() is None
        assert "application/docs/acceptance.json" in bundle.namelist()
        assert "application/frontend/dist/index.html" in bundle.namelist()


@pytest.mark.parametrize("replay", ["recorded", "base", "single", "ledger", "catalog", "variant"])
def test_replay_lending_design(monkeypatch, project, replay):
    import json
    from pathlib import Path
    from app.agents.prototype import PrototypeAgent, JourneyAgent
    from app.core.database import SessionLocal
    from app.models.artifacts import PlanVersion, Prototype, RequirementVersion
    from app.models.project import Project
    from app.orchestrator.engine import WorkflowRunner
    from app.schemas.prototype import JourneyDesign

    from types import SimpleNamespace
    from app.agents.prototype import PrototypeImplementationAgent

    def unexpected_inference(*args, **kwargs):
        pytest.fail("Compatible checkout plans should not call a script model")

    monkeypatch.setattr(PrototypeImplementationAgent, "run", unexpected_inference)
    case = json.loads(Path(__file__).with_name("lending_case.json").read_text(encoding="utf8"))
    if replay in ("single", "ledger", "catalog", "variant"):
        case["scope"] = json.loads(Path(__file__).with_name(f"lending_{replay}.json").read_text(encoding="utf8"))
    plan = {"prototype_scope": case["scope"]}
    if replay == "recorded":
        monkeypatch.setattr(JourneyAgent, "design", lambda *a, **kw: JourneyDesign(journeys=case["journeys"]))
    else:
        monkeypatch.setattr(JourneyAgent, "run", unexpected_inference)
        from app.services.codegen.checkout import checkout_design
        inputs = dict(requirement=BRIEF, prototype_scope=case["scope"])
        criteria = case["scope"]["acceptance_criteria"]
        assert checkout_design({**inputs, "feedback": "Add due dates"}, criteria) is None
        assert checkout_design(inputs, criteria + ["Return requires manager approval"]) is None
    with SessionLocal() as db:
        owner = db.get(Project, project["id"])
        owner.name = "Studio Loans"
        brief = BRIEF
        analysis = {"project_name": owner.name}
        db.add_all([RequirementVersion(project_id=owner.id, version=1, content=brief, analysis=analysis),
                    PlanVersion(project_id=owner.id, version=1, plan=plan)])
        db.commit()
        spec, path = PrototypeAgent(SimpleNamespace(name="free_pool")).build(db, owner, analysis, plan, brief)
        candidate = Prototype(project_id=owner.id, version=1, requirements_version=1, plan_version=1,
                              spec=spec.model_dump(), path=path)
        db.add(candidate)
        db.commit()
        WorkflowRunner()._validate_prototype(db, owner, candidate, 1, "loan regression")
        assert candidate.status == "ready"
