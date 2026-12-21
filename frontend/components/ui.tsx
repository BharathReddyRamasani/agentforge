import { cn } from "@/lib/utils";

function tone(status: string) {
  const key = status.toLowerCase().replace(/_/g, " ");
  if (["completed", "success", "approved", "ready", "pass", "passed"].includes(key)) return "border-emerald-300/15 bg-emerald-300/[.08] text-emerald-100";
  if (["failed", "error", "cancelled", "fail", "critical"].includes(key)) return "border-rose-300/15 bg-rose-300/[.08] text-rose-100";
  if (["running", "in progress", "progress", "analyzing", "engineering", "testing", "debugging"].includes(key)) return "border-cyan-300/15 bg-cyan-300/[.08] text-cyan-100";
  if (["awaiting review", "changes requested", "review", "needs attention", "warning"].includes(key)) return "border-amber-300/15 bg-amber-300/[.08] text-amber-100";
  return "border-white/10 bg-white/[.04] text-slate-300";
}

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return <span className={cn("inline-flex items-center rounded-full border px-2.5 py-1 text-[10px] font-semibold capitalize", tone(status))}>{label ?? status.replace(/_/g, " ")}</span>;
}

export function ProgressBar({ value, className }: { value: number; className?: string }) {
  const safe = Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : 0;
  return <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-white/10", className)} role="progressbar" aria-label="Workflow progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={safe}><div className="h-full rounded-full bg-violet-300 transition-[width] duration-500 motion-reduce:transition-none" style={{ width: `${safe}%` }} /></div>;
}

const STEPS = ["Requirements", "Plan", "Prototype review", "Engineering", "Results"];
function stepIndex(status: string): number {
  if (["CREATED", "ANALYZING"].includes(status)) return 0;
  if (["PLANNING", "PLAN_REVISION"].includes(status)) return 1;
  if (["PROTOTYPE_BUILDING", "PROTOTYPE_REBUILDING", "AWAITING_REVIEW", "CHANGES_REQUESTED", "APPROVED"].includes(status)) return 2;
  if (["ENGINEERING", "ARCHITECTURE", "FRONTEND_DEVELOPMENT", "BACKEND_DEVELOPMENT", "DATABASE_DEVELOPMENT", "INTEGRATION", "TESTING", "DEBUGGING", "REVIEW", "SECURITY_VALIDATION", "DOCUMENTATION", "DEPLOYMENT"].includes(status)) return 3;
  if (status === "COMPLETED") return 4;
  return -1;
}

export function Stepper({ status }: { status: string }) {
  const active = stepIndex(status);
  return <ol aria-label={`Workflow progress, ${status.replace(/_/g, " ")}`} className="flex items-center gap-1 sm:gap-2">{STEPS.map((label, index) => <li key={label} aria-current={index === active ? "step" : undefined} className="flex min-w-0 flex-1 items-center last:flex-none"><div className="flex min-w-0 flex-col items-center gap-1.5"><span className={cn("flex size-7 items-center justify-center rounded-full text-[10px] font-bold sm:size-8 sm:text-xs", index < active && "bg-violet-300 text-[#100c18]", index === active && "bg-violet-300 text-[#100c18] ring-4 ring-violet-300/10", index > active && "border border-white/10 bg-white/[.025] text-slate-500")}>{index < active ? "✓" : index + 1}</span><span className={cn("max-w-full truncate text-center text-[9px] font-medium sm:text-[11px]", index <= active ? "text-violet-100" : "text-slate-600")}>{label}</span></div>{index < STEPS.length - 1 && <span className={cn("mx-1 mb-5 h-px flex-1 sm:mx-2", index < active ? "bg-violet-300/60" : "bg-white/10")} aria-hidden />}</li>)}</ol>;
}
