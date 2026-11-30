from hypothesis import given
from hypothesis import strategies as st

from d3argus.text import _is_unsafe, safe_text


def test_plain_text_is_unchanged() -> None:
    assert safe_text("src/app/page.tsx") == "src/app/page.tsx"
    assert safe_text("café/naïve.py") == "café/naïve.py"


def test_ansi_escape_sequences_are_neutralized() -> None:
    assert safe_text("\x1b[2J\x1b[31mevil") == "\\x1b[2J\\x1b[31mevil"


def test_line_breaks_and_tabs_are_escaped() -> None:
    assert safe_text("a\nb\rc\td") == "a\\x0ab\\x0dc\\x09d"


def test_c1_controls_are_escaped() -> None:
    assert safe_text("x\x9by") == "x\\x9by"


def test_bidirectional_overrides_are_escaped() -> None:
    # "Trojan Source": U+202E reverses the display order of what follows.
    assert safe_text("invoice\u202egpj.exe") == "invoice\\u202egpj.exe"


def test_lone_surrogates_are_escaped() -> None:
    assert safe_text("name\udcff") == "name\\udcff"


@given(st.text())
def test_output_never_contains_unsafe_code_points(value: str) -> None:
    assert not any(_is_unsafe(ord(ch)) for ch in safe_text(value))
