import {
  Cpu,
  Download,
  ExternalLink,
  HardDrive,
  KeyRound,
  MessagesSquare,
  Power,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, stream, type KeyState, type ModelEntry, type ModelsOverview } from "../api";
import { ModelCatalog } from "../components/ModelCatalog";
import { useToast } from "../components/Toaster";
import {
  Button,
  Card,
  ErrorNote,
  Field,
  LoadingPage,
  PageHeader,
  Spinner,
  cx,
  inputClass,
} from "../components/ui";
import { bytes } from "../format";
import { navigate } from "../state";

const MODEL_KEY = "d3argus.model";

function openInChat(model: ModelEntry) {
  localStorage.setItem(MODEL_KEY, `${model.provider}:${model.id}`);
  navigate("chat");
}

function Runtime({ on, label }: { on: boolean; label: string }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 font-mono text-[10.5px] font-medium ring-1 ring-inset",
        on ? "bg-signal/10 text-signal ring-signal/30" : "bg-ink-800 text-dim ring-line-strong",
      )}
    >
      <span
        className={cx(
          "size-1.5 rounded-full",
          on ? "bg-signal shadow-[0_0_6px_var(--color-signal)]" : "bg-dim",
        )}
      />
      {label}
    </span>
  );
}

function ModelRow({ model, actions }: { model: ModelEntry; actions: ReactNode }) {
  return (
    <li className="group flex items-center gap-3 px-4 py-3 transition-colors hover:bg-ink-850/60">
      <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-ink-850 text-muted">
        <Cpu className="size-4" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate font-medium">{model.name}</span>
          {model.loaded && (
            <span className="rounded bg-signal/12 px-1.5 font-mono text-[10px] font-semibold tracking-[0.06em] text-signal">
              IN MEMORY
            </span>
          )}
        </div>
        <div className="truncate font-mono text-[11px] text-dim">
          {[model.name !== model.id ? model.id : null, model.details, bytes(model.size_bytes)]
            .filter(Boolean)
            .join(" · ")}
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-1.5">{actions}</div>
    </li>
  );
}

