"""Approval-gate, state-guard, ownership, cancel/retry, and duplicate-action tests."""

import uuid

from tests.conftest import auth_headers_for, submit_requirement


def test_engineering_blocked_before_approval(client, user_headers, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/engineering/start", headers=user_headers)
    assert r.status_code == 409


def test_feedback_rejected_outside_review(client, user_headers, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/prototype/feedback", json={"feedback": "change x"}, headers=user_headers)
    assert r.status_code == 409


def test_approve_rejected_outside_review(client, user_headers, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/prototype/approve", json={}, headers=user_headers)
    assert r.status_code == 409


def test_approve_without_prototype_rejected(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    assert client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers).status_code == 202
    # status is now PLANNING, not a review state
    r = client.post(f"/api/projects/{pid}/prototype/approve", json={}, headers=user_headers)
    assert r.status_code == 409


def test_double_submit_rejected_while_lease_held(client, user_headers, project):
    from app.core.database import SessionLocal
    from app.models.project import WorkflowState

    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    db = SessionLocal()
    try:
        wf = db.query(WorkflowState).filter(WorkflowState.project_id == pid).first()
        wf.job_id = "analyze-heldlease"
        db.commit()
    finally:
        db.close()
    r = client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    assert r.status_code == 409
    assert "already submitted" in r.json()["error"]["message"]


def test_retry_recovers_created_with_lost_trigger(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    # No job ever ran (lost trigger): retry must start analysis, not 409
    r = client.post(f"/api/projects/{pid}/retry", headers=user_headers)
    assert r.status_code == 202, r.text
    w = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()
    assert w["status"] == "PLANNING"


def test_retry_created_without_requirements_rejected(client, user_headers, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/retry", headers=user_headers)
    assert r.status_code == 409


def test_superseded_job_exits_quietly(client, user_headers, project):
    from app.core.database import SessionLocal
    from app.models.project import Project, WorkflowState
    from app.orchestrator.engine import WorkflowRunner

    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    db = SessionLocal()
    try:
        wf = db.query(WorkflowState).filter(WorkflowState.project_id == pid).first()
        wf.job_id = "analyze-newerlease"
        db.commit()
    finally:
        db.close()
    # A stale queued job carrying an old lease must not execute or fail the project
    WorkflowRunner().run_job({"project_id": pid, "job_type": "analyze", "params": {}, "lease": "analyze-oldlease"})
    db = SessionLocal()
    try:
        p = db.get(Project, pid)
        assert p.status.value == "CREATED"
        wf = db.query(WorkflowState).filter(WorkflowState.project_id == pid).first()
        assert wf.job_id == "analyze-newerlease"
    finally:
        db.close()


def test_startup_recovers_lost_analyze_trigger(client, user_headers, project):
    from app.core.database import SessionLocal
    from app.models.project import Project, WorkflowState
    from app.main import _recover_stale_job_leases

    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    db = SessionLocal()
    try:
        wf = db.query(WorkflowState).filter(WorkflowState.project_id == pid).first()
        wf.job_id = "analyze-deadprocess"
        db.commit()
    finally:
        db.close()
    _recover_stale_job_leases()
    w = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()
    assert w["status"] == "PLANNING", w
    assert client.get(f"/api/projects/{pid}/analysis", headers=user_headers).status_code == 200


def test_duplicate_approval_rejected(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    client.post(f"/api/projects/{pid}/planning", headers=user_headers)
    client.post(f"/api/projects/{pid}/prototype/generate", headers=user_headers)
    assert client.post(f"/api/projects/{pid}/prototype/approve", json={}, headers=user_headers).status_code == 200
    # second approval of the same prototype version must be rejected
    r = client.post(f"/api/projects/{pid}/prototype/approve", json={}, headers=user_headers)
    assert r.status_code == 409


def test_project_ownership_enforced(client, user_headers, project):
    pid = project["id"]
    other = auth_headers_for(client, f"other_{uuid.uuid4().hex[:8]}@example.com")
    assert client.get(f"/api/projects/{pid}", headers=other).status_code == 403
    assert client.post(f"/api/projects/{pid}/requirements/analyze", headers=other).status_code == 403
    assert client.delete(f"/api/projects/{pid}", headers=other).status_code == 403
    assert client.get(f"/api/projects/{pid}/workflow", headers=other).status_code == 403


def test_cancel_and_retry(client, user_headers, project):
    pid = project["id"]
    # nothing running on a fresh project
    assert client.post(f"/api/projects/{pid}/cancel", headers=user_headers).status_code == 409
    assert client.post(f"/api/projects/{pid}/retry", headers=user_headers).status_code == 409

    # idle in PLANNING (no active job lease) -> cancel must be rejected truthfully
    submit_requirement(client, user_headers, pid)
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    r = client.post(f"/api/projects/{pid}/cancel", headers=user_headers)
    assert r.status_code == 409
    assert "no active workflow job" in r.json()["error"]["message"].lower()

    # with an active job lease, cancel is accepted and flags the workflow
    from app.core.database import SessionLocal
    from app.models.project import WorkflowState

    db = SessionLocal()
    try:
        wf = db.query(WorkflowState).filter(WorkflowState.project_id == pid).first()
        wf.job_id = "plan-testlease"
        db.commit()
    finally:
        db.close()
    r = client.post(f"/api/projects/{pid}/cancel", headers=user_headers)
    assert r.status_code == 200
    db = SessionLocal()
    try:
        wf = db.query(WorkflowState).filter(WorkflowState.project_id == pid).first()
        assert wf.cancel_requested is True
    finally:
        db.close()
