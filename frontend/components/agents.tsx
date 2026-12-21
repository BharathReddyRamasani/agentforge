"use client";

import { useEffect, useState } from "react";
import { Activity, CheckCircle2, Clock3, Loader2, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AgentStatus, ProjectEvent } from "@/types";

// SQLite can return backend UTC timestamps without an explicit offset.
function utc(value: string) {
  return /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : value + "Z";
}

function elapsed(startedAt: string | null, finishedAt: string | null, now: number) {
  if (!startedAt) return "Timing not reported";
  const start = Date.parse(utc(startedAt));
  const end = finishedAt ? Date.parse(utc(finishedAt)) : now;
  if (!Number.isFinite(start) || !Number.isFinite(end)) return "Timing not reported";
  const seconds = Math.max(0, Math.round((end - start) / 1000));
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function AgentStatusIcon({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  if (normalized === "completed" || normalized === "success") return <CheckCircle2 className="size-4 text-emerald-300" aria-hidden />;
  if (normalized === "running" || normalized === "in_progress") return <Loader2 className="size-4 animate-spin text-cyan-200 motion-reduce:animate-none" aria-hidden />;
  if (normalized === "failed" || normalized === "error") return <XCircle className="size-4 text-rose-300" aria-hidden />;
  return <Clock3 className="size-4 text-slate-500" aria-hidden />;
}

export function AgentCard({ agent }: { agent: AgentStatus }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (agent.finished_at || !["running", "in_progress"].includes(agent.status)) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [agent.status, agent.finished_at]);
  return (
    <article className="rounded-xl border border-white/[.08] bg-white/[.035] p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[.08] bg-white/[.04]"><AgentStatusIcon status={agent.status} /></span>
          <div className="min-w-0"><h3 className="truncate text-sm font-semibold text-slate-100">{agent.agent}</h3><p className="mt-0.5 truncate text-xs text-slate-500">{agent.stage}</p></div>
        </div>
        <span className={cn("shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold capitalize", agent.status === "running" ? "border-cyan-200/20 bg-cyan-200/[.08] text-cyan-100" : agent.status === "completed" ? "border-emerald-200/15 bg-emerald-200/[.06] text-emerald-100" : agent.status === "failed" ? "border-rose-200/20 bg-rose-200/[.07] text-rose-100" : "border-white/10 bg-white/[.04] text-slate-400")}>{agent.status.replace(/_/g, " ")}</span>
      </div>
      <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-500">
        <span>Attempt {agent.attempts}</span> <span>· Duration {elapsed(agent.started_at, agent.finished_at, now)}</span>
        {agent.started_at && <time dateTime={utc(agent.started_at)}>Started {new Date(utc(agent.started_at)).toLocaleString()}</time>}
      </div>
      {agent.finished_at && <p className="mt-1 text-xs text-slate-400">Finished <time dateTime={utc(agent.finished_at)}>{new Date(utc(agent.finished_at)).toLocaleString()}</time></p>}
      {agent.error && <p role="alert" className="mt-3 break-words rounded-lg border border-rose-300/10 bg-rose-300/[.06] px-3 py-2 text-xs leading-relaxed text-rose-200">{agent.error}</p>}
    </article>
  );
}

export function AgentGrid({ agents }: { agents: AgentStatus[] }) {
  if (agents.length === 0) return <div className="rounded-xl border border-dashed border-white/10 px-4 py-8 text-center"><Activity className="mx-auto size-5 text-slate-600" /><p className="mt-2 text-sm font-medium text-slate-400">No agent records returned</p><p className="mt-1 text-xs text-slate-600">Tasks appear here when the workflow records an execution.</p></div>;
  return <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 2xl:grid-cols-3">{agents.map((agent, index) => <AgentCard key={`${agent.agent}-${agent.stage}-${agent.started_at ?? index}`} agent={agent} />)}</div>;
}

export function LogViewer({ logs, maxHeight }: { logs: ProjectEvent[]; maxHeight?: string | number }) {
  return (
    <div className="overflow-y-auto rounded-xl border border-white/[.08] bg-[#080b12] p-4 font-mono text-xs leading-relaxed text-slate-200" style={{ maxHeight: typeof maxHeight === "number" ? `${maxHeight}px` : maxHeight ?? 320 }} aria-label="Persisted project workflow log">
      {logs.length === 0 && <p className="text-slate-500">No workflow events returned.</p>}
      <ol className="space-y-1.5">{logs.map((log) => <li key={log.id} className="grid grid-cols-[auto_auto_minmax(0,1fr)] gap-x-2"><time className="whitespace-nowrap text-slate-500" dateTime={utc(log.created_at)}>{new Date(utc(log.created_at)).toLocaleTimeString()}</time><span className={log.status === "error" ? "text-rose-300" : log.status === "completed" ? "text-emerald-300" : "text-cyan-200"} aria-hidden>●</span><span className="break-words">{log.agent ? `[${log.agent}] ` : ""}{log.message}</span></li>)}</ol>
    </div>
  );
}
