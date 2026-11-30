# Third-party notices

The Python packages below are installed by your package manager as dependencies and remain under
their own licenses. The dashboard interface is the one place where third-party code is
redistributed: its JavaScript libraries are bundled into the built interface, and their full license
texts ship with it in
[`src/d3argus/api/static/THIRD_PARTY_LICENSES.md`](src/d3argus/api/static/THIRD_PARTY_LICENSES.md).
Everything is compatible with d3argus's MIT license.

## Runtime dependencies

| Package | Version (locked) | License | Source |
| --- | --- | --- | --- |
| annotated-doc | 0.0.7 | MIT | https://github.com/fastapi/annotated-doc |
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| anthropic | 2.14.0 | Apache-2.0 | https://github.com/anthropics/anthropic-sdk-python |
| anyio | 4.16.0 | MIT | https://github.com/agronholm/anyio |
| click | 8.5.1 | BSD-3-Clause | https://github.com/pallets/click |
| colorama (Windows only) | see `uv.lock` | BSD-3-Clause | https://github.com/tartley/colorama |
| docstring-parser | 0.18.0 | MIT | https://github.com/rr-/docstring_parser |
| fastapi | 0.165.0 | MIT | https://github.com/fastapi/fastapi |
| h11 | 0.16.0 | MIT | https://github.com/python-hyper/h11 |
| httpcore2 | 2.17.0 | BSD-3-Clause | https://pypi.org/project/httpcore2/ |
| httpx2 | 2.17.0 | BSD-3-Clause | https://pypi.org/project/httpx2/ |
| idna | 3.20 | BSD-3-Clause | https://github.com/kjd/idna |
| jaraco.classes, jaraco.context, jaraco.functools | see `uv.lock` | MIT | https://github.com/jaraco |
| jiter | 0.19.0 | MIT | https://github.com/pydantic/jiter |
| keyring | 25.7.0 | MIT | https://github.com/jaraco/keyring |
| markdown-it-py | 4.3.0 | MIT | https://github.com/executablebooks/markdown-it-py |
| mdurl | 0.1.2 | MIT | https://github.com/executablebooks/mdurl |
| more-itertools | 11.2.1 | MIT | https://github.com/more-itertools/more-itertools |
| opentelemetry-api | 1.45.2 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python |
| platformdirs | 4.14.9 | MIT | https://github.com/tox-dev/platformdirs |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| pydantic-core | 2.50.5 | MIT | https://github.com/pydantic/pydantic-core |
| Pygments | 2.21.0 | BSD-2-Clause | https://github.com/pygments/pygments |
| PyYAML | 6.0.4 | MIT | https://github.com/yaml/pyyaml |
| rich | 15.0.0 | MIT | https://github.com/Textualize/rich |
| shellingham | 1.5.4 | ISC | https://github.com/sarugaku/shellingham |
| sniffio | 1.3.1 | MIT OR Apache-2.0 | https://github.com/python-trio/sniffio |
| starlette | 1.10.0 | BSD-3-Clause | https://pypi.org/project/starlette/ |
| tree-sitter | 0.27.0 | MIT | https://github.com/tree-sitter/py-tree-sitter |
| tree-sitter-javascript | 0.25.0 | MIT | https://github.com/tree-sitter/tree-sitter-javascript |
| tree-sitter-typescript | 0.23.2 | MIT | https://github.com/tree-sitter/tree-sitter-typescript |
| truststore | 0.10.5 | MIT | https://github.com/sethmlarson/truststore |
| typer | 0.29.3 | MIT | https://github.com/fastapi/typer |
| typing-extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| typing-inspection | 0.4.5 | MIT | https://github.com/pydantic/typing-inspection |
| uvicorn | 0.55.0 | BSD-3-Clause | https://pypi.org/project/uvicorn/ |

**Desktop extra** (`d3argus[desktop]`, optional): pywebview 6.2.1 (BSD-3-Clause,
https://github.com/r0x0r/pywebview), bottle 0.13.5 (MIT), proxy-tools 0.1.0 (BSD-3-Clause), and on
macOS pyobjc-core and pyobjc-framework-* 13.1 (MIT, https://github.com/ronaldoussoren/pyobjc).

**Bundled in the interface:** React and React DOM (MIT), react-markdown and the
unified/micromark/mdast/hast packages it uses (MIT), lucide-react (ISC), and the fonts Inter and
JetBrains Mono (SIL Open Font License 1.1, through @fontsource-variable). The exact list with
versions and license texts is generated at build time.

## Development-only dependencies

Used to build and test d3argus; never installed for users: hypothesis (MPL-2.0), mypy (MIT),
pytest (MIT), pytest-cov (MIT), ruff (MIT), types-PyYAML (Apache-2.0), httpx (BSD-3-Clause),
playwright (Apache-2.0), pip-audit (Apache-2.0, CI only), PyInstaller (GPL-2.0 with an exception
that allows distributing the apps it builds; used only to build `d3argus.app`). For the interface: Vite, TypeScript,
Tailwind CSS and Prettier (all MIT).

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
| LM Studio's `lms` | Proprietary (LM Studio) | Only `lms ls` and `lms server start`, run when LM Studio is installed and you use it |
