"""Workflow observability + artifact APIs: status, agents, logs, memory (RAG), testing,
debugging, review, security, documentation, deployment, artifacts, downloads, preview, SSE."""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import audit, get_current_user, get_current_user_flexible, get_owned_project
from app.core.database import SessionLocal, get_db
from app.models.artifacts import Artifact
from app.models.events import ProjectEvent
from app.models.execution import AgentTask, DebugRecord, EngineeringExecution, TestRun
from app.models.notification import Notification
from app.models.project import Project, WorkflowState, WorkflowJob
from app.orchestrator.recovery import wait_info
from app.orchestrator.budget import budget_info
from app.models.quality import ReviewRecord, SecurityRecord
from app.models.user import User
from app.orchestrator.harness import digest, latest_job, preference
from app.orchestrator.state import STAGE_DEFS, get_or_create_workflow
from app.rag.pipeline import rag_pipeline
from app.schemas.common import MessageResponse
from app.schemas.workflow import (
    AgentStatusPublic,
    ArtifactPublic,
    DebugPublic,
    DownloadPackage,
    EngineeringExecutionPublic,
    MemoryBlock,
    NotificationPublic,
    ProjectEventPublic,
    ReviewPublic,
    SecurityPublic,
    StageStatus,
    TestRunPublic,
    WorkflowStatus,
)
from app.services import packaging, workspace

router = APIRouter(prefix="/api/projects", tags=["workflow"])


def _stages(wf: WorkflowState | None, project: Project) -> list[StageStatus]:
    states = (wf.stage_states or {}) if wf else {}
    current = project.status.value
    items = []
    for key, label, mapped in STAGE_DEFS:
        if key in states:
            status = states[key]
        elif current in mapped and wf and wf.job_id:
            # PLANNING and PROTOTYPE_BUILDING are also idle handoff states.
            status = "running"
        elif current in ("COMPLETED",):
            status = "completed"
        else:
            status = "pending"
        items.append(StageStatus(key=key, label=label, status=status))
    return items


