# Support matrix

> Statuses reflect the current release. An entry changes to *supported* only when it has detection logic, tests against labeled fixtures and documented limitations. A model being able to read a framework's code does not count as support.

**Legend:** `planned` · `partial` · `supported` · `dynamic only` (cannot be established statically)

## Languages and frameworks

| Stack | Target phase | Status | Notes |
| --- | --- | --- | --- |
| JavaScript / TypeScript | 2–3 | planned | tree-sitter parsing |
| Node.js (Express-style routers) | 3 | planned | Route and middleware extraction |
| Next.js (App Router, route handlers, server actions, middleware) | 3 | planned | Pages Router afterwards |
| React | 3 | planned | Client-side checks only: dangerous HTML sinks, secrets in client bundles, authorization done only in the UI |
| Python | 2–3 | planned | stdlib `ast` |
| FastAPI | 3 | planned | Routers, dependencies, Pydantic models |
| Prisma | 3 | planned | Schema models, raw query usage, tenant-scoping heuristics |
| PostgreSQL (SQL migrations) | 3 | planned | Row-level security policies present in migrations |
| Dockerfile | 2 | partial | Trivy checks; Compose files not yet covered |
| Docker Compose | 3 | planned | |
| GitHub Actions | 2 | partial | Script injection and unpinned actions; permissions and `pull_request_target` planned |
| Deployment config (`vercel.json`, `netlify.toml`) | 3 | planned | Headers and redirects as declared, not as served |

Other languages and frameworks will come through adapters, prioritized by demand and benchmark results.

## Control families

| Family | Primary method | Static limits |
| --- | --- | --- |
| Injection (SQL, NoSQL, command, template) (**partial**: SQL and command injection rules for Python, JS/TS, Prisma, GitHub Actions) | SAST + context graph + review | Sanitizers defined in unusual ways may be missed |
| XSS | SAST + review | Framework auto-escaping assumed unless bypassed |
| SSRF, open redirect, path traversal | SAST + review | Allowlists configured outside code are invisible |
| Broken access control, IDOR/BOLA | Context graph + review | Out-of-repo controls such as DB policies or gateways |
| Tenant isolation | Context graph + review | Same as above; business rules assumed explicitly |
| Authentication and sessions | Rules + review | Identity-provider configuration lives outside the repository |
| Secrets (**supported**) | Gitleaks on files and git history + redaction | Unknown formats; verification against live services is never done |
| Vulnerable dependencies (**supported** for lockfiles) | OSV-Scanner with a local database | Reachability not yet assessed |
| Container and CI configuration | Trivy + own rules | Declared config, not running state |
| Security headers, CSP, CORS, TLS | Rules + review | `dynamic only` for what is actually served |
| Business logic, payments, webhooks | Review | Always reported as hypotheses with assumptions |
| Rate limiting, race conditions | Review | Presence can be checked; effectiveness is `dynamic only` |
