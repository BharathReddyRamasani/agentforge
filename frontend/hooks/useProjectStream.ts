"use client";

import { useEffect } from "react";
import { api } from "@/lib/api";
import { useProject } from "@/store/project";
import type { StreamMessage } from "@/types";

const TERMINAL = new Set(["COMPLETED", "FAILED", "CANCELLED"]);

/** SSE delivers persisted workflow events; polling remains the recovery path. */
export function useProjectStream(token: string | null, projectId: number | null) {
  const refreshWorkflow = useProject((s) => s.refreshWorkflow);
  const workflow = useProject((s) => s.workflow);
  const finished = !!workflow && TERMINAL.has(workflow.status) && !workflow.active_job;

  useEffect(() => {
    if (!token || !projectId || finished) return;
    let stopped = false;
    let running = false;
    let requested = false;
    let scheduled: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      if (stopped) return;
      if (running) { requested = true; return; }
      running = true;
      try {
        do {
          requested = false;
          await refreshWorkflow(token, projectId);
        } while (requested && !stopped);
      } finally {
        running = false;
      }
    };

    // The initial page request already includes the latest events. Replay only newer rows.
    const logs = useProject.getState().logs;
    const after = logs[logs.length - 1]?.id ?? 0;
    const onVisible = () => { if (!document.hidden) void poll(); };
    document.addEventListener("visibilitychange", onVisible);
    const timer = setInterval(() => {
      const current = useProject.getState();
      if (document.hidden || current.activeProjectId !== projectId || !current.workflow) return;
      void poll();
    }, workflow?.active_job ? 4000 : 30000);

    let stream: EventSource | null = null;
    try {
      stream = new EventSource(api.streamUrl(projectId, token, after));
      stream.onmessage = (event: MessageEvent<string>) => {
        if (stopped) return;
        try {
          const message = JSON.parse(event.data) as Partial<StreamMessage>;
          if (message.event === "connected" || document.hidden) return;
          if (message.project_id !== undefined && message.project_id !== projectId) return;
        } catch {
          return;
        }
        if (!scheduled) scheduled = setTimeout(() => { scheduled = undefined; void poll(); }, 240);
      };
      // Do not close on error: browsers reconnect EventSource automatically and
      // send Last-Event-ID, which this API uses to resume its persisted event log.
      stream.onerror = () => undefined;
    } catch {
      // EventSource may be unavailable in restricted contexts; polling still works.
    }

    return () => {
      stopped = true;
      document.removeEventListener("visibilitychange", onVisible);
      clearInterval(timer);
      clearTimeout(scheduled);
      stream?.close();
    };
  }, [token, projectId, refreshWorkflow, finished, workflow?.active_job]);

  return { workflow };
}
