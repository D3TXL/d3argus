# Security policy

d3argus reads untrusted code on its users' machines, so vulnerabilities in d3argus itself are taken seriously, including at this early stage.

## Supported versions

There is no release yet. Until `v1.0.0`, only the latest commit on `main` and the latest pre-release (once published) receive fixes.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Report privately through GitHub: go to the [Security tab](https://github.com/D3TXL/d3argus/security) and select **Report a vulnerability**. If that is not possible, open an issue asking for a private contact channel, without any details.

Please include:

- Affected version or commit
- What an attacker controls (repository contents, a web page, model output, local access) and what they gain
- Steps to reproduce, ideally with a minimal repository or fixture
- Your assessment of impact

## What to expect

- Acknowledgement within 7 days.
- An initial assessment within 14 days.
- Coordinated disclosure: a fix and advisory before public details, with a default window of 90 days. Credit in the advisory unless you prefer otherwise.

This is a volunteer-maintained project; these are targets, not contractual guarantees.

## Scope

In scope: vulnerabilities in d3argus itself, for example

- Reading or sending files outside the audited repository (symlinks, hard links, path traversal)
- Executing code from the audited repository or its git metadata
- Sending data to destinations the user did not authorize, or bypassing redaction
- Cross-site scripting in reports or the dashboard, CSRF or DNS rebinding against the local API
- Content in an audited repository that changes d3argus's policies, scanners or destinations (prompt injection that only changes a model's *opinion* is a known limitation; see [T-01](docs/threat-model/auditor.md#threats))
- Exposure of API keys, detected secrets or audit results to other local users

Out of scope:

- Detection quality: false positives and false negatives. Please use the [detection quality](https://github.com/D3TXL/d3argus/issues/new?template=detection_quality.yml) template.
- Vulnerabilities in third-party scanners or providers. Please report them upstream; we will update pins and advisories once fixed.

## Safe harbor

Good-faith research that follows this policy, avoids privacy violations and data destruction, and only tests against your own systems and repositories is welcome. We will not pursue legal action for it.