function LMStudio({ overview, reload }: { overview: ModelsOverview; reload: () => Promise<void> }) {
  const studio = overview.lmstudio;
  const toast = useToast();
  const [starting, setStarting] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  async function startServer() {
    setStarting(true);
    try {
      await api("POST", "/api/models/lmstudio/server");
      toast({ title: "LM Studio server started", body: "Listening on 127.0.0.1 only.", tone: "success" });
      await reload();
    } catch (err) {
      toast({
        title: "LM Studio did not start",
        body: err instanceof Error ? err.message : String(err),
        tone: "error",
      });
    } finally {
      setStarting(false);
    }
  }

  async function unload(model: ModelEntry) {
    setBusy(model.id);
    try {
      await api("POST", "/api/models/lmstudio/unload", { model: model.id });
      toast({ title: `${model.name} unloaded`, body: "Its memory is free again.", tone: "success" });
      await reload();
    } catch (err) {
      toast({
        title: "Could not unload",
        body: err instanceof Error ? err.message : String(err),
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card
      title="LM Studio"
      icon={<HardDrive />}
      action={
        <Runtime
          on={studio.running}
          label={studio.running ? "server on 127.0.0.1" : studio.installed ? "server off" : "not installed"}
        />
      }
      padded={false}
    >
      {!studio.installed ? (
        <div className="px-4 py-4">
          <p className="font-medium">LM Studio is not installed.</p>
          <p className="mt-1 max-w-2xl text-muted">
            LM Studio runs models such as Qwen, Llama and Mistral on your Mac with Apple's MLX. d3argus lists
            the models you download there and never installs anything itself.
          </p>
          <a
            href="https://lmstudio.ai"
            target="_blank"
            rel="noreferrer noopener"
            className="mt-3 inline-flex h-8 items-center gap-1.5 rounded-lg bg-ink-800 px-3 text-[13px] ring-1 ring-line-strong ring-inset hover:bg-ink-750"
          >
            Get LM Studio <ExternalLink className="size-3.5" />
          </a>
        </div>
      ) : (
        <>
          {!studio.running && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-[#f5c451]/[0.04] px-4 py-3">
              <p className="text-[12.5px] text-muted">
                The server is off. Your models are listed from disk; start the server to chat with them. It is
                bound to 127.0.0.1, never to the network.
              </p>
              <Button variant="signal" onClick={() => void startServer()} disabled={starting}>
                {starting ? <Spinner /> : <Power className="size-4" />} Start server
              </Button>
            </div>
          )}
          {studio.models.length === 0 ? (
            <p className="px-4 py-4 text-muted">No language models downloaded in LM Studio yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {studio.models.map((model) => (
                <ModelRow
                  key={model.id}
                  model={model}
                  actions={
                    <>
                      {model.loaded && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busy === model.id}
                          onClick={() => void unload(model)}
                        >
                          {busy === model.id ? <Spinner /> : "Unload"}
                        </Button>
                      )}
                      <Button size="sm" disabled={!studio.running} onClick={() => openInChat(model)}>
                        <MessagesSquare className="size-3.5" /> Use in chat
                      </Button>
                    </>
                  }
                />
              ))}
            </ul>
          )}
          <p className="border-t border-line px-4 py-2.5 text-[11.5px] text-dim">
            A model is loaded on first use with a context window sized to the audit, so the whole report fits.
          </p>
        </>
      )}
    </Card>
  );
}

// Examples only: the Ollama library changes over time, and any model name it knows can be typed.
const EXAMPLES = ["llama3.2:3b", "qwen2.5-coder:7b", "mistral:7b", "gemma2:9b"];

interface Pull {
  model: string;
  status: string;
  completed: number | null;
  total: number | null;
  error: string | null;
}

function LocalModels({ overview, reload }: { overview: ModelsOverview; reload: () => Promise<void> }) {
  const [name, setName] = useState("");
  const [pull, setPull] = useState<Pull | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { ollama } = overview;

  async function download(model: string) {
    setError(null);
    setPull({ model, status: "starting", completed: null, total: null, error: null });
    try {
      for await (const { data } of stream("POST", "/api/models/ollama/pull", { model })) {
        const step = data as unknown as {
          status: string;
          completed: number | null;
          total: number | null;
          error: string | null;
        };
        setPull({ model, ...step });
      }
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function remove(model: string) {
    if (!window.confirm(`Remove ${model} from this computer? You can download it again later.`)) return;
    try {
      await api("DELETE", `/api/models/ollama/${encodeURIComponent(model).replace(/%2F/g, "/")}`);
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!ollama.running) {
    return (
      <Card title="Ollama" icon={<HardDrive />} action={<Runtime on={false} label="not running" />}>
        <p className="font-medium">Ollama is not running on this computer.</p>
        <p className="mt-1 max-w-2xl text-muted">
          Local models run entirely on your machine: nothing from your audits leaves it. Install Ollama, start
          it, and come back. d3argus looks for it on 127.0.0.1:11434 and never installs anything itself.
        </p>
        <div className="mt-3 flex gap-2">
          <a
            href="https://ollama.com/download"
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-ink-800 px-3 text-[13px] ring-1 ring-line-strong ring-inset hover:bg-ink-750"
          >
            Get Ollama <ExternalLink className="size-3.5" />
          </a>
          <Button onClick={() => void reload()}>Check again</Button>
        </div>
      </Card>
    );
  }

  const percent = pull?.total ? Math.round(((pull.completed ?? 0) / pull.total) * 100) : null;
  return (
    <Card
      title="Ollama"
      icon={<HardDrive />}
      action={<Runtime on label={`v${ollama.version ?? "?"} · 127.0.0.1`} />}
      padded={false}
    >
      {ollama.models.length === 0 ? (
        <p className="px-4 py-3 text-muted">No models downloaded yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {ollama.models.map((m) => (
            <ModelRow
              key={m.id}
              model={m}
              actions={
                <>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={`Remove ${m.id}`}
                    onClick={() => void remove(m.id)}
                  >
                    <Trash2 className="size-3.5" />
                  </Button>
                  <Button size="sm" onClick={() => openInChat(m)}>
                    <MessagesSquare className="size-3.5" /> Use in chat
                  </Button>
                </>
              }
            />
          ))}
        </ul>
      )}
      <form
        className="space-y-3 border-t border-line p-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) void download(name.trim());
        }}
      >
        <Field
          label="Download a model"
          hint="Any name from the Ollama library. Larger models answer better and need more memory."
        >
          <div className="flex gap-2">
            <input
              className={cx(inputClass, "w-full font-mono")}
              placeholder="qwen2.5-coder:7b"
              value={name}
              onChange={(event) => setName(event.target.value)}
              spellCheck={false}
            />
            <Button
              type="submit"
              variant="primary"
              disabled={!name.trim() || (pull !== null && !pull.error && pull.status !== "success")}
            >
              <Download className="size-4" /> Download
            </Button>
          </div>
        </Field>
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => setName(example)}
              className="rounded-md bg-ink-800 px-2 py-0.5 font-mono text-[11.5px] text-muted ring-1 ring-line ring-inset hover:text-fg"
            >
              {example}
            </button>
          ))}
        </div>
        {pull && (
          <div aria-live="polite" className="rounded-lg border border-line bg-ink-925 p-3 text-[12.5px]">
            <div className="flex justify-between">
              <span className="font-mono">{pull.model}</span>
              <span
                className={cx(
                  pull.error ? "text-[#ff8ea2]" : pull.status === "success" ? "text-signal" : "text-muted",
                )}
              >
                {pull.error ?? (pull.status === "success" ? "ready" : pull.status)}
                {percent !== null && !pull.error && pull.status !== "success" && ` · ${percent}%`}
              </span>
            </div>
            {percent !== null && !pull.error && (
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-800">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-accent to-signal transition-[width]"
                  style={{ width: `${percent}%` }}
                />
              </div>
            )}
            {pull.total !== null && pull.status !== "success" && (
              <div className="mt-1 text-dim">
                {bytes(pull.completed)} of {bytes(pull.total)}
              </div>
            )}
          </div>
        )}
        {error && <ErrorNote>{error}</ErrorNote>}
      </form>
    </Card>
  );
}

