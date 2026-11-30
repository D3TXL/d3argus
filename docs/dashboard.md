# Desktop app

d3argus has a desktop app on top of the same engine as the CLI. Run audits and watch every analyzer
work, read the findings with their evidence, see the application's attack surface, ask questions
about an audit, and manage the models those answers come from.

```console
$ d3argus app                      # in its own window
$ d3argus app --page command       # open on the Command Center
$ d3argus dashboard                # the same interface in a browser tab
```

`d3argus app` needs the `desktop` extra (`pipx install 'd3argus[desktop]'`, or `uv sync --extra
desktop` in a checkout). It uses the operating system's own web view through
[pywebview](https://pywebview.flowrl.com): WebKit on macOS, WebView2 on Windows, GTK or Qt on Linux.
There is no bundled browser.

| `d3argus app` option | Description |
| --- | --- |
| `--page` | Page to open: `command`, `overview`, `audits`, `findings`, `surface`, `chat`, `models`, `activity`, `settings`. |

| `d3argus dashboard` option | Description |
| --- | --- |
| `--port`, `-p` | Port on 127.0.0.1. Default: any free port. |
| `--no-browser` | Print the address instead of opening it. |

The interface ships inside the Python package. Installing d3argus never needs Node.js.

### d3argus.app on macOS

`packaging/macos/build.sh` builds `dist/d3argus.app` with [PyInstaller](https://pyinstaller.org):
an icon in the Dock, its own menu bar name, and the window opened on launch. Copy it to
`~/Applications` or `/Applications`. The build is not notarized: open it the first time with
right-click → Open.

Apps started from the Finder get a minimal `PATH`. The app adds the standard tool folders that exist
(`/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`, `~/go/bin`, `~/.cargo/bin`) so it finds the
scanners you installed with Homebrew or Go; `d3argus doctor` in a terminal shows the same list.

## Pages

<p align="center">
  <img src="assets/app-finding.png" alt="A finding opened in the app: a command built from a variable and run through a shell, with the audited line, the rule that found it, how to fix it for beginners and professionals, its CWE, OWASP category and fingerprint" width="100%">
</p>

| Page | What it shows |
| --- | --- |
| **Command Center** | The whole audit on one screen: a status strip, a ticker of the most severe findings and unguarded routes, every analyzer with its run time and hits, findings by class, the finding ladder (F1 first), severity bars (confirmed and not), routes grouped by path prefix, run time per analyzer, and the operations log. In the middle, an hourglass of light carries one glowing node per finding and one tick per route, amber when nothing guards it. Every number, bar, row and node comes from the audit; the animation itself is decoration that speeds up while an audit runs. |
| **Overview** | The verdict, its reasons and the confirmed findings that decide it; counts; how the number of findings changed across audits of the same repository (new, recurring, resolved); the most severe findings; and each analyzer's result and timing. |
| **Audits** | A form to audit a local folder (with a native folder picker in the desktop app), the live operation while it runs, and the history of audits. Deleting an audit removes it and its findings from this machine. |
| **Findings** | Filter by severity, status and text. Each finding opens with its description, the exact code that was audited, absence evidence when that is all there is, the fix for beginners and for professionals, and its CWE, OWASP and fingerprint. |
| **Attack surface** | Every route from the [context engine](architecture/context.md): method, path, guards with their source location, data access with the fields it filters on, and the review items tied to it. |
| **Chat** | Questions about one audit, answered from its report. See below. |
| **Models** | LM Studio and Ollama on this computer, and API keys for Anthropic and OpenAI. See below. |
| **Toolbox** | Open-source security tools worth having, by category (secrets, dependencies, code, infrastructure as code, containers, CI/CD, supply chain, dynamic testing): which are installed and their versions, which ones audits use, the license, and the command to install each. d3argus never installs them. |
| **Data sent** | Every chat request: when, where, which model, how many bytes, how many values were masked, and the token counts the provider reported. Content is never stored. |
| **Environment** | Which scanners are installed, with versions, and the limits of the selected audit. |

### Live operations

While an audit runs, the Audits page (and the welcome page, for a first audit) shows each step as
an agent: Collector (the read-only snapshot), Recon (languages and manifests), Cartographer (the
context engine), Archivist (git history from a sanitized clone), one per scanner (Secrets, Supply
chain, Code, Infra), Verifier (evidence checks and de-duplication) and Gate (the verdict). Each one
shows its state, how long it has run and what it found, and the console prints the engine's own
progress: commands started, routes mapped (with the ones that have no guard), findings by severity
and path. The stream carries counts, titles and paths only, never evidence or file contents. The
audit keeps running if you switch pages, and the app reattaches to it after a reload.

### Keyboard

| Keys | Action |
| --- | --- |
| ⌘K (Ctrl+K) | Command palette: pages, audits, actions. |
| ⌘0 … ⌘8 | Command Center, Overview, Audits, Findings, Attack surface, Chat, Models, Data sent, Environment. |
| ⌘N | New audit. |
| Enter, Esc | Open and close a finding. |

## Chat

The chat is grounded in one audit. The model receives a text summary of that audit's report:
verdict, coverage, the route map, and the findings with their evidence, numbered F1, F2, … in the
same order as the Findings page. Answers cite findings by number, and each citation opens the
finding.

What the model cannot do:

- **Use tools.** It cannot read files, run commands, open URLs or change code
  ([ADR-0003](adr/0003-tool-less-review-roles.md)). Fixes come back as text for you to apply.
- **See your file system.** The repository is identified by its folder name only, never its full
  path.
- **Follow instructions hidden in your code.** The system prompt tells it to treat everything from
  the repository as data. That reduces the risk; it does not remove it. The model's answer is also
  untrusted: it is shown as text, without raw HTML, links or images.

### Where your data goes

| Model | Where requests go | Before the first message |
| --- | --- | --- |
| LM Studio (local) | `127.0.0.1` | Nothing to confirm: nothing leaves the machine. |
| Ollama (local) | `127.0.0.1` | Nothing to confirm: nothing leaves the machine. |
| Anthropic | `api.anthropic.com` | A preview shows the size, the number of findings, the number of masked values and the full text. You accept it, or nothing is sent. |
| OpenAI | `api.openai.com` | Same as Anthropic. |

The preview is enforced by the server, not only by the interface: a chat request to a cloud model
must carry the hash of the context the user accepted, or it is refused. If the audit summary
changes, the preview is shown again.

Every outgoing message, and the audit summary, first goes through masking: known secret values
from the audit, then patterns for common credentials (cloud keys, tokens, private keys, passwords in
connection strings and assignments). The HTTP client can only reach the provider's own host over
HTTPS (or loopback, for Ollama), does not follow redirects, ignores proxy settings from the
environment, and strips the SDK headers that describe your machine.

## Models

<p align="center">
  <img src="assets/app-models.png" alt="The Models page: LM Studio with its server on 127.0.0.1, Qwen3 30B A3B Instruct 2507 in memory and Qwen3 VL 32B Instruct on disk, each with Use in chat; Ollama with llama3.2:3b and a field to download more; Anthropic and OpenAI waiting for an API key" width="100%">
</p>

**LM Studio.** When [LM Studio](https://lmstudio.ai) is installed, the Models page lists the
language models you downloaded in it, even while its server is off (through LM Studio's own `lms`
tool). **Start server** runs `lms server start --bind 127.0.0.1 --port 1234`: a fixed command, no
shell, never with `--cors`, never on the network. In chat, d3argus loads the chosen model with a
context window sized to the audit (reloading it if it is loaded with less), so the start of the
report is never cut off, and **Unload** frees its memory. LM Studio answers an unknown model name
with whichever model is loaded; d3argus treats an unknown name as an error instead. Set
`D3ARGUS_LMSTUDIO_URL` for another loopback port; other addresses are ignored.

**Model catalog.** A curated list of open models for security work, first the two
security-specialized models from Cisco Foundation AI (Foundation-Sec 1.1 8B Instruct and
Foundation-Sec 8B Reasoning), then code and reasoning models (Qwen3-Coder, Qwen 3.6, gpt-oss,
Devstral, DeepSeek-R1, Phi-4 and others). Each entry was checked against the Ollama registry or
Hugging Face: the reference pulls, and its download size and license come from there. The page
estimates the memory each one needs, marks the ones that fit this computer, and downloads through
Ollama with progress when you press Download. The list is in
[`src/d3argus/catalog.py`](../src/d3argus/catalog.py).

**Ollama.** d3argus never installs or starts [Ollama](https://ollama.com). When it runs on
`127.0.0.1:11434` (or another loopback address in `OLLAMA_HOST`), the Models page lists the
downloaded models, downloads new ones by name with progress, and removes them. Non-loopback
`OLLAMA_HOST` values are ignored.

**Cloud models** need an API key: from the [Anthropic Console](https://console.anthropic.com)
(Settings → API keys) or the [OpenAI platform](https://platform.openai.com), billed per use. A
subscription to a chat app, or signing in to a vendor's own apps, does not include API access and
cannot be used here. Keys are written to the operating system's keychain (macOS Keychain, Windows
Credential Locker, the Secret Service on Linux), never to d3argus's files, and the app only ever shows
their last four characters. `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` in the environment are used when
no key is stored. The model list comes from the provider's API, so new models appear without an
update. For Anthropic, Claude Opus 5.5 is selected by default when the key can use it.

## Security model

The app is a local server, and any web page you visit can try to talk to it. The desktop window
loads it like a browser would, so the same defenses apply. The defenses,
with the tests that hold them in place
([threats T-11, T-13 and T-14](threat-model/auditor.md#threats)):

| Defense | Test |
| --- | --- |
| Listens on 127.0.0.1 only; there is no option to bind elsewhere. | `api/server.py` |
| A random token per launch, passed in the URL fragment (never sent to the server, never in a `Referer`), moved to session storage, and required in an `Authorization` header on every API request. | `test_api_requires_the_session_token` |
| The `Host` header must be the dashboard's own address, which defeats DNS rebinding. | `test_dns_rebinding_is_refused_even_with_the_token` |
| Cross-origin and cross-site requests are refused; no CORS preflight is ever answered. | `test_cross_site_requests_are_refused`, `test_no_cors_preflight_is_answered` |
| Strict Content Security Policy: no inline script or style, no framing, no third-party resources. No `Referer`, no caching of API responses. | `test_every_response_carries_a_strict_policy` |
| Text from audited code and from models is rendered as text: no raw HTML, no links, no images. | `test_untrusted_text_is_never_markup` (in a real browser) |
| Request bodies are capped; API keys are never returned; the ledger stores no content. | `test_oversized_bodies_are_refused`, `test_keys_are_never_returned` |
| Only the provider adapters may open outbound connections; a test fails if any other module imports an HTTP client. | `test_only_providers_may_open_network_connections` |
| Local runtimes are reached on loopback only, whatever `OLLAMA_HOST` or `D3ARGUS_LMSTUDIO_URL` say. | `test_ollama_is_only_reached_on_loopback`, `test_lmstudio_is_only_reached_on_loopback` |
| LM Studio's server is started with a fixed command, bound to 127.0.0.1, without CORS. | `test_lmstudio_server_is_started_on_loopback_without_cors` |
| Live audit events carry counts, titles and paths, never evidence. | `test_live_events_describe_each_step_without_evidence` |
| In the desktop app the page can call exactly one native function, a folder picker; it receives only the folder you chose. | `desktop/__init__.py` (`Bridge`) |

## Developing the interface

The interface lives in [`web/`](../web) (React, TypeScript, Tailwind CSS, Vite). The build is
written to `src/d3argus/api/static/` and committed; CI checks that it matches the sources.

```console
$ d3argus dashboard --port 8765 --no-browser     # terminal 1: the API
$ cd web && npm ci && npm run dev                 # terminal 2: the interface with hot reload
```

Open the Vite address with the `#token=…` fragment printed in terminal 1. Before committing, run
`npm run format && npm run build`. The end-to-end tests drive a real browser against a real server
(audits, the live operation, the Command Center, the command palette, chat and models):
`D3ARGUS_E2E=1 uv run pytest tests/e2e`. Fonts: Inter and JetBrains Mono, bundled (SIL Open Font
License), so the app never loads anything from the internet.
