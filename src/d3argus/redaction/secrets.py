"""Masking and keyed fingerprints for detected secrets.

A plain hash of a secret would let anyone holding a report brute-force short or predictable
secrets offline. Fingerprints are therefore keyed (HMAC-SHA256) with a random per-installation key
kept in the private data directory.
"""

import hashlib
import hmac
import os
import re
import secrets as _random
from pathlib import Path

_KEY_FILE = "secret-fingerprint.key"
_KEY_BYTES = 32
_PRIVATE_KEY_BLOCK = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",
    re.DOTALL,
)


def mask_secret(value: str) -> str:
    """Show at most a short, non-sensitive prefix and the length."""
    if len(value) >= 20:
        return f"{value[:4]}…[{len(value)} chars]"
    return f"[redacted, {len(value)} chars]"


class SecretFingerprinter:
    def __init__(self, key: bytes) -> None:
        if len(key) < 16:
            raise ValueError("fingerprint key is too short")
        self._key = key

    @classmethod
    def load_or_create(cls, data_dir: Path) -> "SecretFingerprinter":
        path = data_dir / _KEY_FILE
        try:
            key = path.read_bytes()
        except FileNotFoundError:
            key = _random.token_bytes(_KEY_BYTES)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(key)
        return cls(key)

    def fingerprint(self, value: str) -> str:
        return hmac.new(self._key, value.encode("utf-8"), hashlib.sha256).hexdigest()


class Redactor:
    """Replaces known secret values, and private key blocks, in any text before it is stored."""

    def __init__(self, known: set[str] | None = None) -> None:
        self._known: set[str] = set()
        for value in known or set():
            self.add(value)

    def add(self, value: str) -> None:
        if len(value) >= 6:  # shorter values would redact ordinary words
            self._known.add(value)

    def redact(self, text: str) -> str:
        text = _PRIVATE_KEY_BLOCK.sub("[REDACTED: private key]", text)
        for value in sorted(self._known, key=len, reverse=True):
            if value in text:
                text = text.replace(value, mask_secret(value))
        return text
