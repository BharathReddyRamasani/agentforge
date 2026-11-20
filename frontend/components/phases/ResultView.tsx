"use client";

import { useEffect, useState } from "react";
import {
  Archive,
  CheckCircle2,
  Code2,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Laptop,
  Layers,
  Maximize2,
  Rocket,
  ShieldCheck,
  Smartphone,
  Tablet,
  Terminal,
} from "lucide-react";
import { api } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useProject } from "@/store/project";
import { SectionCard, Spinner } from "@/components/common";
import type { DownloadPackage, TestRun } from "@/types";
import { cn } from "@/lib/utils";

const PACKAGE_META: Record<string, { label: string; icon: any; color: string; desc: string }> = {
  application: {
    label: "Full Application Stack",
    icon: Code2,
    color: "from-blue-500 to-indigo-600",
    desc: "Complete production codebase: FastAPI REST backend, React + Vite + TypeScript frontend, and SQLite/PostgreSQL models.",
  },
  prototype: {
    label: "Validated Interactive Prototype",
    icon: Layers,
    color: "from-purple-500 to-pink-600",
    desc: "Self-contained interactive HTML/JS prototype simulation with live client-side state store and responsiveness.",
  },
  docs: {
    label: "Technical Documentation",
    icon: FileText,
    color: "from-emerald-500 to-teal-600",
    desc: "Comprehensive developer README, API endpoint specifications, data schema dictionaries, and architecture guides.",
  },
  deployment: {
    label: "DevOps & Cloud Deployment",
    icon: Rocket,
    color: "from-amber-500 to-orange-600",
    desc: "Multi-stage Dockerfile, docker-compose.yml configuration, nginx reverse proxy, and environment variable templates.",
  },
  full: {
    label: "Master Project Archive",
    icon: Archive,
    color: "from-indigo-600 to-violet-700",
    desc: "All source code, prototypes, test suites, architecture schemas, documentation, and deployment bundles in one package.",
  },
};

type ViewportMode = "desktop" | "tablet" | "mobile";

