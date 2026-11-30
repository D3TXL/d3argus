// Client for the local API. Every request carries this session's token in a header; the token
// arrives once in the URL fragment and is moved to sessionStorage (see bootstrapToken).

const TOKEN_KEY = "d3argus.token";

export function bootstrapToken(): string | null {
  const match = /[#&]token=([A-Za-z0-9_-]+)/.exec(window.location.hash);
  if (match?.[1]) {
    sessionStorage.setItem(TOKEN_KEY, match[1]);
    history.replaceState(null, "", window.location.pathname + window.location.search);
  }
  return sessionStorage.getItem(TOKEN_KEY);
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function headers(body: unknown): HeadersInit {
  const token = sessionStorage.getItem(TOKEN_KEY) ?? "";
  return {
    Authorization: `Bearer ${token}`,
    ...(body === undefined ? {} : { "Content-Type": "application/json" }),
  };
}

async function failure(response: Response): Promise<ApiError> {
  let detail = response.statusText || `HTTP ${response.status}`;
  try {
    const data: unknown = await response.json();
    if (data && typeof data === "object" && "detail" in data) {
      const value = (data as { detail: unknown }).detail;
      detail = typeof value === "string" ? value : "The request was not valid.";
    }
  } catch {
    // keep the status text
  }
  return new ApiError(response.status, detail);
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: headers(body),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

export interface StreamEvent {
  event: string;
  data: Record<string, unknown>;
}

/** Server-Sent Events over fetch, so the token can travel in a header (EventSource cannot). */
export async function* stream(
  method: string,
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const response = await fetch(path, {
    method,
    headers: headers(body),
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  if (!response.ok) throw await failure(response);
  if (!response.body) return;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let event = "message";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let index = buffer.indexOf("\n");
    while (index >= 0) {
      const line = buffer.slice(0, index).replace(/\r$/, "");
      buffer = buffer.slice(index + 1);
      if (line.startsWith("event: ")) {
        event = line.slice(7);
      } else if (line.startsWith("data: ")) {
        yield { event, data: JSON.parse(line.slice(6)) as Record<string, unknown> };
      } else if (line === "") {
        event = "message";
      }
      index = buffer.indexOf("\n");
    }
  }
}

// --- types mirroring report/v1, context/v1 and the dashboard endpoints ---------------------------

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Status = "confirmed" | "probable" | "needs_review" | "rejected" | "not_applicable";
export type Verdict = "blocked" | "insufficient_coverage" | "review_required" | "conditional_pass";

export interface Location {
  path: string;
  start_line: number;
  end_line: number;
  symbol?: string | null;
}

export type Evidence =
  | { kind: "code_span"; path: string; start_line: number; end_line: number; quote: string }
  | { kind: "scanner_result"; tool: string; tool_version: string; rule_id: string }
  | {
      kind: "dependency";
      ecosystem: string;
      package: string;
      version: string;
      manifest_path: string;
      advisory_id: string;
      advisory_source: string;
    }
  | { kind: "config"; path: string; key_path: string }
  | { kind: "absence"; control: string; searched: string[] };

export interface Finding {
  finding_id: string;
  fingerprint: string;
  title: string;
  description: string;
  category: string;
  kind: string;
  cwe: string[];
  owasp: string[];
  cve: string[];
  severity: Severity;
  confidence: string;
  verification_status: Status;
  lifecycle_status: string;
  risk_acceptance?: {
    reason: string;
    accepted_by: string;
    scope: string;
    expires_at?: string | null;
  } | null;
  requires_dynamic_validation: boolean;
  locations: Location[];
  evidence: Evidence[];
  impact?: string | null;
  remediation?: {
    beginner: string;
    professional: string;
    acceptance_criteria: string[];
    effort?: string | null;
  } | null;
  sources: { type: string; tool?: string; rule?: string; version?: string }[];
}

export interface SourceRef {
  path: string;
  line: number;
  symbol?: string | null;
}

export interface Route {
  framework: string;
  method: string;
  path: string;
  handler: SourceRef;
  guards: { kind: string; name: string; ref: SourceRef; inferred: boolean }[];
  data_access: {
    kind: string;
    operation: string;
    model?: string | null;
    ref: SourceRef;
    filters: string[];
  }[];
  tags: string[];
  signature_check?: SourceRef | null;
  ownership_check?: SourceRef | null;
}

export interface ToolRun {
  name: string;
  required: boolean;
  status: string;
  version?: string | null;
  findings: number;
  detail?: string | null;
  duration_ms: number;
}

export interface Report {
  scan_id: string;
  started_at: string;
  finished_at: string;
  root: string;
  state: string;
  revision: { vcs: string; commit?: string | null; ref?: string | null; dirty?: boolean | null };
  manifest: { files: number; bytes: number };
  inventory: { languages: Record<string, number> };
  tools: ToolRun[];
  history_note: string;
  coverage_gaps: string[];
  gate: { verdict: Verdict; reasons: string[] };
  changes: { previous_scan?: string | null; new: number; recurring: number; resolved: number };
  context?: {
    frameworks: { name: string; evidence: string }[];
    routes: Route[];
    files_parsed: number;
    parse_errors: string[];
  } | null;
  findings: Finding[];
  limitations: string[];
}

export interface ScanSummary {
  id: string;
  created_at: string;
  finished_at: string | null;
  root: string;
  name: string;
  state: string;
  verdict: Verdict | null;
  findings: number;
}

export type ProviderName = "anthropic" | "openai" | "ollama" | "lmstudio";

export interface ModelEntry {
  provider: ProviderName;
  id: string;
  name: string;
  size_bytes?: number | null;
  details?: string | null;
  loaded?: boolean | null;
}

export interface KeyState {
  configured: boolean;
  source: "keychain" | "environment" | null;
  hint: string | null;
}

export interface ModelsOverview {
  keychain: string | null;
  ollama: { running: boolean; version: string | null; models: ModelEntry[] };
  lmstudio: { installed: boolean; running: boolean; models: ModelEntry[] };
  providers: { anthropic: KeyState; openai: KeyState };
}

export interface Preview {
  destination: string;
  leaves_machine: boolean;
  bytes: number;
  redactions: number;
  redaction_kinds: string[];
  findings_included: number;
  findings_total: number;
  context_sha256: string;
  context: string;
}

export interface Transfer {
  at: string;
  provider: string;
  model: string;
  destination: string;
  purpose: string;
  scan_id: string | null;
  bytes_sent: number;
  redactions: number;
  input_tokens: number | null;
  output_tokens: number | null;
  outcome: string;
}

export interface Doctor {
  python: string;
  platform: string;
  git: string | null;
  tools: { name: string; executables: string[]; installed: boolean; version: string | null }[];
}

export type Focus = "security" | "code" | "reasoning" | "general";

export interface CatalogModel {
  ref: string;
  name: string;
  publisher: string;
  focus: Focus[];
  params: string;
  size_gb: number;
  memory_gb: number;
  license: string;
  summary: string;
  source: string;
  context: string | null;
  installed: boolean;
  fits: boolean | null;
}

export interface ModelCatalog {
  memory_gb: number | null;
  ollama: boolean;
  models: CatalogModel[];
}

export interface CatalogTool {
  name: string;
  category: string;
  summary: string;
  license: string;
  homepage: string;
  install: string;
  executables: string[];
  integrated: boolean;
  note: string | null;
  installed: boolean;
  version: string | null;
}
