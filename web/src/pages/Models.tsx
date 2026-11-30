import { Download, ExternalLink, HardDrive, KeyRound, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, stream, type KeyState, type ModelsOverview } from "../api";
import { Button, Card, ErrorNote, Field, PageHeader, Spinner, cx, inputClass } from "../components/ui";
import { bytes } from "../format";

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
      <Card
        title={
          <span className="flex items-center gap-2">
            <HardDrive className="size-4 text-dim" /> Local models
          </span>
        }
      >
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
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink-800 px-3 text-[13px] ring-1 ring-inset ring-line hover:bg-ink-700"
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
      title={
        <span className="flex items-center gap-2">
          <HardDrive className="size-4 text-dim" /> Local models
        </span>
      }
      action={<span className="text-[12px] text-dim">Ollama {ollama.version}</span>}
      padded={false}
    >
      {ollama.models.length === 0 ? (
        <p className="px-4 py-3 text-muted">No models downloaded yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {ollama.models.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
              <span>
                <span className="font-mono">{m.id}</span>
                <span className="block text-[12px] text-dim">
                  {[m.details, bytes(m.size_bytes)].filter(Boolean).join(" · ")}
                </span>
              </span>
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Remove ${m.id}`}
                onClick={() => void remove(m.id)}
              >
                <Trash2 className="size-3.5" />
              </Button>
            </li>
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
              className="rounded bg-ink-800 px-2 py-0.5 font-mono text-[11.5px] text-muted hover:text-fg"
            >
              {example}
            </button>
          ))}
        </div>
        {pull && (
          <div aria-live="polite" className="rounded-md border border-line bg-ink-950/50 p-3 text-[12.5px]">
            <div className="flex justify-between">
              <span className="font-mono">{pull.model}</span>
              <span
                className={cx(
                  pull.error ? "text-red-300" : pull.status === "success" ? "text-emerald-300" : "text-muted",
                )}
              >
                {pull.error ?? (pull.status === "success" ? "ready" : pull.status)}
                {percent !== null && !pull.error && pull.status !== "success" && ` · ${percent}%`}
              </span>
            </div>
            {percent !== null && !pull.error && (
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-800">
                <div
                  className="h-full rounded-full bg-accent transition-[width]"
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
      title={
        <span className="flex items-center gap-2">
          <KeyRound className="size-4 text-dim" /> {label}
        </span>
      }
    >
      <p className="text-[12.5px]">
        {state.configured ? (
          <span className="text-emerald-300">
            Key set{" "}
            {state.source === "keychain" ? `in ${keychain ?? "the keychain"}` : "from the environment"} · ••••
            {state.hint}
          </span>
        ) : (
          <span className="text-muted">No key set.</span>
        )}
      </p>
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
        <p className="mt-2 text-[12px] text-amber-200">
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
        title="Models"
        subtitle="Models answer questions in Chat. Local models keep everything on this computer; cloud models receive what the preview shows."
      />
      {error && <ErrorNote>{error}</ErrorNote>}
      {!overview ? (
        <Spinner />
      ) : (
        <div className="space-y-4">
          <LocalModels overview={overview} reload={reload} />
          <div className="grid gap-4 md:grid-cols-2">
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
