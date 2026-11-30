// The live view of an audit. Every agent card, radar blip, counter and console line comes from an
// event the engine emitted (see engine/audit.py, Progress); nothing here is simulated. Animation is
// used only to show that work is in progress and to reveal real lines as they arrive.

import {
  ArrowRight,
  Braces,
  CheckCircle2,
  CircleDashed,
  Container,
  FolderInput,
  Gavel,
  History,
  KeyRound,
  MessagesSquare,
  Minus,
  Network,
  Package,
  Radar as RadarIcon,
  ScanSearch,
  ShieldCheck,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Severity, Verdict } from "../api";
import { navigate, useAudit, useLive, type LiveEvent } from "../state";
import { Button, SEVERITY_HEX, VERDICT, cx } from "./ui";

export interface AgentInfo {
  name: string;
  role: string;
  icon: LucideIcon;
}

export const AGENTS: Record<string, AgentInfo> = {
  snapshot: { name: "Collector", role: "read-only snapshot", icon: FolderInput },
  inventory: { name: "Recon", role: "languages · manifests", icon: ScanSearch },
  context: { name: "Cartographer", role: "routes · guards · data", icon: Network },
  history: { name: "Archivist", role: "git history, sanitized", icon: History },
  gitleaks: { name: "Secrets", role: "gitleaks", icon: KeyRound },
  "osv-scanner": { name: "Supply chain", role: "osv-scanner", icon: Package },
  sast: { name: "Code", role: "opengrep · semgrep", icon: Braces },
  trivy: { name: "Infra", role: "trivy · iac · images", icon: Container },
  verification: { name: "Verifier", role: "evidence · dedupe", icon: ShieldCheck },
  gate: { name: "Gate", role: "release verdict", icon: Gavel },
};
const ORDER = Object.keys(AGENTS);

export type AgentStatus = "queued" | "running" | "done" | "missing" | "failed" | "skipped";

export interface Found {
  severity: Severity;
  title: string;
  path: string;
}

export interface RouteSample {
  method: string;
  path: string;
  guarded: boolean;
}

export interface Agent {
  stage: string;
  info: AgentInfo;
  status: AgentStatus;
  startedAt?: number;
  endedAt?: number;
  detail?: string;
  findings?: number;
  durationMs?: number;
  found: Found[];
}

export function agentsFrom(events: LiveEvent[], finished: boolean): Agent[] {
  const byStage = new Map<string, Agent>();
  const stages = [...ORDER];
  for (const event of events) {
    if (event.type !== "stage" || !event.stage) continue;
    if (!stages.includes(event.stage)) stages.push(event.stage);
    const agent = byStage.get(event.stage) ?? {
      stage: event.stage,
      info: AGENTS[event.stage] ?? { name: event.stage, role: "analysis", icon: RadarIcon },
      status: "queued",
      found: [],
    };
    if (event.phase === "start") {
      agent.status = "running";
      agent.startedAt = event.at;
      agent.detail = event.detail;
    } else {
      const status = String(event.status ?? "ok");
      agent.status =
        status === "missing"
          ? "missing"
          : status === "failed"
            ? "failed"
            : status === "skipped"
              ? "skipped"
              : "done";
      agent.endedAt = event.at;
      agent.detail = event.detail;
      agent.findings = typeof event.findings === "number" ? event.findings : agent.findings;
      agent.durationMs = typeof event.duration_ms === "number" ? event.duration_ms : undefined;
      if (Array.isArray(event.found)) agent.found = event.found as Found[];
    }
    byStage.set(event.stage, agent);
  }
  return stages.map(
    (stage) =>
      byStage.get(stage) ?? {
        stage,
        info: AGENTS[stage] ?? { name: stage, role: "analysis", icon: RadarIcon },
        status: finished ? "skipped" : "queued",
        found: [],
      },
  );
}

export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 100);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

export function clock(seconds: number): string {
  const safe = Math.max(0, seconds);
  const minutes = Math.floor(safe / 60);
  const rest = safe - minutes * 60;
  return `${String(minutes).padStart(2, "0")}:${rest.toFixed(1).padStart(4, "0")}`;
}

