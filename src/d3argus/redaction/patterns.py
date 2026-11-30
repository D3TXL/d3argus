"""Pattern-based secret masking for text that is about to leave the machine.

Stored findings are already masked by value (the secrets scanners found). Egress adds this second,
pattern-based pass, because a chat message or a code excerpt can contain a credential no scanner
reported. Patterns favor recall: masking a harmless string costs little, sending a key costs a lot.
"""

import re
from dataclasses import dataclass
from functools import partial

from d3argus.redaction.secrets import Redactor, mask_secret

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    ),
    ("anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{20,}")),
    ("github token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("gitlab token", re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}")),
    ("stripe key", re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("stripe webhook secret", re.compile(r"\bwhsec_[A-Za-z0-9]{20,}")),
    ("aws access key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("google api key", re.compile(r"\bAIza[A-Za-z0-9_\-]{35}\b")),
    ("slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}")),
    ("slack webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+")),
    ("sendgrid key", re.compile(r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    (
        "connection string password",
        re.compile(r"(?<=://)[^\s:/@]+:[^\s@/]{3,}(?=@)"),
    ),
    (
        "assigned secret",
        re.compile(
            r"(?i)(?P<prefix>(?:password|passwd|secret|api_?key|access_?token|auth_?token|"
            r"client_?secret)[\"']?\s{0,3}[:=]\s{0,3}[\"'])(?P<value>[^\"'\s]{8,})(?=[\"'])",
        ),
    ),
)


@dataclass(frozen=True)
class ScrubResult:
    text: str
    redactions: int
    kinds: tuple[str, ...]


class Scrubber:
    """Masks known secret values first, then anything that looks like a credential."""

    def __init__(self, known: Redactor | None = None) -> None:
        self._known = known or Redactor()

    def scrub(self, text: str) -> ScrubResult:
        before = text
        text = self._known.redact(text)
        count = 0 if text == before else 1
        kinds: list[str] = ["known secret"] if count else []
        for kind, pattern in _PATTERNS:
            text, hits = pattern.subn(partial(_replace, kind=kind), text)
            if hits:
                count += hits
                kinds.append(kind)
        return ScrubResult(text=text, redactions=count, kinds=tuple(kinds))


def _replace(match: re.Match[str], kind: str) -> str:
    if kind == "private key":
        return "[REDACTED: private key]"
    if "value" in match.groupdict():
        return match.group("prefix") + mask_secret(match.group("value"))
    return mask_secret(match.group(0))
