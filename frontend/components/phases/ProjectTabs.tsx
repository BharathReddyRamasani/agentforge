"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, FileText, RefreshCw, Search } from "lucide-react";
import { useProject } from "@/store/project";
import { AgentGrid, LogViewer } from "@/components/agents";
import { StatusBadge } from "@/components/ui";
import { EmptyState, SectionCard, Spinner, Tabs } from "@/components/common";
import { api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import type { Artifact, DebugRecord, ProjectFile, ProjectMemoryBlock, ReviewRecord, SecurityRecord, TestRun } from "@/types";

type Loader<T> = (token: string, projectId: number) => Promise<T>;
function useResource<T>(projectId: number, loader: Loader<T>) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const retry = () => setReload((value) => value + 1);

  useEffect(() => {
    let live = true;
    const token = getToken();
    setLoading(true);
    setError("");
    if (!token) {
      setError("Sign in to load this project data.");
      setLoading(false);
      return () => { live = false; };
    }
    void loader(token, projectId).then((result) => {
      if (live) setData(result);
    }).catch((reason: unknown) => {
      if (live) setError(reason instanceof Error ? reason.message : "The backend request failed.");
    }).finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [projectId, loader, reload]);
  return { data, loading, error, retry };
}

function ResourceState({ loading, error, retry, children }: { loading: boolean; error: string; retry: () => void; children: React.ReactNode }) {
  if (loading) return <div className="flex justify-center rounded-xl border border-white/[.08] bg-white/[.025] py-10"><Spinner className="text-violet-300" /></div>;
  if (error) return <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-300/15 bg-rose-300/[.06] p-4 text-sm text-rose-100"><span>{error}</span><button type="button" onClick={retry} className="inline-flex items-center gap-2 rounded-lg border border-rose-200/15 px-3 py-2 text-xs font-semibold"><RefreshCw className="size-3.5" />Retry</button></div>;
  return <>{children}</>;
}

function AgentsTab() {
  const agents = useProject((state) => state.agents);
  const roles = ["Requirement analysis", "Planning", "Product and prototype", "Architecture", "Database", "Backend", "Frontend", "Integration", "Testing", "Debugging", "Review", "Security", "Documentation", "Deployment"];
  return <><details className="studio-history mb-4"><summary>Agent responsibilities ({roles.length})</summary>
    <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{roles.map(role=><li key={role}>{role}</li>)}</ul></details><AgentGrid agents={agents} /></>;
}

function LogsTab() {
  const logs = useProject((state) => state.logs);
  return <SectionCard title="Workflow events" subtitle="Persisted events received from the project API"><LogViewer logs={logs} maxHeight={460} /></SectionCard>;
}

function TestsTab() {
  const tests = useProject((state) => state.tests);
  const [open, setOpen] = useState<string | null>(null);
  if (tests.length === 0) return <EmptyState title="No test runs returned" hint="Test history appears here when the backend has recorded runs." />;
  return <div className="space-y-3">{tests.map((test) => {
    const key = `${test.run_id}-${test.iteration}`;
    const expanded = open === key;
    return <article key={key} className="rounded-xl border border-white/[.08] bg-white/[.035] p-4">
      <button type="button" aria-expanded={expanded} onClick={() => setOpen(expanded ? null : key)} className="flex w-full flex-wrap items-center justify-between gap-3 text-left">
        <span><span className="block text-sm font-semibold text-slate-100">Run {test.run_id}</span><span className="mt-1 block text-xs text-slate-500">Iteration {test.iteration} · {test.created_at ? new Date(test.created_at).toLocaleString() : "Time not reported"}</span></span><span className="flex items-center gap-3"><span className="text-xs text-slate-400">{test.passed} passed · {test.failed} failed / {test.total}</span><StatusBadge status={test.status} /></span>
      </button>
      {expanded && <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-white/[.06] bg-[#080b12] p-3 font-mono text-xs text-slate-300">{test.output || "No output returned."}</pre>}
    </article>;
  })}</div>;
}

function MemoryTab({ projectId }: { projectId: number }) {
  const [query, setQuery] = useState("");
  const [version, setVersion] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [filterVersion, setFilterVersion] = useState("");
  const load = useCallback((token: string, id: number) => api.getMemory(token, id, submitted, undefined, 20, Number(filterVersion) || undefined), [submitted, filterVersion]);
  const { data, loading, error, retry } = useResource<ProjectMemoryBlock[]>(projectId, load);
  return <ResourceState loading={loading} error={error} retry={retry}>
    <SectionCard title="Project memory" subtitle="Retrieved context from the backend's project memory endpoint">
      <form onSubmit={(event) => { event.preventDefault(); setSubmitted(query.trim()); setFilterVersion(version); }} className="mb-4 flex flex-wrap gap-2">
        <label className="relative min-w-[220px] flex-1"><Search className="absolute left-3 top-2.5 size-4 text-slate-500" aria-hidden /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search project context" aria-label="Search project memory" className="h-10 w-full rounded-lg border border-white/10 bg-white/[.035] pl-9 pr-3 text-sm text-white placeholder:text-slate-600 focus:border-violet-300/50 focus:outline-none focus:ring-2 focus:ring-violet-400/15" /></label>
        <input aria-label="Memory artifact version" type="number" min="1" placeholder="All versions" value={version} onChange={e=>setVersion(e.target.value)} className="w-28 rounded-lg border border-white/15 bg-transparent px-2 text-sm text-white" />
        <button type="submit" className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-violet-200/20 bg-violet-200/10 px-4 text-xs font-semibold text-violet-100 hover:bg-violet-200/15"><Search className="size-3.5" />Search memory</button>
        {(submitted || filterVersion) && <button type="button" onClick={() => { setQuery(""); setSubmitted(""); setVersion(""); setFilterVersion(""); }} className="min-h-10 rounded-lg border border-white/10 px-3 text-xs text-slate-300">Clear</button>}
      </form>
      {!data?.length ? <EmptyState title="No memory blocks returned" hint={submitted ? "No stored context matched this search." : "There are no retrievable memory blocks for this project yet."} /> : <div className="space-y-3">{data.map((block, index) => <article key={`${block.source}-${block.version}-${index}`} className="rounded-lg border border-white/[.08] bg-[#0b0e16] p-4"><div className="flex flex-wrap items-center justify-between gap-2"><div className="flex flex-wrap items-center gap-2"><StatusBadge status="pending" label={block.artifact_type} /><span className="text-xs text-slate-400">{block.source}</span><span className="text-[10px] text-slate-600">v{block.version}</span></div><span className="text-[10px] text-slate-500">Backend score {Number(block.score).toFixed(3)}</span></div><p className="mt-3 whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-300">{block.text}</p></article>)}</div>}
    </SectionCard>
  </ResourceState>;
}

function DebuggingTab({ projectId }: { projectId: number }) {
  const load = useCallback((token: string, id: number) => api.getDebugging(token, id), []);
  const { data, loading, error, retry } = useResource<DebugRecord[]>(projectId, load);
  return <ResourceState loading={loading} error={error} retry={retry}>{!data?.length ? <EmptyState title="No debugging records returned" hint="The backend has not returned recorded diagnoses or fixes for this project." /> : <div className="space-y-3">{data.map((item) => <article key={item.id} className="rounded-xl border border-white/[.08] bg-white/[.035] p-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-white">{item.component || "Debug record"}</h3><span className="text-xs text-slate-500">Run {item.run_id} · Iteration {item.iteration} · {new Date(item.created_at).toLocaleString()}</span></div><p className="mt-3 text-xs font-semibold uppercase tracking-wider text-slate-500">Diagnosis</p><p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-300">{item.diagnosis}</p><p className="mt-3 text-xs font-semibold uppercase tracking-wider text-slate-500">Recorded fix</p><p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-300">{item.fix_applied || "No fix details returned."}</p></article>)}</div>}</ResourceState>;
}

function ReviewTab({ projectId }: { projectId: number }) {
  const load = useCallback((token: string, id: number) => api.getReview(token, id), []);
  const { data, loading, error, retry } = useResource<ReviewRecord[]>(projectId, load);
  return <ResourceState loading={loading} error={error} retry={retry}>{!data?.length ? <EmptyState title="No review records returned" hint="Review findings will appear when the backend records them." /> : <div className="space-y-3">{data.map((review) => <article key={review.id} className="rounded-xl border border-white/[.08] bg-white/[.035] p-4"><div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="text-sm font-semibold text-white">Code review · iteration {review.iteration}</h3><p className="mt-1 text-xs text-slate-500">{new Date(review.created_at).toLocaleString()}</p></div><StatusBadge status={review.verdict} /></div><dl className="mt-4 grid gap-2 sm:grid-cols-2">{[["Requirement compliance", review.requirement_compliance], ["Architecture consistency", review.architecture_consistency], ["Implementation completeness", review.implementation_completeness], ["Code quality", review.code_quality]].map(([label, value]) => <div key={label} className="rounded-lg border border-white/[.06] bg-white/[.025] p-3"><dt className="text-[10px] uppercase tracking-wider text-slate-500">{label}</dt><dd className="mt-1 text-xs text-slate-200">{value}</dd></div>)}</dl>{review.findings?.length > 0 && <ul className="mt-3 space-y-2">{review.findings.map((finding, index) => <li key={`${finding.area}-${index}`} className="rounded-lg border border-white/[.06] p-3"><div className="flex flex-wrap items-center gap-2"><StatusBadge status={finding.severity} /><span className="text-xs font-semibold text-slate-200">{finding.area}</span></div><p className="mt-2 text-sm text-slate-300">{finding.finding}</p>{finding.suggestion && <p className="mt-1 text-xs text-slate-500">Suggestion: {finding.suggestion}</p>}</li>)}</ul>}</article>)}</div>}</ResourceState>;
}

function SecurityTab({ projectId }: { projectId: number }) {
  const load = useCallback((token: string, id: number) => api.getSecurity(token, id), []);
  const { data, loading, error, retry } = useResource<SecurityRecord[]>(projectId, load);
  return <ResourceState loading={loading} error={error} retry={retry}>{!data?.length ? <EmptyState title="No security records returned" hint="Security checks have not been returned by the backend for this project." /> : <div className="space-y-3">{data.map((record) => <article key={record.id} className="rounded-xl border border-white/[.08] bg-white/[.035] p-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-white">Security review · iteration {record.iteration}</h3><StatusBadge status={record.verdict} label={`${record.verdict} · ${record.critical_issues} critical`} /></div><p className="mt-1 text-xs text-slate-500">{new Date(record.created_at).toLocaleString()}</p><ul className="mt-3 divide-y divide-white/[.06]">{record.checks.map((check, index) => <li key={`${check.area}-${index}`} className="flex flex-wrap items-start justify-between gap-2 py-3"><div><p className="text-xs font-semibold text-slate-200">{check.area}</p><p className="mt-1 text-xs leading-relaxed text-slate-400">{check.detail}</p></div><StatusBadge status={check.status} /></li>)}</ul></article>)}</div>}</ResourceState>;
}

function FilesTab({ projectId, kind }: { projectId: number; kind: "documentation" | "deployment" }) {
  const load = useCallback((token: string, id: number) => kind === "documentation" ? api.getDocumentation(token, id) : api.getDeployment(token, id), [kind]);
  const { data, loading, error, retry } = useResource<ProjectFile[]>(projectId, load);
  const title = kind === "documentation" ? "Documentation files" : "Deployment files";
  return <ResourceState loading={loading} error={error} retry={retry}>{!data?.length ? <EmptyState title={`No ${kind} files returned`} hint="The backend currently returned no files for this category." /> : <SectionCard title={title} subtitle="File metadata returned by the backend; no unconfirmed download route is assumed."><ul className="divide-y divide-white/[.06]">{data.map((file, index) => <li key={`${file.path}-${index}`} className="flex flex-wrap items-center gap-3 py-3"><FileText className="size-4 shrink-0 text-violet-200" /><div className="min-w-0 flex-1"><p className="truncate text-sm font-medium text-slate-200">{file.name}</p><p className="truncate text-xs text-slate-500">{file.path}</p></div><span className="text-xs text-slate-500">{(file.size / 1024).toFixed(1)} KB</span></li>)}</ul></SectionCard>}</ResourceState>;
}

function ArtifactsTab({ projectId }: { projectId: number }) {
  const load = useCallback((token: string, id: number) => api.getArtifacts(token, id), []);
  const { data, loading, error, retry } = useResource<Artifact[]>(projectId, load);
  const token = getToken();
  return <ResourceState loading={loading} error={error} retry={retry}>{!data?.length ? <EmptyState title="No artifacts returned" hint="Generated artifacts are listed here when available from the backend." /> : <div className="overflow-x-auto rounded-xl border border-white/[.08] bg-white/[.035]"><table className="w-full min-w-[650px] text-left text-sm"><thead><tr className="border-b border-white/[.07] text-[10px] uppercase tracking-wider text-slate-500"><th scope="col" className="px-4 py-3">Type</th><th scope="col" className="px-4 py-3">Artifact</th><th scope="col" className="px-4 py-3">Version / Stage</th><th scope="col" className="px-4 py-3">Size</th><th scope="col" className="px-4 py-3">Access</th></tr></thead><tbody className="divide-y divide-white/[.05]">{data.map((artifact) => <tr key={artifact.id}><td className="px-4 py-3 text-slate-400">{artifact.artifact_type}</td><td className="px-4 py-3 font-medium text-slate-200">{artifact.name}</td><td className="px-4 py-3 text-xs text-slate-400">v{artifact.version} · {artifact.stage}</td><td className="px-4 py-3 text-xs text-slate-400">{(artifact.size / 1024).toFixed(1)} KB</td><td className="px-4 py-3">{artifact.name.endsWith("/") ? <span className="text-xs text-slate-400">Included in application package</span> : token ? <a href={api.artifactDownloadUrl(projectId, artifact.id, token)} className="inline-flex items-center gap-1.5 rounded-md border border-white/10 px-2.5 py-1.5 text-xs font-medium text-violet-100 hover:bg-violet-200/10"><Download className="size-3.5" />Download</a> : <span className="text-xs text-slate-500">Sign in required</span>}</td></tr>)}</tbody></table></div>}</ResourceState>;
}

const PROJECT_TABS = ["Agents", "Memory", "Tests", "Debugging", "Review", "Security", "Documentation", "Deployment", "Artifacts", "Logs"];
export function ProjectTabs({ projectId }: { projectId: number }) {
  const [tab, setTab] = useState("Agents");
  return <section className="mt-8" aria-label="Project evidence and activity"><h2 className="mb-3 text-lg font-semibold tracking-tight text-white">Execution evidence</h2><Tabs tabs={PROJECT_TABS} active={tab} onChange={setTab} /><div className="mt-4">{tab === "Agents" && <AgentsTab />}{tab === "Memory" && <MemoryTab projectId={projectId} />}{tab === "Tests" && <TestsTab />}{tab === "Debugging" && <DebuggingTab projectId={projectId} />}{tab === "Review" && <ReviewTab projectId={projectId} />}{tab === "Security" && <SecurityTab projectId={projectId} />}{tab === "Documentation" && <FilesTab projectId={projectId} kind="documentation" />}{tab === "Deployment" && <FilesTab projectId={projectId} kind="deployment" />}{tab === "Artifacts" && <ArtifactsTab projectId={projectId} />}{tab === "Logs" && <LogsTab />}</div></section>;
}

export function LoadingView() {
  return <div role="status" aria-label="Loading project" className="flex items-center gap-3 rounded-xl border border-white/[.08] bg-white/[.035] p-10"><Spinner className="text-violet-300" /><p className="text-sm text-slate-300">Loading project…</p></div>;
}
