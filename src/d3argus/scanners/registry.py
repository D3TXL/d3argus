"""Known scanner adapters and executable discovery."""

import shutil

from d3argus.process import run_probe
from d3argus.scanners.base import Adapter
from d3argus.scanners.gitleaks import GitleaksAdapter
from d3argus.scanners.osv import OsvAdapter
from d3argus.scanners.sast import SastAdapter
from d3argus.scanners.trivy import TrivyAdapter

ADAPTERS: dict[str, Adapter] = {
    adapter.name: adapter
    for adapter in (GitleaksAdapter(), OsvAdapter(), SastAdapter(), TrivyAdapter())
}


def locate(adapter: Adapter) -> tuple[str, str] | None:
    """Return (executable path, version line) for the first installed executable, if any."""
    for name in adapter.executables:
        path = shutil.which(name)
        if path is None:
            continue
        probe = run_probe([path, *adapter.version_args], extra_env=adapter.env)
        version = probe.first_line if probe and probe.first_line else "unknown"
        version = version.removeprefix(f"{name} version: ").removeprefix(f"{name} ")
        return path, version.removeprefix("Version: ").removeprefix("version ")[:100]
    return None
