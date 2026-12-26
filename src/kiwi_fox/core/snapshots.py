"""Kiwi Fox profiles in the snapshot folder that kiwi-proxy keeps.

The folder, its encryption and the passphrase are kiwi-proxy's (``kiwi_proxy.
snapshots``); this module says what a profile's snapshot holds, when one is taken,
and how one is put back.

A profile's snapshot holds its whole folder — ``profile.json``, the fingerprint,
the browser data — except what the browser rebuilds or downloads again (caches,
safe-browsing lists, remote settings, crash reports, lock files) and the
downloads. ff1 on the developer's desktop: 243 MB on disk, 9 MB as a snapshot.

When: after the profile ran and stopped, after its settings changed while it is
stopped, and when asked. Never while its browser runs: a running Firefox has its
databases open.
"""

from __future__ import annotations

import contextlib
import fnmatch
import os
import shutil
import tarfile
from dataclasses import dataclass
from pathlib import Path

import kiwi_proxy

from .. import __version__
from . import launch, paths, store
from .models import Profile

# The snapshot library, its screens' "Snapshot everything now" row and the cancel
# answer of the newer-copy question are kiwi-proxy 0.8.1's.
NEEDS_PROXY = (0, 8, 1)


def _version(text: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in text.split(".")[:3])
    except ValueError:
        return (0,)


try:
    from kiwi_proxy import snapshots as snap
except ImportError:  # pragma: no cover - an older kiwi-proxy
    snap = None  # type: ignore[assignment]
if _version(getattr(kiwi_proxy, "__version__", "0")) < NEEDS_PROXY:
    snap = None  # type: ignore[assignment]

KIND = "profile"
NEEDS = "snapshots need kiwi-proxy 0.8.1 or later (kiwi update kiwi-proxy)"

# Top-level entries of the profile folder that stay on this device.
SKIP_TOP = ("downloads", "retired")
# The user's files among what stays out of snapshots: a restore keeps this device's.
# browser-data is the home folder inside the container, so its Downloads is ~/Downloads.
LOCAL = ("downloads", "browser-data/Downloads")
# Top-level entries of browser-data the browser rebuilds or fetches again, plus
# what only makes sense on the device it was written on.
SKIP_BROWSER = (
    "cache2",
    "startupCache",
    ".cache",
    "shader-cache",
    "safebrowsing",
    "remote-settings",
    "settings",
    "security_state",
    "suggest.sqlite*",
    "gmp-*",
    "thumbnails",
    "tmp",
    "minidumps",
    "crashes",
    "datareporting",
    "Downloads",
    "lock",
    ".parentlock",
    ".startup-incomplete",
    "Telemetry.ShutdownTime.txt",
)


def available() -> bool:
    return snap is not None


def _require() -> None:
    if snap is None:
        raise store.StoreError(NEEDS)


def skipped(relative: str) -> bool:
    """Whether a path inside the profile folder stays out of its snapshot."""
    parts = relative.split("/")
    if parts[0] in SKIP_TOP:
        return True
    if parts[0] == "browser-data" and len(parts) > 1:
        return any(fnmatch.fnmatch(parts[1], pattern) for pattern in SKIP_BROWSER)
    return False


