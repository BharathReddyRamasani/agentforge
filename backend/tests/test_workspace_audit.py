"""Cross-project query budgets, isolation, recovery and event stream regressions."""
import asyncio
from types import SimpleNamespace

from sqlalchemy import event

from app.core.database import SessionLocal, engine
from app.models.artifacts import Artifact, Feedback, PlanVersion, Prototype, RequirementVersion
from app.models.events import ProjectEvent
from app.models.execution import AgentTask
from app.models.project import Project, ProjectStatus, WorkflowJob, WorkflowState
from app.models.user import User


def test_summary_budget_and_search(client, user_headers, project):
    pid = project["id"]
    with SessionLocal() as db:
        other = User(name="Other", email="other@example.com", password_hash="unused")
        db.add(other)
        db.flush()
        hidden = Project(owner_id=other.id, name="Hidden", status=ProjectStatus.COMPLETED)
        db.add(hidden)
        db.flush()
        for key in (pid, hidden.id):
            db.add_all([ProjectEvent(project_id=key, message=str(key)) for _ in range(15)])
            db.add(AgentTask(project_id=key, agent="Builder", stage="build"))
            db.add(Artifact(project_id=key, name="Example", artifact_type="text", path="private"))
        db.add(Project(owner_id=project["owner_id"], name="A%_B", status=ProjectStatus.AWAITING_REVIEW))
        db.add_all(Project(owner_id=project["owner_id"], name=f"Sample {n}") for n in range(505))
        db.commit()

    queries = []
    def capture(_conn, _cursor, statement, *_args):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(statement)
    event.listen(engine, "before_cursor_execute", capture)
    try:
        result = client.get("/api/workspace/overview", headers=user_headers)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert result.status_code == 200
    data = result.json()
    assert len(queries) <= 7
    assert data["counts"] == {"CREATED": 506, "AWAITING_REVIEW": 1}
    assert len(data["projects"]) == 7 and data["reviews"][0]["name"] == "A%_B"
    assert len(data["activity"]) == 8
    for field in ("activity", "agents", "artifacts"):
        assert {row["project"]["id"] for row in data[field]} == {pid}
    assert "private" not in result.text and "Hidden" not in result.text
    for term in ("a%_", "hospital"):
        matches = client.get("/api/projects", params={"search": term}, headers=user_headers).json()
        assert matches["total"] == 1
    assert client.get("/api/projects?group=review", headers=user_headers).json()["total"] == 1
    assert client.get("/api/workspace/downloads", headers=user_headers).json()["total"] == 0


def test_download_pages(client, user_headers, project, tmp_path, monkeypatch):
    from app.core.config import settings
    from app.services.packaging import PACKAGE_NAMES
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    with SessionLocal() as db:
        db.get(Project, project["id"]).status = ProjectStatus.COMPLETED
        db.add(Project(owner_id=project["owner_id"], name="Other", status=ProjectStatus.COMPLETED))
        db.commit()
    folder = tmp_path / str(project["id"]) / "artifacts"
    folder.mkdir(parents=True)
    (folder / PACKAGE_NAMES["full"]).write_bytes(b"123")
    pages = [client.get(f"/api/workspace/downloads?limit=1&offset={i}", headers=user_headers).json() for i in range(2)]
    assert all(p["total"] == 2 and len(p["items"]) == 1 for p in pages)
    groups = {p["items"][0]["project"]["name"]: p["items"][0]["pkgs"] for p in pages}
    assert not groups["Other"] and groups[project["name"]][0]["size"] == 3


def test_retry_reuses_unaddressed_feedback(client, user_headers, project, monkeypatch):
    from app.agents.planning import PlanningAgent
    pid = project["id"]
    with SessionLocal() as db:
        db.get(Project, pid).status = ProjectStatus.FAILED
        db.query(WorkflowState).filter_by(project_id=pid).one().state = "FAILED"
        db.add(RequirementVersion(project_id=pid, content="Original brief", analysis={"ok": True}))
        db.add(PlanVersion(project_id=pid, plan={"original": True}))
        db.add(Prototype(project_id=pid, spec={}))
        db.add(Feedback(project_id=pid, prototype_version=1, content="Add a chart"))
        db.commit()
    seen = []
    def interrupt(self, db, project, analysis, plan, text, **kwargs):
        seen.append(text)
        raise RuntimeError("simulated failure before persistence")
    monkeypatch.setattr(PlanningAgent, "run_revision", interrupt)
    for _ in range(2):
        assert client.post(f"/api/projects/{pid}/retry", headers=user_headers).status_code == 202
    assert seen == ["Add a chart", "Add a chart"]
    with SessionLocal() as db:
        assert db.query(Feedback).count() == 1
        assert db.query(WorkflowJob).filter_by(kind="feedback").count() == 2


def test_bad_lease_does_not_block_other_jobs(monkeypatch):
    from app.workers import worker
    seen = []
    def dispatch(lease):
        seen.append(lease)
        if lease == "bad":
            raise RuntimeError("simulated crash")
    monkeypatch.setattr(worker, "JobQueue", lambda: SimpleNamespace(dequeue=lambda: None))
    monkeypatch.setattr(worker, "pending_leases", lambda: ["bad", "next"])
    monkeypatch.setattr(worker, "dispatch", dispatch)
    worker.run_worker_loop(once=True)
    assert seen == ["bad", "next"]


