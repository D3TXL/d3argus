import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, stream, type Report, type ScanSummary } from "./api";

// --- routing: a few pages, no dependency --------------------------------------------------------

export type Page =
  | "command"
  | "overview"
  | "audits"
  | "findings"
  | "surface"
  | "chat"
  | "models"
  | "activity"
  | "tools"
  | "settings";
export const PAGES: Page[] = [
  "command",
  "overview",
  "audits",
  "findings",
  "surface",
  "chat",
  "models",
  "activity",
  "tools",
  "settings",
];

export interface Place {
  page: Page;
  params: URLSearchParams;
}

function read(): Place {
  const name = window.location.pathname.replace(/^\/+|\/+$/g, "") || "overview";
  const page = (PAGES as string[]).includes(name) ? (name as Page) : "overview";
  return { page, params: new URLSearchParams(window.location.search) };
}

export function navigate(page: Page, params: Record<string, string | undefined> = {}): void {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) query.set(key, value);
  const search = query.toString();
  history.pushState(null, "", `/${page}${search ? `?${search}` : ""}`);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function usePlace(): Place {
  const [place, setPlace] = useState(read);
  useEffect(() => {
    const update = () => setPlace(read());
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);
  return place;
}

// --- the audit being looked at ------------------------------------------------------------------

interface AuditState {
  scans: ScanSummary[] | null;
  scanId: string | null;
  report: Report | null;
  loading: boolean;
  error: string | null;
  select: (id: string) => void;
  refresh: () => Promise<void>;
}

const AuditContext = createContext<AuditState | null>(null);
const SELECTED = "d3argus.scan";

export function AuditProvider({ children }: { children: ReactNode }) {
  const [scans, setScans] = useState<ScanSummary[] | null>(null);
  const [scanId, setScanId] = useState<string | null>(() => sessionStorage.getItem(SELECTED));
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api<ScanSummary[]>("GET", "/api/scans");
      setScans(list);
      setScanId((current) => {
        const finished = list.filter((s) => s.verdict);
        if (current && list.some((s) => s.id === current)) return current;
        return finished[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!scanId) {
      setReport(null);
      return;
    }
    sessionStorage.setItem(SELECTED, scanId);
    let cancelled = false;
    setLoading(true);
    api<Report>("GET", `/api/scans/${scanId}`)
      .then((data) => {
        if (!cancelled) {
          setReport(data);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setReport(null);
          setError(err instanceof Error ? err.message : String(err));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [scanId]);

  const value = useMemo(
    () => ({ scans, scanId, report, loading, error, select: setScanId, refresh }),
    [scans, scanId, report, loading, error, refresh],
  );
  return <AuditContext.Provider value={value}>{children}</AuditContext.Provider>;
}

export function useAudit(): AuditState {
  const value = useContext(AuditContext);
  if (!value) throw new Error("useAudit outside AuditProvider");
  return value;
}

// --- the audit running now, kept here so it survives page changes ---------------------------------

export interface LiveEvent {
  type: "stage" | "error" | "done";
  stage?: string;
  detail?: string;
  phase?: "start" | "end";
  status?: string;
  at: number;
  [fact: string]: unknown;
}

export interface LiveResult {
  scan_id: string;
  verdict: string;
  findings: number;
}

export interface AuditOptionsBody {
  path: string;
  authorized: boolean;
  history: boolean;
  update_advisories: boolean;
}

interface LiveState {
  root: string | null;
  events: LiveEvent[];
  running: boolean;
  startedAt: number | null;
  finishedAt: number | null;
  result: LiveResult | null;
  error: string | null;
  start: (options: AuditOptionsBody) => Promise<boolean>;
  dismiss: () => void;
}

const LiveContext = createContext<LiveState | null>(null);

export function LiveProvider({ children }: { children: ReactNode }) {
  const { refresh, select } = useAudit();
  const [root, setRoot] = useState<string | null>(null);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [finishedAt, setFinishedAt] = useState<number | null>(null);
  const [result, setResult] = useState<LiveResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const follow = useCallback(
    async (jobId: string) => {
      setRunning(true);
      try {
        for await (const { event, data } of stream("GET", `/api/audits/${jobId}/events`)) {
          const item = { ...data, type: event, at: Number(data.at ?? Date.now() / 1000) } as LiveEvent;
          setEvents((all) => [...all, item]);
          if (event === "error") setError(String(data.message));
          if (event === "done") {
            const done = data as unknown as LiveResult;
            setResult(done);
            await refresh();
            select(done.scan_id);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setRunning(false);
        setFinishedAt(Date.now() / 1000);
      }
    },
    [refresh, select],
  );

  // Reattach to an audit that is still running (after a reload, or from another window).
  useEffect(() => {
    let cancelled = false;
    api<{ job_id: string; root: string } | null>("GET", "/api/audits/active")
      .then((active) => {
        if (cancelled || !active) return;
        setRoot(active.root);
        setStartedAt(Date.now() / 1000);
        void follow(active.job_id);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [follow]);

  const start = useCallback(
    async (options: AuditOptionsBody) => {
      setError(null);
      setEvents([]);
      setResult(null);
      setFinishedAt(null);
      try {
        const job = await api<{ job_id: string; root: string }>("POST", "/api/audits", options);
        setRoot(job.root);
        setStartedAt(Date.now() / 1000);
        void follow(job.job_id);
        return true;
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
        return false;
      }
    },
    [follow],
  );

  const dismiss = useCallback(() => {
    if (running) return;
    setRoot(null);
    setEvents([]);
    setResult(null);
    setError(null);
    setStartedAt(null);
    setFinishedAt(null);
  }, [running]);

  const value = useMemo(
    () => ({ root, events, running, startedAt, finishedAt, result, error, start, dismiss }),
    [root, events, running, startedAt, finishedAt, result, error, start, dismiss],
  );
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}

export function useLive(): LiveState {
  const value = useContext(LiveContext);
  if (!value) throw new Error("useLive outside LiveProvider");
  return value;
}
