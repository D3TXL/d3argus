"""The curated catalogs: every entry is usable as shown, and the views say what is installed."""

import re

import pytest

from d3argus import catalog
from d3argus.catalog import MODELS, TOOLS, models_view
from d3argus.providers.ollama import valid_model_name


def test_every_model_can_be_pulled_by_name() -> None:
    refs = [m.ref for m in MODELS]
    assert len(refs) == len(set(refs))
    for model in MODELS:
        assert valid_model_name(model.ref), model.ref
        assert model.size_gb > 0
        assert model.source.startswith("https://")
        assert model.focus


def test_security_models_come_first() -> None:
    assert MODELS[0].focus[0] == "security"


def test_installed_and_fit_are_reported() -> None:
    view = {m["ref"]: m for m in models_view(["qwen3-coder:30b", "llama3.2:3b"], 36.0)}
    assert view["qwen3-coder:30b"]["installed"] is True
    assert view["gpt-oss:20b"]["installed"] is False
    assert view["gpt-oss:120b"]["fits"] is False
    assert view["qwen2.5-coder:7b"]["fits"] is True


def test_models_from_hugging_face_match_any_quantization_tag() -> None:
    ref = "hf.co/fdtn-ai/Foundation-Sec-8B-Reasoning-Q4_K_M-GGUF"
    view = {m["ref"]: m for m in models_view([f"{ref}:latest"], None)}
    assert view[ref]["installed"] is True
    assert view[ref]["fits"] is None  # memory unknown: no claim either way


def test_every_tool_says_how_to_install_it() -> None:
    names = [t.name for t in TOOLS]
    assert len(names) == len(set(names))
    for tool in TOOLS:
        assert tool.homepage.startswith("https://")
        assert re.match(r"^(brew install (--cask )?[a-z0-9-]+|Download .+)$", tool.install), tool
        assert tool.executables or tool.app_paths


def test_the_integrated_tools_are_the_audit_scanners() -> None:
    integrated = {t.executables[0] for t in TOOLS if t.integrated}
    assert integrated == {"gitleaks", "osv-scanner", "opengrep", "semgrep", "trivy"}


def test_tools_view_reports_installed_tools_and_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "d3argus.catalog.shutil.which",
        lambda name: "/opt/bin/gitleaks" if name == "gitleaks" else None,
    )
    monkeypatch.setattr(catalog, "tool_version", lambda path, args: "8.30.1")
    monkeypatch.setattr("d3argus.catalog.Path.exists", lambda self: False)
    view = {t["name"]: t for t in catalog.tools_view()}
    assert view["Gitleaks"]["installed"] is True
    assert view["Gitleaks"]["version"] == "8.30.1"
    assert view["Grype"]["installed"] is False
    assert view["Grype"]["version"] is None
    assert "app_paths" not in view["ZAP"]
