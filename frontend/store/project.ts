"use client";

import { create } from "zustand";
import { ApiError, api } from "@/lib/api";
import type { AgentStatus, Project, ProjectEvent, PrototypeInfo, TestRun, Workflow } from "@/types";

function hasPrototype(workflow: Workflow, project: Project) {
  return project.approved_prototype_version != null ||
    workflow.stages.some(stage => stage.key === "prototype" && stage.status === "completed") ||
    ["AWAITING_REVIEW", "CHANGES_REQUESTED", "PROTOTYPE_REBUILDING"].includes(workflow.status);
}

interface ProjectState {
  activeProjectId: number | null;
  project: Project | null;
  workflow: Workflow | null;
  agents: AgentStatus[];
  logs: ProjectEvent[];
  tests: TestRun[];
  prototype: PrototypeInfo | null;
  loading: boolean;
  stale: boolean;
  error: string | null;
  beginProjectLoad: (id: number) => void;
  setProject: (p: Project | null) => void;
  refresh: (token: string, id: number) => Promise<void>;
  refreshWorkflow: (token: string, id: number) => Promise<void>;
}

const TERMINAL = new Set(["COMPLETED", "FAILED", "CANCELLED"]);
let refreshSequence = 0;
let workflowSequence = 0;

export const useProject = create<ProjectState>((set, get) => ({
  activeProjectId: null,
  project: null,
  workflow: null,
  agents: [],
  logs: [],
  tests: [],
  prototype: null,
  loading: true,
  stale: false, error: null,
  beginProjectLoad: (id) => {
    ++refreshSequence;
    ++workflowSequence;
    set({
      activeProjectId: id,
      project: null,
      workflow: null,
      agents: [],
      logs: [],
      tests: [],
      prototype: null,
      loading: true,
      stale: false, error: null,
    });
  },
  setProject: (p) => set({ project: p }),
  refresh: async (token, id) => {
    ++workflowSequence;
    const requestId = ++refreshSequence;
    if (get().activeProjectId !== id) {
      set({ activeProjectId: id, loading: true, stale: false, error: null });
    }
    try {
      const [project, workflow, agents, logs, tests] = await Promise.all([
        api.getProject(token, id),
        api.getWorkflow(token, id),
        api.getAgents(token, id),
        api.getLogs(token, id),
        api.getTests(token, id),
      ]);
      let prototype: PrototypeInfo | null = null;
      try {
        if (hasPrototype(workflow, project)) prototype = await api.getPrototype(token, id);
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) throw error;
      }
      if (requestId !== refreshSequence || get().activeProjectId !== id) return;
      set({ project, workflow, agents, logs, tests, prototype, loading: false, stale: false, error: null });
    } catch (e) {
      if (requestId !== refreshSequence || get().activeProjectId !== id) return;
      set({ loading: false, error: e instanceof Error ? e.message : "Failed to load project" });
    }
  },
  refreshWorkflow: async (token, id) => {
    if (get().activeProjectId !== id || get().loading) return;
    const requestId = ++workflowSequence;
    try {
      const [project, workflow, agents, logs] = await Promise.all([
        api.getProject(token, id),
        api.getWorkflow(token, id),
        api.getAgents(token, id),
        api.getLogs(token, id),
      ]);
      if (requestId !== workflowSequence || (get().activeProjectId !== null && get().activeProjectId !== id)) return;
      set({ activeProjectId: id, project, workflow, agents, logs, stale: false, error: null });
      if (hasPrototype(workflow, project) && (workflow.status === "AWAITING_REVIEW" || !get().prototype || TERMINAL.has(workflow.status))) {
        try {
          const prototype = await api.getPrototype(token, id);
          if (requestId === workflowSequence && get().activeProjectId === id) set({ prototype });
        } catch (error) {
          if (!(error instanceof ApiError && error.status === 404)) throw error;
        }
      }
      if (TERMINAL.has(workflow.status)) {
        const tests = await api.getTests(token, id);
        if (requestId === workflowSequence && get().activeProjectId === id) set({ tests });
      }
    } catch {
      if (requestId === workflowSequence && get().activeProjectId === id) set({ stale: true });
    }
  },
}));
