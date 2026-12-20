"""Load and save profiles. One directory per profile, JSON on disk.

A profile's traffic leaves through a kiwi-proxy exit — a proxy the user defined
there (`kiwi-proxy add`, the Kiwi-Proxy app, or kiwi-fox's own shortcut), shared
with whatever else is on it — or through no proxy at all. The profile keeps only
the exit's id; everything about the exit (endpoint, credentials, DNS, blocklists)
is kiwi-proxy's.

Until 0.3 a profile carried its endpoint itself and owned one exit under its own
id. `load` migrates such a profile the first time it is seen: the exit it owned
becomes the proxy it references, so gateway names and Tor tokens stay what they
were, and its password moves from kiwi-fox's keyring into kiwi-proxy's store.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import typing
import uuid
from dataclasses import dataclass
from pathlib import Path

from kiwi_proxy import exits
from kiwi_proxy import secrets as proxy_secrets
from kiwi_proxy.models import Exit

from . import desktop, paths, secrets
from .models import DnsConfig, EngineName, Fingerprint, Profile

OWNER = "kiwi-fox"
# Tor Browser exits only through the tor module: its per-site circuits are the
# SOCKS credentials the forwarder passes through, and .onion resolves only at a
# Tor exit.
TOR_MODULE = "tor"


class StoreError(RuntimeError):
    pass


def _write_json(path: Path, payload: str) -> None:
    paths.write_private(path, payload)


# --------------------------------------------------------------------- exits
def exit_of(profile: Profile) -> Exit | None:
    """The kiwi-proxy exit the profile uses, or None for no proxy."""
    if not profile.exit:
        return None
    try:
        return exits.load(profile.exit)
    except exits.ExitError as exc:
        raise StoreError(
            f"{profile.name}: its exit ({profile.exit[:8]}) is gone from kiwi-proxy; give it "
            f"another with `kiwi-fox set {profile.name} --exit NAME`, or --no-proxy"
        ) from exc


def seen_exit(profile: Profile):
    """What the world last saw through this profile's proxy. The exit is
    kiwi-proxy's and so is measuring it: its record (`kiwi-proxy check`, `up`, a
    launch, another profile on the same proxy) is what is shown. A profile with no
    proxy has only what its own launches measured of this machine's connection."""
    try:
        ex = exit_of(profile)
    except StoreError:
        return profile.last_exit
    if ex is None:
        return profile.last_exit
    return ex.last_exit or profile.last_exit


def exit_label(ex: Exit | None) -> str:
    """Where a profile exits, the way a person reads it: the proxy's name, or none."""
    return ex.name if ex else "no proxy"


def describe_exit(ex: Exit | None) -> str:
    """The proxy and what is behind it: "kiwi-master-tor · 10.8.0.1:9050 · dns remote"."""
    if ex is None:
        return "no proxy — this machine's own connection"
    from . import modules

    names = "names at the exit" if ex.dns.mode == "remote" else f"names via {dns_services(ex)}"
    bits = [ex.name, modules.exit_label(ex.endpoint), names]
    bits.append(f"lists {','.join(ex.dns.blocklists)}" if ex.dns.blocklists else "no ad-blocking")
    return " · ".join(bits)


def check_tor_exit(ex: Exit | None) -> None:
    """A browser rule, beside kiwi-proxy's own: Tor Browser needs an exit on the tor
    module that passes its per-site SOCKS credentials through."""
    if ex is None or ex.endpoint.module != TOR_MODULE:
        raise StoreError(
            "a Tor Browser profile exits only through the tor module: use an exit on it "
            "(`kiwi-proxy add NAME --module tor --country de` makes one)"
        )
    if ex.socks_auth != "passthrough":
        raise StoreError(
            f"exit {ex.name!r} does not pass SOCKS auth through, which Tor Browser's per-site "
            f"circuits need: kiwi-proxy set {ex.name} --socks-auth passthrough"
        )


