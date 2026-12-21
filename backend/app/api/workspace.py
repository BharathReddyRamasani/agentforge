"""Bounded, owner-scoped projections for the cross-project workspace."""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.workflow import available_packages
from app.core.database import get_db
from app.models.artifacts import Artifact
from app.models.events import ProjectEvent
from app.models.execution import AgentTask
from app.models.project import Project, ProjectStatus
from app.models.user import User
from app.schemas.workflow import AgentStatusPublic, ArtifactPublic, DownloadPackage, ProjectEventPublic

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


class ProjectRef(BaseModel):
    id: int
    name: str


class RecentProject(ProjectRef):
    project_number: int | None = None
    status: ProjectStatus
    current_stage: str
    progress: int
    updated_at: datetime


class Activity(BaseModel):
    project: ProjectRef
    event: ProjectEventPublic


class Task(BaseModel):
    project: ProjectRef
    agent: AgentStatusPublic


class File(BaseModel):
    project: ProjectRef
    artifact: ArtifactPublic


class Overview(BaseModel):
    counts: dict[str, int]
    projects: list[RecentProject]
    reviews: list[ProjectRef]
    activity: list[Activity]
    agents: list[Task]
    artifacts: list[File]


@router.get("/overview", response_model=Overview)
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned = db.query(Project).filter(Project.owner_id == user.id)
    counts = {status.value: n for status, n in owned.with_entities(
        Project.status, func.count(Project.id)).group_by(Project.status)}
    recent = owned.order_by(Project.updated_at.desc(), Project.id.desc())
    projects = recent.with_entities(Project.id, Project.project_number, Project.name, Project.status, Project.current_stage,
                                    Project.progress, Project.updated_at).limit(7).all()
    reviews = recent.filter(Project.status == ProjectStatus.AWAITING_REVIEW).with_entities(
        Project.id, Project.name).limit(5).all()

    def latest(model, schema, key, timestamp, limit):
        # Only select public fields. Event metadata and artifact paths can be large.
        columns = [getattr(model, field) for field in schema.model_fields]
        rows = (db.query(Project.id.label("pid"), Project.name.label("pname"), *columns)
                .join(model, model.project_id == Project.id).filter(Project.owner_id == user.id)
                .order_by(timestamp.desc().nulls_last(), model.id.desc()).limit(limit))
        return [{"project": ProjectRef(id=row.pid, name=row.pname), key: schema.model_validate(row._mapping)}
                for row in rows]

    return Overview(
        counts=counts, projects=[RecentProject.model_validate(row._mapping) for row in projects],
        reviews=[ProjectRef(id=row.id, name=row.name) for row in reviews],
        activity=latest(ProjectEvent, ProjectEventPublic, "event", ProjectEvent.created_at, 8),
        agents=latest(AgentTask, AgentStatusPublic, "agent", AgentTask.started_at, 4),
        artifacts=latest(Artifact, ArtifactPublic, "artifact", Artifact.created_at, 4),
    )


class PackageGroup(BaseModel):
    project: ProjectRef
    pkgs: list[DownloadPackage]
    unavailable: bool = False


class Downloads(BaseModel):
    items: list[PackageGroup]
    total: int


@router.get("/downloads", response_model=Downloads)
def downloads(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    completed = db.query(Project.id, Project.name).filter(
        Project.owner_id == user.id, Project.status == ProjectStatus.COMPLETED)
    total = completed.count()
    rows = completed.order_by(Project.updated_at.desc(), Project.id.desc()).offset(offset).limit(limit).all()
    groups = []
    for row in rows:
        ref = ProjectRef(id=row.id, name=row.name)
        try:
            groups.append(PackageGroup(project=ref, pkgs=available_packages(row.id)))
        except OSError:
            groups.append(PackageGroup(project=ref, pkgs=[], unavailable=True))
    return Downloads(items=groups, total=total)
