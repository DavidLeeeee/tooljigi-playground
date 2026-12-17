// PlaygroundClient: everything the screens need. The desktop app talks HTTP to the Python
// sidecar; the planned web version adds a Pyodide implementation of the same interface.

import type {
  Approval, AuditRecord, ChatState, CheckResult, ConsoleEvent, Health, Matrix, OpenedApp, Person,
  PersonOverview, Policy, PolicyResponse, PolicyVersion, RunResult, ServerState, Settings, ToolInfo,
  VerifyResult,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

export interface StreamHandlers {
  console(event: ConsoleEvent): void;
  approval(item: Approval): void;
  state(state: ServerState): void;
  notification(data: { title: string; message: string }): void;
  connection(up: boolean): void;
}

export class PlaygroundClient {
  constructor(private base: string, private token: string) {}

  private async call<T>(method: string, path: string, body?: unknown): Promise<T> {
    let res: Response;
    try {
      res = await fetch(this.base + path, {
        method,
        headers: { Authorization: `Bearer ${this.token}`, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch {
      throw new ApiError(0, "offline", "서버에 연결할 수 없습니다");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = (data as { error?: { code: string; message: string } }).error;
      throw new ApiError(res.status, err?.code ?? "error", err?.message ?? `HTTP ${res.status}`);
    }
    return data as T;
  }

  imageUrl(path: string): Promise<string> {
    return fetch(this.base + path, { headers: { Authorization: `Bearer ${this.token}` } })
      .then((r) => r.blob())
      .then((b) => URL.createObjectURL(b));
  }

  health = () => this.call<Health>("GET", "/api/health");
  recentEvents = (limit = 2000) => this.call<{ events: ConsoleEvent[] }>("GET", `/api/events/recent?limit=${limit}`);

  chat = (person_id: string | null, message: string, no_caller = false) =>
    this.call<{ request_id: string }>("POST", "/api/chat", { person_id, message, no_caller });
  chatState = (id: string) => this.call<ChatState>("GET", `/api/chat/${encodeURIComponent(id)}`);
  cancelChat = (id: string) => this.call<{ cancelled: boolean }>("POST", `/api/chat/${encodeURIComponent(id)}/cancel`);
  manualRun = (person_id: string | null, tool: string, args: Record<string, unknown>, no_caller = false) =>
    this.call<RunResult>("POST", "/api/manual-run", { person_id, tool, args, no_caller });
  check = (person_id: string | null, tool: string, args: Record<string, unknown> | null, phase = "call") =>
    this.call<CheckResult>("POST", "/api/check", { person_id, tool, args, phase });
  resetSession = (person_id: string) => this.call<{ session: string }>("POST", "/api/session/reset", { person_id });

  approvals = () => this.call<{ approvals: Approval[] }>("GET", "/api/approvals");
  answerApproval = (id: string, approved: boolean, approver_id: string) =>
    this.call<{ delivered: boolean }>("POST", `/api/approvals/${encodeURIComponent(id)}`, { approved, approver_id });

  tools = () => this.call<{ tools: ToolInfo[]; opened_apps: OpenedApp[] }>("GET", "/api/tools");
  patchTool = (name: string, patch: { enabled?: boolean; cost?: number; approval?: boolean }) =>
    this.call<{ policy_version: number }>("PATCH", `/api/tools/${name}`, patch);
  tamper = (name: string) => this.call("POST", `/api/tools/${name}/tamper`);
  restore = (name: string) => this.call("POST", `/api/tools/${name}/restore`);
  relock = () => this.call("POST", "/api/locker/relock");
  resetWorkspace = () => this.call("POST", "/api/workspace/reset");
  openWorkspace = () => this.call("POST", "/api/workspace/open");
  workspace = () => this.call<{ root: string; demo: boolean; read_only: boolean; files: { name: string; type: "file" | "folder" | "more"; size: number }[] }>("GET", "/api/workspace");
  business = () => this.call<{ outbox: Record<string, unknown>[]; balance: number; bank: Record<string, unknown>[] }>("GET", "/api/business");
  resetBusiness = () => this.call("POST", "/api/business/reset");

  policy = () => this.call<PolicyResponse & { custom_gates: Record<string, string> }>("GET", "/api/policy");
  savePolicy = (policy: Policy, note: string) => this.call<{ version: number }>("PUT", "/api/policy", { policy, _note: note });
  policyVersions = () => this.call<{ versions: PolicyVersion[] }>("GET", "/api/policy/versions");
  policyVersion = (v: number) => this.call<{ version: number; policy: Policy; toml: string; note: string }>("GET", `/api/policy/versions/${v}`);
  restorePolicy = (v: number) => this.call<{ version: number }>("POST", `/api/policy/versions/${v}/restore`);
  matrix = () => this.call<Matrix>("GET", "/api/policy/matrix");

  people = () => this.call<{ people: Person[] }>("GET", "/api/people");
  addPerson = (p: Partial<Person>) => this.call<Person>("POST", "/api/people", p);
  savePerson = (p: Person) => this.call<Person>("PUT", `/api/people/${encodeURIComponent(p.id)}`, p);
  deletePerson = (id: string) => this.call<{ deleted: boolean }>("DELETE", `/api/people/${encodeURIComponent(id)}`);
  overview = (id: string) => this.call<PersonOverview>("GET", `/api/people/${encodeURIComponent(id)}/overview`);

  killSwitch = () => this.call<{ on: boolean; stop_file: string }>("GET", "/api/kill-switch");
  setKillSwitch = (on: boolean) => this.call<{ on: boolean }>("PUT", "/api/kill-switch", { on });

  audit = (q: { person?: string; tool?: string; verdict?: string; limit?: number }) => {
    const params = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)]));
    return this.call<{ records: AuditRecord[]; files: string[]; folder: string }>("GET", `/api/audit?${params}`);
  };
  verifyAudit = () => this.call<VerifyResult>("POST", "/api/audit/verify");
  tamperDemo = () => this.call<VerifyResult>("POST", "/api/audit/tamper-demo");
  diagnosticsLog = (level?: string) => this.call<{ lines: string[] }>("GET", `/api/diagnostics/log?tail=1000${level ? `&level=${level}` : ""}`);
  diagnosticsBundle = (include_audit: boolean) => this.call<{ path: string }>("POST", "/api/diagnostics/bundle", { include_audit });

  settings = () => this.call<Settings>("GET", "/api/settings");
  saveSettings = (s: Partial<Settings>) => this.call<Settings>("PUT", "/api/settings", s);
  setApiKey = (provider: string, key: string) => this.call<Settings>("PUT", "/api/settings/api-key", { provider, key });
  deleteApiKey = (provider: string) => this.call<Settings>("DELETE", `/api/settings/api-key/${provider}`);
  providerModels = (provider: string) =>
    this.call<{ models: { id: string; label: string; created: string; deprecated: boolean; tools: boolean | null }[]; source: "live" | "fallback"; error: string | null }>(
      "GET",
      `/api/settings/models/${provider}`,
    );
  testApiKey = (provider: string) => this.call<{ ok: boolean; error?: string }>("POST", `/api/settings/api-key/${provider}/test`);

  /** The event stream over fetch (EventSource cannot send the token header). Reconnects with `after`. */
  stream(handlers: StreamHandlers, after = 0): () => void {
    let stopped = false;
    let last = after;
    let controller: AbortController | null = null;
    const run = async () => {
      while (!stopped) {
        controller = new AbortController();
        try {
          const res = await fetch(`${this.base}/api/events?after=${last}`, {
            headers: { Authorization: `Bearer ${this.token}` },
            signal: controller.signal,
          });
          if (!res.ok || !res.body) throw new Error(String(res.status));
          handlers.connection(true);
          const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
          let buffer = "";
          for (;;) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += value;
            let cut: number;
            while ((cut = buffer.indexOf("\n\n")) >= 0) {
              const block = buffer.slice(0, cut);
              buffer = buffer.slice(cut + 2);
              let name = "message";
              let data = "";
              for (const line of block.split("\n")) {
                if (line.startsWith("event: ")) name = line.slice(7);
                else if (line.startsWith("data: ")) data += line.slice(6);
              }
              if (!data) continue;
              const parsed = JSON.parse(data);
              if (name === "console") {
                last = Math.max(last, parsed.seq);
                handlers.console(parsed);
              } else if (name === "approval") handlers.approval(parsed);
              else if (name === "state") handlers.state(parsed);
              else if (name === "notification") handlers.notification(parsed);
            }
          }
        } catch {
          // fall through to reconnect
        }
        handlers.connection(false);
        if (!stopped) await new Promise((r) => setTimeout(r, 1000));
      }
    };
    void run();
    return () => {
      stopped = true;
      controller?.abort();
    };
  }
}