function hash(text: string): number {
  let value = 2166136261;
  for (let i = 0; i < text.length; i++) {
    value ^= text.charCodeAt(i);
    value = Math.imul(value, 16777619);
  }
  return (value >>> 0) / 4294967295;
}

// --- agent card -----------------------------------------------------------------------------------

const STATUS_LABEL: Record<AgentStatus, string> = {
  queued: "standby",
  running: "engaged",
  done: "complete",
  missing: "not installed",
  failed: "failed",
  skipped: "skipped",
};

function AgentCard({ agent, now, index }: { agent: Agent; now: number; index: number }) {
  const Icon = agent.info.icon;
  const running = agent.status === "running";
  const elapsed =
    agent.durationMs !== undefined
      ? agent.durationMs / 1000
      : agent.startedAt
        ? (agent.endedAt ?? now) - agent.startedAt
        : null;
  const worst = agent.found[0]?.severity;
  return (
    <div
      style={{ animationDelay: `${index * 40}ms` }}
      className={cx(
        "relative animate-rise overflow-hidden rounded-xl border px-3 py-2.5 transition-[border-color,background,box-shadow] duration-300",
        running && "glow-signal border-signal/40 bg-signal/[0.04]",
        agent.status === "done" && "border-line-strong bg-ink-900",
        agent.status === "failed" && "border-[#ff4d6d]/35 bg-[#ff4d6d]/[0.04]",
        (agent.status === "queued" || agent.status === "missing" || agent.status === "skipped") &&
          "border-line bg-ink-925/60",
      )}
    >
      <div className="flex items-center gap-2.5">
        <div
          className={cx(
            "flex size-8 shrink-0 items-center justify-center rounded-lg border",
            running && "border-signal/40 bg-signal/10 text-signal",
            agent.status === "done" && "border-line-strong bg-ink-800 text-fg",
            agent.status === "failed" && "border-[#ff4d6d]/40 text-[#ff8ea2]",
            (agent.status === "queued" || agent.status === "missing" || agent.status === "skipped") &&
              "border-line bg-ink-900 text-dim",
          )}
        >
          <Icon className="size-4" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span
              className={cx(
                "truncate text-[12.5px] font-semibold",
                agent.status === "queued" || agent.status === "missing" || agent.status === "skipped"
                  ? "text-muted"
                  : "text-fg",
              )}
            >
              {agent.info.name}
            </span>
            <span className="shrink-0 font-mono text-[11px] text-muted tabular">
              {elapsed !== null ? `${elapsed.toFixed(1)}s` : ""}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="truncate font-mono text-[10.5px] text-dim">{agent.info.role}</span>
            <span
              className={cx(
                "flex shrink-0 items-center gap-1 font-mono text-[10px] uppercase tracking-[0.08em]",
                running && "text-signal",
                agent.status === "done" && "text-muted",
                agent.status === "failed" && "text-[#ff8ea2]",
                (agent.status === "queued" || agent.status === "missing" || agent.status === "skipped") &&
                  "text-dim",
              )}
            >
              {running && <span className="size-1.5 animate-pulse rounded-full bg-signal" />}
              {agent.status === "done" && <CheckCircle2 className="size-3 text-signal" />}
              {agent.status === "failed" && <XCircle className="size-3" />}
              {agent.status === "missing" && <Minus className="size-3" />}
              {STATUS_LABEL[agent.status]}
            </span>
          </div>
        </div>
      </div>
      <div className="mt-2 flex h-4 items-center justify-between gap-2 font-mono text-[10.5px]">
        <span className="truncate text-muted">
          {agent.status === "queued" ? "awaiting orders" : agent.detail}
        </span>
        {agent.findings !== undefined && agent.findings > 0 && (
          <span
            className="shrink-0 rounded px-1 font-semibold tabular"
            style={{ color: worst ? SEVERITY_HEX[worst] : undefined }}
          >
            {agent.findings} hit{agent.findings === 1 ? "" : "s"}
          </span>
        )}
      </div>
      <div className={cx("absolute inset-x-0 bottom-0 h-[2px]", running ? "shimmer-track bg-signal/10" : "")}>
        {agent.status === "done" && <div className="h-full w-full bg-signal/25" />}
      </div>
    </div>
  );
}

