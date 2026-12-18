"""D2: one podman query for every profile's state, and a failure that is not
read as "everything stopped"."""

from __future__ import annotations

import pytest
from kiwi_proxy import podman

from kiwi_fox.core import launch, paths, store


def _profiles(n):
    return [store.create(f"p{i}", None, None, engine="firefox") for i in range(n)]


def test_states_ask_podman_once(monkeypatch):
    ps = _profiles(30)
    calls = []

    def names(prefix):
        calls.append(prefix)
        return {paths.browser_name(ps[0].id), paths.browser_name(ps[1].id)}

    monkeypatch.setattr(podman, "running_names", names, raising=False)
    monkeypatch.setattr(podman, "is_running", lambda n: pytest.fail("asked per profile"))
    (launch.runtime_dir(ps[1].id) / "control").mkdir(parents=True, exist_ok=True)
    (launch.runtime_dir(ps[1].id) / "control" / "browser").write_text("closed 0\n")
    got = launch.states(ps)
    assert calls == ["kf-br-"]
    assert got[ps[0].id] == (True, True), "an older launcher that says nothing: open"
    assert got[ps[1].id] == (True, False), "container kept, browser closed"
    assert all(got[p.id] == (False, False) for p in ps[2:])


def test_a_failed_query_raises_instead_of_reading_as_stopped(monkeypatch):
    ps = _profiles(2)

    def broken(prefix):
        raise podman.PodmanError("podman ps failed (fake)")

    monkeypatch.setattr(podman, "running_names", broken, raising=False)
    with pytest.raises(podman.PodmanError):
        launch.states(ps)


def test_an_older_kiwi_proxy_is_asked_per_profile(monkeypatch):
    ps = _profiles(2)
    monkeypatch.delattr(podman, "running_names", raising=False)
    monkeypatch.setattr(podman, "is_running", lambda n: n == paths.browser_name(ps[0].id))
    got = launch.states(ps)
    assert got[ps[0].id][0] and not got[ps[1].id][0]
