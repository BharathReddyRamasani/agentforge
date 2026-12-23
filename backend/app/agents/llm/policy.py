"""Task ceilings in seconds. One absolute deadline includes every fallback."""
from dataclasses import dataclass

from app.core.config import settings


@dataclass(frozen=True)
class Policy:
    pool: str
    attempt: int
    total: int


TASKS = {
    "analyze_requirement": Policy("reason", 45, 120),
    "plan_application": Policy("reason", 60, 180),
    "revise_plan": Policy("reason", 60, 180),
    "design_architecture": Policy("reason", 90, 240),
    "design_database": Policy("code", 90, 240),
    "build_prototype": Policy("design", 75, 180),
    "design_prototype_journeys": Policy("design", 75, 180),
    "implement_working_prototype": Policy("design", 120, 300),
    "design_backend": Policy("code", 150, 360),
    "design_frontend": Policy("code", 150, 360),
    "validate_integration": Policy("repair", 90, 240),
    "generate_tests": Policy("repair", 120, 300),
    "diagnose_failure": Policy("repair", 120, 300),
    "review_project": Policy("review", 90, 240),
    "security_audit": Policy("review", 90, 240),
    "write_documentation": Policy("routine", 60, 180),
    "prepare_deployment": Policy("routine", 60, 180),
}


def policy(task, size=0, journeys=0):
    rule = TASKS.get(task, Policy("routine", 90, 270))
    attempt = rule.attempt
    if rule.pool == "design" and size <= 24000 and journeys <= 2:
        attempt = 45
    elif task in ("design_backend", "design_frontend") and size <= 12000:
        attempt = 90
    return Policy(rule.pool, min(settings.llm_timeout, attempt),
                  min(settings.free_pool_budget_seconds, rule.total))
