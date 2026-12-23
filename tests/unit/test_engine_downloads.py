"""Downloads that become programs: what is checked, where it is unpacked, and that the
version there stays until the new one is in."""

from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from kiwi_fox.core import paths
from kiwi_fox.core.engines import fetch, firefox_fetch, place

REAL_LANGPACK = fetch.langpack  # conftest swaps it, so no other test downloads one


def _tarball(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture
def mozilla(monkeypatch):
    """Mozilla's release folder; `signed` is what its SHA512SUMS lists."""

    class Site:
        files: dict[str, bytes] = {}
        signed: dict[str, bytes] = {}
        good_signature = True
        offline = False
        asked: list[str] = []

        def sums(self, _ver):
            if self.offline:
                raise OSError("Network is unreachable")
            if not self.good_signature:
                raise firefox_fetch.FetchError("SHA512SUMS signature did not verify")
            return "".join(
                f"{hashlib.sha512(v).hexdigest()}  {k}\n" for k, v in self.signed.items()
            )

        def download(self, url, dest, progress=None, timeout=300):
            self.asked.append(url)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(next(v for k, v in self.files.items() if url.endswith(k)))

    site = Site()
    site.files, site.signed, site.asked = {}, {}, []
    monkeypatch.setattr(firefox_fetch, "signed_sums", site.sums)
    monkeypatch.setattr(firefox_fetch, "_download", site.download)
    monkeypatch.setattr(fetch, "langpack", REAL_LANGPACK)
    return site


PACK = fetch.LANGPACK_PATH.format(locale="de")


# ------------------------------------------------------------- language packs
def test_a_language_pack_is_what_mozilla_signed_or_not_taken(mozilla):
    mozilla.files[PACK] = mozilla.signed[PACK] = b"pack"
    got = fetch.langpack("158.0.1", "de")
    assert got.read_bytes() == b"pack"
    assert fetch.langpack("158.0.1", "de") == got and len(mozilla.asked) == 1, "checked once"

    mozilla.files[PACK] = b"evil"
    with pytest.raises(fetch.RepairError, match="not taken"):
        fetch.langpack("158.0.2", "de")
    assert not (paths.engines_dir() / "langpacks" / "158.0.2" / "de.xpi").exists()
    mozilla.good_signature = False
    with pytest.raises(fetch.RepairError, match="signature did not verify"):
        fetch.langpack("158.0.3", "de")


def test_a_language_pack_changed_on_disk_is_fetched_again(mozilla):
    mozilla.files[PACK] = mozilla.signed[PACK] = b"pack"
    got = fetch.langpack("158.0.1", "de")
    got.write_bytes(b"evil")
    assert fetch.langpack("158.0.1", "de").read_bytes() == b"pack"


def test_a_pack_from_before_the_check_is_checked_when_mozilla_can_be_asked(mozilla):
    old = paths.engines_dir() / "langpacks" / "158.0.1" / "de.xpi"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"evil")
    mozilla.files[PACK] = mozilla.signed[PACK] = b"pack"
    mozilla.offline = True
    assert fetch.langpack("158.0.1", "de") == old, "offline: as before, not English all at once"
    mozilla.offline = False
    assert fetch.langpack("158.0.1", "de").read_bytes() == b"pack"
    with pytest.raises(fetch.RepairError, match="could not download"):
        mozilla.offline = True
        fetch.langpack("158.0.9", "de")


# ---------------------------------------------------------------- GPU helpers
def test_gpu_helpers_come_from_a_signed_tarball(mozilla, tmp_path, monkeypatch):
    path = firefox_fetch.TARBALL_PATH.format(v="158.0.1")
    good = _tarball({"firefox/gfxtest": b"helper"})
    monkeypatch.setattr(fetch, "expected_gl_helpers", lambda d: ["gfxtest"])
    engine = tmp_path / "engine"
    engine.mkdir()
    cached = paths.cache_dir() / "firefox-158.0.1.tar.xz"
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(_tarball({"firefox/gfxtest": b"evil"}))  # an unchecked one, from before
    mozilla.signed[path] = mozilla.files[path] = good
    assert fetch.install_gl_helpers_from_mozilla(engine, "158.0.1") == ["gfxtest"]
    assert (engine / "gfxtest").read_bytes() == b"helper"
    (engine / "gfxtest").unlink()
    assert not cached.exists(), "nothing reads it again"
    mozilla.files[path] = _tarball({"firefox/gfxtest": b"evil"})
    with pytest.raises(fetch.RepairError, match="no GPU helpers"):
        fetch.install_gl_helpers_from_mozilla(engine, "158.0.1")
    assert not (engine / "gfxtest").exists()


