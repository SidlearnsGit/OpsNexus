export type Role = "admin" | "operator" | "viewer";
export type Environment = "development" | "staging" | "production";
export type DeploymentStatus = "healthy" | "degraded" | "deploying" | "failed" | "unknown";
export type HealthStatus = "healthy" | "degraded" | "down" | "unknown";
export type ReleaseStatus = "pending" | "rolling_out" | "deployed" | "failed" | "rolled_back";
export type RollbackStatus = "pending_approval" | "approved" | "rejected" | "executed";
export type ExecutionStatus =
  | "not_started"
  | "unconfigured"
  | "dispatched"
  | "running"
  | "succeeded"
  | "failed"
  | "manual_required";
export type IncidentSeverity = "critical" | "high" | "medium" | "low";
export type IncidentStatus = "open" | "investigating" | "mitigated" | "resolved";
export type AuditResult = "success" | "failure" | "denied";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface AuthStatus {
  setup_required: boolean;
  authenticated: boolean;
  user: User | null;
}

export interface Application {
  id: number;
  name: string;
  description: string;
  environment: Environment;
  namespace: string;
  current_version: string;
  image_ref: string;
  repo_url: string;
  health_url: string;
  deployment_status: DeploymentStatus;
  health_status: HealthStatus;
  owner_team: string;
  created_at: string;
  updated_at: string;
}

export interface Release {
  id: number;
  application_id: number;
  application_name: string;
  version: string;
  image_ref: string;
  image_digest?: string;
  deployment_revision?: string;
  environment: Environment;
  commit_sha: string;
  status: ReleaseStatus;
  notes: string;
  created_by: number | null;
  created_by_name: string | null;
  approved_by?: number | null;
  approved_by_name?: string | null;
  created_at: string;
}

export interface RollbackRequest {
  id: number;
  application_id: number;
  application_name: string;
  target_release_id: number;
  target_version: string;
  target_image_ref: string;
  target_image_digest?: string;
  reason: string;
  status: RollbackStatus;
  execution_status?: ExecutionStatus;
  external_run_url?: string;
  execution_error?: string;
  execution_note?: string;
  idempotency_key?: string;
  executed_at?: string | null;
  requested_by: number | null;
  requested_by_name: string | null;
  approved_by: number | null;
  approved_by_name: string | null;
  decision_note: string;
  created_at: string;
  decided_at: string | null;
}

export interface IncidentNote {
  id: number;
  incident_id: number;
  body: string;
  author_id: number | null;
  author_name: string | null;
  created_at: string;
}

export interface Incident {
  id: number;
  title: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  application_id: number | null;
  application_name: string | null;
  summary: string;
  resolution: string;
  created_by: number | null;
  created_by_name: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  notes: IncidentNote[];
}

export interface DashboardSummary {
  applications_total: number;
  applications_healthy: number;
  applications_degraded: number;
  applications_failed: number;
  open_incidents_total: number;
  open_incidents_by_severity: Record<string, number>;
  pending_rollbacks: number;
  recent_incidents: Incident[];
  recent_releases: Release[];
  applications: Application[];
  kubernetes_connected: boolean;
  kubernetes_mode: string;
  kubernetes_state?: string;
}

export interface K8sStatus {
  connected: boolean;
  mode: string;
  state?: string;
  default_namespace: string;
  server_version: string | null;
  message: string;
}

export interface K8sDeployment {
  name: string;
  namespace: string;
  replicas: number;
  ready_replicas: number;
  available_replicas: number;
  updated_replicas: number;
  images: string[];
  created_at: string;
}

export interface K8sPod {
  name: string;
  namespace: string;
  phase: string;
  ready: string;
  restarts: number;
  node_name: string | null;
  containers: string[];
  started_at: string | null;
}

export interface K8sService {
  name: string;
  namespace: string;
  type: string;
  cluster_ip: string;
  ports: Array<{ name: string | null; port: number; target_port: string | number; protocol: string }>;
}

export interface K8sPodMetric {
  pod: string;
  timestamp: string;
  containers: Array<{ name: string; cpu: string; memory: string }>;
}

export interface AuditLog {
  id: number;
  actor_id: number | null;
  actor_email: string;
  action: string;
  resource_type: string;
  resource_id: string;
  result: AuditResult;
  request_id: string;
  ip_address: string;
  details: Record<string, unknown> | string;
  created_at: string;
}

export interface PipelineRun {
  id: number;
  name: string;
  head_branch: string;
  head_sha: string;
  status: string;
  conclusion: string | null;
  event: string;
  html_url: string;
  created_at: string;
  updated_at: string;
  duration_seconds: number | null;
}

export interface PipelinesResponse {
  source: "github_live" | "unavailable";
  configured: boolean;
  repo: string;
  page?: number;
  per_page?: number;
  total_count: number;
  message: string;
  items: PipelineRun[];
}

export interface LatencyBucket {
  label: string;
  count: number;
  cumulative: number;
}

export interface EndpointMetric {
  method: string;
  path: string;
  count: number;
  errors_5xx: number;
}

export interface BuiltinAlertRule {
  name: string;
  severity: string;
  status: "firing" | "ok";
  value: string;
  threshold: string;
  description: string;
  runbook: string;
}

export interface ExternalAlertItem {
  name: string;
  severity: string;
  state: string;
  summary: string;
  active_at?: string;
  starts_at?: string;
}

export interface ObservabilitySummary {
  source: "builtin_registry";
  metrics: {
    requests_total: number;
    errors_5xx_total: number;
    error_rate_pct: number;
    latency_p50_ms: number;
    latency_p95_ms: number;
    latency_p99_ms: number;
    latency_buckets: LatencyBucket[];
    top_endpoints: EndpointMetric[];
    applications_by_status: Record<string, number>;
    open_incidents_by_severity: Record<string, number>;
    pending_rollbacks: number;
    database_ready: boolean;
    database_schema_version: number;
    kubernetes_connected: boolean;
    process_memory_mb: number | null;
    process_cpu_seconds: number | null;
  };
  alerts: {
    source: "builtin_evaluator";
    firing_count: number;
    rules: BuiltinAlertRule[];
  };
  integrations: {
    prometheus: {
      configured: boolean;
      status: "connected" | "unreachable" | "unconfigured";
      url: string;
      message: string;
      alerts: ExternalAlertItem[];
    };
    alertmanager: {
      configured: boolean;
      status: "connected" | "unreachable" | "unconfigured";
      url: string;
      message: string;
      alerts: ExternalAlertItem[];
    };
    grafana: {
      configured: boolean;
      status: "connected" | "unreachable" | "unconfigured";
      url: string;
      dashboard_url: string;
      message: string;
    };
  };
}
