"use client";

import { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { Topbar } from "@/components/shell";
import { getToken } from "@/lib/auth";
import { api } from "@/lib/api";
import { EmptyState, Spinner } from "@/components/common";
const PAGE_SIZE = 20;

export default function DownloadsPage() {
  const [rows, setRows] = useState<Awaited<ReturnType<typeof api.packages>>["items"]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);

  useEffect(() => {
    const token = getToken();
    let live = true;
    setLoading(true);
    setError("");
    if (!token) {
      setError("Sign in to load your backend package records.");
      setLoading(false);
      return () => { live = false; };
    }
    void (async () => {
      try {
        const result = await api.packages(token, PAGE_SIZE, page * PAGE_SIZE);
        if (!live) return;
        setTotal(result.total);
        setRows(result.items);
        setPage(Math.min(page, Math.max(0, Math.ceil(result.total / PAGE_SIZE) - 1)));
        if (result.items.some(row => row.unavailable)) setError("Some packages could not be read.");
      } catch (reason) {
        if (live) setError(reason instanceof Error ? reason.message : "Could not load download packages.");
      } finally {
        if (live) setLoading(false);
      }
    })();
    return () => { live = false; };
  }, [reload, page]);

  const token = typeof window !== "undefined" ? getToken() : null;

  return (
    <div>
      <Topbar eyebrow="Application packages" title="Downloads" subtitle="Download application packages from your completed projects." />
      {error && <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-300/15 bg-rose-400/[.08] px-4 py-3 text-sm text-rose-100"><span>{error}</span><button type="button" onClick={() => setReload((value) => value + 1)} className="inline-flex items-center gap-2 rounded-lg border border-rose-200/15 px-3 py-1.5 text-xs font-semibold"><RefreshCw className="size-3.5" /> Retry</button></div>}
      {total > PAGE_SIZE && <nav aria-label="Downloads pages" className="mb-4 flex justify-between text-sm">
        <button disabled={!page || loading} className="disabled:opacity-40" onClick={() => setPage(page - 1)}>← Previous</button>
        <span>{page + 1} / {Math.ceil(total / PAGE_SIZE)}</span>
        <button disabled={(page + 1) * PAGE_SIZE >= total || loading} className="disabled:opacity-40" onClick={() => setPage(page + 1)}>Next →</button>
      </nav>}
      {loading ? (
        <div role="status" className="flex justify-center py-12"><Spinner className="text-violet-300" /></div>
      ) : rows.length === 0 ? (
        <EmptyState title="No downloads yet" hint="Complete a project to download its packages." />
      ) : (
        <div className="space-y-4">
          {rows.map(({ project, pkgs, unavailable }) => (
            <div key={project.id} className="ws-package rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <p className="font-bold text-slate-900">{project.name}</p>
              <div className="mt-3 divide-y divide-slate-100">
                {!pkgs.length && <p className="py-2 text-sm text-slate-400">{unavailable ? "Package storage is temporarily unavailable." : "No published packages found for this project."}</p>}
                {pkgs.map((d) => (
                  <div key={d.kind} className="flex items-center justify-between gap-3 py-2">
                    <div>
                      <p className="text-sm font-medium capitalize text-slate-800">{d.kind}</p>
                      <p className="text-xs text-slate-400">{d.filename} · {(d.size / 1024).toFixed(1)} KB</p>
                    </div>
                    <a
                      href={api.downloadUrl(project.id, d.kind, token!)}
                      className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                    >
                      <Download className="h-3.5 w-3.5" /> Download ZIP
                    </a>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
