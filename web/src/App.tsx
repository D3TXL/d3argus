import {
  Activity,
  Boxes,
  Command as CommandIcon,
  FileSearch,
  Gauge,
  ListChecks,
  MessagesSquare,
  Network,
  Play,
  Radar,
  Search,
  ShieldHalf,
  SlidersHorizontal,
  Wrench,
} from "lucide-react";
import { useEffect, useMemo, useState, type ComponentType } from "react";
import { api } from "./api";
import { AuditPicker } from "./components/AuditPicker";
import { CommandPalette, type Command } from "./components/CommandPalette";
import { ToastProvider } from "./components/Toaster";
import { Kbd, Logo, cx } from "./components/ui";
import { isDesktop } from "./desktop";
import { when } from "./format";
import { Activity as ActivityPage } from "./pages/Activity";
import { Audits } from "./pages/Audits";
import { Chat } from "./pages/Chat";
import { CommandCenter } from "./pages/CommandCenter";
import { Findings } from "./pages/Findings";
import { Models } from "./pages/Models";
import { Overview } from "./pages/Overview";
import { Settings } from "./pages/Settings";
import { Surface } from "./pages/Surface";
import { Tools } from "./pages/Tools";
import { AuditProvider, LiveProvider, navigate, useAudit, useLive, usePlace, type Page } from "./state";

interface NavItem {
  page: Page;
  label: string;
  icon: ComponentType<{ className?: string }>;
  key: string;
}

const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: "Operate",
    items: [
      { page: "command", label: "Command center", icon: Radar, key: "0" },
      { page: "overview", label: "Overview", icon: ShieldHalf, key: "1" },
      { page: "audits", label: "Audits", icon: Play, key: "2" },
      { page: "findings", label: "Findings", icon: ListChecks, key: "3" },
      { page: "surface", label: "Attack surface", icon: Network, key: "4" },
    ],
  },
  {
    group: "Assist",
    items: [
      { page: "chat", label: "Chat", icon: MessagesSquare, key: "5" },
      { page: "models", label: "Models", icon: Boxes, key: "6" },
    ],
  },
  {
    group: "System",
    items: [
      { page: "tools", label: "Toolbox", icon: Wrench, key: "7" },
      { page: "activity", label: "Data sent", icon: Activity, key: "8" },
      { page: "settings", label: "Environment", icon: SlidersHorizontal, key: "9" },
    ],
  },
];
const ITEMS = NAV.flatMap((g) => g.items);
const TITLES = Object.fromEntries(ITEMS.map((i) => [i.page, i.label])) as Record<Page, string>;
const AUDIT_PAGES: Page[] = ["overview", "findings", "surface", "chat"];

function LiveBeacon() {
  const live = useLive();
  if (!live.running) return null;
  const done = live.events.filter((e) => e.phase === "end").length;
  return (
    <button
      type="button"
      onClick={() => navigate("audits")}
      className="mx-3 mb-3 flex animate-rise items-center gap-2.5 rounded-lg border border-signal/30 bg-signal/[0.06] px-2.5 py-2 text-left"
    >
      <span className="relative flex size-2">
        <span className="absolute inline-flex size-full animate-ping rounded-full bg-signal opacity-70" />
        <span className="relative inline-flex size-2 rounded-full bg-signal" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-mono text-[10px] font-semibold tracking-[0.14em] text-signal">
          OPERATION LIVE
        </span>
        <span className="block truncate text-[11.5px] text-muted">
          {live.root?.split(/[\\/]/).pop()} · {done} step{done === 1 ? "" : "s"} done
        </span>
      </span>
    </button>
  );
}