function CloudProvider({
  name,
  label,
  state,
  keychain,
  reload,
}: {
  name: "anthropic" | "openai";
  label: string;
  state: KeyState;
  keychain: string | null;
  reload: () => Promise<void>;
}) {
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    try {
      await api("PUT", `/api/keys/${name}`, { key });
      setKey("");
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function remove() {
    try {
      await api("DELETE", `/api/keys/${name}`);
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <Card
      title={label}
      icon={<KeyRound />}
      action={<Runtime on={state.configured} label={state.configured ? "key set" : "no key"} />}
    >
      <p className="text-[12.5px]">
        {state.configured ? (
          <span className="text-signal">
            Key set{" "}
            {state.source === "keychain" ? `in ${keychain ?? "the keychain"}` : "from the environment"} · ••••
            {state.hint}
          </span>
        ) : (
          <span className="text-muted">No key set.</span>
        )}
      </p>
      {!state.configured && (
        <p className="mt-1.5 text-[12px] leading-relaxed text-dim">
          {name === "anthropic" ? (
            <>
              Needs an API key from the Anthropic Console (console.anthropic.com → API keys), billed per use.
              A chat subscription, or signing in to Anthropic's own apps, does not include API access.
            </>
          ) : (
            <>
              Needs an API key from the OpenAI platform (platform.openai.com → API keys), billed per use. A
              ChatGPT subscription does not include API access.
            </>
          )}
        </p>
      )}
      <form
        className="mt-3 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <input
          type="password"
          autoComplete="off"
          aria-label={`${label} API key`}
          className={cx(inputClass, "w-full font-mono")}
          placeholder={state.configured ? "Replace the key" : "Paste an API key"}
          value={key}
          onChange={(event) => setKey(event.target.value)}
          disabled={!keychain}
        />
        <Button type="submit" variant="primary" disabled={!key || !keychain}>
          Save
        </Button>
        {state.source === "keychain" && (
          <Button variant="danger" onClick={() => void remove()}>
            Remove
          </Button>
        )}
      </form>
      {!keychain && (
        <p className="mt-2 text-[12px] text-[#f7d687]">
          No keychain is available here. Set {name === "anthropic" ? "ANTHROPIC_API_KEY" : "OPENAI_API_KEY"}{" "}
          in the environment instead.
        </p>
      )}
      {error && (
        <div className="mt-2">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}
    </Card>
  );
}

export function Models() {
  const [overview, setOverview] = useState<ModelsOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setOverview(await api<ModelsOverview>("GET", "/api/models"));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload]);

  return (
    <>
      <PageHeader
        eyebrow="Assist"
        title="Models"
        subtitle="Models answer questions in Chat. Local models keep everything on this computer; cloud models receive only what the preview shows."
        actions={<Button onClick={() => void reload()}>Refresh</Button>}
      />
      {error && <ErrorNote>{error}</ErrorNote>}
      {!overview ? (
        <LoadingPage />
      ) : (
        <div className="space-y-5">
          <div className="font-mono text-[10.5px] tracking-[0.14em] text-dim uppercase">On this computer</div>
          <div className="grid gap-5 xl:grid-cols-2">
            <LMStudio overview={overview} reload={reload} />
            <LocalModels overview={overview} reload={reload} />
          </div>
          <div className="pt-3">
            <ModelCatalog onInstalled={reload} />
          </div>
          <div className="pt-4 font-mono text-[10.5px] tracking-[0.14em] text-dim uppercase">
            Cloud · needs an API key
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            <CloudProvider
              name="anthropic"
              label="Anthropic"
              state={overview.providers.anthropic}
              keychain={overview.keychain}
              reload={reload}
            />
            <CloudProvider
              name="openai"
              label="OpenAI"
              state={overview.providers.openai}
              keychain={overview.keychain}
              reload={reload}
            />
          </div>
          <p className="text-[12px] text-dim">
            Keys are kept in {overview.keychain ?? "the operating system's keychain"}, never in d3argus's own
            files, and the dashboard never shows them again. Listing a provider's models sends only the key.
          </p>
        </div>
      )}
    </>
  );
}
