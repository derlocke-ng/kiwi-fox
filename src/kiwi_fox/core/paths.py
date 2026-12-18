"""Where everything lives on disk. XDG, user scope only — no root anywhere.

Gateways, providers, modules and DNS data are kiwi-proxy's (``kiwi_proxy.paths``);
this is the browser side: profiles, engines, browser containers.
"""

from __future__ import annotations

import os
from pathlib import Path

from kiwi_proxy import paths as kiwi_paths

APP = "kiwi-fox"
LABEL = f"app={APP}"
PREFIX = "kf"  # every podman resource name starts with this


def _xdg(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / default)


def data_dir() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / APP


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / APP


def cache_dir() -> Path:
    return _xdg("XDG_CACHE_HOME", ".cache") / APP


def runtime_dir() -> Path:
    rt = os.environ.get("XDG_RUNTIME_DIR")
    return Path(rt) / APP if rt else cache_dir() / "run"


def applications_dir() -> Path:
    """Where the desktop reads user entries from: the profiles' own go here."""
    return _xdg("XDG_DATA_HOME", ".local/share") / "applications"


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def profile_dir(profile_id: str) -> Path:
    return profiles_dir() / profile_id


def engines_dir() -> Path:
    return data_dir() / "engines"


def ensure_tree() -> None:
    for d in (
        data_dir(),
        config_dir(),
        profiles_dir(),
        engines_dir(),
        runtime_dir(),
    ):
        d.mkdir(parents=True, exist_ok=True)


def gateway_name(exit_id: str) -> str:
    """The gateway of an exit (`profile.exit`), as kiwi-proxy names it. A profile
    migrated from before 0.4 has its own id as its exit id, so its gateway is the
    kf-gw-<id[:12]> it always was."""
    return kiwi_paths.gateway_name(exit_id)


def browser_name(profile_id: str) -> str:
    return f"{PREFIX}-br-{profile_id[:12]}"


def write_private(path: Path, payload: str) -> None:
    """Write a private record whole: a unique temporary file beside it (0600,
    from mkstemp), synced, then one rename. A directory it creates is 0700; an
    existing one keeps its mode. Two writers never share a temporary file."""
    import os
    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
