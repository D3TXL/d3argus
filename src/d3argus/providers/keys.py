"""API keys for cloud providers, kept in the operating system's keychain.

Keys are written to the platform keychain (macOS Keychain, Windows Credential Locker, the Secret
Service on Linux) through ``keyring``. They are never written to d3argus's own files or database,
never returned by the local API, and never logged. An environment variable is used as a read-only
fallback, so CI and headless setups keep working.
"""

import os
import re
from dataclasses import dataclass
from typing import Literal

import keyring
import keyring.errors

from d3argus.errors import ConfigError

SERVICE = "d3argus"
CloudProvider = Literal["anthropic", "openai"]
ENV_VARS: dict[CloudProvider, str] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}
_KEY = re.compile(r"^[A-Za-z0-9_\-.]{20,300}$")
_EMBEDDED = re.compile(r"(?<![A-Za-z0-9_\-])sk-[A-Za-z0-9_\-]{16,300}")
"""A provider key inside a longer paste: a header line, a quoted value, an example command."""


def clean_key(pasted: str) -> str:
    """The key itself from what the user pasted. People often copy a whole line from a provider's
    example (``x-api-key: sk-…``, a curl command, a quoted value); when it holds exactly one key,
    that key is used. The pasted text is never echoed back in errors."""
    text = pasted.strip().strip("'\"").strip()
    if _KEY.match(text):
        return text
    found: set[str] = set(_EMBEDDED.findall(pasted))
    if len(found) == 1:
        return found.pop()
    raise ConfigError(
        "paste only the key itself: it starts with sk- and has no spaces, quotes or other text"
        if len(found) == 0
        else "that text holds more than one key; paste only the one to use"
    )


@dataclass(frozen=True)
class KeyStatus:
    configured: bool
    source: Literal["keychain", "environment"] | None
    hint: str | None
    """The last four characters, so a user can tell keys apart. Never more."""


class KeyStore:
    def __init__(self, service: str = SERVICE) -> None:
        self._service = service

    @staticmethod
    def backend() -> str | None:
        """Name of the keychain in use, or None when the platform offers none."""
        try:
            backend = keyring.get_keyring()
        except Exception:  # noqa: BLE001 - keyring backends raise anything
            return None
        name = type(backend).__module__ + "." + type(backend).__name__
        if "fail" in name.lower() or "null" in name.lower():
            return None
        labels = {
            "macOS": "macOS Keychain",
            "Windows": "Windows Credential Locker",
            "SecretService": "Secret Service",
            "kwallet": "KWallet",
        }
        for marker, label in labels.items():
            if marker.lower() in name.lower():
                return label
        return getattr(backend, "name", None) or type(backend).__name__

    def get(self, provider: CloudProvider) -> str | None:
        try:
            stored = keyring.get_password(self._service, provider)
        except keyring.errors.KeyringError:
            stored = None
        return stored or os.environ.get(ENV_VARS[provider]) or None

    def status(self, provider: CloudProvider) -> KeyStatus:
        try:
            stored = keyring.get_password(self._service, provider)
        except keyring.errors.KeyringError:
            stored = None
        if stored:
            return KeyStatus(True, "keychain", stored[-4:])
        env = os.environ.get(ENV_VARS[provider])
        if env:
            return KeyStatus(True, "environment", env[-4:])
        return KeyStatus(False, None, None)

    def set(self, provider: CloudProvider, key: str) -> None:
        key = clean_key(key)
        if self.backend() is None:
            raise ConfigError(
                f"no keychain is available here; set {ENV_VARS[provider]} in the environment",
            )
        try:
            keyring.set_password(self._service, provider, key)
        except keyring.errors.KeyringError as exc:
            raise ConfigError(f"the keychain refused the key: {type(exc).__name__}") from None

    def delete(self, provider: CloudProvider) -> None:
        try:
            keyring.delete_password(self._service, provider)
        except keyring.errors.PasswordDeleteError:
            pass
        except keyring.errors.KeyringError as exc:
            raise ConfigError(f"the keychain refused: {type(exc).__name__}") from None
