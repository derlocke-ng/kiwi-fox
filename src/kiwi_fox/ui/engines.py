"""Engine versions in the window: the Engines page of Preferences, and one
profile's version (pin, follow, move)."""

from __future__ import annotations

import contextlib

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..core import engine_versions as ev  # noqa: E402
from ..core import settings  # noqa: E402
from ..core.engines import TITLES, installed_versions  # noqa: E402
from ..core.engines import fetch as camoufox_fetch  # noqa: E402
from . import worker  # noqa: E402
from .help import APP, explain  # noqa: E402

OLDER_SHOWN = 12


def _names(profiles, most: int = 3) -> str:
    names = [
        p.name + (" (pinned)" if p.engine != "camoufox" and p.engine_version else "")
        for p in profiles
    ]
    if len(names) <= most:
        return ", ".join(names)
    return f"{', '.join(names[:most])} and {len(names) - most} more"


def _alert(parent, heading: str, body: str) -> None:
    dialog = Adw.AlertDialog(heading=heading, body=body)
    dialog.add_response("close", "Close")
    dialog.present(parent)


# ------------------------------------------------------------------- page
def _not_reached(engine: str) -> str:
    """Said over a list that could not be refreshed, so an old one is not read as new."""
    last = ev.looked(engine)
    if not last.error:
        return ""
    if not last.at:
        return "Its publisher could not be reached: only what is installed is listed."
    when = GLib.DateTime.new_from_unix_local(int(last.at)).format("%-d %B %H:%M")
    return f"Its publisher could not be reached. This list is from {when}."


