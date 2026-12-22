import type {
  AgentStatus,
  ExecutionMode,
  AnalysisObj,
  Artifact,
  DebugRecord,
  DownloadPackage,
  PlanObj,
  Project,
  ProjectEvent,
  ProjectFile,
  ProjectMemoryBlock,
  PrototypeInfo,
  ReviewRecord,
  SecurityRecord,
  TestRun,
  User,
  Workflow,
} from "@/types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function apiUrl(path: string, token?: string): string {
  const sep = path.includes("?") ? "&" : "?";
  return token ? `${API_URL}${path}${sep}token=${encodeURIComponent(token)}` : `${API_URL}${path}`;
}

export class ApiError extends Error {
  code: string;
  status: number;
  requestId?: string;
  details?: unknown;

  constructor(code: string, status: number, message: string, requestId?: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.requestId = requestId;
    this.details = details;
  }
}

async function request<T>(path: string, token: string | null, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { ...headers, ...(init?.headers as Record<string, string>) },
  });
  if (res.status === 204) return undefined as T;

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && token && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
      localStorage.removeItem("agentforge_token");
      localStorage.removeItem("agentforge_user");
      window.location.href = "/login";
    }
    const error = body?.error;
    const detail = typeof body?.detail === "string" ? body.detail : undefined;
    throw new ApiError(
      error?.code ?? (res.status === 422 ? "VALIDATION_ERROR" : "ERROR"),
      res.status,
      error?.message ?? detail ?? `Request failed (${res.status})`,
      error?.request_id ?? res.headers.get("X-Request-ID") ?? undefined,
      error?.details ?? body?.detail ?? undefined,
    );
  }
  return body as T;
}

const get = <T>(path: string, token: string | null) => request<T>(path, token);
const post = <T>(path: string, token: string | null, data?: unknown) =>
  request<T>(path, token, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });
const del_ = <T>(path: string, token: string | null) => request<T>(path, token, { method: "DELETE" });

