"""Camoufox renamed itself Camoucat (159.0-beta.45): new repository, new archive
and launcher names. Kiwi Fox fetches, checks and runs those builds and keeps the
camoufox ones it has, and never starts a profile on an engine it cannot tell
takes the fingerprint."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest
from kiwi_proxy import exits

from kiwi_fox.core import launch, store
from kiwi_fox.core.engines import arch
from kiwi_fox.core.engines import fetch as cf
from kiwi_fox.core.engines.camoufox import Camoufox, fontconfig_xml
from kiwi_fox.core.models import Endpoint

LIBXUL_OK = (
    b"\x7fELF...MaskConfig\x00CAMOU_CONFIG_\x00ERROR: Invalid JSON passed to CAMOU_CONFIG!\n"
)
LIBXUL_RENAMED = b"\x7fELF...MaskConfig\x00CAMOUCAT_CONFIG_\x00"
ARCH = arch.name("camoufox")


def _engine(d, *, name="camoucat", libxul=LIBXUL_OK, manifest=None):
    d.mkdir(parents=True, exist_ok=True)
    for f in (name, f"{name}-bin"):
        (d / f).write_text("#!/bin/sh\n")
        (d / f).chmod(0o755)
    (d / "libxul.so").write_bytes(libxul)
    (d / "fonts" / "W").mkdir(parents=True, exist_ok=True)
    (d / "fonts" / "groups.json").write_text(json.dumps({"readBy": {"win": ["W"]}}))
    if manifest is not None:
        (d / cf.MANIFEST).write_text(json.dumps(manifest))
    return d


# ------------------------------------------------------------------ discovery
def test_both_names_of_the_archive_are_found():
    assert cf.ASSET_RE.match(f"camoucat-159.0-beta.48-lin.{ARCH}.zip")["product"] == "camoucat"
    assert cf.ASSET_RE.match(f"camoufox-158.0.1-beta.41-lin.{ARCH}.zip")["product"] == "camoufox"
    assert not cf.ASSET_RE.match(f"camoucat-159.0-beta.48-mac.{ARCH}.zip")
    assert "daijro/camoucat" in cf.API_ALL


def _release(tag, product, ver, *, digest="sha256:" + "ab" * 32, prerelease=False, manifest=True):
    assets = [
        {
            "name": f"{product}-{ver}-{tag.rsplit('-', 1)[1]}-lin.{ARCH}.zip",
            "browser_download_url": f"https://example.test/{tag}/{product}.zip",
            "digest": digest,
        },
        {"name": f"{product}-{ver}-x-win.x86_64.zip", "browser_download_url": "x"},
    ]
    if manifest:
        assets.append(
            {"name": "manifest.json", "browser_download_url": f"https://example.test/{tag}/m.json"}
        )
    return {"tag_name": tag, "prerelease": prerelease, "draft": False, "assets": assets}


RELEASES = [
    _release("v159.0-beta.49", "camoucat", "159.0", prerelease=True),
    _release("v159.0-beta.48", "camoucat", "159.0"),
    _release("v159.0-beta.43", "camoufox", "159.0"),
    _release("v158.0.1-beta.41", "camoufox", "158.0.1", digest=None),
]


def test_the_newest_build_of_a_version_is_camoucat_and_carries_its_checksum(monkeypatch):
    monkeypatch.setattr(cf, "_get_json", lambda url, timeout=60: RELEASES)
    a = cf.discover_asset("159.0")
    assert (a.tag, a.product, a.sha256) == ("v159.0-beta.48", "camoucat", "ab" * 32)
    assert a.manifest_url == "https://example.test/v159.0-beta.48/m.json"
    # its newest stable build, unless betas are asked for or there is nothing else
    assert cf.discover_asset("159.0", allow_prerelease=True).tag == "v159.0-beta.49"
    monkeypatch.setattr(cf, "_get_json", lambda url, timeout=60: RELEASES[:1])
    assert cf.discover_asset("159.0").tag == "v159.0-beta.49"
    monkeypatch.setattr(cf, "_get_json", lambda url, timeout=60: RELEASES)
    old = cf.discover_asset("158.0.1")
    assert (old.product, old.sha256) == ("camoufox", None)
    assert cf.discover("158.0.1")[:2] == ("158.0.1", "v158.0.1-beta.41")


# ------------------------------------------------------------- engine folders
def test_an_engine_folder_runs_whichever_launcher_it_has(tmp_path):
    assert cf.binary(_engine(tmp_path / "a", name="camoucat")) == "camoucat"
    assert cf.binary(_engine(tmp_path / "b", name="camoufox")) == "camoufox"
    assert cf.binary(tmp_path / "c") is None


def test_installed_lists_camoucat_and_camoufox_engines():
    _engine(cf.target_dir("158.0.1"), name="camoufox")
    _engine(cf.target_dir("159.0"), name="camoucat", manifest={"interface": 1})
    (cf.target_dir("160.0")).mkdir()  # an empty folder is no engine
    assert cf.installed() == ["158.0.1", "159.0"]
    assert cf.preferred() == "159.0"


def test_a_refused_engine_is_never_the_one_new_profiles_get():
    _engine(cf.target_dir("158.0.1"), name="camoufox")
    _engine(cf.target_dir("159.0"), name="camoucat", manifest={"interface": 2})
    assert cf.preferred() == "158.0.1"


# ------------------------------------------------------------- the fingerprint
def test_an_engine_it_can_tell_takes_the_fingerprint_may_run(tmp_path):
    assert cf.config_problem(_engine(tmp_path / "a", manifest={"interface": 1})) is None
    # upstream: a manifest without the field is interface 1
    assert cf.config_problem(_engine(tmp_path / "b", manifest={"tag": "x"})) is None
    # every Camoufox release was interface 1, with or without a manifest
    assert cf.config_problem(_engine(tmp_path / "c", name="camoufox")) is None


@pytest.mark.parametrize(
    "kwargs, says",
    [
        ({"manifest": {"interface": 2}}, "launch interface 2"),
        ({"manifest": {"interface": "1"}}, "no launch interface"),
        ({}, "no launch interface"),  # a Camoucat without its manifest
        ({"manifest": {"interface": 1}, "libxul": LIBXUL_RENAMED}, "does not read CAMOU_CONFIG"),
        ({"manifest": {"interface": 1}, "libxul": b""}, "does not read CAMOU_CONFIG"),
    ],
)
def test_an_engine_it_cannot_tell_takes_the_fingerprint_is_refused(tmp_path, kwargs, says):
    problem = cf.config_problem(_engine(tmp_path / "e", **kwargs))
    assert problem and says in problem


def test_no_libxul_is_refused_too(tmp_path):
    d = _engine(tmp_path / "e", manifest={"interface": 1})
    (d / "libxul.so").unlink()
    assert "does not read CAMOU_CONFIG" in cf.config_problem(d)


def test_an_engine_whose_windows_fonts_cannot_be_named_is_refused(tmp_path):
    # Measured on Camoucat 159: with no folder named, a page sees 0 of 36 fonts.
    d = _engine(tmp_path / "e", manifest={"interface": 1})
    (d / "fonts" / "groups.json").write_text("{}")
    assert "cannot find the Windows fonts" in cf.config_problem(d)
    # an engine that registers its own fonts, or one with the old layout, is fine
    (d / "camoufox.cfg").write_text('defaultPref("gfx.bundled-fonts.activate", 1);')
    assert cf.config_problem(d) is None
    (d / "camoufox.cfg").unlink()
    (d / "fonts" / "windows").mkdir()
    assert cf.config_problem(d) is None


# ---------------------------------------------------------------------- fetch
def _zip(name="camoucat", libxul=LIBXUL_OK) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in (name, f"{name}-bin"):
            info = zipfile.ZipInfo(f)
            info.external_attr = 0o100755 << 16
            z.writestr(info, "#!/bin/sh\n")
        z.writestr("libxul.so", libxul)
        z.writestr("properties.json", "[]")
        z.writestr("fonts/groups.json", json.dumps({"readBy": {"win": ["W"]}}))
        z.writestr("fonts/W/145__segoeui.ttf", "")
    return buf.getvalue()


@pytest.fixture
def github(monkeypatch):
    """GitHub at its boundary: the release list, the manifest, the archive."""
    state = {"zip": _zip(), "manifest": {"tag": "v159.0-beta.48", "interface": 1}, "downloads": 0}

    def releases():
        digest = "sha256:" + hashlib.sha256(state["zip"]).hexdigest()
        return [_release("v159.0-beta.48", "camoucat", "159.0", digest=state.get("digest", digest))]

    def get_json(url, timeout=60):
        return state["manifest"] if url.endswith("m.json") else releases()[0]

    class Resp(io.BytesIO):
        headers: dict = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(url, timeout=None):
        state["downloads"] += 1
        return Resp(state["zip"])

    monkeypatch.setattr(cf, "_get_json", get_json)
    monkeypatch.setattr(cf.urllib.request, "urlopen", urlopen)
    return state


def test_fetch_installs_a_camoucat_build_with_its_manifest(github):
    dest = cf.fetch()
    assert dest == cf.target_dir("159.0")
    assert cf.binary(dest) == "camoucat"
    assert (dest / "camoucat").stat().st_mode & 0o111
    assert json.loads((dest / cf.MANIFEST).read_text())["interface"] == 1
    assert cf.version_of(dest) == "v159.0-beta.48"
    assert cf.config_problem(dest) is None
    assert cf.installed() == ["159.0"]


def test_an_archive_that_does_not_match_its_checksum_is_not_installed(github):
    github["digest"] = "sha256:" + "00" * 32
    with pytest.raises(cf.EngineRefused, match="checksum"):
        cf.fetch()
    assert not cf.target_dir("159.0").exists()
    assert not list(cf.paths.cache_dir().glob("*.zip"))


def test_a_release_in_another_launch_interface_is_not_even_downloaded(github):
    github["manifest"] = {"tag": "v159.0-beta.48", "interface": 2}
    with pytest.raises(cf.EngineRefused, match="launch interface 2"):
        cf.fetch()
    assert github["downloads"] == 0
    assert not cf.target_dir("159.0").exists()


def test_a_build_that_does_not_read_camou_config_is_not_installed(github):
    github["zip"] = _zip(libxul=LIBXUL_RENAMED)
    with pytest.raises(cf.EngineRefused, match="does not read CAMOU_CONFIG"):
        cf.fetch()
    assert not cf.target_dir("159.0").exists()
    assert not cf.target_dir("159.0").with_suffix(".incoming").exists()


# --------------------------------------------------------------------- launch
def test_the_container_starts_the_engines_own_launcher(fp, profile):
    _engine(cf.target_dir(fp.engine_version), name="camoucat", manifest={"interface": 1})
    assert Camoufox().env(fp, profile, None)["KF_ENGINE_BIN"] == "camoucat"
    old = cf.target_dir(fp.engine_version)
    for f in ("camoucat", "camoucat-bin"):
        (old / f).unlink()
    _engine(old, name="camoufox")
    assert Camoufox().env(fp, profile, None)["KF_ENGINE_BIN"] == "camoufox"


def test_no_container_is_built_on_a_refused_engine(fp, profile):
    _engine(cf.target_dir(fp.engine_version), libxul=LIBXUL_RENAMED, manifest={"interface": 1})
    with pytest.raises(cf.EngineRefused, match="CAMOU_CONFIG"):
        Camoufox().build_spec(profile, fp, gateway="kf-gw-x", exit_ip=None)


@pytest.fixture
def camoufox_profile(fake_proxy, monkeypatch, fp):
    monkeypatch.setattr(launch, "_wayland_mount", lambda: None)
    from kiwi_fox.core import gpu

    monkeypatch.setattr(gpu, "measurement", lambda: {"accelerated": True})
    ex = exits.create("cc-exit", Endpoint(host="10.64.0.1", port=1080)).id
    return store.create("cc", ex, fp, engine="camoufox")


def test_a_profile_is_never_launched_on_an_engine_that_might_drop_its_fingerprint(
    camoufox_profile, fake_proxy, fp
):
    _engine(cf.target_dir(fp.engine_version), manifest={"interface": 2})
    with pytest.raises(launch.LaunchError, match="launch interface 2"):
        launch.launch(camoufox_profile)
    assert fake_proxy.started == [] and fake_proxy.ups == []


def test_a_profile_launches_on_camoucat_with_its_fingerprint(camoufox_profile, fake_proxy, fp):
    _engine(cf.target_dir(fp.engine_version), manifest={"interface": 1})
    launch.launch(camoufox_profile)
    (spec,) = fake_proxy.started
    assert spec.env["KF_ENGINE_BIN"] == "camoucat"
    config = json.loads(
        "".join(v for k, v in sorted(spec.env.items()) if k.startswith("CAMOU_CONFIG_"))
    )
    assert config["navigator.userAgent"] == fp.ua


# ---------------------------------------------------------------------- fonts
def _font_bundle(d, *, activates):
    groups = {
        "L": [],
        "W": ["145__segoeui.ttf"],
        "LW": [],
        "MW": [],
        "LMW": ["1__arial.ttf"],
        "M": [],
    }
    for g, files in groups.items():
        (d / "fonts" / g).mkdir(parents=True, exist_ok=True)
        for f in files:
            (d / "fonts" / g / f).write_bytes(b"")
    (d / "fonts" / "groups.json").write_text(
        json.dumps({"groups": list(groups), "readBy": {"win": ["LMW", "LW", "MW", "W"]}})
    )
    cfg = 'defaultPref("gfx.bundled-fonts.activate", 1);\n' if activates else "// none\n"
    (d / ("camoufox.cfg" if activates else "camoucat.cfg")).write_text(cfg)
    return d


def test_camoucat_gets_the_windows_font_folders_named(fp, tmp_path):
    host = _font_bundle(_engine(tmp_path / "e", manifest={"interface": 1}), activates=False)
    xml = fontconfig_xml(fp, host_engine=host)
    for g in ("LMW", "LW", "MW", "W"):
        assert f"<dir>/opt/camoufox/fonts/{g}</dir>" in xml
    assert "<dir>/opt/camoufox/fonts/M</dir>" not in xml
    assert "<dir>/opt/camoufox/fonts</dir>" not in xml  # never the whole bundle
    assert "/opt/camoufox/fonts/*__" in xml
    assert "/fonts/windows/" not in xml


def test_158_gets_its_windows_folders_named_and_its_own_font_loading_off(
    fp, profile, tmp_path, monkeypatch
):
    """158 loaded its whole bundle itself, past fontconfig: serif, sans-serif,
    monospace, cursive and fantasy all drew in one font (measured on the VM)."""
    host = _font_bundle(_engine(tmp_path / "e", name="camoufox"), activates=True)
    xml = fontconfig_xml(fp, host_engine=host)
    for g in ("LMW", "LW", "MW", "W"):
        assert f"<dir>/opt/camoufox/fonts/{g}</dir>" in xml
    assert "<dir>/opt/camoufox/fonts/M</dir>" not in xml
    monkeypatch.setattr(cf, "target_dir", lambda version: host)
    assert Camoufox().prefs(fp, profile)["gfx.bundled-fonts.activate"] == 0


def test_an_engine_with_fonts_per_os_keeps_its_own_loading(fp, profile, tmp_path, monkeypatch):
    """Up to 156: fonts/windows/, loaded by the engine; nothing changes there."""
    host = _engine(tmp_path / "e", name="camoufox")
    (host / "fonts" / "groups.json").unlink()
    (host / "fonts" / "W").rmdir()
    (host / "fonts" / "windows").mkdir()
    xml = fontconfig_xml(fp, host_engine=host)
    assert "/opt/camoufox/fonts/windows/" in xml and "<dir>/opt/camoufox/fonts/" not in xml
    monkeypatch.setattr(cf, "target_dir", lambda version: host)
    assert "gfx.bundled-fonts.activate" not in Camoufox().prefs(fp, profile)


# ------------------------------------------------------------------- omni.ja
def test_an_omni_ja_python_cannot_read_skips_the_tweaks_instead_of_failing(tmp_path):
    # Camoucat 159's omni.ja: Mozilla's optimised jar layout, central directory first.
    d = _engine(tmp_path / "e", manifest={"interface": 1})
    (d / "browser").mkdir()
    for jar in ("omni.ja", "browser/omni.ja"):
        (d / jar).write_bytes(b"\xbe\x7d\xed\x00PK\x01\x02" + b"\x00" * 64)
    assert cf.search_is_disabled(d) is False
    for tweak in ("search", "window-rounding", "urlbar-tips"):
        with pytest.raises(cf.RepairError, match="optimised jar"):
            cf.apply_tweak(d, tweak)
    with pytest.raises(cf.RepairError, match="optimised jar"):
        cf.set_default_search(d, "ddg")
    assert cf.current_default_search(d) is None
    assert cf.tweak_state(d)["search"] is True


def test_an_engine_fetched_on_the_command_line_is_prepared_too(monkeypatch, tmp_path, capsys):
    from kiwi_fox.cli import main
    from kiwi_fox.core import setup

    prepared = []
    monkeypatch.setattr(cf, "fetch", lambda *a, **k: tmp_path / "camoufox-159.0")
    monkeypatch.setattr(
        setup, "prepare_camoufox", lambda v, *a: prepared.append(v) or ["default search: ddg"]
    )
    assert main(["engine", "fetch", "159.0"]) == 0
    assert prepared == ["159.0"] and "default search: ddg" in capsys.readouterr().out
