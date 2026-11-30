"""A deliberately small YAML subset for configuration files.

On top of PyYAML's safe loader, configuration documents may not contain:

* explicit tags (``!!python/object``, ``!custom``, even ``!!str``),
* anchors or aliases (no reference expansion, no "billion laughs"),
* merge keys (``<<``),
* duplicate or non-scalar mapping keys,

and must be at most :data:`MAX_CONFIG_BYTES` long. Error messages report line numbers only and
never echo file content.
"""

from typing import Any

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode

from d3argus.errors import ConfigError

MAX_CONFIG_BYTES = 64 * 1024

_MERGE_TAG = "tag:yaml.org,2002:merge"


def _line(mark: Any) -> str:
    return f"line {mark.line + 1}" if mark is not None else "unknown line"


class _StrictLoader(yaml.SafeLoader):
    def compose_node(self, parent: Node | None, index: Any) -> Node | None:
        event = self.peek_event()  # type: ignore[no-untyped-call]
        if isinstance(event, yaml.AliasEvent):
            raise ConfigError(f"YAML aliases are not allowed ({_line(event.start_mark)})")
        if isinstance(event, yaml.NodeEvent) and event.anchor is not None:
            raise ConfigError(f"YAML anchors are not allowed ({_line(event.start_mark)})")
        tag = getattr(event, "tag", None)
        if tag is not None and tag != "!":
            raise ConfigError(f"YAML tags are not allowed ({_line(event.start_mark)})")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[str] = set()
        for key_node, _ in node.value:
            if key_node.tag == _MERGE_TAG:
                raise ConfigError(f"YAML merge keys are not allowed ({_line(key_node.start_mark)})")
            if not isinstance(key_node, ScalarNode):
                raise ConfigError(
                    f"mapping keys must be plain values ({_line(key_node.start_mark)})"
                )
            if key_node.value in seen:
                raise ConfigError(
                    f"duplicate key {key_node.value!r} ({_line(key_node.start_mark)})",
                )
            seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


def parse_config_document(data: bytes, *, source: str) -> dict[str, Any]:
    """Parse a configuration document into a plain mapping."""
    if len(data) > MAX_CONFIG_BYTES:
        raise ConfigError(f"{source}: configuration file is larger than {MAX_CONFIG_BYTES} bytes")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{source}: configuration must be UTF-8") from exc
    try:
        document = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - strict SafeLoader subclass
    except ConfigError as exc:
        raise ConfigError(f"{source}: {exc}") from None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise ConfigError(f"{source}: invalid YAML ({_line(mark)})") from None
    if document is None:
        return {}
    if not isinstance(document, dict):
        raise ConfigError(f"{source}: the top level must be a mapping")
    return document
