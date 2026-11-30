from pathlib import Path

import pytest
from pydantic import ValidationError

from d3argus.appdirs import resolve_app_dirs
from d3argus.config.loader import load_user_config
from d3argus.config.models import ScopeConfig, UserConfig
from d3argus.config.template import USER_CONFIG_TEMPLATE
from d3argus.config.yamlsafe import parse_config_document
from d3argus.errors import ConfigError


def test_defaults_are_conservative() -> None:
    scope = UserConfig().scope
    assert scope.use_default_excludes is True
    assert scope.allow_hardlinks is False
    assert scope.trust_repository_config is False


def test_template_written_by_init_matches_the_defaults() -> None:
    document = parse_config_document(USER_CONFIG_TEMPLATE.encode(), source="template")
    assert UserConfig.model_validate(document) == UserConfig()


@pytest.mark.parametrize(
    "document",
    [
        {"unknown": 1},
        {"scope": {"unknown": 1}},
        {"version": 2},
        {"scope": {"max_files": "100"}},
        {"scope": {"max_files": True}},
        {"scope": {"max_file_size_bytes": 0}},
        {"scope": {"exclude": "not-a-list"}},
        {"scope": {"exclude": ["/absolute/**"]}},
        {"scope": {"exclude": ["../outside/**"]}},
        {"scope": {"exclude": ["a/../b"]}},
    ],
)
def test_invalid_user_configuration_is_rejected(document: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        UserConfig.model_validate(document)


def test_configuration_is_immutable() -> None:
    with pytest.raises(ValidationError):
        ScopeConfig().max_files = 1  # type: ignore[misc]


def test_defaults_apply_when_no_file_exists() -> None:
    loaded = load_user_config(None, resolve_app_dirs())
    assert loaded.source is None
    assert loaded.config == UserConfig()


def test_user_file_is_loaded_from_the_config_directory() -> None:
    dirs = resolve_app_dirs()
    dirs.config_dir.mkdir(parents=True)
    dirs.config_file.write_text("version: 1\nscope:\n  max_files: 10\n")
    loaded = load_user_config(None, dirs)
    assert loaded.source == dirs.config_file
    assert loaded.config.scope.max_files == 10


def test_explicit_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_user_config(tmp_path / "missing.yml", resolve_app_dirs())


def test_validation_errors_do_not_echo_values(tmp_path: Path) -> None:
    config = tmp_path / "config.yml"
    config.write_text("scope:\n  max_files: sk-live-THIS-SHOULD-NOT-BE-ECHOED\n")
    with pytest.raises(ConfigError) as info:
        load_user_config(config, resolve_app_dirs())
    assert "scope.max_files" in str(info.value)
    assert "THIS-SHOULD-NOT-BE-ECHOED" not in str(info.value)
