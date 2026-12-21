"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useProject } from "@/store/project";
import { EmptyState, SectionCard, Spinner, Tabs } from "@/components/common";
import type { AnalysisObj } from "@/types";

function List({ items }: { items: string[] }) {
  return (
    <ul className="space-y-1.5">
      {items.map((x, i) => (
        <li key={i} className="flex items-start gap-2 text-sm text-slate-700">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" /> {x}
        </li>
      ))}
    </ul>
  );
}

export function AnalysisView({ projectId, onProceed }: { projectId: number; onProceed?: () => void }) {
  const workflow = useProject((s) => s.workflow);
  const refreshWorkflow = useProject((s) => s.refreshWorkflow);
  const [analysis, setAnalysis] = useState<AnalysisObj | null>(null);
  const [tab, setTab] = useState("Overview");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);

  const ready = workflow?.stages.some(stage => stage.key === "analyze" && stage.status === "completed");

  const load = useCallback(async () => {
    if (!ready) {
      setAnalysis(null);
      setLoadError("");
      setLoading(false);
      return;
    }
    const token = getToken();
    if (!token) {
      setLoadError("Your session is unavailable. Sign in again to load requirement analysis.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setLoadError("");
    try {
      const res = await api.getAnalysis(token, projectId);
      setAnalysis(res.analysis);
    } catch (e) {
      setAnalysis(null);
      if (e instanceof ApiError && e.status === 404) setLoadError("");
      else setLoadError(e instanceof Error ? e.message : "Could not load requirement analysis.");
    } finally {
      setLoading(false);
    }
  }, [projectId, ready]);

  useEffect(() => {
    void load();
  }, [load, workflow?.status]);

  const analyzing = workflow?.status === "ANALYZING" && Boolean(workflow.active_job);
  const fresh = !analysis && workflow?.status === "CREATED";
  const canStartAnalysis = workflow?.status === "CREATED" && !workflow.active_job;
  const canStartPlanning = ["PLANNING", "ANALYZING", "FAILED", "CANCELLED"].includes(workflow?.status ?? "") && !workflow?.active_job;

  const start = async () => {
    const token = getToken();
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await api.analyze(token, projectId);
      await refreshWorkflow(token, projectId);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to start analysis");
    } finally {
      setBusy(false);
    }
  };

  const proceed = async () => {
    const token = getToken();
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await api.startPlanning(token, projectId);
      onProceed?.();
      await refreshWorkflow(token, projectId);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to start planning");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <h2 className="text-lg font-bold text-slate-900">Requirement Analysis</h2>
      <p className="mb-4 text-sm text-slate-500">Backend-returned requirement analysis and extracted findings.</p>
      {loading ? <div role="status" className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-8"><Spinner /><p className="text-sm text-slate-600">Loading saved requirement analysis…</p></div> : loadError ? <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"><p>{loadError}</p><button type="button" onClick={() => void load()} className="mt-3 min-h-10 rounded-lg border border-rose-300 bg-white px-3 font-semibold text-rose-800">Retry loading analysis</button></div> : analyzing && !analysis ? (
        <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-8">
          <Spinner /> <p className="text-sm text-slate-600">AI agents are analyzing your requirements…</p>
        </div>
      ) : fresh ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center">
          <p className="font-semibold text-slate-800">Requirement captured — analysis has not started yet.</p>
          <p className="mt-1 text-sm text-slate-500">Kick off the Requirement Analysis Agent when ready.</p>
          {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
          <button type="button" onClick={() => void start()} disabled={busy || !canStartAnalysis} className="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60">
            {busy && <Spinner className="text-white" />} {canStartAnalysis ? "Start Requirement Analysis" : "Analysis job already active"}
          </button>
        </div>
      ) : !analysis ? (
        <EmptyState title="No analysis yet" />
      ) : (
        <div>
          <Tabs tabs={["Overview", "User Roles", "Features", "User Flow", "Technical"]} active={tab} onChange={setTab} />
          <div className="mt-4 grid gap-4">
            {tab === "Overview" && (
              <>
                <SectionCard title="Project classification">
                  <div className="flex flex-wrap items-center gap-2 mb-3">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 border border-indigo-200 px-3 py-1 text-xs font-semibold text-indigo-700">
                      <span className="h-1.5 w-1.5 rounded-full bg-indigo-600 animate-pulse" />
                      {analysis.is_hybrid && analysis.hybrid_label ? `Hybrid: ${analysis.hybrid_label}` : (analysis.project_category || "Web Application Development")}
                    </span>
                    {analysis.secondary_categories?.slice(0, 2).map((sec) => (
                      <span key={sec} className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600 border border-slate-200">
                        {sec}
                      </span>
                    ))}
                  </div>
                  {analysis.technical_capabilities && analysis.technical_capabilities.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {analysis.technical_capabilities.map((cap) => (
                        <span key={cap} className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 border border-emerald-200">
                          ✓ {cap}
                        </span>
                      ))}
                    </div>
                  )}
                </SectionCard>
                <SectionCard title="Project Overview"><p className="text-sm text-slate-700">{analysis.purpose}</p></SectionCard>
                <SectionCard title="Core Value Proposition"><p className="text-sm text-slate-700">{analysis.core_value_proposition}</p></SectionCard>
                {analysis.clarification_questions && analysis.clarification_questions.length > 0 && (
                  <SectionCard title="Clarification Inquiries & Missing Information">
                    <div className="space-y-2 text-sm text-slate-600">
                      <p className="text-xs text-amber-700 font-medium">AgentForge identified the following architectural decisions to validate during prototype exploration:</p>
                      <ul className="space-y-1.5">
                        {analysis.clarification_questions.map((q, idx) => (
                          <li key={idx} className="flex items-start gap-2 text-xs text-slate-700">
                            <span className="text-amber-500 font-bold">?</span> {q}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </SectionCard>
                )}
              </>
            )}
            {tab === "User Roles" && (
              <SectionCard title={`Target Users & Roles (${analysis.user_roles.length})`}>
                <List items={[...analysis.target_users.map((t) => `User group: ${t}`), ...analysis.user_roles.map((r) => `Role: ${r}`)]} />
              </SectionCard>
            )}
            {tab === "Features" && (
              <SectionCard title={`Key Features (${analysis.essential_features.length})`}>
                <ul className="space-y-2">
                  {analysis.essential_features.map((f) => (
                    <li key={f.name} className="flex items-start gap-2 text-sm text-slate-700">
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                      <span><strong>{f.name}</strong>{f.description ? ` — ${f.description}` : ""}</span>
                    </li>
                  ))}
                </ul>
              </SectionCard>
            )}
            {tab === "User Flow" && (
              <SectionCard title="Primary User Flow">
                <ol className="space-y-2">
                  {analysis.primary_user_flow.map((s, i) => (
                    <li key={i} className="flex items-center gap-3 text-sm text-slate-700">
                      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">{i + 1}</span> {s}
                    </li>
                  ))}
                </ol>
              </SectionCard>
            )}
            {tab === "Technical" && (
              <>
                <SectionCard title="Functional Requirements">
                  <ul className="space-y-1.5 text-sm text-slate-700">
                    {analysis.functional_requirements.map((r) => <li key={r.id}><strong>{r.id}</strong> — {r.title}: {r.description}</li>)}
                  </ul>
                </SectionCard>
                <SectionCard title="Non-Functional Requirements">
                  <ul className="space-y-1.5 text-sm text-slate-700">
                    {analysis.non_functional_requirements.map((r) => <li key={r.id}><strong>{r.id}</strong> — {r.title}: {r.description}</li>)}
                  </ul>
                </SectionCard>
                <SectionCard title="Constraints & Ambiguities">
                  <List items={[...analysis.constraints, ...analysis.ambiguities.map((a) => `Open: ${a}`)]} />
                </SectionCard>
              </>
            )}
          </div>
          <div className="mt-4 flex items-center justify-end gap-3">
            {error && <p className="text-sm text-red-600">{error}</p>}
            {canStartPlanning ? <button type="button" onClick={() => void proceed()} disabled={busy} className="flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60">{busy && <Spinner className="text-white" />} Proceed to Planning →</button> : <p role="status" className="text-xs text-slate-500">Planning cannot be started from the current backend state ({workflow?.status?.replace(/_/g, " ") ?? "not reported"}).</p>}
          </div>
        </div>
      )}
    </div>
  );
}
