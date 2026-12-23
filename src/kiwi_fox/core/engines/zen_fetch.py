"""Fetch Zen Browser to a shared engine directory.

Zen's own Linux tarball (`zen.linux-x86_64.tar.xz`) from its releases on GitHub. The
project signs nothing, so what can be checked is the SHA-256 GitHub itself lists for
the file, as for Camoucat; a release without one is not installed.

Zen brings no policies.json. The one written here turns its own updates off (the
engine is read-only, and kiwi-fox updates it) and installs uBlock Origin, which Zen
offers on its welcome screen anyway. Not Firefox's policies: with those Zen saved no
tabs and no workspaces (measured with 1.27.1b).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .. import paths
from . import arch, place
from .firefox_fetch import FetchError, _download, _get, _safe_extract

REPO = "zen-browser/desktop"
RELEASES = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
RELEASE = f"https://api.github.com/repos/{REPO}/releases/tags/{{v}}"
TARBALL = f"zen.{arch.name('zen')}.tar.xz"
DOWNLOAD = f"https://github.com/{REPO}/releases/download/{{v}}/{TARBALL}"

BINARY = "zen"
PREFIX = "zen-"
_VERSION = re.compile(r"^\d+\.\d+(\.\d+)?b$")  # 1.27.1b; "twilight" is the nightly
_DIGEST = re.compile(r"^sha256:([0-9a-f]{64})$")

UBLOCK = "uBlock0@raymondhill.net"
POLICIES: dict[str, object] = {
    "policies": {
        "DisableAppUpdate": True,
        "ExtensionSettings": {
            UBLOCK: {
                # installed at the first start, through the profile's own exit; you
                # can turn it off
                "installation_mode": "normal_installed",
                "install_url": "https://addons.mozilla.org/firefox/downloads/latest/"
                f"{UBLOCK}/latest.xpi",
                "private_browsing": True,
            }
        },
    }
}


def target_dir(version: str) -> Path:
    return paths.engines_dir() / f"{PREFIX}{version}"


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", version))


def installed() -> list[str]:
    root = paths.engines_dir()
    if not root.exists():
        return []
    return sorted(
        (
            d.name.removeprefix(PREFIX)
            for d in root.iterdir()
            if d.name.startswith(PREFIX) and (d / BINARY).exists()
        ),
        key=_version_key,
    )


def latest_installed() -> str | None:
    have = installed()
    return have[-1] if have else None


def checksum(release: object) -> str | None:
    """The SHA-256 GitHub lists for a release's Linux tarball; None without one."""
    for asset in release.get("assets") or [] if isinstance(release, dict) else []:
        if asset.get("name") == TARBALL:
            m = _DIGEST.match(str(asset.get("digest") or ""))
            return m.group(1) if m else None
    return None


def versions(listing: object) -> list[str]:
    """The releases in GitHub's answer that can be installed here, newest first."""
    out = []
    for rel in listing if isinstance(listing, list) else []:
        tag = str(rel.get("tag_name") or "")
        if rel.get("draft") or rel.get("prerelease"):
            continue
        if _VERSION.match(tag) and checksum(rel):
            out.append(tag)
    return sorted(out, key=_version_key, reverse=True)


def releases() -> list[str]:
    return versions(json.loads(_get(RELEASES)))


def discover(version: str | None = None) -> str:
    if version:
        if not _VERSION.match(version):
            raise FetchError(f"{version!r} is not a Zen version (like 1.27.1b)")
        return version
    found = releases()
    if not found:
        raise FetchError("Zen's release list has no Linux download with a checksum")
    return found[0]


def _sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def fetch(version: str | None = None, *, force: bool = False, progress=None) -> Path:
    """Download, check and install Zen <version> (or the newest release)."""
    ver = discover(version)
    dest = target_dir(ver)
    if (dest / BINARY).exists() and not force:
        return dest
    want = checksum(json.loads(_get(RELEASE.format(v=ver))))
    if not want:
        # The project signs nothing; GitHub's own checksum is what there is.
        raise FetchError(f"GitHub gives no checksum for Zen {ver}, so it is not installed")
    tar_path = paths.cache_dir() / f"zen-{ver}.tar.xz"
    with place.staging(dest) as staging:
        if (dest / BINARY).exists() and not force:
            return dest  # another process installed it meanwhile
        if not tar_path.exists() or _sha256(tar_path) != want:
            _download(DOWNLOAD.format(v=ver), tar_path, progress)
            if (got := _sha256(tar_path)) != want:
                tar_path.unlink(missing_ok=True)
                raise FetchError(
                    f"Zen {ver} does not match the checksum GitHub gives for it "
                    f"(sha256 {got}, expected {want}); it was deleted"
                )
        _safe_extract(tar_path, staging)
        bundle = staging / "zen"
        if not (bundle / BINARY).exists():
            raise FetchError("tarball did not contain a zen binary")
        policies = bundle / "distribution" / "policies.json"
        policies.parent.mkdir(exist_ok=True)
        policies.write_text(json.dumps(POLICIES, indent=2) + "\n")
        (bundle / ".version").write_text(ver + "\n")
        place.activate(bundle, dest)
        place.drop(tar_path)
    return dest
