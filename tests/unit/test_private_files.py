"""Profile records and settings are written whole and private (S1): 0600 files,
0700 for directories they create, a unique temporary file beside them, and a
failed write leaves the previous record."""

from __future__ import annotations

import os
import stat
import threading

import pytest

from kiwi_fox.core import paths, settings, store


def _mode(p):
    return stat.S_IMODE(p.stat().st_mode)


def test_a_new_profile_is_private():
    prof = store.create("p", None, None, engine="firefox")
    pdir = paths.profile_dir(prof.id)
    assert _mode(pdir / "profile.json") == 0o600
    assert _mode(pdir) == 0o700
    assert not [f for f in pdir.iterdir() if f.name.endswith(".tmp")]


def test_settings_are_private():
    settings.save(settings.load())
    assert _mode(settings.path()) == 0o600


def test_an_existing_folder_keeps_its_mode(tmp_path):
    d = tmp_path / "shared"
    d.mkdir(mode=0o755)
    os.chmod(d, 0o755)
    paths.write_private(d / "x.json", "{}")
    assert _mode(d) == 0o755 and _mode(d / "x.json") == 0o600


def test_a_failed_write_leaves_the_old_record(tmp_path, monkeypatch):
    target = tmp_path / "rec" / "r.json"
    paths.write_private(target, "old")

    def broken(fd):
        raise OSError("disk full (fake)")

    monkeypatch.setattr(os, "fsync", broken)
    with pytest.raises(OSError):
        paths.write_private(target, "new")
    assert target.read_text() == "old"
    assert [f.name for f in target.parent.iterdir()] == ["r.json"]


def test_concurrent_saves_never_mix(tmp_path):
    target = tmp_path / "rec" / "r.json"
    texts = [str(i) * 5000 for i in range(8)]
    threads = [threading.Thread(target=paths.write_private, args=(target, t)) for t in texts]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert target.read_text() in texts
    assert [f.name for f in target.parent.iterdir()] == ["r.json"]