// --- radar ----------------------------------------------------------------------------------------

const RING: Record<Severity, [number, number]> = {
  critical: [22, 40],
  high: [42, 62],
  medium: [64, 82],
  low: [84, 100],
  info: [100, 110],
};

function Radar({
  found,
  routes,
  running,
  total,
}: {
  found: Found[];
  routes: RouteSample[];
  running: boolean;
  total: number;
}) {
  const size = 260;
  const c = size / 2;
  return (
    <div className="relative mx-auto aspect-square w-full max-w-[260px]">
      <svg viewBox={`0 0 ${size} ${size}`} className="absolute inset-0 size-full" aria-hidden="true">
        <defs>
          <radialGradient id="radar-bg" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="rgb(62 230 160 / 0.10)" />
            <stop offset="70%" stopColor="rgb(62 230 160 / 0.02)" />
            <stop offset="100%" stopColor="transparent" />
          </radialGradient>
        </defs>
        <circle cx={c} cy={c} r={122} fill="url(#radar-bg)" />
        {[40, 62, 82, 100, 122].map((r) => (
          <circle key={r} cx={c} cy={c} r={r} fill="none" stroke="rgb(62 230 160 / 0.13)" strokeWidth="1" />
        ))}
        <line x1={c} y1={8} x2={c} y2={size - 8} stroke="rgb(62 230 160 / 0.08)" />
        <line x1={8} y1={c} x2={size - 8} y2={c} stroke="rgb(62 230 160 / 0.08)" />
        {routes.map((route, i) => {
          const angle = hash(route.method + route.path) * Math.PI * 2;
          const inner = 114;
          const outer = route.guarded ? 120 : 126;
          return (
            <line
              key={`${route.method}${route.path}${i}`}
              x1={c + Math.cos(angle) * inner}
              y1={c + Math.sin(angle) * inner}
              x2={c + Math.cos(angle) * outer}
              y2={c + Math.sin(angle) * outer}
              stroke={route.guarded ? "rgb(62 230 160 / 0.55)" : "#f5c451"}
              strokeWidth={route.guarded ? 1.2 : 2}
              strokeLinecap="round"
              className="animate-fade"
            />
          );
        })}
        {found.map((item, i) => {
          const [low, high] = RING[item.severity] ?? RING.info;
          const angle = hash(item.title + item.path) * Math.PI * 2;
          const radius = low + hash(item.path + item.title + "r") * (high - low);
          const x = c + Math.cos(angle) * radius;
          const y = c + Math.sin(angle) * radius;
          const color = SEVERITY_HEX[item.severity] ?? SEVERITY_HEX.info;
          return (
            <g
              key={`${item.title}${item.path}${i}`}
              style={{ animationDelay: `${(i % 8) * 90}ms` }}
              className="animate-pop"
            >
              <circle cx={x} cy={y} r={9} fill={color} opacity={0.12} />
              <circle cx={x} cy={y} r={3.4} fill={color} />
            </g>
          );
        })}
      </svg>
      {running && (
        <div
          aria-hidden="true"
          className="absolute inset-[3%] animate-sweep rounded-full"
          style={{
            background:
              "conic-gradient(from 0deg, rgb(62 230 160 / 0.32), rgb(62 230 160 / 0.05) 50deg, transparent 70deg)",
            maskImage: "radial-gradient(circle, black 60%, transparent 71%)",
          }}
        />
      )}
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-[26px] font-semibold tracking-[-0.03em] tabular">{total}</span>
        <span className="font-mono text-[9.5px] uppercase tracking-[0.16em] text-dim">signals</span>
      </div>
    </div>
  );
}

// --- console ----------------------------------------------------------------------------------------

export interface Line {
  key: string;
  time: number;
  agent: string;
  text: string;
  tone: "start" | "ok" | "dim" | "bad" | "plain";
  severity?: Severity;
  indent?: boolean;
}

