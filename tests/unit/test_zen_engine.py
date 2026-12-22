"""Zen Browser: Firefox's engine code with Zen's own binary, download and policies."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile

import pytest
from kiwi_proxy import exits
from kiwi_proxy.models import Endpoint

from kiwi_fox.core import engine_versions as ev
from kiwi_fox.core import paths, snapshots, store
from kiwi_fox.core.engines import get_engine, installed_versions
from kiwi_fox.core.engines import zen_fetch as zen


def _tarball(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _release(tag, data=b"", *, digest=None, name=None, **more):
    digest = "sha256:" + hashlib.sha256(data).hexdigest() if digest is None else digest
    return {"tag_name": tag, "assets": [{"name": name or zen.TARBALL, "digest": digest}], **more}


GOOD = _tarball({"zen/zen": b"#!/bin/sh\n", "zen/application.ini": b"[App]\n"})


@pytest.fixture
def github(monkeypatch):
    """GitHub's releases of Zen: {version: (release, the file it serves)}."""
    shelf = {"1.27.1b": (_release("1.27.1b", GOOD), GOOD)}
    got = []

    def get(url, timeout=60):
        if url == zen.RELEASES:
            return json.dumps([r for r, _ in shelf.values()]).encode()
        return json.dumps(shelf[url.rsplit("/", 1)[1]][0]).encode()

    def download(url, dest, progress=None, timeout=300):
        got.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(shelf[url.split("/")[-2]][1])

    monkeypatch.setattr(zen, "_get", get)
    monkeypatch.setattr(zen, "_download", download)
    shelf["got"] = got  # type: ignore[assignment]
    yield shelf
    assert all(
        u.startswith("https://github.com/zen-browser/desktop/releases/download/") for u in got
    )


@pytest.fixture
def shelf(github):
    got = github.pop("got")
    return github, got


def _exit():
    return exits.create("zen-exit", Endpoint(host="10.64.0.1", port=1080)).id


# ------------------------------------------------------------------ releases
def test_only_releases_with_a_checked_linux_file_are_offered():
    listing = [
        _release("1.27b"),
        _release("1.27.1b"),
        _release("1.28b", digest=""),  # GitHub lists no checksum
        _release("1.29b", name="zen.installer.exe"),
        _release("1.30b", prerelease=True),
        _release("1.31b", draft=True),
        _release("twilight"),
        _release("1.9b"),
    ]
    assert zen.versions(listing) == ["1.27.1b", "1.27b", "1.9b"]
    assert ev.key("1.28b") > ev.key("1.27.1b") > ev.key("1.27b") > ev.key("1.9b")
    assert zen.versions({"message": "API rate limit exceeded"}) == []
    for bad in ("../../etc", "1.27.1", "twilight"):
        with pytest.raises(zen.FetchError, match="not a Zen version"):
            zen.discover(bad)


# ------------------------------------------------------------------ download
def test_zen_is_installed_with_updates_off_and_ublock(shelf):
    _github, got = shelf
    assert ev.install("zen") == "1.27.1b"
    dest = zen.target_dir("1.27.1b")
    assert installed_versions("zen") == ["1.27.1b"] and (dest / "zen").stat().st_mode & 0o111
    policies = json.loads((dest / "distribution" / "policies.json").read_text())["policies"]
    assert policies["DisableAppUpdate"] is True
    assert policies["ExtensionSettings"][zen.UBLOCK]["installation_mode"] == "normal_installed"
    # With Firefox's whole file Zen saved no tabs and no workspaces.
    assert set(policies) == {"DisableAppUpdate", "ExtensionSettings"}
    zen.fetch("1.27.1b")
    assert len(got) == 1, "already here"


def test_a_file_that_is_not_the_listed_one_is_deleted(shelf):
    github, _got = shelf
    github["1.27.1b"] = (github["1.27.1b"][0], _tarball({"zen/zen": b"evil"}))
    with pytest.raises(zen.FetchError, match="does not match the checksum"):
        zen.fetch()
    assert installed_versions("zen") == []
    assert not (paths.cache_dir() / "zen-1.27.1b.tar.xz").exists()


def test_a_release_without_a_checksum_is_not_downloaded(shelf):
    github, got = shelf
    github["1.27.1b"] = (_release("1.27.1b", digest=""), GOOD)
    with pytest.raises(zen.FetchError, match="no checksum"):
        zen.fetch("1.27.1b")
    assert got == []
    with pytest.raises(zen.FetchError, match="no Linux download with a checksum"):
        zen.fetch()


