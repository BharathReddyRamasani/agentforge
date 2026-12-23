"""Reuse validated design results, never test results, across an engineering retry."""
import hashlib
import json

from app.models.project import WorkflowJob
from app.orchestrator.events import emit_event


class ComponentResults:
    def __init__(self, harness):
        self.harness = harness
        self.db, self.job = harness.db, harness.job
        previous = self.db.query(WorkflowJob).filter(
            WorkflowJob.project_id == self.job.project_id, WorkflowJob.kind == "engineering",
            WorkflowJob.lease != self.job.lease,
        ).order_by(WorkflowJob.created_at.desc()).first()
        self.previous = (previous.params or {}).get("components", {}) if previous and previous.status == "failed" else {}
        self.previous_part = ((previous.params or {}).get("generation_part", {})
                              if previous and previous.status == "failed" else {})
        # The current lease wins over any prior manual retry. Never revive a
        # component invalidated during this lease.
        if self.job.params.get("resume_versions"):
            self.previous_part = {}
            self.previous = {**self.job.params.get("components", {}),
                             **self.job.params.get("resume_designs", {})}
        self.pending = {}

    def run(self, agent, project, inputs, *, retry=False, seed=None):
        """Never reuse a failed edit or replay a tool assignment."""
        self.harness.checkpoint()
        if getattr(agent, "use_opencode", False) or self.harness.compiler:
            self.pending.pop(agent.task, None)
            return agent.run(self.db, project, inputs)
        if retry:
            return agent.run(self.db, project, inputs)
        key = agent.task
        fingerprint = hashlib.sha256(json.dumps([
            1, project.id, self.harness.versions, self.harness.mode, agent.provider.name,
            key, agent.output_schema.model_json_schema(), inputs, seed,
        ], default=str, sort_keys=True).encode()).hexdigest()
        saved = self.previous.get(key, {})
        if saved.get("fingerprint") == fingerprint:
            try:
                value = agent.output_schema.model_validate(saved["value"])
            except (KeyError, ValueError):
                pass
            else:
                emit_event(self.db, project.id, "component_restored", stage=agent.stage,
                           message=f"Reusing {agent.stage} design. Revalidating against current inputs.")
                self.pending[key] = saved
                return value
        from app.orchestrator.generation import generate
        value = generate(self, agent, project, inputs, seed, fingerprint)
        self.pending[key] = {"fingerprint": fingerprint, "value": value.model_dump(mode="json")}
        return value

    def accept(self, agent, result, *, same_job=False):
        item = self.pending.get(agent.task) if same_job else self.pending.pop(agent.task, None)
        if not item:
            return
        self.harness.checkpoint()
        item = {**item, "value": result.model_dump(mode="json")}
        if len(json.dumps(item)) > 512000:
            return
        key = "resume_designs" if same_job else "components"
        components = {**self.job.params.get(key, {}), agent.task: item}
        params = {**self.job.params, key: components}
        if params.get("generation_part", {}).get("fingerprint") == item["fingerprint"]:
            params.pop("generation_part")
        self.job.params = params
        self.db.commit()

    def invalidate(self, agent):
        components = dict(self.job.params.get("components", {}))
        if components.pop(agent.task, None) is not None:
            self.harness.checkpoint()
            self.job.params = {**self.job.params, "components": components}
            self.db.commit()

    def clear(self):
        keys = {"generation_part", "components", "resume_designs", "resume_versions"}
        if keys.intersection(self.job.params):
            self.job.params = {k: v for k, v in self.job.params.items() if k not in keys}
            self.db.commit()