export function linesFrom(events: LiveEvent[]): Line[] {
  const lines: Line[] = [];
  events.forEach((event, i) => {
    const agent = event.stage ? (AGENTS[event.stage]?.name ?? event.stage) : "d3argus";
    if (event.type === "error") {
      lines.push({
        key: `e${i}`,
        time: event.at,
        agent: "d3argus",
        text: `✗ ${String(event.message)}`,
        tone: "bad",
      });
      return;
    }
    if (event.type === "done") {
      const verdict = String(event.verdict ?? "").replace("_", " ");
      lines.push({
        key: `d${i}`,
        time: event.at,
        agent: "d3argus",
        text: `■ audit complete — ${verdict.toUpperCase()} · ${String(event.findings)} finding(s)`,
        tone: "ok",
      });
      return;
    }
    if (event.phase === "start") {
      lines.push({
        key: `s${i}`,
        time: event.at,
        agent,
        text: `▸ ${event.detail ?? "engaged"}`,
        tone: "start",
      });
      return;
    }
    const status = String(event.status ?? "ok");
    const took = typeof event.duration_ms === "number" ? ` · ${(event.duration_ms / 1000).toFixed(1)}s` : "";
    lines.push({
      key: `n${i}`,
      time: event.at,
      agent,
      text: `${status === "failed" ? "✗" : status === "missing" || status === "skipped" ? "–" : "✓"} ${event.detail ?? status}${took}`,
      tone: status === "failed" ? "bad" : status === "missing" || status === "skipped" ? "dim" : "ok",
    });
    const routes = Array.isArray(event.route_sample) ? (event.route_sample as RouteSample[]) : [];
    routes.slice(0, 10).forEach((route, j) =>
      lines.push({
        key: `r${i}-${j}`,
        time: event.at,
        agent,
        text: `⌁ ${route.method.padEnd(6)} ${route.path}${route.guarded ? "" : "   ⚠ no guard"}`,
        tone: route.guarded ? "dim" : "plain",
        indent: true,
      }),
    );
    if (routes.length > 10)
      lines.push({
        key: `rm${i}`,
        time: event.at,
        agent,
        text: `… ${routes.length - 10} more route(s)`,
        tone: "dim",
        indent: true,
      });
    const found = Array.isArray(event.found) ? (event.found as Found[]) : [];
    found.forEach((item, j) =>
      lines.push({
        key: `f${i}-${j}`,
        time: event.at,
        agent,
        text: `⚑ ${item.severity.toUpperCase().padEnd(8)} ${item.title}${item.path ? `  ${item.path}` : ""}`,
        tone: "plain",
        severity: item.severity,
        indent: true,
      }),
    );
  });
  return lines;
}

function Console({ events, running, origin }: { events: LiveEvent[]; running: boolean; origin: number }) {
  const lines = useMemo(() => linesFrom(events), [events]);
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = bottom.current?.parentElement;
    if (node) node.scrollTop = node.scrollHeight;
  }, [lines.length]);
  return (
    <div className="terminal flex min-h-0 flex-col">
      <div className="flex h-8 shrink-0 items-center gap-2 border-b border-line px-3">
        <span className="flex gap-1.5">
          <span className="size-2 rounded-full bg-ink-600" />
          <span className="size-2 rounded-full bg-ink-600" />
          <span className="size-2 rounded-full bg-ink-600" />
        </span>
        <span className="font-mono text-[10.5px] tracking-[0.1em] text-dim uppercase">operations log</span>
        <span className="ml-auto font-mono text-[10.5px] text-dim tabular">{lines.length} lines</span>
      </div>
      <div
        className="scroll-thin min-h-0 flex-1 overflow-y-auto px-3 py-2 text-[11.5px] leading-[1.7]"
        aria-live="off"
      >
        {lines.length === 0 && <div className="text-dim">waiting for the first agent to report…</div>}
        {lines.map((line) => (
          <div key={line.key} className="flex animate-rise gap-3 whitespace-pre">
            <span className="shrink-0 text-ink-600 tabular">{clock(line.time - origin)}</span>
            <span className="w-[6.5rem] shrink-0 truncate text-cyan/80">
              {line.indent ? "" : line.agent.toLowerCase()}
            </span>
            <span
              className={cx(
                "min-w-0 truncate",
                line.tone === "start" && "text-muted",
                line.tone === "ok" && "text-signal",
                line.tone === "dim" && "text-dim",
                line.tone === "bad" && "text-[#ff8ea2]",
                line.tone === "plain" && "text-fg/90",
              )}
              style={line.severity ? { color: SEVERITY_HEX[line.severity] } : undefined}
            >
              {line.text}
            </span>
          </div>
        ))}
        {running && (
          <div className="flex gap-3">
            <span className="text-ink-600 tabular">{" ".repeat(7)}</span>
            <span className="inline-block h-[13px] w-[7px] translate-y-[3px] animate-blink bg-signal" />
          </div>
        )}
        <div ref={bottom} />
      </div>
    </div>
  );
}

