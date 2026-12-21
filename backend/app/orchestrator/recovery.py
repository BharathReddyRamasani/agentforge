"""Provider waits are owned by a lease. Never replay an engineering workspace."""
import time

from app.agents.llm.base import LLMError
from app.agents.llm.resilience import recovery_delay
from app.core.config import settings
from app.models.project import WorkflowJob, WorkflowState
from app.orchestrator.events import emit_event
from app.services.opencode.runtime import Cancelled


def wait_info(job):
    return (job.params or {}).get("provider_wait") if job else None


def due(job, workflow):
    wait = wait_info(job)
    return workflow.cancel_requested or not wait or wait["until"] <= time.time()


def schedule(db, workflow, job, exc, *, release):
    count = job.params.get("provider_recoveries", 0)
    # Permit a fresh timeout retry only after durable prototype progress.
    # The per-job ceiling still bounds all recoveries across stages.
    pool_timeout = exc.details.get("pool_timeout", False)
    progress = None
    if job.kind in ("prototype", "feedback"):
        progress = [bool(job.params.get("journey_first_group")), bool(job.params.get("journey_design")),
                    len(job.params.get("behavior_parts", {})), job.params.get("candidate_id"),
                    job.params.get("repairs_done", 0)]
    elif job.kind == "engineering":
        # Different agents and repair iterations have separate durable task IDs.
        progress = job.params.get("active_task_id")
    if pool_timeout and job.params.get("timeout_recovered") and job.params.get("timeout_progress") == progress:
        return False
    if not exc.retryable or count >= settings.provider_recovery_attempts:
        return False
    db.refresh(workflow)
    if workflow.job_id != job.lease or workflow.cancel_requested:
        return False
    delay = recovery_delay(count, exc)
    if delay > 300:  # never hold a job indefinitely or retry earlier than requested
        return False
    wait = {"until": time.time() + delay, "attempt": count + 1, "limit": settings.provider_recovery_attempts,
            "provider": exc.provider, "reason": exc.code}
    job.params = {**job.params, "provider_wait": wait, "provider_recoveries": count + 1}
    if pool_timeout:
        job.params = {**job.params, "timeout_recovered": True, "timeout_progress": progress}
        wait["limit"] = count + 1
    if release:
        job.status = "waiting"
    emit_event(db, job.project_id, "provider_waiting", status="waiting",
               message=f"Waiting for AI availability. Automatic retry {count + 1}/{wait['limit']} in {delay}s.",
               metadata=wait)
    return True


def resume(db, job):
    if wait_info(job):
        job.params = {k: v for k, v in job.params.items() if k != "provider_wait"}
        emit_event(db, job.project_id, "provider_resuming", message="Retrying the interrupted AI task")


def infer(db, project, task, call):
    """Hold the current stack for stages that cannot safely be restarted."""
    while True:
        try:
            return call()
        except LLMError as exc:
            if not exc.retryable:
                raise
            wf = db.query(WorkflowState).filter_by(project_id=project.id).first()
            job = db.get(WorkflowJob, wf.job_id) if wf and wf.job_id else None
            if not job or job.kind not in ("engineering", "feedback") or job.status != "running":
                raise
            if job.kind == "feedback" and job.params.get("candidate_id"):
                raise  # saved prototype can be resumed by the queue
            if job.kind == "engineering":
                job.params = {**job.params, "active_task_id": task.id}
            task.status = "waiting"
            if not schedule(db, wf, job, exc, release=False):
                raise
            while True:
                db.refresh(wf)
                if wf.cancel_requested or wf.job_id != job.lease:
                    raise Cancelled("cancelled")
                if due(job, wf):
                    break
                db.commit()
                time.sleep(1)
            task.status = "running"
            resume(db, job)
