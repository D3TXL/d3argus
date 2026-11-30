from pathlib import Path

from d3argus.redaction.secrets import Redactor, SecretFingerprinter, mask_secret

TOKEN = "tok_" + "Zx9Qw2Lm5Xz8Vb1Nc4Rt7Yh0Ua6"


def test_mask_never_reveals_more_than_a_prefix() -> None:
    assert mask_secret(TOKEN) == f"tok_…[{len(TOKEN)} chars]"
    assert mask_secret("short-pass") == "[redacted, 10 chars]"


def test_fingerprints_are_keyed_and_stable(tmp_path: Path) -> None:
    a = SecretFingerprinter.load_or_create(tmp_path)
    b = SecretFingerprinter.load_or_create(tmp_path)
    other = SecretFingerprinter(b"x" * 32)
    assert a.fingerprint(TOKEN) == b.fingerprint(TOKEN)
    assert a.fingerprint(TOKEN) != other.fingerprint(TOKEN)
    assert TOKEN not in a.fingerprint(TOKEN)


def test_redactor_replaces_known_values_and_key_blocks() -> None:
    redactor = Redactor({TOKEN, "abc"})
    key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----"
    text = redactor.redact(f'API = "{TOKEN}"  # abc\n{key}')
    assert TOKEN not in text
    assert "MIIEow" not in text
    assert "abc" in text  # values shorter than 6 characters are not treated as secrets
