"""Project API schemas."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.project import ProjectStatus


class ProjectCreate(BaseModel):
    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        return value.strip() if isinstance(value, str) else value


    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)


class ProjectPublic(BaseModel):
    project_number: int | None = None
    id: int
    name: str
    description: str
    status: ProjectStatus
    current_stage: str
    progress: int
    approved_prototype_version: int | None
    created_at: datetime
    updated_at: datetime
    owner_id: int


class ProjectList(BaseModel):
    items: list[ProjectPublic]
    total: int


class RequirementInput(BaseModel):
    description: str = Field(min_length=10, max_length=20000)


    @field_validator("description")
    @classmethod
    def require_text(cls, value):
        if len(value.strip()) < 10:
            raise ValueError("Describe the requirement in at least ten characters")
        return value


class RequirementPublic(BaseModel):
    id: int
    version: int
    content: str
    status: str
    created_at: datetime


class FeedbackInput(BaseModel):
    prototype_version: int | None = Field(default=None, ge=1)
    @field_validator("feedback", mode="before")
    @classmethod
    def trim_feedback(cls, value):
        return value.strip() if isinstance(value, str) else value


    feedback: str = Field(min_length=3, max_length=10000)


class ApproveInput(BaseModel):
    comment: str = ""
    prototype_version: int | None = None
