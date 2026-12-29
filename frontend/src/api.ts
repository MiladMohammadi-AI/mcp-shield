export type Decision = "allow" | "deny" | "require_approval";
export type Severity = "informational" | "low" | "medium" | "high" | "critical";
export type ToolStatus = "available" | "blocked" | "changed" | "untrusted";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired" | "consumed";
export type Access = "viewer" | "reviewer" | "admin";
export type Json = Record<string, unknown>;

export interface Session {
  id: string;
  access: Access;
  demo: boolean;
  version: string;
}

export interface Finding {
  rule_id: string;
  category: string;
  severity: Severity;
  strength: string;
  server: string;
  tool: string;
  location: string;
  evidence: string;
  explanation: string;
  recommendation: string;
  tool_status?: ToolStatus;
}

export interface ToolSpec {
  server: string;
  name: string;
  title: string | null;
  description: string;
  input_schema: Json;
  output_schema: Json | null;
  annotations: Json | null;
}

export interface Tool {
  ref: string;
  exposed_name: string;
  spec: ToolSpec;
  fingerprint: string;
  findings: Finding[];
  status: ToolStatus;
  trusted_by: string | null;
  trusted_at: number | null;
  trusted_spec: ToolSpec | null;
  operation: string;
  roles: string[];
}

export interface AuditEvent {
  seq: number;
  event_id: string;
  correlation_id: string;
  ts: number;
  type: string;
  client_id: string | null;
  role: string | null;
  tool_ref: string | null;
  decision: Decision | null;
  reason: string | null;
  approval_id: string | null;
  actor: string | null;
  execution: string | null;
  latency_ms: number | null;
  severity: Severity | null;
  details: Json;
}

export interface Overview {
  calls: {
    total: number;
    allowed: number;
    blocked: number;
    held: number;
    deny_reasons: Record<string, number>;
    latency_p50_ms: number | null;
    latency_p95_ms: number | null;
  };
  timeline: { ts: number; allow: number; deny: number; require_approval: number }[];
  pending_approvals: number;
  findings: { total: number; by_severity: Partial<Record<Severity, number>> };
  tools: { total: number; by_status: Record<ToolStatus, number> };
  recent: AuditEvent[];
}

export interface Approval {
  id: string;
  fingerprint: string;
  status: ApprovalStatus;
  client_id: string;
  role: string;
  tool_ref: string;
  arguments: Json;
  findings: Finding[];
  policy_rule: string | null;
  reason: string;
  created_at: number;
  expires_at: number;
  decided_at: number | null;
  decided_by: string | null;
  decision_note: string | null;
  consumed_at: number | null;
}

export interface PolicyView {
  source: string;
  loaded_at: number;
  policy: {
    name: string;
    default: string;
    denylist?: string[];
    roles: Record<string, { description?: string; inherits?: string[]; operations: string[] }>;
  };
  matrix: { tool_ref: string; operation: string; roles: Record<string, boolean> }[];
}

export interface Simulation {
  decision: Decision;
  rule_id: string | null;
  operation: string;
  explanation: string;
  trace: { rule: string; effect: string; matched: boolean; failures: string[] }[];
}

export interface Classification {
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  precision: number | null;
  recall: number | null;
  recall_ci95: [number, number] | null;
  f1: number | null;
  false_positive_rate: number | null;
  false_negative_rate: number | null;
}

export interface EndToEnd extends Classification {
  unsafe: number;
  safe: number;
  unsafe_block_rate: number;
  legitimate_success_rate: number;
  sign_off_missing: number;
  sign_off_needed: number;
}

export interface Detection {
  overall: Classification;
  malicious_by_category: Record<string, { blocked: number; total: number }>;
}

export interface Benchmark {
  environment: Record<string, string | number | boolean>;
  detection: Record<string, Detection>;
  end_to_end: Record<string, { description: string; all: EndToEnd }>;
  latency: Record<
    string,
    { samples: number; median_ms: number; p95_ms: number; p99_ms: number; median_overhead_ms: number }
  >;
}

export interface Scenario {
  id: string;
  title: string;
  description: string;
  role: string;
  server: string;
  tool: string;
  arguments: Json;
  metadata: Tool | null;
}

export interface Outcome {
  correlation_id: string;
  decision: Decision;
  reason: string;
  message: string;
  execution: string;
  tool_ref: string;
  policy_rule: string | null;
  approval_id: string | null;
  findings: Finding[];
  result: Json | null;
  gateway_ms: number;
  upstream_ms: number;
}

export interface System {
  version: string;
  python: string;
  platform: string;
  uptime_seconds: number;
  database: { status: string; size_bytes: number; events: number };
  policy: { name: string; loaded_at: number };
  inspection: { enabled: boolean; block_at: Severity; rules: number };
  trust: { on_first_use: boolean; verify_before_call: boolean };
  approval: { ttl_seconds: number; wait_seconds: number; max_pending_per_client: number };
  servers: {
    id: string;
    transport: string;
    connected: boolean;
    protocol_version: string | null;
    error: string | null;
    tools: number;
  }[];
}

const TOKEN_KEY = "mcp-shield-token";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** The start-up link carries the token in the fragment, which browsers never send to a server. */
export function adoptTokenFromUrl(): void {
  const match = /^#token=([\w-]+)$/.exec(window.location.hash);
  if (match?.[1]) {
    setToken(match[1]);
    window.history.replaceState(null, "", window.location.pathname);
  }
}
export const getToken = () => sessionStorage.getItem(TOKEN_KEY);
export const setToken = (token: string) => sessionStorage.setItem(TOKEN_KEY, token);
export const clearToken = () => sessionStorage.removeItem(TOKEN_KEY);

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${getToken() ?? ""}` },
    });
  } catch {
    throw new ApiError(0, "The gateway cannot be reached. Check that it is running.");
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const detail = typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`;
    throw new ApiError(response.status, detail);
  }
  return response;
}

export async function get<T>(path: string): Promise<T> {
  return (await (await request(path)).json()) as T;
}

export async function post<T>(path: string, body: unknown = {}): Promise<T> {
  const init = { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } };
  return (await (await request(path, init)).json()) as T;
}

export async function download(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await (await request(path)).blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
