"""What a browser container could plant in its profile folder never leads a write of
Kiwi Fox's out of it."""

from __future__ import annotations

import os

import pytest

from kiwi_fox.core import geometry, inside, launch, paths, store


@pytest.fixture
def victim(tmp_path):
    f = tmp_path / "home" / "notes.txt"
    f.parent.mkdir()
    f.write_text("mine")
    return f


def test_a_link_in_the_place_of_a_file_is_replaced_not_followed(tmp_path, victim):
    root = tmp_path / "data"
    root.mkdir()
    (root / "user.js").symlink_to(victim)
    inside.write(root, "user.js", "prefs")
    assert victim.read_text() == "mine"
    assert (root / "user.js").read_text() == "prefs" and not (root / "user.js").is_symlink()
    assert os.listdir(root) == ["user.js"], "nothing temporary left"


def test_a_link_in_the_place_of_a_folder_is_replaced_too(tmp_path, victim):
    root = tmp_path / "data"
    root.mkdir()
    (root / "chrome").symlink_to(victim.parent)
    inside.write(root, "chrome/userChrome.css", "css")
    assert os.listdir(victim.parent) == ["notes.txt"]
    assert (root / "chrome" / "userChrome.css").read_text() == "css"


def test_reading_takes_files_only(tmp_path, victim):
    root = tmp_path / "data"
    root.mkdir()
    (root / "link").symlink_to(victim)
    os.mkfifo(root / "pipe")
    (root / "ok").write_text("x")
    for name in ("link", "pipe", "missing", "ok/x"):
        with pytest.raises(OSError):
            inside.read(root, name)
    assert inside.read(root, "ok") == b"x"
    for bad in ("../x", "/etc/passwd", "a/../b", ""):
        with pytest.raises(ValueError):
            inside.write(root, bad, "x")


def test_removing_and_listing_stay_inside(tmp_path, victim):
    root = tmp_path / "data"
    root.mkdir()
    (root / "extensions").symlink_to(victim.parent)
    assert inside.names(root, "extensions") == []
    inside.remove(root, "extensions/notes.txt")
    inside.remove(root, "not/there")
    assert victim.exists()


def test_nothing_a_launch_writes_follows_a_planted_link(profile, fp, victim, monkeypatch, tmp_path):
    """Every file Kiwi Fox writes into browser-data before a launch, planted."""
    from kiwi_fox.core.engines import fetch

    pack = tmp_path / "pack.xpi"
    pack.write_bytes(b"pack")
    monkeypatch.setattr(fetch, "langpack", lambda version, locale: pack)
    store._write_json(paths.profile_dir(profile.id) / "profile.json", profile.model_dump_json())
    data = launch.browser_data_dir(profile)
    data.mkdir(parents=True)
    for name in ("user.js", "xulstore.json", "prefs.js"):
        (data / name).symlink_to(victim)
    for name in ("chrome", "extensions"):
        (data / name).symlink_to(victim.parent)
    launch.write_user_js(profile, fp)
    launch.write_user_chrome(profile, fp)
    launch.install_langpack(profile, fp)
    launch.reset_toolbar_layout(profile)
    geometry.prepare(profile, fp)
    assert victim.read_text() == "mine" and os.listdir(victim.parent) == ["notes.txt"]
    assert "user_pref" in (data / "user.js").read_text()


def test_a_language_pack_changed_by_the_browser_is_put_back(profile, fp, monkeypatch, tmp_path):
    from kiwi_fox.core.engines import fetch

    pack = tmp_path / "pack.xpi"
    pack.write_bytes(b"good")
    monkeypatch.setattr(fetch, "langpack", lambda version, locale: pack)
    launch.install_langpack(profile, fp)
    found = list((launch.browser_data_dir(profile) / "extensions").glob("langpack-*"))
    assert len(found) == 1
    found[0].write_bytes(b"evil")  # the same size
    launch.install_langpack(profile, fp)
    assert found[0].read_bytes() == b"good"
