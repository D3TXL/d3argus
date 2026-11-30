"""Make untrusted text safe to print in a terminal.

File names, code and model output can contain control characters, ANSI escape sequences or
bidirectional overrides ("Trojan Source"). Anything that did not originate in d3argus itself goes
through :func:`safe_text` before it reaches a terminal.
"""

_BIDI_CONTROLS = frozenset(
    [0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)],
)


def _is_unsafe(codepoint: int) -> bool:
    return (
        codepoint < 0x20  # C0 controls, including ESC, CR, LF and TAB
        or 0x7F <= codepoint <= 0x9F  # DEL and C1 controls
        or codepoint in _BIDI_CONTROLS
        or 0xD800 <= codepoint <= 0xDFFF  # lone surrogates from undecodable file names
    )


def safe_text(value: str) -> str:
    """Return ``value`` with every unsafe code point replaced by a visible escape sequence."""
    if not any(_is_unsafe(ord(ch)) for ch in value):
        return value
    parts: list[str] = []
    for ch in value:
        codepoint = ord(ch)
        if not _is_unsafe(codepoint):
            parts.append(ch)
        elif codepoint <= 0xFF:
            parts.append(f"\\x{codepoint:02x}")
        else:
            parts.append(f"\\u{codepoint:04x}")
    return "".join(parts)
