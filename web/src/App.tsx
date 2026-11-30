import {
  Activity,
  Boxes,
  ListChecks,
  MessagesSquare,
  Network,
  Play,
  ShieldHalf,
  SlidersHorizontal,
} from "lucide-react";
import type { ComponentType } from "react";
import { AuditPicker } from "./components/AuditPicker";
import { Logo, cx } from "./components/ui";
import { Activity as ActivityPage } from "./pages/Activity";
import { Audits } from "./pages/Audits";
import { Chat } from "./pages/Chat";
import { Findings } from "./pages/Findings";
import { Models } from "./pages/Models";
import { Overview } from "./pages/Overview";
import { Settings } from "./pages/Settings";
import { Surface } from "./pages/Surface";
import { AuditProvider, navigate, usePlace, type Page } from "./state";

const NAV: { page: Page; label: string; icon: ComponentType<{ className?: string }> }[] = [
  { page: "overview", label: "Overview", icon: ShieldHalf },
  { page: "audits", label: "Audits", icon: Play },
  { page: "findings", label: "Findings", icon: ListChecks },
  { page: "surface", label: "Attack surface", icon: Network },
  { page: "chat", label: "Chat", icon: MessagesSquare },
  { page: "models", label: "Models", icon: Boxes },
  { page: "activity", label: "Data sent", icon: Activity },
  { page: "settings", label: "Environment", icon: SlidersHorizontal },
];

const AUDIT_PAGES: Page[] = ["overview", "findings", "surface", "chat"];

function Sidebar({ current }: { current: Page }) {
  return (
    <nav aria-label="Main" className="flex w-56 shrink-0 flex-col border-r border-line bg-ink-900/60">
      <div className="flex h-14 items-center gap-2 px-4">
        <Logo />
        <span className="text-[15px] font-semibold tracking-tight">d3argus</span>
      </div>
      <ul className="flex-1 space-y-0.5 px-2 py-2">
        {NAV.map(({ page, label, icon: Icon }) => (
          <li key={page}>
            <a
              href={`/${page}`}
              aria-current={current === page ? "page" : undefined}
              onClick={(event) => {
                event.preventDefault();
                navigate(page);
              }}
              className={cx(
                "flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] transition-colors",
                current === page ? "bg-ink-800 text-fg" : "text-muted hover:bg-ink-850 hover:text-fg",
              )}
            >
              <Icon className={cx("size-4", current === page ? "text-accent-soft" : "text-dim")} />
              {label}
            </a>
          </li>
        ))}
      </ul>
      <div className="border-t border-line px-4 py-3 text-[11.5px] leading-relaxed text-dim">
        <div className="flex items-center gap-1.5">
          <span className="size-1.5 rounded-full bg-emerald-400" />
          Local · 127.0.0.1
        </div>
        <div>Nothing leaves this machine unless you send it.</div>
      </div>
    </nav>
  );
}

function Content({ page }: { page: Page }) {
  switch (page) {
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
    case "settings":
      return <Settings />;
  }
}

export function App() {
  const { page } = usePlace();
  return (
    <AuditProvider>
      <div className="flex h-full">
        <Sidebar current={page} />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-14 shrink-0 items-center justify-end gap-3 border-b border-line px-6">
            {AUDIT_PAGES.includes(page) && <AuditPicker />}
          </header>
          <main className="scroll-thin min-h-0 flex-1 overflow-y-auto">
            <div className={cx("mx-auto px-6 py-6", page === "chat" ? "h-full max-w-5xl" : "max-w-6xl")}>
              <Content page={page} />
            </div>
          </main>
        </div>
      </div>
    </AuditProvider>
  );
}

export function NoSession() {
  return (
    <div className="flex h-full items-center justify-center p-6">
      <div className="max-w-md text-center">
        <div className="mb-4 flex justify-center">
          <Logo size={40} />
        </div>
        <h1 className="text-lg font-semibold">Open the dashboard from your terminal</h1>
        <p className="mt-2 text-muted">
          Each session has its own access token. Run{" "}
          <code className="font-mono text-fg">d3argus dashboard</code> and open the address it prints. This
          page has no token, so it cannot read anything.
        </p>
      </div>
    </div>
  );
}
