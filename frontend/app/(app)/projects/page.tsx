"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Search, Trash2, RefreshCw, ArrowLeft, ArrowRight } from "lucide-react";
import { Topbar } from "@/components/shell";
import { getToken } from "@/lib/auth";
import { ApiError, api } from "@/lib/api";
import { ProgressBar, StatusBadge } from "@/components/ui";
import { EmptyState, Spinner } from "@/components/common";
import type { Project } from "@/types";

const PAGE_SIZE = 20;


function ProjectsContent() {
  const searchParams = useSearchParams();
  const [projects, setProjects] = useState<Project[]>([]);
  const [total, setTotal] = useState(0);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState<number | null>(null);
  const [page, setPage] = useState(0);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const fromUrl = searchParams.get("search") ?? "";
    setQuery(fromUrl);
    setFilter(searchParams.get("group") === "review" ? "review" : "all");
    setPage(0);
  }, [searchParams]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      setError("Your session has expired. Sign in again to load projects.");
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    setError("");
    const timer = setTimeout(async () => {
      try {
        const result = await api.listProjects(token, PAGE_SIZE, page * PAGE_SIZE, query, filter, signal);
        if (signal.aborted) return;
        setProjects(result.items);
        setTotal(result.total);
        setPage(Math.min(page, Math.max(0, Math.ceil(result.total / PAGE_SIZE) - 1)));
      } catch (e) {
        if (!signal.aborted) setError(e instanceof Error ? e.message : "Could not load projects.");
      } finally {
        if (!signal.aborted) setLoading(false);
      }
    }, query ? 200 : 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query, filter, page, reload]);

  const remove = async (id: number) => {
    if (!confirm("Delete this project and its associated records? This action cannot be undone.")) return;
    const token = getToken();
    if (!token) return;
    setDeleting(id);
    setError("");
    try {
      await api.deleteProject(token, id);
      setReload(value => value + 1);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Project could not be deleted.");
    } finally {
      setDeleting(null);
    }
  };

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const visible = projects;
  const unfiltered = !query && filter === "all";

  return (
    <div>
      <Topbar eyebrow="Project portfolio" title="Projects" subtitle="Find a project, check its stage, or open its workspace." />
      {error && <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-300/15 bg-rose-400/[.08] px-4 py-3 text-sm text-rose-100"><span>{error}</span><button type="button" onClick={() => setReload((value) => value + 1)} className="inline-flex items-center gap-2 rounded-lg border border-rose-200/15 px-3 py-1.5 text-xs font-semibold hover:bg-rose-200/10"><RefreshCw className="size-3.5" /> Retry</button></div>}

      <div className="ws-filters mb-4 flex flex-wrap items-center gap-2">
        <label className="relative min-w-[220px] flex-1">
          <Search className="absolute left-3 top-2.5 size-4 text-slate-500" aria-hidden />
          <input value={query} maxLength={200} onChange={(event) => { setQuery(event.target.value); setPage(0); }} placeholder="Search all projects…" aria-label="Search all projects" className="h-10 w-full rounded-lg border border-white/10 bg-white/[.04] pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-600 focus:border-violet-300/50 focus:outline-none focus:ring-2 focus:ring-violet-400/15" />
        </label>
        {(["all", "active", "review", "completed", "attention"] as const).map((value) => (
          <button key={value} type="button" aria-pressed={filter === value} onClick={() => { setFilter(value); setPage(0); }} className={`min-h-10 rounded-lg border px-3 text-xs font-semibold capitalize transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-light ${filter === value ? "border-violet-200/30 bg-violet-300/15 text-violet-100" : "border-white/10 bg-white/[.035] text-slate-400 hover:text-white"}`}>
            {value === "attention" ? "Needs attention" : value}
          </button>
        ))}
        <Link href="/projects/new" className="inline-flex min-h-10 items-center rounded-lg bg-violet-300 px-4 text-sm font-semibold text-[#171021] transition hover:bg-violet-200">Create project</Link>
      </div>

      {loading ? <div className="flex justify-center py-16"><Spinner className="text-violet-300" /></div> : error && projects.length === 0 ? null : visible.length === 0 ? (
        <EmptyState title={unfiltered ? "No projects yet" : "No matching projects"} hint={unfiltered ? "Create a project to start an engineering workflow." : "Try another search or filter."} />
      ) : (
        <div className="overflow-hidden rounded-xl border border-white/[.08] bg-white/[.035]">
          <div className="hidden grid-cols-[minmax(0,1.4fr)_minmax(110px,.7fr)_minmax(150px,1fr)_minmax(140px,1fr)_auto] gap-4 border-b border-white/[.07] px-5 py-3 text-[10px] font-semibold uppercase tracking-[.16em] text-slate-600 md:grid"><span>Project</span><span>Status</span><span>Current stage</span><span>Progress</span><span className="sr-only">Actions</span></div>
          <ul className="divide-y divide-white/[.06]">
            {visible.map((project) => (
              <li key={project.id} className="grid gap-3 px-4 py-4 md:grid-cols-[minmax(0,1.4fr)_minmax(110px,.7fr)_minmax(150px,1fr)_minmax(140px,1fr)_auto] md:items-center md:gap-4 md:px-5">
                <div className="min-w-0"><Link href={`/projects/${project.id}`} className="truncate text-sm font-semibold text-slate-100 hover:text-violet-200">{project.name}</Link> <span className="text-xs text-slate-400">Project #{project.project_number ?? project.id}</span><p className="mt-1 line-clamp-1 text-xs text-slate-500">{project.description || "No description returned"}</p></div>
                <div><span className="mr-2 text-[10px] uppercase text-slate-600 md:hidden">Status</span><StatusBadge status={project.status} /></div>
                <p className="truncate text-xs text-slate-400"><span className="mr-2 text-[10px] uppercase text-slate-600 md:hidden">Stage</span>{project.current_stage || "—"}</p>
                <div className="flex items-center gap-3"><ProgressBar value={project.progress} className="flex-1 bg-white/10 [&>div]:bg-violet-300" /><span className="w-9 text-right text-[11px] tabular-nums text-slate-400">{project.progress}%</span></div>
                <button type="button" onClick={() => void remove(project.id)} disabled={deleting === project.id} aria-label={`Delete ${project.name}`} title="Delete project" className="justify-self-end rounded-lg border border-transparent p-2 text-slate-600 transition hover:border-rose-300/20 hover:bg-rose-300/10 hover:text-rose-200 disabled:opacity-40"><Trash2 className="size-4" /></button>
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between border-t border-white/[.07] px-4 py-3 text-xs text-slate-500 sm:px-5">
            <span>{total === 0 ? 0 : page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {total}</span>
            <div className="flex items-center gap-2"><button type="button" onClick={() => setPage((value) => Math.max(0, value - 1))} disabled={page === 0} aria-label="Previous page" className="rounded-md border border-white/10 p-1.5 text-slate-300 disabled:opacity-30"><ArrowLeft className="size-3.5" /></button><span>{page + 1} / {pageCount}</span><button type="button" onClick={() => setPage((value) => Math.min(pageCount - 1, value + 1))} disabled={page >= pageCount - 1} aria-label="Next page" className="rounded-md border border-white/10 p-1.5 text-slate-300 disabled:opacity-30"><ArrowRight className="size-3.5" /></button></div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ProjectsPage() {
  return <Suspense fallback={<div role="status" className="py-12 text-center text-sm text-slate-500">Loading projects…</div>}><ProjectsContent /></Suspense>;
}
