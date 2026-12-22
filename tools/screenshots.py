#!/usr/bin/env python3
"""The screenshots kiwi shows for Kiwi Fox (kiwi.manifest SCREENSHOTS): the real window
and dialogs from this checkout, dark, 1040x740, with made-up data in a temporary folder.
No real host name, network name, password or address of this machine appears; the
kiwi icons are read from ~/.local/share/icons.

    make screenshots          (needs a display: xvfb-run, or a headless compositor)
    python3 tools/screenshots.py data/screenshots
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
ROOT = Path(tempfile.mkdtemp(prefix="shots-"))
os.environ["KIWI_PROXY_SECRETS"] = "file"
os.environ["HOSTNAME"] = "laptop"
for var in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
    os.environ[var] = str(ROOT / var.lower())

# The app icons only (kiwi-icons, installed in ~/.local/share/icons): nothing else of this machine.
(ROOT / "xdg_data_home").mkdir(parents=True)
(ROOT / "xdg_data_home" / "icons").symlink_to(Path.home() / ".local/share/icons")

import socket  # noqa: E402

socket.gethostname = lambda: "laptop"  # default network and box names use it

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

Adw.init()
Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
SIZE = (1040, 740)


def pump(seconds: float = 1.5) -> None:
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.02)


def shoot(win: Gtk.Window, name: str) -> None:
    pump(2)
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, win.get_width(), win.get_height())
    win.get_renderer().render_texture(snap.to_node(), None).save_to_png(str(OUT / f"{name}.png"))
    print("wrote", OUT / f"{name}.png")


def window(cls, **patch):
    for name, value in patch.items():
        setattr(cls, name, value)
    win = cls()
    win.set_default_size(*SIZE)
    win.present()
    pump(3)
    return win


def quiet(cls):
    for name in ("_check_environment", "_repair_on_start"):
        if hasattr(cls, name):
            setattr(cls, name, lambda self, *a, **k: None)


# --------------------------------------------------------------- made-up exits
def exits_for_screens():
    from kiwi_proxy import exits
    from kiwi_proxy.models import DnsConfig, Endpoint, Expose

    made = {
        "tor-de": exits.create(
            "tor-de",
            Endpoint(host="10.89.231.20", port=9050, module="tor"),
            dns=DnsConfig(mode="remote", blocklists=["oisd-big"]),
            socks_auth="passthrough",
        ),
        "vpn-se": exits.create("vpn-se", Endpoint(host="10.124.0.2", port=1080)),
        "office": exits.create("office", Endpoint(host="198.51.100.24", port=1080)),
    }
    made["vpn-se"].expose = Expose(port=43145)
    exits.save(made["vpn-se"])
    return made


from kiwi_proxy import podman  # noqa: E402

from kiwi_fox.core import desktop, launch, paths, store  # noqa: E402
from kiwi_fox.core.fingerprint import generate  # noqa: E402
from kiwi_fox.ui import window as w  # noqa: E402
from kiwi_fox.ui.dialogs import NewProfileDialog, ProfileEditor  # noqa: E402

made = exits_for_screens()
podman.available = lambda: False
desktop.sync_entry = lambda profile, describe: False
launch.container_running = lambda p: p.name == "shopping"
launch.running = lambda p: p.name == "shopping"
for folder in ("camoufox-159.0", "camoufox-158.0.1", "firefox-161.0.1", "torbrowser-16.0.3"):
    (paths.engines_dir() / folder).mkdir(parents=True)
shopping = store.create(
    "shopping", made["vpn-se"].id, generate(engine_version="159.0", country="SE", seed="a" * 32)
)
store.create(
    "work", made["office"].id, generate(engine_version="159.0", country="DE", seed="b" * 32)
)
store.create("research", made["tor-de"].id, None, engine="torbrowser", engine_version="16.0.3")
store.create("plain", made["office"].id, None, engine="firefox", engine_version="161.0.1")
quiet(w.Window)
win = window(w.Window)
shoot(win, "1-profiles")
NewProfileDialog(win, lambda *a: None).present(win)
shoot(win, "2-new-profile")
win.destroy()
win = window(w.Window)
ProfileEditor(shopping, lambda *a: None).present(win)
shoot(win, "3-edit-profile")
win.destroy()

shutil.rmtree(ROOT, ignore_errors=True)