def _fill(profile: Profile):
    folder = paths.profile_dir(profile.id)

    def keep(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
        relative = info.name.removeprefix("profile").lstrip("/")
        if relative and skipped(relative):
            return None
        if not (info.isfile() or info.isdir() or info.issym()):
            return None  # sockets, fifos: nothing a profile needs
        return info

    def fill(tar: tarfile.TarFile) -> None:
        tar.add(folder, arcname="profile", filter=keep)

    return fill


def engine_version(profile: Profile) -> str | None:
    """The engine version the profile runs: what a launch would start, so the
    preferences' default counts, and not only the newest one installed."""
    from . import engine_versions

    try:
        return engine_versions.version_of(profile)
    except store.StoreError:  # a Camoufox profile without its fingerprint
        return None


def _extra(profile: Profile) -> dict:
    ex = None
    if profile.exit:
        try:
            ex = store.exit_of(profile)
        except store.StoreError:
            ex = None
    return {
        "engine": profile.engine,
        "engine_version": engine_version(profile),
        "exit": profile.exit,
        "exit_name": ex.name if ex else None,
        "tags": list(profile.tags),
    }


# --------------------------------------------------------------------- take
def sent(meta) -> int:
    """What a snapshot added to the folder (its whole size before kiwi-proxy 0.35)."""
    return getattr(meta, "sent", meta.size)


def take(profile: Profile, *, aside: bool = False, supersede=None):
    """Snapshot a stopped profile now."""
    _require()
    if launch.running(profile):
        raise snap.SnapshotError(f"{profile.name} is running; stop it first")
    return snap.take(
        KIND,
        profile.id,
        profile.name,
        _fill(profile),
        extra=_extra(profile),
        aside=aside,
        supersede=supersede,
        app="kiwi-fox",
        version=__version__,
    )


def _settings():
    return snap.load_settings() if snap is not None else None


def after_stop(profile: Profile) -> str | None:
    """The profile's browser has stopped: say so in the folder, and snapshot the
    profile when it ran (or changed) since its last snapshot. A line to show when
    something did not work; never raises."""
    s = _settings()
    if s is None:
        return None
    with contextlib.suppress(snap.SnapshotError, OSError):
        snap.clear_in_use(KIND, profile.id)
    if not s.automatic or launch.running(profile):
        return None
    try:
        rel = snap.relation(KIND, profile.id, here=True)
        if rel.state in ("same", "folder_newer"):
            return None  # nothing new here
        take(profile)
    except snap.Locked:
        return f"{profile.name}: no snapshot taken, snapshots are locked on this device"
    except (snap.SnapshotError, OSError) as exc:
        return f"{profile.name}: no snapshot taken: {exc}"
    return None


def changed(profile: Profile) -> str | None:
    """The profile's settings changed: snapshot it now if it is stopped (the next
    stop does it otherwise)."""
    if _settings() is None:
        return None
    snap.mark_changed(KIND, profile.id)
    if launch.running(profile):
        return None
    return after_stop(profile)


def started(profile: Profile) -> None:
    """The browser is starting: this copy changes from now on, and the folder may
    say where it is in use. Best effort; a start never fails on snapshots."""
    if _settings() is None:
        return
    snap.mark_changed(KIND, profile.id)
    with contextlib.suppress(snap.SnapshotError, OSError):
        snap.mark_in_use(KIND, profile.id)


@dataclass
class StartCheck:
    """What the folder says before a profile starts."""

    relation: object | None = None  # kiwi_proxy.snapshots.Relation
    in_use: list = None  # [(device, since)]
    item: str = ""  # the profile's id

    @property
    def newer_elsewhere(self) -> bool:
        return bool(self.relation and self.relation.newer_elsewhere)

    @property
    def needs_asking(self) -> bool:
        return self.newer_elsewhere or bool(self.in_use)

    def in_use_text(self) -> str:
        """Where it is in use and for how long: "lime for 60 days (since …)"."""
        if hasattr(snap, "in_use_text"):
            return snap.in_use_text(self.in_use)
        return ", ".join(f"{d} since {snap.when_text(since)}" for d, since in self.in_use)

    @property
    def can_clear(self) -> bool:
        return bool(self.in_use) and hasattr(snap, "not_in_use")  # kiwi-proxy 0.34

    def not_in_use(self) -> None:
        """The user says so: the marks go, for every device. Best effort; a mark that
        stays asks again at the next start."""
        with contextlib.suppress(snap.SnapshotError, OSError):
            snap.not_in_use(KIND, self.item, self.in_use)


def before_start(profile: Profile) -> StartCheck:
    """Look before starting: a newer copy in the folder, or the profile in use on
    another device. Nothing when snapshots are off, locked or not set up."""
    s = _settings()
    if s is None:
        return StartCheck(None, [])
    try:
        rel = snap.relation(KIND, profile.id, here=True)
        in_use = snap.in_use_elsewhere(KIND, profile.id)
    except (snap.SnapshotError, OSError):
        return StartCheck(None, [])
    return StartCheck(rel if s.ask_older else None, in_use, profile.id)


def keep_mine(profile: Profile, check: StartCheck):
    """ "Keep this device's": snapshot this copy over the other device's lines."""
    rel = check.relation
    return take(profile, supersede=getattr(rel, "heads", None))


# ------------------------------------------------------------------- restore
class RestoreError(store.StoreError):
    pass


def missing_exit(meta) -> str | None:
    """The exit a snapshot's profile uses, when this device does not have it."""
    from kiwi_proxy import exits

    exit_id = meta.extra.get("exit")
    if exit_id and not exits.exists(exit_id):
        return meta.extra.get("exit_name") or exit_id[:8]
    return None


def _exchange(incoming: Path, target: Path) -> None:
    """Put `incoming` in the place of the profile folder `target`, which keeps its
    LOCAL files. A step that fails undoes the ones before it. The local files move
    last, from the old folder straight to the new one: they are in no snapshot, so
    they must never be in the staging folder, which is deleted whatever happens.
    The old folder is deleted only once everything is in place."""
    old = target.with_name(f".{target.name}.old-{os.urandom(4).hex()}")
    done: list[tuple[Path, Path]] = []

    def move(src: Path, dst: Path) -> None:
        os.rename(src, dst)
        done.append((src, dst))

    try:
        if target.exists():
            move(target, old)
        move(incoming, target)
        for relative in LOCAL:
            if (old / relative).is_dir():
                (target / relative).parent.mkdir(parents=True, exist_ok=True)
                move(old / relative, target / relative)
        (target / "downloads").mkdir(exist_ok=True)
    except BaseException as exc:
        try:
            for src, dst in reversed(done):
                os.rename(dst, src)
        except OSError as again:
            raise RestoreError(
                f"the restore failed ({exc}) and could not be undone ({again}); "
                f"nothing was deleted: the profile's files are in {old} and {target}"
            ) from exc
        raise
    shutil.rmtree(old, ignore_errors=True)


def restore(profile_id: str, sid: str) -> Profile:
    """Put snapshot `sid` of a profile in place. Refused while the profile runs,
    and when its exit is not on this device (Kiwi Proxy restores exits, Kiwi Fox
    does not). This device's copy, when it has changes no snapshot holds, is kept
    as a snapshot first. The downloads stay as they are."""
    _require()
    metas = snap.history(KIND, profile_id)
    meta = (
        snap.find(metas, sid)  # kiwi-proxy 0.35: refuses a short id that several have
        if hasattr(snap, "find")
        else next((m for m in metas if m.id == sid or m.id.startswith(sid)), None)
    )
    if meta is None:
        raise RestoreError(f"no snapshot {sid} of this profile in the folder")
    if name := missing_exit(meta):
        raise RestoreError(
            f"{meta.name} goes out through the exit {name}, which is not on this device: "
            f"restore {name} in Kiwi Proxy first"
        )
    target = paths.profile_dir(profile_id)
    here = (target / "profile.json").is_file()
    if not here:
        # Its container and app-grid entry are named by the start of its id.
        for other in paths.profiles_dir().glob(f"{profile_id[:8]}*"):
            if other.name != profile_id:
                raise RestoreError("another profile here has nearly the same id; not restored")
    if here:
        current = store.load(profile_id)
        if launch.running(current):
            raise RestoreError(f"{current.name} is open; close its browser first")
        if launch.container_running(current):
            # its container mounts the folder a restore replaces: it would go on
            # seeing the old one
            launch.stop(current)

    def apply(staging: Path, _meta) -> None:
        incoming = staging / "profile"
        try:
            store.check_staged(incoming, profile_id)
        except store.StoreError as exc:
            raise RestoreError(f"{exc}. Nothing was changed") from None
        _exchange(incoming, target)

    keep = (lambda: take(store.load(profile_id), aside=True)) if here else None
    paths.profiles_dir().mkdir(parents=True, exist_ok=True)
    snap.restore(
        KIND,
        profile_id,
        meta.id,
        apply,
        here=here,
        keep_current=keep,
        staging_root=paths.data_dir(),
    )
    profile = store.load(profile_id)
    store.save(profile)  # its app-grid entry follows it
    return profile


def missing_engine(profile: Profile) -> tuple[str, str] | None:
    """(engine, version) the profile needs and this device lacks."""
    from . import engine_versions
    from .engines import installed_versions

    version = engine_version(profile)
    if profile.engine == "camoufox":
        if version and version not in installed_versions("camoufox"):
            return "camoufox", version
        return None
    have = installed_versions(profile.engine)
    if profile.engine_version and profile.engine_version not in have:
        return profile.engine, profile.engine_version
    if not have:
        return profile.engine, profile.engine_version or "newest"
    if not profile.engine_version and version and engine_versions.downgrading(profile, version):
        # It ran on a newer one elsewhere, and would start on an older one here.
        return profile.engine, "newest"
    return None


def fetch_hint(engine: str, version: str) -> str:
    """The command that installs it."""
    if engine == "camoufox":
        return f"kiwi-fox engine fetch {version}"
    if version == "newest":
        return f"kiwi-fox engine fetch --engine {engine}"
    return f"kiwi-fox engine fetch {version} --engine {engine}"


def fetch_engine(engine: str, version: str, progress=None) -> None:
    """Download and verify an engine version (the same as `kiwi-fox engine
    fetch`)."""
    from . import engine_versions

    engine_versions.install(engine, None if version == "newest" else version, progress=progress)


# ------------------------------------------------------------------- listing
def away() -> list[tuple[str, str, list]]:
    """Profiles in the folder that are not on this device: (id, name, snapshots
    newest first)."""
    if _settings() is None:
        return []
    here = {p.id for p in store.list_profiles()}
    out = []
    for (kind, item), metas in snap.catalog((KIND,)).items():
        if kind == KIND and item not in here:
            out.append((item, metas[0].name, metas))
    return sorted(out, key=lambda a: a[1])


def find_in_folder(ref: str) -> tuple[str, str]:
    """A profile in the folder by name or id prefix: (id, name)."""
    _require()
    metas = [m for m in snap.folder().metas() if m.kind == KIND]
    named = [m for m in metas if m.name == ref] or [m for m in metas if m.item.startswith(ref)]
    items = {m.item for m in named}
    if not items:
        raise RestoreError(f"no profile {ref!r} in the snapshot folder")
    if len(items) > 1:
        raise RestoreError(
            f"{ref!r} names {len(items)} different profiles in the folder; use its id"
        )
    return named[0].item, named[0].name
