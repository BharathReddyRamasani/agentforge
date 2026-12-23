"use client";

import { ExecutionModePicker } from "@/components/ExecutionModePicker";
import type { ExecutionMode } from "@/types";

import dynamic from "next/dynamic";
import { use, useEffect, useState } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useProject } from "@/store/project";
import { useProjectStream } from "@/hooks/useProjectStream";
import { Stepper } from "@/components/ui";
import { Tabs } from "@/components/common";
import { Topbar } from "@/components/shell";





import { LoadingView, ProjectTabs } from "@/components/phases/ProjectTabs";
import { Spinner } from "@/components/common";

const AnalysisView = dynamic(() => import("@/components/phases/AnalysisView").then(m => m.AnalysisView), { loading: LoadingView });
const PlanView = dynamic(() => import("@/components/phases/PlanView").then(m => m.PlanView), { loading: LoadingView });
const PrototypeView = dynamic(() => import("@/components/phases/PrototypeView").then(m => m.PrototypeView), { loading: LoadingView });
const EngineeringView = dynamic(() => import("@/components/phases/EngineeringView").then(m => m.EngineeringView), { loading: LoadingView });
const ResultView = dynamic(() => import("@/components/phases/ResultView").then(m => m.ResultView), { loading: LoadingView });

const PHASES = ["Requirements", "Planning", "Prototype", "Engineering", "Result"];

