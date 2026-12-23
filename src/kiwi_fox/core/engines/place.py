"""Putting a downloaded engine in its place.

Unpacked beside it under a name of its own (no two versions share one), one download
of a version at a time, and swapped in with a rename: the version that was there stays
until the new one is in, and comes back when that fails.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

from .. import paths

# What the engines are downloaded as, and one that was cut off.
ARCHIVES = (
    "camoufox-*.zip",
    "camoucat-*.zip",
    "firefox-*.tar.xz",
    "librewolf-*.tar.xz",
    "zen-*.tar.xz",
    "tor-browser-*.tar.xz",
    "tor-browser-*.tar.xz.asc",
    "*.part",
)
LEFTOVER_AFTER = 24 * 3600


def drop(*files: Path) -> None:
    """The downloads an install is done with, up to 1.7 GB each: nothing reads them
    again. And the ones older versions of Kiwi Fox kept; not today's, which another
    install may be reading."""
    old = time.time() - LEFTOVER_AFTER
    for pattern in ARCHIVES:
        for f in paths.cache_dir().glob(pattern):
            with contextlib.suppress(OSError):
                if f.stat().st_mtime < old and f.is_file():
                    f.unlink()
    for f in files:
        with contextlib.suppress(OSError):
            f.unlink()


def _sibling(dest: Path, kind: str) -> Path:
    # Not with_suffix(): that cuts "firefox-159.0.2" at its last dot, and two patch
    # releases unpacked into one folder.
    return dest.with_name(f".{dest.name}.{kind}")


@contextlib.contextmanager
def staging(dest: Path) -> Iterator[Path]:
    """An empty folder to unpack `dest`'s new version into, gone afterwards. Held by
    one process at a time; a second one waits, then finds the version installed."""
    root = paths.engines_dir()
    root.mkdir(parents=True, exist_ok=True)
    locks = paths.runtime_dir() / "engine-locks"
    locks.mkdir(parents=True, exist_ok=True)
    folder = _sibling(dest, "incoming")
    with (locks / f"{dest.name}.lock").open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            _recover(dest)
            shutil.rmtree(folder, ignore_errors=True)  # an unpacking that was cut off
            folder.mkdir()
            yield folder
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            fcntl.flock(fh, fcntl.LOCK_UN)


def _recover(dest: Path) -> None:
    """A swap that was cut off between its two renames: the old version is back."""
    old = _sibling(dest, "before")
    if old.exists():
        if dest.exists():
            shutil.rmtree(old, ignore_errors=True)
        else:
            os.rename(old, dest)


def activate(bundle: Path, dest: Path) -> None:
    """Put the unpacked `bundle` in the place of `dest`, inside `staging(dest)`."""
    old = _sibling(dest, "before")
    if dest.exists():
        os.rename(dest, old)
    try:
        os.rename(bundle, dest)
    except OSError:
        if old.exists():
            os.rename(old, dest)
        raise
    shutil.rmtree(old, ignore_errors=True)
