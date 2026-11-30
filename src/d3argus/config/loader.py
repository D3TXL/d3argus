"""Configuration loading.

Precedence: built-in defaults, then exactly one configuration file (``--config`` if given,
otherwise the user configuration file if it exists). Configuration inside an audited repository is
handled separately by the workspace, because it is untrusted input.
"""

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from d3argus.appdirs import AppDirs
from d3argus.config.models import UserConfig
from d3argus.config.yamlsafe import MAX_CONFIG_BYTES, parse_config_document
from d3argus.errors import ConfigError

REPO_CONFIG_NAME = ".d3argus.yml"


@dataclass(frozen=True)
class LoadedConfig:
    config: UserConfig
    source: Path | None
    """The file the configuration came from, or None when only defaults apply."""


def format_validation_error(exc: ValidationError) -> str:
    """Summarize a validation error without echoing the offending values."""
    problems = []
    for error in exc.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in error["loc"]) or "(root)"
        problems.append(f"{location}: {error['msg']}")
    return "; ".join(problems)


def _read_config_file(path: Path) -> bytes:
    try:
        with path.open("rb") as handle:
            return handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        raise ConfigError(f"{path}: file not found") from None
    except OSError as exc:
        raise ConfigError(f"{path}: cannot be read ({exc.strerror})") from None


def load_user_config(explicit: Path | None, dirs: AppDirs) -> LoadedConfig:
    if explicit is not None:
        path: Path | None = explicit
    elif dirs.config_file.is_file():
        path = dirs.config_file
    else:
        path = None
    if path is None:
        return LoadedConfig(UserConfig(), None)
    document = parse_config_document(_read_config_file(path), source=str(path))
    try:
        config = UserConfig.model_validate(document)
    except ValidationError as exc:
        raise ConfigError(f"{path}: {format_validation_error(exc)}") from None
    return LoadedConfig(config, path)