def normalize_tags(values: list[str]) -> list[str]:
    """Tags as typed — comma-separated or one per value, a leading # allowed —
    trimmed, empty ones dropped, duplicates (case-insensitively) dropped, the
    first spelling kept."""
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        for raw in value.split(","):
            tag = " ".join(raw.split()).lstrip("#").strip()
            if tag and tag.lower() not in seen:
                seen.add(tag.lower())
                out.append(tag)
    return out


def grouped_by_tag(profiles: list[Profile]) -> list[tuple[str, list[Profile]]]:
    """Profiles by their first tag, tags in alphabetical order, the untagged last;
    one "Profiles" group while nothing is tagged."""
    tagged: dict[str, list[Profile]] = {}
    untagged = []
    for p in profiles:
        (tagged.setdefault(p.tags[0], []) if p.tags else untagged).append(p)
    if not tagged:
        return [("Profiles", list(profiles))]
    out = sorted(tagged.items(), key=lambda kv: kv[0].lower())
    if untagged:
        out.append(("Untagged", untagged))
    return out


def profiles_on(exit_id: str) -> list[Profile]:
    return [p for p in list_profiles() if p.exit == exit_id]


def _drop_exit_if_unused(exit_id: str, *, leaving: str) -> bool:
    """An exit kiwi-fox registered itself (0.3 made one per profile, owner
    kiwi-fox) goes with its last profile; the user's own, made in kiwi-proxy,
    stay. kiwi-fox makes no exits any more."""
    try:
        ex = exits.load(exit_id)
    except exits.ExitError:
        return False
    if ex.owner != OWNER or any(p.id != leaving for p in profiles_on(exit_id)):
        return False
    exits.delete(exit_id)
    return True


# ------------------------------------------------------------------ profiles
def create(
    name: str,
    exit_id: str | None,
    fingerprint: Fingerprint | None = None,
    *,
    engine: EngineName = "camoufox",
    engine_version: str | None = None,
    notes: str = "",
) -> Profile:
    if find_by_name(name):
        raise StoreError(f"a profile named {name!r} already exists")
    ex = None
    if exit_id:
        try:
            ex = exits.load(exit_id)
        except exits.ExitError as exc:
            raise StoreError(f"kiwi-proxy has no exit {exit_id!r}") from exc
    # The engine/fingerprint contract, checked before anything is written: a
    # camoufox profile carries a fingerprint, the non-spoofing engines carry none.
    if engine == "camoufox":
        if fingerprint is None:
            raise StoreError("a camoufox profile needs a fingerprint")
    elif fingerprint is not None:
        raise StoreError(f"a {engine} profile has no fingerprint")
    if engine == "torbrowser":
        check_tor_exit(ex)
    profile = Profile(
        id=str(uuid.uuid4()),
        name=name,
        created=dt.datetime.now(dt.UTC),
        engine=engine,
        engine_version=engine_version,
        exit=ex.id if ex else None,
        notes=notes,
    )
    from .icons import next_color

    profile.color = next_color(p.color for p in list_profiles())
    pdir = paths.profile_dir(profile.id)
    pdir.mkdir(parents=True, exist_ok=True, mode=0o700)
    for sub in ("browser-data", "downloads"):
        (pdir / sub).mkdir(parents=True, exist_ok=True, mode=0o700)
    # The fingerprint first: list_profiles keys on profile.json, so a crash
    # between the two writes leaves a camoufox profile invisible rather than one
    # that loads but has no fingerprint.
    if fingerprint is not None:
        save_fingerprint(profile.id, fingerprint)
    save(profile)
    return profile


def entry_description(profile: Profile) -> str:
    """The browser and the proxy, for the profile's desktop entry."""
    from .engines import TITLES

    try:
        where = exit_label(exit_of(profile))
    except StoreError:
        where = "proxy missing"
    return f"{TITLES[profile.engine]} · {where}"


