"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useProject } from "@/store/project";
import { EmptyState, SectionCard, Spinner, Tabs } from "@/components/common";
import type { PlanObj } from "@/types";

export function PlanView({ projectId, onGenerate }: { projectId: number; onGenerate?: () => void }) {
  const workflow = useProject((s) => s.workflow);
  const refreshWorkflow = useProject((s) => s.refreshWorkflow);
  const [plan, setPlan] = useState<PlanObj | null>(null);
  const [version, setVersion] = useState(0);
  const [tab, setTab] = useState("Prototype Plan");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);

  const ready = workflow?.stages.some(stage => stage.key === "plan" && stage.status === "completed");

  const load = useCallback(async () => {
    if (!ready) {
      setPlan(null);
      setLoadError("");
      setLoading(false);
      return;
    }
    const token = getToken();
    if (!token) {
      setLoadError("Your session is unavailable. Sign in again to load the development plan.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setLoadError("");
    try {
      const res = await api.getPlan(token, projectId);
      setPlan(res.plan);
      setVersion(res.version);
    } catch (e) {
      setPlan(null);
      if (e instanceof ApiError && e.status === 404) setLoadError("");
      else setLoadError(e instanceof Error ? e.message : "Could not load the development plan.");
    } finally {
      setLoading(false);
    }
  }, [projectId, ready]);

  useEffect(() => {
    void load();
  }, [load, workflow?.status]);

  const planning = workflow?.status === "PLANNING" && Boolean(workflow.active_job) && !plan;
  const canGeneratePrototype = ["PROTOTYPE_BUILDING", "PLANNING", "FAILED", "CANCELLED"].includes(workflow?.status ?? "") && !workflow?.active_job;

  const generate = async () => {
    const token = getToken();
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await api.buildPrototype(token, projectId);
      onGenerate?.();
      await refreshWorkflow(token, projectId);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to start prototype build");
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <div role="status" className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-8"><Spinner /><p className="text-sm text-slate-600">Loading saved development plan…</p></div>;
  if (loadError) return <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"><p>{loadError}</p><button type="button" onClick={() => void load()} className="mt-3 min-h-10 rounded-lg border border-rose-300 bg-white px-3 font-semibold text-rose-800">Retry loading plan</button></div>;
  if (planning) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-8">
        <Spinner /> <p className="text-sm text-slate-600">Planning Agent is creating your development plan…</p>
      </div>
    );
  }
  if (!plan) return <EmptyState title="No plan yet" hint="Complete requirement analysis first." />;

  const scope = plan.prototype_scope;
  const full = plan.full_application_plan;
  const mappings = plan.requirement_delivery ?? [];
  const deferred = mappings.filter(item => item.deferred_reason?.trim());

  return (
    <div>
      <h2 className="text-lg font-bold text-slate-900">Development Plan {version > 0 && <span className="text-sm font-medium text-slate-400">v{version}</span>}</h2>
      <p className="mb-4 text-sm text-slate-500">{plan.summary || "Review the prototype scope and implementation phases."}</p>
      <Tabs tabs={["Prototype Plan", "Full Application Plan"]} active={tab} onChange={setTab} />
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        {tab === "Prototype Plan" && (
          <>
            <SectionCard title="Prototype Scope">
              <p className="mb-3 text-sm text-slate-600">{scope.goal}</p>
              <ul className="space-y-1.5">
                {scope.include.map((f) => (
                  <li key={f} className="flex items-start gap-2 text-sm text-slate-700">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" /> {f}
                  </li>
                ))}
              </ul>
            </SectionCard>
            {Boolean(scope.acceptance_criteria?.length) && <SectionCard title="Acceptance criteria"><ul className="list-disc space-y-2 pl-5 text-sm text-slate-300">{scope.acceptance_criteria?.map((criterion, i) => <li key={i}>{criterion}</li>)}</ul></SectionCard>}
            <SectionCard title={`Prototype Screens (${scope.screens.length})`}>
              <ol className="space-y-2">
                {scope.screens.map((s, i) => (
                  <li key={s.name} className="flex items-start gap-2 text-sm text-slate-700">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-[10px] font-bold text-white">{i + 1}</span>
                    <span><strong>{s.name}</strong> — {s.purpose}</span>
                  </li>
                ))}
              </ol>
            </SectionCard>
          </>
        )}
        {tab === "Full Application Plan" && (
          <>
            <SectionCard title="Engineering Phases">
              <ul className="space-y-2 text-sm text-slate-700">
                {full.phases.map((p) => (
                  <li key={p.name} className="border-l border-violet-300/40 pl-4 pb-3"><strong>{p.name}</strong><p>{p.description}</p>
                    {Boolean(p.depends_on?.length) && <p className="mt-1 text-xs text-violet-200">Depends on {p.depends_on?.join(", ")}</p>}
                    <ul className="mt-2 list-disc space-y-1 pl-4">{p.tasks.map((task,i)=><li key={i}>{task}</li>)}</ul>
                    {Boolean(p.completion_criteria?.length) && <details className="mt-2"><summary>Completion criteria</summary><ul>{p.completion_criteria?.map((c,i)=><li key={i}>{c}</li>)}</ul></details>}</li>
                ))}
              </ul>
            </SectionCard>
            <SectionCard title="Requirement-Driven Technology Stack">
              <div className="grid gap-2 text-sm text-slate-700">
                {full.stack.language && <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">Language</span><span className="font-medium text-slate-800">{full.stack.language}</span></div>}
                <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">Frontend</span><span className="font-medium text-slate-800">{full.stack.frontend}</span></div>
                <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">Backend</span><span className="font-medium text-slate-800">{full.stack.backend}</span></div>
                <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">Database</span><span className="font-medium text-slate-800">{full.stack.database}</span></div>
                {full.stack.ml_framework && <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">ML / Deep Learning</span><span className="font-medium text-indigo-600">{full.stack.ml_framework}</span></div>}
                {full.stack.data_processing && <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">Data Processing</span><span className="font-medium text-blue-600">{full.stack.data_processing}</span></div>}
                {full.stack.vector_store && <div className="flex justify-between border-b border-slate-100 py-1.5"><span className="text-slate-500">Vector Store</span><span className="font-medium text-purple-600">{full.stack.vector_store}</span></div>}
                {full.stack.containerization && <div className="flex justify-between py-1.5"><span className="text-slate-500">Containerization</span><span className="font-medium text-slate-800">{full.stack.containerization}</span></div>}
              </div>
            </SectionCard>
          </>
        )}
      </div>
      {mappings.length > 0 && (
        <details className="mt-4 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-700">
          <summary className="cursor-pointer font-semibold text-slate-900">
            Requirement coverage · {mappings.length} mapped · {deferred.length} with deferred checks
          </summary>
          <p className="mt-2 text-xs text-slate-600">These are planned checks. Executed test results appear after engineering.</p>
          <ul className="mt-2 divide-y divide-slate-200">
            {mappings.map(item => (
              <li key={item.requirement_id} className="break-words py-3">
                <strong>{item.requirement_id}</strong> · {item.engineering_phase}
                <ul className="mt-1 list-disc pl-5">
                  {item.prototype_criteria.map(index => (
                    <li key={index}>{scope.acceptance_criteria?.[index - 1] ?? ("Criterion " + index)}</li>
                  ))}
                </ul>
                {item.deferred_reason && <p className="mt-1 text-amber-800">Deferred · {item.deferred_reason}</p>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {plan.revision_notes && (
        <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700">Revision: {plan.revision_notes}</p>
      )}
      <div className="mt-4 flex items-center justify-end gap-3">
        {error && <p className="text-sm text-red-600">{error}</p>}
        {canGeneratePrototype ? <button type="button" onClick={() => void generate()} disabled={busy} className="flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60">{busy && <Spinner className="text-white" />} {workflow?.status === "FAILED" ? "Retry prototype build" : "Generate Prototype →"}</button> : <p role="status" className="text-xs text-slate-500">{workflow?.active_job ? (workflow.status === "PROTOTYPE_BUILDING" ? "Prototype build in progress. This view updates automatically." : "A workflow job is finishing. This view updates automatically.") : `Workflow stage: ${workflow?.status?.replace(/_/g, " ") ?? "loading"}.`}</p>}
      </div>
    </div>
  );
}
