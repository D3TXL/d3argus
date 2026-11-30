"""Export JSON Schemas for external consumers.

Usage: ``python -m d3argus.schemas.export [output-dir]`` (defaults to ./schemas).
The committed files are checked against this output in the test suite.
"""

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from d3argus.schemas.finding import Finding

SCHEMA_BASE_URL = "https://raw.githubusercontent.com/D3TXL/d3argus/main/schemas"


def _exports() -> dict[str, type[BaseModel]]:
    from d3argus.reporting.model import AuditReport  # imported lazily: reporting imports schemas

    return {"finding-v1.schema.json": Finding, "report-v1.schema.json": AuditReport}


EXPORTS = _exports()


def render(name: str, model: type[BaseModel]) -> str:
    schema: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"{SCHEMA_BASE_URL}/{name}",
        **model.model_json_schema(mode="validation"),
    }
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    out_dir = Path(argv[0]) if argv else Path("schemas")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, model in EXPORTS.items():
        (out_dir / name).write_text(render(name, model), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
