"use client";

import { useProject } from "@/store/project";
import { AgentGrid, LogViewer } from "@/components/agents";
import { ProgressBar } from "@/components/ui";

export function EngineeringView({ projectId }: { projectId: number }) {
  const workflow = useProject((s) => s.workflow);
  const agents = useProject((s) => s.agents);
  const logs = useProject((s) => s.logs);
  const approvedVersion = useProject(s => s.project?.approved_prototype_version);
  const activeJob = Boolean(approvedVersion && workflow?.active_job) && !["COMPLETED", "FAILED", "CANCELLED"].includes(workflow?.status ?? "");

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Engineering execution</h2>
          <p className="text-sm text-slate-500">{activeJob ? `Backend reports an active job: ${workflow?.active_job}.` : workflow?.status === "APPROVED" ? "The prototype is approved; engineering has not started yet." : `No active engineering job is reported. Workflow status: ${workflow?.status?.replace(/_/g, " ") ?? "unavailable"}.`}</p>
        </div>
      </div>
      <div className="mb-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-2 flex items-center justify-between text-sm">
          <span className="font-medium text-slate-700">
            Workflow status · <span className="font-bold text-indigo-700">{workflow?.current_agent ?? workflow?.stage ?? workflow?.status ?? "Not reported"}</span>
          </span>
          <span className="font-bold text-slate-900">{workflow?.progress ?? 0}%</span>
        </div>
        <ProgressBar value={workflow?.progress ?? 0} />
      </div>
      {workflow?.execution_mode && approvedVersion && (
        <section className="mb-4 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-700">
          <h3 className="font-semibold">Engineering mode · <span className="capitalize">{workflow.execution_mode}</span></h3>
          <ul aria-label="Engine selections" className="mt-1 space-y-1">
            {workflow.harness?.decisions.map(({ assignment, engine, reason }, index) => (
              <li key={index}><strong className="capitalize">{assignment}</strong> · {engine} · {reason}</li>
            ))}
          </ul>
          {workflow.status === "COMPLETED" && workflow.harness?.packages && (
            <details className="mt-2">
              <summary className="cursor-pointer">{workflow.harness.tests_passed} tests passed · {workflow.harness.journeys_passed} journeys verified · Package checksums</summary>
              {Object.entries(workflow.harness.packages).map(([kind, hash]) => (
                <p className="mt-1 break-all text-xs" key={kind}>{kind} SHA-256 <code>{hash}</code></p>
              ))}
            </details>
          )}
        </section>
      )}
      {workflow && <ol aria-label="Engineering stages" className="stage-ledger">{workflow.stages.filter(s=>!["analyze","plan","prototype"].includes(s.key)).map(s=><li key={s.key} data-state={s.status}><strong>{s.label}</strong><span>{s.status}</span></li>)}</ol>}
      <AgentGrid agents={agents} />
      <h3 className="mb-2 mt-5 font-bold text-slate-900">Workflow logs</h3>
      <LogViewer logs={logs} maxHeight={300} />
    </div>
  );
}