# ------------------------------------------------------------------ unpacking
def test_an_archive_sets_modes_on_its_own_files_only(tmp_path):
    victim = tmp_path / "key"
    victim.write_text("k")
    victim.chmod(0o600)
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for name, mode in ((str(victim), 0o100777), ("../key", 0o100777), ("camoucat", 0o104777)):
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            z.writestr(info, "x")
    folder = tmp_path / "in" / "staging"
    folder.mkdir(parents=True)
    fetch._unpack(archive, folder)
    assert victim.read_text() == "k" and victim.stat().st_mode & 0o7777 == 0o600
    assert (folder / "camoucat").stat().st_mode & 0o7777 == 0o755, "no setuid, not for all"


# ----------------------------------------------------------- taking the place
def test_two_patch_releases_do_not_share_a_folder():
    a, b = (firefox_fetch.target_dir(v) for v in ("159.0.1", "159.0.2"))
    with place.staging(a) as one, place.staging(b) as two:
        assert one != two and one.is_dir() and two.is_dir()
        assert firefox_fetch.installed() == []
    assert list(paths.engines_dir().iterdir()) == []


def _firefox(monkeypatch, mozilla, data: bytes):
    path = firefox_fetch.TARBALL_PATH.format(v="159.0.1")
    mozilla.files[path] = mozilla.signed[path] = _tarball({"firefox/firefox": data})


def test_the_download_goes_once_installed_and_so_do_old_ones(mozilla, monkeypatch):
    import os
    import time

    cache = paths.cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    kept = ("engine-releases.json", "notes.zip", "zen-1.27.1b.tar.xz")  # the last: today's
    old = ("camoufox-v158.0.1-beta.41.zip", "firefox-152.0.4.tar.xz", "tor-browser-16.0.1.tar.xz")
    for name in (*kept, *old):
        (cache / name).write_text("x")
    for name in (*kept[:2], *old):
        os.utime(cache / name, (time.time() - 3 * 86400,) * 2)
    _firefox(monkeypatch, mozilla, b"one")
    dest = firefox_fetch.fetch("159.0.1")
    assert (dest / "firefox").read_bytes() == b"one"
    assert sorted(p.name for p in cache.iterdir() if p.is_file()) == sorted(kept)


def test_a_reinstall_that_fails_keeps_the_version_there(mozilla, monkeypatch):
    _firefox(monkeypatch, mozilla, b"one")
    dest = firefox_fetch.fetch("159.0.1")
    assert (dest / "firefox").read_bytes() == b"one"
    _firefox(monkeypatch, mozilla, b"two")
    real, calls = place.os.rename, []

    def rename(src, dst):
        calls.append(dst)
        if len(calls) == 2:  # the new one into place
            raise OSError("no space left on device")
        real(src, dst)

    monkeypatch.setattr(place.os, "rename", rename)
    with pytest.raises(OSError, match="no space"):
        firefox_fetch.fetch("159.0.1", force=True)
    assert (dest / "firefox").read_bytes() == b"one"
    monkeypatch.setattr(place.os, "rename", real)
    firefox_fetch.fetch("159.0.1", force=True)
    assert (dest / "firefox").read_bytes() == b"two"
    assert [p.name for p in paths.engines_dir().iterdir()] == ["firefox-159.0.1"]


def test_a_swap_that_was_cut_off_is_undone_by_the_next(mozilla, monkeypatch):
    _firefox(monkeypatch, mozilla, b"one")
    dest = firefox_fetch.fetch("159.0.1")
    dest.rename(place._sibling(dest, "before"))
    with place.staging(dest):
        assert (dest / "firefox").read_bytes() == b"one"


def test_a_camoucat_without_a_checksum_is_not_installed(monkeypatch):
    asset = fetch.Asset(
        "159.0", "v159.0-beta.48", "camoucat.zip", "https://x", "camoucat", None, None
    )
    monkeypatch.setattr(fetch, "discover_asset", lambda *a, **k: asset)
    monkeypatch.setattr(fetch, "interface_problem", lambda *a: None)
    monkeypatch.setattr(fetch, "_download", lambda *a, **k: pytest.fail("downloaded"))
    with pytest.raises(fetch.EngineRefused, match="no checksum"):
        fetch.fetch()


def test_the_signature_over_the_list_is_what_counts(monkeypatch, tmp_path):
    """signed_sums itself: the pinned key, then gpgv over the list."""
    monkeypatch.setattr(firefox_fetch, "_get", lambda url, timeout=60: url.encode())
    monkeypatch.setattr(firefox_fetch, "key_fingerprint", lambda b: "0" * 40)
    with pytest.raises(firefox_fetch.FetchError, match="not the pinned"):
        firefox_fetch.signed_sums("159.0.1")
    monkeypatch.setattr(
        firefox_fetch, "key_fingerprint", lambda b: firefox_fetch.MOZ_KEY_FINGERPRINT
    )
    monkeypatch.setattr(firefox_fetch, "_keyring_from", lambda b, p: Path(p).write_bytes(b))
    monkeypatch.setattr(firefox_fetch, "gpgv_ok", lambda *a: False)
    with pytest.raises(firefox_fetch.FetchError, match="did not verify"):
        firefox_fetch.signed_sums("159.0.1")
