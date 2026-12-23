"""Free inference accounting. A retry is never evidence of progress."""
from app.agents.llm.base import LLMRequestError
from app.core.config import settings
from app.models.project import Project, WorkflowJob, WorkflowState
from app.services.opencode.runtime import Cancelled


STAGES = ("architecture", "database", "backend", "frontend", "integration", "testing",
          "review", "security", "documentation")


def budget_info(job):
    if not job:
        return None
    params = job.params or {}
    engineering = getattr(job, "kind", None) == "engineering"
    maximum = settings.free_job_max_requests
    repair_max = min(maximum, settings.free_repair_max_requests)
    initial = min(maximum, settings.free_job_initial_requests)
    repairs = min(initial, settings.free_repair_initial_requests, repair_max)
    if not engineering:
        maximum = initial = min(48, initial)
        repair_max = repairs = min(10, repairs, initial)
    state = params.get("allowance", {})
    limit = min(maximum, max(initial, state.get("total", 0)))
    return dict(kind=getattr(job, "kind", ""), used=params.get("native_requests", 0),
                limit=limit, maximum=maximum, repairs=params.get("repair_requests", 0),
                repair_limit=min(limit, repair_max, max(repairs, state.get("repair", 0))),
                repair_maximum=repair_max, extensions=state.get("extensions", 0),
                checkpoints=len(params.get("components", {})))


def charge_attempt(db, job, repair, *, completed=(), constrained=False, commit=True):
    """Apply total and repair limits together. Existing configured ceilings always win."""
    info = budget_info(job)
    params = job.params or {}
    state = dict(params.get("allowance", {}))
    progress = [stage for stage in STAGES if stage in completed]
    for key, used, limit, cap, increment in (
        ("total", info["used"], info["limit"], info["maximum"], 10 if constrained else 20),
        ("repair", info["repairs"], info["repair_limit"], info["repair_maximum"], 3 if constrained else 5),
    ):
        if (key == "repair" and not repair) or used < limit:
            continue
        if key == "repair":
            cap = min(cap, state.get("total", info["limit"]))
        marker = key + "_progress"
        advanced = set(progress).difference(state.get(marker, []))
        if limit >= cap or not advanced or info["kind"] != "engineering":
            reason = "Hard limit reached." if limit >= cap else "No new completed stage since the last extension."
            raise LLMRequestError(
                f"Free {key} request limit reached ({used}/{limit}, maximum {cap}). {reason} "
                f"Job usage {info['used']} total, including {info['repairs']} repairs. "
                "Retry can reuse eligible saved components.",
                details={"attempts": 0, "budget_exhausted": True, "budget_kind": key, **info})
        state[key] = min(cap, limit + increment)
        state[marker] = progress
        state["extensions"] = state.get("extensions", 0) + 1
    job.params = {**params, "native_requests": info["used"] + 1,
                  "repair_requests": info["repairs"] + int(repair)}
    if state:
        job.params["allowance"] = state
    if commit:
        db.commit()


def reserve_job(db, lease, project_id, repair, capacity):
    """Run inside the provider reservation transaction, before any network I/O."""
    job = db.get(WorkflowJob, lease, with_for_update=True)
    wf = db.query(WorkflowState).filter_by(project_id=project_id).first()
    if (not job or job.project_id != project_id or job.status != "running" or not wf
            or wf.job_id != lease or wf.cancel_requested):
        raise Cancelled("inactive job")
    info = budget_info(job)
    constrained = capacity["daily"] - capacity["day"] <= 20
    if not constrained and (info["used"] >= info["limit"] or (repair and info["repairs"] >= info["repair_limit"])):
        owner = db.query(Project.owner_id).filter(Project.id == project_id).scalar()
        constrained = db.query(WorkflowJob.lease).join(Project, WorkflowJob.project_id == Project.id).filter(
            Project.owner_id != owner, WorkflowJob.status.in_(("pending", "running"))).first() is not None
    completed = [k for k, v in (wf.stage_states or {}).items() if v == "completed"]
    charge_attempt(db, job, repair, completed=completed, constrained=constrained, commit=False)
