"""Hostile YAML must be rejected before it reaches the schema."""

import pytest

from d3argus.config.yamlsafe import MAX_CONFIG_BYTES, parse_config_document
from d3argus.errors import ConfigError

BILLION_LAUGHS = b"""
a: &a ["lol","lol","lol","lol","lol","lol","lol","lol","lol"]
b: &b [*a,*a,*a,*a,*a,*a,*a,*a,*a]
c: &c [*b,*b,*b,*b,*b,*b,*b,*b,*b]
d: &d [*c,*c,*c,*c,*c,*c,*c,*c,*c]
e: [*d,*d,*d,*d,*d,*d,*d,*d,*d]
"""


@pytest.mark.parametrize(
    ("document", "message"),
    [
        (BILLION_LAUGHS, "anchors are not allowed"),
        (b"a: &x 1\nb: *x\n", "anchors are not allowed"),
        (b"a: !!python/object/apply:os.system ['id']\n", "tags are not allowed"),
        (b"a: !!str 1\n", "tags are not allowed"),
        (b"a: !custom value\n", "tags are not allowed"),
        (b"a: 1\na: 2\n", "duplicate key"),
        (b"<<: {a: 1}\n", "merge keys"),
        (b"? [a, b]\n: 1\n", "plain values"),
        (b"- a\n- b\n", "top level must be a mapping"),
        (b"a: [unclosed\n", "invalid YAML"),
        (b"\xff\xfe\x00", "UTF-8"),
    ],
)
def test_hostile_documents_are_rejected(document: bytes, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse_config_document(document, source="test.yml")


def test_oversized_documents_are_rejected_before_parsing() -> None:
    with pytest.raises(ConfigError, match="larger than"):
        parse_config_document(b"a: 1\n" * (MAX_CONFIG_BYTES // 4), source="test.yml")


def test_error_messages_never_echo_content() -> None:
    with pytest.raises(ConfigError) as info:
        parse_config_document(b"token: !secret sk-live-DO-NOT-ECHO\n", source="test.yml")
    assert "DO-NOT-ECHO" not in str(info.value)


def test_empty_document_is_an_empty_mapping() -> None:
    assert parse_config_document(b"", source="test.yml") == {}
    assert parse_config_document(b"# only a comment\n", source="test.yml") == {}