def test_stream_releases_connections_between_frames(user_headers, project):
    from app.api.workflow import stream_events
    pid = project["id"]
    with SessionLocal() as db:
        db.add_all(ProjectEvent(project_id=pid, message=str(i)) for i in range(3))
        db.commit()
        first = db.query(ProjectEvent.id).order_by(ProjectEvent.id).first()[0]
    request = SimpleNamespace(headers={"authorization": user_headers["Authorization"], "last-event-id": str(first)})
    async def consume():
        with SessionLocal() as db:
            before = engine.pool.checkedout()
            stream = stream_events(pid, request, after=0, db=db).body_iterator
            try:
                assert "connected" in await anext(stream)
                assert engine.pool.checkedout() == before
                assert f"id: {first + 1}" in await anext(stream)
                assert engine.pool.checkedout() == before
            finally:
                await stream.aclose()
    asyncio.run(consume())


def test_interrupted_sqlite_job_only_recovered_after_lock_release(project):
    from app.workers.jobs import dispatch, pending_leases, sqlite_lock
    pid = project["id"]
    with SessionLocal() as db:
        db.get(Project, pid).status = ProjectStatus.BACKEND_DEVELOPMENT
        wf = db.query(WorkflowState).filter_by(project_id=pid).one()
        wf.job_id = "abandoned"
        wf.stage_states = {"plan": "completed", "backend": "running"}
        db.add(WorkflowJob(project_id=pid, lease=wf.job_id, kind="engineering", status="running"))
        db.add(AgentTask(project_id=pid, stage="backend", agent="Builder", status="running"))
        db.commit()
    with sqlite_lock(pid):
        dispatch("abandoned")
        assert "abandoned" in pending_leases()
    dispatch("abandoned")
    assert "abandoned" not in pending_leases()
    with SessionLocal() as db:
        wf = db.query(WorkflowState).filter_by(project_id=pid).one()
        assert wf.job_id is None and wf.state == "FAILED"
        assert wf.stage_states == {"plan": "completed", "backend": "failed"}
        assert db.get(WorkflowJob, "abandoned").status == "interrupted"
        assert db.query(AgentTask).one().status == "failed"


def test_idle_plan_and_prototype_handoffs_are_pending():
    from app.api.workflow import _stages
    for status, key in [(ProjectStatus.PLANNING, "plan"), (ProjectStatus.PROTOTYPE_BUILDING, "prototype")]:
        wf = WorkflowState(stage_states={})
        project = Project(status=status)
        assert next(s for s in _stages(wf, project) if s.key == key).status == "pending"
        wf.job_id = "active"
        assert next(s for s in _stages(wf, project) if s.key == key).status == "running"


def test_queued_analysis_can_be_cancelled_before_worker_starts(client, user_headers, project):
    from app.workers.jobs import dispatch
    pid = project["id"]
    with SessionLocal() as db:
        wf = db.query(WorkflowState).filter_by(project_id=pid).one()
        wf.job_id = "queued"
        db.add(WorkflowJob(project_id=pid, lease="queued", kind="analyze", status="pending"))
        db.commit()
    assert client.post(f"/api/projects/{pid}/cancel", headers=user_headers).status_code == 200
    dispatch("queued")
    with SessionLocal() as db:
        assert db.get(Project, pid).status == ProjectStatus.CANCELLED
        assert db.get(WorkflowJob, "queued").status == "cancelled"
        assert not db.query(AgentTask).count()


def test_missing_inputs_do_not_enqueue_or_damage_workflow(client, user_headers, project):
    pid = project["id"]
    with SessionLocal() as db:
        db.get(Project, pid).status = ProjectStatus.FAILED
        db.commit()
    for route in ("planning", "plan", "prototype", "prototype/generate"):
        response = client.post(f"/api/projects/{pid}/{route}", headers=user_headers)
        assert response.status_code == 409
    with SessionLocal() as db:
        assert db.get(Project, pid).status == ProjectStatus.FAILED
        assert db.query(WorkflowJob).count() == 0


def test_new_project_skips_retained_storage(client, user_headers, tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "workspace_dir", str(tmp_path))
    monkeypatch.setattr(settings, "rag_dir", str(tmp_path))
    (tmp_path / "1").mkdir()
    retained = tmp_path / "project_2.json"
    retained.write_text("retained")
    response = client.post("/api/projects", json={"name": "New"}, headers=user_headers)
    assert response.status_code == 201
    pid = response.json()["id"]
    assert pid == 3
    assert retained.read_text() == "retained"
    assert client.get(f"/api/projects/{pid}/workflow", headers=user_headers).status_code == 200
    assert client.delete(f"/api/projects/{pid}", headers=user_headers).status_code == 204
    following = client.post("/api/projects", json={"name": "Another"}, headers=user_headers)
    assert following.json()["id"] > pid


def test_oversized_brief_is_rejected_before_creating_project(client, user_headers):
    result = client.post("/api/projects", headers=user_headers, json={"name": "Example", "description": "x" * 20001})
    assert result.status_code == 422
    assert client.get("/api/projects", headers=user_headers).json()["total"] == 0
