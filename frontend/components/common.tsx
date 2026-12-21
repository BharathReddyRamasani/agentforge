"use client";

import { useEffect, useRef } from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("h-5 w-5 animate-spin text-indigo-600 motion-reduce:animate-none", className)} aria-hidden />;
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return <div className="ws-empty rounded-xl border border-dashed border-white/10 bg-white/[.025] px-6 py-10 text-center"><p className="font-semibold text-slate-200">{title}</p>{hint && <p className="mt-1 text-sm text-slate-500">{hint}</p>}</div>;
}

export function Tabs({ tabs, active, onChange }: { tabs: string[]; active: string; onChange: (tab: string) => void }) {
  return <div role="group" aria-label="View selection" className="ws-tabs flex gap-1 overflow-x-auto border-b border-white/[.08] [scrollbar-width:thin]">{tabs.map((tab) => <button key={tab} type="button" aria-pressed={active === tab} onClick={() => onChange(tab)} className={cn("-mb-px shrink-0 border-b-2 px-3 py-2.5 text-xs font-medium transition sm:px-4 sm:text-sm", active === tab ? "border-violet-300 text-violet-100" : "border-transparent text-slate-500 hover:text-slate-200")}>{tab}</button>)}</div>;
}

export function ConfirmDialog({ title, body, confirmLabel, onConfirm, onCancel }: { title: string; body: string; confirmLabel: string; onConfirm: () => void; onCancel: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return <dialog ref={dialog} aria-labelledby="confirm-title" aria-describedby="confirm-body" onCancel={onCancel}
    className="forge-dialog w-[min(92vw,28rem)] rounded-xl border border-white/15 bg-[#151d19] p-6 text-white">
    <h3 id="confirm-title" className="text-xl font-semibold">{title}</h3>
    <p id="confirm-body" className="mt-3 text-sm leading-relaxed text-slate-300">{body}</p>
    <div className="mt-6 flex flex-wrap justify-end gap-3">
      <button type="button" autoFocus onClick={onCancel} className="min-h-11 rounded-md border border-white/20 px-4">Cancel</button>
      <button type="button" onClick={onConfirm} className="min-h-11 rounded-md bg-emerald-300 px-4 font-semibold text-emerald-950">{confirmLabel}</button>
    </div></dialog>;
}

export function SectionCard({ title, subtitle, children, action }: { title: string; subtitle?: string; children: React.ReactNode; action?: React.ReactNode }) {
  return <section className="rounded-xl border border-white/[.08] bg-white/[.035] p-4 sm:p-5"><div className="mb-3 flex items-start justify-between gap-3"><div><h3 className="font-semibold text-slate-100">{title}</h3>{subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}</div>{action}</div>{children}</section>;
}
