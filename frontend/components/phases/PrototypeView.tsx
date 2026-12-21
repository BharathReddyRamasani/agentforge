"use client";

import { ExecutionModePicker } from "@/components/ExecutionModePicker";
import type { ExecutionMode } from "@/types";

import { useEffect, useState, useRef } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  Laptop,
  Maximize2,
  Minimize2,
  RefreshCw,
  Send,
  Smartphone,
  Tablet,
  ThumbsUp,

  XCircle,
} from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useProject } from "@/store/project";
import { ConfirmDialog, EmptyState, Spinner } from "@/components/common";
import { cn } from "@/lib/utils";

interface ValCheck {
  name: string;
  mandatory: boolean;
  status: "pass" | "fail" | "skip";
  detail: string;
}

type ViewportMode = "desktop" | "tablet" | "mobile";

function ValidationReport({ validation }: { validation: { verdict: string; checks: ValCheck[] } | null | undefined }) {
  const [open, setOpen] = useState(false);
  if (!validation) return null;
  const failed = validation.checks.filter((c) => c.mandatory && c.status === "fail");
  const passed = validation.checks.filter((c) => c.status === "pass").length;
  return (
    <div className="mt-3 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3.5 backdrop-blur-sm">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="prototype-validation-checks"
        className="flex w-full items-center justify-between text-sm font-semibold text-slate-700 hover:text-slate-900 transition-colors"
      >
        <span className="flex items-center gap-2">
          {validation.verdict === "pass" ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          ) : (
            <XCircle className="h-4 w-4 text-red-500" />
          )}
          Validation: {validation.verdict === "pass" ? `${passed} checks passed` : `${failed.length} mandatory check${failed.length === 1 ? "" : "s"} failed`}
        </span>
        <ChevronDown className={cn("h-4 w-4 transition-transform duration-200", open && "rotate-180")} />
      </button>
      {open && (
        <ul id="prototype-validation-checks" className="mt-2.5 space-y-1.5 border-t border-slate-200/60 pt-2">
          {validation.checks.map((c) => (
            <li key={c.name} className="flex items-start gap-2 text-xs">
              <span
                className={cn(
                  "mt-1 inline-block h-2 w-2 shrink-0 rounded-full",
                  c.status === "pass" && "bg-emerald-500 shadow-sm shadow-emerald-500/50",
                  c.status === "fail" && "bg-red-500 shadow-sm shadow-red-500/50",
                  c.status === "skip" && "bg-slate-300"
                )}
              />
              <span className="text-slate-600 leading-relaxed">
                <strong className="font-mono text-slate-800">{c.name}</strong>
                {!c.mandatory && <span className="text-slate-400"> (optional)</span>} —{" "}
                <span className={cn(c.status === "pass" ? "text-emerald-700 font-medium" : c.status === "fail" ? "text-red-700 font-medium" : "")}>
                  {c.status}
                </span>
                {c.detail ? `: ${c.detail}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function PrototypeView({ projectId, onStart }: { projectId: number; onStart?: () => void }) {
  const workflow = useProject((s) => s.workflow);
  const project = useProject((s) => s.project);
  const logs = useProject(s => s.logs);
  const prototype = useProject((s) => s.prototype);
  const refreshWorkflow = useProject((s) => s.refreshWorkflow);
  const [mode, setMode] = useState<ExecutionMode>("auto");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState<"changes" | "approve" | "start" | null>(null);
  const [error, setError] = useState("");
  const [confirmation, setConfirmation] = useState<number | null>(null);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [viewport, setViewport] = useState<ViewportMode>("desktop");
  const [fullscreen, setFullscreen] = useState(false);
  useEffect(() => {
    if (!fullscreen) return;
    const exit = (event: KeyboardEvent) => { if (event.key === "Escape") setFullscreen(false); };
    window.addEventListener("keydown", exit);
    return () => window.removeEventListener("keydown", exit);
  }, [fullscreen]);
  const [iframeKey, setIframeKey] = useState(0);
  const iframeContainerRef = useRef<HTMLDivElement>(null);

  const token = getToken();
  const building = ["PROTOTYPE_BUILDING", "PROTOTYPE_REBUILDING", "PLAN_REVISION", "CHANGES_REQUESTED"].includes(workflow?.status ?? "");
  const inReview = workflow?.status === "AWAITING_REVIEW";
  const approved = workflow?.status === "APPROVED";
  const selectedVersion = version ?? prototype?.version;
  const currentVersion = selectedVersion === prototype?.version;
  const selectedVersionInfo = prototype?.versions.find((item) => item.version === selectedVersion);
  const ready = prototype?.status?.toLowerCase() === "ready";
  const needsAttention = currentVersion && prototype?.status?.toLowerCase() === "needs_attention";
  const validationPassed = prototype?.validation?.version === selectedVersion && prototype?.validation?.verdict?.toLowerCase() === "pass" && !prototype.validation.checks.some((check) => check.mandatory && check.status.toLowerCase() === "fail");
  const eligible = !workflow?.active_job && inReview && ready && validationPassed && currentVersion;
  const canStartEngineering = approved && selectedVersion === project?.approved_prototype_version;

  useEffect(() => {
    setConfirmation(null);
    setMode("auto");
    setFeedback("");
  }, [projectId, prototype?.version]);

  const act = async (kind: "changes" | "approve" | "start") => {
    if (!token || busy) return;
    setBusy(kind);
    setError("");
    try {
      if (kind === "changes") {
        if (!inReview || !currentVersion || !selectedVersion || !feedback.trim() || workflow?.active_job) return;
        await api.submitFeedback(token, projectId, feedback, selectedVersion);
        setFeedback("");
      } else if (kind === "approve") {
        if (!eligible || confirmation === null || confirmation !== selectedVersion) return;
        await api.approve(token, projectId, "Approved via web review", confirmation);
      } else {
        if (!canStartEngineering) return;
        await api.startEngineering(token, projectId, mode);
      }
      if (kind === "start") onStart?.();
      await refreshWorkflow(token, projectId);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Action failed");
    } finally {
      setBusy(null);
      setConfirmation(null);
    }
  };

  const reloadIframe = () => {
    setIframeKey((prev) => prev + 1);
  };

  const previewUrl = token ? api.previewUrl(projectId, token, selectedVersion) : "";

  if (building && workflow?.active_job) {
    return (
      <div className="rounded-2xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/90 to-purple-50/50 p-8 shadow-sm">
        <div className="flex items-center gap-4">
          <Spinner className="h-6 w-6 text-indigo-600" />
          <div>
            <p className="text-base font-semibold text-indigo-950">{workflow.provider_wait ? "Prototype paused for automatic retry" : "Generating prototype"}</p>
            <p className="mt-1 text-sm text-indigo-700/80">{workflow.status.replace(/_/g, " ")} · {workflow.progress}%{workflow.current_agent ? ` · ${workflow.current_agent}` : ""}</p>
          </div>
        </div>
      </div>
    );
  }
  if (!prototype) return <EmptyState title="No prototype version returned" hint={building ? `Workflow status is ${workflow?.status?.replace(/_/g, " ")}; no active job or prototype record is currently returned.` : "A prototype preview becomes available after the backend records a generated version."} />;

  return (
    <div className={cn("review-studio space-y-4", fullscreen && "fixed inset-0 z-50 overflow-auto bg-slate-900 p-6")}>
      {/* Header bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white/80 p-4 shadow-sm backdrop-blur-md">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900">Prototype studio</h2>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 border border-indigo-100">
              Previewing v{selectedVersion}{!currentVersion ? " · historical" : " · current"}
            </span>
            {validationPassed && currentVersion && (
              <span className="flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 border border-emerald-100">
                <CheckCircle2 className="h-3 w-3" /> Validated
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">Isolated preview for the selected prototype version.</p>
          {selectedVersionInfo?.created_at && <p className="mt-1 text-[10px] text-slate-600">Version record created {new Date(selectedVersionInfo.created_at).toLocaleString()} · status {selectedVersionInfo.status}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Viewport switchers */}
          <div className="flex items-center rounded-xl border border-slate-200 bg-slate-100/80 p-1" role="group" aria-label="Preview viewport size">
            <button
              type="button"
              onClick={() => setViewport("desktop")}
              aria-label="Desktop preview width"
              aria-pressed={viewport === "desktop"}
              title="Desktop viewport"
              className={cn("rounded-lg p-1.5 transition", viewport === "desktop" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600 hover:text-slate-900")}
            >
              <Laptop className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setViewport("tablet")}
              aria-label="Tablet preview width"
              aria-pressed={viewport === "tablet"}
              title="Tablet viewport"
              className={cn("rounded-lg p-1.5 transition", viewport === "tablet" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600 hover:text-slate-900")}
            >
              <Tablet className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setViewport("mobile")}
              aria-label="Mobile preview width"
              aria-pressed={viewport === "mobile"}
              title="Mobile viewport"
              className={cn("rounded-lg p-1.5 transition", viewport === "mobile" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600 hover:text-slate-900")}
            >
              <Smartphone className="h-4 w-4" />
            </button>
          </div>

          {/* Action buttons */}
          <button
            type="button"
            onClick={reloadIframe}
            aria-label="Refresh prototype preview"
            title="Refresh preview"
            className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
          {previewUrl && (
            <a
              href={previewUrl}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Open prototype preview in a new tab"
              title="Open preview in new tab"
              className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
          <button
            type="button"
            onClick={() => setFullscreen(!fullscreen)}
            aria-label={fullscreen ? "Exit fullscreen preview" : "Open fullscreen preview"}
            aria-pressed={fullscreen}
            title={fullscreen ? "Exit fullscreen" : "Fullscreen preview"}
            className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </button>

          {/* Version history select */}
          <select
            value={selectedVersion}
            onChange={(e) => { setVersion(Number(e.target.value)); setFeedback(""); setConfirmation(null); }}
            aria-label="Select prototype version"
            className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm focus:border-indigo-500 focus:outline-none"
          >
            {prototype.versions.map((v) => (
              <option key={v.version} value={v.version}>
                v{v.version} ({v.status})
              </option>
            ))}
          </select>
        </div>
      </div>

      {currentVersion && needsAttention && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50/90 p-4 shadow-sm">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <div className="text-sm text-red-700">
            <strong>This prototype version failed automated validation</strong> and cannot be approved.
            Review the failed checks below, then request changes to rebuild it — or pick another version.
          </div>
        </div>
      )}

      <div className={cn("grid gap-4", fullscreen ? "grid-cols-1" : "xl:grid-cols-[minmax(0,1fr)_320px]")}>
        {/* Iframe Viewport Frame */}
        <div
          ref={iframeContainerRef}
          className={cn(
            "flex flex-col items-center justify-center overflow-hidden rounded-2xl border border-slate-200/90 bg-slate-900/5 p-2 shadow-sm transition-all",
            fullscreen ? "h-[85vh]" : "min-w-0"
          )}
        >
          <div
            className={cn(
              "w-full transition-all duration-300 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-md",
              viewport === "desktop" && "max-w-full",
              viewport === "tablet" && "max-w-[768px] border-4 border-slate-700",
              viewport === "mobile" && "max-w-[390px] border-8 border-slate-800 rounded-[32px]"
            )}
          >
            <div className="studio-window"><span aria-hidden>● ● ●</span><span>{project?.name} / v{selectedVersion}</span></div>
            <iframe
              key={`${selectedVersion}-${iframeKey}`}
              title="Prototype preview"
              src={previewUrl}
              sandbox="allow-scripts allow-forms" referrerPolicy="no-referrer"
              className={cn("w-full bg-white transition-all", fullscreen ? "h-[80vh]" : "h-[540px]")}
            />
          </div>
        </div>

        {/* Feedback & Actions Panel (hidden in fullscreen) */}
        {!fullscreen && (
          <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-5 shadow-sm backdrop-blur-md flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-slate-900">Prototype Review</h3>
                <span className="text-xs font-medium text-slate-400">{currentVersion ? `Flow: ${prototype.spec.screens.length} screens` : `Previewing historical v${selectedVersion}`}</span>
              </div>

              {approved ? (
                <div className="mt-4">
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-sm font-medium text-emerald-800">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      <span>Prototype v{prototype.version} is approved!</span>
                    </div>
                    <p className="mt-1 text-xs text-emerald-700 font-normal">
                      Approved version: v{project?.approved_prototype_version ?? "—"}. Starting engineering is a separate action.
                    </p>
                  </div>
                  <div className="mt-4">
                    <ExecutionModePicker value={mode} onChange={setMode} disabled={busy !== null || !canStartEngineering} />
                  </div>
                  <button
                    onClick={() => void act("start")}
                    disabled={busy !== null || !canStartEngineering}
                    className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-4 py-3 text-sm font-semibold text-white shadow-md hover:from-indigo-700 hover:to-indigo-800 disabled:cursor-not-allowed disabled:opacity-60 transition"
                  >
                    {busy === "start" && <Spinner className="text-white" />}{canStartEngineering ? "Start Autonomous Engineering" : `Switch to approved version v${project?.approved_prototype_version ?? "—"}`}
                  </button>
                </div>
              ) : (
                <div className="mt-3">
                  <div className={cn("rounded-xl p-3 text-xs font-medium border", eligible ? "bg-emerald-50/80 text-emerald-700 border-emerald-200/60" : "bg-slate-50 text-slate-500 border-slate-200")}>
                    {eligible
                      ? `Prototype v${prototype.version} passed mandatory validation — review the preview and explicitly approve this version.`
                      : building
                        ? "Agents are building and validating — review actions unlock on success."
                        : needsAttention
                          ? "This version failed validation — approval is disabled."
                          : !currentVersion
                            ? `You are previewing v${selectedVersion}. Only the latest version (v${prototype.version}) can be submitted for review or approved.`
                            : "Approval is available only for the current version after mandatory validation passes and the workflow awaits review."}
                  </div>

                  {/* Feedback text area */}
                  <div className="mt-3">
                    <label htmlFor="revision-feedback" className="text-xs font-semibold text-slate-700">Revision request</label>
                    <textarea
                      value={feedback}
                      onChange={(e) => setFeedback(e.target.value)}
                      rows={4}
                      placeholder="Describe the behavior you expected and what should change."
                      disabled={!inReview || !currentVersion}
                      id="revision-feedback" className="mt-1.5 w-full rounded-xl border border-slate-200/90 px-3.5 py-2.5 text-sm text-slate-800 shadow-sm placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:cursor-not-allowed disabled:bg-slate-50"
                    />
                  </div>

                  <div className="mt-4 space-y-2">
                    <button
                      onClick={() => void act("changes")}
                      disabled={busy !== null || !inReview || !currentVersion || feedback.trim().length < 3}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50 transition"
                    >
                      {busy === "changes" ? <Spinner className="text-white" /> : <Send className="h-4 w-4" />} Request Changes
                    </button>
                    <button
                      onClick={() => setConfirmation(selectedVersion ?? null)}
                      disabled={busy !== null || !eligible}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50 transition"
                    >
                      <ThumbsUp className="h-4 w-4" /> Approve Prototype{selectedVersion ? ` v${selectedVersion}` : ""}
                    </button>
                  </div>
                </div>
              )}

              {error && <p role="alert" className="mt-2 text-xs font-semibold text-red-600">{error}</p>}
              {currentVersion ? <ValidationReport validation={prototype.validation as { verdict: string; checks: ValCheck[] } | null} /> : <p className="mt-3 rounded-lg border border-white/10 bg-white/[.025] p-3 text-xs text-slate-400">The API returns validation for the latest prototype only; no historical validation is available to display here.</p>}
            </div>

            {currentVersion && <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
              <p className="font-semibold text-slate-700">Review these workflows</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-1">
                {prototype.spec.user_flow.map((step, idx) => (
                  <span key={idx} className="flex items-center gap-1">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700">{step}</span>
                    {idx < prototype.spec.user_flow.length - 1 && <span className="text-slate-300">→</span>}
                  </span>
                ))}
              </div>
            </div>}
          </div>
        )}
      </div>

      <details className="studio-history"><summary>Version and revision history · {prototype.versions.length}</summary>
        <ol>{[...prototype.versions].reverse().map(v=><li key={v.version}><button onClick={()=>{setVersion(v.version); setFeedback("");}} aria-pressed={v.version===selectedVersion}>View v{v.version}</button><span>{v.status}</span><time dateTime={v.created_at}>{new Date(v.created_at).toLocaleString()}</time></li>)}</ol>
        {logs.filter(l=>["changes_requested","plan_revision","prototype_rebuilt"].includes(l.event)).map(l=><p key={l.id}>{l.message} · {new Date(l.created_at).toLocaleString()}</p>)}
      </details>
              {confirmation !== null && (
        <ConfirmDialog
          title={`Approve prototype v${confirmation}?`}
          body="This explicitly approves the latest validated prototype version. Engineering will not start until you separately choose Start Autonomous Engineering. Continue?"
          confirmLabel="Approve This Version"
          onCancel={() => setConfirmation(null)}
          onConfirm={() => void act("approve")}
        />
      )}
    </div>
  );
}
