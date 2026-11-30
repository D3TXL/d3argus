import { CornerDownLeft, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { cx, Kbd } from "./ui";

export interface Command {
  id: string;
  label: string;
  group: string;
  hint?: string;
  icon?: ReactNode;
  shortcut?: string;
  run: () => void;
}

export function CommandPalette({ commands, onClose }: { commands: Command[]; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const list = useRef<HTMLDivElement>(null);

  const shown = useMemo(() => {
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return commands.filter((c) => {
      const text = `${c.label} ${c.group} ${c.hint ?? ""}`.toLowerCase();
      return words.every((w) => text.includes(w));
    });
  }, [commands, query]);

  useEffect(() => setActive(0), [query]);
  useEffect(() => {
    list.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function choose(command: Command | undefined) {
    if (!command) return;
    onClose();
    command.run();
  }

  let lastGroup = "";
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      className="fixed inset-0 z-40 flex items-start justify-center bg-black/55 px-4 pt-[14vh] backdrop-blur-[2px] animate-fade"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
    >
      <div className="w-full max-w-[560px] overflow-hidden rounded-2xl border border-line-strong bg-ink-850/95 shadow-[0_32px_80px_-20px_rgb(0_0_0/0.8)] backdrop-blur-xl animate-rise">
        <div className="flex items-center gap-2.5 border-b border-line px-4">
          <Search className="size-4 text-dim" />
          <input
            autoFocus
            aria-label="Search commands"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setActive((i) => Math.min(i + 1, shown.length - 1));
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setActive((i) => Math.max(i - 1, 0));
              } else if (event.key === "Enter") {
                event.preventDefault();
                choose(shown[active]);
              } else if (event.key === "Escape") {
                onClose();
              }
            }}
            placeholder="Jump to a page, an audit, or an action…"
            className="h-12 flex-1 bg-transparent text-[14px] text-fg placeholder:text-dim focus:outline-none"
          />
          <Kbd>esc</Kbd>
        </div>
        <div ref={list} role="listbox" className="scroll-thin max-h-[360px] overflow-y-auto p-1.5">
          {shown.length === 0 && <div className="px-3 py-6 text-center text-muted">Nothing matches.</div>}
          {shown.map((command, index) => {
            const header = command.group !== lastGroup;
            lastGroup = command.group;
            return (
              <div key={command.id}>
                {header && (
                  <div className="px-2.5 pt-2 pb-1 font-mono text-[10px] tracking-[0.12em] text-dim uppercase">
                    {command.group}
                  </div>
                )}
                <div
                  role="option"
                  aria-selected={index === active}
                  data-index={index}
                  onMouseMove={() => setActive(index)}
                  onClick={() => choose(command)}
                  className={cx(
                    "flex h-9 cursor-pointer items-center gap-2.5 rounded-lg px-2.5 text-[13px]",
                    index === active ? "bg-ink-700 text-fg" : "text-muted",
                  )}
                >
                  <span className="text-dim [&>svg]:size-4">{command.icon}</span>
                  <span className="min-w-0 flex-1 truncate">
                    {command.label}
                    {command.hint && <span className="ml-2 text-dim">{command.hint}</span>}
                  </span>
                  {command.shortcut && <Kbd>{command.shortcut}</Kbd>}
                  {index === active && <CornerDownLeft className="size-3.5 text-dim" />}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