class EnginesPage(Adw.PreferencesPage):
    """Preferences → Engines, the one place for browser versions: per engine every
    version, installed or not, who uses it, Install and Remove; older releases behind
    an expander; what new or unpinned profiles use; and what a new release does."""

    def __init__(self, on_changed=None) -> None:
        super().__init__(title="Engines", icon_name="applications-internet-symbolic")
        self._on_changed = on_changed
        top = Adw.PreferencesGroup()
        self.mode_row = Adw.ComboRow(
            title="When a new version is out",
            model=Gtk.StringList.new(
                ["Tell me, and I install it", "Install it by itself", "Do nothing"]
            ),
        )
        explain(
            self.mode_row,
            "Kiwi Fox looks once a day. A new version never replaces an old one: a Camoucat "
            "profile stays on its version until you change it, and a pinned Firefox or Tor "
            "Browser profile stays on its pin. A version a profile uses cannot be removed. "
            "Every download is checked: against its publisher's signing key, or for Camoucat "
            "and Zen, which sign nothing, against the checksum GitHub gives.",
            app=APP,
        )
        modes = ["tell", "auto", "off"]
        self.mode_row.set_selected(modes.index(settings.load().engine_updates))
        self.mode_row.connect("notify::selected", self._on_mode, modes)
        top.add(self.mode_row)
        look_row = Adw.ActionRow(title="Look for new versions")
        self.look = Gtk.Button(label="Look now", valign=Gtk.Align.CENTER)
        self.look.connect("clicked", lambda *_: self._load(refresh=True))
        look_row.add_suffix(self.look)
        top.add(look_row)
        self.add(top)
        self.groups: dict[str, Adw.PreferencesGroup] = {}
        for engine in ev.ENGINES:
            group = Adw.PreferencesGroup(title=TITLES[engine])
            self.add(group)
            self.groups[engine] = group
        self._rows: list[tuple[Adw.PreferencesGroup, Gtk.Widget]] = []
        self._load()

    def _on_mode(self, row, _param, modes) -> None:
        s = settings.load()
        s.engine_updates = modes[row.get_selected()]
        settings.save(s)

    def _on_default(self, row, _param, engine: str, keys: list[str]) -> None:
        with contextlib.suppress(ev.VersionError):
            ev.set_default(engine, keys[row.get_selected()])

    # ------------------------------------------------------------- loading
    def _load(self, *, refresh: bool = False) -> None:
        self.look.set_sensitive(False)

        def work():
            out = {}
            for engine in ev.ENGINES:
                rels = ev.releases(engine, refresh=refresh)
                have = installed_versions(engine)
                wanted = ev.wanted(engine)
                listed = {r.version for r in rels}
                rels = sorted(
                    rels + [ev.Release(v) for v in wanted if v not in listed],
                    key=lambda r: ev.key(r.version),
                    reverse=True,
                )
                users = {v: ev.users(engine, v) for v in have} | wanted
                out[engine] = (rels, have, users, ev.newest(engine))
            return out

        def done(data) -> None:
            self.look.set_sensitive(True)
            self._show(data)

        def failed(exc: Exception) -> None:
            self.look.set_sensitive(True)
            _alert(self, "Could not list the versions", str(exc))

        worker.run(work, done, failed)

    def _show(self, data) -> None:
        for group, row in self._rows:
            group.remove(row)
        self._rows = []
        for engine, (rels, have, users, newest) in data.items():
            group = self.groups[engine]
            group.set_description(_not_reached(engine))

            def add(row, group=group):
                group.add(row)
                self._rows.append((group, row))

            default = ev.default_for(engine)
            current = [
                r for r in rels if r.version in have or r.version == newest or users.get(r.version)
            ]
            if not current and rels:
                current = [rels[0]]
            older = [r for r in rels if r not in current][:OLDER_SHOWN]
            for rel in current:
                add(self._row(engine, rel, have, users, newest, default))
            if len(have) > 1:
                add(self._default_row(engine, have, default))
            if older:
                expander = Adw.ExpanderRow(title="Older releases", use_markup=False)
                shown = [r.version for r in older]
                expander.set_subtitle(
                    ", ".join(shown[:2]) + (f" and {len(shown) - 2} more" if len(shown) > 2 else "")
                )
                for rel in older:
                    expander.add_row(self._row(engine, rel, have, users, newest, default))
                add(expander)
            if not rels:
                add(
                    Adw.ActionRow(title="No release list", subtitle="the publisher is out of reach")
                )

    def _default_row(self, engine: str, have: list[str], current: str) -> Adw.ComboRow:
        """Which of several installed versions a profile gets."""
        first = "Automatic" if engine == "camoufox" else "The newest installed"
        keys = ["", *reversed(have)]
        combo = Adw.ComboRow(
            title="New profiles use" if engine == "camoufox" else "Profiles without a pin use",
            model=Gtk.StringList.new([first, *keys[1:]]),
        )
        combo.set_selected(keys.index(current) if current in keys else 0)
        combo.connect("notify::selected", self._on_default, engine, keys)
        if engine == "camoufox":
            explain(
                combo,
                "A Camoucat profile stays on the version its fingerprint was made for "
                "until you change it (Edit, Browser).",
                app=APP,
            )
        elif engine == "torbrowser":
            explain(
                combo,
                "Old Tor Browser versions stand out among Tor users and miss security "
                "fixes: let profiles follow the newest unless you must stay.",
                app=APP,
            )
        return combo

    def _row(self, engine, rel, have, users, newest, default) -> Adw.ActionRow:
        v = rel.version
        installed = v in have
        bits = ["installed" if installed else "not installed"]
        if v == newest:
            bits.insert(0, "newest release")
        if rel.beta:
            bits.append("beta")
        if installed and engine not in ("camoufox", "zen"):  # those two sign nothing
            bits.append("signature verified")
        if engine == "camoufox" and installed and (default or camoufox_fetch.preferred()) == v:
            bits.append("new profiles use it")
        elif engine != "camoufox" and default == v:
            bits.append("profiles without a pin use it")
        if users.get(v):
            bits.append(("" if installed else "needed by ") + _names(users[v]))
        row = Adw.ActionRow(title=v, use_markup=False)
        row.set_subtitle(" · ".join(bits))
        row.set_subtitle_lines(0)
        if (
            engine == "camoufox"
            and installed
            and camoufox_fetch.search_is_disabled(camoufox_fetch.target_dir(v))
        ):
            repair = Gtk.Button(label="Repair search", valign=Gtk.Align.CENTER)
            repair.set_tooltip_text(
                "This build's address bar cannot search; fix it (keeps a backup)"
            )
            repair.connect("clicked", self._on_repair, v, row)
            row.add_suffix(repair)
        button = Gtk.Button(label="Remove" if installed else "Install", valign=Gtk.Align.CENTER)
        button.connect(
            "clicked", self._on_remove if installed else self._on_install, engine, v, row
        )
        row.add_suffix(button)
        return row

    # ------------------------------------------------------------- actions
    def _changed(self) -> None:
        self._load()
        if self._on_changed:
            self._on_changed()

    def _on_install(self, button, engine: str, version: str, row) -> None:
        button.set_sensitive(False)
        row.set_subtitle("downloading…")

        def progress(done: int, total: int) -> None:
            if total:
                GLib.idle_add(row.set_subtitle, f"downloading {done >> 20} of {total >> 20} MiB…")

        def failed(exc: Exception) -> None:
            button.set_sensitive(True)
            row.set_subtitle(f"could not install: {exc}")

        worker.run(
            lambda: ev.install(engine, version, progress=progress),
            lambda _v: self._changed(),
            failed,
        )

    def _on_remove(self, button, engine: str, version: str, row) -> None:
        used = ev.users(engine, version)
        if used:
            _alert(
                self,
                f"{TITLES[engine]} {version} is in use",
                f"{_names(used, 10)} use{'s' if len(used) == 1 else ''} it. Move or pin "
                "them to another version first.",
            )
            return
        dialog = Adw.AlertDialog(
            heading=f"Remove {TITLES[engine]} {version}?",
            body="No profile uses it. It can be installed again later.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("remove", "Remove")
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)

        def on_response(_d, response: str) -> None:
            if response != "remove":
                return
            worker.run(
                lambda: ev.remove(engine, version),
                lambda _r: self._changed(),
                lambda exc: _alert(self, "Could not remove", str(exc)),
            )

        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_repair(self, button, version: str, row) -> None:
        button.set_sensitive(False)
        worker.run(
            lambda: camoufox_fetch.repair_search(camoufox_fetch.target_dir(version)),
            lambda _r: self._changed(),
            lambda exc: (button.set_sensitive(True), row.set_subtitle(f"could not repair: {exc}")),
        )


