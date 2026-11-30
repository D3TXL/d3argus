# Dashboard

`d3argus dashboard` opens a local web app on top of the same engine as the CLI. Run audits, read
the findings with their evidence, see the application's attack surface, ask questions about an
audit, and manage the models those answers come from.

```console
$ d3argus dashboard
d3argus dashboard
Open this address (it contains this session's access token):
  http://127.0.0.1:53817/#token=…
Listening on 127.0.0.1 only. Press Ctrl+C to stop.
```

| Option | Description |
| --- | --- |
| `--port`, `-p` | Port on 127.0.0.1. Default: any free port. |
| `--no-browser` | Print the address instead of opening it. |

The interface ships inside the Python package. Installing d3argus never needs Node.js.

## Pages

<p align="center">
  <img src="assets/dashboard-finding.png" alt="A finding opened in the dashboard: a record loaded by id without an owner filter, with the audited code, the missing control and how to fix it" width="100%">
</p>

| Page | What it shows |
| --- | --- |
| **Overview** | The verdict and its reasons, findings by severity (confirmed and not), the attack surface in numbers, the most severe findings, and each scanner's result and timing. |
| **Audits** | A form to audit a local folder, with live progress, and the history of audits. Deleting an audit removes it and its findings from this machine. |
| **Findings** | Filter by severity, status and text. Each finding opens with its description, the exact code that was audited, absence evidence when that is all there is, the fix for beginners and for professionals, and its CWE, OWASP and fingerprint. |
| **Attack surface** | Every route from the [context engine](architecture/context.md): method, path, guards with their source location, data access with the fields it filters on, and the review items tied to it. |
| **Chat** | Questions about one audit, answered from its report. See below. |
| **Models** | Local models through Ollama (list, download with progress, remove) and API keys for Anthropic and OpenAI. |
| **Data sent** | Every chat request: when, where, which model, how many bytes, how many values were masked, and the token counts the provider reported. Content is never stored. |
| **Environment** | Which scanners are installed, with versions, and the limits of the selected audit. |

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

**Local models** need [Ollama](https://ollama.com). d3argus never installs or starts it. When it
runs on `127.0.0.1:11434` (or another loopback address in `OLLAMA_HOST`), the Models page lists the
downloaded models, downloads new ones by name with progress, and removes them. Non-loopback
`OLLAMA_HOST` values are ignored.

**Cloud models** need an API key. Keys are written to the operating system's keychain (macOS
Keychain, Windows Credential Locker, the Secret Service on Linux), never to d3argus's files, and the
dashboard only ever shows their last four characters. `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` in
the environment are used when no key is stored. The model list comes from the provider's API, so
new models appear without an update. For Anthropic, Claude Opus 5.5 is selected by default when the
key can use it.

## Security model

The dashboard is a local server, and any web page you visit can try to talk to it. The defenses,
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

## Developing the interface

The interface lives in [`web/`](../web) (React, TypeScript, Tailwind CSS, Vite). The build is
written to `src/d3argus/api/static/` and committed; CI checks that it matches the sources.

```console
$ d3argus dashboard --port 8765 --no-browser     # terminal 1: the API
$ cd web && npm ci && npm run dev                 # terminal 2: the interface with hot reload
```

Open the Vite address with the `#token=…` fragment printed in terminal 1. Before committing, run
`npm run format && npm run build`. The end-to-end tests drive a real browser against a real server:
`D3ARGUS_E2E=1 uv run pytest tests/e2e`.
