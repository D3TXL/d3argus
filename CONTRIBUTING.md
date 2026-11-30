# Contributing to d3argus

Thanks for your interest. d3argus is in its **design phase**: there is no runnable code yet. Right now, the most useful contribution is a critical read of the design.

## Where help is most valuable

1. **Design review.** Read the [architecture](docs/architecture/overview.md), [threat model](docs/threat-model/auditor.md) and [ADRs](docs/adr/), and tell us what is wrong, missing or over-engineered. Use the [design feedback](https://github.com/D3TXL/d3argus/issues/new?template=design_feedback.yml) template.
2. **Threats we missed.** Especially ways a hostile repository could influence the auditor. If you think you found an actual vulnerability, follow the [security policy](SECURITY.md) instead of opening an issue.
3. **Test cases.** Small, realistic code samples of vulnerabilities, secure equivalents and false-positive traps for the supported stacks. These will seed the benchmark corpus.

Code contributions open with Phase 1. This guide will grow with development setup and testing instructions at that point.

## Ground rules

- **Evidence first.** A finding, rule or claim in the documentation needs something checkable behind it. No invented results, CVEs, versions or benchmark numbers.
- **Tests are part of the change.** Features without tests are not done. Security-relevant behavior needs negative tests: the hostile input, not only the happy path.
- **Never weaken a control to make a test pass.** If a test fails because a control works, fix the test.
- **No real secrets or personal data**, anywhere, including fixtures. Use obviously synthetic values.
- **Fixtures are never executed.** Vulnerable sample code is parsed and scanned, never run, installed or served.
- **Small, focused pull requests.** One concern per PR.

## Security-sensitive areas

Changes under these paths need a second review and must reference the relevant threats in the [threat model](docs/threat-model/auditor.md):

| Path | Why |
| --- | --- |
| `src/d3argus/policy/` | Decides what is in scope, what runs and what leaves the machine |
| `src/d3argus/workspace/` | Filesystem isolation from the audited repository |
| `src/d3argus/redaction/` | Last line of defense for secrets before egress |
| `src/d3argus/providers/` | The only code allowed to make network requests |
| `src/d3argus/scanners/` | Runs third-party binaries on hostile input |
| `src/d3argus/api/` | Local attack surface reachable from the browser |
| `.github/workflows/` | Supply chain of the project itself |

## Architecture decisions

Changes to architecture or security posture start with an ADR in `docs/adr/`. Copy the structure of an existing one, give it the next number, and open it with status **proposed**. Discussion happens on the pull request.

## Commits and pull requests

- Write commit messages in the imperative mood, with an optional [Conventional Commits](https://www.conventionalcommits.org/) prefix (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `ci:`, `chore:`).
- Sign off your commits (`git commit -s`) to certify the [Developer Certificate of Origin](https://developercertificate.org/).
- Fill in the pull request template, including how you tested the change.

## Code of conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By participating you agree to uphold it.
