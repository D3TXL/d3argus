import { ArrowRight, MessagesSquare } from "lucide-react";
import type { Report } from "../api";
import {
  Button,
  Card,
  ErrorNote,
  PageHeader,
  SEVERITIES,
  SEVERITY_DOT,
  SeverityBadge,
  Spinner,
  StatusText,
  VerdictBadge,
  cx,
} from "../components/ui";
import { bySeverity, bytes, duration, location, when } from "../format";
import { navigate, useAudit } from "../state";
import { NewAudit } from "./Audits";

function Severities({ report }: { report: Report }) {
  const active = report.findings.filter((f) => f.verification_status !== "rejected");
  const total = Math.max(active.length, 1);
  return (
    <div className="space-y-2.5">
      {SEVERITIES.map((severity) => {
        const count = active.filter((f) => f.severity === severity).length;
        const confirmed = active.filter(
          (f) => f.severity === severity && f.verification_status === "confirmed",
        ).length;
        return (
          <button
            key={severity}
            type="button"
            onClick={() => navigate("findings", { severity })}
            className="grid w-full grid-cols-[5rem_1fr_4.5rem] items-center gap-3 rounded text-left hover:bg-ink-850"
          >
            <span className="flex items-center gap-2 capitalize text-muted">
              <span className={cx("size-2 rounded-full", SEVERITY_DOT[severity])} />
              {severity}
            </span>
            <span className="h-1.5 overflow-hidden rounded-full bg-ink-800">
              <span
                className={cx("block h-full rounded-full", SEVERITY_DOT[severity])}
                style={{ width: `${(count / total) * 100}%` }}
              />
            </span>
            <span className="text-right tabular-nums">
              {count}
              {count > 0 && <span className="text-dim"> · {confirmed} conf.</span>}
            </span>
          </button>
        );
      })}
    </div>
  );
}

function Surface({ report }: { report: Report }) {
  const routes = report.context?.routes ?? [];
  const publicRoutes = routes.filter((r) => !r.guards.length && r.tags.includes("public-by-design")).length;
  const unguarded = routes.filter((r) => !r.guards.length).length - publicRoutes;
  const frameworks = report.context?.frameworks.map((f) => f.name).join(", ");
  if (!report.context) return <p className="text-muted">The context engine did not run for this audit.</p>;
  return (
    <div className="grid grid-cols-3 gap-3">
      {[
        ["Routes", routes.length, "text-fg"],
        ["Without a guard", unguarded, unguarded ? "text-amber-200" : "text-emerald-300"],
        ["Public by design", publicRoutes, "text-muted"],
      ].map(([label, value, tone]) => (
        <button
          key={label as string}
          type="button"
          onClick={() => navigate("surface", label === "Without a guard" ? { unguarded: "1" } : {})}
          className="rounded-md border border-line bg-ink-950/40 px-3 py-2.5 text-left hover:border-ink-700"
        >
          <div className={cx("text-xl font-semibold tabular-nums", tone as string)}>{value}</div>
          <div className="text-[12px] text-muted">{label}</div>
        </button>
      ))}
      <p className="col-span-3 text-[12px] text-dim">
        {frameworks ? `Detected: ${frameworks}` : "No supported web framework detected."}
      </p>
    </div>
  );
}

export function Overview() {
  const { report, scans, loading, error } = useAudit();
  if (scans === null) return <Spinner />;
  if (scans.length === 0 || (!report && !loading && !error)) {
    return (
      <>
        <PageHeader
          title="Welcome to d3argus"
          subtitle="Audit a repository on this machine. Nothing is executed and nothing is uploaded."
        />
        <NewAudit />
      </>
    );
  }
  if (error && !report) return <ErrorNote>{error}</ErrorNote>;
  if (!report) return <Spinner />;

  const active = report.findings.filter((f) => f.verification_status !== "rejected").sort(bySeverity);
  const name = report.root.split(/[\\/]/).filter(Boolean).pop() ?? report.root;

  return (
    <>
      <PageHeader
        title={name}
        subtitle={
          <span className="font-mono text-[12px]">
            {report.revision.commit
              ? `${(report.revision.ref ?? "").replace("refs/heads/", "")} @ ${report.revision.commit.slice(0, 12)}`
              : "not a git repository"}{" "}
            · {report.manifest.files.toLocaleString()} files · {bytes(report.manifest.bytes)} ·{" "}
            {when(report.finished_at)}
          </span>
        }
        actions={
          <Button variant="primary" onClick={() => navigate("chat")}>
            <MessagesSquare className="size-4" /> Ask about this audit
          </Button>
        }
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Verdict" className="lg:col-span-1">
          <VerdictBadge verdict={report.gate.verdict} large />
          <ul className="mt-3 space-y-1 text-muted">
            {report.gate.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
          {report.coverage_gaps.length > 0 && (
            <p className="mt-3 text-[12px] text-amber-200/90">
              {report.coverage_gaps.length} coverage gap(s): see Environment.
            </p>
          )}
        </Card>
        <Card title="Findings by severity" className="lg:col-span-1">
          <Severities report={report} />
        </Card>
        <Card title="Attack surface" className="lg:col-span-1">
          <Surface report={report} />
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card
          title="Most severe findings"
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
              {active.slice(0, 7).map((finding) => (
                <li key={finding.finding_id}>
                  <button
                    type="button"
                    onClick={() => navigate("findings", { finding: finding.finding_id })}
                    className="grid w-full grid-cols-[5rem_1fr_auto] items-center gap-3 px-4 py-2.5 text-left hover:bg-ink-850"
                  >
                    <SeverityBadge severity={finding.severity} />
                    <span className="min-w-0">
                      <span className="block truncate">{finding.title}</span>
                      <span className="block truncate font-mono text-[11.5px] text-dim">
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
        <Card title="Scanners" padded={false}>
          <ul className="divide-y divide-line">
            {report.tools.map((tool) => (
              <li key={tool.name} className="flex items-center justify-between gap-3 px-4 py-2">
                <span>
                  <span className="font-medium">{tool.name}</span>
                  <span className="block text-[11.5px] text-dim">{tool.version ?? tool.detail ?? "—"}</span>
                </span>
                <span
                  className={cx(
                    "text-right text-[12.5px] tabular-nums",
                    tool.status === "ok" ? "text-muted" : "text-amber-200",
                  )}
                >
                  {tool.status === "ok" ? `${tool.findings} · ${duration(tool.duration_ms)}` : tool.status}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
