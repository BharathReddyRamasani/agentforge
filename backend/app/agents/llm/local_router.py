"""One bounded native candidate per task. Local output never grants approval."""
import ast
from dataclasses import dataclass
import re
import time
from types import SimpleNamespace

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.agents.llm.base import render_prompt
from app.agents.llm.free import record_health
from app.agents.llm.local_queue import gpu_slot
from app.agents.llm.local_repair import ollama_response
from app.agents.llm.policy import policy
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.execution import RoutePerformance
from app.core.guardrails import LLMGuardrails
from app.orchestrator.cancellation import check
from app.services.codegen.source_edits import apply_edits

SMALL = "qwen2.5-coder:1.5b"
LARGE = "qwen2.5-coder:3b"
SCHEMAS = {
    "analyze_requirement": {"RequirementAnalysisResult"},
    "implement_working_prototype": {"PreviewBehavior", "PrototypeMarkup"},
    "design_backend": {"BackendImplementationResult"},
    "design_frontend": {"FrontendImplementationResult"},
    "generate_tests": {"WorkflowTests"},
    "diagnose_failure": {"DebugDiagnosis"},
}


@dataclass(frozen=True)
class Route:
    model: str
    output: int
    timeout: int


def choose(task, inputs, schema, size):
    if schema.__name__ not in SCHEMAS.get(task, ()) or size > 9000:
        return None
    if any(inputs.get(k) for k in ("previous_rejection", "edit_error", "browser_failure",
                                   "missing_interactions", "repair_strategy")):
        return None
    sources = inputs.get("source_files") or {}
    journeys = inputs.get("journeys") or (inputs.get("approved_prototype") or {}).get("journeys") or []
    if len(journeys) > 1 or len(sources) > 2:
        return None
    small = False
    if task == "analyze_requirement":
        brief = inputs.get("requirement", "").strip()
        if not brief or len(brief.encode()) > 450 or len(brief.splitlines()) > 4:
            return None
        small = len(brief.encode()) <= 160
    elif task == "diagnose_failure":
        if not settings.ollama_repair or not sources:
            return None
        small = len(sources) == 1 and size <= 6000
    elif task in {"design_backend", "design_frontend"} and not sources:
        return None
    elif task == "implement_working_prototype" and not journeys:
        return None
    # Leave space for template tokens and completion. Never slice source or requirements.
    output = min(768 if small else 1536, 4096 - 256 - (size + 2) // 3)
    timeout = settings.ollama_small_timeout if small else settings.ollama_large_timeout
    limits = policy(task, size)
    remaining = int(limits.total - settings.ollama_queue_seconds - 10)
    if remaining < 5:
        return None
    return Route(SMALL if small else LARGE, output, min(timeout, limits.attempt, remaining))


def validate(task, inputs, value):
    if task == "analyze_requirement":
        items = value.functional_requirements
        if not (value.purpose.strip() and value.essential_features and all(
                f.name.strip() for f in value.essential_features) and all(
                x.strip() for x in value.acceptance_criteria + value.primary_user_flow)
                and all(i.title.strip() and i.id.strip() for i in items)):
            raise ValueError("Incomplete analysis")
        words = set(re.findall(r"\w{4,}", inputs["requirement"].casefold()))
        coverage = " ".join([i.title + " " + i.description for i in items] + value.acceptance_criteria)
        if not words or len(words.intersection(re.findall(r"\w{4,}", coverage.casefold()))) < len(words) * .5:
            raise ValueError("Insufficient requirement coverage")
    elif task == "generate_tests":
        tree = ast.parse(value.source)
        if not any(isinstance(n, ast.Assert) and isinstance(n.test, ast.Compare)
                   and any(isinstance(a, (ast.Call, ast.Attribute, ast.Subscript)) for a in ast.walk(n.test))
                   for n in ast.walk(tree)):
            raise ValueError("Missing observable assertion")
    elif task == "implement_working_prototype":
        script = getattr(value, "javascript", "")
        if script and ("preview.get(" not in script or not re.search(r"onclick|addEventListener", script)):
            raise ValueError("Missing event binding")
        if script and re.search(r"preview\.(?!get\b|renderInto\b|records\b|render\b|collection\b|navigate\b)\w+", script):
            raise ValueError("Unknown preview API")
        if not script and "<" not in getattr(value, "markup", ""):
            raise ValueError("Missing markup")
    else:
        sources = inputs["source_files"]
        files = sources
        for edit in value.edits:
            if edit.path not in sources or not edit.before.strip() or not edit.after.strip():
                raise ValueError("Expected an existing source range")
            folder = "backend" if edit.path.startswith("backend/") else "frontend/src"
            if task in {"design_backend", "design_frontend"} and (task == "design_backend") != (folder == "backend"):
                raise ValueError("Wrong component")
            files = apply_edits(files, [edit], folder)
        if files == sources:
            raise ValueError("No source changes")


def try_local(task, system, payload, schema, owner_id):
    if not settings.llm_free_only or not settings.ollama_hybrid or task not in SCHEMAS:
        return None
    inputs = payload["input"]
    if schema.__name__ not in SCHEMAS[task]:
        return None
    if task in {"design_backend", "design_frontend", "diagnose_failure"}:
        system += ("\nReturn only minimal edits to the provided existing files. Copy each before range "
                   "exactly, including whitespace. Do not create new files or repeat unchanged source.")
    elif task == "implement_working_prototype" and schema.__name__ == "PreviewBehavior":
        system += ("\nInitialize the state independently of empty display elements. "
                   "Use only the described preview API functions.")
    elif task == "analyze_requirement":
        system += ("\nInclude purpose, target_users and essential_features. Cover the exact user terms in "
                   "functional requirements and acceptance criteria. Keep each item concise.")
    prompt = render_prompt(system, LLMGuardrails.sanitize_payload(payload), schema)
    route = choose(task, inputs, schema, len(prompt.encode()))
    if not route:
        return None
    candidate = SimpleNamespace(name="ollama", model=route.model)
    try:
        # Avoid repeating poor task/model combinations. Probe again after two minutes.
        with SessionLocal() as db:
            row = db.get(RoutePerformance, (task, "ollama", route.model))
            if row and row.samples >= 3 and row.penalty >= 4.5 and time.time() - row.updated < 120:
                return None
        with gpu_slot(owner_id, route.model, route.timeout) as slot:
            if slot is None:
                return None
            start = time.monotonic()
            try:
                raw = ollama_response(prompt, schema, route.timeout, model=route.model, output=route.output)
                check()
                value = schema.model_validate_json(raw)
                validate(task, inputs, value)
            except httpx.HTTPError:
                slot["outcome"] = "offline"
            except (ValueError, SyntaxError, RecursionError):
                slot["outcome"] = "online"  # Bad output is not a service outage.
            else:
                slot["outcome"] = "online"
                record_health(candidate, time.monotonic() - start, False, task)
                return value, {"provider": "ollama", "model": route.model, "attempt": 1}
            record_health(candidate, time.monotonic() - start, True, task)
    except SQLAlchemyError:
        # If the scheduler cannot prove exclusive access, leave the GPU idle.
        pass
    check()
    return None
