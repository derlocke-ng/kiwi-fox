"""The machine's architecture as each engine's downloads name it. x86-64 and
64-bit ARM (aarch64) have builds of Firefox, Tor Browser, LibreWolf, Zen
and Camoufox; another architecture gets the machine's own name, so a download for
it fails with "not found" instead of fetching a browser that cannot run."""

from __future__ import annotations

import platform

# machine -> how each project names it in its download URLs
NAMES = {
    "x86_64": {"mozilla": "linux-x86_64", "tor": "linux-x86_64", "librewolf": "linux-x86_64", "zen": "linux-x86_64", "camoufox": "x86_64"},
    "aarch64": {"mozilla": "linux-aarch64", "tor": "linux-aarch64", "librewolf": "linux-arm64", "zen": "linux-aarch64", "camoufox": "arm64"},
}  # fmt: skip


def machine() -> str:
    m = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)


def name(project: str) -> str:
    """How `project` names this machine's architecture: "linux-aarch64" for
    Mozilla on ARM, and so on."""
    return NAMES.get(machine(), {}).get(project, f"linux-{machine()}")