// --- the operation ------------------------------------------------------------------------------------

function Metric({ label, value, tone }: { label: string; value: string | number; tone?: string }) {
  return (
    <div className="rounded-lg border border-line bg-ink-925/70 px-3 py-2">
      <div className="font-mono text-[9.5px] uppercase tracking-[0.14em] text-dim">{label}</div>
      <div className={cx("mt-0.5 text-[17px] font-semibold tracking-[-0.02em] tabular", tone)}>{value}</div>
    </div>
  );
}

export function Operation({ compact = false }: { compact?: boolean }) {
  const live = useLive();
  const { report } = useAudit();
  const finished = !live.running && (live.result !== null || live.error !== null);
  const now = useNow(live.running);
  const agents = useMemo(() => agentsFrom(live.events, finished), [live.events, finished]);
  const origin = live.events[0]?.at ?? live.startedAt ?? now;
  const end = live.running ? now : (live.events[live.events.length - 1]?.at ?? now);
  const fact = (stage: string, key: string): unknown =>
    live.events.find((e) => e.stage === stage && e.phase === "end")?.[key];

  const found = live.events.flatMap((e) => (Array.isArray(e.found) ? (e.found as Found[]) : []));
  const routes = (fact("context", "route_sample") as RouteSample[] | undefined) ?? [];
  const raw = agents.reduce((sum, a) => sum + (a.findings ?? 0), 0);
  const unique = fact("verification", "unique") as number | undefined;
  const completed = agents.filter((a) => a.status !== "queued" && a.status !== "running").length;
  const progress = finished ? 1 : agents.length ? completed / agents.length : 0;
  const verdict = (live.result?.verdict ?? null) as Verdict | null;
  const name = live.root?.split(/[\\/]/).filter(Boolean).pop() ?? "repository";
  const reasons = report && live.result && report.scan_id === live.result.scan_id ? report.gate.reasons : [];

  return (
    <section
      aria-label="Live audit"
      className="relative overflow-hidden rounded-2xl border border-line-strong bg-ink-925"
    >
      <div className="bg-grid pointer-events-none absolute inset-0 opacity-70" />
      <div className="aurora pointer-events-none absolute inset-0" />
      <div className="relative">
        <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-5 py-3.5">
          <div className="min-w-0">
            <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-dim">Operation</div>
            <div className="flex items-baseline gap-2">
              <span className="text-[17px] font-semibold tracking-[-0.02em]">{name}</span>
              <span className="truncate font-mono text-[11px] text-dim">{live.root}</span>
            </div>
          </div>
          <div className="ml-auto flex items-center gap-3">
            {live.running ? (
              <span className="flex items-center gap-1.5 rounded-full bg-signal/10 px-2.5 py-1 font-mono text-[10.5px] font-semibold tracking-[0.14em] text-signal ring-1 ring-signal/30">
                <span className="relative flex size-1.5">
                  <span className="absolute inline-flex size-full animate-ping rounded-full bg-signal opacity-75" />
                  <span className="relative inline-flex size-1.5 rounded-full bg-signal" />
                </span>
                LIVE
              </span>
            ) : (
              <span className="rounded-full bg-ink-800 px-2.5 py-1 font-mono text-[10.5px] font-semibold tracking-[0.14em] text-muted ring-1 ring-line-strong">
                {live.error && !live.result ? "ABORTED" : "COMPLETE"}
              </span>
            )}
            <span className="font-mono text-[22px] font-medium tracking-[-0.02em] text-fg tabular">
              {clock(end - origin)}
            </span>
          </div>
          <div className="h-1 w-full overflow-hidden rounded-full bg-ink-800">
            <div
              className={cx(
                "h-full rounded-full transition-[width] duration-500",
                finished ? "bg-signal/70" : "bg-signal",
              )}
              style={{ width: `${Math.max(progress * 100, live.running ? 4 : 0)}%` }}
            />
          </div>
        </header>

        {finished && verdict && (
          <div className="flex flex-wrap items-center gap-4 border-b border-line px-5 py-4 animate-rise">
            <div
              className="flex size-12 items-center justify-center rounded-xl"
              style={{
                background: `${VERDICT[verdict].hex}1f`,
                boxShadow: `0 0 32px -6px ${VERDICT[verdict].hex}`,
              }}
            >
              <Gavel className="size-6" style={{ color: VERDICT[verdict].hex }} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-dim">Verdict</div>
              <div
                className="text-glow text-[22px] font-semibold tracking-[-0.02em]"
                style={{ color: VERDICT[verdict].hex }}
              >
                {VERDICT[verdict].label}
              </div>
              {reasons[0] && <div className="truncate text-[12.5px] text-muted">{reasons[0]}</div>}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" onClick={() => navigate("overview")}>
                Open results <ArrowRight className="size-4" />
              </Button>
              <Button onClick={() => navigate("findings")}>Review findings</Button>
              <Button variant="ghost" onClick={() => navigate("chat")}>
                <MessagesSquare className="size-4" /> Ask
              </Button>
            </div>
          </div>
        )}
        {live.error && (
          <div
            role="alert"
            className="border-b border-[#ff4d6d]/20 bg-[#ff4d6d]/[0.06] px-5 py-2.5 text-[12.5px] text-[#ffb3c0]"
          >
            {live.error}
          </div>
        )}

        <div
          className={cx("grid gap-4 p-5", compact ? "lg:grid-cols-[1fr_250px]" : "xl:grid-cols-[1fr_280px]")}
        >
          <div className="grid content-start gap-2.5 sm:grid-cols-2">
            {agents.map((agent, index) => (
              <AgentCard key={agent.stage} agent={agent} now={now} index={index} />
            ))}
          </div>
          <div className="flex flex-col gap-3">
            <div className="rounded-xl border border-line bg-[#05070a]/80 p-3">
              <Radar found={found} routes={routes} running={live.running} total={unique ?? raw} />
              <div className="mt-2 flex justify-center gap-3 font-mono text-[9.5px] uppercase tracking-[0.1em] text-dim">
                <span className="flex items-center gap-1">
                  <span className="size-1.5 rounded-full bg-[#ff4d6d]" /> finding
                </span>
                <span className="flex items-center gap-1">
                  <span className="h-1.5 w-0.5 bg-signal/70" /> route
                </span>
                <span className="flex items-center gap-1">
                  <span className="h-1.5 w-0.5 bg-[#f5c451]" /> unguarded
                </span>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Metric label="Files" value={Number(fact("snapshot", "files") ?? 0).toLocaleString()} />
              <Metric label="Routes" value={Number(fact("context", "routes") ?? 0)} />
              <Metric
                label="Unguarded"
                value={Number(fact("context", "unguarded") ?? 0)}
                tone={Number(fact("context", "unguarded") ?? 0) > 0 ? "text-[#f5c451]" : undefined}
              />
              <Metric label={unique !== undefined ? "Unique" : "Raw hits"} value={unique ?? raw} />
            </div>
          </div>
        </div>
        <div className="h-[260px] px-5 pb-5">
          <Console events={live.events} running={live.running} origin={origin} />
        </div>
      </div>
    </section>
  );
}

export function OperationIdle() {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-dashed border-line-strong px-4 py-3 text-[12.5px] text-muted">
      <CircleDashed className="size-4 text-dim" />
      Agents on standby. Start an audit and each one reports here as it works.
    </div>
  );
}
