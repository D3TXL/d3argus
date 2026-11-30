# Scope and limitations

What a static, evidence-first auditor can and cannot tell you. This page was written before the first line of code so that the implementation can be held to it.

## What v1 can do well

- **Secrets in files and git history.** Mature tooling with good recall for known formats.
- **Known-vulnerable dependencies.** Reliable for the claim "this resolved version is affected by this advisory", given a lockfile.
- **Configuration issues** in Dockerfiles, Compose files and GitHub Actions workflows: privileged containers, `latest` tags, overly broad workflow permissions, untrusted input in `run:` steps.
- **Classic injection sinks** reachable from request handlers in supported frameworks, where the data flow stays inside conventional code paths.
- **Route inventory.** Which endpoints exist, and which ones have an authentication guard somewhere in their middleware chain. Framework conventions make this tractable for the Next.js App Router, Express-style routers and FastAPI dependencies.
- **Explaining and fixing.** Language models are good at explaining a confirmed issue at different levels of expertise and at drafting a fix.

## What v1 can do with limits

- **Authorization, IDOR and tenant isolation.** Static analysis can show that a query filters by an id taken from the request and not by the caller's organization. It cannot see a row-level security policy that lives only in the production database, or a gateway in front of the app. These findings usually end up as *Probable* or *Needs review*, with the missing piece stated as an open question.
- **Business logic.** Price manipulation, discount stacking, missing idempotency, booking races. A model can point at suspicious patterns; whether they are bugs depends on rules that are rarely written down in code. d3argus reports them as hypotheses with explicit policy assumptions, never as confirmed facts.
- **Dependency reachability.** Direct usage of a vulnerable function can be shown with call sites. Transitive reachability is approximate.
- **Cross-file data flow.** The component graph follows framework conventions. Dynamic dispatch, reflection, dependency-injection containers and generated code are partly or entirely invisible to it.
- **CVSS.** Many base metrics depend on deployment details a repository does not contain, so many scores will be marked provisional.

## What needs dynamic validation

Static analysis cannot establish any of these. Findings that depend on them are tagged `requires_dynamic_validation`.

- Whether a configuration in the repository is what is actually deployed.
- Which headers, CSP and TLS settings are actually served.
- Whether rate limiting works, and real race windows.
- End-to-end exploitability.

## Positions this project takes

**No security score.** A single number invites people to treat it as a measurement. d3argus reports a release verdict, the findings behind it and its coverage.

**No autonomy theater.** The pipeline is fixed. Models review; they do not act. Anything that changes code or state requires a person.

**Model agreement is weak evidence.** Models share training data and fail in correlated ways. Adjudication relies on validated evidence first and independent review second.

**No uncalibrated percentages.** Confidence stays ordinal until the benchmark can calibrate it.

**A clean report is not a clean bill of health.** An audit with no findings means nothing was found within its scope, coverage and budget. Every report says so.

**Measured, not assumed.** The claim that specialized roles across multiple models beat simpler setups is tested by the [benchmark](architecture/verification.md#measuring-it) before it is made.
