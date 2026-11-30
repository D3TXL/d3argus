import { when } from "../format";
import { useAudit } from "../state";
import { cx } from "./ui";

export function AuditPicker() {
  const { scans, scanId, select } = useAudit();
  const finished = (scans ?? []).filter((scan) => scan.verdict);
  if (finished.length === 0) return null;
  return (
    <label className="flex items-center gap-2 text-[12.5px] text-muted">
      Audit
      <select
        value={scanId ?? ""}
        onChange={(event) => select(event.target.value)}
        className={cx(
          "h-8 max-w-80 rounded-md border border-line bg-ink-900 px-2 text-[13px] text-fg",
          "focus:border-accent/60 focus:outline-none",
        )}
      >
        {finished.map((scan) => (
          <option key={scan.id} value={scan.id}>
            {scan.name} · {when(scan.created_at)} · {scan.findings} findings
          </option>
        ))}
      </select>
    </label>
  );
}
