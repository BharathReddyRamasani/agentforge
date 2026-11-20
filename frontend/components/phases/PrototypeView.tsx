"use client";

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
  Sparkles,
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

const QUICK_PROMPTS = [
  "Use modern glassmorphism styling and vibrant color gradients.",
  "Add interactive animations and smooth screen transitions.",
  "Include advanced real-time search and filter controls.",
  "Enhance mobile responsiveness and touch-friendly buttons.",
  "Include detailed KPI analytics cards and trend charts.",
];

function ValidationReport({ validation }: { validation: { verdict: string; checks: ValCheck[] } | null | undefined }) {
  const [open, setOpen] = useState(false);
  if (!validation) return null;
  const failed = validation.checks.filter((c) => c.mandatory && c.status === "fail");
  const passed = validation.checks.filter((c) => c.status === "pass").length;
  return (
    <div className="mt-3 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3.5 backdrop-blur-sm">
      <button
        onClick={() => setOpen(!open)}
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
        <ul className="mt-2.5 space-y-1.5 border-t border-slate-200/60 pt-2">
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

export function PrototypeView({ projectId }: { projectId: number }) {
  const workflow = useProject((s) => s.workflow);
  const prototype = useProject((s) => s.prototype);
  const refreshWorkflow = useProject((s) => s.refreshWorkflow);
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState<"changes" | "approve" | "start" | null>(null);
  const [error, setError] = useState("");
  const [confirmApprove, setConfirmApprove] = useState(false);
  const [version, setVersion] = useState<number | undefined>(undefined);
  const [viewport, setViewport] = useState<ViewportMode>("desktop");
  const [fullscreen, setFullscreen] = useState(false);
  const [iframeKey, setIframeKey] = useState(0);
  const iframeContainerRef = useRef<HTMLDivElement>(null);

  const token = getToken();
  const building = ["PROTOTYPE_BUILDING", "PROTOTYPE_REBUILDING", "PLAN_REVISION"].includes(workflow?.status ?? "");
  const inReview = ["AWAITING_REVIEW", "CHANGES_REQUESTED"].includes(workflow?.status ?? "");
  const approved = workflow?.status === "APPROVED";
  const selectedVersion = version ?? prototype?.version;
  const ready = prototype?.status === "ready";
  const needsAttention = prototype?.status === "needs_attention";
  const eligible = inReview && ready;

  useEffect(() => {
    setVersion(undefined);
  }, [prototype?.version]);

  const act = async (kind: "changes" | "approve" | "start") => {
    if (!token) return;
    setBusy(kind);
    setError("");
    try {
      if (kind === "changes") {
        await api.submitFeedback(token, projectId, feedback);
        setFeedback("");
      } else if (kind === "approve") {
        await api.approve(token, projectId, "Approved via web review", selectedVersion);
      } else {
        await api.startEngineering(token, projectId);
      }
      await refreshWorkflow(token, projectId);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Action failed");
    } finally {
      setBusy(null);
      setConfirmApprove(false);
    }
  };

  const reloadIframe = () => {
    setIframeKey((prev) => prev + 1);
  };

  const previewUrl = token ? api.previewUrl(projectId, token, version) : "";

  if (building || (!prototype && !inReview && !approved)) {
    return (
      <div className="rounded-2xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/90 to-purple-50/50 p-8 shadow-sm">
        <div className="flex items-center gap-4">
          <Spinner className="h-6 w-6 text-indigo-600" />
          <div>
            <p className="text-base font-semibold text-indigo-950">
              Prototype {workflow?.status === "PROTOTYPE_REBUILDING" || workflow?.status === "PLAN_REVISION" ? "is being rebuilt" : "is being generated"}…
            </p>
            <p className="mt-1 text-sm text-indigo-700/80">
              Autonomous pipeline: requirement analysis → architecture plan → dynamic prototype render → automated readiness validation.
            </p>
          </div>
        </div>
      </div>
    );
  }
  if (!prototype) return <EmptyState title="No prototype yet" />;

  return (
    <div className={cn("space-y-4", fullscreen && "fixed inset-0 z-50 overflow-auto bg-slate-900 p-6")}>
      {/* Header bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white/80 p-4 shadow-sm backdrop-blur-md">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900">Interactive Prototype</h2>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 border border-indigo-100">
              v{prototype.version}
            </span>
            {ready && (
              <span className="flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 border border-emerald-100">
                <CheckCircle2 className="h-3 w-3" /> Validated
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">High-fidelity responsive simulation with live state management</p>
        </div>

        <div className="flex items-center gap-2">
          {/* Viewport switchers */}
          <div className="hidden sm:flex items-center rounded-xl border border-slate-200 bg-slate-100/80 p-1">
            <button
              onClick={() => setViewport("desktop")}
              title="Desktop viewport"
              className={cn("rounded-lg p-1.5 transition", viewport === "desktop" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600 hover:text-slate-900")}
            >
              <Laptop className="h-4 w-4" />
            </button>
            <button
              onClick={() => setViewport("tablet")}
              title="Tablet viewport"
              className={cn("rounded-lg p-1.5 transition", viewport === "tablet" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600 hover:text-slate-900")}
            >
              <Tablet className="h-4 w-4" />
            </button>
            <button
              onClick={() => setViewport("mobile")}
              title="Mobile viewport"
              className={cn("rounded-lg p-1.5 transition", viewport === "mobile" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600 hover:text-slate-900")}
            >
              <Smartphone className="h-4 w-4" />
            </button>
          </div>

          {/* Action buttons */}
          <button
            onClick={reloadIframe}
            title="Refresh preview"
            className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
          {previewUrl && (
            <a
              href={previewUrl}
              target="_blank"
              rel="noreferrer"
              title="Open preview in new tab"
              className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
          <button
            onClick={() => setFullscreen(!fullscreen)}
            title={fullscreen ? "Exit fullscreen" : "Fullscreen preview"}
            className="flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </button>

          {/* Version history select */}
          <select
            value={selectedVersion}
            onChange={(e) => setVersion(Number(e.target.value))}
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

      {needsAttention && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50/90 p-4 shadow-sm">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <div className="text-sm text-red-700">
            <strong>This prototype version failed automated validation</strong> and cannot be approved.
            Review the failed checks below, then request changes to rebuild it — or pick another version.
          </div>
        </div>
      )}

      <div className={cn("grid gap-4", fullscreen ? "grid-cols-1" : "lg:grid-cols-3")}>
        {/* Iframe Viewport Frame */}
        <div
          ref={iframeContainerRef}
          className={cn(
            "flex flex-col items-center justify-center overflow-hidden rounded-2xl border border-slate-200/90 bg-slate-900/5 p-2 shadow-sm transition-all",
            fullscreen ? "h-[85vh]" : "lg:col-span-2"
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
            <iframe
              key={`${selectedVersion}-${iframeKey}`}
              title="Prototype preview"
              src={previewUrl}
              sandbox="allow-scripts allow-forms allow-same-origin"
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
                <span className="text-xs font-medium text-slate-400">Flow: {prototype.spec.screens.length} screens</span>
              </div>

              {approved ? (
                <div className="mt-4">
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-sm font-medium text-emerald-800">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      <span>Prototype v{prototype.version} is approved!</span>
                    </div>
                    <p className="mt-1 text-xs text-emerald-700 font-normal">
                      The approved UI/UX and domain data models are locked. You can now launch full-scale autonomous engineering.
                    </p>
                  </div>
                  <button
                    onClick={() => void act("start")}
                    disabled={busy !== null}
                    className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-4 py-3 text-sm font-semibold text-white shadow-md hover:from-indigo-700 hover:to-indigo-800 disabled:cursor-not-allowed disabled:opacity-60 transition"
                  >
                    {busy === "start" && <Spinner className="text-white" />} Start Autonomous Engineering
                  </button>
                </div>
              ) : (
                <div className="mt-3">
                  <div className={cn("rounded-xl p-3 text-xs font-medium border", eligible ? "bg-emerald-50/80 text-emerald-700 border-emerald-200/60" : "bg-slate-50 text-slate-500 border-slate-200")}>
                    {eligible
                      ? `Prototype v${prototype.version} passed validation — review interactions and approve.`
                      : building
                        ? "Agents are building and validating — review actions unlock on success."
                        : needsAttention
                          ? "This version failed validation — approval is disabled."
                          : "Review actions unlock when the prototype passes validation."}
                  </div>

                  {/* Feedback text area */}
                  <div className="mt-3">
                    <label className="text-xs font-semibold text-slate-700">Directive / Change Request</label>
                    <textarea
                      value={feedback}
                      onChange={(e) => setFeedback(e.target.value)}
                      rows={4}
                      placeholder="Specify stylistic, layout, or feature enhancements..."
                      disabled={!inReview}
                      className="mt-1.5 w-full rounded-xl border border-slate-200/90 px-3.5 py-2.5 text-sm text-slate-800 shadow-sm placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:cursor-not-allowed disabled:bg-slate-50"
                    />
                  </div>

                  {/* Quick suggestion prompt chips */}
                  {inReview && (
                    <div className="mt-2.5">
                      <span className="flex items-center gap-1 text-[11px] font-semibold text-slate-500">
                        <Sparkles className="h-3 w-3 text-amber-500" /> Quick directives
                      </span>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {QUICK_PROMPTS.map((p, idx) => (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => setFeedback((prev) => (prev ? `${prev} ${p}` : p))}
                            className="rounded-lg border border-slate-200 bg-slate-50/80 px-2 py-1 text-[11px] text-slate-600 hover:bg-indigo-50 hover:text-indigo-700 hover:border-indigo-200 transition"
                          >
                            + {p.split(" ").slice(0, 3).join(" ")}…
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Action buttons */}
                  <div className="mt-4 space-y-2">
                    <button
                      onClick={() => void act("changes")}
                      disabled={busy !== null || !inReview || feedback.trim().length < 3}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50 transition"
                    >
                      {busy === "changes" ? <Spinner className="text-white" /> : <Send className="h-4 w-4" />} Request Changes
                    </button>
                    <button
                      onClick={() => setConfirmApprove(true)}
                      disabled={busy !== null || !eligible}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50 transition"
                    >
                      <ThumbsUp className="h-4 w-4" /> Approve Prototype{selectedVersion ? ` v${selectedVersion}` : ""}
                    </button>
                  </div>
                </div>
              )}

              {error && <p className="mt-2 text-xs font-semibold text-red-600">{error}</p>}
              <ValidationReport validation={prototype.validation as { verdict: string; checks: ValCheck[] } | null} />
            </div>

            <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
              <p className="font-semibold text-slate-700">Demonstrated User Flow</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-1">
                {prototype.spec.user_flow.map((step, idx) => (
                  <span key={idx} className="flex items-center gap-1">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700">{step}</span>
                    {idx < prototype.spec.user_flow.length - 1 && <span className="text-slate-300">→</span>}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {confirmApprove && (
        <ConfirmDialog
          title={`Approve prototype v${selectedVersion}?`}
          body="Approval locks this exact prototype specification and kicks off full-scale autonomous engineering (Architecture, DB, Backend, React Frontend, Tests, Deployment). Continue?"
          confirmLabel="Approve & Begin Engineering"
          onCancel={() => setConfirmApprove(false)}
          onConfirm={() => void act("approve")}
        />
      )}
    </div>
  );
}
