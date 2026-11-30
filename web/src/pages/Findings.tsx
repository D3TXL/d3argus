import { MessagesSquare, Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import type { Evidence, Finding, Severity, Status } from "../api";
import {
  Button,
  Code,
  Empty,
  LoadingPage,
  PageHeader,
  SEVERITIES,
  SeverityBadge,
  StatusText,
  cx,
  inputClass,
  onActivate,
} from "../components/ui";
import { bySeverity, location, source } from "../format";
import { navigate, useAudit, usePlace } from "../state";

const STATUSES: Status[] = ["confirmed", "probable", "needs_review", "rejected"];

function EvidenceBlock({ evidence }: { evidence: Evidence }) {
  switch (evidence.kind) {
    case "code_span":
      return <Code text={evidence.quote} startLine={evidence.start_line} path={evidence.path} />;
    case "dependency":
      return (
        <div className="rounded-lg border border-line bg-ink-925 px-3 py-2 font-mono text-[12.5px]">
          {evidence.package} {evidence.version} <span className="text-dim">({evidence.ecosystem})</span>
          <div className="text-muted">
            {evidence.advisory_id} · {evidence.advisory_source} · {evidence.manifest_path}
          </div>
        </div>
      );
    case "absence":
      return (
        <div className="rounded-md border border-dashed border-[#f5c451]/30 px-3 py-2 text-[12.5px]">
          <span className="text-[#f7d687]">Not found:</span> {evidence.control}
          <ul className="mt-1 list-disc pl-5 text-muted">
            {evidence.searched.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      );
    case "config":
      return (
        <div className="font-mono text-[12.5px] text-muted">
          {evidence.path} → {evidence.key_path}
        </div>
      );
    case "scanner_result":
      return (
        <div className="font-mono text-[12px] text-dim">
          {evidence.tool} {evidence.tool_version} · {evidence.rule_id}
        </div>
      );
  }
}

function Detail({ finding, shortId, onClose }: { finding: Finding; shortId?: string; onClose: () => void }) {
  const [level, setLevel] = useState<"beginner" | "professional">("beginner");
  return (
    <>
      <div aria-hidden="true" className="fixed inset-0 z-10 bg-black/40" onClick={onClose} />
      <aside
        aria-label="Finding details"
        onKeyDown={(event) => event.key === "Escape" && onClose()}
        className="scroll-thin fixed inset-y-0 right-0 z-20 w-full max-w-2xl overflow-y-auto border-l border-line bg-ink-900 shadow-[-24px_0_48px_-16px_rgb(0_0_0/0.6)]"
      >
        <div className="sticky top-0 flex items-start justify-between gap-3 border-b border-line bg-ink-900/95 px-5 py-4 backdrop-blur">
          <div className="min-w-0">
            <div className="mb-1.5 flex items-center gap-2">
              <SeverityBadge severity={finding.severity} />
              <StatusText status={finding.verification_status} />
              <span className="text-[12px] text-dim">· {finding.confidence} confidence</span>
            </div>
            <h2 className="text-[15px] font-semibold leading-snug">{finding.title}</h2>
            <p className="mt-0.5 font-mono text-[12px] text-muted">{location(finding)}</p>
          </div>
          <Button size="sm" variant="ghost" aria-label="Close details" onClick={onClose} autoFocus>
            <X className="size-4" />
          </Button>
        </div>

        <div className="space-y-5 px-5 py-4">
          {finding.risk_acceptance && (
            <p className="rounded-lg border border-line bg-ink-925/60 px-3 py-2 text-[12.5px] text-muted">
              <span className="font-medium text-fg">Accepted risk</span> ({finding.risk_acceptance.scope},
              until {finding.risk_acceptance.expires_at?.slice(0, 10) ?? "revoked"}):{" "}
              {finding.risk_acceptance.reason}
            </p>
          )}
          {finding.verification_status === "needs_review" && (
            <p className="rounded-md border border-[#f5c451]/25 bg-[#f5c451]/[0.05] px-3 py-2 text-[12.5px] text-[#f7e2ae]">
              Unconfirmed: this is a hypothesis that needs a human look. It can ask for review; it can never
              block a release on its own.
            </p>
          )}
          <section>
            <h3 className="mb-1.5 text-[12px] font-semibold uppercase tracking-wide text-dim">
              What was found
            </h3>
            <p className="whitespace-pre-line leading-relaxed">{finding.description}</p>
            {finding.impact && <p className="mt-2 text-muted">Impact: {finding.impact}</p>}
          </section>
          <section className="space-y-2">
            <h3 className="text-[12px] font-semibold uppercase tracking-wide text-dim">Evidence</h3>
            {finding.evidence.map((evidence, index) => (
              <EvidenceBlock key={index} evidence={evidence} />
            ))}
          </section>
          {finding.remediation && (
            <section>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-[12px] font-semibold uppercase tracking-wide text-dim">How to fix it</h3>
                <div
                  role="tablist"
                  className="flex rounded-lg bg-ink-925 p-0.5 ring-1 ring-line ring-inset text-[12px]"
                >
                  {(["beginner", "professional"] as const).map((value) => (
                    <button
                      key={value}
                      role="tab"
                      type="button"
                      aria-selected={level === value}
                      onClick={() => setLevel(value)}
                      className={cx(
                        "rounded px-2 py-0.5 capitalize",
                        level === value ? "bg-ink-700 text-fg" : "text-muted hover:text-fg",
                      )}
                    >
                      {value}
                    </button>
                  ))}
                </div>
              </div>
              <p className="leading-relaxed">{finding.remediation[level]}</p>
              {finding.remediation.acceptance_criteria.length > 0 && (
                <ul className="mt-2 space-y-1 text-muted">
                  {finding.remediation.acceptance_criteria.map((item) => (
                    <li key={item}>✓ {item}</li>
                  ))}
                </ul>
              )}
            </section>
          )}
          <section className="grid grid-cols-2 gap-3 text-[12.5px]">
            {[
              ["Category", finding.category.replace("_", " ")],
              ["Source", source(finding)],
              ["CWE", finding.cwe.join(", ") || "—"],
              ["OWASP", finding.owasp.join(", ") || "—"],
              ["Advisories", finding.cve.join(", ") || "—"],
              ["Lifecycle", finding.lifecycle_status],
            ].map(([label, value]) => (
              <div key={label}>
                <div className="text-dim">{label}</div>
                <div>{value}</div>
              </div>
            ))}
            <div className="col-span-2">
              <div className="text-dim">Fingerprint</div>
              <div className="break-all font-mono text-[11.5px] text-muted">{finding.fingerprint}</div>
            </div>
          </section>
          <Button
            variant="primary"
            onClick={() =>
              navigate("chat", {
                ask: `Explain ${shortId ? `[${shortId}]` : `"${finding.title}"`}: is it exploitable here, and what is the smallest safe fix?`,
              })
            }
          >
            <MessagesSquare className="size-4" /> Ask about this finding
          </Button>
        </div>
      </aside>
    </>
  );
}

export function Findings() {
  const { report, loading } = useAudit();
  const { params } = usePlace();
  const [severity, setSeverity] = useState<Severity | "all">((params.get("severity") as Severity) ?? "all");
  const [status, setStatus] = useState<Status | "active">("active");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(params.get("finding"));

  const ordered = useMemo(() => [...(report?.findings ?? [])].sort(bySeverity), [report]);
  // Same numbering as the chat context (F1 = most severe active finding).
  const shortIds = useMemo(() => {
    const ids = new Map<string, string>();
    ordered
      .filter((f) => f.verification_status !== "rejected")
      .forEach((f, i) => ids.set(f.finding_id, `F${i + 1}`));
    return ids;
  }, [ordered]);

  if (!report)
    return loading ? <LoadingPage /> : <Empty title="No audit selected">Run an audit first.</Empty>;

  const needle = query.trim().toLowerCase();
  const shown = ordered.filter(
    (f) =>
      (severity === "all" || f.severity === severity) &&
      (status === "active" ? f.verification_status !== "rejected" : f.verification_status === status) &&
      (!needle ||
        `${f.title} ${location(f)} ${f.category} ${f.cwe.join(" ")}`.toLowerCase().includes(needle)),
  );
  const selected = report.findings.find((f) => f.finding_id === open);

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Findings"
        subtitle={`${shown.length} of ${report.findings.length} shown`}
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-dim" />
          <input
            aria-label="Search findings"
            className={cx(inputClass, "w-64 pl-8")}
            placeholder="Search title, file, CWE…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <select
          aria-label="Severity"
          className={cx(inputClass, "w-36")}
          value={severity}
          onChange={(event) => setSeverity(event.target.value as Severity | "all")}
        >
          <option value="all">All severities</option>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select
          aria-label="Status"
          className={cx(inputClass, "w-40")}
          value={status}
          onChange={(event) => setStatus(event.target.value as Status | "active")}
        >
          <option value="active">Active (not rejected)</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </select>
      </div>

      {shown.length === 0 ? (
        <Empty title="Nothing matches these filters" />
      ) : (
        <div className="panel overflow-hidden">
          <table className="w-full table-fixed text-left">
            <thead className="text-[12px] text-dim">
              <tr className="border-b border-line">
                <th className="w-24 px-4 py-2 font-medium">Severity</th>
                <th className="w-28 px-2 py-2 font-medium">Status</th>
                <th className="px-2 py-2 font-medium">Finding</th>
                <th className="w-32 px-4 py-2 font-medium">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {shown.map((finding) => (
                <tr
                  key={finding.finding_id}
                  tabIndex={0}
                  onClick={() => setOpen(finding.finding_id)}
                  onKeyDown={onActivate(() => setOpen(finding.finding_id))}
                  className={cx(
                    "cursor-pointer hover:bg-ink-850",
                    open === finding.finding_id && "bg-ink-850",
                  )}
                >
                  <td className="px-4 py-2.5">
                    <SeverityBadge severity={finding.severity} />
                  </td>
                  <td className="px-2 py-2.5">
                    {finding.lifecycle_status === "accepted_risk" ? (
                      <span className="text-[12.5px] text-dim">accepted risk</span>
                    ) : (
                      <StatusText status={finding.verification_status} />
                    )}
                  </td>
                  <td className="min-w-0 px-2 py-2.5">
                    <span className="block truncate">
                      {shortIds.get(finding.finding_id) && (
                        <span className="mr-1.5 font-mono text-[11.5px] text-dim">
                          {shortIds.get(finding.finding_id)}
                        </span>
                      )}
                      {finding.title}
                    </span>
                    <span className="block truncate font-mono text-[11.5px] text-dim">
                      {location(finding)}
                    </span>
                  </td>
                  <td className="truncate px-4 py-2.5 text-muted">{source(finding)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && (
        <Detail
          finding={selected}
          shortId={shortIds.get(selected.finding_id)}
          onClose={() => setOpen(null)}
        />
      )}
    </>
  );
}
