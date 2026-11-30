import { ArrowUp, Bot, Cloud, HardDrive, ShieldCheck, Sparkles, Square, User } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Markdown from "react-markdown";
import { ApiError, api, stream, type ModelEntry, type ModelsOverview, type Preview } from "../api";
import { Button, CopyButton, Empty, ErrorNote, Kbd, Spinner, cx } from "../components/ui";
import { bytes } from "../format";
import { navigate, useAudit, usePlace } from "../state";

interface Message {
  role: "user" | "assistant";
  content: string;
  note?: string;
  status?: string;
  failed?: boolean;
}

const LOCAL = new Set(["ollama", "lmstudio"]);

const SUGGESTIONS = [
  "What should I fix first, and why?",
  "Which routes can be reached without signing in?",
  "Explain the most severe finding as if I were new to security.",
  "Write a test that proves [F1] is fixed.",
];

const ACCEPTED = "d3argus.accepted-previews";

function accepted(): Record<string, string> {
  try {
    return JSON.parse(sessionStorage.getItem(ACCEPTED) ?? "{}") as Record<string, string>;
  } catch {
    return {};
  }
}

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (node && typeof node === "object" && "props" in node) {
    return textOf((node as { props: { children?: ReactNode } }).props.children);
  }
  return "";
}

/** Turn [F3] into links the renderer shows as citation chips; nothing else becomes a link. */
function withCitations(text: string): string {
  return text.replace(/\[(F\d{1,3})\](?!\()/g, "[$1](#cite-$1)");
}

function ModelPicker({
  models,
  value,
  onChange,
}: {
  models: ModelEntry[];
  value: string;
  onChange: (key: string) => void;
}) {
  const groups: [string, ModelEntry[]][] = [
    ["On this computer (LM Studio)", models.filter((m) => m.provider === "lmstudio")],
    ["On this computer (Ollama)", models.filter((m) => m.provider === "ollama")],
    ["Anthropic", models.filter((m) => m.provider === "anthropic")],
    ["OpenAI", models.filter((m) => m.provider === "openai")],
  ];
  return (
    <select
      aria-label="Model"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className="h-8 max-w-80 rounded-lg border border-line-strong bg-ink-900 px-2 text-[13px] focus:border-accent/60 focus:outline-none"
    >
      {groups
        .filter(([, list]) => list.length)
        .map(([label, list]) => (
          <optgroup key={label} label={label}>
            {list.map((m) => (
              <option key={`${m.provider}:${m.id}`} value={`${m.provider}:${m.id}`}>
                {m.name}
              </option>
            ))}
          </optgroup>
        ))}
    </select>
  );
}

function PreviewDialog({
  preview,
  onAccept,
  onCancel,
}: {
  preview: Preview;
  onAccept: () => void;
  onCancel: () => void;
}) {
  const [showContext, setShowContext] = useState(false);
  const acceptRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    acceptRef.current?.focus();
  }, []);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="preview-title"
      className="fixed inset-0 z-30 flex animate-fade items-center justify-center bg-black/60 p-4 backdrop-blur-[2px]"
      onKeyDown={(event) => event.key === "Escape" && onCancel()}
    >
      <div className="w-full max-w-xl animate-rise rounded-2xl border border-line-strong bg-ink-850 shadow-[0_32px_80px_-20px_rgb(0_0_0/0.8)]">
        <div className="border-b border-line px-5 py-4">
          <h2 id="preview-title" className="flex items-center gap-2 font-semibold">
            <Cloud className="size-4 text-accent-soft" /> This chat leaves your computer
          </h2>
          <p className="mt-1 text-muted">
            Your messages and a summary of this audit go to{" "}
            <span className="text-fg">{preview.destination}</span>. Nothing else does. The model has no tools:
            it cannot read your files or run anything.
          </p>
        </div>
        <dl className="grid grid-cols-3 gap-3 px-5 py-4 text-[12.5px]">
          <div>
            <dt className="text-dim">Audit summary</dt>
            <dd className="text-[15px] font-semibold">{bytes(preview.bytes)}</dd>
          </div>
          <div>
            <dt className="text-dim">Findings included</dt>
            <dd className="text-[15px] font-semibold">
              {preview.findings_included}
              <span className="text-dim"> / {preview.findings_total}</span>
            </dd>
          </div>
          <div>
            <dt className="text-dim">Secrets masked</dt>
            <dd className="text-[15px] font-semibold">{preview.redactions}</dd>
          </div>
          <div className="col-span-3 text-muted">
            <ShieldCheck className="mr-1 inline size-3.5 text-signal" />
            The repository is named by its folder only, never its full path.
            {preview.redaction_kinds.length > 0 && ` Masked: ${preview.redaction_kinds.join(", ")}.`}
          </div>
        </dl>
        <div className="px-5 pb-4">
          <button
            type="button"
            className="text-[12.5px] text-accent-soft hover:underline"
            onClick={() => setShowContext(!showContext)}
          >
            {showContext ? "Hide" : "Show"} exactly what will be sent
          </button>
          {showContext && (
            <pre className="scroll-thin mt-2 max-h-72 overflow-auto rounded-md border border-line bg-ink-950 p-3 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-muted">
              {preview.context}
            </pre>
          )}
        </div>
        <div className="flex justify-end gap-2 border-t border-line px-5 py-3">
          <Button onClick={onCancel}>Cancel</Button>
          <Button ref={acceptRef} variant="primary" onClick={onAccept}>
            Send to {preview.destination}
          </Button>
        </div>
      </div>
    </div>
  );
}

