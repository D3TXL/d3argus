import { CheckCircle2, Cpu, Download, ExternalLink, MessagesSquare, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, stream, type CatalogModel, type Focus, type ModelCatalog as Catalog } from "../api";
import { bytes } from "../format";
import { navigate } from "../state";
import { useToast } from "./Toaster";
import { Button, Segmented, Skeleton, cx } from "./ui";

type Filter = "all" | Focus | "fits";

const FOCUS_TONE: Record<Focus, string> = {
  security: "bg-[#ff4d6d]/12 text-[#ff8ea2] ring-[#ff4d6d]/30",
  code: "bg-cyan/10 text-cyan ring-cyan/30",
  reasoning: "bg-accent/12 text-accent-soft ring-accent/30",
  general: "bg-ink-700 text-muted ring-line-strong",
};

interface Pull {
  status: string;
  completed: number | null;
  total: number | null;
  error: string | null;
}

function ModelCard({
  model,
  ollama,
  pull,
  onDownload,
}: {
  model: CatalogModel;
  ollama: boolean;
  pull: Pull | undefined;
  onDownload: () => void;
}) {
  const security = model.focus.includes("security");
  const percent = pull?.total ? Math.round(((pull.completed ?? 0) / pull.total) * 100) : null;
  const pulling = pull !== undefined && !pull.error && pull.status !== "success";
  return (
    <article
      className={cx(
        "panel relative flex flex-col gap-3 overflow-hidden p-4",
        security && "border-[#ff4d6d]/25",
      )}
    >
      {security && (
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(80%_60%_at_100%_0%,rgb(255_77_109/0.10),transparent_70%)]" />
      )}
      <header className="relative flex items-start gap-3">
        <div
          className={cx(
            "flex size-9 shrink-0 items-center justify-center rounded-lg border",
            security
              ? "border-[#ff4d6d]/35 bg-[#ff4d6d]/10 text-[#ff8ea2]"
              : "border-line-strong bg-ink-850 text-muted",
          )}
        >
          {security ? <ShieldCheck className="size-4" /> : <Cpu className="size-4" />}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-[14px] font-semibold tracking-[-0.01em]">{model.name}</h3>
          <div className="truncate font-mono text-[10.5px] text-dim">
            {model.publisher} · {model.params}
            {model.context ? ` · ${model.context} context` : ""}
          </div>
        </div>
      </header>
      <div className="relative flex flex-wrap gap-1.5">
        {model.focus.map((focus) => (
          <span
            key={focus}
            className={cx(
              "rounded px-1.5 py-px font-mono text-[9.5px] font-semibold tracking-[0.08em] uppercase ring-1 ring-inset",
              FOCUS_TONE[focus],
            )}
          >
            {focus}
          </span>
        ))}
      </div>
      <p className="relative text-[12.5px] leading-relaxed text-muted">{model.summary}</p>
      <dl className="relative grid grid-cols-3 gap-2 font-mono text-[10.5px]">
        <div>
          <dt className="text-dim">download</dt>
          <dd className="text-fg">{model.size_gb} GB</dd>
        </div>
        <div>
          <dt className="text-dim">memory</dt>
          <dd className={model.fits === false ? "text-[#f7d687]" : "text-fg"}>~{model.memory_gb} GB</dd>
        </div>
        <div>
          <dt className="text-dim">license</dt>
          <dd className="truncate text-fg" title={model.license}>
            {model.license}
          </dd>
        </div>
      </dl>
      {pull && (
        <div aria-live="polite" className="relative">
          <div className="flex justify-between font-mono text-[10.5px]">
            <span
              className={
                pull.error ? "text-[#ff8ea2]" : pull.status === "success" ? "text-signal" : "text-muted"
              }
            >
              {pull.error ?? (pull.status === "success" ? "ready" : pull.status)}
            </span>
            {percent !== null && pulling && (
              <span className="text-muted">
                {bytes(pull.completed)} / {bytes(pull.total)} · {percent}%
              </span>
            )}
          </div>
          {pulling && (
            <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-ink-800">
              <div
                className={cx(
                  "h-full rounded-full bg-gradient-to-r from-accent to-signal",
                  percent === null && "w-1/3 animate-pulse",
                )}
                style={percent !== null ? { width: `${percent}%` } : undefined}
              />
            </div>
          )}
        </div>
      )}
      <footer className="relative mt-auto flex items-center gap-2 pt-1">
        {model.installed ? (
          <>
            <span className="flex items-center gap-1 font-mono text-[11px] text-signal">
              <CheckCircle2 className="size-3.5" /> downloaded
            </span>
            <Button
              size="sm"
              className="ml-auto"
              onClick={() => {
                localStorage.setItem("d3argus.model", `ollama:${model.ref}`);
                navigate("chat");
              }}
            >
              <MessagesSquare className="size-3.5" /> Use in chat
            </Button>
          </>
        ) : (
          <>
            <Button
              size="sm"
              variant={security ? "primary" : "secondary"}
              disabled={!ollama || pulling}
              onClick={onDownload}
              aria-label={`Download ${model.name}`}
            >
              <Download className="size-3.5" /> {pulling ? "Downloading…" : "Download"}
            </Button>
            {model.fits === false && <span className="text-[11px] text-[#f7d687]">needs more memory</span>}
          </>
        )}
        <a
          href={model.source}
          target="_blank"
          rel="noreferrer noopener"
          aria-label={`${model.name} model card`}
          className={cx(
            "flex size-7 items-center justify-center rounded-md text-dim transition-colors hover:bg-ink-800 hover:text-fg",
            !model.installed && "ml-auto",
          )}
        >
          <ExternalLink className="size-3.5" />
        </a>
      </footer>
    </article>
  );
}