function phaseFor(status: string, stage?: string): string {
  if (["CREATED", "ANALYZING"].includes(status)) return "Requirements";
  if (["PLANNING", "PLAN_REVISION"].includes(status)) return "Planning";
  if (["PROTOTYPE_BUILDING", "PROTOTYPE_REBUILDING", "AWAITING_REVIEW", "CHANGES_REQUESTED", "APPROVED"].includes(status)) return "Prototype";
  if (status === "COMPLETED") return "Result";
  if (status === "FAILED" || status === "CANCELLED") {
    if (stage === "analyze") return "Requirements";
    if (stage === "plan") return "Planning";
    if (stage === "prototype") return "Prototype";
  }
  return "Engineering";
}

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const projectId = Number(id);
  const token = getToken();
  const project = useProject((s) => s.project);
  const workflow = useProject((s) => s.workflow);
  const loading = useProject((s) => s.loading);
  const stale = useProject((s) => s.stale);
  const error = useProject((s) => s.error);
  const refresh = useProject((s) => s.refresh);
  const refreshWorkflow = useProject((s) => s.refreshWorkflow);
  const [phase, setPhase] = useState<string | null>(null);
  const [retryMode, setRetryMode] = useState<ExecutionMode>();
  const [retrying, setRetrying] = useState(false);
  const [confirmLease, setConfirmLease] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [cancelError, setCancelError] = useState("");

  const valid = Number.isSafeInteger(projectId) && projectId > 0;
  const current = valid && project?.id === projectId;
  useProjectStream(token, current && !loading && !error ? projectId : null);

  useEffect(() => {
    setRetryMode(undefined);
    setPhase(null);
    if (token && valid) {
      useProject.getState().beginProjectLoad(projectId);
      void refresh(token, projectId);
    }
  }, [projectId, token, valid, refresh]);

  if (!token) return <LoadingView />;
  if (!valid) return <p role="alert">Invalid project ID.</p>;
  if (loading || (!current && !error)) return <LoadingView />;
  if (error || !project) {
    return <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
      {error ?? "Project not found."}
      <button className="ml-4 underline" onClick={() => void refresh(token, projectId)}>Retry</button>
    </div>;
  }

  // The API advances the state before the next user-triggered job begins.
  const awaitingPlan = workflow?.status === "PLANNING" && !workflow.active_job;
  const awaitingBuild = workflow?.status === "PROTOTYPE_BUILDING" && !workflow.active_job &&
    workflow.stages.some(s => s.key === "plan" && s.status === "completed") &&
    !workflow.stages.some(s => s.key === "prototype" && s.status === "running");
  const active = phase ?? (awaitingPlan ? "Requirements" : awaitingBuild ? "Planning" :
    phaseFor(workflow?.status ?? "CREATED", workflow?.stage));
  const failed = !workflow?.active_job && (workflow?.status === "FAILED" || workflow?.status === "CANCELLED");
  // Interrupted (not failed, not running, not legitimately waiting): worker died or
  // server restarted mid-job. Safe to resume — regeneration is idempotent.
  const WAITING = new Set(["CREATED", "PLANNING", "AWAITING_REVIEW", "APPROVED", "COMPLETED"]);
  const interrupted =
    !!workflow &&
    !failed &&
    !awaitingBuild &&
    !WAITING.has(workflow.status) &&
    !workflow.active_job;

  const retry = async () => {
    if (!token) return;
    setRetrying(true);
    try {
      await api.retry(token, projectId, retryMode);
      setRetryMode(undefined);
      setPhase(null);
      await refreshWorkflow(token, projectId);
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Retry failed");
    } finally {
      setRetrying(false);
    }
  };

  const budget = workflow?.free_budget;
  const handoff = [
    project.name,
    project.description,
    `Workflow: ${(workflow?.status ?? project.status).replace(/_/g, " ")}`,
    `Stage: ${workflow?.stage || project.current_stage || "Pending"}`,
    `Progress: ${workflow?.progress ?? project.progress}%`,
    project.approved_prototype_version != null && `Approved prototype: v${project.approved_prototype_version}`,
    workflow?.last_error && `Last error: ${workflow.last_error}`,
  ].filter(Boolean).join("\n");

  return (
    <div>
      <Topbar eyebrow={`Project #${project.project_number ?? project.id}`} title={project.name} subtitle={`${workflow?.stage || project.current_stage || "Workflow stage not reported"} · ${workflow?.progress ?? project.progress}% complete`} />
      <div className="project-state mb-4 flex flex-wrap items-center gap-2"><span className="text-xs text-slate-500">Workflow status</span><span className="text-sm font-semibold text-slate-100">{workflow?.status.replace(/_/g, " ") ?? project.status.replace(/_/g, " ")}</span>{project.approved_prototype_version !== null && <span className="ml-auto text-xs text-slate-500">Approved prototype v{project.approved_prototype_version}</span>}<a className="ws-handoff" href={`data:text/plain;charset=utf-8,${encodeURIComponent(handoff)}`} download={`project-${project.project_number ?? project.id}-handoff.txt`}>Download project handoff ↓</a></div>

      {stale && (
        <div role="status" className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          Could not refresh the project. Agent status and results may be out of date.
          <button className="ml-3 underline" onClick={() => void refreshWorkflow(token, projectId)}>Retry refresh</button>
        </div>
      )}
      <div className="ws-timeline"><Stepper status={workflow?.status ?? "CREATED"} /></div>

      {budget && (
        <section aria-label="Free inference usage" className="project-state mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
          <strong className="capitalize">{budget.kind} · free AI</strong>
          <span>Requests <b className="tabular-nums">{budget.used}/{budget.limit}</b> (max {budget.maximum})</span>
          <span>Includes repairs <b className="tabular-nums">{budget.repairs}/{budget.repair_limit}</b> (max {budget.repair_maximum})</span>
          {budget.kind === "engineering" && <>
            <span>Saved designs <b>{budget.checkpoints}</b></span>
            <span>Extensions <b>{budget.extensions}</b></span>
          </>}
          {budget.kind === "engineering" && workflow?.active_job && (budget.used >= budget.limit * 0.9 || budget.repairs >= budget.repair_limit * 0.9) && (
            <p className="w-full text-xs">Near the current limit. Additional requests require new stage progress and available provider quota.</p>
          )}
        </section>
      )}

      {workflow?.active_job && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <span role="status">{workflow.cancel_requested || sending ? "Cancelling workflow…"
            : confirmLease === workflow.active_job ? "Stop this workflow? You can retry it later."
            : workflow.provider_wait ? `Waiting for AI service availability. Automatic retry ${workflow.provider_wait.attempt} of ${workflow.provider_wait.limit} at ${new Date(workflow.provider_wait.until * 1000).toLocaleTimeString()}.`
            : "Workflow running"}</span>
          {!workflow.cancel_requested && !sending && (confirmLease === workflow.active_job ? (
            <div className="flex gap-3">
              <button type="button" onClick={() => setConfirmLease(null)}>Keep running</button>
              <button type="button" className="rounded-lg bg-red-700 px-3 py-2 text-white" onClick={async () => {
                setSending(true);
                setCancelError("");
                try {
                  await api.cancel(token, projectId, confirmLease);
                } catch (e) {
                  setCancelError(e instanceof ApiError ? e.message : "Cancellation failed");
                } finally {
                  setConfirmLease(null);
                  setSending(false);
                  await refreshWorkflow(token, projectId);
                }
              }}>Confirm cancellation</button>
            </div>
          ) : <button type="button" className="rounded-lg border border-amber-600 px-3 py-2"
              onClick={() => { setCancelError(""); setConfirmLease(workflow.active_job); }}>Cancel workflow</button>)}
          {cancelError && <span role="alert">{cancelError}</span>}
        </div>
      )}
      {interrupted && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <AlertTriangle className="h-5 w-5 shrink-0 text-amber-500" />
          <p className="flex-1 text-sm text-amber-800">No active job is currently reported for this non-terminal workflow (status {workflow?.status.replace(/_/g, " ")}). Request a resume attempt only if that is expected.</p>
          {project.approved_prototype_version != null && (
            <ExecutionModePicker value={retryMode ?? workflow?.execution_mode ?? "auto"} onChange={setRetryMode} disabled={retrying} />
          )}
          <button onClick={() => void retry()} disabled={retrying} className="flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700 disabled:opacity-60">
            {retrying ? <Spinner className="text-white" /> : <RotateCcw className="h-4 w-4" />} Resume Workflow
          </button>
        </div>
      )}

      {failed && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-red-200 bg-red-50 p-4">
          <AlertTriangle className="h-5 w-5 text-red-500" />
          <p className="flex-1 text-sm text-red-700">{workflow?.status === "CANCELLED" ? "Workflow cancelled." : workflow?.last_error ?? "Workflow failed."}</p>
          {project.approved_prototype_version != null && (
            <ExecutionModePicker value={retryMode ?? workflow?.execution_mode ?? "auto"} onChange={setRetryMode} disabled={retrying} />
          )}
          <button onClick={() => void retry()} disabled={retrying} className="flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60">
            {retrying ? <Spinner className="text-white" /> : <RotateCcw className="h-4 w-4" />} Retry Workflow
          </button>
        </div>
      )}

      <div className="mt-5">
        <Tabs tabs={PHASES} active={active} onChange={setPhase} />
        <div className="mt-4">
          {active === "Requirements" && <AnalysisView projectId={projectId} onProceed={() => setPhase(null)} />}
          {active === "Planning" && <PlanView projectId={projectId} onGenerate={() => setPhase(null)} />}
          {active === "Prototype" && <PrototypeView projectId={projectId} onStart={() => setPhase(null)} />}
          {active === "Engineering" && <EngineeringView projectId={projectId} />}
          {active === "Result" && (workflow?.status === "COMPLETED" ? <ResultView projectId={projectId} /> : <EngineeringView projectId={projectId} />)}
        </div>
      </div>

      <ProjectTabs projectId={projectId} />
    </div>
  );

}
