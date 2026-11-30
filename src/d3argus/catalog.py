"""Curated catalogs shown in the app: local models worth downloading for security work, and
security tools worth having installed.

Every model reference was checked against the Ollama registry or Hugging Face, with its download
size and license read from there (2026-11-30). Every tool's Homebrew formula, license and summary
were checked against Homebrew. d3argus downloads a model only when the user presses Download, and
never installs a tool: it shows the command to run.
"""

import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from d3argus.process import run_probe

Focus = Literal["security", "code", "reasoning", "general"]


@dataclass(frozen=True)
class CatalogModel:
    ref: str
    """What Ollama pulls: a library tag, or ``hf.co/<owner>/<repo>`` for a GGUF on Hugging Face."""
    name: str
    publisher: str
    focus: tuple[Focus, ...]
    params: str
    size_gb: float
    """Download size, from the registry manifest."""
    license: str
    summary: str
    source: str
    context: str | None = None

    @property
    def memory_gb(self) -> float:
        """A rule of thumb for comfortable use: the weights plus room for context and the OS."""
        return round(self.size_gb * 1.2 + 2, 1)


MODELS: tuple[CatalogModel, ...] = (
    CatalogModel(
        ref="hf.co/fdtn-ai/Foundation-Sec-1.1-8B-Instruct-Q4_K_M-GGUF",
        name="Foundation-Sec 1.1 8B Instruct",
        publisher="Cisco Foundation AI",
        focus=("security",),
        params="8B",
        size_gb=4.9,
        context="64K",
        license="Llama 3.1 Community License; Cisco's changes Apache-2.0",
        summary="Llama 3.1 further trained on a curated cybersecurity corpus, then tuned to follow "
        "instructions. A specialist for security questions; review its answers.",
        source="https://huggingface.co/fdtn-ai/Foundation-Sec-1.1-8B-Instruct",
    ),
    CatalogModel(
        ref="hf.co/fdtn-ai/Foundation-Sec-8B-Reasoning-Q4_K_M-GGUF",
        name="Foundation-Sec 8B Reasoning",
        publisher="Cisco Foundation AI",
        focus=("security", "reasoning"),
        params="8B",
        size_gb=4.9,
        license="Llama 3.1 Community License; Cisco's changes Apache-2.0",
        summary="The same security-trained model, tuned to reason step by step before answering.",
        source="https://huggingface.co/fdtn-ai/Foundation-Sec-8B-Reasoning",
    ),
    CatalogModel(
        ref="qwen3-coder:30b",
        name="Qwen3-Coder 30B",
        publisher="Alibaba Qwen",
        focus=("code",),
        params="30B, about 3B active",
        size_gb=18.6,
        license="Apache-2.0",
        summary="Long-context model for coding and agentic tasks. A mixture of experts, so it "
        "answers faster than its size suggests.",
        source="https://ollama.com/library/qwen3-coder",
    ),
    CatalogModel(
        ref="qwen3.6:35b",
        name="Qwen 3.6 35B",
        publisher="Alibaba Qwen",
        focus=("code", "reasoning"),
        params="35B",
        size_gb=22.6,
        license="Apache-2.0",
        summary="A newer Qwen generation with upgrades in agentic coding and reasoning.",
        source="https://ollama.com/library/qwen3.6",
    ),
    CatalogModel(
        ref="qwen3.6:27b",
        name="Qwen 3.6 27B",
        publisher="Alibaba Qwen",
        focus=("code", "reasoning"),
        params="27B",
        size_gb=17.8,
        license="Apache-2.0",
        summary="The dense 27B member of Qwen 3.6, for code review and reasoning.",
        source="https://ollama.com/library/qwen3.6",
    ),
    CatalogModel(
        ref="gpt-oss:20b",
        name="gpt-oss 20B",
        publisher="OpenAI",
        focus=("reasoning", "code"),
        params="20B",
        size_gb=13.8,
        license="Apache-2.0",
        summary="OpenAI's open-weight model for reasoning, agentic tasks and developer work.",
        source="https://ollama.com/library/gpt-oss",
    ),
    CatalogModel(
        ref="devstral:24b",
        name="Devstral 24B",
        publisher="Mistral AI",
        focus=("code",),
        params="24B",
        size_gb=14.3,
        license="Apache-2.0",
        summary="Built for coding agents: reading, navigating and changing real codebases.",
        source="https://ollama.com/library/devstral",
    ),
    CatalogModel(
        ref="deepseek-r1:14b",
        name="DeepSeek-R1 14B",
        publisher="DeepSeek",
        focus=("reasoning",),
        params="14B",
        size_gb=9.0,
        license="MIT",
        summary="An open reasoning model that thinks before it answers.",
        source="https://ollama.com/library/deepseek-r1",
    ),
    CatalogModel(
        ref="phi4:14b",
        name="Phi-4 14B",
        publisher="Microsoft",
        focus=("reasoning",),
        params="14B",
        size_gb=9.1,
        license="MIT",
        summary="A compact model from Microsoft with strong reasoning for its size.",
        source="https://ollama.com/library/phi4",
    ),
    CatalogModel(
        ref="gemma3:12b",
        name="Gemma 3 12B",
        publisher="Google",
        focus=("general",),
        params="12B",
        size_gb=8.2,
        license="Gemma Terms of Use",
        summary="Google's open model sized to run on a single GPU or a laptop.",
        source="https://ollama.com/library/gemma3",
    ),
    CatalogModel(
        ref="qwen3.5:9b",
        name="Qwen 3.5 9B",
        publisher="Alibaba Qwen",
        focus=("general",),
        params="9B",
        size_gb=6.6,
        license="Apache-2.0",
        summary="A small multimodal Qwen: quick answers on modest hardware.",
        source="https://ollama.com/library/qwen3.5",
    ),
    CatalogModel(
        ref="granite3.3:8b",
        name="Granite 3.3 8B",
        publisher="IBM",
        focus=("general", "reasoning"),
        params="8B",
        size_gb=4.9,
        context="128K",
        license="Apache-2.0",
        summary="Long context, tuned for reasoning and following instructions.",
        source="https://ollama.com/library/granite3.3",
    ),
    CatalogModel(
        ref="qwen2.5-coder:7b",
        name="Qwen2.5-Coder 7B",
        publisher="Alibaba Qwen",
        focus=("code",),
        params="7B",
        size_gb=4.7,
        license="Apache-2.0",
        summary="A small code model for writing, explaining and fixing code.",
        source="https://ollama.com/library/qwen2.5-coder",
    ),
    CatalogModel(
        ref="gpt-oss:120b",
        name="gpt-oss 120B",
        publisher="OpenAI",
        focus=("reasoning", "code"),
        params="120B",
        size_gb=65.4,
        license="Apache-2.0",
        summary="The large gpt-oss. Needs a workstation with plenty of memory.",
        source="https://ollama.com/library/gpt-oss",
    ),
)