def save(profile: Profile) -> None:
    data = profile.model_dump(mode="json")
    for optional in ("icon", "color"):
        if not data.get(optional):
            data.pop(optional, None)  # so an older Kiwi Fox still reads the profile
    if not data.get("host_network"):
        data.pop("host_network", None)  # the default; older versions do not know it
    if data.get("sound", True):
        data.pop("sound", None)  # the default; likewise
    _write_json(paths.profile_dir(profile.id) / "profile.json", json.dumps(data, indent=2))
    # The app-grid entry follows the profile: written while it wants one (a rename
    # rewrites it), removed as soon as it does not.
    desktop.sync_entry(profile, entry_description(profile))


def save_fingerprint(profile_id: str, fp: Fingerprint) -> None:
    _write_json(paths.profile_dir(profile_id) / "fingerprint.json", fp.model_dump_json(indent=2))


# The record as it was before kiwi-fox first rewrote it (a migration, or the
# owner's choice for a value it does not know), kept beside it, 0600.
BACKUP = "profile.json.orig"


class KeyringPending(StoreError):
    """A pre-0.4 profile's password could not move to kiwi-proxy's store: the
    profile stays as it is, and the move is tried again at the next load."""


@dataclass(frozen=True)
class Problem:
    """A profile.json that does not read as the current schema. `choice` is
    (field, the values it may have, the value found) when the owner can fix it by
    choosing; `fields` names what is wrong, never what the record holds."""

    id: str
    name: str
    fields: tuple[str, ...]
    reason: str
    choice: tuple[str, tuple[str, ...], str] | None = None


def _choices(field: str) -> tuple[str, ...]:
    info = Profile.model_fields.get(field)
    if info is None or typing.get_origin(info.annotation) is not typing.Literal:
        return ()
    return tuple(str(v) for v in typing.get_args(info.annotation))


def load(profile_id: str) -> Profile:
    path = paths.profile_dir(profile_id) / "profile.json"
    if not path.exists():
        raise StoreError(f"no such profile {profile_id!r}")
    return _migrate(Profile.model_validate_json(path.read_text()))


def _backup(profile_id: str) -> None:
    """Keep the record as it is now, once: the first rewrite's starting point."""
    pdir = paths.profile_dir(profile_id)
    backup = pdir / BACKUP
    if backup.exists():
        return
    paths.write_private(backup, (pdir / "profile.json").read_text())


def problems() -> list[Problem]:
    """Every profile.json that does not load, with why: nothing is skipped
    silently, and nothing is written."""
    from pydantic import ValidationError

    root = paths.profiles_dir()
    if not root.exists():
        return []
    out = []
    for d in sorted(root.iterdir()):
        path = d / "profile.json"
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_text())
            if not isinstance(raw, dict):
                raise ValueError("not an object")
        except (OSError, ValueError):
            out.append(Problem(d.name, d.name[:8], ("profile.json",), "not readable JSON"))
            continue
        name = raw.get("name") if isinstance(raw.get("name"), str) else None
        try:
            Profile.model_validate(raw)
        except ValidationError as exc:
            fields = tuple(dict.fromkeys(".".join(map(str, e["loc"])) for e in exc.errors()))
            if "name" in fields:
                name = None
            choice = None
            if len(fields) == 1 and (allowed := _choices(fields[0])):
                found = raw.get(fields[0])
                choice = (fields[0], allowed, str(found))
            reason = (
                f"{choice[0]} {choice[2]!r} is not a setting kiwi-fox knows"
                if choice
                else "fields that do not read: " + ", ".join(fields)
            )
            # Only a record waiting for a choice is named: of one damaged
            # otherwise, nothing it holds is shown, its id is.
            shown = name if (choice and name) else d.name[:8]
            out.append(Problem(d.name, shown, fields, reason, choice))
            continue
        try:
            load(d.name)
        except Exception as exc:  # noqa: BLE001 - said, by its kind, never its contents
            why = str(exc) if isinstance(exc, StoreError) else type(exc).__name__
            out.append(Problem(d.name, name or d.name[:8], (), why))
    return out


