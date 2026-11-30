# Context engine

Scanners look at code one pattern at a time. Most serious web vulnerabilities only show up across a
path instead: a request reaches a handler, passes (or skips) some middleware, and touches data. The
context engine recovers that path from the code and stores it as `context/v1` in every report.

```text
request ──▶ route ──▶ guards ──▶ handler ──▶ data access
            method     middleware   symbol     model.operation
            path       dependency   file:line  filter fields
            tags       auth call
```

Everything is recovered by **parsing**. No module is imported, no build step runs and no server is
started. JavaScript and TypeScript are parsed with
[tree-sitter](https://tree-sitter.github.io/tree-sitter/); Python with the standard library
[`ast`](https://docs.python.org/3/library/ast.html) module.

## What it recognizes

| Framework | Routes | Guards | Notes |
| --- | --- | --- | --- |
| Next.js App Router | `app/**/route.{ts,js}` exports (`GET`, `POST`, …), including `export const { GET, POST } = handlers` | auth calls in the handler (`auth()`, `getServerSession()`, …); auth wrappers (`withAuth(...)`); `middleware.ts` or `proxy.ts` (Next.js 16) with its `matcher` | Route groups, private folders, catch-all and optional catch-all segments; monorepos (one Next.js project per `package.json`) |
| Next.js Pages Router | `pages/api/**` default exports, reported as method `ANY` | same as above | |
| Next.js server actions | exports of files that start with `"use server"` | auth calls in the action | Middleware never covers server actions; each one has to check on its own |
| Express | `app.get/post/…`, `router.*`, `app.all` | middleware arguments (`requireAuth`, `passport.authenticate(...)`), `app.use(guard)` in registration order, prefix-scoped `app.use("/api", guard)` | Routers imported across files with `require` or `import`, nested mounts with prefixes; session, CSRF and rate-limit middleware are not counted as guards |
| FastAPI | `@app.get`, `@router.post`, `api_route(methods=...)` | `Depends(...)` and `Security(...)` in defaults, `Annotated[..., Depends(...)]`, type aliases such as `CurrentUser` imported from another module, `dependencies=[...]` on the app, router, decorator or `include_router`; dependencies that themselves depend on an auth dependency | `include_router` across modules with prefixes; resource dependencies such as `get_db` are not counted as guards |

Data access is recorded for Prisma (`prisma.model.findUnique(...)`, `$queryRaw*`), SQLAlchemy
(`db.query(Model).filter(...)`, `session.get(Model, id)`, `select(Model).where(...)`) and raw SQL
(`text(...)`, `execute` with a string). For each access the engine records which fields the query
filters on, so `where: { id, orgId }` and `filter(Item.owner_id == user.id)` can be told apart from
a lookup by `id` alone.

Each route also gets tags: `admin`, `payments`, `webhook`, `destructive`, `by-identifier`,
`public-by-design` (login, health checks, auth callbacks…) and `sensitive`.

Test code (`tests/`, `__tests__/`, `*.test.ts`, `test_*.py`, fixtures and examples) is skipped, so a
server started in a test is not reported as part of the application.

## Review checks

Three checks turn the map into review items. All three rely on **absence** evidence: a control that
a route of its kind is expected to have was not found. That control may exist somewhere the parser
does not follow, so every finding is `needs_review` with low confidence and
`requires_dynamic_validation`. On its own it can raise a REVIEW REQUIRED verdict, never BLOCKED
([ADR-0004](../adr/0004-evidence-gated-adjudication.md)).

| Rule | Fires when | CWE |
| --- | --- | --- |
| `context/unauthenticated-sensitive-route` | A route that writes data, reads a record by identifier, or sits under an admin, billing or account path has no guard, and is not public by design. | CWE-306, CWE-862 |
| `context/unverified-webhook` | A webhook receiver has no signature verification in its handler or middleware (`constructEvent`, `webhooks.verify`, `hmac.compare_digest`, `timingSafeEqual`, …). | CWE-345, CWE-347 |
| `context/unscoped-record-access` | A signed-in route loads, updates or deletes one record by identifier, the query has no owner or tenant field, the handler never reads one afterwards, and no admin or role guard applies. | CWE-639 |

Fingerprints are built from the rule, framework, method and path, so they survive code moving
around in the file.

## Accuracy

The engine is measured against small applications with hand-labeled ground truth in
[`tests/fixtures/apps`](../../tests/fixtures/apps): a Next.js SaaS, an Express API and a FastAPI
service, 29 routes in total, each mixing the patterns above. The test suite requires at least 95%
precision and recall on (method, path, guarded) for each one, and the exact expected set of review
findings. Today both are 100% on these fixtures.

These fixtures were written alongside the engine, so they show that the supported patterns work;
they say little about accuracy on real codebases. That will be measured on open-source applications
in the [Phase 9 benchmark](../../ROADMAP.md#phase-9-hardening-and-benchmark).

## Known limits

- **Calls are not followed across functions.** An auth check inside a helper the handler calls is
  only seen if the helper's own name looks like one (`requireUser()`, `getCurrentUser()`). Data
  access inside a service or repository module is not attached to the route.
- **Names matter.** Guards are recognized by name (`requireAuth`, `isAdmin`, `get_current_user`,
  `verify_api_key`). A guard called `check()` is invisible; a function called `authStats()` may be
  mistaken for one.
- **Middleware matchers are approximated.** `path-to-regexp` patterns and regex matchers are
  converted to regular expressions; `has`/`missing` conditions are ignored.
- **App factories are not followed yet.** Routes registered inside a function, such as
  `def create_app(): app = FastAPI(); @app.get(...)`, are not found; only module-level apps and
  routers are. d3argus's own dashboard API is built this way, so its self-audit maps no routes.
- **Dynamic routing is invisible.** Routes registered in loops, from configuration, or with paths
  built at runtime are missed.
- **Not covered yet:** Express `router.route(...)` chains, Koa, Hono, NestJS, Flask, Django and
  Fastify. They are planned through the same model.

The `routes` command prints the map without running anything else:

```console
$ d3argus routes ./my-app --authorized
```
