import { useEffect, useState } from "react";
import { api, type Transfer } from "../api";
import { Card, Empty, ErrorNote, PageHeader, Spinner, cx } from "../components/ui";
import { bytes, when } from "../format";

export function Activity() {
  const [rows, setRows] = useState<Transfer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Transfer[]>("GET", "/api/transfers")
      .then(setRows)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  return (
    <>
      <PageHeader
        eyebrow="System"
        title="Data sent"
        subtitle="Every chat request to a model, with its size and destination. Content is never stored here, only its hash."
      />
      {error && <ErrorNote>{error}</ErrorNote>}
      {rows === null ? (
        <Spinner />
      ) : rows.length === 0 ? (
        <Empty title="Nothing has been sent">
          Chats with local models and cloud models will be listed here.
        </Empty>
      ) : (
        <Card padded={false}>
          <table className="w-full text-left">
            <thead className="text-[12px] text-dim">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-medium">When</th>
                <th className="px-2 py-2 font-medium">Destination</th>
                <th className="px-2 py-2 font-medium">Model</th>
                <th className="px-2 py-2 text-right font-medium">Size</th>
                <th className="px-2 py-2 text-right font-medium">Masked</th>
                <th className="px-2 py-2 text-right font-medium">Tokens</th>
                <th className="px-4 py-2 font-medium">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row, index) => (
                <tr key={index}>
                  <td className="px-4 py-2 text-muted">{when(row.at)}</td>
                  <td className={cx("px-2 py-2", row.provider === "ollama" ? "text-signal" : "text-fg")}>
                    {row.destination}
                  </td>
                  <td className="px-2 py-2 font-mono text-[12px]">{row.model}</td>
                  <td className="px-2 py-2 text-right tabular-nums">{bytes(row.bytes_sent)}</td>
                  <td className="px-2 py-2 text-right tabular-nums">{row.redactions}</td>
                  <td className="px-2 py-2 text-right tabular-nums text-muted">
                    {row.input_tokens ?? "—"} / {row.output_tokens ?? "—"}
                  </td>
                  <td className="px-4 py-2 text-muted">{row.outcome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
