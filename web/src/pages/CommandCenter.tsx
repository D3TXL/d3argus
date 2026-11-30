// Command Center: the whole audit on one dense screen. Every number, row, bar and node is read
// from the selected audit's report or from the live events of the audit running now.

import { Play } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Finding, Report, Severity } from "../api";
import { ArgusEye, type EyeSignal } from "../components/ArgusEye";
import { AGENTS, agentsFrom, clock, linesFrom, useNow, type Agent } from "../components/Operation";
import { Button, Logo, SEVERITIES, SEVERITY_HEX, VERDICT, cx } from "../components/ui";
import { bySeverity, bytes, location, source } from "../format";
import { navigate, useAudit, useLive, type LiveEvent } from "../state";

// --- frame ------------------------------------------------------------------------------------------

function Panel({
  title,
  meta,
  tag,
  tagTone = "cyan",
  className,
  children,
}: {
  title: string;
  meta?: string;
  tag?: string;
  tagTone?: "cyan" | "signal" | "red" | "amber";
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={cx("hud-panel flex min-h-0 flex-col overflow-hidden", className)}>
      <header className="hud flex h-6 shrink-0 items-center gap-2 border-b border-[rgb(120_150_190/0.12)] px-2.5">
        <span className="text-cyan">◆</span>
        <span className="font-semibold tracking-[0.08em] whitespace-nowrap text-fg uppercase">{title}</span>
        {meta && <span className="truncate tracking-[0.06em] text-dim uppercase">· {meta}</span>}
        {tag && (
          <span
            className={cx(
              "ml-auto shrink-0 rounded-[3px] px-1.5 text-[9.5px] font-semibold tracking-[0.1em] uppercase",
              tagTone === "cyan" && "bg-cyan/12 text-cyan",
              tagTone === "signal" && "bg-signal/12 text-signal",
              tagTone === "red" && "bg-[#ff4d6d]/15 text-[#ff8ea2]",
              tagTone === "amber" && "bg-[#f5c451]/15 text-[#f5c451]",
            )}
          >
            {tag}
          </span>
        )}
      </header>
      <div className="relative min-h-0 flex-1">{children}</div>
    </section>
  );
}

function Cell({ label, value, tone }: { label: string; value: ReactNode; tone?: string }) {
  return (
    <div className="hud flex flex-col justify-center border-l border-[rgb(120_150_190/0.12)] px-3">
      <span className="text-[9.5px] tracking-[0.12em] text-dim uppercase">{label}</span>
      <span className={cx("text-[13px] font-semibold tabular text-fg", tone)}>{value}</span>
    </div>
  );
}

function useUtc(): string {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return now.toISOString().slice(11, 19);
}

// --- data ---------------------------------------------------------------------------------------------

const SHORT: Record<Severity, string> = {
  critical: "CRIT",
  high: "HIGH",
  medium: "MED",
  low: "LOW",
  info: "INFO",
};

const VECTOR: { name: string; categories: string[] }[] = [
  {
    name: "injection_surface",
    categories: ["injection", "xss", "ssrf", "path_traversal", "deserialization"],
  },
  { name: "access_control", categories: ["access_control", "tenant_isolation"] },
  { name: "auth_session", categories: ["authentication", "session_management"] },
  { name: "secrets_exposed", categories: ["secrets"] },
  { name: "supply_chain", categories: ["supply_chain"] },
  { name: "crypto", categories: ["cryptography"] },
  { name: "data_exposure", categories: ["data_exposure"] },
  { name: "misconfiguration", categories: ["misconfiguration", "input_validation", "business_logic"] },
];

