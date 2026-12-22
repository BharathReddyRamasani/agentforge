"""Project routes: CRUD, requirements, and prototype-validation-loop triggers.

Canonical Phase-2 paths are implemented; short aliases (/analyze, /plan, /prototype,
/feedback, /approve) are kept for compatibility. Both map to the same handlers.
"""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user, get_owned_project
from app.core.config import settings
from app.core.database import get_db
from app.models.artifacts import Approval, Feedback, PlanVersion, Prototype, RequirementVersion
from app.models.project import Project, ProjectStatus, WorkflowJob, WorkflowState
from app.models.user import User
from app.orchestrator.harness import EngineeringOptions, latest_job, preference
from app.orchestrator.state import get_or_create_workflow
from app.schemas.common import MessageResponse
from app.schemas.project import (
    ApproveInput,
    FeedbackInput,
    ProjectCreate,
    ProjectList,
    ProjectPublic,
    RequirementInput,
    RequirementPublic,
)
from app.schemas.workflow import AnalysisPublic, PlanPublic, PrototypePublic, PrototypeValidationPublic, PrototypeVersionPublic
from app.workers.queue import get_job_queue

router = APIRouter(prefix="/api/projects", tags=["projects"])

APPROVAL_STATES = {ProjectStatus.AWAITING_REVIEW}


def _public(project: Project) -> ProjectPublic:
    return ProjectPublic(
        id=project.id, project_number=project.project_number, name=project.name, description=project.description or "",
        status=project.status, current_stage=project.current_stage or "",
        progress=project.progress, approved_prototype_version=project.approved_prototype_version,
        created_at=project.created_at, updated_at=project.updated_at, owner_id=project.owner_id,
    )


JOB_STAGE = {"analyze": "analyze", "plan": "plan", "prototype": "prototype", "feedback": "prototype"}

ENGINEERING_ACTIVE = {
    "ENGINEERING", "ARCHITECTURE", "FRONTEND_DEVELOPMENT", "BACKEND_DEVELOPMENT",
    "DATABASE_DEVELOPMENT", "INTEGRATION", "TESTING", "DEBUGGING", "REVIEW",
    "SECURITY_VALIDATION", "DOCUMENTATION", "DEPLOYMENT",
}


def _trigger(db: Session, project: Project, job_type: str, params: dict | None = None, force: bool = False) -> dict:
    import uuid

    wf = get_or_create_workflow(db, project)
    if job_type in ("analyze", "plan", "prototype"):
        if project.approved_prototype_version is not None:
            raise HTTPException(status_code=409, detail="This project already has an approved prototype. Retry engineering instead.")
        if db.query(Feedback.id).filter_by(project_id=project.id, addressed_in_plan_version=None).first():
            raise HTTPException(status_code=409, detail="Resume the pending revision using Retry Workflow")
    # Duplicate-job guard: never enqueue a second job while the same phase is running.
    # force=True is reserved for the retry endpoint after it verified no active lease.
    if not force:
        stage = JOB_STAGE.get(job_type)
        if stage and (wf.stage_states or {}).get(stage) == "running":
            raise HTTPException(status_code=409, detail=f"A {job_type} job is already running for this project")
        if job_type == "engineering" and project.status.value in ENGINEERING_ACTIVE:
            raise HTTPException(status_code=409, detail="Engineering is already running for this project")
        if wf.job_id:
            raise HTTPException(status_code=409, detail=f"Job {wf.job_id} was already submitted and has not finished; wait for it or cancel it first")
    # The lease travels inside the job: a superseded (replaced/cancelled-then-retriggered)
    # job exits quietly instead of double-executing.
    lease = f"{job_type}-{uuid.uuid4().hex[:8]}"
    guard = db.query(WorkflowState).filter(
        WorkflowState.id == wf.id, WorkflowState.job_id.is_(None),
    )
    if job_type == "feedback" and not force:
        guard = guard.filter(WorkflowState.state == "AWAITING_REVIEW")
    claim = {WorkflowState.cancel_requested: False, WorkflowState.job_id: lease,
             WorkflowState.last_error: None, WorkflowState.finished_at: None}
    if force:
        # Reset stale markers only if this retry actually wins the lease.
        guard = guard.filter(WorkflowState.state == wf.state)
        claim[WorkflowState.stage_states] = {
            key: "pending" if value in ("running", "cancelled") else value for key, value in (wf.stage_states or {}).items()
        }
    claimed = guard.update(claim)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another job already owns this project")
    db.add(WorkflowJob(lease=lease, project_id=project.id, kind=job_type, params=params or {}, status="pending"))
    db.commit()
    job = {"project_id": project.id, "job_type": job_type, "params": params or {}, "lease": lease}
    try:
        get_job_queue().enqueue(job)
    except Exception:
        from app.core.logging import get_logger
        get_logger("agentforge.jobs").warning("Job persisted; worker will discover it on polling")
    return {"status": "started", "job_type": job_type}


