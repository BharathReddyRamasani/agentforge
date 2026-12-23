"use client";

import { useEffect, useState } from "react";
import { Archive, CheckCircle2, Download, ExternalLink, Laptop, Smartphone, Tablet } from "lucide-react";
import { api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useProject } from "@/store/project";
import { SectionCard, Spinner } from "@/components/common";
import { StatusBadge } from "@/components/ui";
import type { DownloadPackage, TestRun } from "@/types";
import { cn } from "@/lib/utils";

type ViewportMode = "desktop" | "tablet" | "mobile";

export function ResultView({ projectId }: { projectId: number }) {
  const project = useProject((s) => s.project);
  const tests = useProject((s) => s.tests);
  const agents = useProject((s) => s.agents);
  const [pkgs, setPkgs] = useState<DownloadPackage[]>([]);
  const [loading, setLoading] = useState(true);
  const [packageError, setPackageError] = useState("");
  const [packageReload, setPackageReload] = useState(0);
  const [viewport, setViewport] = useState<ViewportMode>("desktop");
  const token = getToken();
  const workflow = useProject(s => s.workflow);
  const [evidence, setEvidence] = useState<Awaited<ReturnType<typeof api.getEvidence>> | null>(null);
  const [reportError, setReportError] = useState(false);
  const providers = [...new Set(evidence?.agent_history.map(row => row.provider).filter(Boolean))];
  function downloadEvidence() {
    if (!evidence) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(evidence, null, 2)], {type: "application/json"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = `agentforge-${projectId}-evidence.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  useEffect(() => {
    let live = true;
    if (!token) {
      setPackageError("Sign in to view downloadable packages.");
      setLoading(false);
      return () => { live = false; };
    }
    setEvidence(null);
    setReportError(false);
    api.getEvidence(token, projectId).then(data => { if (live) setEvidence(data); })
      .catch(() => { if (live) setReportError(true); });
    setLoading(true);
    setPackageError("");
    api.getDownloads(token, projectId).then((items) => {
      if (live) setPkgs(items);
    }).catch((reason: unknown) => {
      if (live) setPackageError(reason instanceof Error ? reason.message : "Could not load download packages.");
    }).finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [projectId, token, packageReload]);

  const lastTest: TestRun | undefined = [...tests].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];
  const previewUrl = token ? api.applicationPreviewUrl(projectId, token) : "";
  // The backend authorizes built assets with a SameSite=Lax cookie. Embedding across
  // different hosts cannot reliably establish that cookie in a third-party context.
  const embedPreview = Boolean(previewUrl && typeof window !== "undefined"
    && new URL(previewUrl).hostname === window.location.hostname);
  const fullPackage = pkgs.find((pkg) => pkg.kind === "full");
  return (
    <div className="space-y-6">
      {/* Success banner */}
      <div className="rounded-2xl border border-emerald-200/90 bg-gradient-to-r from-emerald-50/90 via-teal-50/60 to-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-500 text-white shadow-md shadow-emerald-500/20">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-xl font-bold text-slate-900">Application built</h2>
                <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                  {providers.includes("mock") ? "Includes simulated inference" : providers.join(" · ") || "Provider history unavailable"}
                </span>
              </div>
              <p className="text-xs text-slate-600 mt-0.5">
                Try the generated application in a temporary sandbox or download the project to deploy it.
              </p>
            </div>
          </div>
          {token && fullPackage && (
            <a
              href={api.downloadUrl(projectId, fullPackage.kind, token)}
              className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-5 py-2.5 text-sm font-semibold text-white shadow-md hover:from-indigo-700 hover:to-indigo-800 transition"
            >
              <Download className="h-4 w-4" /> Download {fullPackage.filename}
            </a>
          )}
        </div>

        {/* Telemetry chips */}
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4 border-t border-emerald-200/60 pt-4">
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Distinct agent records</span>
            <p className="text-base font-bold text-slate-900">{new Set(agents.map((a) => a.agent)).size} Recorded</p>
          </div>
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Latest test run</span>
            <p className="text-base font-bold text-emerald-700">{lastTest ? `${lastTest.passed}/${lastTest.total} passed · ${lastTest.status}` : "No run returned"}</p>
          </div>
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">{workflow?.harness?.record_smoke ? "Browser persistence check" : "Approved workflows replayed"}</span>
            <p className="text-base font-bold text-indigo-700">{workflow?.harness?.record_smoke || (workflow?.harness?.journeys_passed ?? "No record")}</p>
          </div>
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Approved prototype</span>
            <p className="text-base font-bold text-slate-900">{project?.approved_prototype_version ? `v${project.approved_prototype_version}` : "No record"}</p>
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Live Application Preview frame */}
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-2xl border border-slate-200/90 bg-white shadow-sm overflow-hidden">
            {/* Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-4 py-3">
              <div>
              <h3 className="text-sm font-bold text-slate-800">Application preview</h3>
                <p className="text-xs text-slate-500">Tabs share temporary data. Use a sample account inside the app. Reopen within 15 minutes of closing the last tab.</p>
              </div>

              <div className="flex items-center gap-2">
                {embedPreview && <div className="flex items-center rounded-lg border border-slate-200 bg-white p-0.5" role="group" aria-label="Preview viewport size">
                  <button type="button" aria-label="Desktop preview width" aria-pressed={viewport === "desktop"} onClick={() => setViewport("desktop")} className={cn("rounded-md p-1.5 transition", viewport === "desktop" ? "bg-indigo-50 text-indigo-600" : "text-slate-500 hover:text-slate-800")} title="Desktop">
                    <Laptop className="h-4 w-4" />
                  </button>
                  <button type="button" aria-label="Tablet preview width" aria-pressed={viewport === "tablet"} onClick={() => setViewport("tablet")} className={cn("rounded-md p-1.5 transition", viewport === "tablet" ? "bg-indigo-50 text-indigo-600" : "text-slate-500 hover:text-slate-800")} title="Tablet">
                    <Tablet className="h-4 w-4" />
                  </button>
                  <button type="button" aria-label="Mobile preview width" aria-pressed={viewport === "mobile"} onClick={() => setViewport("mobile")} className={cn("rounded-md p-1.5 transition", viewport === "mobile" ? "bg-indigo-50 text-indigo-600" : "text-slate-500 hover:text-slate-800")} title="Mobile">
                    <Smartphone className="h-4 w-4" />
                  </button>
                </div>}

                {previewUrl && (
                  <a
                    href={previewUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label="Open application preview in a new tab"
                    className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 shadow-xs transition"
                  >
                    <ExternalLink className="h-3.5 w-3.5" /> Open in New Tab
                  </a>
                )}
              </div>
            </div>

            {/* Iframe Viewport */}
            {embedPreview ? <div className="flex justify-center bg-slate-900/5 p-3">
              <div
                className={cn(
                  "w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm transition-all duration-300",
                  viewport === "desktop" && "max-w-full",
                  viewport === "tablet" && "max-w-[768px] border-4 border-slate-700",
                  viewport === "mobile" && "max-w-[390px] border-8 border-slate-800 rounded-[32px]"
                )}
              >
                <iframe
                  title="Generated application preview"
                  referrerPolicy="no-referrer"
                  src={previewUrl}
                  sandbox="allow-scripts allow-forms allow-same-origin"
                  className="h-[560px] w-full bg-white"
                />
              </div>
            </div> : <p className="p-5 text-sm text-slate-400">Open the live sandbox in a new tab. Tabs share the same temporary database for up to two hours. The downloaded project runs independently.</p>}
          </div>

        </div>

        {/* Right column: Download Artifacts Center */}
        <div className="space-y-6">
          <SectionCard title="Build evidence" subtitle="Project history and latest engineering results">
            {reportError ? <button className="text-sm underline" onClick={() => setPackageReload(v => v + 1)}>Retry evidence export</button>
              : evidence ? <div className="space-y-3 text-sm">
                <p>Review · {evidence.latest_review ?? "No record"}</p>
                <p>Security · {evidence.latest_security ? `${evidence.latest_security.critical} critical findings` : "No record"}</p>
                <p>Execution · {workflow?.execution_mode ?? "Unknown"}</p>
                <button onClick={downloadEvidence} className="flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-white hover:bg-indigo-500">
                  <Download size={15}/> Download evidence JSON
                </button>
              </div> : <Spinner/>}
          </SectionCard>
          <SectionCard title="Download center" subtitle="Package names, filenames, and sizes returned by the backend.">
            {packageError && <div role="alert" className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-300/15 bg-rose-300/[.06] p-3 text-xs text-rose-100"><span>{packageError}</span><button type="button" onClick={() => setPackageReload((value) => value + 1)} className="inline-flex min-h-9 items-center gap-1.5 rounded-md border border-rose-200/15 px-2.5 font-semibold"><Download className="size-3.5" /> Retry</button></div>}
            {loading ? (
              <div className="flex justify-center py-8">
                <Spinner />
              </div>
            ) : (
              <div className="space-y-3">
                {pkgs.length === 0 && <p className="rounded-lg border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">No downloadable packages returned.</p>}
                {pkgs.map((d) => {
                  const meta = { label: d.kind.replace(/[_-]/g, " "), icon: Archive, color: "from-slate-500 to-slate-700", desc: `Backend-listed package: ${d.filename}` };
                  const Icon = meta.icon;
                  return (
                    <div
                      key={d.kind}
                      className="group rounded-xl border border-slate-200/80 bg-white p-3.5 shadow-xs hover:border-indigo-300 hover:shadow-sm transition-all"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-center gap-2.5">
                          <div className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br text-white shadow-xs", meta.color)}>
                            <Icon className="h-4 w-4" />
                          </div>
                          <div>
                            <h4 className="text-xs font-bold text-slate-800 group-hover:text-indigo-600 transition-colors">
                              {meta.label}
                            </h4>
                            <span className="text-[11px] font-mono text-slate-400">
                            {d.filename} · {(d.size / 1024).toFixed(1)} KB
                            </span>
                          </div>
                        </div>

                        <a
                          href={api.downloadUrl(projectId, d.kind, token!)}
                          className="flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-indigo-600 hover:text-white transition shadow-2xs"
                        >
                          <Download className="h-3.5 w-3.5" /> Get
                        </a>
                      </div>
                      <p className="mt-2 text-[11px] text-slate-500 leading-relaxed">
                        {meta.desc}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </SectionCard>

          <SectionCard title="Latest recorded test">
            {!lastTest ? <p className="text-sm text-slate-500">No test run was returned for this project.</p> : <div className="space-y-2 text-xs text-slate-300"><p>Run <span className="font-mono">{lastTest.run_id}</span> · iteration {lastTest.iteration}</p><p>{lastTest.passed} passed · {lastTest.failed} failed · {lastTest.total} total</p><StatusBadge status={lastTest.status} /><p className="text-slate-500">{new Date(lastTest.created_at).toLocaleString()}</p></div>}
          </SectionCard>
        </div>
      </div>
    </div>
  );
}