export function ModelCatalog({ onInstalled }: { onInstalled: () => Promise<void> }) {
  const toast = useToast();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [pulls, setPulls] = useState<Record<string, Pull>>({});

  const load = useCallback(async () => {
    try {
      setCatalog(await api<Catalog>("GET", "/api/catalog/models"));
    } catch {
      setCatalog({ memory_gb: null, ollama: false, models: [] });
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  async function download(model: CatalogModel) {
    setPulls((all) => ({
      ...all,
      [model.ref]: { status: "starting", completed: null, total: null, error: null },
    }));
    try {
      for await (const { data } of stream("POST", "/api/models/ollama/pull", { model: model.ref })) {
        const step = data as unknown as Pull;
        setPulls((all) => ({ ...all, [model.ref]: step }));
        if (step.error) toast({ title: `${model.name} did not download`, body: step.error, tone: "error" });
        if (step.status === "success")
          toast({ title: `${model.name} is ready`, body: "Pick it in Chat.", tone: "success" });
      }
      await Promise.all([load(), onInstalled()]);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setPulls((all) => ({
        ...all,
        [model.ref]: { status: "error", completed: null, total: null, error: message },
      }));
    }
  }

  const shown = useMemo(
    () =>
      (catalog?.models ?? []).filter(
        (m) => filter === "all" || (filter === "fits" ? m.fits !== false : m.focus.includes(filter)),
      ),
    [catalog, filter],
  );

  return (
    <section aria-label="Model catalog">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-mono text-[10.5px] tracking-[0.14em] text-dim uppercase">
            Catalog · curated for security work
          </div>
          <p className="mt-1 text-[12.5px] text-muted">
            Open models checked against their registries, with real download sizes and licenses. Downloads run
            through Ollama
            {catalog?.memory_gb ? `; memory estimates are for this computer (${catalog.memory_gb} GB)` : ""}.
          </p>
        </div>
        <Segmented
          label="Filter models"
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: "All" },
            { value: "security", label: "Security" },
            { value: "code", label: "Code" },
            { value: "reasoning", label: "Reasoning" },
            { value: "fits", label: "Fits this computer" },
          ]}
        />
      </div>
      {catalog && !catalog.ollama && (
        <p className="mb-3 rounded-lg border border-[#f5c451]/25 bg-[#f5c451]/[0.05] px-3 py-2 text-[12px] text-[#f7d687]">
          Start Ollama to download from the catalog. Models you already have in LM Studio are listed above.
        </p>
      )}
      {!catalog ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((model) => (
            <ModelCard
              key={model.ref}
              model={model}
              ollama={catalog.ollama}
              pull={pulls[model.ref]}
              onDownload={() => void download(model)}
            />
          ))}
        </div>
      )}
    </section>
  );
}
