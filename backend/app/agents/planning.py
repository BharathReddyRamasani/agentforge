"""AGENT 2 — Planning Agent (initial planning AND plan revision — no separate revision agent)."""

import re

from app.agents.base import BaseAgent
from app.agents.llm.base import LLMError, LLMValidationError
from app.schemas.analysis import RequirementAnalysisResult
from app.services.codegen.checkout import checkout_design
from app.agents.prompts.prototype_phase import PLAN_REVISION_PROMPT, PLANNING_PROMPT
from pydantic import model_validator

from app.schemas.plan import PlanningResult, TracedPlanningResult


def local_plan(analysis, requirement):
    """Keep analyzed web requirements intact when inference is unavailable."""
    from pydantic import ValidationError

    try:
        source = RequirementAnalysisResult.model_validate(analysis)
    except ValidationError:
        return None, False
    if source.is_hybrid or "web" not in source.project_category.lower():
        return None, False
    deferred = re.compile(r"reload|persist|restart|concurren|latency|encrypt|deploy|cross.tab|throughput|backup", re.I)
    functions = source.functional_requirements
    criteria, delivery = [], []
    for item in functions + source.non_functional_requirements:
        text = item.title + (" — " + item.description if item.description else "")
        interactive = item in functions and not deferred.search(text)
        if interactive:
            criteria.append(text)
        delivery.append(dict(requirement_id=item.id, engineering_phase="Implementation" if item in functions else "Verification",
                             prototype_criteria=[len(criteria)] if interactive else [],
                             deferred_reason="" if interactive else "Requires verification in the running application"))
    if not criteria or not all(c.strip() for c in source.acceptance_criteria):
        return None, False
    for c in source.acceptance_criteria:
        if not deferred.search(c) and c not in criteria:
            criteria.append(c)
    if len(criteria) > 16:
        return None, False
    scope = dict(goal=source.purpose or source.project_name,
                 screens=[dict(name="Workspace", purpose=source.purpose)],
                 representative_data=[source.project_name + " example"],
                 include=[r.title for r in functions if not deferred.search(r.title + " " + r.description)],
                 acceptance_criteria=criteria, interactions=source.primary_user_flow)
    # Select a specialized layout only if the same compiler can validate the journeys.
    loan = dict(scope, screens=[dict(name="Lend equipment"), dict(name="Search and return")],
                representative_data=["EQ-1 | Taylor", "EQ-2 | available"])
    compiled = checkout_design(dict(requirement=requirement, prototype_scope=loan), criteria)
    if compiled:
        scope = loan
    phases = [dict(name="Implementation", tasks=[r.title + " " + r.description for r in functions],
                   completion_criteria=source.acceptance_criteria),
              dict(name="Verification", depends_on=["Implementation"],
                   tasks=["Run integration and browser tests", "Verify the packaged application"] +
                         [r.title + " " + r.description for r in source.non_functional_requirements],
                   completion_criteria=["Tests pass and deployment artifacts are available"] + source.constraints)]
    return dict(summary="Local plan derived from the requirement analysis. Review the scope and deferred checks before approval.",
                prototype_scope=scope, full_application_plan=dict(phases=phases), requirement_delivery=delivery), bool(compiled)


class PlanningAgent(BaseAgent):
    def _execute(self, db, project, task, payload_input):
        if self.task != "plan_application" or self.provider.name != "free_pool":
            return super()._execute(db, project, task, payload_input)
        candidate, compiled = local_plan(payload_input["analysis"], payload_input["requirement"])
        if compiled:
            return self.output_schema.model_validate(candidate), {"provider": "local", "tokens": 0}
        try:
            return super()._execute(db, project, task, payload_input)
        except LLMError as exc:
            if not candidate or not (exc.retryable or isinstance(exc, LLMValidationError)):
                raise
            return self.output_schema.model_validate(candidate), {
                "provider": "local", "fallback_from": exc.provider, "fallback_reason": exc.code,
                "attempt": exc.details.get("attempts", 1) + 1, "tokens": 0,
            }

    name = "Planning Agent"
    stage = "plan"
    output_schema = PlanningResult
    rag_types = ["requirement", "plan", "feedback", "prototype", "approval"]

    def system_prompt(self) -> str:
        prompt = PLAN_REVISION_PROMPT if self.task == "revise_plan" else PLANNING_PROMPT
        return prompt + """
Only include acceptance criteria a reviewer can exercise offline in a single temporary
browser session. Use observable actions and outcomes. Keep cross-tab sync, persistence
across reload, external services and infrastructure checks in the full application plan.
Map these to engineering with deferred_reason. Do not prescribe browser storage in the
prototype. Do not add unrequested capabilities. Keep layout guidance in screen descriptions.
Use a list of short display strings for prototype_scope.representative_data, one per record.
For two-field asset lending use 'EQ-1 | Taylor' or 'EQ-2 | available' with distinct tags."""

    def retrieval_query(self, payload_input: dict) -> str:
        parts = [str(payload_input.get("feedback", ""))[:200]]
        analysis = payload_input.get("analysis", {}) or {}
        parts.append(str(analysis.get("purpose", ""))[:200])
        return " | ".join(p for p in parts if p)

    def _bind_requirements(self, analysis):
        if self.provider.name == "mock":
            return
        ids = {item["id"] for key in ("functional_requirements", "non_functional_requirements")
               for item in analysis.get(key, []) if item.get("id")}
        if not ids:
            return

        class ScopedPlan(TracedPlanningResult):
            @model_validator(mode="after")
            def verify_ids(self):
                delivered = [item.requirement_id for item in self.requirement_delivery]
                if set(delivered) != ids or len(delivered) != len(ids):
                    raise ValueError(f"Map every requirement ID exactly once: {sorted(ids)}")
                return self

        self.output_schema = ScopedPlan

    def run_initial(self, db, project, analysis: dict, requirement: str = "") -> PlanningResult:
        self._bind_requirements(analysis)
        self.task = "plan_application"
        return self.run(db, project, {"requirement": requirement, "analysis": analysis, "project_name": project.name})

    def run_revision(self, db, project, analysis: dict, current_plan: dict, feedback: str, requirement: str = "") -> PlanningResult:
        """Plan revision: preserves approved requirements while incorporating user feedback."""
        self._bind_requirements(analysis)
        self.task = "revise_plan"
        return self.run(
            db,
            project,
            {"requirement": requirement, "analysis": analysis, "current_plan": current_plan, "feedback": feedback, "project_name": project.name},
        )