# ------------------------------------------------------------------- profile
def test_a_zen_profile_runs_zens_own_binary_through_its_exit(shelf):
    ev.install("zen")
    p = store.create("calm", _exit(), None, engine="zen")
    eng = get_engine("zen")
    env = eng.env(p)
    assert (env["KF_ENGINE_BIN"], env["KF_ENGINE_DIR"]) == ("zen", "/opt/zen")
    assert "CAMOU_CONFIG" not in env and eng.config(None, p, None) == {}
    assert eng.engine_dir(p) == zen.target_dir("1.27.1b")
    prefs = eng.prefs(None, p)
    assert prefs["network.proxy.type"] == 1 and prefs["network.proxy.failover_direct"] is False
    assert prefs["browser.sessionstore.interval"] == 5000, "Zen alone saves tabs once a minute"
    spec = eng.build_spec(p, None, gateway="gw", exit_ip=None)
    assert spec.network == "container:gw"
    assert (str(zen.target_dir("1.27.1b")), "/opt/zen", "ro,z") in spec.volumes


def test_a_restored_zen_profile_asks_for_the_zen_it_needs(shelf):
    p = store.create("calm", _exit(), None, engine="zen")
    assert snapshots.missing_engine(p) == ("zen", "newest")
    assert snapshots.fetch_hint("zen", "newest") == "kiwi-fox engine fetch --engine zen"
    snapshots.fetch_engine("zen", "newest")
    assert snapshots.missing_engine(p) is None
    ini = paths.profile_dir(p.id) / "browser-data" / "compatibility.ini"
    ini.write_text("[Compatibility]\nLastVersion=1.27.1b_20261219014157/20261219014157\n")
    assert snapshots.missing_engine(p) is None
    ini.write_text("[Compatibility]\nLastVersion=1.28b_20270101000000/20270101000000\n")
    assert snapshots.missing_engine(p) == ("zen", "newest"), "it ran on a newer Zen elsewhere"


@pytest.mark.parametrize(
    "name",
    ["zen-sessions.jsonlz4", "zen-sessions-backup/clean.jsonlz4", "zen-themes.json",
     "zen-live-folders.jsonlz4", "chrome/zen-themes/x/chrome.css", "extensions/uBlock0@raymondhill.net.xpi"],
)  # fmt: skip
def test_zens_own_files_travel_in_a_snapshot(name):
    assert not snapshots.skipped(f"browser-data/{name}")


# ------------------------------------------------------------------- command
def test_the_command_names_the_browser_a_profile_really_has(shelf, capsys):
    from kiwi_fox import cli

    _exit()
    assert cli.main(["new", "early", "--exit", "zen-exit", "--engine", "zen"]) == 0
    out = capsys.readouterr().out
    assert "Zen (none installed yet — kiwi-fox engine fetch --engine zen)" in out
    assert cli.main(["engine", "fetch", "--engine", "zen"]) == 0
    assert cli.main(["new", "calm", "--exit", "zen-exit", "--engine", "zen"]) == 0
    out = capsys.readouterr().out
    assert "engine  : Zen 1.27.1b (follows the newest installed)" in out and "Firefox" not in out
    assert cli.main(["show", "calm"]) == 0
    assert "engine    Zen 1.27.1b" in capsys.readouterr().out
    assert cli.main(["engine", "list"]) == 0
    assert "zen        1.27.1b" in capsys.readouterr().out
    assert cli.main(["new", "x", "--exit", "zen-exit", "--engine", "zen", "--seed", "a" * 32]) != 0
    assert "Zen is not spoofed" in capsys.readouterr().err


def test_every_list_of_engines_has_the_same_ones():
    """The engines are named in several places; one that lacks Zen would hide it."""
    from typing import get_args

    from kiwi_fox.core import icons, settings
    from kiwi_fox.core.engines import TITLES
    from kiwi_fox.core.models import EngineName

    names = set(ev.ENGINES)
    assert names == set(get_args(EngineName)) == set(TITLES) == set(icons.ENGINE_ICONS)
    for name in names:
        assert hasattr(settings.Settings(), f"{name}_default")
        assert ev.target_dir(name, "1").name == f"{name}-1"
        assert get_engine(name).name == name


def test_every_engine_that_keeps_tabs_saves_them_every_few_seconds():
    """Quit sends SIGTERM, on which Firefox before 163 ends without a last save."""
    from kiwi_fox.core.fingerprint import generate

    for name in ("firefox", "librewolf", "zen", "camoufox"):
        fp = (
            generate(engine_version="159.0", country="SE", seed="a" * 32)
            if name == "camoufox"
            else None
        )
        p = store.create(f"tabs-{name}", None, fp, engine=name)
        assert get_engine(name).prefs(fp, p)["browser.sessionstore.interval"] <= 5000, name
