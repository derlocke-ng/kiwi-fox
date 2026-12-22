"""Zen Browser: Firefox's engine in Zen's own interface, as it comes.

Like stock Firefox, a Zen profile is not spoofed: there is no fingerprint and no
``CAMOU_CONFIG``, and a page sees an ordinary Linux Firefox with this machine's own
values. kiwi-fox adds what the container and the proxy need, exactly as for Firefox;
tabs, workspaces and mods are Zen's own files in the profile, so a snapshot has them.
"""

from __future__ import annotations

from pathlib import Path

from ..models import Fingerprint, Profile
from . import zen_fetch
from .firefox import Firefox

ENGINE_MOUNT = "/opt/zen"


class Zen(Firefox):
    name = "zen"
    binary = zen_fetch.BINARY
    engine_mount = ENGINE_MOUNT

    def engine_dir(self, profile: Profile, fp: Fingerprint | None = None) -> Path:
        from ..engine_versions import version_of

        version = version_of(profile)
        if not version:
            raise RuntimeError("no Zen installed; run `kiwi-fox engine fetch --engine zen`")
        return zen_fetch.target_dir(version)

    def prefs(self, *args, **kwargs) -> dict[str, object]:
        # Zen writes its tabs down once a minute, Firefox every 15 s. Quitting from
        # kiwi-fox ends the browser without a last save, so Firefox's pace it is.
        return {**super().prefs(*args, **kwargs), "browser.sessionstore.interval": 15000}
