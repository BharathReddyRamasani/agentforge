"""Cooperative cancellation scoped to the exact workflow lease, across workers."""
from contextvars import ContextVar

from app.models.execution import AgentTask
from app.models.project import ProjectStatus, WorkflowJob, WorkflowState
from app.models.user import utcnow
from app.orchestrator.events import emit_event
from app.services.opencode.runtime import Cancelled


active = ContextVar("workflow_cancellation", default=None)


def check():
    context = active.get()
    if context is None:
        return
    factory, project_id, lease = context
    with factory() as db:
        current = db.query(WorkflowState.cancel_requested).filter_by(
            project_id=project_id, job_id=lease).scalar()
    if current is not False:
        raise Cancelled("cancelled")


def finish(db, project, wf):
    """Publish the terminal state and release this lease in one transaction."""
    lease = wf.job_id
    if not lease:
        return
    now = utcnow()
    stages = {k: "cancelled" if v in ("running", "waiting") else v
              for k, v in (wf.stage_states or {}).items()}
    changed = db.query(WorkflowState).filter_by(id=wf.id, job_id=lease).update({
        "state": "CANCELLED", "cancel_requested": False, "job_id": None,
        "finished_at": now, "last_error": None, "stage_states": stages})
    if not changed:
        db.rollback()
        return
    project.status = ProjectStatus.CANCELLED
    job = db.get(WorkflowJob, lease)
    if job and job.project_id == project.id:
        job.status = "cancelled"
        job.params = {k: v for k, v in job.params.items() if k != "provider_wait"}
    db.query(AgentTask).filter(AgentTask.project_id == project.id,
                               AgentTask.status.in_(("running", "waiting"))).update(
        {"status": "cancelled", "finished_at": now, "error": None})
    emit_event(db, project.id, "workflow_cancelled", message="Workflow cancelled by user",
               status="cancelled", owner_id=project.owner_id, notify=True)
