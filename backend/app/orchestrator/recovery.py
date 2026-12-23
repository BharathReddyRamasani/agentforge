"""Queue replayable inference under a pinned lease. Keep live patch work in place."""
import time

from app.agents.llm.base import LLMError
from app.agents.llm.resilience import recovery_delay
from app.core.config import settings
from app.models.project import WorkflowJob, WorkflowState
from app.orchestrator.events import emit_event
from app.orchestrator.budget import charge_attempt, reserve_job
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
        part = job.params.get("generation_part")
        if part and progress == part["stage"]:
            progress = [progress, part["fingerprint"], len(part.get("parts", []))]
    # For replayable code work allow a second delayed attempt after a
    # full model cooldown. All stages still share the global recovery cap.
    code_wait = release and job.kind == "engineering" and job.params.get("active_task_id") in ("backend", "frontend")
    repeated = pool_timeout and job.params.get("timeout_recovered") and job.params.get("timeout_progress") == progress
    if repeated and (not code_wait or job.params.get("timeout_repeated")):
        return False
    if not exc.retryable or count >= settings.provider_recovery_attempts:
        return False
    db.refresh(workflow)
    if workflow.job_id != job.lease or workflow.cancel_requested:
        return False
    delay = recovery_delay(count, exc)
    if repeated:
        delay = max(delay, settings.free_timeout_cooldown_seconds)
    if delay > (86400 if release else 300):  # never hold a job indefinitely or retry earlier than requested
        return False
    wait = {"until": time.time() + delay, "attempt": count + 1, "limit": settings.provider_recovery_attempts,
            "provider": exc.provider, "reason": exc.code}
    job.params = {**job.params, "provider_wait": wait, "provider_recoveries": count + 1}
    if pool_timeout:
        job.params = {**job.params, "timeout_recovered": True, "timeout_progress": progress}
        job.params = {**job.params, "timeout_repeated": bool(repeated)}
        wait["limit"] = min(settings.provider_recovery_attempts, count + (2 if code_wait and not repeated else 1))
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


def infer(db, project, task, call, *, repair=False):
    from app.agents.llm.http import job_charge
    if not settings.llm_free_only or not db or not task:
        return _infer(db, project, task, call)
    workflow = db.query(WorkflowState).filter_by(project_id=project.id).first()
    job = db.get(WorkflowJob, workflow.job_id) if workflow and workflow.job_id else None
    if not job or job.project_id != project.id or job.status != "running":
        return _infer(db, project, task, call)
    lease, project_id = job.lease, job.project_id

    def charge(transaction, capacity):
        reserve_job(transaction, lease, project_id, repair, capacity)
        # The transport uses a separate transaction for quota row locks.
        # Reload only the JSON column before the worker next merges a checkpoint.
        db.expire(job, ["params"])

    token = job_charge.set(charge)
    try:
        return _infer(db, project, task, call)
    finally:
        job_charge.reset(token)


def replay_versions(job, stage):
    """Only replay when every upstream native design can be rematerialized."""
    stages = ("architecture", "database", "backend", "frontend", "integration", "testing", "review", "security")
    if stage not in stages:
        return None
    harness = job.params.get("harness", {})
    versions = harness.get("versions", {})
    if not versions or any(d.get("engine") != "Native" or "fix-" in d.get("assignment", "")
                           for d in harness.get("decisions", [])):
        return None
    required = {"design_" + name for name in stages[:min(stages.index(stage), 4)]}
    if stage in ("review", "security"):
        required.add("generate_tests")
    saved = set(job.params.get("components", {})) | set(job.params.get("resume_designs", {}))
    return versions if required <= saved else None


def _infer(db, project, task, call):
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
                versions = replay_versions(job, getattr(task, "stage", None))
                if versions and settings.llm_free_only:
                    # The outer runner schedules only after unwinding the stage.
                    exc.details["engineering_resume"] = versions
                    exc.details["resume_stage"] = task.stage
                    raise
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
