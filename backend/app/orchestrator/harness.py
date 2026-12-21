"""Run-local engineering policy. The workflow owns sequencing and approval."""
import hashlib
import re
import subprocess
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc

from app.agents import base
from app.agents.llm.free import sdk_provider
from app.core.config import settings
from app.models.project import WorkflowJob
from app.orchestrator.events import emit_event
from app.services.opencode.runtime import Cancelled, ExecutionError, limits


class EngineeringOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execution_mode: Literal["auto", "standard", "advanced"] = "auto"


def latest_job(db, project_id):
    return db.query(WorkflowJob).filter_by(project_id=project_id, kind="engineering").order_by(
        desc(WorkflowJob.created_at), desc(WorkflowJob.lease)).first()


def preference(job):
    return (job.params or {}).get("execution_mode", "auto") if job else "auto"


def signals(context, entities, assignment):
    analysis = context["analysis"]
    prototype = context["approved_prototype"]
    text = " ".join([context["requirement"], *analysis.get("technical_capabilities", [])])
    common = [
        (len(entities) >= 5, "large data model"),
        (len(analysis.get("user_roles", [])) >= 3, "multiple roles"),
        (len(prototype.get("journeys", [])) >= 4, "multiple journeys"),
        (len(analysis.get("functional_requirements", [])) >= 8 or
         len(context["plan"].get("requirement_delivery", [])) >= 8, "broad requirements"),
    ]
    specific = {
        "backend": r"payments?|stripe|webhooks?|oauth2?|machine learning|background jobs?|multi[- ]tenant|rbac",
        "frontend": r"drag[- ]and[- ]drop|offline[- ]first|canvas|interactive charts?|kanban|rich text",
    }
    if re.search(r"\b(?:" + specific[assignment] + r"|real[- ]?time|websockets?|collaborative)\b", text, re.I):
        return "specialized " + assignment + " behavior"
    if assignment == "frontend":
        common.append((len(prototype.get("screens", [])) >= 6, "many screens"))
    reasons = [reason for match, reason in common if match]
    return ", ".join(reasons) if len(reasons) >= 2 else ""


def select(mode, assignment, context, entities, provider, *, rejected=False):
    if mode == "standard":
        return False, "Standard selected"
    reason = "Advanced selected"
    if mode == "auto":
        if getattr(settings, "llm_free_only", False):
            # Free-tier OpenCode only sees OpenRouter/NVIDIA with a 4096-token output cap,
            # causing quota exhaustion and truncation. Stay on single-shot Native retries
            # (up to 16K tokens across Gemini/Groq/OpenRouter/NVIDIA) unless Advanced is chosen.
            return False, "Free-tier pool uses Native mode"
        if rejected:
            reason = "Native edits failed validation"
        elif assignment not in ("backend", "frontend"):
            reason = "Build, test or journey failed"
        else:
            reason = signals(context, entities, assignment)
            if not reason:
                return False, "Routine implementation"
    try:
        if not settings.opencode_enabled:
            raise ExecutionError("disabled")
        limits(sdk_provider(provider))
    except ExecutionError as exc:
        if mode == "advanced":
            raise ExecutionError(f"Advanced requires OpenCode ({exc}). Retry with Auto or Standard.") from exc
        return False, f"OpenCode unavailable ({exc})"
    return True, reason


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def image_available():
    try:
        result = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", settings.opencode_image],
                                timeout=10, capture_output=True)
        return result.returncode == 0 and result.stdout.startswith(b"sha256:")
    except (OSError, subprocess.TimeoutExpired):
        return False


class EngineeringHarness:
    def __init__(self, db, workflow, context, versions, *, record_compiler=None):
        self.db, self.workflow, self.context = db, workflow, context
        self.job = db.get(WorkflowJob, workflow.job_id) if workflow.job_id else None
        if (not self.job or self.job.project_id != workflow.project_id
                or self.job.kind != "engineering" or self.job.status != "running"):
            raise ExecutionError("inactive_engineering_job")
        self.mode = EngineeringOptions(execution_mode=preference(self.job)).execution_mode
        from app.services.codegen.lending import compiler_for
        self.compiler = record_compiler if self.mode != "advanced" else None
        self.compiler_reason = "Approved record contract" if self.compiler else "Approved active-loan contract"
        if not self.compiler and context.get("requirement") and context.get("analysis") and context.get("plan"):
            self.compiler = compiler_for(context, self.mode)
        self.image_ready = None
        self.decisions = []
        self.versions = versions
        self.save()

    def preflight(self, *classes):
        if self.mode == "advanced":
            for cls in classes:
                select(self.mode, cls.stage, self.context, [], base.get_llm_provider(agent_name=cls.name))

            self.image_ready = image_available()
            if not self.image_ready:
                raise ExecutionError("Advanced requires the OpenCode Docker image. Retry with Auto or Standard.")

    def require_release_checks(self):
        self.checkpoint()
        required = ("architecture", "database", "backend", "frontend", "integration",
                    "testing", "review", "security", "documentation")
        if any(self.workflow.stage_states.get(key) != "completed" for key in required):
            raise ExecutionError("incomplete_release_checks")

    def checkpoint(self):
        self.db.refresh(self.workflow)
        if self.workflow.job_id != self.job.lease:
            raise ExecutionError("stale_lease")
        if self.workflow.cancel_requested:
            raise Cancelled("cancelled")

    def save(self, **evidence):
        self.checkpoint()
        self.job.params = {**self.job.params, "execution_mode": self.mode,
                           "harness": {"policy": 1, "versions": self.versions,
                                       "decisions": list(self.decisions), **evidence}}
        self.db.commit()

    def agent(self, cls, assignment, entities, *, rejected=False):
        self.checkpoint()
        if self.compiler and assignment in ("backend", "frontend") and not rejected:
            provider, use_sdk, reason = self.compiler, False, self.compiler_reason
        else:
            provider = base.get_llm_provider(agent_name=cls.name)
            use_sdk, reason = select(self.mode, assignment, self.context, entities, provider, rejected=rejected)
        if use_sdk and self.image_ready is None:
            self.image_ready = image_available()
        if use_sdk and not self.image_ready:
            if self.mode == "advanced":
                raise ExecutionError("OpenCode image unavailable")
            use_sdk, reason = False, "OpenCode image unavailable"
        decision = {"assignment": assignment, "engine": "OpenCode" if use_sdk else "Native", "reason": reason}
        self.decisions.append(decision)
        self.save()
        emit_event(self.db, self.workflow.project_id, "engine_selected", agent=cls.name, stage=cls.stage,
                   message=f"{assignment} · {decision['engine']} · {reason}", metadata=decision)
        return cls(provider=provider, use_opencode=use_sdk)
