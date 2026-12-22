"""Durable dispatch with a process-owned project lock on both supported databases."""

from contextlib import ExitStack
from pathlib import Path

from filelock import FileLock, Timeout

from sqlalchemy import func, select, text

from app.core.database import SessionLocal, engine
from app.models.execution import AgentTask
from app.models.user import utcnow
from app.models.project import Project, ProjectStatus, WorkflowJob, WorkflowState
from app.orchestrator.engine import WorkflowRunner
from app.orchestrator.recovery import due, resume


def pending_leases():
    with SessionLocal() as db:
        states = ("pending", "waiting", "running")
        # One job per owner per round. Preserve FIFO within each owner.
        order = (WorkflowJob.created_at, WorkflowJob.lease)
        position = func.row_number().over(partition_by=Project.owner_id, order_by=order)
        return list(db.scalars(select(WorkflowJob.lease).join(
            Project, Project.id == WorkflowJob.project_id
        ).where(WorkflowJob.status.in_(states)).order_by(position, *order)))


def sqlite_lock(project_id: int):
    # Scope the lock to the database, even when workers use different working directories.
    database = Path(engine.url.database or "agentforge").resolve()
    return FileLock(str(database) + f".project-{project_id}.lock", timeout=0)


def dispatch(lease: str):
    with SessionLocal() as db, ExitStack() as locks:
        job = db.get(WorkflowJob, lease)
        if job is None or job.status not in ("pending", "waiting", "running"):
            return
        if engine.dialect.name == "postgresql":
            lock = locks.enter_context(engine.connect())
            if not lock.scalar(text("SELECT pg_try_advisory_xact_lock(43176, :id)"), {"id": job.project_id}):
                return
        else:
            try:
                locks.enter_context(sqlite_lock(job.project_id))
            except Timeout:
                return
        db.refresh(job)
        workflow = db.query(WorkflowState).filter_by(project_id=job.project_id).one()
        if job.status not in ("pending", "waiting", "running"):
            return
        if workflow.job_id != lease:
            job.status = "superseded"
            db.commit()
            return
        if job.status == "running":
            # Acquiring the project lock proves that no matching worker still owns it.
            # Preserve any partial files and require a human retry.
            from app.services.opencode.adapter import recover
            recover(db, lease)
            project = db.get(Project, job.project_id)
            db.refresh(workflow)
            if workflow.cancel_requested:
                from app.orchestrator.cancellation import finish
                finish(db, project, workflow)
                return
            project.status = ProjectStatus.FAILED
            workflow.state = "FAILED"
            workflow.job_id = None
            workflow.finished_at = utcnow()
            workflow.last_error = "Worker interrupted. Retry from the persisted project state."
            workflow.stage_states = {k: "failed" if v == "running" else v
                                     for k, v in (workflow.stage_states or {}).items()}
            db.query(AgentTask).filter(AgentTask.project_id == job.project_id,
                                       AgentTask.status.in_(("running", "waiting"))).update(
                {"status": "failed", "error": workflow.last_error, "finished_at": workflow.finished_at})
            job.status = "interrupted"
            db.commit()
            return
        if job.status == "waiting" and not due(job, workflow):
            return
        claimed = db.query(WorkflowJob).filter_by(lease=lease, status=job.status).update({"status": "running"})
        db.commit()
        if not claimed:
            return
        if not workflow.cancel_requested:
            resume(db, job)
        WorkflowRunner().run_job({"lease": lease, "project_id": job.project_id, "job_type": job.kind, "params": job.params})
        db.refresh(job)
        if job.status != "running":
            return
        project = db.get(Project, job.project_id)
        db.refresh(project)
        job.status = project.status.value.lower() if project.status in (ProjectStatus.FAILED, ProjectStatus.CANCELLED) else "completed"
        db.commit()
