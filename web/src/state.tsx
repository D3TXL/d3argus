import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type Report, type ScanSummary } from "./api";

// --- routing: a few pages, no dependency --------------------------------------------------------

export type Page =
  "overview" | "audits" | "findings" | "surface" | "chat" | "models" | "activity" | "settings";
export const PAGES: Page[] = [
  "overview",
  "audits",
  "findings",
  "surface",
  "chat",
  "models",
  "activity",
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