@router.get("/{project_id}/workflow", response_model=WorkflowStatus)
def get_workflow(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    wf = get_or_create_workflow(db, project)
    last_task = db.query(AgentTask).filter(AgentTask.project_id == project.id).order_by(desc(AgentTask.id)).first()
    current_agent = last_task.agent if last_task and last_task.status == "running" else None
    job = latest_job(db, project.id) if project.approved_prototype_version else None
    active = db.get(WorkflowJob, wf.job_id) if wf.job_id else None
    current = active or db.query(WorkflowJob).filter_by(project_id=project.id).order_by(
        desc(WorkflowJob.created_at), desc(WorkflowJob.lease)).first()
    return WorkflowStatus(
        free_budget=budget_info(current) if current and "native_requests" in current.params else None,
        provider_wait=wait_info(active),
        execution_mode=preference(job), harness=job.params.get("harness") if job else None,
        status=project.status.value, stage=project.current_stage or "", progress=project.progress,
        current_agent=current_agent, stages=_stages(wf, project), last_error=wf.last_error,
        cancel_requested=wf.cancel_requested, active_job=wf.job_id,
        started_at=wf.started_at, finished_at=wf.finished_at,
    )


@router.get("/{project_id}/evidence")
def project_evidence(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Project history and latest release metrics without prompts, source, tokens or raw logs."""
    from app.models.execution import AgentExecution
    from app.models.validation import PrototypeValidation

    project = get_owned_project(project_id, user, db)
    workflow = get_workflow(project_id, user, db)
    calls = []
    rows = (db.query(AgentExecution.agent, AgentExecution.input_payload, AgentExecution.duration_ms,
                     AgentExecution.status, AgentExecution.created_at, AgentTask.attempts)
            .outerjoin(AgentTask, AgentTask.id == AgentExecution.task_id)
            .filter(AgentExecution.project_id == project_id).order_by(AgentExecution.id))
    for agent, meta, duration, status, created, attempts in rows:
        meta = meta or {}
        calls.append(dict(agent=agent, status=status, attempts=attempts, duration_ms=duration,
                          recorded_at=created, provider=meta.get("provider"), model=meta.get("model"),
                          fallback_from=meta.get("fallback_from"), fallback_reason=meta.get("fallback_reason"),
                          error_code=meta.get("error_code")))
    tests = db.query(TestRun).filter_by(project_id=project_id).order_by(TestRun.id).all()
    review = db.query(ReviewRecord).filter_by(project_id=project_id).order_by(desc(ReviewRecord.id)).first()
    security = db.query(SecurityRecord).filter_by(project_id=project_id).order_by(desc(SecurityRecord.id)).first()
    checks = db.query(PrototypeValidation).filter_by(project_id=project_id).order_by(PrototypeValidation.id).all()
    return {
        "schema_version": 1, "project_id": project.id, "exported_at": datetime.now(timezone.utc),
        "status": workflow.status, "approved_prototype": project.approved_prototype_version,
        "execution_mode": workflow.execution_mode, "latest_engineering": workflow.harness,
        "stages": workflow.stages, "agent_history": calls,
        "prototype_checks": [{"version": row.prototype_version, "verdict": row.verdict} for row in checks],
        "test_runs": [dict(run_id=t.run_id, iteration=t.iteration, status=t.status, passed=t.passed,
                           failed=t.failed, total=t.total, created_at=t.created_at) for t in tests],
        "latest_review": review.verdict if review else None,
        "latest_security": dict(verdict=security.verdict, critical=security.critical_issues) if security else None,
    }


@router.get("/{project_id}/agents", response_model=list[AgentStatusPublic])
def get_agents(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(AgentTask).filter(AgentTask.project_id == project.id).order_by(desc(AgentTask.id)).all()
    return [AgentStatusPublic(agent=r.agent, stage=r.stage, status=r.status, attempts=r.attempts, error=r.error, started_at=r.started_at, finished_at=r.finished_at) for r in rows]


@router.get("/{project_id}/executions", response_model=list[EngineeringExecutionPublic])
def get_executions(project_id: int, limit: int = Query(50, ge=1, le=200),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    return (db.query(EngineeringExecution).filter_by(project_id=project.id)
            .order_by(desc(EngineeringExecution.started_at)).limit(limit).all())


@router.get("/{project_id}/logs", response_model=list[ProjectEventPublic])
def get_logs(project_id: int, limit: int = Query(200, ge=1, le=2000), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(ProjectEvent).filter(ProjectEvent.project_id == project.id).order_by(desc(ProjectEvent.id)).limit(limit).all()
    return [ProjectEventPublic(id=r.id, stage=r.stage, agent=r.agent, event=r.event, message=r.message, status=r.status, progress=r.progress, created_at=r.created_at) for r in reversed(rows)]


@router.get("/{project_id}/memory", response_model=list[MemoryBlock])
def get_memory(
    project_id: int, q: str = Query("", max_length=2000), types: str = Query(""),
    version: int | None = Query(None, ge=1), top_k: int = Query(8, ge=1, le=50), user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    project = get_owned_project(project_id, user, db)
    artifact_types = [t.strip() for t in types.split(",") if t.strip()] or None
    blocks = rag_pipeline.retrieve(project.id, q or project.name, artifact_types=artifact_types, top_k=top_k, version=version)
    return [MemoryBlock(artifact_type=b.artifact_type, source=b.source, version=b.version, score=round(b.score, 3), text=b.text) for b in blocks]


@router.get("/{project_id}/testing", response_model=list[TestRunPublic])
def get_testing(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(TestRun).filter(TestRun.project_id == project.id).order_by(TestRun.id).all()
    return [TestRunPublic(run_id=r.run_id, iteration=r.iteration, total=r.total, passed=r.passed, failed=r.failed, status=r.status, output=r.output or "", created_at=r.created_at) for r in rows]


@router.get("/{project_id}/debugging", response_model=list[DebugPublic])
def get_debugging(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(DebugRecord).filter(DebugRecord.project_id == project.id).order_by(DebugRecord.id).all()
    return [DebugPublic(id=r.id, run_id=r.run_id, iteration=r.iteration, diagnosis=r.diagnosis, fix_applied=r.fix_applied, component=r.component, created_at=r.created_at) for r in rows]


@router.get("/{project_id}/review", response_model=list[ReviewPublic])
def get_review(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(ReviewRecord).filter(ReviewRecord.project_id == project.id).order_by(ReviewRecord.id).all()
    return [ReviewPublic(id=r.id, iteration=r.iteration, requirement_compliance=r.requirement_compliance, architecture_consistency=r.architecture_consistency, implementation_completeness=r.implementation_completeness, code_quality=r.code_quality, verdict=r.verdict, findings=r.findings or [], created_at=r.created_at) for r in rows]


@router.get("/{project_id}/security", response_model=list[SecurityPublic])
def get_security(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(SecurityRecord).filter(SecurityRecord.project_id == project.id).order_by(SecurityRecord.id).all()
    return [SecurityPublic(id=r.id, iteration=r.iteration, verdict=r.verdict, critical_issues=r.critical_issues, checks=r.checks or [], created_at=r.created_at) for r in rows]


def _workspace_files(project_id: int, subdir: str) -> list[dict]:
    root = workspace.project_root(project_id) / subdir
    if not root.exists():
        return []
    items = []
    for f in sorted(root.rglob("*")):
        if f.is_file():
            items.append({"name": f.relative_to(root).as_posix(), "size": f.stat().st_size, "path": f.relative_to(workspace.project_root(project_id)).as_posix()})
    return items


@router.get("/{project_id}/documentation", response_model=list[dict])
def get_documentation(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    # Documentation ships inside the generated application it describes.
    files = []
    app_root = workspace.project_root(project_id) / "application"
    readme = app_root / "README.md"
    if readme.exists():
        files.append({"name": "README.md", "size": readme.stat().st_size, "path": "application/README.md"})
    docs_dir = app_root / "docs"
    if docs_dir.exists():
        for f in sorted(docs_dir.rglob("*")):
            if f.is_file():
                files.append({"name": f.name, "size": f.stat().st_size, "path": "application/docs/" + f.relative_to(docs_dir).as_posix()})
    # legacy workspace-level documentation dir (if present)
    for extra in _workspace_files(project_id, "documentation"):
        if not any(f["path"].endswith(extra["name"]) for f in files):
            files.append(extra)
    return files


@router.get("/{project_id}/deployment", response_model=list[dict])
def get_deployment(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return _workspace_files(project_id, "application/deployment")


@router.get("/{project_id}/artifacts", response_model=list[ArtifactPublic])
def get_artifacts(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    rows = db.query(Artifact).filter(Artifact.project_id == project.id).order_by(Artifact.id).all()
    return [ArtifactPublic(id=r.id, artifact_type=r.artifact_type, name=r.name, version=r.version, stage=r.stage, size=r.size, created_at=r.created_at) for r in rows]


@router.get("/{project_id}/artifacts/{artifact_id}/download")
def download_artifact(project_id: int, artifact_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user_flexible(request, db)
    project = get_owned_project(project_id, user, db)
    row = db.query(Artifact).filter(Artifact.project_id == project.id, Artifact.id == artifact_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    path = Path(row.path)
    if not path.exists() or path.is_dir():
        raise HTTPException(status_code=404, detail="Artifact file is not available for direct download")
    audit(db, user.id, project.id, "artifact_downloaded", f"artifact={row.name}")
    return FileResponse(str(path), filename=Path(row.name).name)


PACKAGE_KINDS = ("prototype", "application", "docs", "deployment", "full")


@router.get("/{project_id}/downloads", response_model=list[DownloadPackage])
def list_downloads(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if project.status.value != "COMPLETED":
        return []
    return available_packages(project.id)


def available_packages(project_id: int) -> list[DownloadPackage]:
    from app.core.config import settings
    directory = Path(settings.workspace_dir) / str(project_id) / "artifacts"
    items = []
    for kind in PACKAGE_KINDS:
        filename = packaging.PACKAGE_NAMES[kind]
        path = directory / filename
        try:
            size = path.stat().st_size if path.is_file() else 0
        except FileNotFoundError:
            continue
        if not size:
            continue
        items.append(DownloadPackage(kind=kind, filename=filename, size=size, url=f"/api/projects/{project_id}/download?type={kind}"))
    return items


@router.get("/{project_id}/download")
def download_package(project_id: int, type: str = Query("full"), request: Request = None, db: Session = Depends(get_db)):
    user = get_current_user_flexible(request, db)
    project = get_owned_project(project_id, user, db)
    if type not in PACKAGE_KINDS:
        raise HTTPException(status_code=400, detail=f"Unknown package type '{type}'. Use one of: {', '.join(PACKAGE_KINDS)}")
    if project.status.value != "COMPLETED":
        raise HTTPException(status_code=409, detail="Packages become available after engineering completes")
    path = workspace.artifacts_dir(project.id) / packaging.PACKAGE_NAMES[type]
    if not path.is_file() or path.stat().st_size == 0:
        raise HTTPException(status_code=409, detail="The package has not been published yet")
    job = latest_job(db, project.id)
    if job and "harness" in job.params:
        expected = job.params["harness"].get("packages", {}).get(type)
        if not expected or path.is_symlink() or digest(path) != expected:
            raise HTTPException(status_code=409, detail="Package integrity check failed")
    audit(db, user.id, project.id, "package_downloaded", f"type={type}")
    return FileResponse(str(path), filename=packaging.PACKAGE_NAMES[type], media_type="application/zip")


@router.get("/{project_id}/prototype/preview", response_class=HTMLResponse)
def preview_prototype(project_id: int, version: int | None = Query(None), request: Request = None, db: Session = Depends(get_db)):
    from app.models.artifacts import Prototype

    try:
        user = get_current_user_flexible(request, db)
    except HTTPException:
        return HTMLResponse(
            content="<html><body style='font-family:sans-serif;padding:40px;text-align:center'>"
            "<h2>Session expired</h2><p>Please reload the project page in AgentForge to continue.</p>"
            "</body></html>",
            status_code=401,
        )
    project = get_owned_project(project_id, user, db)
    query = db.query(Prototype).filter(Prototype.project_id == project.id)
    proto = query.filter(Prototype.version == version).first() if version else query.order_by(desc(Prototype.version)).first()
    if proto is None:
        raise HTTPException(status_code=404, detail="No prototype available yet")
    path = Path(proto.path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Prototype file is missing")
    html = path.read_text(encoding="utf-8")
    if proto.spec and proto.spec.get("html_sha256"):
        from app.services.codegen.working_prototype import html_digest

        if html_digest(html) != proto.spec["html_sha256"]:
            raise HTTPException(status_code=409, detail="The preview file differs from the recorded prototype")
    response = HTMLResponse(content=html)
    from app.core.config import settings

    origins = " ".join(settings.cors_origin_list) or "'self'"
    response.headers["Content-Security-Policy"] = f"frame-ancestors 'self' {origins}"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if isinstance(proto.spec, dict) and "source" in proto.spec:
        from app.services.codegen.working_prototype import preview_policy

        response.headers["Content-Security-Policy"] = preview_policy(origins)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def _application_dist(project_id: int) -> Path:
    return workspace.application_dir(project_id) / "frontend" / "dist"


@router.get("/{project_id}/application/preview")
@router.get("/{project_id}/application/preview/{file_path:path}")
def preview_application(
    project_id: int,
    file_path: str = "",
    path: str = Query(""),
    request: Request = None,
    db: Session = Depends(get_db),
):
    """Serve the trusted session host and isolate generated assets from the API origin."""
    from fastapi.responses import HTMLResponse as _HTMLResponse
    from fastapi.responses import Response

    try:
        user = get_current_user_flexible(request, db)
    except HTTPException:
        return _HTMLResponse(
            content="<html><body style='font-family:sans-serif;padding:40px;text-align:center'>"
            "<h2>Session expired</h2><p>Please reload the project page in AgentForge to continue.</p>"
            "</body></html>",
            status_code=401,
        )
    project = get_owned_project(project_id, user, db)
    dist = _application_dist(project.id)
    index = dist / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="The full-scale application has not been built yet")
    rel = (file_path or path).lstrip("/")
    target = index
    if rel:
        candidate = dist / rel
        try:
            resolved = candidate.resolve()
        except OSError:
            raise HTTPException(status_code=404, detail="Not found")
        if dist.resolve() not in resolved.parents or not resolved.is_file():
            raise HTTPException(status_code=404, detail="Not found")
        target = resolved
    from app.core.config import settings
    from app.services.application_preview import preview_page
    from app.api.deps import PREVIEW_COOKIE

    origins = " ".join(settings.cors_origin_list)
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
               "X-Content-Type-Options": "nosniff"}
    if target == index:
        try:
            page = preview_page(dist)
        except (OSError, ValueError) as exc:
            raise HTTPException(409, "Preview unavailable. Rebuild or download the application.") from exc
        headers["Content-Security-Policy"] = (
            f"frame-ancestors 'self' {origins}; default-src 'none'; frame-src 'self' about:; "
            "script-src 'unsafe-inline' data:; style-src 'unsafe-inline' data:; "
            "connect-src 'self'; img-src data: blob:; font-src data:; base-uri 'none'; form-action 'none'"
        )
        response = HTMLResponse(page, headers=headers)
        token = request.query_params.get("token")
        if token:
            response.set_cookie(PREVIEW_COOKIE, token, httponly=True, samesite="lax",
                                secure=request.url.scheme == "https", max_age=7200,
                                path=f"/api/projects/{project.id}/application/")
        return response
    headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return Response(content=target.read_bytes(), media_type="application/octet-stream", headers=headers)


@router.websocket("/{project_id}/application/session")
async def application_session(socket: WebSocket, project_id: int):
    from app.api.deps import PREVIEW_COOKIE, _user_from_token
    from app.services.application_preview import session

    scheme = "https" if socket.url.scheme == "wss" else "http"
    if socket.headers.get("origin") != f"{scheme}://{socket.url.netloc}":
        await socket.close(code=1008)
        return

    def authorize():
        with SessionLocal() as db:
            user = _user_from_token(socket.cookies.get(PREVIEW_COOKIE), db)
            project = get_owned_project(project_id, user, db)
            if project.status.value != "COMPLETED":
                raise HTTPException(409, "Engineering is incomplete")
            return user.id

    try:
        owner = await run_in_threadpool(authorize)
    except HTTPException:
        # Never accept an unauthenticated socket.
        await socket.close(code=1008)
        return
    import hashlib

    async def authorized():
        try:
            return await run_in_threadpool(authorize) == owner
        except HTTPException:
            return False

    identity = hashlib.sha256(socket.cookies[PREVIEW_COOKIE].encode()).hexdigest()
    await session(socket, workspace.application_dir(project_id), owner, identity, authorized)


def _sse_payload(e: ProjectEvent) -> dict:
    return {
        "event": e.event,
        "event_type": e.event,
        "project_id": e.project_id,
        "stage": e.stage,
        "agent": e.agent,
        "message": e.message,
        "status": e.status,
        "progress": e.progress,
        "timestamp": e.created_at.isoformat() if e.created_at else datetime.now(timezone.utc).isoformat(),
        "payload": e.metadata_json or {},
    }


@router.get("/{project_id}/events/stream")
def stream_events(project_id: int, request: Request, after: int = Query(0, ge=0), db: Session = Depends(get_db)):
    user = get_current_user_flexible(request, db)
    get_owned_project(project_id, user, db)

    try:
        cursor = max(after, int(request.headers.get("last-event-id", "0")))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event cursor")

    owner_id = user.id
    db.close()  # FastAPI can retain generator dependencies until the stream ends.

    async def event_generator():
        last_id = cursor
        idle_cycles = 0
        hello = {"event_type": "connected", "event": "connected", "project_id": project_id,
                 "message": "stream connected", "status": "ok", "progress": 0,
                 "timestamp": datetime.now(timezone.utc).isoformat(), "payload": {}}
        yield f"data: {json.dumps(hello)}\n\n"
        while True:
            status, rows = await run_in_threadpool(_event_batch, project_id, owner_id, last_id)
            if status is None:
                return
            if rows:
                idle_cycles = 0
                for last_id, payload in rows:
                    yield f"id: {last_id}\ndata: {payload}\n\n"
                if len(rows) == 100:
                    continue  # Drain a replay backlog without sleeping between batches.
            else:
                idle_cycles += 1
                if idle_cycles % 15 == 0:
                    yield ": ping\n\n"
                if status in ("COMPLETED", "FAILED", "CANCELLED") and idle_cycles > 20:
                    return
            await asyncio.sleep(1)

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _event_batch(project_id: int, owner_id: int, after: int):
    """Release the connection before awaiting clients or the next polling interval."""
    with SessionLocal() as db:
        status = db.query(Project.status).filter_by(id=project_id, owner_id=owner_id).scalar()
        if status is None:
            return None, []
        rows = (db.query(ProjectEvent).filter(ProjectEvent.project_id == project_id, ProjectEvent.id > after)
                .order_by(ProjectEvent.id).limit(100).all())
    return status.value, [(row.id, json.dumps(_sse_payload(row), default=str)) for row in rows]
