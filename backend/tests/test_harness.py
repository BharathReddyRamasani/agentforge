from types import SimpleNamespace

import pytest

from app.agents.builders import BackendAgent
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.project import Project, ProjectStatus, WorkflowJob
from app.orchestrator import harness
from app.orchestrator.harness import EngineeringHarness, select
from app.orchestrator.state import get_or_create_workflow
from app.services.opencode.runtime import Cancelled, ExecutionError
from app.workers.queue import JobQueue


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(settings, "opencode_enabled", True)
    monkeypatch.setattr(settings, "opencode_models", {"openrouter/test": (8192, 1024)})
    return SimpleNamespace(name="openrouter", model="test", api_key="test", base_url="https://example.invalid")


def context(text="Grocery list"):
    return dict(requirement=text, analysis={}, plan={}, approved_prototype={})


def test_adaptive_selection(provider):
    data = context("Handle Stripe payments")
    assert select("auto", "backend", data, [], provider)[0]
    assert not select("auto", "frontend", data, [], provider)[0]
    assert select("auto", "frontend", data, [], provider, rejected=True)[0]
    assert not select("auto", "backend", context(), [], provider)[0]
    data["analysis"]["user_roles"] = ["staff", "manager", "admin"]
    assert select("auto", "frontend", data, [{}] * 5, provider)[0]
    for task in ["build-fix-1", "test-fix-1", "journey-fix-1"]:
        assert select("auto", task, context(), [], provider)[0]
        assert not select("standard", task, data, [], provider)[0]


def test_modes_do_not_leak(provider):
    native = BackendAgent(provider, use_opencode=False)
    advanced = BackendAgent(provider, use_opencode=True)
    assert native.output_schema != advanced.output_schema
    assert native.system_prompt() != advanced.system_prompt()
    assert not select("standard", "backend", context("payments"), [], provider)[0]
    assert select("advanced", "frontend", context(), [], provider)[0]
    assert settings.opencode_enabled


def test_escalation_uses_only_active_lease(provider, project, monkeypatch):
    monkeypatch.setattr(harness.base, "get_llm_provider", lambda **kwargs: provider)
    monkeypatch.setattr(harness, "image_available", lambda: True)
    with SessionLocal() as db:
        item = db.get(Project, project["id"])
        wf = get_or_create_workflow(db, item)
        wf.job_id = "harness-test"
        job = WorkflowJob(lease=wf.job_id, project_id=item.id, kind="engineering", status="running")
        db.add(job)
        db.commit()
        run = EngineeringHarness(db, wf, context(), {"prototype": 1})
        assert not run.agent(BackendAgent, "backend", []).use_opencode
        assert run.agent(BackendAgent, "backend", [], rejected=True).use_opencode
        db.refresh(job)
        assert [d["engine"] for d in job.params["harness"]["decisions"]] == ["Native", "OpenCode"]
        with pytest.raises(ExecutionError, match="incomplete_release_checks"):
            run.require_release_checks()
        wf.cancel_requested = True
        db.commit()
        with pytest.raises(Cancelled):
            run.agent(BackendAgent, "backend", [])
        wf.job_id = "new-owner"
        db.commit()
        with pytest.raises(ExecutionError, match="stale_lease"):
            run.save()


def test_delivery_template():
    from app.services.codegen.deploy_gen import generate_deployment_files

    template = generate_deployment_files("Example")["deployment/application-ci.yml"]
    assert "python -m pytest" in template and "sha256sum" in template
    assert "secrets." not in template and "docker push" not in template


@pytest.mark.parametrize("enabled", [True, False])
def test_unavailable(provider, enabled, monkeypatch):
    monkeypatch.setattr(settings, "opencode_enabled", enabled)
    provider.model = "unknown"
    assert not select("auto", "test-fix-1", context(), [], provider)[0]
    with pytest.raises(ExecutionError, match="Advanced requires"):
        select("advanced", "backend", context(), [], provider)


def test_retry_policy(client, user_headers, project, monkeypatch):
    pid = project["id"]
    url = f"/api/projects/{pid}"
    monkeypatch.setattr(JobQueue, "enqueue", lambda self, job: None)
    with SessionLocal() as db:
        item = db.get(Project, pid)
        item.status = ProjectStatus.FAILED
        item.approved_prototype_version = 1
        db.add(WorkflowJob(lease="previous", project_id=pid, kind="engineering", status="failed",
                           params={"execution_mode": "standard", "harness": {"decisions": []}}))
        db.commit()
    for body in [{"execution_mode": "invalid"}, {"execution_mode": "auto", "harness": {}}]:
        assert client.post(url + "/retry", json=body, headers=user_headers).status_code == 422
    assert client.post(url + "/retry", headers=user_headers).status_code == 202
    workflow = client.get(url + "/workflow", headers=user_headers).json()
    assert workflow["execution_mode"] == "standard" and workflow["harness"] is None
    with SessionLocal() as db:
        assert db.get(WorkflowJob, workflow["active_job"]).params == {"execution_mode": "standard"}
