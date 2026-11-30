import { CheckCircle2, CircleDashed, Play, Trash2, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError, api, stream } from "../api";
import {
  Button,
  Card,
  Checkbox,
  Empty,
  ErrorNote,
  Field,
  PageHeader,
  Spinner,
  VerdictBadge,
  cx,
  inputClass,
} from "../components/ui";
import { when } from "../format";
import { navigate, useAudit } from "../state";

interface Step {
  stage: string;
  detail: string;
  at: number;
}

const RECENT = "d3argus.recent-paths";

export function NewAudit() {
  const { refresh, select, scans } = useAudit();
  const recent = Array.from(
    new Set([
      ...(JSON.parse(localStorage.getItem(RECENT) ?? "[]") as string[]),
      ...(scans ?? []).map((s) => s.root),
    ]),
  ).slice(0, 6);
  const [path, setPath] = useState(recent[0] ?? "");
  const [authorized, setAuthorized] = useState(false);
  const [history, setHistory] = useState(true);
  const [advisories, setAdvisories] = useState(false);
  const [steps, setSteps] = useState<Step[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ scan_id: string; verdict: string; findings: number } | null>(null);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );

  async function start() {
    setError(null);
    setSteps([]);
    setResult(null);
    setRunning(true);
    try {
      const { job_id } = await api<{ job_id: string }>("POST", "/api/audits", {
        path,
        authorized,
        history,
        update_advisories: advisories,
      });
      localStorage.setItem(RECENT, JSON.stringify([path, ...recent.filter((p) => p !== path)].slice(0, 6)));
      for await (const { event, data } of stream("GET", `/api/audits/${job_id}/events`)) {
        if (!mounted.current) return;
        if (event === "stage") setSteps((s) => [...s, data as unknown as Step]);
        if (event === "error") setError(String(data.message));
        if (event === "done") {
          const done = data as unknown as { scan_id: string; verdict: string; findings: number };
          setResult(done);
          await refresh();
          select(done.scan_id);
        }
      }
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : String(err));
    } finally {
      if (mounted.current) setRunning(false);
    }
  }

  return (
    <Card title="New audit">
      <div className="grid gap-5 md:grid-cols-[1fr_18rem]">
        <form
          className="space-y-3.5"
          onSubmit={(event) => {
            event.preventDefault();
            void start();
          }}
        >
          <Field
            label="Repository folder"
            hint="A local path, for example ~/code/my-app. Your home folder itself is refused."
          >
            <input
              className={cx(inputClass, "w-full font-mono")}
              value={path}
              onChange={(event) => setPath(event.target.value)}
              placeholder="~/code/my-app"
              list="recent-paths"
              spellCheck={false}
              required
            />
            <datalist id="recent-paths">
              {recent.map((p) => (
                <option key={p} value={p} />
              ))}
            </datalist>
          </Field>
          <div className="space-y-2">
            <Checkbox checked={authorized} onChange={setAuthorized}>
              I am allowed to audit this code
            </Checkbox>
            <Checkbox checked={history} onChange={setHistory}>
              Scan git history for secrets <span className="text-dim">(from a sanitized clone)</span>
            </Checkbox>
            <Checkbox checked={advisories} onChange={setAdvisories}>
              Download the latest advisory database first{" "}
              <span className="text-dim">(the only network access)</span>
            </Checkbox>
          </div>
          <Button type="submit" variant="primary" disabled={!authorized || !path || running}>
            {running ? <Spinner /> : <Play className="size-4" />}
            {running ? "Auditing…" : "Run audit"}
          </Button>
          {error && <ErrorNote>{error}</ErrorNote>}
        </form>

        <ol
          aria-live="polite"
          className="space-y-1.5 rounded-md border border-line bg-ink-950/50 p-3 text-[12.5px]"
        >
          {steps.length === 0 && !running && (
            <li className="text-dim">
              Progress appears here. The repository is copied to a private snapshot first; your files are only
              read.
            </li>
          )}
          {steps.map((step, index) => (
            <li key={`${step.stage}-${index}`} className="flex gap-2">
              <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-emerald-400" />
              <span>
                <span className="font-medium">{step.stage}</span>{" "}
                <span className="text-muted">{step.detail}</span>
              </span>
            </li>
          ))}
          {running && (
            <li className="flex items-center gap-2 text-muted">
              <CircleDashed className="size-3.5 animate-spin" /> working…
            </li>
          )}
          {result && (
            <li className="pt-1.5">
              <Button size="sm" variant="primary" onClick={() => navigate("overview")}>
                Open results
              </Button>
            </li>
          )}
        </ol>
      </div>
    </Card>
  );
}

export function Audits() {
  const { scans, refresh, select } = useAudit();
  const [error, setError] = useState<string | null>(null);

  async function remove(id: string) {
    if (!window.confirm("Delete this audit and its findings from this machine? This cannot be undone."))
      return;
    try {
      await api("DELETE", `/api/scans/${id}`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <>
      <PageHeader title="Audits" subtitle="Run a new audit or open an earlier one." />
      <NewAudit />
      <div className="mt-4">
        <Card title="History" padded={false}>
          {error && (
            <div className="p-4">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          {scans === null ? (
            <div className="p-4">
              <Spinner />
            </div>
          ) : scans.length === 0 ? (
            <div className="p-4">
              <Empty title="No audits yet" />
            </div>
          ) : (
            <table className="w-full text-left">
              <thead className="text-[12px] text-dim">
                <tr className="border-b border-line">
                  <th className="px-4 py-2 font-medium">Repository</th>
                  <th className="px-4 py-2 font-medium">Started</th>
                  <th className="px-4 py-2 font-medium">Verdict</th>
                  <th className="px-4 py-2 text-right font-medium">Findings</th>
                  <th className="w-10" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {scans.map((scan) => (
                  <tr key={scan.id} className="hover:bg-ink-850">
                    <td className="px-4 py-2">
                      <button
                        type="button"
                        disabled={!scan.verdict}
                        onClick={() => {
                          select(scan.id);
                          navigate("overview");
                        }}
                        className="text-left disabled:cursor-default"
                      >
                        <span className="block font-medium">{scan.name}</span>
                        <span className="block font-mono text-[11.5px] text-dim">{scan.id.slice(0, 8)}</span>
                      </button>
                    </td>
                    <td className="px-4 py-2 text-muted">{when(scan.created_at)}</td>
                    <td className="px-4 py-2">
                      {scan.verdict ? (
                        <VerdictBadge verdict={scan.verdict} />
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[12.5px] text-muted">
                          <XCircle className="size-3.5" /> {scan.state}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">{scan.findings}</td>
                    <td className="px-2 py-2">
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={`Delete audit ${scan.id.slice(0, 8)}`}
                        onClick={() => void remove(scan.id)}
                      >
                        <Trash2 className="size-3.5" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