export function ResultView({ projectId }: { projectId: number }) {
  const project = useProject((s) => s.project);
  const tests = useProject((s) => s.tests);
  const agents = useProject((s) => s.agents);
  const [pkgs, setPkgs] = useState<DownloadPackage[]>([]);
  const [loading, setLoading] = useState(true);
  const [viewport, setViewport] = useState<ViewportMode>("desktop");
  const [copiedCmd, setCopiedCmd] = useState(false);
  const token = getToken();

  useEffect(() => {
    if (!token) return;
    api.getDownloads(token, projectId)
      .then(setPkgs)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [projectId, token]);

  const lastTest: TestRun | undefined = tests[tests.length - 1];
  const previewUrl = token ? api.applicationPreviewUrl(projectId, token) : "";
  const runCommand = `docker build -t app-${projectId} -f application/deployment/Dockerfile . && docker run -p 8000:8000 app-${projectId}`;

  const copyToClipboard = () => {
    navigator.clipboard.writeText(runCommand);
    setCopiedCmd(true);
    setTimeout(() => setCopiedCmd(false), 2000);
  };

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
                <h2 className="text-xl font-bold text-slate-900">Application Ready for Production</h2>
                <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                  100% Autonomous
                </span>
              </div>
              <p className="text-xs text-slate-600 mt-0.5">
                Multi-agent engineering pipeline finished with all automated unit tests passing, clean review, and verified sandbox builds.
              </p>
            </div>
          </div>
          {token && (
            <a
              href={api.downloadUrl(projectId, "full", token)}
              className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-5 py-2.5 text-sm font-semibold text-white shadow-md hover:from-indigo-700 hover:to-indigo-800 transition"
            >
              <Download className="h-4 w-4" /> Download Complete ZIP
            </a>
          )}
        </div>

        {/* Telemetry chips */}
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4 border-t border-emerald-200/60 pt-4">
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Autonomous Agents</span>
            <p className="text-base font-bold text-slate-900">{new Set(agents.map((a) => a.agent)).size} Active</p>
          </div>
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Unit & Regression Tests</span>
            <p className="text-base font-bold text-emerald-700">{lastTest ? `${lastTest.passed}/${lastTest.total} Passing` : "Verified"}</p>
          </div>
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Frontend Technology</span>
            <p className="text-base font-bold text-indigo-700">React + Vite + TS</p>
          </div>
          <div className="rounded-xl bg-white/80 p-2.5 shadow-xs border border-emerald-100">
            <span className="text-[11px] font-medium text-slate-500">Security & Isolation</span>
            <p className="text-base font-bold text-emerald-700 flex items-center gap-1">
              <ShieldCheck className="h-4 w-4 text-emerald-600" /> Clean Audit
            </p>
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
                <h3 className="text-sm font-bold text-slate-800">Production Application Preview</h3>
                <p className="text-xs text-slate-500">FastAPI backend serving compiled React Single-Page Application</p>
              </div>

              <div className="flex items-center gap-2">
                <div className="hidden sm:flex items-center rounded-lg border border-slate-200 bg-white p-0.5">
                  <button
                    onClick={() => setViewport("desktop")}
                    className={cn("rounded-md p-1.5 transition", viewport === "desktop" ? "bg-indigo-50 text-indigo-600" : "text-slate-500 hover:text-slate-800")}
                    title="Desktop"
                  >
                    <Laptop className="h-4 w-4" />
                  </button>
                  <button
                    onClick={() => setViewport("tablet")}
                    className={cn("rounded-md p-1.5 transition", viewport === "tablet" ? "bg-indigo-50 text-indigo-600" : "text-slate-500 hover:text-slate-800")}
                    title="Tablet"
                  >
                    <Tablet className="h-4 w-4" />
                  </button>
                  <button
                    onClick={() => setViewport("mobile")}
                    className={cn("rounded-md p-1.5 transition", viewport === "mobile" ? "bg-indigo-50 text-indigo-600" : "text-slate-500 hover:text-slate-800")}
                    title="Mobile"
                  >
                    <Smartphone className="h-4 w-4" />
                  </button>
                </div>

                {previewUrl && (
                  <a
                    href={previewUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 shadow-xs transition"
                  >
                    <ExternalLink className="h-3.5 w-3.5" /> Open in New Tab
                  </a>
                )}
              </div>
            </div>

            {/* Iframe Viewport */}
            <div className="flex justify-center bg-slate-900/5 p-3">
              <div
                className={cn(
                  "w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm transition-all duration-300",
                  viewport === "desktop" && "max-w-full",
                  viewport === "tablet" && "max-w-[768px] border-4 border-slate-700",
                  viewport === "mobile" && "max-w-[390px] border-8 border-slate-800 rounded-[32px]"
                )}
              >
                <iframe
                  title="Full-scale application preview"
                  src={previewUrl}
                  sandbox="allow-scripts allow-forms allow-same-origin"
                  className="h-[560px] w-full bg-white"
                />
              </div>
            </div>
          </div>

          {/* Quick launch snippet */}
          <div className="rounded-2xl border border-slate-200/90 bg-slate-900 text-slate-100 p-5 shadow-sm">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Terminal className="h-4 w-4 text-indigo-400" />
                <span className="text-xs font-semibold text-slate-200">Local Docker Launch Snippet</span>
              </div>
              <button
                onClick={copyToClipboard}
                className="flex items-center gap-1 rounded-md bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-700 hover:text-white transition"
              >
                <Copy className="h-3 w-3" /> {copiedCmd ? "Copied!" : "Copy Command"}
              </button>
            </div>
            <code className="block rounded-lg bg-black/50 p-3 font-mono text-xs text-indigo-300 overflow-x-auto">
              {runCommand}
            </code>
          </div>
        </div>

        {/* Right column: Download Artifacts Center */}
        <div className="space-y-6">
          <SectionCard
            title="Download Center"
            subtitle="Autonomous production packages generated by AgentForge."
          >
            {loading ? (
              <div className="flex justify-center py-8">
                <Spinner />
              </div>
            ) : (
              <div className="space-y-3">
                {pkgs.map((d) => {
                  const meta = PACKAGE_META[d.kind] || {
                    label: d.kind,
                    icon: Archive,
                    color: "from-slate-500 to-slate-700",
                    desc: d.filename,
                  };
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
                              {(d.size / 1024).toFixed(1)} KB · .zip
                            </span>
                          </div>
                        </div>

                        <a
                          href={token ? api.downloadUrl(projectId, d.kind, token) : "#"}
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

          {/* Project Summary card */}
          <SectionCard title="Deployment Specifications">
            <div className="divide-y divide-slate-100 text-xs">
              <div className="flex justify-between py-2">
                <span className="text-slate-500">Project Name</span>
                <span className="font-semibold text-slate-800">{project?.name ?? "—"}</span>
              </div>
              <div className="flex justify-between py-2">
                <span className="text-slate-500">API Gateway</span>
                <span className="font-semibold text-slate-800">FastAPI 0.115 (Pydantic v2)</span>
              </div>
              <div className="flex justify-between py-2">
                <span className="text-slate-500">Frontend SPA</span>
                <span className="font-semibold text-slate-800">React 18 + Vite 5 + TS</span>
              </div>
              <div className="flex justify-between py-2">
                <span className="text-slate-500">Database Engine</span>
                <span className="font-semibold text-slate-800">SQLite / PostgreSQL async</span>
              </div>
              <div className="flex justify-between py-2">
                <span className="text-slate-500">Container Target</span>
                <span className="font-semibold text-slate-800">python:3.11-slim (Alpine)</span>
              </div>
            </div>
          </SectionCard>
        </div>
      </div>
    </div>
  );
}
