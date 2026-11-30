"""Locations of d3argus configuration and data, with private permissions."""

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import platformdirs

from d3argus.errors import ConfigError

APP_NAME = "d3argus"
HOME_ENV = "D3ARGUS_HOME"
"""Overrides every location below. Intended for CI, tests and portable installs."""


@dataclass(frozen=True)
class AppDirs:
    config_dir: Path
    data_dir: Path
    cache_dir: Path

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.yml"


def resolve_app_dirs(env: Mapping[str, str] | None = None) -> AppDirs:
    environ = os.environ if env is None else env
    override = environ.get(HOME_ENV)
    if override:
        base = Path(override).expanduser().resolve()
        return AppDirs(base / "config", base / "data", base / "cache")
    return AppDirs(
        config_dir=Path(platformdirs.user_config_dir(APP_NAME, appauthor=False)),
        data_dir=Path(platformdirs.user_data_dir(APP_NAME, appauthor=False)),
        cache_dir=Path(platformdirs.user_cache_dir(APP_NAME, appauthor=False)),
    )


def ensure_private_dir(path: Path) -> None:
    """Create ``path`` if needed and make sure only the current user can access it (POSIX)."""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise ConfigError(f"{path} exists but is not a regular directory")
    if os.name == "posix":
        if info.st_uid != os.getuid():
            raise ConfigError(f"{path} is owned by another user")
        if info.st_mode & 0o077:
            path.chmod(0o700)
