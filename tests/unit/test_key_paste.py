"""Keys are taken from what people actually paste, and never echoed back."""

import pytest

from d3argus.errors import ConfigError
from d3argus.providers.keys import clean_key

# Synthetic, assembled at runtime so secret scanners reading this file see no key.
KEY = "sk-" + "ant-" + "api03-" + "Zx9Qw8" * 8


@pytest.mark.parametrize(
    "pasted",
    [
        KEY,
        f"  {KEY}\n",
        f'"{KEY}"',
        f"x-api-key: {KEY}",
        f'--header "x-api-key: {KEY}" \\',
        f'curl https://example.invalid --header "x-api-key: {KEY}" --data "{{}}"',
        f"ANTHROPIC_API_KEY={KEY}",
    ],
)
def test_the_key_is_found_in_common_pastes(pasted: str) -> None:
    assert clean_key(pasted) == KEY


@pytest.mark.parametrize(
    "pasted", ["hello world", "x-api-key: ", "sk-short", "a b c d e f g h i j k"]
)
def test_text_without_a_key_is_refused_without_echoing_it(pasted: str) -> None:
    with pytest.raises(ConfigError) as error:
        clean_key(pasted)
    assert "starts with sk-" in str(error.value)
    assert pasted.strip() not in str(error.value) or not pasted.strip()


def test_two_different_keys_are_refused() -> None:
    other = "sk-" + "proj-" + "Ab12" * 10
    with pytest.raises(ConfigError, match="more than one key"):
        clean_key(f"{KEY} {other}")
