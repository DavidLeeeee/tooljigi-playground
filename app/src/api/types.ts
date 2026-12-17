// Shapes the server sends (AI-Docs/07-api.md).

export type Verdict = "allow" | "deny" | "ask" | "modify" | "abstain" | "hidden";

export interface ConsoleEvent {
  seq: number;
  ts: string;
  layer: "REQ" | "AGENT" | "JIGI" | "TOOL" | "MANUAL" | "SYS";
  kind: string;
  level: "debug" | "info" | "warn" | "error";
  message: string;
  request_id?: string;
  call_id?: string;
  person?: { id: string; name?: string; roles?: string[] };
  tool?: string;
  verdict?: string;
  reason?: string;
  gate?: string;
  duration_ms?: number;
  data?: Record<string, unknown>;
}

export interface Person {
  id: string;
  name: string;
  roles: string[];
  avatar: string;
  note: string;
  position?: number;
}

export interface TrailEntry {
  gate: string;
  verdict: string;
  reason: string;
}

export interface CheckResult {
  verdict: string;
  reason: string;
  gate: string | null;
  args: Record<string, unknown> | null;
  trail: TrailEntry[];
}

export interface RunResult {
  ran: boolean;
  verdict?: string;
  reason?: string;
  gate?: string;
  result?: unknown;
  refused_by_tool?: string;
  request_id: string;
}

export interface ToolInfo {
  name: string;
  label_ko: string;
  area: string;
  grade: "read" | "write" | "danger" | "fake";
  description: string;
  scope_note: string;
  demo_note: string;
  approval: boolean;
  cost: number;
  denied_for_everyone: boolean;
  tampered: boolean;
  schema: Record<string, { type: string; required: boolean; default: unknown }>;
}

export interface OpenedApp {
  app_id: string;
  app: string;
  title: string;
}

export interface Role {
  name: string;
  label: string;
  description: string;
  inherits: string[];
  allow: string[];
  deny: string[];
}

export interface Policy {
  roles: Role[];
  deny_all: string[];
  approval: { tools: string[]; approver_roles: string[]; timeout: number };
  budget: { session_max_calls: number; repeat_limit: number; warn_at: number; ask_at: number; costs: Record<string, number> };
  args: { fetch_domains: string[]; email_domain: string; deny_globs: string[]; apps: string[] };
  money: { auto_limit: number; approval_limit: number };
  ai_mark: boolean;
}

export interface PolicyResponse {
  policy: Policy;
  version: number;
  toml: string;
  portable_toml: string;
}

export interface PolicyVersion {
  version: number;
  note: string;
  created_at: number;
}

export interface MatrixCell {
  verdict: string;
  reason: string;
  gate: string | null;
}

export interface Matrix {
  tools: string[];
  rows: { person: Pick<Person, "id" | "name" | "roles" | "avatar">; cells: Record<string, MatrixCell> }[];
  sample_args: Record<string, Record<string, unknown>>;
}

export interface Approval {
  id: string;
  request_id: string | null;
  call_id: string | null;
  tool: string;
  args: Record<string, unknown>;
  reason: string;
  requester: { id: string | null; name?: string | null; roles: string[] };
  eligible_approvers: { id: string; name: string; roles: string[]; self: boolean; eligible: boolean }[];
  created: number;
  expires: number;
}

export interface ChatState {
  request_id: string;
  person_id: string | null;
  message: string;
  status: "running" | "waiting_approval" | "done" | "error" | "cancelled";
  answer: string | null;
  error: string | null;
  tools: { call_id: string | null; tool: string; verdict: string; reason: string; gate: string | null; ran?: string }[];
  tokens: number;
  started: number;
  ended: number | null;
}

export interface Settings {
  provider: "anthropic" | "openai" | "google";
  model: string;
  max_tool_calls: number;
  injection_defense: boolean;
  request_timeout: number;
  workspace_folder: string;
  workspace_read_only: boolean;
  keys: Record<string, { set: boolean; hint: string | null }>;
  models: Record<string, string[]>;
  keys_persistent: boolean;
}

export interface Health {
  ok: boolean;
  versions: Record<string, string | null>;
  python: string;
  platform: string;
  workspace: string;
  workspace_demo: boolean;
  workspace_read_only: boolean;
  data: string;
  stop_file: string;
  kill_switch: boolean;
  policy_version: number;
}

export interface PersonOverview {
  person: Person;
  session: string;
  visible_tools: string[];
  recent: { at: number; tool: string; verdict: string; reason: string; gate: string | null; trail: TrailEntry[] }[];
  budget: Record<string, number>;
  budget_limit: number;
}

export interface AuditRecord {
  seq: number | null;
  ts: string | null;
  event: string | null;
  tool: string | null;
  data: Record<string, unknown>;
}

export interface VerifyResult {
  ok: boolean;
  files: number;
  records: number;
  signed?: number;
  problems: string[];
  note?: string;
  changed_line?: number;
  source?: string;
}

export interface ServerState {
  kill_switch: boolean;
  policy_version: number;
}
