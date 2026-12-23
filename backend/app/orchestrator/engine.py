"""Central Orchestrator: WorkflowRunner — executes the prototype validation loop and the
full-scale engineering pipeline as background jobs with checkpoints, cancellation,
bounded retries, failure handling, events and audit history."""

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents import (
    ArchitectureAgent,
    BackendAgent,
    DatabaseAgent,
    DebuggingAgent,
    DeploymentAgent,
    DocumentationAgent,
    FrontendAgent,
    IntegrationAgent,
    PlanningAgent,
    PrototypeAgent,
    RequirementAnalysisAgent,
    ReviewAgent,
    SecurityAgent,
    TestingAgent,
)
from app.agents.builders import RejectedEdits
from app.agents.llm.base import LLMError
from app.orchestrator.recovery import schedule
from app.orchestrator.components import ComponentResults
from app.orchestrator.repair import candidate_checkpoint, engineering_contract
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.models.artifacts import Artifact, Feedback, PlanVersion, Prototype, RequirementVersion
from app.models.project import Project, ProjectStatus, WorkflowJob, WorkflowState
from app.models.user import utcnow
from app.orchestrator import events as ev
from app.orchestrator.harness import EngineeringHarness, digest as package_digest
from app.orchestrator.state import InvalidTransitionError, STAGE_WEIGHTS, get_or_create_workflow, transition
from app.rag.pipeline import rag_pipeline
from app.services import packaging, workspace
from app.services.opencode.adapter import OpenCodeExecutionAdapter, verify_workspace
from app.services.opencode.runtime import Cancelled
from app.tools.frontend_build import BuildCancelled, build_frontend
from app.tools.git_tool import GitTool
from app.tools.isolated import source_payload
from app.services.codegen import records
from app.services.codegen.interactions import interaction_contract, preflight, react_controls, repair_strategy

logger = get_logger("agentforge.orchestrator")


class WorkflowCancelledError(Exception):
    pass


class WorkflowFailedError(Exception):
    pass


def _latest_requirement(db: Session, project_id: int) -> RequirementVersion | None:
    return (
        db.query(RequirementVersion)
        .filter(RequirementVersion.project_id == project_id)
        .order_by(desc(RequirementVersion.version))
        .first()
    )


def _latest_plan(db: Session, project_id: int) -> PlanVersion | None:
    return (
        db.query(PlanVersion)
        .filter(PlanVersion.project_id == project_id)
        .order_by(desc(PlanVersion.version))
        .first()
    )


def _latest_prototype(db: Session, project_id: int) -> Prototype | None:
    return (
        db.query(Prototype)
        .filter(Prototype.project_id == project_id)
        .order_by(desc(Prototype.version))
        .first()
    )


