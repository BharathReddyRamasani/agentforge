export interface User {
  id: number;
  email: string;
  name: string;
  created_at?: string;
}

export interface Project {
  project_number?: number | null;
  id: number;
  name: string;
  description: string;
  status: string;
  current_stage: string;
  progress: number;
  approved_prototype_version: number | null;
  created_at: string;
  updated_at: string;
  owner_id: number;
}

export interface StageState {
  key: string;
  label: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled" | "skipped";
}

export type ExecutionMode = "auto" | "standard" | "advanced";

export interface Workflow {
  free_budget?: {
    kind: string; used: number; limit: number; maximum: number;
    repairs: number; repair_limit: number; repair_maximum: number;
    extensions: number; checkpoints: number;
  } | null;
  provider_wait?: { until: number; attempt: number; limit: number; provider: string; reason: string } | null;
  execution_mode?: ExecutionMode;
  harness?: {
    decisions: {assignment: string; engine: string; reason: string}[];
    tests_passed?: number;
    journeys_passed?: number;
    record_smoke?: string | null;
    packages?: Record<string, string>;
  } | null;
  status: string;
  stage: string;
  progress: number;
  current_agent: string | null;
  stages: StageState[];
  last_error: string | null;
  cancel_requested: boolean;
  active_job: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface AgentStatus {
  agent: string;
  stage: string;
  status: string;
  attempts: number;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface ProjectEvent {
  id: number;
  stage: string;
  agent: string;
  event: string;
  message: string;
  status: string;
  progress: number;
  created_at: string;
}

export interface AnalysisObj {
  project_name: string;
  purpose: string;
  project_category?: string;
  secondary_categories?: string[];
  is_hybrid?: boolean;
  hybrid_label?: string;
  target_users: string[];
  user_roles: string[];
  core_value_proposition: string;
  essential_features: { name: string; description: string }[];
  primary_user_flow: string[];
  functional_requirements: { id: string; title: string; description: string }[];
  non_functional_requirements: { id: string; title: string; description: string }[];
  constraints: string[];
  ambiguities: string[];
  missing_requirements?: string[];
  clarification_questions?: string[];
  technical_capabilities?: string[];
}

export interface PlanObj {
  requirement_delivery?: {
    requirement_id: string;
    prototype_criteria: number[];
    engineering_phase: string;
    deferred_reason?: string;
  }[];
  summary: string;
  prototype_scope: {
    goal: string;
    screens: { name: string; purpose: string; sections: string[] }[];
    interactions: string[];
    include: string[];
    out_of_scope: string[];
    acceptance_criteria?: string[];
  };
  full_application_plan: {
    phases: { name: string; description: string; tasks: string[]; depends_on?: string[]; completion_criteria?: string[] }[];
    stack: {
      language?: string;
      frontend: string;
      backend: string;
      database: string;
      ml_framework?: string;
      data_processing?: string;
      vector_store?: string;
      containerization?: string;
    };
  };
  feature_priorities: { feature: string; priority: string }[];
  revision_notes: string;
}

export interface PrototypeSpec {
  app_name: string;
  tagline: string;
  theme: { primary_color: string; accent_color: string; background_color: string };
  screens: unknown[];
  navigation: string[];
  user_flow: string[];
  features: string[];
  sample_data: Record<string, unknown>;
}

export interface PrototypeInfo {
  id: number;
  version: number;
  status: string;
  spec: PrototypeSpec;
  created_at: string;
  versions: { version: number; status: string; created_at: string }[];
  validation: { version: number; verdict: string; checks: { name: string; mandatory: boolean; status: string; detail: string }[] } | null;
}

export interface TestRun {
  run_id: string;
  iteration: number;
  total: number;
  passed: number;
  failed: number;
  status: string;
  output: string;
  created_at: string;
}

export interface Artifact {
  id: number;
  artifact_type: string;
  name: string;
  version: number;
  stage: string;
  size: number;
  created_at: string;
}

export interface DownloadPackage {
  kind: string;
  filename: string;
  size: number;
  url: string;
}

export interface ProjectMemoryBlock {
  artifact_type: string;
  source: string;
  version: number;
  score: number;
  text: string;
}

export interface DebugRecord {
  id: number;
  run_id: string;
  iteration: number;
  diagnosis: string;
  fix_applied: string;
  component: string;
  created_at: string;
}

export interface ReviewFinding {
  severity: string;
  area: string;
  finding: string;
  suggestion: string;
}

export interface ReviewRecord {
  id: number;
  iteration: number;
  requirement_compliance: string;
  architecture_consistency: string;
  implementation_completeness: string;
  code_quality: string;
  verdict: string;
  findings: ReviewFinding[];
  created_at: string;
}

export interface SecurityCheck {
  area: string;
  status: string;
  detail: string;
}

export interface SecurityRecord {
  id: number;
  iteration: number;
  verdict: string;
  critical_issues: number;
  checks: SecurityCheck[];
  created_at: string;
}

export interface ProjectFile {
  name: string;
  size: number;
  path: string;
}

export interface StreamMessage {
  event: string;
  event_type: string;
  project_id: number;
  stage: string;
  agent: string;
  message: string;
  status: string;
  progress: number;
  timestamp: string;
  payload?: Record<string, unknown>;
}
