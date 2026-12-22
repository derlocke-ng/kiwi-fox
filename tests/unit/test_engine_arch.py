"""Engine downloads for the machine's architecture: x86-64 and 64-bit ARM."""

from __future__ import annotations

import importlib

import pytest

from kiwi_fox.core.engines import arch


@pytest.fixture
def on(monkeypatch):
    def set_machine(m):
        monkeypatch.setattr(arch.platform, "machine", lambda: m)
        from kiwi_fox.core.engines import (
            fetch,
            firefox_fetch,
            librewolf_fetch,
            torbrowser_fetch,
            zen_fetch,
        )

        return [
            importlib.reload(x)
            for x in (firefox_fetch, torbrowser_fetch, librewolf_fetch, fetch, zen_fetch)
        ]

    yield set_machine
    monkeypatch.undo()
    from kiwi_fox.core.engines import (
        fetch,
        firefox_fetch,
        librewolf_fetch,
        torbrowser_fetch,
        zen_fetch,
    )

    for x in (firefox_fetch, torbrowser_fetch, librewolf_fetch, fetch, zen_fetch):
        importlib.reload(x)


def test_arm_machines_get_arm_builds(on):
    ff, tb, lw, cf, zen = on("aarch64")
    assert ff.TARBALL_PATH == "linux-aarch64/en-US/firefox-{v}.tar.xz"
    assert "download-linux-aarch64.json" in tb.VERSION_JSON
    assert "tor-browser-linux-aarch64-{v}" in tb.TARBALL
    assert "librewolf-{v}-linux-arm64-package" in lw.TARBALL
    assert zen.TARBALL == "zen.linux-aarch64.tar.xz" and zen.DOWNLOAD.endswith(zen.TARBALL)
    assert cf.ASSET_RE.match("camoufox-158.0.1-beta.25-lin.arm64.zip")
    assert not cf.ASSET_RE.match("camoufox-158.0.1-beta.25-lin.x86_64.zip")
    assert cf.ASSET_RE.match("camoucat-159.0-beta.48-lin.arm64.zip")
    assert not cf.ASSET_RE.match("camoucat-159.0-beta.48-lin.x86_64.zip")
    assert "linux-aarch64/xpi/" in cf.LANGPACK_PATH


def test_x86_64_machines_are_as_before(on):
    ff, tb, lw, cf, zen = on("x86_64")
    assert ff.TARBALL_PATH == "linux-x86_64/en-US/firefox-{v}.tar.xz"
    assert "tor-browser-linux-x86_64-{v}" in tb.TARBALL
    assert "linux-x86_64-package" in lw.TARBALL
    assert zen.TARBALL == "zen.linux-x86_64.tar.xz"
    assert cf.ASSET_RE.match("camoufox-158.0.1-beta.25-lin.x86_64.zip")
    assert cf.ASSET_RE.match("camoucat-159.0-beta.48-lin.x86_64.zip")


def test_another_architecture_fails_to_find_rather_than_fetching_a_wrong_build(on):
    ff, *_ = on("riscv64")
    assert ff.TARBALL_PATH.startswith("linux-riscv64/")