Category = Literal[
    "Secrets",
    "Dependencies",
    "Code",
    "Infrastructure as code",
    "Containers",
    "CI/CD",
    "Supply chain",
    "Dynamic testing",
]


@dataclass(frozen=True)
class CatalogTool:
    name: str
    category: Category
    summary: str
    license: str
    homepage: str
    install: str
    """The command to run, or where to get it. d3argus never runs it."""
    executables: tuple[str, ...]
    version_args: tuple[str, ...] = ("--version",)
    integrated: bool = False
    """Run by d3argus during an audit when installed."""
    note: str | None = None
    app_paths: tuple[str, ...] = field(default=())


TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        "Gitleaks",
        "Secrets",
        "Finds secrets in files and in git history.",
        "MIT",
        "https://github.com/gitleaks/gitleaks",
        "brew install gitleaks",
        ("gitleaks",),
        ("version",),
        integrated=True,
    ),
    CatalogTool(
        "OSV-Scanner",
        "Dependencies",
        "Matches lockfiles against the OSV vulnerability database.",
        "Apache-2.0",
        "https://github.com/google/osv-scanner",
        "brew install osv-scanner",
        ("osv-scanner",),
        integrated=True,
    ),
    CatalogTool(
        "Opengrep",
        "Code",
        "Open fork of the Semgrep engine. d3argus prefers it when both are installed and runs it "
        "with its own rules only.",
        "LGPL-2.1",
        "https://github.com/opengrep/opengrep",
        "Download a release from github.com/opengrep/opengrep",
        ("opengrep",),
        integrated=True,
    ),
    CatalogTool(
        "Semgrep CE",
        "Code",
        "Pattern-based static analysis. d3argus runs it with its own rules only, never registry "
        "rules.",
        "LGPL-2.1",
        "https://github.com/semgrep/semgrep",
        "brew install semgrep",
        ("semgrep",),
        integrated=True,
    ),
    CatalogTool(
        "Trivy",
        "Infrastructure as code",
        "Misconfigurations in Dockerfiles, Kubernetes manifests and Terraform, and vulnerable "
        "operating system packages.",
        "Apache-2.0",
        "https://github.com/aquasecurity/trivy",
        "brew install trivy",
        ("trivy",),
        integrated=True,
    ),
    CatalogTool(
        "TruffleHog",
        "Secrets",
        "Finds credentials and can check whether they still work.",
        "AGPL-3.0",
        "https://github.com/trufflesecurity/trufflehog",
        "brew install trufflehog",
        ("trufflehog",),
        note="Verification contacts the service each credential belongs to.",
    ),
    CatalogTool(
        "Grype",
        "Dependencies",
        "Vulnerability scanner for container images and file systems.",
        "Apache-2.0",
        "https://github.com/anchore/grype",
        "brew install grype",
        ("grype",),
    ),
    CatalogTool(
        "Syft",
        "Supply chain",
        "Generates a software bill of materials (SBOM) from images and file systems.",
        "Apache-2.0",
        "https://github.com/anchore/syft",
        "brew install syft",
        ("syft",),
    ),
    CatalogTool(
        "Cosign",
        "Supply chain",
        "Signs and verifies container images and other artifacts.",
        "Apache-2.0",
        "https://github.com/sigstore/cosign",
        "brew install cosign",
        ("cosign",),
        ("version",),
    ),
    CatalogTool(
        "Bandit",
        "Code",
        "Security-focused static analysis for Python.",
        "Apache-2.0",
        "https://github.com/PyCQA/bandit",
        "brew install bandit",
        ("bandit",),
    ),
    CatalogTool(
        "Checkov",
        "Infrastructure as code",
        "Policy checks for Terraform, CloudFormation, Kubernetes and other infrastructure code.",
        "Apache-2.0",
        "https://github.com/bridgecrewio/checkov",
        "brew install checkov",
        ("checkov",),
    ),
    CatalogTool(
        "KICS",
        "Infrastructure as code",
        "Finds security issues, compliance problems and misconfigurations in infrastructure as "
        "code.",
        "Apache-2.0",
        "https://github.com/Checkmarx/kics",
        "brew install kics",
        ("kics",),
        ("version",),
    ),
    CatalogTool(
        "Hadolint",
        "Containers",
        "Dockerfile linter for best practices.",
        "GPL-3.0",
        "https://github.com/hadolint/hadolint",
        "brew install hadolint",
        ("hadolint",),
    ),
    CatalogTool(
        "zizmor",
        "CI/CD",
        "Finds security issues in GitHub Actions setups, such as template injection and "
        "over-broad permissions.",
        "MIT",
        "https://github.com/zizmorcore/zizmor",
        "brew install zizmor",
        ("zizmor",),
    ),
    CatalogTool(
        "actionlint",
        "CI/CD",
        "Static checker for GitHub Actions workflow files.",
        "MIT",
        "https://github.com/rhysd/actionlint",
        "brew install actionlint",
        ("actionlint",),
        ("-version",),
    ),
    CatalogTool(
        "Nuclei",
        "Dynamic testing",
        "Template-based checks against live HTTP and DNS targets.",
        "MIT",
        "https://github.com/projectdiscovery/nuclei",
        "brew install nuclei",
        ("nuclei",),
        ("-version",),
        note="Sends requests to running systems. Only scan what you are allowed to test.",
    ),
    CatalogTool(
        "ZAP",
        "Dynamic testing",
        "Web application scanner with a desktop interface.",
        "Apache-2.0",
        "https://www.zaproxy.org",
        "brew install --cask zap",
        (),
        note="Sends requests to running systems. Only scan what you are allowed to test.",
        app_paths=("/Applications/ZAP.app",),
    ),
)