def choose(profile_id: str, field: str, value: str) -> Profile:
    """The owner's choice for a value kiwi-fox does not know (webgl "on"): the
    record is kept as it was (BACKUP), then written with the choice, then loaded
    as any profile is (a pre-0.4 one moves its proxy to kiwi-proxy)."""
    allowed = _choices(field)
    if not allowed:
        raise StoreError(f"{field}: nothing to choose there")
    if value not in allowed:
        raise StoreError(f"{field} is one of: {', '.join(allowed)}")
    path = paths.profile_dir(profile_id) / "profile.json"
    if not path.exists():
        raise StoreError(f"no such profile {profile_id!r}")
    raw = json.loads(path.read_text())
    raw[field] = value
    from pydantic import ValidationError

    try:
        profile = Profile.model_validate(raw)
    except ValidationError as exc:
        left = ", ".join(dict.fromkeys(".".join(map(str, e["loc"])) for e in exc.errors()))
        raise StoreError(f"still does not read: {left}") from None
    del profile  # validated; what is written is the record itself with the one change
    _backup(profile_id)
    # The record as it was plus the choice, not a dump of the model: a pre-0.4
    # profile's endpoint is not written back by the model, and must not be lost
    # before it has moved to kiwi-proxy.
    _write_json(path, json.dumps(raw, indent=2))
    return load(profile_id)


def _migrate(profile: Profile) -> Profile:
    """A profile from before 0.4: endpoint and DNS on the profile, an exit under its
    own id (0.3 registered it at setup or at launch; one that never got it gets it
    now). That exit becomes the proxy the profile references, named as it is, so
    nothing in podman changes: the gateway is still kf-gw-<profile id[:12]> and the
    Tor token kf-<profile id[:16]>. The password moves from kiwi-fox's keyring into
    kiwi-proxy's store under the exit's id, where every exit's lives."""
    if profile.exit or profile.endpoint is None:
        return profile
    tor_browser = profile.engine == "torbrowser"
    if not exits.exists(profile.id):
        name = profile.name
        if exits.find_by_name(name) is not None:
            name = f"{profile.name}-{profile.id[:8]}"
        dns = profile.dns or DnsConfig()
        if tor_browser:
            dns = dns.model_copy(update={"mode": "remote"})
        exits.create(
            name,
            profile.endpoint,
            dns=dns,
            exit_id=profile.id,
            owner=OWNER,
            socks_auth="passthrough" if tor_browser else None,
        )
    try:
        password = secrets.lookup(profile.id)
        if password and not proxy_secrets.lookup(profile.id, kind="endpoint"):
            proxy_secrets.store(
                profile.id, password, kind="endpoint", label=f"kiwi-proxy {profile.name}"
            )
    except Exception as exc:  # noqa: BLE001 - which keyring error does not matter here
        # Not saved as moved: the next load tries again (the exit, made above,
        # is found then and not made twice).
        raise KeyringPending(
            f"{profile.name}: its password could not move to kiwi-proxy's keyring "
            f"({type(exc).__name__}); tried again at the next start"
        ) from None
    _backup(profile.id)
    profile.exit = profile.id
    profile.endpoint = None
    profile.dns = None
    (paths.profile_dir(profile.id) / "dns.json").unlink(missing_ok=True)
    save(profile)
    return profile


def check_staged(folder: Path, profile_id: str) -> Profile:
    """The profile in `folder` (an unpacked snapshot), when it can take the place of
    profile `profile_id`; StoreError otherwise. Nothing is written or moved: what this
    Kiwi Fox cannot read, or what is another profile than it says, stays outside."""
    from pydantic import ValidationError

    if folder.is_symlink() or not (folder / "profile.json").is_file():
        raise StoreError("the snapshot holds no profile")
    if any(p.is_symlink() for p in folder.iterdir()):
        raise StoreError("the snapshot holds links where a profile has files; not restored")
    try:
        profile = Profile.model_validate_json((folder / "profile.json").read_text())
        if profile.engine == "camoufox":
            Fingerprint.model_validate_json((folder / "fingerprint.json").read_text())
    except ValidationError as exc:
        unknown = [
            ".".join(map(str, e["loc"])) for e in exc.errors() if e["type"] == "extra_forbidden"
        ]
        if unknown:
            raise StoreError(
                "the snapshot was made by a newer Kiwi Fox (it has "
                f"{', '.join(unknown)}): update Kiwi Fox on this device, then restore it"
            ) from None
        fields = ", ".join(dict.fromkeys(".".join(map(str, e["loc"])) for e in exc.errors()))
        raise StoreError(f"the snapshot's profile does not read here: {fields}") from None
    except (OSError, ValueError) as exc:
        raise StoreError(f"the snapshot's profile does not read: {type(exc).__name__}") from None
    if profile.id != profile_id:
        raise StoreError("the snapshot holds a different profile than it says")
    return profile


