import { ChevronRight, ShieldAlert, ShieldCheck } from "lucide-react";
import { Fragment, useState } from "react";
import type { Route } from "../api";
import {
  Card,
  Checkbox,
  Empty,
  LoadingPage,
  PageHeader,
  SeverityBadge,
  cx,
  onActivate,
} from "../components/ui";
import { navigate, useAudit, usePlace } from "../state";

const METHOD: Record<string, string> = {
  GET: "text-sky-300",
  POST: "text-signal",
  PUT: "text-[#f7d687]",
  PATCH: "text-[#f7d687]",
  DELETE: "text-[#ff8ea2]",
  ANY: "text-violet-300",
};

function GuardCell({ route }: { route: Route }) {
  if (route.tags.includes("webhook") && !route.guards.length) {
    return route.signature_check ? (
      <span className="inline-flex items-center gap-1 text-signal">
        <ShieldCheck className="size-3.5" /> signature check
      </span>
    ) : (
      <span className="inline-flex items-center gap-1 text-[#f7d687]">
        <ShieldAlert className="size-3.5" /> no signature check
      </span>
    );
  }
  if (!route.guards.length) {
    return route.tags.includes("public-by-design") ? (
      <span className="text-dim">public</span>
    ) : (
      <span className="inline-flex items-center gap-1 text-[#f7d687]">
        <ShieldAlert className="size-3.5" /> none found
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-signal">
      <ShieldCheck className="size-3.5" />
      <span className="truncate">
        {route.guards
          .map((g) => g.name.split("/").pop())
          .slice(0, 2)
          .join(", ")}
      </span>
    </span>
  );
}

export function Surface() {
  const { report, loading } = useAudit();
  const { params } = usePlace();
  const [onlyUnguarded, setOnlyUnguarded] = useState(params.get("unguarded") === "1");
  const [open, setOpen] = useState<number | null>(null);

  if (!report) return loading ? <LoadingPage /> : <Empty title="No audit selected" />;
  const context = report.context;
  if (!context) return <Empty title="The context engine did not run for this audit" />;
  const routes = context.routes
    .map((route, index) => ({ route, index }))
    .filter(
      ({ route }) => !onlyUnguarded || (!route.guards.length && !route.tags.includes("public-by-design")),
    );

  const related = (route: Route) =>
    report.findings.filter(
      (f) =>
        f.verification_status !== "rejected" &&
        f.sources.some((s) => s.tool === "d3argus-context") &&
        f.locations.some((l) => l.path === route.handler.path) &&
        f.title.includes(
          route.framework === "nextjs-action"
            ? `Server action ${route.handler.symbol ?? ""}`
            : `${route.method} ${route.path}`,
        ),
    );

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Attack surface"
        subtitle={`${context.routes.length} routes in ${context.frameworks.map((f) => f.name).join(", ") || "no supported framework"} · recovered by parsing, nothing executed`}
        actions={
          <Checkbox checked={onlyUnguarded} onChange={setOnlyUnguarded}>
            Only routes without a guard
          </Checkbox>
        }
      />
      {routes.length === 0 ? (
        <Empty title={onlyUnguarded ? "Every route has a guard or is public by design" : "No routes found"} />
      ) : (
        <Card padded={false}>
          <table className="w-full table-fixed text-left">
            <thead className="text-[12px] text-dim">
              <tr className="border-b border-line">
                <th className="w-8" />
                <th className="w-20 px-2 py-2 font-medium">Method</th>
                <th className="px-2 py-2 font-medium">Route</th>
                <th className="w-48 px-2 py-2 font-medium">Guard</th>
                <th className="w-48 px-2 py-2 font-medium">Data access</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {routes.map(({ route, index }) => {
                const expanded = open === index;
                const findings = related(route);
                return (
                  <Fragment key={index}>
                    <tr
                      tabIndex={0}
                      aria-expanded={expanded}
                      onClick={() => setOpen(expanded ? null : index)}
                      onKeyDown={onActivate(() => setOpen(expanded ? null : index))}
                      className="cursor-pointer hover:bg-ink-850"
                    >
                      <td className="pl-3">
                        <ChevronRight
                          className={cx("size-3.5 text-dim transition-transform", expanded && "rotate-90")}
                        />
                      </td>
                      <td
                        className={cx(
                          "px-2 py-2.5 font-mono text-[12px] font-semibold",
                          METHOD[route.method],
                        )}
                      >
                        {route.method}
                      </td>
                      <td className="min-w-0 px-2 py-2.5">
                        <span className="block truncate font-mono text-[12.5px]">
                          {route.framework === "nextjs-action"
                            ? `action ${route.handler.symbol}`
                            : route.path}
                        </span>
                        <span className="flex flex-wrap gap-1 pt-0.5">
                          {route.tags
                            .filter((t) => ["admin", "payments", "webhook", "destructive"].includes(t))
                            .map((tag) => (
                              <span key={tag} className="rounded bg-ink-800 px-1.5 text-[11px] text-muted">
                                {tag}
                              </span>
                            ))}
                          {findings.length > 0 && (
                            <span className="rounded bg-[#f5c451]/10 px-1.5 text-[11px] text-[#f7d687]">
                              {findings.length} to review
                            </span>
                          )}
                        </span>
                      </td>
                      <td className="px-2 py-2.5 text-[12.5px]">
                        <GuardCell route={route} />
                      </td>
                      <td className="truncate px-2 py-2.5 font-mono text-[12px] text-muted">
                        {route.data_access.length
                          ? route.data_access
                              .slice(0, 2)
                              .map((a) =>
                                a.kind === "raw_sql"
                                  ? `raw SQL (${a.operation})`
                                  : `${a.model ?? "?"}.${a.operation}`,
                              )
                              .join(", ")
                          : "—"}
                      </td>
                    </tr>
                    {expanded && (
                      <tr className="bg-ink-925/70">
                        <td />
                        <td colSpan={4} className="space-y-3 px-2 pb-4 pt-1 text-[12.5px]">
                          <div className="font-mono text-dim">
                            handler {route.handler.symbol ?? ""} · {route.handler.path}:{route.handler.line} ·{" "}
                            {route.framework}
                          </div>
                          <div className="grid gap-4 md:grid-cols-2">
                            <div>
                              <div className="mb-1 font-medium">Guards on the way to the handler</div>
                              {route.guards.length === 0 ? (
                                <p className="text-muted">
                                  None found. A check inside a helper the parser does not follow would not
                                  show here.
                                </p>
                              ) : (
                                <ul className="space-y-1">
                                  {route.guards.map((g, i) => (
                                    <li key={i} className="font-mono text-[12px]">
                                      <span className="text-signal">{g.name}</span>{" "}
                                      <span className="text-dim">
                                        {g.kind}
                                        {g.inferred ? ", inferred from matcher" : ""} · {g.ref.path}:
                                        {g.ref.line}
                                      </span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                            <div>
                              <div className="mb-1 font-medium">Data access</div>
                              {route.data_access.length === 0 ? (
                                <p className="text-muted">None seen in the handler.</p>
                              ) : (
                                <ul className="space-y-1">
                                  {route.data_access.map((a, i) => (
                                    <li key={i} className="font-mono text-[12px]">
                                      {a.model ? `${a.model}.` : ""}
                                      {a.operation}
                                      <span className="text-dim">
                                        {a.filters.length ? ` where ${a.filters.join(", ")}` : ""} · line{" "}
                                        {a.ref.line}
                                      </span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          </div>
                          {findings.length > 0 && (
                            <div className="space-y-1">
                              <div className="font-medium">Review items</div>
                              {findings.map((f) => (
                                <button
                                  key={f.finding_id}
                                  type="button"
                                  onClick={() => navigate("findings", { finding: f.finding_id })}
                                  className="flex w-full items-center gap-2 rounded px-1 py-1 text-left hover:bg-ink-850"
                                >
                                  <SeverityBadge severity={f.severity} />
                                  <span className="truncate">{f.title}</span>
                                </button>
                              ))}
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
