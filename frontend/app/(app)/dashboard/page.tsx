"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, ArrowRight, CheckCircle2, Clock3, FolderKanban, Layers3, RefreshCw, Trash2, Workflow } from "lucide-react";
import { Topbar } from "@/components/shell";
import { getToken } from "@/lib/auth";
import { api } from "@/lib/api";
import { ProgressBar, StatusBadge } from "@/components/ui";
import { EmptyState, Spinner } from "@/components/common";
type Overview = Awaited<ReturnType<typeof api.overview>>;

export default function DashboardPage() {
  const [data, setData] = useState<Overview | null>(null);
  const { projects = [], reviews = [], activity = [], agents: agentActivity = [], artifacts = [], counts = {} } = data ?? {};
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  const [deleting, setDeleting] = useState<number | null>(null);

  async function remove(id: number, name: string) {
    const token = getToken();
    if (!token || deleting !== null || !confirm(`Permanently delete “${name}” and all its files and requirements?`)) return;
    setDeleting(id);
    try {
      await api.deleteProject(token, id);
      setData(null);
      setReload(n => n + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the project.");
    } finally {
      setDeleting(null);
    }
  }

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      setError("Your session is not available. Sign in again to load workspace data.");
      return;
    }
    let active = true;
    setLoading(true);
    setError("");

    void (async () => {
      try {
        const summary = await api.overview(token);
        if (active) setData(summary);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load workspace data.");
      } finally {
        if (active) setLoading(false);
      }
    })();

    return () => { active = false; };
  }, [reload]);

  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
  const completedCount = counts.COMPLETED ?? 0;
  const failedCount = (counts.FAILED ?? 0) + (counts.CANCELLED ?? 0);
  const activeCount = total - completedCount - failedCount;

  const stats = [
    { label: "Total projects", value: total, icon: FolderKanban, note: "Across the workspace" },
    { label: "In progress", value: activeCount, icon: Workflow, note: "Across the workspace" },
    { label: "Completed", value: completedCount, icon: CheckCircle2, note: "Across the workspace" },
    { label: "Stopped", value: failedCount, icon: Clock3, note: "Failed or cancelled" },
  ];

  return (
    <div>
      <section className="ws-overview"><Topbar eyebrow="Workspace" title="Engineering overview" subtitle="Track your builds, review prototypes and access your deliveries."/><Link className="ws-primary" href="/projects/new">Start a project <ArrowRight size={16}/></Link></section>

      {error && (
        <div role="alert" className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-300/15 bg-rose-400/[.08] px-4 py-3 text-sm text-rose-100">
          <span>{error}</span>
          <button type="button" onClick={() => setReload((value) => value + 1)} className="inline-flex items-center gap-2 rounded-lg border border-rose-200/15 px-3 py-1.5 text-xs font-semibold hover:bg-rose-200/10"><RefreshCw className="size-3.5" /> Retry</button>
        </div>
      )}

      {reviews.length > 0 && <section className="decision-queue">
        <h2>Ready for your review</h2>
        {reviews.map(p => <Link key={p.id} href={`/projects/${p.id}`}><span>{p.name}</span><span>Review prototype ↗</span></Link>)}
        {counts.AWAITING_REVIEW > reviews.length && <Link href="/projects?group=review">All {counts.AWAITING_REVIEW} reviews →</Link>}
      </section>}
      <div className="ws-metrics mb-6 grid grid-cols-2 gap-3 xl:grid-cols-4">
        {stats.map((stat) => (
          <section key={stat.label} className="rounded-xl border border-white/[.08] bg-white/[.035] p-4 sm:p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-medium text-slate-400">{stat.label}</p>
                <p className="mt-2 text-3xl font-semibold tracking-tight text-white">{loading || error ? "—" : stat.value}</p>
                <span className="sr-only">{stat.note}</span>
              </div>
              <span className="flex size-9 items-center justify-center rounded-lg border border-violet-200/10 bg-violet-300/[.08] text-violet-200"><stat.icon className="size-4" aria-hidden /></span>
            </div>
          </section>
        ))}
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-[1.2fr_.8fr]">
        <section className="overflow-hidden rounded-xl border border-white/[.08] bg-white/[.035]">
          <div className="flex items-center justify-between border-b border-white/[.07] px-4 py-4 sm:px-5">
            <div>
              <h2 className="text-sm font-semibold text-white">Project workflows</h2>
              <p className="mt-0.5 text-xs text-slate-500">Latest stages and progress</p>
            </div>
            <Link href="/projects" className="inline-flex items-center gap-1 text-xs font-semibold text-violet-200 hover:text-white">All projects <ArrowRight className="size-3.5" /></Link>
          </div>
          {loading ? <div className="flex justify-center py-12"><Spinner className="text-violet-300" /></div> : projects.length === 0 ? (
            <div className="p-4"><EmptyState title="Start your first project" hint="Describe an idea or choose a template to get started." /><Link href="/projects/new" className="mt-4 inline-flex min-h-10 items-center rounded-lg bg-violet-300 px-4 text-sm font-semibold text-[#171021]">Create project</Link></div>
          ) : (
            <ul className="divide-y divide-white/[.06]">
              {projects.slice(0, 7).map((project) => (
                <li key={project.id} className="grid gap-3 px-4 py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:px-5">
                  <div className="min-w-0">
                    <Link href={`/projects/${project.id}`} className="truncate text-sm font-semibold text-slate-100 hover:text-violet-200">{project.name}</Link> <span className="text-xs text-slate-400">Project #{project.project_number ?? project.id}</span>
                    <p className="mt-1 truncate text-xs text-slate-500">{project.current_stage || "No stage reported"} · Updated {new Date(project.updated_at).toLocaleString()}</p>
                    <div className="mt-3 flex items-center gap-3"><ProgressBar value={project.progress} className="max-w-[340px] flex-1 bg-white/10 [&>div]:bg-violet-300" /><span className="text-[11px] tabular-nums text-slate-400">{project.progress}%</span></div>
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusBadge status={project.status} />
                    <button type="button" aria-label={`Delete ${project.name}`} disabled={deleting !== null}
                      onClick={() => void remove(project.id, project.name)}
                      className="rounded-lg p-2 text-slate-400 hover:bg-rose-300/10 hover:text-rose-200 disabled:opacity-40">
                      <Trash2 className="size-4" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <div className="grid gap-5">
          <section className="rounded-xl border border-white/[.08] bg-white/[.035]">
            <div className="flex items-center gap-2 border-b border-white/[.07] px-4 py-4"><Activity className="size-4 text-cyan-200" /><div><h2 className="text-sm font-semibold text-white">Recent activity</h2><p className="text-xs text-slate-500">Latest project events</p></div></div>
            {loading ? <div className="flex justify-center py-8"><Spinner className="text-violet-300" /></div> : activity.length === 0 ? <p className="px-4 py-6 text-sm text-slate-500">Updates will appear here as agents work.</p> : (
              <ol className="divide-y divide-white/[.05]">
                {activity.map(({ project, event }) => <li key={`${project.id}-${event.id}`} className="px-4 py-3"><div className="flex items-center justify-between gap-3"><Link href={`/projects/${project.id}`} className="truncate text-xs font-semibold text-slate-200 hover:text-violet-200">{project.name}</Link><time className="shrink-0 text-[10px] text-slate-600" dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time></div><p className="mt-1 text-xs leading-relaxed text-slate-400">{event.agent ? `${event.agent} · ` : ""}{event.message}</p></li>)}
              </ol>
            )}
          </section>

          <section className="rounded-xl border border-white/[.08] bg-white/[.035]">
            <div className="flex items-center gap-2 border-b border-white/[.07] px-4 py-4"><Layers3 className="size-4 text-violet-200" /><div><h2 className="text-sm font-semibold text-white">Agent activity &amp; artifacts</h2><p className="text-xs text-slate-500">Recent executions and generated files</p></div></div>
            <div className="divide-y divide-white/[.06]">
              {agentActivity.length > 0 && <div className="px-4 py-3"><p className="mb-2 text-[10px] font-semibold uppercase tracking-[.16em] text-slate-600">Agent tasks</p><ul className="space-y-2">{agentActivity.slice(0, 4).map(({ project, agent }, index) => <li key={`${project.id}-${agent.agent}-${agent.started_at ?? index}`} className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="truncate text-xs font-medium text-slate-200">{agent.agent}</p><Link href={`/projects/${project.id}`} className="text-[10px] text-slate-500 hover:text-violet-200">{project.name} · {agent.stage}</Link></div><StatusBadge status={agent.status} /></li>)}</ul></div>}
              <div className="px-4 py-3"><p className="mb-2 text-[10px] font-semibold uppercase tracking-[.16em] text-slate-600">Recent artifacts</p>{artifacts.length === 0 ? <p className="text-xs text-slate-500">No artifacts returned for the recent projects.</p> : <ul className="space-y-2">{artifacts.slice(0, 4).map(({ project, artifact }) => <li key={`${project.id}-${artifact.id}`} className="flex items-start justify-between gap-3"><div className="min-w-0"><p className="truncate text-xs font-medium text-slate-200">{artifact.name}</p><Link href={`/projects/${project.id}`} className="text-[10px] text-slate-500 hover:text-violet-200">{project.name} · {artifact.artifact_type}</Link></div><span className="shrink-0 text-[10px] text-slate-600">v{artifact.version}</span></li>)}</ul>}</div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