function eventsFromReport(report: Report): LiveEvent[] {
  const at = new Date(report.started_at).getTime() / 1000;
  let offset = 0;
  return report.tools.map((tool) => {
    offset += tool.duration_ms / 1000;
    return {
      type: "stage",
      stage: tool.name,
      phase: "end",
      status: tool.status,
      detail:
        tool.status === "ok" ? `${tool.status}, ${tool.findings} finding(s)` : (tool.detail ?? tool.status),
      duration_ms: tool.duration_ms,
      findings: tool.findings,
      found: report.findings
        .filter((f) => source(f) === (tool.name === "context" ? "context" : tool.name))
        .sort(bySeverity)
        .slice(0, 6)
        .map((f) => ({ severity: f.severity, title: f.title, path: f.locations[0]?.path ?? "" })),
      at: at + offset,
    } satisfies LiveEvent;
  });
}

// --- panels ---------------------------------------------------------------------------------------------

function Units({ agents, now }: { agents: Agent[]; now: number }) {
  const longest = Math.max(1, ...agents.map((a) => a.durationMs ?? 0));
  return (
    <div className="hud scroll-thin h-full overflow-y-auto px-2.5 py-1.5">
      {agents.map((agent) => {
        const running = agent.status === "running";
        const seconds =
          agent.durationMs !== undefined
            ? agent.durationMs / 1000
            : agent.startedAt
              ? now - agent.startedAt
              : null;
        return (
          <div key={agent.stage} className="grid grid-cols-[86px_1fr_38px_30px] items-center gap-2 py-[3px]">
            <span
              className={cx(
                "truncate uppercase",
                running ? "text-signal" : agent.status === "done" ? "text-fg" : "text-dim",
              )}
            >
              {agent.info.name}
            </span>
            <span className="relative h-[6px] overflow-hidden rounded-[2px] bg-ink-800">
              {running ? (
                <span className="shimmer-track absolute inset-0" />
              ) : (
                <span
                  className={cx(
                    "absolute inset-y-0 left-0",
                    agent.status === "failed" ? "bg-[#ff4d6d]" : "bg-cyan/70",
                  )}
                  style={{ width: `${((agent.durationMs ?? 0) / longest) * 100}%` }}
                />
              )}
            </span>
            <span className="text-right text-muted tabular">
              {seconds !== null ? `${seconds.toFixed(1)}s` : "—"}
            </span>
            <span
              className={cx(
                "text-right font-semibold tabular",
                agent.findings ? "text-[#ff8a3d]" : agent.status === "missing" ? "text-dim" : "text-ink-600",
              )}
            >
              {agent.status === "missing" ? "n/a" : (agent.findings ?? "·")}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function Vector({ findings, unguarded, gaps }: { findings: Finding[]; unguarded: number; gaps: number }) {
  const rows = [
    ...VECTOR.map((v) => ({
      name: v.name,
      value: findings.filter((f) => v.categories.includes(f.category)).length,
    })),
    { name: "unguarded_routes", value: unguarded },
    { name: "coverage_gaps", value: gaps },
  ];
  const top = Math.max(1, ...rows.map((r) => r.value));
  return (
    <div className="hud flex h-full flex-col justify-between px-2.5 py-2">
      {rows.map((row) => (
        <div key={row.name} className="grid grid-cols-[112px_1fr_22px] items-center gap-2">
          <span className={row.value ? "text-fg" : "text-dim"}>{row.name}</span>
          <span className="relative h-[3px] rounded-full bg-ink-700">
            <span
              className="absolute inset-y-0 left-0 rounded-full"
              style={{
                width: `${(row.value / top) * 100}%`,
                background: row.value ? "linear-gradient(90deg,#39d0f0,#f5c451)" : undefined,
              }}
            />
            <span
              className={cx(
                "absolute top-1/2 size-[9px] -translate-x-1/2 -translate-y-1/2 rounded-full border",
                row.value
                  ? "border-[#f5c451] bg-[#f5c451] shadow-[0_0_10px_#f5c451]"
                  : "border-ink-600 bg-ink-900",
              )}
              style={{ left: `${(row.value / top) * 100}%` }}
            />
          </span>
          <span
            className={cx("text-right font-semibold tabular", row.value ? "text-[#f5c451]" : "text-ink-600")}
          >
            {row.value}
          </span>
        </div>
      ))}
    </div>
  );
}

function Ladder({ findings, ids }: { findings: Finding[]; ids: Map<string, string> }) {
  if (findings.length === 0)
    return <div className="hud flex h-full items-center justify-center text-dim">NO ACTIVE FINDINGS</div>;
  return (
    <div className="hud scroll-thin h-full space-y-1 overflow-y-auto p-1.5">
      {findings.map((finding) => (
        <button
          type="button"
          key={finding.finding_id}
          onClick={() => navigate("findings", { finding: finding.finding_id })}
          className="grid w-full grid-cols-[34px_1fr] items-stretch gap-1.5 rounded-[4px] border border-[rgb(120_150_190/0.1)] bg-ink-900/60 text-left transition-colors hover:border-cyan/40"
        >
          <span
            className="flex items-center justify-center rounded-l-[3px] text-[11px] font-bold text-ink-950"
            style={{ background: SEVERITY_HEX[finding.severity] }}
          >
            {ids.get(finding.finding_id)}
          </span>
          <span className="min-w-0 py-1 pr-1.5">
            <span className="flex items-center gap-1.5">
              <span style={{ color: SEVERITY_HEX[finding.severity] }} className="font-semibold">
                {SHORT[finding.severity]}
              </span>
              <span className="truncate text-fg">{finding.title}</span>
            </span>
            <span className="flex gap-1.5 text-[9.5px] text-dim">
              <span className="truncate">{location(finding)}</span>
              <span className="ml-auto shrink-0 uppercase">
                {finding.verification_status.replace("_", " ")}
              </span>
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}

function SeverityBars({ findings }: { findings: Finding[] }) {
  const counts = SEVERITIES.map((s) => ({
    severity: s,
    confirmed: findings.filter((f) => f.severity === s && f.verification_status === "confirmed").length,
    other: findings.filter((f) => f.severity === s && f.verification_status !== "confirmed").length,
  }));
  const top = Math.max(1, ...counts.map((c) => c.confirmed + c.other));
  return (
    <div className="hud flex h-full items-end gap-2 px-3 pt-3 pb-1.5">
      {counts.map((c) => (
        <div key={c.severity} className="flex h-full flex-1 flex-col items-center justify-end gap-1">
          <span className="font-semibold tabular" style={{ color: SEVERITY_HEX[c.severity] }}>
            {c.confirmed + c.other}
          </span>
          <div className="flex w-full flex-col justify-end" style={{ height: "70%" }}>
            <div
              className="hatch w-full rounded-t-[2px] opacity-60"
              style={{ height: `${(c.other / top) * 100}%`, color: SEVERITY_HEX[c.severity] }}
            />
            <div
              className="w-full"
              style={{ height: `${(c.confirmed / top) * 100}%`, background: SEVERITY_HEX[c.severity] }}
            />
          </div>
          <span className="text-[9.5px] text-dim">{SHORT[c.severity]}</span>
        </div>
      ))}
    </div>
  );
}

function RouteRiver({ report }: { report: Report | null }) {
  const routes = report?.context?.routes ?? [];
  const groups = new Map<string, { guarded: number; open: number }>();
  for (const route of routes) {
    const head = `/${route.path.split("/").filter(Boolean)[0] ?? ""}`;
    const group = groups.get(head) ?? { guarded: 0, open: 0 };
    if (route.guards.length || route.tags.includes("public-by-design")) group.guarded += 1;
    else group.open += 1;
    groups.set(head, group);
  }
  const bars = [...groups.entries()]
    .sort((a, b) => b[1].guarded + b[1].open - (a[1].guarded + a[1].open))
    .slice(0, 14);
  const top = Math.max(1, ...bars.map(([, g]) => g.guarded + g.open));
  if (bars.length === 0)
    return (
      <div className="hud flex h-full items-center justify-center text-dim">
        NO ROUTES MAPPED IN THIS AUDIT
      </div>
    );
  return (
    <div className="hud flex h-full items-end gap-1.5 px-3 pt-4 pb-1.5">
      {bars.map(([head, g]) => (
        <div key={head} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
          <span className="text-[9.5px] text-muted tabular">{g.guarded + g.open}</span>
          <div className="flex w-full max-w-7 flex-col justify-end" style={{ height: "72%" }}>
            <div
              className="w-full rounded-t-[2px] bg-[#f5c451] shadow-[0_0_10px_rgb(245_196_81/0.5)]"
              style={{ height: `${(g.open / top) * 100}%` }}
            />
            <div
              className="w-full bg-gradient-to-t from-blue-team/50 to-cyan/70"
              style={{ height: `${(g.guarded / top) * 100}%` }}
            />
          </div>
          <span className="w-full truncate text-center text-[9px] text-dim">{head}</span>
        </div>
      ))}
    </div>
  );
}

function Timings({ report }: { report: Report | null }) {
  const tools = report?.tools ?? [];
  if (tools.length === 0)
    return <div className="hud flex h-full items-center justify-center text-dim">NO RUNS</div>;
  const top = Math.max(...tools.map((t) => Math.log10(t.duration_ms + 10)));
  const width = 100 / tools.length;
  const points = tools
    .map((t, i) => `${(i + 0.5) * width},${100 - (Math.log10(t.duration_ms + 10) / top) * 82}`)
    .join(" ");
  return (
    <div className="hud flex h-full flex-col px-3 pt-2 pb-1.5">
      <div className="relative min-h-0 flex-1">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full">
          {[25, 50, 75].map((y) => (
            <line key={y} x1="0" x2="100" y1={y} y2={y} stroke="rgb(120 150 190 / 0.1)" strokeWidth="0.4" />
          ))}
          {tools.map((t, i) => {
            const h = (Math.log10(t.duration_ms + 10) / top) * 82;
            return (
              <rect
                key={t.name}
                x={i * width + width * 0.28}
                width={width * 0.44}
                y={100 - h}
                height={h}
                fill={t.status === "ok" ? "rgb(57 208 240 / 0.35)" : "rgb(255 77 109 / 0.45)"}
              />
            );
          })}
          <polyline
            points={points}
            fill="none"
            stroke="#3ee6a0"
            strokeWidth="0.8"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
      </div>
      <div className="flex">
        {tools.map((t) => (
          <div key={t.name} className="min-w-0 flex-1 text-center">
            <div className="truncate text-[9.5px] text-muted uppercase">{AGENTS[t.name]?.name ?? t.name}</div>
            <div className={cx("tabular", t.status === "ok" ? "text-signal" : "text-[#ff8ea2]")}>
              {t.status === "ok" ? `${(t.duration_ms / 1000).toFixed(2)}s` : t.status}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Tail({ events, running }: { events: LiveEvent[]; running: boolean }) {
  const lines = useMemo(() => linesFrom(events).slice(-60), [events]);
  const origin = events[0]?.at ?? 0;
  return (
    <div className="hud scroll-thin flex h-full flex-col-reverse overflow-y-auto px-2.5 py-1.5 leading-[1.6]">
      <div>
        {lines.map((line) => (
          <div key={line.key} className="flex gap-2 whitespace-pre">
            <span className="shrink-0 text-ink-600 tabular">{clock(line.time - origin)}</span>
            <span className="w-16 shrink-0 truncate text-cyan/70">
              {line.indent ? "" : line.agent.toLowerCase()}
            </span>
            <span
              className={cx(
                "truncate",
                line.tone === "ok" && "text-signal",
                line.tone === "bad" && "text-[#ff8ea2]",
                line.tone === "dim" && "text-dim",
                (line.tone === "start" || line.tone === "plain") && "text-muted",
              )}
              style={line.severity ? { color: SEVERITY_HEX[line.severity] } : undefined}
            >
              {line.text}
            </span>
          </div>
        ))}
        {running && <span className="inline-block h-3 w-1.5 animate-blink bg-signal" />}
      </div>
    </div>
  );
}

// --- page -------------------------------------------------------------------------------------------------

export function CommandCenter() {
  const { report } = useAudit();
  const live = useLive();
  const utc = useUtc();
  const now = useNow(live.running);
  const showLive = live.running || (live.events.length > 0 && !report);

  const active = useMemo(
    () => (report?.findings ?? []).filter((f) => f.verification_status !== "rejected").sort(bySeverity),
    [report],
  );
  const ids = useMemo(() => new Map(active.map((f, i) => [f.finding_id, `F${i + 1}`])), [active]);
  const events = useMemo(
    () => (showLive ? live.events : report ? eventsFromReport(report) : []),
    [showLive, live.events, report],
  );
  const agents = useMemo(() => {
    const all = agentsFrom(events, !live.running);
    return showLive ? all : all.filter((a) => a.status !== "skipped");
  }, [events, live.running, showLive]);

  const routes = report?.context?.routes ?? [];
  const unguarded = routes.filter((r) => !r.guards.length && !r.tags.includes("public-by-design")).length;
  const signals: EyeSignal[] = active.slice(0, 80).map((f) => ({
    key: f.finding_id,
    color: SEVERITY_HEX[f.severity],
    weight: f.severity === "critical" ? 1.5 : f.severity === "high" ? 1.2 : 0.85,
  }));
  const liveFiles = live.events.find((e) => e.stage === "snapshot" && e.phase === "end")?.files;
  const files = showLive ? Number(liveFiles ?? 0) : (report?.manifest.files ?? 0);
  const verdict = report?.gate.verdict ?? null;
  const name = showLive
    ? (live.root?.split(/[\\/]/).pop() ?? "—")
    : (report?.root.split(/[\\/]/).pop() ?? "—");
  const scannersOk = (report?.tools ?? []).filter((t) => t.status === "ok").length;
  const languages = Object.entries(report?.inventory.languages ?? {}).sort((a, b) => b[1] - a[1]);
  const languageTotal = languages.reduce((sum, [, n]) => sum + n, 0) || 1;

  const ticker = [
    ...(verdict
      ? [{ text: `VERDICT ${VERDICT[verdict].label.toUpperCase()}`, color: VERDICT[verdict].hex }]
      : []),
    ...active.slice(0, 14).map((f) => ({
      text: `${SHORT[f.severity]} ${f.title} · ${location(f)}`,
      color: SEVERITY_HEX[f.severity],
    })),
    ...routes
      .filter((r) => !r.guards.length && !r.tags.includes("public-by-design"))
      .slice(0, 8)
      .map((r) => ({ text: `NO GUARD ${r.method} ${r.path}`, color: "#f5c451" })),
    ...(report?.tools ?? []).map((t) => ({
      text: `${(AGENTS[t.name]?.name ?? t.name).toUpperCase()} ${t.status.toUpperCase()} ${(t.duration_ms / 1000).toFixed(1)}s · ${t.findings} HIT${t.findings === 1 ? "" : "S"}`,
      color: t.status === "ok" ? "#3ee6a0" : "#ff8ea2",
    })),
  ];

  if (!report && !live.root) {
    return (
      <div className="relative flex h-full items-center justify-center overflow-hidden bg-[#05070a]">
        <ArgusEye signals={[]} routes={[]} active={false} />
        <div className="relative text-center">
          <div className="hud mb-2 tracking-[0.3em] text-cyan">D3ARGUS // COMMAND CENTER</div>
          <h1 className="text-[26px] font-semibold tracking-[-0.03em]">
            The eye opens with your first audit
          </h1>
          <p className="mx-auto mt-2 max-w-md text-muted">
            Every strand, node and bar on this screen is read from a real audit. Run one to light it up.
          </p>
          <Button variant="primary" size="lg" className="mt-5" onClick={() => navigate("audits")}>
            <Play className="size-4" fill="currentColor" /> Start an audit
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-[#05070a]">
      {/* status strip */}
      <div className="flex h-[46px] shrink-0 items-stretch border-b border-[rgb(120_150_190/0.14)] bg-ink-925">
        <div className="hud flex items-center gap-2.5 px-3">
          <Logo size={26} className="drop-shadow-[0_0_10px_rgb(123_97_255/0.7)]" />
          <div>
            <div className="text-[9.5px] tracking-[0.14em] text-dim">LOCAL · NO TELEMETRY · ZERO EGRESS</div>
            <div className="text-[13px] font-semibold tracking-[0.12em] text-cyan">
              D3ARGUS <span className="text-dim">//</span> <span className="text-fg">COMMAND CENTER</span>
            </div>
          </div>
        </div>
        <Cell label="Target" value={name} />
        <Cell
          label="Verdict"
          value={live.running ? "SCANNING…" : verdict ? VERDICT[verdict].label.toUpperCase() : "—"}
          tone={live.running || !verdict ? "text-signal" : undefined}
        />
        <Cell
          label="Findings"
          value={active.length}
          tone={active.length ? "text-[#ff8a3d]" : "text-signal"}
        />
        <Cell label="Routes" value={routes.length} />
        <Cell label="No guard" value={unguarded} tone={unguarded ? "text-[#f5c451]" : undefined} />
        <Cell label="Files" value={files.toLocaleString()} />
        <Cell label="Scanners" value={`${scannersOk}/${report?.tools.length ?? 0}`} />
        <div className="hud ml-auto flex items-center gap-3 border-l border-[rgb(120_150_190/0.12)] px-3">
          {live.running && (
            <span className="rounded-[3px] bg-signal/15 px-1.5 py-0.5 text-[10px] font-semibold tracking-[0.14em] text-signal">
              ● LIVE {clock(now - (live.events[0]?.at ?? now))}
            </span>
          )}
          <span className="text-[16px] font-semibold tracking-[0.04em] text-fg tabular">
            {utc} <span className="text-[10px] text-dim">UTC</span>
          </span>
        </div>
      </div>

      {/* ticker */}
      <div className="hud flex h-6 shrink-0 items-center overflow-hidden border-b border-[rgb(120_150_190/0.12)] bg-[#070a0e]">
        <span className="z-10 flex h-full shrink-0 items-center bg-[#e5304f] px-2 text-[10px] font-bold tracking-[0.14em] text-white">
          ● LIVE FEED
        </span>
        <div className="relative min-w-0 flex-1 overflow-hidden">
          <div className="marquee flex w-max gap-6 pl-4 whitespace-nowrap">
            {[...ticker, ...ticker].map((item, i) => (
              <span key={i} style={{ color: item.color }} className="text-[10.5px]">
                {item.text}
                <span className="ml-6 text-ink-600">│</span>
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* grid */}
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(250px,290px)_minmax(0,1fr)_minmax(270px,320px)] grid-rows-[minmax(0,1fr)_minmax(170px,0.42fr)] gap-1.5 p-1.5">
        <div className="flex min-h-0 flex-col gap-1.5">
          <Panel
            title="Agents"
            meta={`${agents.length} units · pipeline`}
            tag={live.running ? "engaged" : "standby"}
            tagTone={live.running ? "signal" : "cyan"}
            className={showLive ? "flex-[1.05]" : "flex-none"}
          >
            <Units agents={agents} now={now} />
          </Panel>
          <Panel title="Risk vector" meta="findings by class" className="flex-1">
            <Vector findings={active} unguarded={unguarded} gaps={report?.coverage_gaps.length ?? 0} />
          </Panel>
        </div>

        <Panel
          title="Argus eye"
          meta={`${active.length} findings · ${routes.length} routes · ${files.toLocaleString()} files`}
          tag={live.running ? "scanning" : verdict ? VERDICT[verdict].label : "idle"}
          tagTone={
            live.running
              ? "signal"
              : verdict === "blocked"
                ? "red"
                : verdict === "conditional_pass"
                  ? "signal"
                  : "amber"
          }
        >
          <ArgusEye
            signals={signals}
            routes={routes.map((r) => ({
              key: r.method + r.path,
              guarded: r.guards.length > 0 || r.tags.includes("public-by-design"),
            }))}
            active={live.running}
          />
          <div className="hud-corners pointer-events-none absolute inset-3" />
          <div className="hud pointer-events-none absolute top-4 left-4 space-y-0.5 text-[10px]">
            <div className="text-dim">
              TARGET <span className="text-fg">{name}</span>
            </div>
            {report?.revision.commit && (
              <div className="text-dim">
                COMMIT <span className="text-muted">{report.revision.commit.slice(0, 12)}</span>
              </div>
            )}
            {report && (
              <div className="text-dim">
                SCAN <span className="text-muted">{report.scan_id.slice(0, 8)}</span> ·{" "}
                {bytes(report.manifest.bytes)}
              </div>
            )}
          </div>
          {languages.length > 0 && (
            <div className="hud pointer-events-none absolute bottom-4 left-4 w-44 space-y-1 text-[9.5px]">
              {languages.slice(0, 4).map(([language, n]) => (
                <div key={language}>
                  <div className="flex justify-between text-dim">
                    <span className="uppercase">{language}</span>
                    <span className="tabular">{Math.round((n / languageTotal) * 100)}%</span>
                  </div>
                  <div className="h-[2px] bg-ink-700">
                    <div className="h-full bg-cyan/70" style={{ width: `${(n / languageTotal) * 100}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
          {verdict && !live.running && (
            <div className="hud pointer-events-none absolute right-4 bottom-4 text-right">
              <div className="text-[9.5px] tracking-[0.14em] text-dim">RELEASE GATE</div>
              <div
                className="text-glow text-[18px] font-bold tracking-[0.08em]"
                style={{ color: VERDICT[verdict].hex }}
              >
                {VERDICT[verdict].label.toUpperCase()}
              </div>
              {report?.gate.reasons[0] && (
                <div className="max-w-64 truncate text-[9.5px] text-muted">{report.gate.reasons[0]}</div>
              )}
            </div>
          )}
          <div className="hud pointer-events-none absolute top-4 right-4 text-right text-[9.5px] text-dim">
            <div>
              <span className="text-[#ff4d6d]">●</span> finding · <span className="text-signal">│</span> route
              · <span className="text-[#f5c451]">│</span> unguarded
            </div>
          </div>
        </Panel>

        <div className="flex min-h-0 flex-col gap-1.5">
          <Panel
            title="Finding ladder"
            meta={live.running ? "last completed audit" : "most severe first"}
            tag={`${active.length}`}
            tagTone={active.length ? "red" : "signal"}
            className="flex-[1.6]"
          >
            <Ladder findings={active.slice(0, 40)} ids={ids} />
          </Panel>
          <Panel title="Severity" meta="solid = confirmed" className="flex-1">
            <SeverityBars findings={active} />
          </Panel>
        </div>

        <div className="col-span-3 grid min-h-0 grid-cols-[1.15fr_1fr_1.35fr] gap-1.5">
          <Panel
            title="Route river"
            meta="attack surface by prefix"
            tag={unguarded ? `${unguarded} open` : "guarded"}
            tagTone={unguarded ? "amber" : "signal"}
          >
            <RouteRiver report={report} />
          </Panel>
          <Panel title="Oscillator" meta="run time per unit · log">
            <Timings report={report} />
          </Panel>
          <Panel title="Ops log" meta="tail -f" tag={`${linesFrom(events).length} lines`}>
            <Tail events={events} running={live.running} />
          </Panel>
        </div>
      </div>
    </div>
  );
}
