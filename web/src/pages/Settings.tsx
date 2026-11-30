import { CheckCircle2, CircleSlash } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Doctor } from "../api";
import { Card, ErrorNote, PageHeader, Spinner } from "../components/ui";
import { useAudit } from "../state";

export function Settings() {
  const [doctor, setDoctor] = useState<Doctor | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { report } = useAudit();
  useEffect(() => {
    api<Doctor>("GET", "/api/doctor")
      .then(setDoctor)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  return (
    <>
      <PageHeader
        eyebrow="System"
        title="Environment"
        subtitle="What d3argus found on this computer. Scanners are separate programs you install."
      />
      {error && <ErrorNote>{error}</ErrorNote>}
      {!doctor ? (
        <Spinner />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          <Card title="Scanners" padded={false}>
            <ul className="divide-y divide-line">
              {doctor.tools.map((tool) => (
                <li key={tool.name} className="flex items-center justify-between gap-3 px-4 py-2.5">
                  <span className="flex items-center gap-2">
                    {tool.installed ? (
                      <CheckCircle2 className="size-4 text-signal" />
                    ) : (
                      <CircleSlash className="size-4 text-dim" />
                    )}
                    <span>
                      <span className="font-medium">{tool.name}</span>
                      <span className="block font-mono text-[11.5px] text-dim">
                        {tool.executables.join(" or ")}
                      </span>
                    </span>
                  </span>
                  <span className="text-right text-[12.5px] text-muted">
                    {tool.installed ? tool.version : "not installed"}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="System">
            <dl className="space-y-2 text-[12.5px]">
              {[
                ["Python", doctor.python],
                ["Platform", doctor.platform],
                ["git", doctor.git ?? "not found (history scanning is off)"],
              ].map(([label, value]) => (
                <div key={label} className="grid grid-cols-[6rem_1fr] gap-2">
                  <dt className="text-dim">{label}</dt>
                  <dd className="font-mono">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
          {report && (report.coverage_gaps.length > 0 || report.limitations.length > 0) && (
            <Card title="Limits of the selected audit" className="md:col-span-2">
              {report.coverage_gaps.length > 0 && (
                <ul className="mb-3 space-y-1 text-[#f7d687]">
                  {report.coverage_gaps.map((gap) => (
                    <li key={gap}>{gap}</li>
                  ))}
                </ul>
              )}
              <ul className="list-disc space-y-1 pl-5 text-muted">
                {report.limitations.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      )}
    </>
  );
}