def load_fingerprint(profile_id: str) -> Fingerprint:
    path = paths.profile_dir(profile_id) / "fingerprint.json"
    if not path.exists():
        raise StoreError(f"profile {profile_id!r} has no fingerprint")
    return Fingerprint.model_validate_json(path.read_text())


def fingerprint_of(profile: Profile) -> Fingerprint | None:
    """The profile's fingerprint, or None for a non-spoofing engine.

    A camoufox profile with its fingerprint.json missing still raises (via
    load_fingerprint): that is a broken profile, not a fingerprint-less one.
    """
    if profile.engine != "camoufox":
        return None
    return load_fingerprint(profile.id)


def list_profiles() -> list[Profile]:
    root = paths.profiles_dir()
    if not root.exists():
        return []
    out = []
    for d in sorted(root.iterdir()):
        if (d / "profile.json").exists():
            try:
                out.append(load(d.name))
            except Exception:  # noqa: BLE001 - a broken profile must not hide the others
                continue
    return sorted(out, key=lambda p: p.name)


def find_by_name(name: str) -> Profile | None:
    return next((p for p in list_profiles() if p.name == name), None)


def resolve_ref(ref: str) -> Profile:
    """Accept a name or an id prefix, the way git accepts a short sha."""
    if found := find_by_name(ref):
        return found
    matches = [p for p in list_profiles() if p.id.startswith(ref)]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise StoreError(f"no profile matches {ref!r}")
    raise StoreError(f"{ref!r} is ambiguous: {[p.name for p in matches]}")


def downloads(profile_id: str) -> int:
    """How many files the user saved with this profile: in its downloads folder, and
    in ~/Downloads inside the browser. Deleting the profile deletes them."""
    pdir = paths.profile_dir(profile_id)
    return sum(
        len(files)
        for folder in (pdir / "downloads", pdir / "browser-data" / "Downloads")
        for _root, _dirs, files in os.walk(folder)
    )


def delete(profile_id: str, *, purge: bool = False) -> None:
    """The profile goes; an exit kiwi-fox 0.3 registered for it goes with its last
    profile, one the user made in kiwi-proxy stays."""
    import shutil

    exit_id = None
    with contextlib.suppress(Exception):  # a broken profile is still deletable
        exit_id = load(profile_id).exit
    secrets.clear(profile_id)  # a 0.3 keyring entry, if one is left
    desktop.remove_entry(profile_id)
    if exit_id:
        _drop_exit_if_unused(exit_id, leaving=profile_id)
    pdir = paths.profile_dir(profile_id)
    if purge:
        shutil.rmtree(pdir, ignore_errors=True)
    else:
        shutil.rmtree(pdir / "browser-data", ignore_errors=True)
        (pdir / "retired").write_text(dt.datetime.now(dt.UTC).isoformat())


def touch(profile: Profile) -> None:
    profile.last_used = dt.datetime.now(dt.UTC)
    save(profile)


def dns_services(ex) -> str:
    """The DNS services an exit's resolver asks: "quad9" or "the fastest of quad9,
    mullvad" (kiwi-proxy 0.14 asks several; an older one has one, `upstream`)."""
    names = list(getattr(ex.dns, "services", None) or [ex.dns.upstream])
    return names[0] if len(names) == 1 else "the fastest of " + ", ".join(names)