class WorkflowRunner:
    def __init__(self, db_factory=SessionLocal):
        self.db_factory = db_factory

    # ------------------------------------------------------------- job entry

    def run_job(self, job: dict) -> None:
        project_id = job.get("project_id")
        job_type = job.get("job_type")
        params = job.get("params", {}) or {}
        lease = job.get("lease")
        deferred = False
        db: Session = self.db_factory()
        from app.orchestrator import cancellation
        token = cancellation.active.set((self.db_factory, project_id, lease) if lease else None)
        try:
            project = db.get(Project, project_id)
            if project is None:
                logger.error("job references unknown project", extra={"project_id": project_id})
                return
            wf = get_or_create_workflow(db, project)
            if lease is not None and wf.job_id != lease:
                logger.info("superseded job ignored", extra={"project_id": project_id, "event": job_type})
                return
            self._check_cancel(db, project, wf)
            if job_type == "analyze":
                self._run_analyze(db, project, wf)
            elif job_type == "plan":
                self._run_plan(db, project, wf)
            elif job_type == "prototype" or (job_type == "feedback" and params.get("candidate_id")):
                self._run_prototype(db, project, wf, params.get("candidate_id"))
            elif job_type == "feedback":
                self._run_feedback(db, project, wf, params)
            elif job_type == "engineering":
                self._run_engineering(db, project, wf)
            else:
                raise WorkflowFailedError(f"Unknown job type: {job_type}")
        except (WorkflowCancelledError, Cancelled, BuildCancelled):
            try:
                db.rollback()
                project = db.get(Project, project_id)
                if project is not None:
                    wf = get_or_create_workflow(db, project)
                    db.refresh(wf)
                    if lease is None or wf.job_id == lease:
                        self._mark_cancelled(db, project, wf)
            except Exception:
                logger.exception("cancel handling crashed", extra={"project_id": project_id})
        except Exception as exc:
            logger.error(
                "workflow job failed",
                extra={"project_id": project_id, "event": job_type, "error": str(exc)[:500]},
            )
            try:
                db.rollback()
                project = db.get(Project, project_id)
                if project is not None:
                    wf = get_or_create_workflow(db, project)
                    db.refresh(wf)
                    if lease is None or wf.job_id == lease:
                        record = db.get(WorkflowJob, lease) if lease else None
                        if wf.cancel_requested:
                            self._mark_cancelled(db, project, wf)
                        elif (job_type == "engineering" and isinstance(exc, LLMError)
                              and exc.details.get("engineering_resume") and record and record.status == "running"):
                            record.params = {**record.params, "resume_versions": exc.details["engineering_resume"],
                                             "active_task_id": exc.details["resume_stage"]}
                            deferred = schedule(db, wf, record, exc, release=True)
                            if not deferred:
                                self._fail(db, project, wf, f"engineering failed: {exc}")
                        elif (isinstance(exc, LLMError) and record and record.status == "running"
                              and (job_type in ("analyze", "plan", "prototype")
                                   or (job_type == "feedback" and record.params.get("candidate_id")))):
                            deferred = schedule(db, wf, record, exc, release=True)
                            if not deferred:
                                self._fail(db, project, wf, f"{job_type} failed: {exc}")
                        else:
                            self._fail(db, project, wf, f"{job_type} failed: {exc}")
            except Exception:
                logger.exception("failure handling crashed", extra={"project_id": project_id})
        finally:
            cancellation.active.reset(token)
            # Release the job lease so cancel/retry report truthfully afterwards —
            # but never clear a NEWER lease (a retriggered job owns it now).
            try:
                if lease is not None and not deferred:
                    released = db.query(WorkflowState).filter_by(
                        project_id=project_id, job_id=lease, cancel_requested=False
                    ).update({WorkflowState.job_id: None}, synchronize_session=False)
                    if not released:
                        pending = db.query(WorkflowState).populate_existing().filter_by(
                            project_id=project_id, job_id=lease, cancel_requested=True).first()
                        if pending:
                            self._mark_cancelled(db, db.get(Project, project_id), pending)
                    db.commit()
            except Exception:
                logger.exception("Workflow lease cleanup failed", extra={"project_id": project_id})
            db.close()

    # ------------------------------------------------------------- primitives

    def _check_cancel(self, db: Session, project: Project, wf: WorkflowState) -> None:
        db.refresh(wf)
        if wf.cancel_requested:
            self._mark_cancelled(db, project, wf)
            raise WorkflowCancelledError()

    def _mark_cancelled(self, db: Session, project: Project, wf: WorkflowState) -> None:
        from app.orchestrator.cancellation import finish
        finish(db, project, wf)

    def _stage_start(self, db: Session, project: Project, wf: WorkflowState, stage: str, message: str, agent: str = "") -> None:
        self._check_cancel(db, project, wf)
        states = dict(wf.stage_states or {})
        states[stage] = "running"
        wf.stage_states = states
        project.current_stage = stage
        db.commit()
        ev.emit_event(db, project.id, "stage_started", stage=stage, agent=agent, message=message)

    def _stage_done(self, db: Session, project: Project, wf: WorkflowState, stage: str, message: str, agent: str = "") -> None:
        self._check_cancel(db, project, wf)
        states = dict(wf.stage_states or {})
        states[stage] = "completed"
        wf.stage_states = states
        project.progress = STAGE_WEIGHTS.get(stage, project.progress)
        db.commit()
        ev.emit_event(db, project.id, "stage_completed", stage=stage, agent=agent, message=message, progress=project.progress)

    def _fail(self, db: Session, project: Project, wf: WorkflowState, message: str) -> None:
        wf.last_error = message[:2000]
        wf.stage_states = {stage: "failed" if state == "running" else state
                           for stage, state in (wf.stage_states or {}).items()}
        try:
            if project.status != ProjectStatus.FAILED:
                transition(db, project, ProjectStatus.FAILED)
        except InvalidTransitionError:
            pass
        wf.state = "FAILED"
        wf.finished_at = utcnow()
        db.commit()
        ev.emit_event(db, project.id, "workflow_failed", message=message[:500], status="error", owner_id=project.owner_id, notify=True, notification_type="error")

    def _commit(self, project_id: int, message: str) -> None:
        try:
            GitTool(workspace.project_root(project_id)).commit(message)
        except Exception as exc:
            logger.warning("git commit failed", extra={"project_id": project_id, "error": str(exc)[:200]})

    # --------------------------------------------------- LOOP 1: prototype

    def _run_analyze(self, db: Session, project: Project, wf: WorkflowState) -> None:
        transition(db, project, ProjectStatus.ANALYZING)
        wf.state = "ANALYZING"
        wf.started_at = wf.started_at or utcnow()
        db.commit()
        self._stage_start(db, project, wf, "analyze", "Requirement Analysis Agent started", agent="Requirement Analysis Agent")
        req = _latest_requirement(db, project.id)
        content = req.content if req else (project.description or "")
        if not content.strip():
            raise WorkflowFailedError("No requirement text found for analysis")
        if req:
            rag_pipeline.index_artifact(project.id, "requirement", req.id, req.version, "analyze", "user", content)
        agent = RequirementAnalysisAgent(provider=records.parse(content))
        result = agent.run(db, project, {"requirement": content, "project_name": project.name})
        data = json.loads(result.model_dump_json())
        if req is None:
            req = RequirementVersion(project_id=project.id, version=1, content=content, source="user")
            db.add(req)
            db.commit()
            db.refresh(req)
        req.analysis = data
        req.status = "analyzed"
        db.commit()
        rag_pipeline.index_artifact(
            project.id, "analysis", req.id, req.version, "analyze", "requirement_analysis",
            f"{data.get('project_name', '')}. {data.get('purpose', '')} "
            f"Value: {data.get('core_value_proposition', '')} "
            f"Features: {', '.join(f.get('name', '') for f in data.get('essential_features', []))} "
            f"Flow: {' -> '.join(data.get('primary_user_flow', []))}",
            {"version": req.version},
        )
        packaging.ensure_artifact_files(
            project.id,
            {
                "requirements.json": json.dumps({"version": req.version, "content": content}, indent=2),
                "analysis.json": json.dumps(data, indent=2),
            },
        )
        self._commit(project.id, "Requirement analysis complete")
        self._stage_done(db, project, wf, "analyze", "Requirement analysis complete", agent="Requirement Analysis Agent")
        transition(db, project, ProjectStatus.PLANNING)
        wf.state = "PLANNING"
        db.commit()
        ev.emit_event(db, project.id, "analysis_completed", stage="plan", message="Analysis complete — ready for planning")

    def _run_plan(self, db: Session, project: Project, wf: WorkflowState) -> None:
        if project.status != ProjectStatus.PLANNING:
            transition(db, project, ProjectStatus.PLANNING)
        wf.state = "PLANNING"
        db.commit()
        self._stage_start(db, project, wf, "plan", "Planning Agent started", agent="Planning Agent")
        req = _latest_requirement(db, project.id)
        analysis = (req.analysis or {}) if req else {}
        if not analysis:
            raise WorkflowFailedError("No requirement analysis found; run analysis first")
        agent = PlanningAgent(provider=records.for_plan(db, req))
        result = agent.run_initial(db, project, analysis, requirement=req.content)
        data = json.loads(result.model_dump_json())
        version = db.query(PlanVersion).filter(PlanVersion.project_id == project.id).count() + 1
        db.add(PlanVersion(project_id=project.id, version=version, plan=data))
        db.commit()
        scope = data.get("prototype_scope", {})
        rag_pipeline.index_artifact(
            project.id, "plan", 0, version, "plan", "planning",
            f"Plan v{version}: {data.get('summary', '')} Goal: {scope.get('goal', '')} "
            f"Screens: {', '.join(s.get('name', '') for s in scope.get('screens', []))}",
            {"version": version},
        )
        packaging.ensure_artifact_files(project.id, {"plan.json": json.dumps(data, indent=2)})
        self._commit(project.id, f"Plan v{version} created")
        self._stage_done(db, project, wf, "plan", f"Development plan v{version} created", agent="Planning Agent")
        transition(db, project, ProjectStatus.PROTOTYPE_BUILDING)
        wf.state = "PROTOTYPE_BUILDING"
        db.commit()

    def _run_prototype(self, db: Session, project: Project, wf: WorkflowState, candidate_id=None) -> None:
        if project.status == ProjectStatus.PLAN_REVISION:
            transition(db, project, ProjectStatus.PROTOTYPE_REBUILDING)
        elif project.status != ProjectStatus.PROTOTYPE_REBUILDING:
            transition(db, project, ProjectStatus.PROTOTYPE_BUILDING)
        wf.state = project.status.value
        db.commit()
        self._stage_start(db, project, wf, "prototype", "Prototype Build Agent started", agent="Product/UX & Prototype Agent")
        req = _latest_requirement(db, project.id)
        plan = _latest_plan(db, project.id)
        if req is None or req.analysis is None:
            raise WorkflowFailedError("No analyzed requirements found")
        if plan is None:
            raise WorkflowFailedError("No plan found; run planning first")
        agent = PrototypeAgent(provider=records.for_plan(db, req, plan))
        job = db.get(WorkflowJob, wf.job_id) if wf.job_id else None
        if job:
            versions = [req.version, plan.version]
            if job.params.get("prototype_inputs", versions) != versions:
                raise WorkflowFailedError("Prototype inputs changed during provider recovery")
            job.params = {**job.params, "prototype_inputs": versions}
            db.commit()
        if candidate_id:
            from app.schemas.prototype import WorkingPrototype
            proto = _latest_prototype(db, project.id)
            if (not proto or proto.id != candidate_id or proto.status not in ("validating", "needs_attention")
                    or proto.plan_version != plan.version or proto.requirements_version != req.version):
                raise WorkflowFailedError("Prototype checkpoint no longer matches the current inputs")
            version, path = proto.version, proto.path
            spec = WorkingPrototype.model_validate(proto.spec)
        else:
            version = db.query(Prototype).filter(Prototype.project_id == project.id).count() + 1
            revision = {}
            if plan.feedback and plan.revision_of:
                prior = (db.query(Prototype).filter_by(project_id=project.id, plan_version=plan.revision_of,
                         requirements_version=req.version).order_by(Prototype.version.desc()).first())
                revision = {"feedback": plan.feedback, "previous": prior.spec if prior else None}
            spec, path = agent.build(db, project, req.analysis, plan.plan, req.content, version=version, **revision)
            proto = Prototype(
                project_id=project.id, version=version, plan_version=plan.version,
                requirements_version=req.version, spec=json.loads(spec.model_dump_json()),
                path=path, status="validating",
            )
            db.add(proto)
            db.commit()
        self._validate_prototype(db, project, proto, version, f"prototype_v{version}")
        spec = type(spec).model_validate(proto.spec)
        agent.record_artifact(db, project, version, path)
        rag_pipeline.index_artifact(
            project.id, "prototype", proto.id, version, "prototype", "prototype_build",
            f"Prototype v{version}: {spec.app_name}. Screens: {', '.join(s.name for s in spec.screens)}. Flow: {' -> '.join(spec.user_flow)}",
            {"version": version},
        )
        packaging.ensure_artifact_files(project.id, {f"prototype_v{version}.json": spec.model_dump_json(indent=2)})
        self._commit(project.id, f"Prototype v{version} built")
        self._stage_done(db, project, wf, "prototype", f"Prototype v{version} built", agent="Product/UX & Prototype Agent")
        transition(db, project, ProjectStatus.AWAITING_REVIEW)
        wf.state = "AWAITING_REVIEW"
        db.commit()
        ev.emit_event(db, project.id, "prototype_ready", stage="prototype", agent="Product/UX & Prototype Agent", message=f"Prototype v{version} is ready for your review", progress=project.progress, owner_id=project.owner_id, notify=True)

    def _run_feedback(self, db: Session, project: Project, wf: WorkflowState, params: dict) -> None:
        feedback_text = str(params.get("feedback", "")).strip()
        if not feedback_text:
            raise WorkflowFailedError("Empty feedback text")
        resuming = project.status in (ProjectStatus.FAILED, ProjectStatus.CANCELLED, ProjectStatus.PLAN_REVISION)
        if not resuming and project.status not in (ProjectStatus.AWAITING_REVIEW, ProjectStatus.CHANGES_REQUESTED):
            raise WorkflowFailedError(f"Feedback is only accepted while a prototype awaits review (current: {project.status.value})")
        proto = _latest_prototype(db, project.id)
        req = _latest_requirement(db, project.id)
        plan = _latest_plan(db, project.id)
        if proto is None or req is None or plan is None:
            raise WorkflowFailedError("Prototype loop artifacts are incomplete")
        fb = db.get(Feedback, params["feedback_id"]) if params.get("feedback_id") else None
        if resuming and (not fb or fb.addressed_in_plan_version is not None or project.approved_prototype_version):
            raise WorkflowFailedError("No pending feedback for this revision")
        if fb is None:
            fb = Feedback(project_id=project.id, prototype_version=proto.version, content=feedback_text)
            db.add(fb)
        if fb.project_id != project.id or fb.prototype_version != proto.version:
            raise WorkflowFailedError("The feedback belongs to another review version")
        db.commit()
        rag_pipeline.index_artifact(project.id, "feedback", fb.id, proto.version, "prototype", "user_feedback", f"User feedback on prototype v{proto.version}: {feedback_text}", {"prototype_version": proto.version})
        if project.status != ProjectStatus.PLAN_REVISION:
            transition(db, project, ProjectStatus.CHANGES_REQUESTED)
            wf.state = "CHANGES_REQUESTED"
            db.commit()
        ev.emit_event(db, project.id, "changes_requested", stage="prototype", message="Change request received — revising plan")

        # Planning Agent revises the plan (no separate revision agent)
        transition(db, project, ProjectStatus.PLAN_REVISION)
        wf.state = "PLAN_REVISION"
        db.commit()
        self._stage_start(db, project, wf, "plan", "Planning Agent revising plan", agent="Planning Agent")
        previous_compiler = records.for_plan(db, req, plan)
        compiler = previous_compiler.revise(feedback_text) if previous_compiler else None
        agent = PlanningAgent(provider=compiler)
        revised = agent.run_revision(db, project, req.analysis or {}, plan.plan, feedback_text, requirement=req.content)
        revised_data = json.loads(revised.model_dump_json())
        new_version = plan.version + 1
        db.add(PlanVersion(project_id=project.id, version=new_version, plan=revised_data, revision_of=plan.version, feedback=feedback_text))
        fb.addressed_in_plan_version = new_version
        db.commit()
        rag_pipeline.index_artifact(project.id, "plan", 0, new_version, "plan", "plan_revision", f"Revised plan v{new_version}: {revised_data.get('revision_notes', '')}", {"version": new_version, "revision_of": plan.version})
        packaging.ensure_artifact_files(project.id, {"plan.json": json.dumps(revised_data, indent=2)})
        self._commit(project.id, f"Plan revised to v{new_version}")
        self._stage_done(db, project, wf, "plan", f"Plan revised to v{new_version}", agent="Planning Agent")

        # Prototype rebuild
        transition(db, project, ProjectStatus.PROTOTYPE_REBUILDING)
        wf.state = "PROTOTYPE_REBUILDING"
        db.commit()
        self._stage_start(db, project, wf, "prototype", "Rebuilding prototype from revised plan", agent="Product/UX & Prototype Agent")
        job = db.get(WorkflowJob, wf.job_id) if wf.job_id else None
        if job:
            job.params = {**job.params, "prototype_inputs": [req.version, new_version]}
            db.commit()
        build_agent = PrototypeAgent(provider=compiler)
        new_proto_version = proto.version + 1
        spec, path = build_agent.build(db, project, req.analysis or {}, revised_data, req.content,
                                      previous=proto.spec, feedback=feedback_text, version=new_proto_version)
        new_proto = Prototype(
            project_id=project.id, version=new_proto_version, plan_version=new_version,
            requirements_version=req.version, spec=json.loads(spec.model_dump_json()),
            path=path, status="validating",
        )
        db.add(new_proto)
        db.commit()
        self._validate_prototype(db, project, new_proto, new_proto_version, f"prototype_v{new_proto_version}")
        spec = type(spec).model_validate(new_proto.spec)
        build_agent.record_artifact(db, project, new_proto_version, path)
        rag_pipeline.index_artifact(
            project.id, "prototype", new_proto.id, new_proto_version, "prototype", "prototype_rebuild",
            f"Prototype v{new_proto_version} (rebuilt): {spec.app_name}. Screens: {', '.join(s.name for s in spec.screens)}",
            {"version": new_proto_version},
        )
        packaging.ensure_artifact_files(project.id, {f"prototype_v{new_proto_version}.json": spec.model_dump_json(indent=2)})
        self._commit(project.id, f"Prototype rebuilt as v{new_proto_version}")
        self._stage_done(db, project, wf, "prototype", f"Prototype v{new_proto_version} rebuilt", agent="Product/UX & Prototype Agent")
        transition(db, project, ProjectStatus.AWAITING_REVIEW)
        wf.state = "AWAITING_REVIEW"
        db.commit()
        ev.emit_event(db, project.id, "prototype_ready", stage="prototype", agent="Product/UX & Prototype Agent", message=f"Prototype v{new_proto_version} rebuilt with your requested changes — ready for review", progress=project.progress, owner_id=project.owner_id, notify=True)

    def _validate_prototype(self, db: Session, project: Project, proto: Prototype, version: int, label: str) -> None:
        """Run the automated readiness gate. A prototype failing a mandatory check is
        NEVER presented as ready: the job fails with an actionable report instead."""
        from app.models.validation import PrototypeValidation
        from app.services.prototype_validation import validate_review_candidate

        ev.emit_event(db, project.id, "prototype_validating", stage="prototype", agent="Product/UX & Prototype Agent", message=f"Validating {label} (rendering + interaction checks)")
        report = validate_review_candidate(proto.path, proto.spec if isinstance(proto.spec, dict) else {})
        validation = PrototypeValidation(project_id=project.id, prototype_version=version,
                                         verdict=report.verdict, checks=[c.dump() for c in report.checks])
        db.add(validation)
        if report.verdict != "pass":
            # Preserve the original browser evidence if inference fails during repair.
            proto.status = "needs_attention"
            db.commit()
        if report.verdict != "pass" and isinstance(proto.spec, dict) and "source" in proto.spec and not any(c.name == "validation_runtime" for c in report.checks):
            from app.agents.prototype import PrototypeImplementationAgent
            from app.schemas.prototype import WorkingPrototype
            from app.services.codegen.working_prototype import html_digest, render_working_prototype

            candidate = WorkingPrototype.model_validate(proto.spec)
            requirement = db.query(RequirementVersion).filter_by(
                project_id=project.id, version=proto.requirements_version).one()
            plan = db.query(PlanVersion).filter_by(project_id=project.id, version=proto.plan_version).one()
            if records.for_plan(db, requirement, plan):
                raise WorkflowFailedError("Local prototype validation failed: " + report.summary()[:400])
            author = PrototypeImplementationAgent(agent_name=PrototypeAgent.name)
            wf = get_or_create_workflow(db, project)
            job = db.get(WorkflowJob, wf.job_id) if wf.job_id else None
            if job:
                job.params = {**job.params, "candidate_id": proto.id}
                db.commit()
            first_attempt = job.params.get("repairs_done", 0) if job else 0
            tried = {candidate.html_sha256 or html_digest(render_working_prototype(candidate.app_name, candidate.source))}
            import re
            counts = dict(job.params.get("repair_counts", {})) if job else {}
            for attempt in range(first_attempt, 4):
                match = re.search(r"preview module ([a-zA-Z0-9_-]+):", report.summary()) or re.search(
                    r"Step [0-9]+: [a-z]+ target='([a-zA-Z0-9_-]+)'", report.summary())
                target = match[1] if match else "unknown"
                previous = counts.get(target, 0)
                if previous >= 2:
                    break
                counts[target] = previous + 1
                self._check_cancel(db, project, wf)
                ev.emit_event(db, project.id, "prototype_repair", stage="prototype",
                              message=f"Repairing browser journey failure (attempt {attempt + 1}): {report.summary()[:500]}")
                proposed = author.implement(db, project, {
                    "feedback": plan.feedback or "",
                    "requirement": requirement.content, "prototype_scope": plan.plan["prototype_scope"],
                    "repair_strategy": "patch" if previous == 0 else "rebuild",
                    "previous_source": candidate.source.model_dump(),
                    "journeys": [j.model_dump() for j in candidate.journeys],
                    "browser_failure": report.summary(),
                }, **({"job": job} if job and job.params.get("behavior_parts") else {}))
                self._check_cancel(db, project, wf)
                html = render_working_prototype(candidate.app_name, proposed)
                digest = html_digest(html)
                if digest in tried:
                    ev.emit_event(db, project.id, "prototype_repair_unchanged", stage="prototype",
                                  message="Repair repeated the same code. Keeping the existing browser result.")
                    if job:
                        job.params = {**job.params, "repairs_done": attempt + 1, "repair_counts": counts}
                        db.commit()
                    continue
                tried.add(digest)
                candidate.source = proposed
                candidate.html_sha256 = digest
                workspace.workspace_fs(project.id).write_file(f"prototype/v{version}/index.html", html)
                proto.spec = candidate.model_dump(mode="json")
                if job:
                    job.params = {**job.params, "repairs_done": attempt + 1, "repair_counts": counts}
                db.commit()
                report = validate_review_candidate(proto.path, proto.spec)
                if report.verdict == "pass" or any(c.name == "validation_runtime" for c in report.checks):
                    break
        self._check_cancel(db, project, get_or_create_workflow(db, project))
        validation.verdict = report.verdict
        validation.checks = [c.dump() for c in report.checks]
        proto.status = "ready" if report.verdict == "pass" else "needs_attention"
        db.commit()
        rag_pipeline.index_artifact(project.id, "prototype_validation", 0, version, "prototype", "prototype_validation", f"{label}: {report.verdict}. {report.summary()}", {"version": version, "verdict": report.verdict})
        if report.verdict != "pass":
            if any(c.name == "validation_runtime" and c.status == "fail" for c in report.checks):
                raise WorkflowFailedError(
                    "Browser validation could not start. The prototype is saved. "
                    "Restore Docker access and the sandbox image before retrying."
                )
            if any(c.name == "browser_journeys" and c.status == "fail" for c in report.checks):
                import re
                step = re.search(r"Step (\d+): (\w+) target='([a-zA-Z0-9_-]+)'", report.summary())
                detail = (f"Step {step[1]} could not verify {step[3].replace('-', ' ').replace('_', ' ')}."
                          if step else "A generated control used an undefined value."
                          if "is not defined" in report.summary() else "A browser interaction did not pass.")
                raise WorkflowFailedError(
                    f"Prototype v{version} needs another revision. {detail} "
                    "Your plan is saved. Retry the prototype to rebuild it with your changes."
                )
            raise WorkflowFailedError(f"{label} failed mandatory prototype validation: {report.summary()}")

    # ------------------------------------------------- LOOP 2: engineering

    def _run_engineering(self, db: Session, project: Project, wf: WorkflowState) -> None:
        # Approval provenance (not just current status): engineering may start fresh from
        # APPROVED or resume from any in-flow state after an interruption — but never
        # without a recorded explicit approval.
        if project.approved_prototype_version is None:
            raise WorkflowFailedError(
                f"Full-scale engineering requires explicit prototype approval (current: {project.status.value})"
            )
        verify_workspace(project.id)
        transition(db, project, ProjectStatus.ENGINEERING)
        wf.state = "ENGINEERING"
        wf.last_error = None
        wf.finished_at = None
        wf.stage_states = {k: v for k, v in (wf.stage_states or {}).items() if k in ("analyze", "plan", "prototype")}
        project.progress = STAGE_WEIGHTS["prototype"]
        project.current_stage = "architecture"
        wf.started_at = wf.started_at or utcnow()
        db.commit()
        ev.emit_event(db, project.id, "engineering_started", stage="architecture", message="Approved prototype accepted — autonomous engineering started", owner_id=project.owner_id, notify=True)

        approved = db.query(Prototype).filter_by(project_id=project.id, version=project.approved_prototype_version).one()
        req = db.query(RequirementVersion).filter_by(project_id=project.id, version=approved.requirements_version).one()
        plan = db.query(PlanVersion).filter_by(project_id=project.id, version=approved.plan_version).one()
        analysis = req.analysis or {}
        plan_data = plan.plan
        rag_pipeline.index_artifact(project.id, "approval", approved.id, approved.version, "engineering", "approval",
                                    f"Approved prototype v{approved.version}, plan v{plan.version}, requirement v{req.version}")
        proto_summary = {
            k: v for k, v in (approved.spec or {}).items()
            if k != "source"
        }
        ui = interaction_contract(approved.spec.get("journeys", []), approved.spec.get("screens") or [],
                                  (plan_data.get("prototype_scope") or {}).get("representative_data") or [])
        if proto_summary.get("journeys"):
            # Materialize only newly introduced defaults for older approvals.
            proto_summary["journeys"] = [{"start_path": "/", "prerequisites": [], **j}
                                          for j in proto_summary["journeys"]]
        if proto_summary.pop("interaction_contract", None) not in (None, {}, ui):
            raise WorkflowFailedError("Approved interaction contract differs from the approved journeys")
        design_context = {"requirement": req.content, "analysis": analysis, "plan": plan_data, "approved_prototype": proto_summary}
        app_name = analysis.get("project_name") or project.name
        fs = workspace.workspace_fs(project.id)
        compiler = records.for_plan(db, req, plan)
        if compiler and proto_summary.get("journeys") != compiler.design().model_dump()["journeys"]:
            compiler = None
        harness = EngineeringHarness(db, wf, design_context, {
            "prototype": approved.version, "requirements": req.version, "plan": plan.version,
        }, record_compiler=compiler)
        compiler = compiler if compiler is harness.compiler else None
        pinned = harness.job.params.get("resume_versions")
        if pinned and pinned != harness.versions:
            raise WorkflowFailedError("Approval changed during provider wait. Review the latest prototype.")
        harness.preflight(BackendAgent, FrontendAgent, DebuggingAgent)
        if "source" in approved.spec or approved.spec.get("journeys"):
            from app.services.codegen.working_prototype import html_digest

            reviewed_html = fs.read_file(f"prototype/v{approved.version}/index.html")
            digest = html_digest(reviewed_html)
            if digest != approved.spec.get("html_sha256"):
                raise WorkflowFailedError("Approved HTML no longer matches the reviewed version")
            from app.schemas.prototype import JourneyDesign
            try:
                design = JourneyDesign.model_validate({"journeys": approved.spec.get("journeys")})
            except ValueError as exc:
                raise WorkflowFailedError("Approved prototype has invalid interaction steps") from exc
            criteria = approved.spec.get("acceptance_criteria", [])
            planned = plan_data.get("prototype_scope", {}).get("acceptance_criteria")
            covered = {n for journey in design.journeys for n in journey.criteria}
            if not criteria or (planned and criteria != planned) or covered != set(range(1, len(criteria) + 1)):
                raise WorkflowFailedError("Approved journeys must cover every acceptance criterion")

        # Clean stale generated source directories from earlier failed runs so orphaned files never pollute builds/tests.
        import shutil as _shutil
        app_dir_path = workspace.application_dir(project.id)
        for stale_dir in ("backend", "frontend", "database", "tests", "deployment", "docs"):
            _shutil.rmtree(app_dir_path / stale_dir, ignore_errors=True)
        for stale_file in ("README.md",):
            (app_dir_path / stale_file).unlink(missing_ok=True)

        if approved.spec.get("journeys"):
            fs.write_file("application/docs/approved-prototype.html", reviewed_html)
            acceptance = {
                "prototype_version": approved.version, "html_sha256": digest,
                "plan_version": plan.version, "requirement_version": req.version,
                "requirements": plan_data.get("requirement_delivery", []),
                "criteria": approved.spec["acceptance_criteria"], "journeys": approved.spec["journeys"],
            }
            fs.write_file("application/docs/acceptance.json", json.dumps(acceptance, indent=2))

        # ---- Architecture
        transition(db, project, ProjectStatus.ARCHITECTURE)
        wf.state = "ARCHITECTURE"
        db.commit()
        self._stage_start(db, project, wf, "architecture", "Architecture Agent started", agent="Architecture Agent")
        architecture = ArchitectureAgent(provider=harness.compiler) if harness.compiler else ArchitectureAgent()
        components = ComponentResults(harness)
        arch = components.run(architecture, project, design_context)
        components.accept(architecture, arch)
        arch_data = json.loads(arch.model_dump_json())
        packaging.ensure_artifact_files(project.id, {"architecture.json": json.dumps(arch_data, indent=2)})
        rag_pipeline.index_artifact(project.id, "architecture", 0, 1, "architecture", "architecture", f"Architecture: {arch_data.get('summary', '')} Modules: {', '.join(arch_data.get('modules', []))}", {})
        self._commit(project.id, "Architecture designed")
        self._stage_done(db, project, wf, "architecture", "System architecture designed", agent="Architecture Agent")

        # ---- Database
        transition(db, project, ProjectStatus.DATABASE_DEVELOPMENT)
        self._stage_start(db, project, wf, "database", "Database Agent started", agent="Database Agent")
        db_agent = DatabaseAgent(provider=harness.compiler) if harness.compiler else DatabaseAgent()
        schema = components.run(db_agent, project, {**design_context, "architecture": arch_data})
        entities = [e.model_dump() for e in schema.entities]
        contract = engineering_contract(entities, harness.versions)
        contract["ui"] = ui
        contract["outcomes"] = [
            {phase: [{k: s[k] for k in ("target", "value")} for s in j.get(phase, []) if s["action"] == "expect"]
             for phase in ("steps", "after_reload")} for j in proto_summary.get("journeys", [])
        ]
        fs.write_file("application/docs/application-spec.json", json.dumps(
            {**contract, "application": proto_summary, "architecture": arch_data,
             "requirements": plan_data.get("requirement_delivery", [])}, indent=2))
        design_context["engineering_contract"] = contract
        packaging.ensure_artifact_files(project.id, {"engineering_contract.json": json.dumps(contract, indent=2)})
        from app.services.codegen.database_sql import extract_journey_seed_users
        extra_users = extract_journey_seed_users(approved.spec.get("journeys", []))
        database_seed = db_agent.materialize(db, project, schema, app_name, extra_users=extra_users)
        components.accept(db_agent, schema)
        self._commit(project.id, "Database layer generated")
        self._stage_done(db, project, wf, "database", "Database schema and models generated", agent="Database Agent")

        # ---- Backend
        transition(db, project, ProjectStatus.BACKEND_DEVELOPMENT)
        self._stage_start(db, project, wf, "backend", "Backend Agent started", agent="Backend Agent")
        from app.services.codegen.backend_app import generate_backend_files
        from app.services.codegen.react_app import generate_frontend_files
        backend_seed = generate_backend_files(entities, app_name)
        seed_summary = {
            s.entity: {"count": len(s.records), "sample": s.records[:2]}
            for s in (getattr(schema, "seed_records", None) or [])
            if s.records
        }
        backend_input = {
            **design_context,
            "architecture": arch_data,
            "entities": entities,
            "seed_summary": seed_summary,
            "existing_scaffold_files": sorted(backend_seed.keys()),
            "source_files": {"backend/main.py": backend_seed["backend/main.py"]},
        }
        for attempt in range(3):
            backend_agent = harness.agent(BackendAgent, "backend", entities, rejected=bool(attempt))
            backend_design = components.run(backend_agent, project, backend_input, retry=bool(attempt), seed=backend_seed)
            if backend_agent.use_opencode:
                backend_design.edits = OpenCodeExecutionAdapter(db, project, backend_agent).assign(
                    "backend", backend_seed,
                    {**design_context, "design": backend_design.model_dump(exclude={"edits"}), "entities": entities},
                    ("backend",),
                )
            harness.checkpoint()
            try:
                if backend_agent.provider.name != "mock" and not backend_design.edits:
                    raise RejectedEdits("Backend design did not implement any approved business behavior")
                backend_agent.materialize(db, project, entities, app_name, edits=backend_design.edits)
                break
            except RejectedEdits as edit_err:
                if attempt >= 2 or backend_agent.use_opencode or harness.compiler:
                    raise
                ev.emit_event(db, project.id, "repair_started", stage="backend",
                              message=f"Correcting rejected backend edits ({attempt + 1}/2). Original files preserved.")
                backend_input = {**backend_input,
                    "edit_error": f"{edit_err}. Use 1-route-at-a-time verbatim before/after edits copied directly from source_files, never duplicating existing CRUD routes, and anchor any new routes right above '_frontend_dist = Path(__file__)'.",
                }
        rag_pipeline.index_artifact(project.id, "backend_design", 0, 1, "backend", "backend_design", json.dumps([e.model_dump() for e in backend_design.endpoints])[:4000], {})
        components.accept(backend_agent, backend_design)
        self._commit(project.id, "Backend API generated")
        self._stage_done(db, project, wf, "backend", "Backend API generated", agent="Backend Agent")

        # ---- Frontend (React + Vite + TypeScript sources, then build harness loop)
        transition(db, project, ProjectStatus.FRONTEND_DEVELOPMENT)
        self._stage_start(db, project, wf, "frontend", "Frontend Agent started", agent="Frontend Agent")
        tagline = str(analysis.get("core_value_proposition", ""))[:120]
        approved_theme = approved.spec.get("theme", {}) or {}
        frontend_seed = generate_frontend_files(entities, app_name, tagline, approved_theme, ui=ui)
        # Extract the actual compiled backend route signatures and schemas so the SPA matches query params & payloads verbatim.
        try:
            backend_main_src = fs.read_file("application/backend/main.py")
            backend_schemas_src = fs.read_file("application/backend/schemas.py")
        except Exception:
            backend_main_src = ""
            backend_schemas_src = ""
        route_lines = [
            f"{lines[idx - 1].strip()} -> {lines[idx].strip()}"
            for lines in [backend_main_src.splitlines()]
            for idx in range(1, len(lines))
            if lines[idx - 1].lstrip().startswith(("@app.", "@router."))
        ]
        has_anonymous_journeys = any(
            (j.get("session") or "authenticated") == "anonymous"
            for j in approved.spec.get("journeys", [])
        )
        frontend_input = {
            **design_context,
            "architecture": arch_data,
            "entities": entities,
            "seed_summary": seed_summary,
            "has_anonymous_journeys": has_anonymous_journeys,
            "approved_controls": react_controls(ui),
            "backend_contract": [ep.model_dump() for ep in backend_design.endpoints],
            "backend_routes": route_lines,
            "backend_schemas": backend_schemas_src[:3500],
            "existing_scaffold_files": sorted(frontend_seed.keys()),
            "ui_primitives_in_components_ui": [
                "Button", "Card", "StatCard", "Badge", "Modal", "ConfirmModal",
                "Toast", "SearchInput", "EmptyState", "Spinner",
            ],
            "source_files": {
                path: frontend_seed[path]
                for path in (
                    "frontend/src/App.tsx",
                    "frontend/src/api/client.ts",
                    "frontend/src/entities.ts",
                    "frontend/src/context/AuthContext.tsx",
                    "frontend/src/components/Layout.tsx",
                    "frontend/src/pages/Dashboard.tsx",
                    "frontend/src/pages/Login.tsx",
                )
            },
        }
        for attempt in range(3):
            frontend_agent = harness.agent(FrontendAgent, "frontend", entities, rejected=bool(attempt))
            frontend_design = components.run(frontend_agent, project, frontend_input, retry=bool(attempt), seed=frontend_seed)
            if frontend_agent.use_opencode:
                frontend_design.edits = OpenCodeExecutionAdapter(db, project, frontend_agent).assign(
                    "frontend", frontend_seed,
                    {**design_context, "design": frontend_design.model_dump(exclude={"edits"}),
                     "backend_routes": route_lines, "backend_schemas": backend_schemas_src},
                    ("frontend",),
                )
            harness.checkpoint()
            try:
                if frontend_agent.provider.name != "mock" and not frontend_design.edits:
                    raise RejectedEdits("Frontend design did not implement the approved user journey")
                frontend_agent.materialize(db, project, entities, app_name, tagline=tagline, theme=approved_theme, edits=frontend_design.edits, ui=ui)
                break
            except RejectedEdits as edit_err:
                if attempt >= 2 or frontend_agent.use_opencode or harness.compiler:
                    raise
                ev.emit_event(db, project.id, "repair_started", stage="frontend",
                              message=f"Correcting rejected frontend edits ({attempt + 1}/2). Original files preserved.")
                frontend_input = {**frontend_input,
                    "edit_error": f"{edit_err}. Use short verbatim 3-20 line before excerpts copied directly from source_files, or before='' for complete new/replacement files; reuse existing ui.tsx/AuthContext.tsx/Login.tsx/Register.tsx.",
                }
        self._commit(project.id, "Frontend (React + Vite + TypeScript) generated")

        # Build->fix->rebuild loop (bounded): the generated app must actually compile.
        # Sub-stage progress is streamed as events so long npm/vite runs never look frozen.
        app_root = workspace.application_dir(project.id)

        seen_candidates = set()
        seen_sources = set()

        def repair(debugging, diagnosis, assignment, failure, folders):
            harness.checkpoint()
            browser_fix = assignment.startswith("journey-fix-")
            if debugging.use_opencode:
                diagnosis.edits = OpenCodeExecutionAdapter(db, project, debugging).assign(
                    assignment, source_payload(app_root, folders)["files"],
                    {"diagnosis": diagnosis.root_cause, "failure": failure[-4000:],
                     "approved_prototype": proto_summary, "engineering_contract": contract,
                     "strategy": repair_strategy(failure, int(assignment.rsplit("-", 1)[1])) if browser_fix else ""}, folders,
                )
            for correction in range(1 if browser_fix else 2):
                harness.checkpoint()
                try:
                    if not debugging.use_opencode and any(e.path.split("/")[0] not in folders for e in diagnosis.edits):
                        raise ValueError("Only edit the assigned directories: " + ", ".join(folders))
                    if browser_fix and diagnosis.edits:
                        patch = json.dumps([e.model_dump() for e in diagnosis.edits], sort_keys=True)
                        if patch in seen_candidates:
                            raise RejectedEdits("Repeated rejected patch")
                        seen_candidates.add(patch)
                    changed = debugging.repair(db, project, diagnosis, entities, app_name,
                                               tagline=tagline, theme=approved_theme)
                    if not changed:
                        raise ValueError("Repair produced no source changes")
                    if browser_fix:
                        from hashlib import sha256
                        changed_source = {p: fs.read_file(p) for p in sorted(changed)}
                        digest = sha256(json.dumps(changed_source, sort_keys=True).encode()).digest()
                        if digest in seen_sources:
                            raise RejectedEdits("Repair repeated a previously rejected result")
                        seen_sources.add(digest)
                    return diagnosis
                except ValueError as exc:
                    if browser_fix or correction or debugging.use_opencode:
                        raise RejectedEdits(str(exc)) from exc
                    ev.emit_event(db, project.id, "repair_retry", stage=project.current_stage,
                                  message="The proposed patch failed validation. Requesting a corrected patch.")
                    diagnosis = debugging.run(db, project, {
                        "engineering_contract": contract, "source_files": source_payload(app_root, folders)["files"],
                        "failure_output": failure[-4000:], "edit_error": str(exc)[:500],
                        "summary": "Return a different valid patch against the original files."})

        def _build_phase(info: dict) -> None:
            phase, event = info.get("phase", "?"), info.get("event", "?")
            if event == "started":
                ev.emit_event(db, project.id, f"frontend_{phase}_started", stage="frontend", agent="Frontend Agent", message=f"Frontend {phase.replace('_', ' ')} started")
            else:
                ok = info.get("ok", False)
                ev.emit_event(db, project.id, f"frontend_{phase}_finished", stage="frontend", agent="Frontend Agent", message=f"Frontend {phase.replace('_', ' ')} {'succeeded' if ok else 'failed'} ({info.get('duration_s', 0)}s)", status="ok" if ok else "error")

        def _should_cancel() -> bool:
            db.refresh(wf)
            return bool(wf.cancel_requested)


        try:
            build = build_frontend(app_root, on_phase=_build_phase, should_cancel=_should_cancel)
            build_iter = 1
            max_builds = 1 if compiler else 3
            while not build.ok and not compiler and build_iter < max_builds:
                ev.emit_event(db, project.id, "build_failed", stage="frontend", agent="Debugging Agent", message=f"Frontend build failed (iteration {build_iter}) — debugging", status="error")
                debugging = harness.agent(DebuggingAgent, f"build-fix-{build_iter}", entities)
                diagnosis = debugging.run(db, project, {"engineering_contract": contract, "source_files": source_payload(app_root, ("frontend",))["files"], "failure_output": build.output[-4000:], "summary": f"vite build iteration {build_iter}"})
                with candidate_checkpoint(app_root) as accept:
                    diagnosis = repair(debugging, diagnosis, f"build-fix-{build_iter}", build.output, ("frontend",))
                    candidate = build_frontend(app_root, on_phase=_build_phase, should_cancel=_should_cancel)
                    if candidate.ok:
                        accept()
                        build = candidate
                        debugging.record(db, project, f"build-{uuid.uuid4().hex[:8]}", build_iter, diagnosis)
                        self._commit(project.id, f"Frontend build fix iteration {build_iter}")
                    else:
                        build.output = build.output[-2300:] + "\nRejected patch was reversed. Try another fix.\n" + candidate.output[-1400:]
                build_iter += 1
        except BuildCancelled:
            self._mark_cancelled(db, project, wf)
            raise WorkflowCancelledError()
        if not build.ok:
            raise WorkflowFailedError(f"Generated frontend failed to build after {max_builds} attempt(s): {build.output[-500:]}")
        packaging.ensure_artifact_files(project.id, {"frontend_build.log": build.output[-4000:]})
        self._stage_done(db, project, wf, "frontend", "React frontend generated and built (Vite dist ready)", agent="Frontend Agent")

        if build_iter == 1:
            components.accept(frontend_agent, frontend_design, same_job=True)

        # ---- Integration
        transition(db, project, ProjectStatus.INTEGRATION)
        self._stage_start(db, project, wf, "integration", "Integration Agent started", agent="Integration Agent")
        integration_agent = IntegrationAgent(provider=compiler)
        def validate_integration():
            harness.checkpoint()
            result = integration_agent.run(db, project, {
                "entities": entities, "engineering_contract": contract,
                "scaffold": {**backend_seed, **frontend_seed,
                             **{k.removeprefix("application/"): v for k, v in database_seed.items()}},
                "source_files": source_payload(app_root, ("backend", "frontend"))["files"],
            })
            failures = [c.detail or c.area for c in result.checks if c.status.strip().lower() == "fail"]
            if not failures:
                failures = [key for key in ("api_connectivity", "data_flow", "auth_flow")
                            if getattr(result, key).strip().lower() != "pass"]
            failures.extend(preflight(source_payload(app_root, ("frontend",))["files"], ui))
            return result, failures

        integration, failures = validate_integration()
        packaging.ensure_artifact_files(project.id, {"integration.json": integration.model_dump_json(indent=2)})
        if failures:
            components.invalidate(backend_agent)
        last_problem = ""
        for index in range(1, min(settings.max_debug_iterations, 2) + 1):
            if not failures or compiler:
                break
            assignment = f"integration-fix-{index}"
            ev.emit_event(db, project.id, "repair_started", stage="integration",
                          message=f"Repairing integration (attempt {index}). Rechecking contracts and build.")
            debugging = harness.agent(DebuggingAgent, assignment, entities)
            folders = ("backend", "frontend")
            failure = "; ".join(failures[:5])[:3000]
            diagnosis = debugging.run(db, project, {
                "engineering_contract": contract, "approved_journeys": approved.spec.get("journeys", []),
                "source_files": source_payload(app_root, folders)["files"],
                "failure_output": failure, "previous_rejection": last_problem,
                "summary": "Fix the conflicting implementation. Preserve authentication and tests."})
            with candidate_checkpoint(app_root) as accept:
                try:
                    diagnosis = repair(debugging, diagnosis, assignment, failure, folders)
                except RejectedEdits as exc:
                    last_problem = str(exc)[:500]
                    continue
                issues = integration_agent.check_contracts(project.id, entities)["issues"]
                if issues:
                    last_problem = "; ".join(issues[:4])
                    continue
                if any(path.startswith("application/frontend/") for path in diagnosis.files_modified):
                    rebuilt = build_frontend(app_root, on_phase=_build_phase, should_cancel=_should_cancel)
                    if not rebuilt.ok:
                        last_problem = rebuilt.output[-800:]
                        continue
                    build = rebuilt
                candidate, problems = validate_integration()
                if problems:
                    last_problem = "; ".join(problems[:4])
                    continue
                harness.checkpoint()
                accept()
                integration, failures = candidate, []
                debugging.record(db, project, assignment, index, diagnosis)
                packaging.ensure_artifact_files(project.id, {
                    "integration.json": integration.model_dump_json(indent=2), "frontend_build.log": build.output[-4000:]})
                ev.emit_event(db, project.id, "repair_verified", stage="integration",
                              message="Integration repair verified. Continuing with application tests.")
        if failures:
            raise WorkflowFailedError("Integration contract check failed: " + "; ".join(failures[:5])
                                      + (" Last patch reversed: " + last_problem[:500] if last_problem else ""))
        self._commit(project.id, "Integration verified")
        self._stage_done(db, project, wf, "integration", "Frontend/backend integration verified", agent="Integration Agent")

        # ---- Testing + Debugging loop (bounded)
        transition(db, project, ProjectStatus.TESTING)
        self._stage_start(db, project, wf, "testing", "Testing Agent started", agent="Testing Agent")
        testing = TestingAgent(provider=harness.compiler) if harness.compiler else TestingAgent()
        endpoints = [e.model_dump() for e in arch.api_endpoints]
        from app.services.codegen.tests_gen import generate_tests_files

        test_design = components.run(testing, project, {**design_context, "entities": entities, "endpoints": endpoints,
            "app_name": app_name, "baseline_tests": generate_tests_files(entities, app_name),
            "backend_source": source_payload(app_root, ("backend",))["files"]})
        testing.write_tests(db, project, entities, app_name, test_design)
        run_id = uuid.uuid4().hex[:12]
        iteration = 1
        suite = testing.run_tests(db, project, run_id, iteration)
        rag_pipeline.index_artifact(project.id, "test_results", 0, iteration, "testing", "test_run", f"Test run {run_id} iteration {iteration}: {suite.total} tests, {suite.passed} passed, status={suite.status}", {"run_id": run_id, "iteration": iteration})
        if suite.status != "passed":
            components.invalidate(backend_agent)
        while suite.status != "passed" and not compiler and iteration <= settings.max_debug_iterations:
            transition(db, project, ProjectStatus.DEBUGGING)
            wf.state = "DEBUGGING"
            db.commit()
            self._stage_start(db, project, wf, "debugging", f"Debugging iteration {iteration} started", agent="Debugging Agent")
            debugging = harness.agent(DebuggingAgent, f"test-fix-{iteration}", entities)
            diagnosis = debugging.run(db, project, {"engineering_contract": contract, "source_files": source_payload(app_root, ("backend", "frontend"))["files"], "failure_output": suite.output[-4000:], "summary": f"run={run_id} total={suite.total} passed={suite.passed} failed={suite.failed}"})
            with candidate_checkpoint(app_root) as accept:
                diagnosis = repair(debugging, diagnosis, f"test-fix-{iteration}", suite.output, ("backend",))
                debugging.record(db, project, run_id, iteration, diagnosis)
                transition(db, project, ProjectStatus.TESTING)
                wf.state = "TESTING"
                db.commit()
                self._check_cancel(db, project, wf)
                iteration += 1
                candidate = testing.run_tests(db, project, run_id, iteration)
                harness.checkpoint()
                issues = integration_agent.check_contracts(project.id, entities)["issues"]
                if issues or candidate.status != "passed" or candidate.total < suite.total:
                    reason = "; ".join(issues[:3]) or candidate.output[-1500:]
                    suite.output = suite.output[-2200:] + "\nRejected patch (rolled back): " + reason
                    ev.emit_event(db, project.id, "repair_rejected", stage="testing",
                                  message="Restored previous source after unsuccessful backend repair.")
                    continue
                suite = candidate
                accept()
            rag_pipeline.index_artifact(project.id, "debug_results", 0, iteration - 1, "debugging", "debug_fix", f"Iteration {iteration - 1}: {diagnosis.root_cause}. Fix: {diagnosis.fix_applied}", {"run_id": run_id, "iteration": iteration - 1})
            self._commit(project.id, f"Debug fix iteration {iteration - 1}")
            wf.stage_states = {**(wf.stage_states or {}), "debugging": "completed"}
            db.commit()
            rag_pipeline.index_artifact(project.id, "test_results", 0, iteration, "testing", "test_run", f"Test run {run_id} iteration {iteration}: {suite.total} tests, {suite.passed} passed, status={suite.status}", {"run_id": run_id, "iteration": iteration})
        if suite.status != "passed":
            raise WorkflowFailedError(f"Tests still failing after {settings.max_debug_iterations} debugging iteration(s): {suite.output[-500:]}")
        if iteration > 1:
            build = build_frontend(app_root, on_phase=_build_phase, should_cancel=_should_cancel)
            if not build.ok:
                raise WorkflowFailedError("Rebuild after debugging failed: " + build.output[-500:])
        if iteration == 1:
            components.accept(testing, test_design, same_job=True)
        # Projects without authored journeys still need evidence from a real browser.
        smoke = None
        if not approved.spec.get("journeys"):
            from app.services.codegen.react_app import record_smoke_journey
            smoke = record_smoke_journey(entities)
        journeys = approved.spec.get("journeys") or ([smoke] if smoke else [])
        if not journeys:
            from app.tools.isolated import verify_application_journeys
            harness.checkpoint()
            report = verify_application_journeys(app_root, [])
            packaging.ensure_artifact_files(project.id, {"account_smoke.log": report})
        else:
            from app.tools.isolated import SandboxUnavailable, verify_application_journeys

            harness.checkpoint()
            try:
                journey_report = verify_application_journeys(app_root, journeys)
            except SandboxUnavailable:
                raise
            except RuntimeError as exc:
                original_failure = str(exc)
                if "target=" not in original_failure:
                    components.invalidate(backend_agent)
                previous = ""
                for repair_attempt in range(1, (0 if compiler else min(3, settings.max_debug_iterations)) + 1):
                    harness.checkpoint()
                    ev.emit_event(db, project.id, "application_journey_failed", stage="testing",
                                  message=f"Repairing the failed browser workflow (attempt {repair_attempt}).")
                    assignment = f"journey-fix-{repair_attempt}"
                    strategy = repair_strategy(original_failure, repair_attempt)
                    folders = ("frontend",) if ("target=" in original_failure and "Timeout" in original_failure
                                                and repair_attempt == 1) else ("backend", "frontend")
                    debugging = harness.agent(DebuggingAgent, assignment, entities)
                    diagnosis = debugging.run(db, project, {
                        "engineering_contract": contract, "requirement": req.content, "approved_journeys": journeys,
                        "source_files": source_payload(app_root, folders)["files"],
                        "failure_output": original_failure, "previous_rejection": previous,
                        "approved_controls": react_controls(ui),
                        "summary": strategy + " Preserve the approved workflow and tests. "
                                   + "Allowed directories: " + ", ".join(folders),
                    })
                    with candidate_checkpoint(app_root) as accept:
                        try:
                            diagnosis = repair(debugging, diagnosis, assignment, original_failure, folders)
                        except RejectedEdits as rejected:
                            previous = str(rejected)[:500]
                            continue
                        issues = integration_agent.check_contracts(project.id, entities)["issues"]
                        if issues:
                            previous = "; ".join(issues[:4])
                            continue
                        ui_issues = preflight(source_payload(app_root, ("frontend",))["files"], ui)
                        if ui_issues:
                            previous = "; ".join(ui_issues[:4])
                            continue
                        candidate_build = build_frontend(app_root, on_phase=_build_phase, should_cancel=_should_cancel)
                        if not candidate_build.ok:
                            previous = candidate_build.output[-800:]
                            continue
                        # Keep the original tests fixed while evaluating a repair.
                        candidate_suite = testing.run_tests(db, project, run_id, iteration + repair_attempt)
                        if candidate_suite.status != "passed" or candidate_suite.total < suite.total:
                            previous = candidate_suite.output[-800:]
                            continue
                        try:
                            journey_report = verify_application_journeys(app_root, journeys)
                        except SandboxUnavailable:
                            raise
                        except RuntimeError as rejected:
                            previous = str(rejected)[-800:]
                            continue
                        harness.checkpoint()
                        if any(path.startswith("application/backend/") for path in diagnosis.files_modified):
                            components.invalidate(backend_agent)
                        accept()
                        suite = candidate_suite
                        iteration += repair_attempt
                        debugging.record(db, project, run_id, iteration, diagnosis)
                        self._commit(project.id, "Verified browser repair")
                        break
                else:
                    raise WorkflowFailedError("Approved application journey failed: " + original_failure[-620:]
                                              + " Last repair: " + previous[-350:]) from exc
            log_name = "record_smoke.log" if smoke else "approved_journeys.log"
            packaging.ensure_artifact_files(project.id, {log_name: journey_report})
        verified_runtime = packaging.verified_runtime(app_root)
        # A changed component must not be restored from the superseded design.
        if not any(d["assignment"].startswith(("build-fix-", "integration-fix-", "journey-fix-"))
                   for d in harness.decisions):
            components.accept(frontend_agent, frontend_design)
        if suite.passed < 1 or suite.errors or suite.failed:
            raise WorkflowFailedError("A clean, non-empty test suite is required")
        harness.checkpoint()
        issues = integration_agent.check_contracts(project.id, entities)["issues"]
        if issues:
            raise WorkflowFailedError("Contract regression after validation: " + "; ".join(issues[:5]))
        packaging.ensure_artifact_files(project.id, {"test_report.json": json.dumps({"run_id": run_id, "iteration": iteration, "status": suite.status, "total": suite.total, "passed": suite.passed, "failed": suite.failed, "errors": suite.errors, "output": suite.output[-4000:]}, indent=2)})
        self._commit(project.id, "Tests passing")
        self._stage_done(db, project, wf, "testing", f"Test suite passed ({suite.passed}/{suite.total})", agent="Testing Agent")

        from app.services.codegen.backend_app import generate_requirements_txt, numerical_requirements

        numerical = numerical_requirements(source_payload(app_root, ("backend",))["files"])
        if numerical:
            requirements = generate_requirements_txt(entities) + "\n".join(numerical) + "\n"
            fs.write_file("application/backend/requirements.txt", requirements)

        # ---- Review
        transition(db, project, ProjectStatus.REVIEW)
        self._stage_start(db, project, wf, "review", "Review Agent started", agent="Review/Critic Agent")
        artifact_rows = db.query(Artifact).filter(Artifact.project_id == project.id).all()
        review_agent = ReviewAgent(provider=compiler)
        review = review_agent.run(
            db, project,
            {**design_context, "architecture": arch_data, "source_files": source_payload(app_root, ("backend", "frontend"))["files"],
             "artifacts": [a.name for a in artifact_rows],
             "test_summary": f"{suite.total} tests, {suite.passed} passed, status={suite.status}"},
        )
        review_agent.record(db, project, review)
        packaging.ensure_artifact_files(project.id, {"review.json": review.model_dump_json(indent=2)})
        if review.verdict.lower() not in {"approved", "approved_with_notes", "pass"}:
            raise WorkflowFailedError(f"Review rejected the application: {review.verdict}")
        self._stage_done(db, project, wf, "review", f"Review complete: {review.verdict}", agent="Review/Critic Agent")

        # ---- Security
        transition(db, project, ProjectStatus.SECURITY_VALIDATION)
        self._stage_start(db, project, wf, "security", "Security Agent started", agent="Security/Quality Agent")
        security_agent = SecurityAgent(provider=compiler)
        security = security_agent.run(db, project, {"app_name": app_name, "source_files": source_payload(app_root, ("backend", "frontend"))["files"]})
        security_agent.record(db, project, security)
        packaging.ensure_artifact_files(project.id, {"security.json": security.model_dump_json(indent=2)})
        if security.critical_issues > 0 or security.verdict.lower() != "pass":
            areas = ", ".join(c.area for c in security.checks if c.status == "fail")
            raise WorkflowFailedError("Security audit blocked delivery. " + (
                f"Failed checks: {areas[:240]}" if areas else f"Verdict {security.verdict}, critical issues {security.critical_issues}"))
        self._stage_done(db, project, wf, "security", "Security validation passed", agent="Security/Quality Agent")

        # ---- Documentation
        transition(db, project, ProjectStatus.DOCUMENTATION)
        self._stage_start(db, project, wf, "documentation", "Documentation Agent started", agent="Documentation Agent")
        docs_agent = DocumentationAgent()
        docs_agent.run(db, project, {"analysis": analysis, "plan": plan_data, "architecture": arch_data,
                                     "entities": entities, "app_name": app_name})
        self._commit(project.id, "Documentation generated")
        self._stage_done(db, project, wf, "documentation", "Documentation generated", agent="Documentation Agent")

        # ---- Deployment
        transition(db, project, ProjectStatus.DEPLOYMENT)
        self._stage_start(db, project, wf, "deployment", "Deployment Agent started", agent="Deployment Agent")
        deploy_agent = DeploymentAgent()
        deploy_agent.run(db, project, {"app_name": app_name})
        self._commit(project.id, "Deployment configuration generated")

        # ---- Final validation + packaging (COMPLETED only when validation succeeds)
        self._check_cancel(db, project, wf)
        required = [
            "application/backend/main.py", "application/backend/database.py", "application/backend/models.py",
            "application/frontend/package.json", "application/frontend/src/App.tsx",
            "application/frontend/dist/index.html", "application/database/schema.sql",
            "application/tests/test_app.py", "application/README.md", "application/deployment/Dockerfile",
        ]
        missing = [r for r in required if not fs.exists(r)]
        if missing:
            raise WorkflowFailedError(f"Final validation failed — missing generated files: {', '.join(missing)}")
        verify_workspace(project.id)
        harness.require_release_checks()
        packages = {}
        for kind in packaging.PACKAGE_NAMES:
            harness.checkpoint()
            archive = packaging.build_zip(project.id, kind)
            if kind in {"application", "full"}:
                packaging.verify_runtime_archive(archive, verified_runtime)
            packages[kind] = package_digest(archive)
        components.clear()
        harness.save(packages=packages, tests_passed=suite.passed, record_smoke=smoke["name"] if smoke else None, journeys_passed=len(approved.spec.get("journeys", [])))
        self._stage_done(db, project, wf, "deployment", "Deployment prepared and packaged", agent="Deployment Agent")

        transition(db, project, ProjectStatus.COMPLETED)
        wf.state = "COMPLETED"
        wf.finished_at = utcnow()
        project.progress = 100
        db.commit()
        duration = ""
        if wf.started_at:
            started = wf.started_at.replace(tzinfo=timezone.utc) if wf.started_at.tzinfo is None else wf.started_at
            duration = f" in {round((datetime.now(timezone.utc) - started).total_seconds(), 1)}s"
        ev.emit_event(db, project.id, "project_completed", message=f"Project completed successfully{duration} — artifacts ready for download", progress=100, owner_id=project.owner_id, notify=True)
