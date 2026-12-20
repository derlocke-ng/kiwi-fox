"""Files inside a folder a browser container can write to.

A profile's browser-data is mounted read-write into its browser, so whatever runs in
there can put a symbolic link where Kiwi Fox writes before the next launch (user.js,
a window state, a language pack), and a plain write would go through it to a file of
the user's anywhere. Here nothing below the folder is ever followed: each step down
is opened by itself, a link or a file in the way of a folder is removed, and a file is
written beside its place and renamed into it.
"""

from __future__ import annotations

import contextlib
import os
import stat
from pathlib import Path

_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _folder(root: Path, parts: tuple[str, ...], *, create: bool) -> int:
    """A descriptor of root/parts…, no link followed below `root`."""
    if create:
        root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in parts:
            try:
                nxt = os.open(part, _DIR, dir_fd=fd)
            except OSError:
                if not create:
                    raise
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(part, dir_fd=fd)  # a link, or a file where a folder belongs
                os.mkdir(part, 0o700, dir_fd=fd)
                nxt = os.open(part, _DIR, dir_fd=fd)
            os.close(fd)
            fd = nxt
    except BaseException:
        os.close(fd)
        raise
    return fd


def _split(relative: str) -> tuple[tuple[str, ...], str]:
    *parts, name = relative.split("/")
    if not name or any(p in ("", ".", "..") for p in (*parts, name)):
        raise ValueError(f"not a path inside the folder: {relative!r}")
    return tuple(parts), name


def write(root: Path, relative: str, data: str | bytes) -> Path:
    """Write root/relative, whatever is there now; the path."""
    parts, name = _split(relative)
    raw = data.encode() if isinstance(data, str) else data
    folder = _folder(root, parts, create=True)
    tmp = f".{name}.kf-{os.urandom(4).hex()}"
    try:
        fd = os.open(
            tmp,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=folder,
        )
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
            os.rename(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
        except BaseException:
            os.unlink(tmp, dir_fd=folder)
            raise
    finally:
        os.close(folder)
    return root / relative


def read(root: Path, relative: str) -> bytes:
    """What root/relative holds. FileNotFoundError when it is not there, OSError when
    it is anything but a file of its own (a link, a pipe)."""
    parts, name = _split(relative)
    folder = _folder(root, parts, create=False)
    try:
        # O_NONBLOCK: a pipe left in its place must not hang the launch.
        fd = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=folder
        )
    finally:
        os.close(folder)
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            raise OSError(f"{relative} is not a file")
        return fh.read()


def names(root: Path, relative: str) -> list[str]:
    """What the folder root/relative holds; nothing when it is not a folder."""
    try:
        fd = _folder(root, tuple(relative.split("/")), create=False)
    except OSError:
        return []
    try:
        return os.listdir(fd)
    finally:
        os.close(fd)


def remove(root: Path, relative: str) -> None:
    """Remove the file (or the link) root/relative, when it is there."""
    parts, name = _split(relative)
    try:
        folder = _folder(root, parts, create=False)
    except OSError:
        return
    try:
        os.unlink(name, dir_fd=folder)
    except FileNotFoundError:
        pass
    finally:
        os.close(folder)
