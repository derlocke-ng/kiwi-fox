"""Profiles that do not read as the current schema are shown, never skipped.

Six synthetic records like the review found on a real machine: two current
profiles, and four from before 0.4 with their endpoint on the profile and
webgl "on", a value no kiwi-fox release knows. What "on" meant is not known,
so the owner chooses; nothing is guessed, nothing is dropped, and the original
is kept before anything is written."""

from __future__ import annotations

import json
import stat

import pytest
from kiwi_proxy import exits
from kiwi_proxy import secrets as proxy_secrets

from kiwi_fox import cli
from kiwi_fox.core import paths, store
from kiwi_fox.core.models import Endpoint

LEGACY = [  # id, name, with a password in kiwi-fox's keyring
    ("11111111-0000-4000-8000-000000000001", "shop", True),
    ("22222222-0000-4000-8000-000000000002", "desk", False),
    ("33333333-0000-4000-8000-000000000003", "work", False),  # an exit "work" exists already
    ("44444444-0000-4000-8000-000000000004", "bank", False),  # 0.3 registered its exit
]
MARK = "synthetic-content-marker-9"


def _legacy(pid, name, password):
    raw = {
        "id": pid,
        "name": name,
        "created": "2026-10-04T18:42:42Z",
        "engine": "firefox",
        "engine_version": "159.0",
        "webgl": "on",
        "notes": MARK,
        "endpoint": {"host": "10.64.0.1", "port": 1080,
                     "username": "u" if password else None, "has_password": password},
        "dns": {"mode": "resolver", "upstream": "google", "blocklists": ["oisd-big"]},
    }  # fmt: skip
    pdir = paths.profile_dir(pid)
    pdir.mkdir(parents=True)
    (pdir / "profile.json").write_text(json.dumps(raw))
    return raw


@pytest.fixture
def six(monkeypatch):
    work = exits.create("work", Endpoint(host="10.64.0.9", port=1080))
    exits.create(
        "bank", Endpoint(host="10.64.0.1", port=1080), exit_id=LEGACY[3][0], owner="kiwi-fox"
    )
    current = [
        store.create("plain", work.id, None, engine="firefox", engine_version="159.0"),
        store.create("bare", None, None, engine="firefox", engine_version="159.0"),
    ]
    for pid, name, pw in LEGACY:
        _legacy(pid, name, pw)
    keyring = {LEGACY[0][0]: "s3cret-pw"}
    monkeypatch.setattr("kiwi_fox.core.secrets.lookup", lambda i: keyring.get(i))
    return current


def test_six_records_show_six_entries(six, capsys):
    assert sorted(p.name for p in store.list_profiles()) == ["bare", "plain"]
    found = store.problems()
    assert sorted(x.name for x in found) == ["bank", "desk", "shop", "work"]
    for x in found:
        assert x.choice == ("webgl", ("host", "preset", "custom", "off", "raw"), "on")
    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    rows = [line for line in out.splitlines()[1:] if line.strip()]
    assert len(rows) == 6, out
    assert sum("needs review" in r for r in rows) == 4
    assert "kiwi-fox review" in out and MARK not in out


def test_nothing_is_written_until_the_owner_chooses(six):
    store.problems()
    store.list_profiles()
    for pid, *_ in LEGACY:
        raw = json.loads((paths.profile_dir(pid) / "profile.json").read_text())
        assert raw["webgl"] == "on" and "endpoint" in raw
    assert not exits.exists(LEGACY[1][0]), "no exit made for a record that is not read yet"


def test_choosing_a_setting_keeps_a_private_copy_and_migrates(six):
    pid, name, _ = LEGACY[1]
    before = (paths.profile_dir(pid) / "profile.json").read_text()
    p = store.choose(pid, "webgl", "preset")
    backup = paths.profile_dir(pid) / store.BACKUP
    assert backup.read_text() == before
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert (p.name, p.webgl, p.exit, p.endpoint) == (name, "preset", pid, None)
    assert exits.load(pid).endpoint.host == "10.64.0.1", "its proxy kept, never no-proxy"
    assert exits.load(pid).dns.blocklists == ["oisd-big"]
    assert name in [q.name for q in store.list_profiles()]
    assert pid not in [x.id for x in store.problems()]


def test_a_password_moves_and_a_second_pass_makes_no_more_exits(six):
    for pid, *_ in LEGACY:
        store.choose(pid, "webgl", "preset")
    assert proxy_secrets.lookup(LEGACY[0][0], kind="endpoint") == "s3cret-pw"
    assert exits.load(LEGACY[2][0]).name == f"work-{LEGACY[2][0][:8]}", "a name clash is suffixed"
    count = len(exits.list_exits())
    assert len(store.list_profiles()) == 6
    assert len(store.list_profiles()) == 6 and len(exits.list_exits()) == count


def test_a_keyring_that_fails_is_retried_not_skipped(six, monkeypatch):
    pid = LEGACY[0][0]

    def broken(*_a, **_k):
        raise OSError("the keyring is locked")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(proxy_secrets, "store", broken)
        with pytest.raises(store.StoreError, match="keyring"):
            store.choose(pid, "webgl", "preset")
        found = {x.id: x for x in store.problems()}
        assert "keyring" in found[pid].reason, "listed, with why"
        raw = json.loads((paths.profile_dir(pid) / "profile.json").read_text())
        assert "endpoint" in raw, "not saved as migrated without its password"
    assert store.load(pid).exit == pid
    assert proxy_secrets.lookup(pid, kind="endpoint") == "s3cret-pw"


def test_an_interrupted_write_leaves_the_record_as_it_was(six, monkeypatch):
    pid = LEGACY[1][0]
    path = paths.profile_dir(pid) / "profile.json"
    before = path.read_text()

    def crash(*_a, **_k):
        raise OSError("disk full")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(store, "_write_json", crash)
        with pytest.raises(OSError):
            store.choose(pid, "webgl", "preset")
    assert path.read_text() == before
    assert pid in [x.id for x in store.problems()]
    assert store.choose(pid, "webgl", "preset").webgl == "preset"


def test_a_value_that_is_not_a_choice_is_refused(six):
    with pytest.raises(store.StoreError, match="one of"):
        store.choose(LEGACY[1][0], "webgl", "on")
    with pytest.raises(store.StoreError, match="nothing to choose"):
        store.choose(LEGACY[1][0], "notes", "x")


def test_other_damage_is_counted_by_field_without_contents(six, capsys):
    pid = "55555555-0000-4000-8000-000000000005"
    pdir = paths.profile_dir(pid)
    pdir.mkdir(parents=True)
    (pdir / "profile.json").write_text(
        json.dumps({"id": pid, "name": MARK, "created": "not a date"})
    )
    found = {x.id: x for x in store.problems()}
    assert found[pid].choice is None and "created" in found[pid].fields
    assert found[pid].name == pid[:8], "a name that does not read is not shown either"
    cli.main(["list"])
    out = capsys.readouterr().out
    assert MARK not in out and "can't be read" in out and "created" in out


def test_the_review_command_lists_and_chooses(six, capsys):
    assert cli.main(["review"]) == 0
    out = capsys.readouterr().out
    assert out.count("webgl 'on'") == 4 and "host, preset, custom, off, raw" in out
    assert cli.main(["review", "desk", "--webgl", "preset"]) == 0
    assert "desk" in capsys.readouterr().out
    assert "desk" in [p.name for p in store.list_profiles()]