export function Chat() {
  const { report, scanId } = useAudit();
  const { params } = usePlace();
  const [overview, setOverview] = useState<ModelsOverview | null>(null);
  const [models, setModels] = useState<ModelEntry[]>([]);
  const [modelKey, setModelKey] = useState(() => localStorage.getItem("d3argus.model") ?? "");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState(params.get("ask") ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ data: Preview; resolve: (ok: boolean) => void } | null>(null);
  const [citations, setCitations] = useState<Record<string, string>>({});
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const data = await api<ModelsOverview>("GET", "/api/models");
      if (cancelled) return;
      setOverview(data);
      const found: ModelEntry[] = [
        ...(data.lmstudio.running ? data.lmstudio.models : []),
        ...data.ollama.models,
      ];
      for (const provider of ["anthropic", "openai"] as const) {
        if (!data.providers[provider].configured) continue;
        try {
          found.push(...(await api<ModelEntry[]>("GET", `/api/models/${provider}`)));
        } catch {
          // a bad key shows up on the Models page
        }
      }
      if (cancelled) return;
      setModels(found);
      setModelKey((current) =>
        found.some((m) => `${m.provider}:${m.id}` === current)
          ? current
          : found[0]
            ? `${found[0].provider}:${found[0].id}`
            : "",
      );
    })().catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setMessages([]);
    setCitations({});
  }, [scanId]);

  // Block bodies only: scrollIntoView() returns a Promise in newer browsers, and an effect must
  // return nothing or a cleanup function.
  useEffect(() => {
    void bottom.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  const [provider, ...rest] = modelKey.split(":");
  const model = rest.join(":");
  const isLocal = LOCAL.has(provider ?? "");

  const askPreview = useCallback(
    (data: Preview) => new Promise<boolean>((resolve) => setPreview({ data, resolve })),
    [],
  );

  async function contextHash(force = false): Promise<string | null | undefined> {
    if (isLocal || !scanId) return undefined;
    const key = `${scanId}|${modelKey}`;
    const known = accepted()[key];
    if (known && !force) return known;
    const data = await api<Preview>("POST", "/api/chat/preview", { scan_id: scanId, provider, model });
    const ok = await askPreview(data);
    setPreview(null);
    if (!ok) return null;
    sessionStorage.setItem(ACCEPTED, JSON.stringify({ ...accepted(), [key]: data.context_sha256 }));
    return data.context_sha256;
  }

  async function send(text: string) {
    if (!scanId || !modelKey || !text.trim() || busy) return;
    setError(null);
    const history: Message[] = [...messages.filter((m) => !m.failed), { role: "user", content: text.trim() }];
    setInput("");
    setBusy(true);
    try {
      let hash = await contextHash();
      if (hash === null) {
        setInput(text);
        return;
      }
      setMessages([...history, { role: "assistant", content: "" }]);
      const controller = new AbortController();
      abort.current = controller;
      const body = () => ({
        scan_id: scanId,
        provider,
        model,
        messages: history.map(({ role, content }) => ({ role, content })),
        context_sha256: hash,
      });
      let events;
      try {
        events = stream("POST", "/api/chat", body(), controller.signal);
        await run(events);
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          hash = await contextHash(true);
          if (hash === null) return;
          await run(stream("POST", "/api/chat", body(), controller.signal));
        } else {
          throw err;
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError(err instanceof Error ? err.message : String(err));
        setMessages((current) =>
          current.filter((m, i) => !(i === current.length - 1 && m.role === "assistant" && !m.content)),
        );
      }
    } finally {
      setBusy(false);
      abort.current = null;
    }
  }

  async function run(events: AsyncGenerator<{ event: string; data: Record<string, unknown> }>) {
    for await (const { event, data } of events) {
      if (event === "meta") setCitations(data.finding_ids as Record<string, string>);
      if (event === "status") {
        const status = String(data.text ?? "");
        setMessages((current) => {
          const next = [...current];
          const last = next[next.length - 1];
          if (last) next[next.length - 1] = { ...last, status };
          return next;
        });
      }
      if (event === "text") {
        const piece = String(data.text ?? "");
        setMessages((current) => {
          const next = [...current];
          const last = next[next.length - 1];
          if (last) next[next.length - 1] = { ...last, content: last.content + piece, status: undefined };
          return next;
        });
      }
      if (event === "error" || event === "refusal") {
        const note = String(data.text ?? "The model could not answer.");
        setMessages((current) => {
          const next = [...current];
          const last = next[next.length - 1];
          if (last)
            next[next.length - 1] = {
              ...last,
              note,
              status: undefined,
              failed: event === "error" && !last.content,
            };
          return next;
        });
      }
      if (event === "done" && data.output_tokens) {
        const note = `${String(data.model ?? model)} · ${String(data.input_tokens ?? "?")} in / ${String(data.output_tokens)} out`;
        setMessages((current) => {
          const next = [...current];
          const last = next[next.length - 1];
          if (last) next[next.length - 1] = { ...last, note };
          return next;
        });
      }
    }
  }

  const components = useMemo(
    () => ({
      a: ({ href, children }: { href?: string; children?: ReactNode }) => {
        const id = href?.startsWith("#cite-") ? href.slice(6) : null;
        const findingId = id ? citations[id] : undefined;
        if (!findingId) return <span>{children}</span>;
        return (
          <button
            type="button"
            onClick={() => navigate("findings", { finding: findingId })}
            className="mx-0.5 rounded-md bg-accent/15 px-1.5 py-px font-mono text-[11.5px] font-semibold text-accent-soft ring-1 ring-accent/30 ring-inset transition-colors hover:bg-accent/30"
          >
            {children}
          </button>
        );
      },
      img: () => null,
      pre: ({ children }: { children?: ReactNode }) => {
        const text = textOf(children);
        return (
          <div className="my-2 overflow-hidden rounded-lg border border-line bg-[#05070a]">
            <div className="flex h-7 items-center justify-between border-b border-line bg-ink-900/70 pr-1 pl-3">
              <span className="font-mono text-[10.5px] tracking-[0.08em] text-dim uppercase">code</span>
              <CopyButton text={text} />
            </div>
            <pre className="scroll-thin overflow-x-auto p-3 font-mono text-[12.5px] leading-relaxed text-[#d7deea]">
              {children}
            </pre>
          </div>
        );
      },
    }),
    [citations],
  );

  if (!report || !scanId)
    return (
      <Empty title="Choose an audit to chat about">
        Run an audit first, then ask questions about its results.
      </Empty>
    );
  if (overview && models.length === 0) {
    return (
      <Empty title="No model available yet">
        Start LM Studio or Ollama with a local model, or add an Anthropic or OpenAI key.{" "}
        <button type="button" className="text-accent-soft hover:underline" onClick={() => navigate("models")}>
          Open Models
        </button>
      </Empty>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="mb-1 font-mono text-[10.5px] font-medium tracking-[0.14em] text-dim uppercase">
            Assist
          </div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em]">Chat</h1>
          <p className="mt-0.5 text-[12.5px] text-muted">
            Answers come from this audit's report only, and cite findings like [F2].
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={cx(
              "inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 font-mono text-[10.5px] font-medium ring-1 ring-inset",
              isLocal ? "bg-signal/10 text-signal ring-signal/30" : "bg-cyan/10 text-cyan ring-cyan/30",
            )}
          >
            {isLocal ? <HardDrive className="size-3" /> : <Cloud className="size-3" />}
            {isLocal ? "stays on this computer" : "sent to the provider"}
          </span>
          {models.length > 0 ? (
            <ModelPicker
              models={models}
              value={modelKey}
              onChange={(k) => {
                setModelKey(k);
                localStorage.setItem("d3argus.model", k);
              }}
            />
          ) : (
            <Spinner />
          )}
        </div>
      </div>

      <div className="panel scroll-thin relative min-h-0 flex-1 overflow-y-auto">
        {messages.length === 0 && (
          <div className="relative mx-auto max-w-xl px-6 py-12 text-center">
            <div className="mx-auto mb-4 flex size-11 items-center justify-center rounded-2xl border border-accent/30 bg-accent/10 text-accent-soft shadow-[0_0_30px_-6px_rgb(123_97_255/0.6)]">
              <Sparkles className="size-5" />
            </div>
            <p className="text-[16px] font-semibold tracking-[-0.01em]">Ask about this audit</p>
            <p className="mt-1.5 text-muted">
              The model sees the verdict, the route map and every finding with its masked evidence. It cannot
              open files or run anything.
            </p>
            <div className="mt-6 grid gap-2 text-left sm:grid-cols-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => void send(s)}
                  className="rounded-xl border border-line bg-ink-925/70 px-3.5 py-3 text-[12.5px] text-muted transition-colors hover:border-accent/40 hover:bg-ink-850 hover:text-fg"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="space-y-6 px-6 py-5">
          {messages.map((message, index) =>
            message.role === "user" ? (
              <div key={index} className="flex animate-rise justify-end gap-3">
                <div className="max-w-[78%] rounded-2xl rounded-tr-md bg-gradient-to-b from-ink-750 to-ink-800 px-3.5 py-2.5 whitespace-pre-wrap ring-1 ring-line-strong">
                  {message.content}
                </div>
                <div className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-ink-750 text-muted ring-1 ring-line-strong">
                  <User className="size-3.5" />
                </div>
              </div>
            ) : (
              <div key={index} className="flex animate-rise gap-3">
                <div
                  className={cx(
                    "flex size-7 shrink-0 items-center justify-center rounded-lg ring-1",
                    isLocal
                      ? "bg-signal/10 text-signal ring-signal/30"
                      : "bg-accent/12 text-accent-soft ring-accent/30",
                  )}
                >
                  <Bot className="size-3.5" />
                </div>
                <div className="min-w-0 max-w-[88%] flex-1">
                  {message.status && !message.content && (
                    <div className="flex items-center gap-2 font-mono text-[11.5px] text-signal">
                      <Spinner className="border-t-signal" />
                      {message.status}
                    </div>
                  )}
                  {message.content ? (
                    <div className="prose-chat">
                      <Markdown skipHtml components={components}>
                        {withCitations(message.content)}
                      </Markdown>
                      {busy && index === messages.length - 1 && (
                        <span className="ml-0.5 inline-block h-[14px] w-[7px] translate-y-[2px] animate-blink rounded-[1px] bg-accent-soft" />
                      )}
                    </div>
                  ) : (
                    !message.note &&
                    !message.status && (
                      <div className="flex gap-1 py-2">
                        <span className="size-1.5 animate-pulse rounded-full bg-dim" />
                        <span className="size-1.5 animate-pulse rounded-full bg-dim [animation-delay:150ms]" />
                        <span className="size-1.5 animate-pulse rounded-full bg-dim [animation-delay:300ms]" />
                      </div>
                    )
                  )}
                  {(message.note || (message.content && !busy)) && (
                    <div className="mt-1.5 flex items-center gap-2">
                      {message.note && (
                        <span
                          className={cx(
                            "font-mono text-[10.5px]",
                            message.failed ? "text-[#ff8ea2]" : "text-dim",
                          )}
                        >
                          {message.note}
                        </span>
                      )}
                      {message.content && <CopyButton text={message.content} />}
                    </div>
                  )}
                </div>
              </div>
            ),
          )}
          <div ref={bottom} />
        </div>
      </div>

      {error && (
        <div className="mt-2">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}

      <form
        className="relative mt-3"
        onSubmit={(event) => {
          event.preventDefault();
          void send(input);
        }}
      >
        <div className="panel flex items-end gap-2 p-2 focus-within:border-accent/50 focus-within:shadow-[0_0_0_3px_rgb(123_97_255/0.12)]">
          <textarea
            aria-label="Message"
            rows={2}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send(input);
              }
            }}
            placeholder="Ask about a finding, a route, or how to fix something…"
            className="scroll-thin min-h-11 flex-1 resize-none bg-transparent px-2 py-1.5 text-[13.5px] placeholder:text-dim focus:outline-none"
          />
          {busy ? (
            <Button
              aria-label="Stop"
              onClick={() => abort.current?.abort()}
              className="size-9 rounded-xl p-0"
            >
              <Square className="size-3.5" fill="currentColor" />
            </Button>
          ) : (
            <Button
              type="submit"
              variant="primary"
              aria-label="Send"
              disabled={!input.trim() || !modelKey}
              className="size-9 rounded-xl p-0"
            >
              <ArrowUp className="size-4" />
            </Button>
          )}
        </div>
        <div className="mt-1.5 flex justify-between px-1 text-[11px] text-dim">
          <span>
            <Kbd>↵</Kbd> send · <Kbd>⇧↵</Kbd> new line
          </span>
          <span>The model has no tools: it cannot read your files or run anything.</span>
        </div>
      </form>
      {preview && (
        <PreviewDialog
          preview={preview.data}
          onAccept={() => preview.resolve(true)}
          onCancel={() => preview.resolve(false)}
        />
      )}
    </div>
  );
}