function Sidebar({ current, onSearch, version }: { current: Page; onSearch: () => void; version: string }) {
  const { report } = useAudit();
  const live = useLive();
  const findings = report?.findings.filter((f) => f.verification_status !== "rejected").length;
  const desktop = isDesktop();
  return (
    <nav aria-label="Main" className="flex w-[232px] shrink-0 flex-col border-r border-line bg-ink-925">
      <div
        className={cx(
          "pywebview-drag-region flex shrink-0 items-end px-4 pb-2",
          desktop ? "h-[62px]" : "h-14",
        )}
      >
        <div className="flex items-center gap-2.5">
          <Logo size={24} />
          <span className="text-[15px] font-semibold tracking-[-0.02em]">d3argus</span>
          {version && (
            <span className="rounded bg-ink-800 px-1.5 py-px font-mono text-[10px] text-dim ring-1 ring-line">
              v{version}
            </span>
          )}
        </div>
      </div>
      <div className="px-3 pt-2 pb-1">
        <button
          type="button"
          onClick={onSearch}
          className="flex h-8 w-full items-center gap-2 rounded-lg border border-line bg-ink-900 px-2.5 text-[12.5px] text-dim transition-colors hover:border-line-strong hover:text-muted"
        >
          <Search className="size-3.5" />
          <span className="flex-1 text-left">Search or jump to…</span>
          <Kbd>⌘K</Kbd>
        </button>
      </div>
      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-3 py-2">
        {NAV.map(({ group, items }) => (
          <div key={group} className="mb-3">
            <div className="px-2 pt-1 pb-1.5 font-mono text-[10px] font-medium tracking-[0.14em] text-dim uppercase">
              {group}
            </div>
            <ul className="space-y-px">
              {items.map(({ page, label, icon: Icon, key }) => (
                <li key={page}>
                  <a
                    href={`/${page}`}
                    aria-current={current === page ? "page" : undefined}
                    onClick={(event) => {
                      event.preventDefault();
                      navigate(page);
                    }}
                    className={cx(
                      "group relative flex h-8 items-center gap-2.5 rounded-lg px-2.5 text-[13px] transition-colors",
                      current === page
                        ? "bg-ink-800 text-fg shadow-[inset_0_1px_0_rgb(255_255_255/0.04)]"
                        : "text-muted hover:bg-ink-850 hover:text-fg",
                    )}
                  >
                    {current === page && (
                      <span className="absolute top-2 bottom-2 left-0 w-[2px] rounded-full bg-accent-soft" />
                    )}
                    <Icon
                      className={cx(
                        "size-4",
                        current === page ? "text-accent-soft" : "text-dim group-hover:text-muted",
                        page === "command" && current !== page && "text-signal/70",
                      )}
                    />
                    <span className="flex-1">{label}</span>
                    {page === "findings" && findings !== undefined && findings > 0 && (
                      <span className="rounded-md bg-ink-700 px-1.5 font-mono text-[10.5px] text-muted tabular">
                        {findings}
                      </span>
                    )}
                    {page === "command" && live.running && (
                      <span className="rounded bg-signal/10 px-1 font-mono text-[9px] font-semibold tracking-[0.1em] text-signal">
                        LIVE
                      </span>
                    )}
                    <span className="hidden font-mono text-[10px] text-dim group-hover:inline">⌘{key}</span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <LiveBeacon />
      <div className="border-t border-line px-4 py-3 text-[11px] leading-relaxed text-dim">
        <div className="flex items-center gap-1.5 font-mono text-[10.5px] text-muted">
          <span className="size-1.5 rounded-full bg-signal shadow-[0_0_8px_var(--color-signal)]" />
          LOCAL · 127.0.0.1
        </div>
        <div className="mt-0.5">Nothing leaves this machine unless you send it.</div>
      </div>
    </nav>
  );
}

function Content({ page }: { page: Page }) {
  switch (page) {
    case "command":
      return <CommandCenter />;
    case "overview":
      return <Overview />;
    case "audits":
      return <Audits />;
    case "findings":
      return <Findings />;
    case "surface":
      return <Surface />;
    case "chat":
      return <Chat />;
    case "models":
      return <Models />;
    case "activity":
      return <ActivityPage />;
    case "tools":
      return <Tools />;
    case "settings":
      return <Settings />;
  }
}

function Shell() {
  const { page } = usePlace();
  const { scans, select } = useAudit();
  const [palette, setPalette] = useState(false);
  const [version, setVersion] = useState("");

  useEffect(() => {
    api<{ version: string }>("GET", "/api/session")
      .then((s) => setVersion(s.version))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const mod = event.metaKey || event.ctrlKey;
      if (!mod) return;
      const key = event.key.toLowerCase();
      if (key === "k") {
        event.preventDefault();
        setPalette((open) => !open);
        return;
      }
      if (key === "n") {
        event.preventDefault();
        navigate("audits");
        return;
      }
      const item = ITEMS.find((i) => i.key === key);
      if (item) {
        event.preventDefault();
        navigate(item.page);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const commands = useMemo<Command[]>(() => {
    const pages: Command[] = ITEMS.map((item) => ({
      id: `page-${item.page}`,
      label: item.label,
      group: "Go to",
      icon: <item.icon />,
      shortcut: `⌘${item.key}`,
      run: () => navigate(item.page),
    }));
    const actions: Command[] = [
      {
        id: "new",
        label: "New audit",
        group: "Actions",
        icon: <Play />,
        shortcut: "⌘N",
        run: () => navigate("audits"),
      },
      {
        id: "unguarded",
        label: "Routes without a guard",
        group: "Actions",
        icon: <Network />,
        run: () => navigate("surface", { unguarded: "1" }),
      },
      {
        id: "critical",
        label: "Critical and high findings",
        group: "Actions",
        icon: <FileSearch />,
        run: () => navigate("findings", { severity: "critical" }),
      },
      {
        id: "models",
        label: "Manage local models",
        group: "Actions",
        icon: <Gauge />,
        run: () => navigate("models"),
      },
    ];
    const audits: Command[] = (scans ?? [])
      .filter((s) => s.verdict)
      .slice(0, 12)
      .map((s) => ({
        id: `audit-${s.id}`,
        label: s.name,
        hint: `${when(s.created_at)} · ${s.findings} findings`,
        group: "Open audit",
        icon: <CommandIcon />,
        run: () => {
          select(s.id);
          navigate("overview");
        },
      }));
    return [...pages, ...actions, ...audits];
  }, [scans, select]);

  const fullBleed = page === "command";
  return (
    <div className="flex h-full">
      <Sidebar current={page} onSearch={() => setPalette(true)} version={version} />
      <div className="flex min-w-0 flex-1 flex-col bg-ink-950">
        <header
          className={cx(
            "pywebview-drag-region flex shrink-0 items-center gap-3 border-b border-line px-6",
            isDesktop() ? "h-[52px]" : "h-12",
          )}
        >
          <span className="font-mono text-[10.5px] tracking-[0.14em] text-dim uppercase">d3argus</span>
          <span className="text-dim">/</span>
          <span className="text-[13px] font-medium">{TITLES[page]}</span>
          <div className="ml-auto flex items-center gap-2">
            {AUDIT_PAGES.includes(page) && <AuditPicker />}
          </div>
        </header>
        <main className={cx("scroll-thin min-h-0 flex-1", fullBleed ? "overflow-hidden" : "overflow-y-auto")}>
          {fullBleed ? (
            <Content page={page} />
          ) : (
            <div className={cx("mx-auto px-8 py-7", page === "chat" ? "h-full max-w-5xl" : "max-w-[1240px]")}>
              <Content page={page} />
            </div>
          )}
        </main>
      </div>
      {palette && <CommandPalette commands={commands} onClose={() => setPalette(false)} />}
    </div>
  );
}

export function App() {
  return (
    <ToastProvider>
      <AuditProvider>
        <LiveProvider>
          <Shell />
        </LiveProvider>
      </AuditProvider>
    </ToastProvider>
  );
}

export function NoSession() {
  return (
    <div className="relative flex h-full items-center justify-center overflow-hidden p-6">
      <div className="bg-grid pointer-events-none absolute inset-0" />
      <div className="aurora pointer-events-none absolute inset-0" />
      <div className="relative max-w-md text-center">
        <div className="mb-5 flex justify-center">
          <Logo size={48} />
        </div>
        <h1 className="text-[20px] font-semibold tracking-[-0.02em]">
          Open the dashboard from your terminal
        </h1>
        <p className="mt-2 text-muted">
          Each session has its own access token. Run <code className="font-mono text-fg">d3argus app</code> or{" "}
          <code className="font-mono text-fg">d3argus dashboard</code> and open the address it prints. This
          page has no token, so it cannot read anything.
        </p>
      </div>
    </div>
  );
}
