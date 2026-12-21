"""Agent output contract: Planning Agent (AGENT 2)."""

import json
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class PlanTheme(BaseModel):
    primary_color: str = "#4f46e5"
    accent_color: str = "#0ea5e9"
    background_color: str = "#f8fafc"


class PlanScreen(BaseModel):
    name: str
    purpose: str = ""
    sections: list[str] = []


class PrototypeScope(BaseModel):
    goal: str = ""
    screens: list[PlanScreen] = Field(min_length=1)
    acceptance_criteria: list[str] = Field(min_length=1)
    representative_data: list[str] = Field(min_length=1)
    interactions: list[str] = []
    include: list[str] = []
    out_of_scope: list[str] = []
    theme: PlanTheme | None = None

    @field_validator("representative_data", mode="before")
    @classmethod
    def normalize_samples(cls, rows):
        """Preserve structured model samples in the renderer's text contract."""
        if not isinstance(rows, list):
            return rows
        result = []
        for row in rows:
            if isinstance(row, (dict, list)):
                if not row:
                    raise ValueError("Supply nonempty example records")
                row = json.dumps(row, ensure_ascii=False, allow_nan=False)
            elif isinstance(row, (int, float)) and not isinstance(row, bool):
                row = json.dumps(row, allow_nan=False)
            if not isinstance(row, str) or not row.strip():
                raise ValueError("Supply meaningful sample text or records")
            result.append(row)
        return result


class PlanPhase(BaseModel):
    name: str
    description: str = ""
    tasks: list[str] = Field(min_length=1)
    depends_on: list[str] = []
    completion_criteria: list[str] = Field(min_length=1)


class AppStack(BaseModel):
    language: str = "Python 3.11+"
    frontend: str = "React + TypeScript + Tailwind CSS"
    backend: str = "Python FastAPI + SQLAlchemy"
    database: str = "PostgreSQL"
    ml_framework: str = ""
    data_processing: str = ""
    vector_store: str = ""
    containerization: str = "Docker + docker-compose"


class FullApplicationPlan(BaseModel):
    phases: list[PlanPhase] = Field(min_length=1)

    @model_validator(mode="after")
    def verify_execution_order(self):
        previous = set()
        for phase in self.phases:
            if not phase.name.strip() or phase.name in previous:
                raise ValueError("Phase names must be nonempty and unique")
            if not set(phase.depends_on).issubset(previous):
                raise ValueError("Dependencies must refer to earlier phases")
            previous.add(phase.name)
        return self

    stack: AppStack = AppStack()


class FeaturePriority(BaseModel):
    feature: str
    priority: Literal["high", "medium", "low"] = "medium"


class PlanningResult(BaseModel):
    """Development plan produced by the Planning Agent (initial plan or plan revision)."""

    summary: str = ""
    prototype_scope: PrototypeScope
    full_application_plan: FullApplicationPlan
    feature_priorities: list[FeaturePriority] = []
    revision_notes: str = ""


class RequirementDelivery(BaseModel):
    requirement_id: str
    prototype_criteria: list[int] = Field(default_factory=list)
    engineering_phase: str
    deferred_reason: str = Field(
        default="", description="Omit when covered. Otherwise give a concrete reason as one string."
    )

    @field_validator("deferred_reason", mode="before")
    @classmethod
    def normalize_reason(cls, value):
        # Some providers return an absence marker or a list of sentences.
        # An empty reason still requires valid prototype coverage below.
        if value is None or value is False or value == {}:
            return ""
        if isinstance(value, list) and all(isinstance(part, str) for part in value):
            value = " ".join(part.strip() for part in value if part.strip())
        if isinstance(value, str) and value.strip().casefold() in {
            "null", "none", "n/a", "not applicable", "not deferred", "false", "-"
        }:
            return ""
        return value


class TracedPlanningResult(PlanningResult):
    requirement_delivery: list[RequirementDelivery] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_delivery(self):
        phases = {phase.name for phase in self.full_application_plan.phases}
        count = len(self.prototype_scope.acceptance_criteria)
        for index, item in enumerate(self.requirement_delivery):
            if item.engineering_phase not in phases:
                raise ValueError("engineering_phase must match a planned phase name")
            if not item.prototype_criteria and not item.deferred_reason.strip():
                raise ValueError(f"requirement_delivery.{index}: supply prototype_criteria indexes or a concrete deferred_reason string")
            if any(n < 1 or n > count for n in item.prototype_criteria):
                raise ValueError(f"Prototype criterion indexes must be between 1 and {count}")
        return self
