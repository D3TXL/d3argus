import { AlertTriangle, CheckCircle2, ExternalLink, Terminal, Wrench } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api, type CatalogTool } from "../api";
import { CopyButton, ErrorNote, LoadingPage, PageHeader, Segmented, Stat, cx } from "../components/ui";

type Filter = "all" | "audits" | "installed" | "missing";

const ORDER = [
  "Secrets",
  "Dependencies",
  "Code",
  "Infrastructure as code",
  "Containers",
  "CI/CD",
  "Supply chain",
  "Dynamic testing",
];

function ToolCard({ tool }: { tool: CatalogTool }) {
  return (
    <article
      className={cx(
        "panel flex flex-col gap-3 p-4 transition-colors",
        tool.installed ? "border-line-strong" : "hover:border-line-strong",
      )}
    >
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[14px] font-semibold tracking-[-0.01em]">{tool.name}</h3>
            {tool.integrated && (
              <span className="rounded bg-accent/15 px-1.5 py-px font-mono text-[9.5px] font-semibold tracking-[0.08em] text-accent-soft ring-1 ring-accent/30 ring-inset">
                USED BY AUDITS
              </span>
            )}
          </div>
          <div className="mt-0.5 font-mono text-[10.5px] text-dim">
            {tool.category} · {tool.license}
          </div>
        </div>
        {tool.installed ? (
          <span className="flex shrink-0 items-center gap-1 rounded-full bg-signal/10 px-2 py-0.5 font-mono text-[10.5px] text-signal ring-1 ring-signal/30 ring-inset">
            <CheckCircle2 className="size-3" />
            {tool.version ? `v${tool.version}` : "installed"}
          </span>
        ) : (
          <span className="shrink-0 rounded-full bg-ink-800 px-2 py-0.5 font-mono text-[10.5px] text-dim ring-1 ring-line-strong ring-inset">
            not installed
          </span>
        )}
      </header>
      <p className="text-[12.5px] leading-relaxed text-muted">{tool.summary}</p>
      {tool.note && (
        <p className="flex gap-1.5 text-[11.5px] text-[#f7d687]">
          <AlertTriangle className="mt-px size-3.5 shrink-0" />
          {tool.note}
        </p>
      )}
      <div className="mt-auto flex items-center gap-2">
        <div className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-line bg-[#05070a] py-1 pr-1 pl-2.5">
          <Terminal className="size-3.5 shrink-0 text-dim" />
          <code className="min-w-0 flex-1 truncate font-mono text-[11.5px] text-[#d7deea]">
            {tool.install}
          </code>
          {tool.install.startsWith("brew ") && <CopyButton text={tool.install} />}
        </div>
        <a
          href={tool.homepage}
          target="_blank"
          rel="noreferrer noopener"
          aria-label={`${tool.name} website`}
          className="flex size-8 shrink-0 items-center justify-center rounded-lg text-dim ring-1 ring-line ring-inset transition-colors hover:bg-ink-800 hover:text-fg"
        >
          <ExternalLink className="size-3.5" />
        </a>
      </div>
    </article>
  );
}

export function Tools() {
  const [tools, setTools] = useState<CatalogTool[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");

  useEffect(() => {
    api<CatalogTool[]>("GET", "/api/catalog/tools")
      .then(setTools)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  const groups = useMemo(() => {
    const shown = (tools ?? []).filter(
      (t) =>
        filter === "all" ||
        (filter === "audits" && t.integrated) ||
        (filter === "installed" && t.installed) ||
        (filter === "missing" && !t.installed),
    );
    return ORDER.map((category) => [category, shown.filter((t) => t.category === category)] as const).filter(
      ([, list]) => list.length > 0,
    );
  }, [tools, filter]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!tools) return <LoadingPage />;

  const installed = tools.filter((t) => t.installed).length;
  // Audits need one scanner per capability; Semgrep CE and Opengrep are alternatives for code.
  const capabilities = Array.from(new Set(tools.filter((t) => t.integrated).map((t) => t.category)));
  const ready = capabilities.filter((c) =>
    tools.some((t) => t.integrated && t.category === c && t.installed),
  ).length;

  return (
    <>
      <PageHeader
        eyebrow="System"
        title="Toolbox"
        subtitle="Open-source security tools worth having. d3argus runs the ones marked “used by audits”; the rest you run yourself. It never installs anything: copy the command."
      />
      <div className="mb-6 grid gap-3 sm:grid-cols-3">
        <Stat label="Installed" value={`${installed} / ${tools.length}`} hint="found on this computer" />
        <Stat
          label="Audit scanners ready"
          value={`${ready} / ${capabilities.length}`}
          tone={ready === capabilities.length ? "text-signal" : "text-[#f7d687]"}
          hint="secrets, dependencies, code, infrastructure"
        />
        <Stat label="Categories" value={groups.length} hint="secrets to dynamic testing" />
      </div>
      <div className="mb-5 flex items-center justify-between gap-3">
        <Segmented
          label="Show"
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: "All" },
            { value: "audits", label: "Used by audits" },
            { value: "installed", label: "Installed" },
            { value: "missing", label: "Not installed" },
          ]}
        />
        <span className="flex items-center gap-1.5 text-[11.5px] text-dim">
          <Wrench className="size-3.5" /> Versions are read from each tool's own version command.
        </span>
      </div>
      <div className="space-y-7">
        {groups.map(([category, list]) => (
          <section key={category}>
            <h2 className="mb-3 font-mono text-[10.5px] font-medium tracking-[0.14em] text-dim uppercase">
              {category}
            </h2>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {list.map((tool) => (
                <ToolCard key={tool.name} tool={tool} />
              ))}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
