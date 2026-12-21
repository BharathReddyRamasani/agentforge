"""Agent output contract: Requirement Analysis Agent (AGENT 1)."""

from pydantic import BaseModel, Field, model_validator


class FeatureItem(BaseModel):
    name: str
    description: str = ""


class RequirementItem(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""


class RequirementAnalysisResult(BaseModel):
    """Structured requirements produced by the Requirement Analysis Agent."""

    project_name: str = Field(min_length=1)
    purpose: str = ""
    project_category: str = "Web Application Development"
    secondary_categories: list[str] = []
    is_hybrid: bool = False
    hybrid_label: str = ""
    target_users: list[str] = []
    user_roles: list[str] = []
    core_value_proposition: str = ""
    essential_features: list[FeatureItem] = []
    primary_user_flow: list[str] = Field(min_length=1)
    functional_requirements: list[RequirementItem] = Field(min_length=1)
    non_functional_requirements: list[RequirementItem] = []
    constraints: list[str] = []
    ambiguities: list[str] = []
    missing_requirements: list[str] = []
    clarification_questions: list[str] = []
    acceptance_criteria: list[str] = Field(min_length=1)
    technical_capabilities: list[str] = []

    @model_validator(mode="after")
    def verify_requirement_ids(self):
        ids = [r.id for r in self.functional_requirements + self.non_functional_requirements]
        if len(set(ids)) != len(ids):
            raise ValueError("Each requirement must have a unique ID")
        return self