# --------------------------------------------------------------- a profile
class VersionDialog(Adw.Dialog):
    """One profile's engine version: follow or pin (Firefox, Tor Browser), or move
    (Camoufox, checked against its fingerprint). The newest release is offered too,
    and is downloaded when it is chosen."""

    def __init__(self, profile, on_done) -> None:
        super().__init__(title=f"{profile.name}: version", content_width=480, content_height=460)
        self._profile = profile
        self._on_done = on_done
        engine = profile.engine
        have = list(reversed(installed_versions(engine)))
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        header.pack_start(cancel)
        self.use = Gtk.Button(label="Use")
        self.use.add_css_class("suggested-action")
        self.use.connect("clicked", self._on_use)
        header.pack_end(self.use)
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            title=TITLES[engine],
            description=f"now {ev.version_of(profile) or 'none installed'}",
        )
        if engine == "camoufox":
            explain(
                group,
                "Kiwi Fox first checks that the profile's fingerprint fits the other "
                "version, and changes nothing when it does not. You can go back the same way.",
                app=APP,
            )
        self._choices: list[str | None] = ([] if engine == "camoufox" else [None]) + have
        self._group = group
        self._choice_rows: list[Adw.ActionRow] = []
        self._first: Gtk.CheckButton | None = None
        current = profile.engine_version if engine != "camoufox" else ev.version_of(profile)
        self._have = have
        if current and current not in have:
            self._choices.append(current)
        for choice in self._choices:
            self._add_choice(choice, active=choice == current)
        worker.run(lambda: ev.newest(engine), self._offer_newest, lambda _e: None)
        self.note = Adw.Banner(revealed=False)
        page.add(group)
        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.add_top_bar(self.note)
        view.set_content(page)
        self.set_child(view)

    def _add_choice(self, choice: str | None, *, active: bool = False, newest: bool = False):
        title = "Follow the newest installed" if choice is None else choice
        row = Adw.ActionRow(title=title, use_markup=False)
        bits = ["newest release"] if newest else []
        if choice is not None and choice not in self._have:
            bits.append("not installed, downloaded when you use it")
        if choice is not None and (n := len(ev.users(self._profile.engine, choice))):
            bits.append(f"{n} profile{'s' if n != 1 else ''}")
        row.set_subtitle(" · ".join(bits))
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        if self._first is None:
            self._first = check
        else:
            check.set_group(self._first)
        check.set_active(active)
        check.choice = choice  # type: ignore[attr-defined]
        row.add_prefix(check)
        row.set_activatable_widget(check)
        self._group.add(row)
        self._choice_rows.append(row)

    def _offer_newest(self, newest: str | None) -> None:
        if newest and newest not in self._choices:
            self._choices.append(newest)
            self._add_choice(newest, newest=True)
            # on top, below "Follow the newest installed"
            follow = 0 if self._profile.engine == "camoufox" else 1
            moved = self._choice_rows[follow:-1]
            for row in moved:
                self._group.remove(row)
                self._group.add(row)

    def _iter_checks(self):
        stack = [self.get_child()]
        while stack:
            w = stack.pop()
            if w is None:
                continue
            if isinstance(w, Gtk.CheckButton):
                yield w
            stack += [w.get_next_sibling(), w.get_first_child()]

    def _on_use(self, *_args) -> None:
        active = next((c for c in self._iter_checks() if c.get_active()), None)
        if active is None:
            return
        choice = active.choice  # type: ignore[attr-defined]
        profile = self._profile
        self.use.set_sensitive(False)

        def say(text: str) -> None:
            self.note.set_title(text)
            self.note.set_revealed(True)

        def progress(done: int, total: int) -> None:
            if total:
                GLib.idle_add(say, f"Downloading {done >> 20} of {total >> 20} MiB…")

        def work():
            if choice is not None and choice not in installed_versions(profile.engine):
                if profile.engine == "camoufox" and (refused := ev.fits(profile, choice)):
                    return refused, []  # said before the download, not after it
                ev.install(profile.engine, choice, progress=progress)
            if profile.engine == "camoufox":
                refused, warnings = ev.move(profile, choice)
                return refused, warnings
            _p, warnings = ev.pin(profile, choice)
            return [], warnings

        def done(result) -> None:
            refused, warnings = result
            if refused:
                self.use.set_sensitive(True)
                say("Not changed: " + refused[0])
                return
            self.close()
            self._on_done(warnings)

        def failed(exc: Exception) -> None:
            self.use.set_sensitive(True)
            say(str(exc))

        worker.run(work, done, failed)
