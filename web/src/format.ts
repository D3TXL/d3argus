import type { Finding } from "./api";

export function bytes(size: number | null | undefined): string {
  if (size === null || size === undefined) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = size;
  let unit = 0;
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000;
    unit += 1;
  }
  return `${value >= 10 || unit === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[unit]}`;
}

export function when(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  const seconds = (Date.now() - date.getTime()) / 1000;
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function duration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function location(finding: Finding): string {
  const first = finding.locations[0];
  if (first) return `${first.path}:${first.start_line}`;
  for (const evidence of finding.evidence) {
    if ("path" in evidence && evidence.path) return evidence.path;
    if (evidence.kind === "dependency") return evidence.manifest_path;
  }
  return "—";
}

export function source(finding: Finding): string {
  const first = finding.sources[0];
  if (!first) return "—";
  if (first.tool === "d3argus-context") return "context";
  return first.tool ?? first.type;
}

export const RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3, info: 4 };
const STATUS_RANK: Record<string, number> = { confirmed: 0, probable: 1, needs_review: 2 };

/** Most severe first, confirmed before unconfirmed. Same order as the chat context (F1, F2, …). */
export function bySeverity(a: Finding, b: Finding): number {
  return (
    (RANK[a.severity] ?? 9) - (RANK[b.severity] ?? 9) ||
    (STATUS_RANK[a.verification_status] ?? 3) - (STATUS_RANK[b.verification_status] ?? 3) ||
    (a.title < b.title ? -1 : a.title > b.title ? 1 : 0)
  );
}