def total_memory_gb() -> float | None:
    """Physical memory of this machine, or None where it cannot be read without extra packages."""
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, ValueError, OSError):
        return None
    return round(pages * size / 2**30, 1) if pages > 0 and size > 0 else None


def _same_model(ref: str, installed: str) -> bool:
    if ":" in ref.rsplit("/", 1)[-1]:
        return installed == ref
    return installed.split(":", 1)[0].lower() == ref.lower()


def models_view(installed: list[str], memory_gb: float | None) -> list[dict[str, Any]]:
    view = []
    for model in MODELS:
        item = asdict(model)
        item["memory_gb"] = model.memory_gb
        item["installed"] = any(_same_model(model.ref, name) for name in installed)
        item["fits"] = None if memory_gb is None else model.memory_gb <= memory_gb
        view.append(item)
    return view


def tool_installed(tool: CatalogTool) -> str | None:
    """Path of the tool's executable (or app), if it is installed."""
    for executable in tool.executables:
        found = shutil.which(executable)
        if found:
            return found
    for app in tool.app_paths:
        if Path(app).exists():
            return app
    return None


_VERSION = re.compile(r"\d+\.\d+(?:\.\d+)?")


def tool_version(path: str, args: tuple[str, ...]) -> str | None:
    """The tool's version number, from its own version command (fixed arguments, no shell)."""
    probe = run_probe([path, *args], timeout=8.0)
    if probe is None or probe.returncode != 0:
        return None
    match = _VERSION.search(probe.first_line)
    return match.group(0) if match else None


def tools_view() -> list[dict[str, Any]]:
    view = []
    for tool in TOOLS:
        path = tool_installed(tool)
        item = asdict(tool)
        del item["app_paths"], item["version_args"]
        item["installed"] = path is not None
        item["version"] = (
            tool_version(path, tool.version_args) if path and tool.executables else None
        )
        view.append(item)
    return view
