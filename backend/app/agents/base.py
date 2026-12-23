"""BaseAgent: common framework — system prompts, RAG context retrieval, schema validation,
bounded retries, and observability (agent tasks, executions, events)."""

import json
import time

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.llm.base import BaseLLMProvider, LLMError
from app.agents.llm.factory import get_llm_provider
from app.core.config import settings
from app.core.logging import get_logger
from app.models.execution import AgentExecution, AgentTask
from app.models.project import Project
from app.models.user import utcnow
from app.orchestrator.events import emit_event
from app.orchestrator.recovery import infer
from app.rag.pipeline import rag_pipeline

logger = get_logger("agentforge.agents")


class BaseAgent:
    """All 14 specialized agents inherit from this class; each keeps its own role,
    prompt, output schema, and context-retrieval policy."""

    name: str = "BaseAgent"
    stage: str = ""
    task: str = ""
    output_schema: type[BaseModel]
    rag_types: list[str] = []
    rag_stage_filter: str | None = None

    def __init__(self, provider: BaseLLMProvider | None = None, agent_name: str | None = None):
        self.provider = provider or get_llm_provider(agent_name=agent_name or self.name)

    def system_prompt(self) -> str:
        raise NotImplementedError

    def retrieval_query(self, payload_input: dict) -> str:
        """Construct the RAG query from the task input (not the entire history)."""
        parts = [f"{k}: {str(v)[:220]}" for k, v in payload_input.items() if isinstance(v, str)]
        if not parts:
            parts = [json.dumps(payload_input, default=str)[:400]]
        return " | ".join(parts)

    def structured_context(self, db: Session, project: Project, payload_input: dict) -> str:
        lines = [f"project: {project.name} (id={project.id})", f"project_status: {project.status.value}"]
        for key, value in payload_input.items():
            summary = value if isinstance(value, str) else json.dumps(value, default=str)
            lines.append(f"{key}: {summary[:1600]}")
        return "\n".join(lines)

    def build_context(self, db: Session, project: Project, payload_input: dict) -> dict:
        blocks = rag_pipeline.retrieve(
            project.id,
            self.retrieval_query(payload_input),
            artifact_types=self.rag_types or None,
            stage=self.rag_stage_filter,
        )
        return {
            "context_project": self.structured_context(db, project, payload_input),
            "context_retrieved": rag_pipeline.build_context_section(blocks),
        }

    def _execute(self, db, project, task, payload_input):
        if self.task in {"validate_integration", "review_project", "security_audit", "diagnose_failure"} and "source_files" in payload_input:
            # These checks have the actual source. Avoid duplicating it via RAG,
            # build metadata, generated lockfiles and structured summaries.
            files = {k: v for k, v in payload_input["source_files"].items()
                     if not k.endswith(("package-lock.json", ".tsbuildinfo"))}
            if self.task == "diagnose_failure":
                from app.services.codegen.repair_context import diagnostic_sources
                files = diagnostic_sources(files, payload_input.get("failure_output", ""))
            if self.task == "validate_integration":
                files = {k: v for k, v in files.items() if k.endswith((".py", ".ts", ".tsx", ".js", ".jsx"))}
                payload_input = {"entities": payload_input.get("entities", []),
                                 "engineering_contract": payload_input.get("engineering_contract", {}),
                                 "contract_evidence": payload_input.get("contract_evidence", [])}
            payload_input = {**payload_input, "source_files": files}
            context = {"context_project": project.name, "context_retrieved": "Current source attached"}
        elif (self.provider.name == "free_pool" and self.task in {"design_backend", "design_frontend", "generate_tests"}
              and {"requirement", "analysis", "plan", "approved_prototype"} <= payload_input.keys()):
            context = {"context_project": project.name, "context_retrieved": "Approved design attached"}
        else:
            context = self.build_context(db, project, payload_input)
        payload = {"task": self.task, "input": payload_input, **context}
        native = self.provider.name == "free_pool" and not getattr(self, "use_opencode", False)
        gguf = self.task == "diagnose_failure" and settings.local_repair_gguf
        elapsed = 0.0
        if native and settings.ollama_hybrid and not gguf:
            from app.agents.llm.local_router import try_local
            started = time.monotonic()
            local = try_local(self.task, self.system_prompt(), payload, self.output_schema, project.owner_id)
            elapsed = time.monotonic() - started
            if local:
                return local
        elif (self.task == "diagnose_failure" and self.provider.name == "free_pool"
                and (settings.local_repair_gguf or settings.ollama_repair) and not getattr(self, "use_opencode", False)):
            from app.agents.llm.local_repair import try_repair
            local = try_repair(self.system_prompt(), payload, self.output_schema)
            if local:
                return local

        def cloud():
            nonlocal elapsed
            from app.agents.llm.http import local_elapsed
            token = local_elapsed.set(elapsed)
            elapsed = 0.0  # A later scheduled recovery owns a new pool deadline.
            try:
                return self.provider.complete_json(
                    self.system_prompt(), payload, self.output_schema, self.task, max_retries=settings.max_agent_retries)
            finally:
                local_elapsed.reset(token)

        return infer(db, project, task, cloud, repair=self.task == "diagnose_failure" or any(payload_input.get(k) for k in
                   ("edit_error", "browser_failure", "missing_interactions")))

    def run(self, db: Session, project: Project, payload_input: dict) -> BaseModel:
        """Execute the agent: retrieve context, call the LLM provider, validate output,
        record observability. Raises on failure after bounded retries."""
        task = AgentTask(project_id=project.id, agent=self.name, stage=self.stage, status="running", started_at=utcnow(), attempts=1)
        db.add(task)
        db.commit()
        db.refresh(task)
        emit_event(db, project.id, "agent_started", stage=self.stage, agent=self.name, message=f"{self.name} started")
        from app.orchestrator.cancellation import Cancelled, check
        start = time.monotonic()
        try:
            check()
            result, usage = self._execute(db, project, task, payload_input)
            check()
            duration = round((time.monotonic() - start) * 1000, 1)
            db.add(
                AgentExecution(
                    project_id=project.id,
                    agent=self.name,
                    task_id=task.id,
                    input_payload={"input_keys": sorted(payload_input.keys()), "provider": usage.get("provider") or self.provider.name, "model": usage.get("model"),
                                   **{key: usage[key] for key in ("fallback_from", "primary_model", "fallback_reason") if key in usage}},
                    output_payload=json.loads(result.model_dump_json()),
                    duration_ms=duration,
                    tokens_used=int(usage.get("tokens", 0)),
                    status="completed",
                )
            )
            task.status = "completed"
            task.attempts = int(usage.get("attempt", 1))
            task.finished_at = utcnow()
            db.commit()
            route = ""
            if settings.llm_free_only and usage.get("model"):
                route = f" · {usage.get('provider', self.provider.name)} / {usage['model']}"
            emit_event(db, project.id, "agent_completed", stage=self.stage, agent=self.name,
                       message=f"{self.name} completed{route}")
            return result
        except Cancelled:
            # The workflow finalizer closes running tasks with the lease.
            raise
        except Exception as exc:
            duration = round((time.monotonic() - start) * 1000, 1)
            task.status = "failed"
            task.error = str(exc)[:2000]
            task.attempts = (exc.details.get("attempts", 1) if isinstance(exc, LLMError)
                             else 1)
            task.finished_at = utcnow()
            db.commit()
            db.add(
                AgentExecution(
                    project_id=project.id,
                    agent=self.name,
                    task_id=task.id,
                    input_payload={"input_keys": sorted(payload_input.keys()),
                                   **({"provider": exc.provider or getattr(self.provider, "name", None),
                                       "model": exc.model or None, "error_code": exc.code}
                                      if isinstance(exc, LLMError) else {})},
                    duration_ms=duration,
                    status="failed",
                )
            )
            db.commit()
            emit_event(
                db,
                project.id,
                "agent_failed",
                stage=self.stage,
                agent=self.name,
                message=f"{self.name} failed: {str(exc)[:300]}",
                status="error",
            )
            raise
