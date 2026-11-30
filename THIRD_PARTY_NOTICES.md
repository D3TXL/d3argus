# Third-party notices

d3argus does not vendor or redistribute third-party code. The packages below are installed by your
package manager as dependencies and remain under their own licenses. All are compatible with
d3argus's MIT license.

## Runtime dependencies

| Package | Version (locked) | License | Source |
| --- | --- | --- | --- |
| annotated-doc | 0.0.7 | MIT | https://github.com/fastapi/annotated-doc |
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| colorama (Windows only) | see `uv.lock` | BSD-3-Clause | https://github.com/tartley/colorama |
| markdown-it-py | 4.3.0 | MIT | https://github.com/executablebooks/markdown-it-py |
| mdurl | 0.1.2 | MIT | https://github.com/executablebooks/mdurl |
| platformdirs | 4.14.9 | MIT | https://github.com/tox-dev/platformdirs |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| pydantic-core | 2.50.5 | MIT | https://github.com/pydantic/pydantic-core |
| Pygments | 2.21.0 | BSD-2-Clause | https://github.com/pygments/pygments |
| PyYAML | 6.0.4 | MIT | https://github.com/yaml/pyyaml |
| rich | 15.0.0 | MIT | https://github.com/Textualize/rich |
| shellingham | 1.5.4 | ISC | https://github.com/sarugaku/shellingham |
| tree-sitter | 0.27.0 | MIT | https://github.com/tree-sitter/py-tree-sitter |
| tree-sitter-javascript | 0.25.0 | MIT | https://github.com/tree-sitter/tree-sitter-javascript |
| tree-sitter-typescript | 0.23.2 | MIT | https://github.com/tree-sitter/tree-sitter-typescript |
| typer | 0.29.3 | MIT | https://github.com/fastapi/typer |
| typing-extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| typing-inspection | 0.4.5 | MIT | https://github.com/pydantic/typing-inspection |

## Development-only dependencies

Used to build and test d3argus; never installed for users: hypothesis (MPL-2.0), mypy (MIT),
pytest (MIT), pytest-cov (MIT), ruff (MIT), types-PyYAML (Apache-2.0), pip-audit (Apache-2.0,
CI only).

## External tools

d3argus invokes these tools as separate programs when you have installed them. It does not bundle,
download or redistribute them.

| Tool | License | Rules and data used by d3argus |
| --- | --- | --- |
| git | GPL-2.0 | Used only to clone the audited repository for history scanning |
| Gitleaks | MIT | Its built-in rules (MIT) |
| OSV-Scanner | Apache-2.0 | The OSV database, downloaded by the user with `--update-advisories`; each advisory source has its own license (for example GitHub Advisory Database: CC-BY-4.0) |
| Opengrep / Semgrep CE | LGPL-2.1 | Only d3argus's own rules in `src/d3argus/rules` (MIT); no registry rules ([ADR-0007](docs/adr/0007-sast-engine-and-rule-licensing.md)) |
| Trivy | Apache-2.0 | Checks embedded in the installed Trivy binary |