# ------------------------------------------------------------------ CRUD

@router.post("/capabilities")
def capabilities(payload: RequirementInput, user: User = Depends(get_current_user)):
    """Inspect a draft without persisting it or invoking any model."""
    from app.services.codegen.records import parse
    spec = parse(payload.description)
    return {"local": bool(spec), "local_only": settings.llm_local_only,
            "summary": spec.plan().summary if spec else (
                "Local builds support private record apps with two to six named text fields."
                if settings.llm_local_only else
                "This brief requires AI-assisted generation. AgentForge uses local tools for scaffolding and validation. "
                "Continue with Analyze Requirements. Provider limits may delay generation.")}


@router.post("", response_model=ProjectPublic, status_code=201)
def create_project(payload: ProjectCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy import func
    db.query(User.id).filter_by(id=user.id).with_for_update().one()
    project = Project(owner_id=user.id, name=payload.name.strip(), description=payload.description or "", status=ProjectStatus.CREATED)
    db.add(project)
    db.flush()
    if db.get_bind().dialect.name == "sqlite":
        # Older SQLite tables can reuse the highest deleted ID. While holding
        # the insert transaction, skip retained file and vector namespaces.
        candidate = project.id
        while True:
            if not (Path(settings.rag_dir) / f"project_{candidate}.json").exists():
                try:
                    # Reserve even an empty namespace. Older SQLite databases may
                    # reuse an ID after deletion and UPDATE does not advance sqlite_sequence.
                    (Path(settings.workspace_dir) / str(candidate)).mkdir(parents=True, exist_ok=False)
                    break
                except FileExistsError:
                    pass
            candidate += 1
        if candidate != project.id:
            project.id = candidate
            db.flush()
            from sqlalchemy import text
            if db.execute(text("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'")).scalar():
                db.execute(text("UPDATE sqlite_sequence SET seq=:n WHERE name='projects' AND seq<:n"),
                           {"n": candidate})
    # The insert holds SQLite's writer lock. PostgreSQL serializes on the owner.
    last = db.query(func.max(Project.project_number)).filter(Project.owner_id == user.id).scalar()
    project.project_number = (last or 0) + 1
    db.add(WorkflowState(project_id=project.id, state=project.status.value, stage_states={}))
    audit(db, user.id, project.id, "project_created", f"name={project.name}")
    return _public(project)


@router.get("", response_model=ProjectList)
def list_projects(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    search: str = Query("", max_length=200),
    group: Literal["all", "active", "completed", "attention", "review"] = "all",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = db.query(Project).filter(Project.owner_id == user.id)
    if search.strip():
        base = base.filter(Project.name.icontains(search.strip(), autoescape=True))
    stopped = (ProjectStatus.FAILED, ProjectStatus.CANCELLED)
    if group == "active":
        base = base.filter(Project.status.notin_((*stopped, ProjectStatus.COMPLETED)))
    elif group == "completed":
        base = base.filter(Project.status == ProjectStatus.COMPLETED)
    elif group == "attention":
        base = base.filter(Project.status.in_(stopped))
    elif group == "review":
        base = base.filter(Project.status == ProjectStatus.AWAITING_REVIEW)
    total = base.count()
    rows = base.order_by(desc(Project.updated_at), desc(Project.id)).offset(offset).limit(limit).all()
    return ProjectList(items=[_public(p) for p in rows], total=total)


@router.get("/{project_id}", response_model=ProjectPublic)
def get_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _public(get_owned_project(project_id, user, db))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.events import AuditLog
    from app.models.notification import Notification

    project = get_owned_project(project_id, user, db)
    workflow = get_or_create_workflow(db, project)
    # Acquire the write lock and recheck the lease before removing files.
    idle = db.query(WorkflowState).filter_by(project_id=project.id, job_id=None).update(
        {WorkflowState.job_id: None}, synchronize_session=False)
    if not idle:
        raise HTTPException(status_code=409, detail="Cancel the active job before deleting the project")
    from app.models.validation import PrototypeValidation
    db.query(PrototypeValidation).filter_by(project_id=project.id).delete()
    db.query(WorkflowJob).filter_by(project_id=project.id).delete()
    from app.services.workspace import purge_project_files
    try:
        purge_project_files(project.id)
    except OSError as exc:
        db.rollback()
        raise HTTPException(409, "Project storage is busy or unsafe. Retry deletion.") from exc
    db.query(AuditLog).filter_by(project_id=project.id).update({AuditLog.project_id: None, AuditLog.detail: ""})
    db.query(Notification).filter_by(project_id=project.id).delete()
    db.delete(project)
    db.commit()
    audit(db, user.id, None, "project_deleted", f"id={project_id}")
    return None


# ------------------------------------------------------- requirements

@router.post("/{project_id}/requirements", response_model=RequirementPublic, status_code=201)
def submit_requirement(project_id: int, payload: RequirementInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if settings.llm_local_only:
        from app.services.codegen.records import parse
        if not parse(payload.description):
            raise HTTPException(422, "Local-only mode needs a tracker brief with two to six text fields.")
    version = db.query(RequirementVersion).filter(RequirementVersion.project_id == project.id).count() + 1
    req = RequirementVersion(project_id=project.id, version=version, content=payload.description, source="user", status="captured")
    db.add(req)
    db.commit()
    db.refresh(req)
    audit(db, user.id, project.id, "requirement_submitted", f"version={version}")
    return RequirementPublic(id=req.id, version=req.version, content=req.content, status=req.status, created_at=req.created_at)


@router.get("/{project_id}/requirements", response_model=list[RequirementPublic])
def list_requirements(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(RequirementVersion).filter(RequirementVersion.project_id == project.id).order_by(RequirementVersion.version).all()
    return [RequirementPublic(id=r.id, version=r.version, content=r.content, status=r.status, created_at=r.created_at) for r in rows]


# ------------------------------------------------------------- analyze

def _start_analysis(project_id: int, user: User, db: Session):
    project = get_owned_project(project_id, user, db)
    if project.status not in (ProjectStatus.CREATED, ProjectStatus.ANALYZING, ProjectStatus.FAILED, ProjectStatus.CANCELLED):
        raise HTTPException(status_code=409, detail=f"Analysis cannot start from state {project.status.value}")
    audit(db, user.id, project.id, "analysis_started", "")
    return _trigger(db, project, "analyze")


@router.post("/{project_id}/requirements/analyze", response_model=MessageResponse, status_code=202)
def analyze_requirement(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _start_analysis(project_id, user, db)
    return MessageResponse(status="started", message="Requirement analysis started")


@router.post("/{project_id}/analyze", response_model=MessageResponse, status_code=202, include_in_schema=False)
def analyze_requirement_alias(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _start_analysis(project_id, user, db)
    return MessageResponse(status="started", message="Requirement analysis started")


@router.get("/{project_id}/analysis", response_model=AnalysisPublic)
def get_analysis(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    req = db.query(RequirementVersion).filter(RequirementVersion.project_id == project.id).order_by(desc(RequirementVersion.version)).first()
    if req is None or req.analysis is None:
        raise HTTPException(status_code=404, detail="No analysis available yet")
    return AnalysisPublic(version=req.version, analysis=req.analysis, created_at=req.created_at)


# --------------------------------------------------------------- plan

def _start_planning(project_id: int, user: User, db: Session):
    project = get_owned_project(project_id, user, db)
    if project.status not in (ProjectStatus.PLANNING, ProjectStatus.ANALYZING, ProjectStatus.FAILED, ProjectStatus.CANCELLED):
        raise HTTPException(status_code=409, detail=f"Planning cannot start from state {project.status.value}")
    req = db.query(RequirementVersion).filter_by(project_id=project.id).order_by(desc(RequirementVersion.version)).first()
    if not req or not req.analysis:
        raise HTTPException(status_code=409, detail="Finish requirement analysis before planning")
    audit(db, user.id, project.id, "planning_started", "")
    return _trigger(db, project, "plan")


@router.post("/{project_id}/planning", response_model=MessageResponse, status_code=202)
def start_planning(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _start_planning(project_id, user, db)
    return MessageResponse(status="started", message="Planning started")


@router.post("/{project_id}/plan", response_model=MessageResponse, status_code=202, include_in_schema=False)
def start_planning_alias(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _start_planning(project_id, user, db)
    return MessageResponse(status="started", message="Planning started")


@router.get("/{project_id}/plan", response_model=PlanPublic)
def get_plan(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    plan = db.query(PlanVersion).filter(PlanVersion.project_id == project.id).order_by(desc(PlanVersion.version)).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="No plan available yet")
    return PlanPublic(version=plan.version, plan=plan.plan, created_at=plan.created_at)


@router.get("/{project_id}/planning", response_model=PlanPublic)
def get_planning(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Canonical planning result endpoint (alias of GET /plan)."""
    return get_plan(project_id, user, db)


# ---------------------------------------------------------- prototype

def _start_prototype(project_id: int, user: User, db: Session):
    project = get_owned_project(project_id, user, db)
    if project.status not in (ProjectStatus.PROTOTYPE_BUILDING, ProjectStatus.PLANNING, ProjectStatus.FAILED, ProjectStatus.CANCELLED):
        raise HTTPException(status_code=409, detail=f"Prototype build cannot start from state {project.status.value}")
    if not db.query(PlanVersion.id).filter_by(project_id=project.id).first():
        raise HTTPException(status_code=409, detail="Finish planning before generating a prototype")
    audit(db, user.id, project.id, "prototype_started", "")
    return _trigger(db, project, "prototype")


@router.post("/{project_id}/prototype/generate", response_model=MessageResponse, status_code=202)
def generate_prototype(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _start_prototype(project_id, user, db)
    return MessageResponse(status="started", message="Prototype build started")


@router.post("/{project_id}/prototype", response_model=MessageResponse, status_code=202, include_in_schema=False)
def generate_prototype_alias(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _start_prototype(project_id, user, db)
    return MessageResponse(status="started", message="Prototype build started")


def _latest_validation(db: Session, project_id: int, version: int) -> dict | None:
    from app.models.validation import PrototypeValidation

    row = (
        db.query(PrototypeValidation)
        .filter(PrototypeValidation.project_id == project_id, PrototypeValidation.prototype_version == version)
        .order_by(desc(PrototypeValidation.id))
        .first()
    )
    if row is None:
        return None
    return {"version": row.prototype_version, "verdict": row.verdict, "checks": row.checks or [], "created_at": row.created_at}


def _prototype_public(db: Session, project: Project) -> PrototypePublic:
    rows = db.query(Prototype).filter(Prototype.project_id == project.id).order_by(desc(Prototype.version)).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No prototype built yet")
    latest = rows[0]
    versions = [PrototypeVersionPublic(version=r.version, status=r.status, created_at=r.created_at) for r in reversed(rows)]
    return PrototypePublic(id=latest.id, version=latest.version, status=latest.status, spec=latest.spec, created_at=latest.created_at, versions=versions, validation=_latest_validation(db, project.id, latest.version))


@router.post("/{project_id}/prototype/validate", response_model=PrototypeValidationPublic)
def validate_prototype_version(project_id: int, version: int | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """(Re)run automated validation for a built prototype version without rebuilding it."""
    from app.models.validation import PrototypeValidation
    from app.services.prototype_validation import validate_review_candidate

    project = get_owned_project(project_id, user, db)
    query = db.query(Prototype).filter(Prototype.project_id == project.id)
    proto = query.filter(Prototype.version == version).first() if version is not None else query.order_by(desc(Prototype.version)).first()
    if proto is None:
        raise HTTPException(status_code=404, detail="No prototype built yet")
    report = validate_review_candidate(proto.path, proto.spec if isinstance(proto.spec, dict) else {})
    row = PrototypeValidation(project_id=project.id, prototype_version=proto.version, verdict=report.verdict, checks=[c.dump() for c in report.checks])
    db.add(row)
    proto.status = "ready" if report.verdict == "pass" else "needs_attention"
    db.commit()
    db.refresh(row)
    audit(db, user.id, project.id, "prototype_validated", f"version={proto.version} verdict={report.verdict}")
    return PrototypeValidationPublic(version=row.prototype_version, verdict=row.verdict, checks=row.checks or [], created_at=row.created_at)


@router.get("/{project_id}/prototype", response_model=PrototypePublic)
def get_prototype(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    return _prototype_public(db, project)


@router.get("/{project_id}/prototype/versions", response_model=list[PrototypeVersionPublic])
def list_prototype_versions(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(Prototype).filter(Prototype.project_id == project.id).order_by(Prototype.version).all()
    return [PrototypeVersionPublic(version=r.version, status=r.status, created_at=r.created_at) for r in rows]


# --------------------------------------------------- feedback + approve

def _submit_feedback(project_id: int, payload: FeedbackInput, user: User, db: Session):
    project = get_owned_project(project_id, user, db)
    if project.status not in APPROVAL_STATES:
        raise HTTPException(status_code=409, detail=f"Feedback is only accepted while a prototype awaits review (current: {project.status.value})")
    proto = db.query(Prototype).filter_by(project_id=project.id).order_by(desc(Prototype.version)).first()
    if proto is None or (payload.prototype_version is not None and proto.version != payload.prototype_version):
        raise HTTPException(status_code=409, detail="The reviewed prototype version has changed")
    if settings.llm_local_only:
        from app.services.codegen.records import for_plan
        req = db.query(RequirementVersion).filter_by(project_id=project.id, version=proto.requirements_version).one()
        plan = db.query(PlanVersion).filter_by(project_id=project.id, version=proto.plan_version).one()
        compiler = for_plan(db, req, plan)
        if not compiler or not compiler.revise(payload.feedback):
            raise HTTPException(422, "Local feedback supports adding text fields, up to six total. Try Add field notes.")
    fb = Feedback(project_id=project.id, prototype_version=proto.version, content=payload.feedback)
    db.add(fb)
    db.flush()
    return _trigger(db, project, "feedback", {"feedback": fb.content, "feedback_id": fb.id, "prototype_version": proto.version})



@router.post("/{project_id}/prototype/feedback", response_model=MessageResponse, status_code=202)
def submit_feedback(project_id: int, payload: FeedbackInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _submit_feedback(project_id, payload, user, db)
    return MessageResponse(status="started", message="Change request accepted — revising plan and rebuilding prototype")


@router.post("/{project_id}/feedback", response_model=MessageResponse, status_code=202, include_in_schema=False)
def submit_feedback_alias(project_id: int, payload: FeedbackInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _submit_feedback(project_id, payload, user, db)
    return MessageResponse(status="started", message="Change request accepted — revising plan and rebuilding prototype")


def _approve(project_id: int, payload: ApproveInput, user: User, db: Session):
    from app.models.notification import Notification
    from app.models.validation import PrototypeValidation

    project = get_owned_project(project_id, user, db)
    if project.status not in APPROVAL_STATES:
        raise HTTPException(status_code=409, detail=f"Approval is only possible while a prototype awaits review (current: {project.status.value})")
    latest = db.query(Prototype).filter(Prototype.project_id == project.id).order_by(desc(Prototype.version)).first()
    if latest is None:
        raise HTTPException(status_code=409, detail="No prototype to approve yet")
    # Version pinning: approving a stale (non-latest) version is rejected safely
    if payload.prototype_version is not None and payload.prototype_version != latest.version:
        raise HTTPException(status_code=409, detail=f"Prototype v{payload.prototype_version} is stale; the latest reviewable version is v{latest.version}")
    proto = latest
    # Readiness gate: only a prototype that passed mandatory validation may be approved
    validation = (
        db.query(PrototypeValidation)
        .filter(PrototypeValidation.project_id == project.id, PrototypeValidation.prototype_version == proto.version)
        .order_by(desc(PrototypeValidation.id))
        .first()
    )
    if validation is None or validation.verdict != "pass":
        raise HTTPException(status_code=409, detail=f"Prototype v{proto.version} has not passed mandatory validation and cannot be approved")
    if proto.spec and proto.spec.get("html_sha256"):
        from pathlib import Path
        from app.services.codegen.working_prototype import html_digest

        try:
            digest = html_digest(Path(proto.path).read_text(encoding="utf-8"))
        except OSError:
            digest = ""
        if digest != proto.spec["html_sha256"]:
            raise HTTPException(status_code=409, detail="The preview file differs from the validated prototype")
    # Duplicate-approval guard: only one approval per prototype version
    existing = db.query(Approval).filter(Approval.project_id == project.id, Approval.prototype_version == proto.version).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Prototype v{proto.version} was already approved")
    approval = Approval(project_id=project.id, prototype_version=proto.version, approved_by=user.id, comment=payload.comment or "")
    claimed = db.query(WorkflowState).filter_by(project_id=project.id, state="AWAITING_REVIEW", job_id=None).update({"state": "APPROVED"})
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="The review state changed or a job is active")
    project.status = ProjectStatus.APPROVED
    proto.status = "approved"
    project.approved_prototype_version = proto.version
    db.add(approval)
    db.add(Notification(user_id=user.id, project_id=project.id, type="approval", title=f"Prototype v{proto.version} approved", message="The approved prototype is now the source of truth for engineering."))
    db.commit()
    audit(db, user.id, project.id, "prototype_approved", f"version={proto.version}")
    return approval


@router.post("/{project_id}/prototype/approve", response_model=MessageResponse)
def approve_prototype(project_id: int, payload: ApproveInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    approval = _approve(project_id, payload, user, db)
    return MessageResponse(status="approved", message=f"Prototype v{approval.prototype_version} approved — engineering may now start")


@router.post("/{project_id}/approve", response_model=MessageResponse, include_in_schema=False)
def approve_prototype_alias(project_id: int, payload: ApproveInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    approval = _approve(project_id, payload, user, db)
    return MessageResponse(status="approved", message=f"Prototype v{approval.prototype_version} approved — engineering may now start")


# ------------------------------------------------- engineering control

@router.post("/{project_id}/engineering/start", response_model=MessageResponse, status_code=202)
def start_engineering(project_id: int, options: EngineeringOptions | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if project.status != ProjectStatus.APPROVED:
        raise HTTPException(status_code=409, detail=f"Engineering starts only after explicit prototype approval (current: {project.status.value})")
    mode = (options or EngineeringOptions()).execution_mode
    if settings.llm_local_only and mode == "advanced":
        raise HTTPException(422, "Use Auto or Standard for local-only builds.")
    audit(db, user.id, project.id, "engineering_started", f"mode={mode}")
    _trigger(db, project, "engineering", {"execution_mode": mode})
    return MessageResponse(status="started", message="Autonomous engineering started")


@router.post("/{project_id}/cancel", response_model=MessageResponse)
def cancel_workflow(project_id: int, lease_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    wf = get_or_create_workflow(db, project)
    if project.status == ProjectStatus.COMPLETED or (lease_id and wf.job_id != lease_id):
        raise HTTPException(status_code=409, detail="The active workflow changed. Refresh the project.")
    if not wf.job_id:
        raise HTTPException(status_code=409, detail="No active workflow job to cancel — the project is waiting (for review, approval, or its next step), not running")
    lease = wf.job_id
    # Compete atomically with the worker claim. Pending jobs and delayed
    # recoveries need no worker to acknowledge cancellation.
    stopped = db.query(WorkflowJob).filter(
        WorkflowJob.lease == lease, WorkflowJob.project_id == project.id,
        WorkflowJob.status.in_(("pending", "waiting"))).update({"status": "cancelled"})
    if not db.query(WorkflowState).filter_by(id=wf.id, job_id=lease).update({"cancel_requested": True}):
        db.rollback()
        raise HTTPException(status_code=409, detail="The active job changed. Refresh the project.")
    if stopped:
        from app.orchestrator.cancellation import finish
        finish(db, project, wf)
        audit(db, user.id, project.id, "workflow_cancelled", f"job={lease}")
        return MessageResponse(status="cancelled", message="Workflow cancelled")
    audit(db, user.id, project.id, "workflow_cancel_requested", f"job={lease}")
    return MessageResponse(status="cancelling", message="Cancellation requested — the running workflow will stop at the next checkpoint")


@router.post("/{project_id}/retry", response_model=MessageResponse, status_code=202)
def retry_workflow(project_id: int, options: EngineeringOptions | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    wf = get_or_create_workflow(db, project)
    latest = db.query(RequirementVersion).filter_by(project_id=project.id).order_by(desc(RequirementVersion.version)).first()
    # Legitimate waiting states (user action pending, or done) are not failures
    if project.status in (ProjectStatus.AWAITING_REVIEW, ProjectStatus.APPROVED, ProjectStatus.COMPLETED):
        raise HTTPException(status_code=409, detail=f"Retry is only available for failed, cancelled, or interrupted workflows (current: {project.status.value})")
    if project.status == ProjectStatus.CREATED and latest is None:
        raise HTTPException(status_code=409, detail="Submit a requirement first — there is nothing to analyze yet")
    if wf.job_id:
        raise HTTPException(status_code=409, detail="A workflow job is still active")
    has_analysis = latest is not None and latest.analysis is not None
    pending_fb = (db.query(Feedback).filter_by(project_id=project.id, addressed_in_plan_version=None)
                  .order_by(desc(Feedback.id)).first())
    has_plan = db.query(PlanVersion).filter(PlanVersion.project_id == project.id).count() > 0
    approved = project.approved_prototype_version is not None
    if approved:
        mode = options.execution_mode if options else preference(latest_job(db, project.id))
        job_type, params = "engineering", {"execution_mode": mode}
    elif pending_fb is not None:
        latest_proto = db.query(Prototype).filter_by(project_id=project.id).order_by(desc(Prototype.version)).first()
        if not latest_proto or latest_proto.version != pending_fb.prototype_version:
            raise HTTPException(status_code=409, detail="Pending feedback belongs to a different version")
        job_type, params = "feedback", {"feedback": pending_fb.content, "feedback_id": pending_fb.id,
                                        "prototype_version": pending_fb.prototype_version}
    elif has_plan:
        job_type, params = "prototype", {}
        previous = (db.query(WorkflowJob).filter_by(project_id=project.id)
                    .order_by(desc(WorkflowJob.created_at)).first())
        if previous and previous.kind in ("prototype", "feedback") and previous.status in ("failed", "interrupted") and latest:
            plan = db.query(PlanVersion).filter_by(project_id=project.id).order_by(desc(PlanVersion.version)).first()
            saved = previous.params
            if saved.get("prototype_inputs") == [latest.version, plan.version]:
                if saved.get("journey_design"):
                    for key in ("prototype_inputs", "journey_design", "source_parts"):
                        if key in saved:
                            params[key] = saved[key]
                    if saved.get("behavior_parts") and not saved.get("candidate_id"):
                        params["behavior_parts"] = saved["behavior_parts"]
                elif saved.get("journey_first_group"):
                    params.update(prototype_inputs=saved["prototype_inputs"],
                                  journey_first_group=saved["journey_first_group"])
        if (previous and previous.kind in ("feedback", "prototype")
                and previous.status in ("failed", "interrupted") and previous.params.get("candidate_id")
                and (previous.params.get("provider_recoveries") or params.get("journey_design"))):
            candidate = db.query(Prototype).filter_by(project_id=project.id).order_by(desc(Prototype.version)).first()
            if candidate and candidate.status == "needs_attention" and candidate.id == previous.params.get("candidate_id"):
                params["candidate_id"] = candidate.id
                if previous.params.get("behavior_parts"):
                    params["behavior_parts"] = previous.params["behavior_parts"]
    elif has_analysis:
        job_type, params = "plan", {}
    else:
        job_type, params = "analyze", {}
    audit(db, user.id, project.id, "workflow_retry", f"job={job_type}")
    # A retry may resume previously accepted feedback outside AWAITING_REVIEW.
    # The atomic job_id guard in _trigger still prevents competing leases.
    _trigger(db, project, job_type, params, force=True)
    return MessageResponse(status="started", message=f"Workflow resumed with job '{job_type}'")
