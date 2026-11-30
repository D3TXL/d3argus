import {
  ArrowRight,
  Ban,
  Eye,
  FileCheck2,
  GitCommitHorizontal,
  MessagesSquare,
  Network,
  Radar,
  ScanLine,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type { Report, ScanSummary } from "../api";
import { Operation } from "../components/Operation";
import {
  Button,
  Card,
  ErrorNote,
  LoadingPage,
  SEVERITIES,
  SEVERITY_DOT,
  SEVERITY_HEX,
  SeverityBadge,
  Stat,
  StatusText,
  VERDICT,
  cx,
} from "../components/ui";
import { bySeverity, bytes, duration, location, when } from "../format";
import { navigate, useAudit, useLive } from "../state";
import { NewAudit } from "./Audits";

function Welcome() {
  const live = useLive();
  return (
    <div className="relative">
      <div className="relative mb-6 overflow-hidden rounded-2xl border border-line-strong bg-ink-925 px-8 py-9">
        <div className="bg-grid pointer-events-none absolute inset-0" />
        <div className="aurora pointer-events-none absolute inset-0" />
        <div className="relative max-w-2xl">
          <div className="mb-3 font-mono text-[10.5px] tracking-[0.18em] text-cyan uppercase">
            Evidence-first application security
          </div>
          <h1 className="text-[30px] leading-tight font-semibold tracking-[-0.03em]">Welcome to d3argus</h1>
          <p className="mt-2 text-[14px] text-muted">
            Audit a repository on this machine. Nothing is executed and nothing is uploaded. Every finding
            comes with the code that proves it, or it is marked as a hypothesis.
          </p>
        </div>
      </div>
      {live.root ? (
        <Operation />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <Card title="Start your first audit" icon={<ScanLine />}>
            <NewAudit autoFocus />
          </Card>
          <div className="grid gap-3">
            {[
              [
                Eye,
                "Evidence or nothing",
                "Each finding quotes the audited code, or is labelled as needing review.",
              ],
              [
                ShieldCheck,
                "Local first",
                "Audits run on this computer. No account, no telemetry, no upload.",
              ],
              [Ban, "Nothing executed", "No hooks, installs or scripts from the repository ever run."],
            ].map(([Icon, title, body]) => {
              const I = Icon as typeof Eye;
              return (
                <div key={title as string} className="panel flex gap-3 p-4">
                  <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-ink-850 text-accent-soft">
                    <I className="size-4" />
                  </div>
                  <div>
                    <div className="font-medium">{title as string}</div>
                    <div className="mt-0.5 text-[12.5px] text-muted">{body as string}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

function Trend({ report, scans }: { report: Report; scans: ScanSummary[] }) {
  const series = scans
    .filter((s) => s.root === report.root && s.verdict)
    .sort((a, b) => a.created_at.localeCompare(b.created_at))
    .slice(-12);
  const { changes } = report;
  const values = series.map((s) => s.findings);
  const top = Math.max(1, ...values);
  const points = values.map((v, i) => {
    const x = values.length === 1 ? 50 : (i / (values.length - 1)) * 100;
    const y = 88 - (v / top) * 70;
    return [x, y] as const;
  });
  const delta = values.length > 1 ? values[values.length - 1]! - values[values.length - 2]! : 0;
  return (
    <Card
      title="Trend across audits"
      icon={<TrendingDown />}
      action={
        <span className="font-mono text-[11px] text-dim">{series.length} audit(s) of this repository</span>
      }
    >
      <div className="grid grid-cols-[1fr_auto] gap-5">
        <div className="relative h-28">
          {series.length < 2 ? (
            <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-line text-[12px] text-dim">
              Run this repository again to see how its findings change.
            </div>
          ) : (
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="size-full overflow-visible">
              <defs>
                <linearGradient id="trend-fill" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0%" stopColor="rgb(123 97 255 / 0.35)" />
                  <stop offset="100%" stopColor="rgb(123 97 255 / 0)" />
                </linearGradient>
              </defs>
              <polygon
                points={`0,100 ${points.map(([x, y]) => `${x},${y}`).join(" ")} 100,100`}
                fill="url(#trend-fill)"
              />
              <polyline
                points={points.map(([x, y]) => `${x},${y}`).join(" ")}
                fill="none"
                stroke="#a897ff"
                strokeWidth="2"
                vectorEffect="non-scaling-stroke"
              />
            </svg>
          )}
          {series.length >= 2 &&
            points.map(([x, y], i) => (
              <span
                key={series[i]!.id}
                title={`${when(series[i]!.created_at)}: ${values[i]} findings`}
                className={cx(
                  "absolute size-2 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink-900",
                  i === points.length - 1 ? "bg-accent-soft shadow-[0_0_10px_#a897ff]" : "bg-ink-600",
                )}
                style={{ left: `${x}%`, top: `${y}%` }}
              />
            ))}
        </div>
        <div className="grid w-40 content-center gap-2 text-[12.5px]">
          <div className="flex items-baseline justify-between">
            <span className="text-muted">New</span>
            <span className="font-mono font-semibold text-[#ff8a3d] tabular">+{changes.new}</span>
          </div>
          <div className="flex items-baseline justify-between">
            <span className="text-muted">Recurring</span>
            <span className="font-mono font-semibold tabular">{changes.recurring}</span>
          </div>
          <div className="flex items-baseline justify-between">
            <span className="text-muted">Resolved</span>
            <span className="font-mono font-semibold text-signal tabular">−{changes.resolved}</span>
          </div>
          {series.length > 1 && (
            <div className="mt-1 flex items-center gap-1.5 border-t border-line pt-2 text-[12px]">
              {delta <= 0 ? (
                <TrendingDown className="size-3.5 text-signal" />
              ) : (
                <TrendingUp className="size-3.5 text-[#ff8a3d]" />
              )}
              <span className={delta <= 0 ? "text-signal" : "text-[#ff8a3d]"}>
                {delta === 0 ? "no change" : `${delta > 0 ? "+" : ""}${delta} since last audit`}
              </span>
            </div>
          )}
        </div>
      </div>
    </Card>
  );
}

function Severities({ report }: { report: Report }) {
  const active = report.findings.filter((f) => f.verification_status !== "rejected");
  const total = Math.max(active.length, 1);
  const counts = SEVERITIES.map((severity) => ({
    severity,
    count: active.filter((f) => f.severity === severity).length,
    confirmed: active.filter((f) => f.severity === severity && f.verification_status === "confirmed").length,
  }));
  return (
    <div>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-ink-800">
        {counts.map(({ severity, count }) => (
          <span
            key={severity}
            className={cx("h-full", SEVERITY_DOT[severity])}
            style={{ width: `${(count / total) * 100}%` }}
          />
        ))}
      </div>
      <div className="mt-4 space-y-1">
        {counts.map(({ severity, count, confirmed }) => (
          <button
            key={severity}
            type="button"
            onClick={() => navigate("findings", { severity })}
            className="grid w-full grid-cols-[1fr_auto_auto] items-center gap-3 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-ink-850"
          >
            <span className="flex items-center gap-2 text-muted capitalize">
              <span className={cx("size-2 rounded-full", SEVERITY_DOT[severity])} />
              {severity}
            </span>
            <span className="font-mono text-[11px] text-dim">
              {count > 0 ? `${confirmed} confirmed` : ""}
            </span>
            <span
              className="w-8 text-right font-mono font-semibold tabular"
              style={{ color: count ? SEVERITY_HEX[severity] : undefined }}
            >
              {count}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function Overview() {
  const { report, scans, loading, error } = useAudit();
  if (scans === null) return <LoadingPage />;
  if (scans.length === 0 || (!report && !loading && !error)) return <Welcome />;
  if (error && !report) return <ErrorNote>{error}</ErrorNote>;
  if (!report) return <LoadingPage />;

  const active = report.findings.filter((f) => f.verification_status !== "rejected").sort(bySeverity);
  const name = report.root.split(/[\\/]/).filter(Boolean).pop() ?? report.root;
  const verdict = VERDICT[report.gate.verdict];
  const routes = report.context?.routes ?? [];
  const unguarded = routes.filter((r) => !r.guards.length && !r.tags.includes("public-by-design")).length;
  const severe = active.filter((f) => f.severity === "critical" || f.severity === "high").length;
  const blocking = active.filter(
    (f) => (f.severity === "critical" || f.severity === "high") && f.verification_status === "confirmed",
  );

  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <div className="mb-1.5 flex items-center gap-2 font-mono text-[10.5px] tracking-[0.14em] text-dim uppercase">
            <GitCommitHorizontal className="size-3.5" />
            {report.revision.commit
              ? `${(report.revision.ref ?? "").replace("refs/heads/", "")} @ ${report.revision.commit.slice(0, 12)}`
              : "not a git repository"}
            <span>·</span>
            {when(report.finished_at)}
          </div>
          <h1 className="text-[26px] font-semibold tracking-[-0.03em]">{name}</h1>
          <p className="mt-0.5 font-mono text-[12px] text-muted">
            {report.manifest.files.toLocaleString()} files · {bytes(report.manifest.bytes)} ·{" "}
            {Object.keys(report.inventory.languages).join(", ") || "no recognized languages"}
          </p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => navigate("command")}>
            <Radar className="size-4" /> Command center
          </Button>
          <Button variant="primary" onClick={() => navigate("chat")}>
            <MessagesSquare className="size-4" /> Ask about this audit
          </Button>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
        <section
          className="relative overflow-hidden rounded-2xl border p-6"
          style={{
            borderColor: `${verdict.hex}55`,
            background: `radial-gradient(120% 90% at 0% 0%, ${verdict.hex}1c, transparent 60%), var(--color-ink-900)`,
          }}
        >
          <div className="bg-grid pointer-events-none absolute inset-0 opacity-50" />
          <div className="relative">
            <div className="font-mono text-[10.5px] tracking-[0.16em] text-dim uppercase">
              Release verdict
            </div>
            <div
              className="text-glow mt-1 text-[30px] font-semibold tracking-[-0.03em]"
              style={{ color: verdict.hex }}
            >
              {verdict.label}
            </div>
            <ul className="mt-3 space-y-1.5 text-[12.5px] text-muted">
              {report.gate.reasons.map((reason) => (
                <li key={reason} className="flex gap-2">
                  <span
                    className="mt-[7px] size-1 shrink-0 rounded-full"
                    style={{ background: verdict.hex }}
                  />
                  {reason}
                </li>
              ))}
            </ul>
            {blocking.length > 0 && (
              <div className="mt-5">
                <div className="mb-2 font-mono text-[10.5px] tracking-[0.14em] text-dim uppercase">
                  What decides it
                </div>
                <ul className="space-y-1.5">
                  {blocking.slice(0, 4).map((finding) => (
                    <li key={finding.finding_id}>
                      <button
                        type="button"
                        onClick={() => navigate("findings", { finding: finding.finding_id })}
                        className="flex w-full items-center gap-2.5 rounded-lg border border-line bg-ink-950/50 px-2.5 py-2 text-left transition-colors hover:border-line-strong"
                      >
                        <span
                          className="size-1.5 shrink-0 rounded-full"
                          style={{ background: SEVERITY_HEX[finding.severity] }}
                        />
                        <span className="min-w-0 flex-1 truncate text-[12.5px]">{finding.title}</span>
                        <span className="shrink-0 font-mono text-[10.5px] text-dim">{location(finding)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
                {blocking.length > 4 && (
                  <button
                    type="button"
                    onClick={() => navigate("findings")}
                    className="mt-2 text-[12px] text-accent-soft hover:underline"
                  >
                    and {blocking.length - 4} more
                  </button>
                )}
              </div>
            )}
            {report.coverage_gaps.length > 0 && (
              <button
                type="button"
                onClick={() => navigate("settings")}
                className="mt-4 rounded-lg border border-[#f5c451]/25 bg-[#f5c451]/[0.06] px-2.5 py-1.5 text-left text-[12px] text-[#f7d687]"
              >
                {report.coverage_gaps.length} coverage gap(s) — see Environment
              </button>
            )}
          </div>
        </section>
        <div className="grid content-start gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Stat
            label="Findings"
            value={active.length}
            hint="active, not rejected"
            onClick={() => navigate("findings")}
          />
          <Stat
            label="Critical + high"
            value={severe}
            tone={severe ? "text-[#ff8a3d]" : "text-signal"}
            hint="most severe"
            onClick={() => navigate("findings", { severity: "critical" })}
          />
          <Stat
            label="Routes"
            value={routes.length}
            hint={report.context?.frameworks.map((f) => f.name).join(", ") || "no framework"}
            onClick={() => navigate("surface")}
          />
          <Stat
            label="Without a guard"
            value={unguarded}
            tone={unguarded ? "text-[#f5c451]" : "text-signal"}
            hint="reachable unauthenticated"
            onClick={() => navigate("surface", { unguarded: "1" })}
          />
          <div className="sm:col-span-2 xl:col-span-4">
            <Trend report={report} scans={scans} />
          </div>
        </div>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <Card
          title="Most severe findings"
          icon={<FileCheck2 />}
          className="lg:col-span-2"
          padded={false}
          action={
            <Button size="sm" variant="ghost" onClick={() => navigate("findings")}>
              All findings <ArrowRight className="size-3.5" />
            </Button>
          }
        >
          {active.length === 0 ? (
            <p className="p-4 text-muted">
              No findings within this audit's scope. That is not a certification.
            </p>
          ) : (
            <ul className="divide-y divide-line">
              {active.slice(0, 7).map((finding, index) => (
                <li key={finding.finding_id}>
                  <button
                    type="button"
                    onClick={() => navigate("findings", { finding: finding.finding_id })}
                    className="grid w-full grid-cols-[2.25rem_4.75rem_1fr_auto] items-center gap-3 px-4 py-2.5 text-left transition-colors hover:bg-ink-850"
                  >
                    <span className="font-mono text-[11px] text-dim">F{index + 1}</span>
                    <SeverityBadge severity={finding.severity} />
                    <span className="min-w-0">
                      <span className="block truncate">{finding.title}</span>
                      <span className="block truncate font-mono text-[11px] text-dim">
                        {location(finding)}
                      </span>
                    </span>
                    <StatusText status={finding.verification_status} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <div className="grid content-start gap-5">
          <Card title="By severity" icon={<Network />}>
            <Severities report={report} />
          </Card>
          <Card title="Analyzers" icon={<ScanLine />} padded={false}>
            <ul className="divide-y divide-line">
              {report.tools.map((tool) => {
                const longest = Math.max(1, ...report.tools.map((t) => t.duration_ms));
                return (
                  <li key={tool.name} className="px-4 py-2">
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-medium">{tool.name}</span>
                      <span
                        className={cx(
                          "font-mono text-[11.5px] tabular",
                          tool.status === "ok" ? "text-muted" : "text-[#f7d687]",
                        )}
                      >
                        {tool.status === "ok"
                          ? `${tool.findings} · ${duration(tool.duration_ms)}`
                          : tool.status}
                      </span>
                    </div>
                    <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-ink-800">
                      <div
                        className={cx(
                          "h-full rounded-full",
                          tool.status === "ok" ? "bg-cyan/60" : "bg-[#f5c451]/60",
                        )}
                        style={{ width: `${Math.max(2, (tool.duration_ms / longest) * 100)}%` }}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
