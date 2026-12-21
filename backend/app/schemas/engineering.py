"""Agent output contracts: engineering & quality agents (4, 8-14)."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field


class FileArtifact(BaseModel):
    path: str
    content: str


class SourceEdit(BaseModel):
    """An exact replacement in an application source file, or a new file when before is empty."""

    path: str
    before: str
    after: str


class CodeGenResult(BaseModel):
    """Structured output of code-generation agents (frontend/backend/database/tests/docs/deploy)."""

    files: list[FileArtifact] = []
    notes: str = ""


class ApiEndpoint(BaseModel):
    method: str
    path: str
    description: str = ""
    auth_required: bool = True


class BackendDesignResult(BaseModel):
    """API design produced by the Backend Agent (AGENT 6); materialized by the codegen service."""

    endpoints: list[ApiEndpoint] = []
    edits: list[SourceEdit] = []
    notes: str = ""


class FrontendDesignResult(BaseModel):
    """Page/component design produced by the Frontend Agent (AGENT 5); materialized by codegen."""

    pages: list[str] = []
    edits: list[SourceEdit] = []
    components: list[str] = []
    notes: str = ""


class BackendImplementationResult(BackendDesignResult):
    edits: list[SourceEdit] = Field(min_length=1)


class FrontendImplementationResult(FrontendDesignResult):
    edits: list[SourceEdit] = Field(min_length=1)


class BackendAssignment(BackendDesignResult):
    notes: str = Field(min_length=1)
    edits: list[SourceEdit] = Field(default_factory=list, max_length=0)


class FrontendAssignment(FrontendDesignResult):
    notes: str = Field(min_length=1)
    edits: list[SourceEdit] = Field(default_factory=list, max_length=0)


class ArchitectureResult(BaseModel):
    """System architecture produced by the Architecture Agent (AGENT 4)."""

    summary: str = Field(min_length=1)
    frontend_architecture: str = ""
    backend_architecture: str = ""
    database_architecture: str = ""
    api_endpoints: list[ApiEndpoint] = []
    modules: list[str] = []
    dependencies: list[str] = []
    auth_architecture: str = ""
    integration_architecture: str = ""
    deployment_architecture: str = ""


class ReviewFinding(BaseModel):
    severity: str = "info"
    area: str = ""
    finding: str
    suggestion: str = ""


class ReviewResult(BaseModel):
    """Structured review results from the Review/Critic Agent (AGENT 11)."""

    requirement_compliance: str = Field(min_length=1)
    architecture_consistency: str = Field(min_length=1)
    implementation_completeness: str = Field(min_length=1)
    code_quality: str = Field(min_length=1)
    findings: list[ReviewFinding] = []
    verdict: str = Field(min_length=1)


SecurityDecision = Annotated[Literal["pass", "fail"], BeforeValidator(
    lambda value: value.strip().lower() if isinstance(value, str) else value)]


class SecurityCheck(BaseModel):
    area: str
    status: SecurityDecision
    detail: str = ""


class SecurityResult(BaseModel):
    """Security & quality validation from the Security/Quality Agent (AGENT 12)."""

    checks: list[SecurityCheck] = Field(min_length=1)
    critical_issues: int = Field(ge=0)
    verdict: SecurityDecision


class IntegrationCheck(BaseModel):
    area: str
    status: str = Field(min_length=1)
    detail: str = ""


class IntegrationResult(BaseModel):
    """Integration validation from the Integration Agent (AGENT 8)."""

    api_connectivity: str = Field(min_length=1)
    data_flow: str = Field(min_length=1)
    auth_flow: str = Field(min_length=1)
    checks: list[IntegrationCheck] = Field(min_length=1)
    issues_fixed: list[str] = []


class DebugDiagnosis(BaseModel):
    """Diagnosis/fix output of the Debugging Agent (AGENT 10)."""

    root_cause: str = Field(min_length=1)
    responsible_component: str = ""
    fix_applied: str = ""
    files_modified: list[str] = []
    edits: list[SourceEdit] = []