export const api = {
  register: (email: string, name: string, password: string) =>
    post<{ access_token: string; user: User }>("/api/auth/register", null, { email, name, password }),
  login: (email: string, password: string) =>
    post<{ access_token: string; user: User }>("/api/auth/login", null, { email, password }),
  me: (token: string) => get<User>("/api/auth/me", token),
  logout: (token: string) => post<{ status: string }>("/api/auth/logout", token),

  capabilities: (token: string, description: string) =>
    post<{ local: boolean; local_only: boolean; summary: string }>("/api/projects/capabilities", token, { description }),
  createProject: (token: string, name: string, description: string) =>
    post<Project>("/api/projects", token, { name, description }),
  listProjects: (token: string, limit = 200, offset = 0, search = "", group = "all", signal?: AbortSignal) =>
    request<{ items: Project[]; total: number }>(
      `/api/projects?limit=${limit}&offset=${offset}&${new URLSearchParams({ search, group })}`, token, { signal }),
  overview: (token: string) => get<{
    counts: Record<string, number>;
    projects: Pick<Project, "project_number" | "id" | "name" | "status" | "progress" | "current_stage" | "updated_at">[];
    reviews: Pick<Project, "id" | "name">[];
    activity: { project: Pick<Project, "id" | "name">; event: ProjectEvent }[];
    agents: { project: Pick<Project, "id" | "name">; agent: AgentStatus }[];
    artifacts: { project: Pick<Project, "id" | "name">; artifact: Artifact }[];
  }>("/api/workspace/overview", token),
  packages: (token: string, limit: number, offset: number) =>
    get<{ items: { project: Pick<Project, "id" | "name">; pkgs: DownloadPackage[]; unavailable: boolean }[]; total: number }>(
      `/api/workspace/downloads?limit=${limit}&offset=${offset}`, token),
  getProject: (token: string, id: number) => get<Project>(`/api/projects/${id}`, token),
  deleteProject: (token: string, id: number) => del_(`/api/projects/${id}`, token),

  submitRequirement: (token: string, id: number, description: string) =>
    post(`/api/projects/${id}/requirements`, token, { description }),
  analyze: (token: string, id: number) => post(`/api/projects/${id}/requirements/analyze`, token),
  getAnalysis: (token: string, id: number) =>
    get<{ version: number; analysis: AnalysisObj }>(`/api/projects/${id}/analysis`, token),

  startPlanning: (token: string, id: number) => post(`/api/projects/${id}/planning`, token),
  getPlan: (token: string, id: number) => get<{ version: number; plan: PlanObj }>(`/api/projects/${id}/plan`, token),

  buildPrototype: (token: string, id: number) => post(`/api/projects/${id}/prototype/generate`, token),
  getPrototype: (token: string, id: number) => get<PrototypeInfo>(`/api/projects/${id}/prototype`, token),
  submitFeedback: (token: string, id: number, feedback: string, prototypeVersion?: number) =>
    post(`/api/projects/${id}/prototype/feedback`, token, { feedback, prototype_version: prototypeVersion ?? null }),
  approve: (token: string, id: number, comment?: string, version?: number) =>
    post(`/api/projects/${id}/prototype/approve`, token, { comment: comment ?? "", prototype_version: version ?? null }),
  previewUrl: (id: number, token: string, version?: number) =>
    apiUrl(`/api/projects/${id}/prototype/preview${version ? `?version=${version}` : ""}`, token),
  applicationPreviewUrl: (id: number, token: string) =>
    apiUrl(`/api/projects/${id}/application/preview/`, token),

  startEngineering: (token: string, id: number, execution_mode: ExecutionMode = "auto") => post(`/api/projects/${id}/engineering/start`, token, { execution_mode }),
  cancel: (token: string, id: number, lease: string) => post(`/api/projects/${id}/cancel?lease_id=${encodeURIComponent(lease)}`, token),
  retry: (token: string, id: number, execution_mode?: ExecutionMode) => post(`/api/projects/${id}/retry`, token, execution_mode ? { execution_mode } : undefined),

  getWorkflow: (token: string, id: number) => get<Workflow>(`/api/projects/${id}/workflow`, token),
  getAgents: (token: string, id: number) => get<AgentStatus[]>(`/api/projects/${id}/agents`, token),
  getLogs: (token: string, id: number, limit = 300) =>
    get<ProjectEvent[]>(`/api/projects/${id}/logs?limit=${limit}`, token),
  getTests: (token: string, id: number) => get<TestRun[]>(`/api/projects/${id}/testing`, token),
  getDebugging: (token: string, id: number) => get<DebugRecord[]>(`/api/projects/${id}/debugging`, token),
  getReview: (token: string, id: number) => get<ReviewRecord[]>(`/api/projects/${id}/review`, token),
  getSecurity: (token: string, id: number) => get<SecurityRecord[]>(`/api/projects/${id}/security`, token),
  getMemory: (token: string, id: number, q = "", types?: string[], topK = 8, version?: number) => {
    const params = new URLSearchParams({ q, top_k: String(topK) });
    if (version) params.set("version", String(version));
    if (types?.length) params.set("types", types.join(","));
    return get<ProjectMemoryBlock[]>(`/api/projects/${id}/memory?${params.toString()}`, token);
  },
  getArtifacts: (token: string, id: number) => get<Artifact[]>(`/api/projects/${id}/artifacts`, token),
  getDocumentation: (token: string, id: number) => get<ProjectFile[]>(`/api/projects/${id}/documentation`, token),
  getDeployment: (token: string, id: number) => get<ProjectFile[]>(`/api/projects/${id}/deployment`, token),
  artifactDownloadUrl: (id: number, artifactId: number, token: string) =>
    apiUrl(`/api/projects/${id}/artifacts/${artifactId}/download`, token),
  getEvidence: (token: string, id: number) => get<{
    agent_history: {provider: string | null; status: string}[];
    latest_review: string | null;
    latest_security: {verdict: string; critical: number} | null;
  }>(`/api/projects/${id}/evidence`, token),
  getDownloads: (token: string, id: number) => get<DownloadPackage[]>(`/api/projects/${id}/downloads`, token),
  downloadUrl: (id: number, kind: string, token: string) =>
    apiUrl(`/api/projects/${id}/download?type=${encodeURIComponent(kind)}`, token),
  streamUrl: (id: number, token: string, after = 0) => apiUrl(`/api/projects/${id}/events/stream?after=${after}`, token),
};
