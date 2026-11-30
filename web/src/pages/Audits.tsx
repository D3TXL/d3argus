import { FolderOpen, History, Play, Trash2, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { Operation } from "../components/Operation";
import { useToast } from "../components/Toaster";
import {
  Button,
  Card,
  Checkbox,
  Empty,
  ErrorNote,
  Field,
  Kbd,
  PageHeader,
  Skeleton,
  VerdictBadge,
  cx,
  inputClass,
} from "../components/ui";
import { canChooseFolder, chooseFolder } from "../desktop";
import { when } from "../format";
import { navigate, useAudit, useLive } from "../state";

const RECENT = "d3argus.recent-paths";

export function NewAudit({ autoFocus = false }: { autoFocus?: boolean }) {
  const { scans } = useAudit();
  const live = useLive();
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
  const [picker, setPicker] = useState(canChooseFolder);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (autoFocus) input.current?.focus();
    // The desktop bridge is injected after the page loads.
    const ready = () => setPicker(canChooseFolder());
    window.addEventListener("pywebviewready", ready);
    return () => window.removeEventListener("pywebviewready", ready);
  }, [autoFocus]);

  async function start() {
    const ok = await live.start({ path, authorized, history, update_advisories: advisories });
    if (ok)
      localStorage.setItem(RECENT, JSON.stringify([path, ...recent.filter((p) => p !== path)].slice(0, 6)));
  }

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void start();
      }}
    >
      <Field
        label="Repository folder"
        hint="A local folder. It is copied to a private snapshot and only read."
      >
        <div className="flex gap-2">
          <input
            ref={input}
            className={cx(inputClass, "h-9 min-w-0 flex-1 font-mono text-[12.5px]")}
            value={path}
            onChange={(event) => setPath(event.target.value)}
            placeholder="~/code/my-app"
            list="recent-paths"
            spellCheck={false}
            required
          />
          {picker && (
            <Button
              className="h-9"
              onClick={() =>
                void chooseFolder().then((chosen) => {
                  if (chosen) setPath(chosen);
                })
              }
            >
              <FolderOpen className="size-4" /> Choose…
            </Button>
          )}
        </div>
        <datalist id="recent-paths">
          {recent.map((p) => (
            <option key={p} value={p} />
          ))}
        </datalist>
      </Field>
      <div className="space-y-2.5">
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
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="lg" variant="primary" disabled={!authorized || !path || live.running}>
          <Play className="size-4" fill="currentColor" />
          {live.running ? "Audit running…" : "Run audit"}
        </Button>
        <span className="text-[11.5px] text-dim">
          Nothing from the repository is executed: no hooks, installs or scripts.
        </span>
      </div>
      {live.error && !live.root && <ErrorNote>{live.error}</ErrorNote>}
    </form>
  );
}

export function Audits() {
  const { scans, refresh, select } = useAudit();
  const live = useLive();
  const toast = useToast();
  const [error, setError] = useState<string | null>(null);

  async function remove(id: string) {
    if (!window.confirm("Delete this audit and its findings from this machine? This cannot be undone."))
      return;
    try {
      await api("DELETE", `/api/scans/${id}`);
      await refresh();
      toast({
        title: "Audit deleted",
        body: "Its findings were removed from this machine.",
        tone: "success",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Audits"
        subtitle="Point d3argus at a folder. Every analyzer reports live as it works."
        actions={
          live.root && !live.running ? (
            <Button variant="ghost" onClick={live.dismiss}>
              Clear live view
            </Button>
          ) : undefined
        }
      />
      {live.root && (
        <div className="mb-5">
          <Operation />
        </div>
      )}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <Card title="New audit" icon={<Play />} action={<Kbd>⌘N</Kbd>}>
          <NewAudit autoFocus={!live.root} />
        </Card>
        <Card title="History" icon={<History />} padded={false}>
          {error && (
            <div className="p-4">
              <ErrorNote>{error}</ErrorNote>
            </div>
          )}
          {scans === null ? (
            <div className="space-y-2 p-4">
              <Skeleton className="h-9" />
              <Skeleton className="h-9" />
              <Skeleton className="h-9" />
            </div>
          ) : scans.length === 0 ? (
            <div className="p-4">
              <Empty title="No audits yet">Your audits appear here, newest first.</Empty>
            </div>
          ) : (
            <table className="w-full text-left">
              <thead className="text-[11px] tracking-[0.06em] text-dim uppercase">
                <tr className="border-b border-line">
                  <th className="px-4 py-2 font-medium">Repository</th>
                  <th className="px-3 py-2 font-medium">When</th>
                  <th className="px-3 py-2 font-medium">Verdict</th>
                  <th className="px-3 py-2 text-right font-medium">Findings</th>
                  <th className="w-10" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {scans.map((scan) => (
                  <tr key={scan.id} className="group transition-colors hover:bg-ink-850">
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
                        <span className="block font-mono text-[11px] text-dim">{scan.id.slice(0, 8)}</span>
                      </button>
                    </td>
                    <td className="px-3 py-2 text-[12.5px] text-muted">{when(scan.created_at)}</td>
                    <td className="px-3 py-2">
                      {scan.verdict ? (
                        <VerdictBadge verdict={scan.verdict} />
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[12px] text-muted">
                          <XCircle className="size-3.5" /> {scan.state}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-[12.5px] tabular">{scan.findings}</td>
                    <td className="px-2 py-2">
                      <Button
                        size="sm"
                        variant="ghost"
                        className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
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
