"""Main window: the profile list, and the setup state behind it."""

from __future__ import annotations

import contextlib
import json

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402
from kiwi_proxy import exits, podman  # noqa: E402
from kiwi_proxy import paths as proxy_paths  # noqa: E402

from ..core import launch, modules, paths, secrets, settings, store  # noqa: E402
from ..core import snapshots as profile_snapshots  # noqa: E402
from ..core.engines import TITLES, installed_versions  # noqa: E402
from ..core.store import grouped_by_tag  # noqa: E402
from . import worker  # noqa: E402

try:
    from kiwi_proxy.pacing import Backoff  # noqa: E402
except ImportError:  # kiwi-proxy before 0.30: one heal at a time, a minute apart

    class Backoff:  # type: ignore[no-redef]
        def __init__(self) -> None:
            import time

            self._clock, self.busy, self._next = time.monotonic, False, 0.0

        def start(self) -> bool:
            if self.busy or self._clock() < self._next:
                return False
            self.busy = True
            return True

        def finished(self) -> None:
            self.busy, self._next = False, self._clock() + 60

        def settle(self, *, pause: float = 0.0) -> None:
            self._next = self._clock() + pause


from .dialogs import (  # noqa: E402
    NewProfileDialog,
    ProfileDetails,
    ProfileEditor,
    exit_label,
)
from .engines import EnginesPage  # noqa: E402
from .help import APP, explain, info_button, widen  # noqa: E402
from .notice import Notice  # noqa: E402

REFRESH_SECONDS = 4
# How often the snapshot folder is looked at (in window ticks): a sync client
# brings new snapshots now and then, not every few seconds.
SNAPSHOT_TICKS = 5

if profile_snapshots.available():
    from kiwi_proxy import snapshots as snap  # noqa: E402
    from kiwi_proxy.ui import snapshots as snapshot_ui  # noqa: E402
else:  # pragma: no cover - kiwi-proxy older than 0.8
    snap = snapshot_ui = None
try:
    from kiwi_proxy.ui import storage as storage_ui  # noqa: E402
except ImportError:  # pragma: no cover - kiwi-proxy older than 0.8.2
    storage_ui = None
PROXY_APP_ID = "eu.kiwinetwork.KiwiProxy"


# A window large enough for the largest dialog (a profile editor is 660×780) to open
# at its own size instead of being squeezed; the size it had when last closed wins.
DEFAULT_SIZE = (1040, 840)
MIN_SIZE = (640, 480)


def saved_geometry() -> tuple[int, int, bool]:
    """(width, height, maximized) from config/window.json, else the default."""
    try:
        d = json.loads((paths.config_dir() / "window.json").read_text())
        width = max(int(d["width"]), MIN_SIZE[0])
        height = max(int(d["height"]), MIN_SIZE[1])
        return width, height, bool(d.get("maximized"))
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT_SIZE[0], DEFAULT_SIZE[1], False


def remember_geometry(window) -> None:
    """Keep the window's size for the next start. GTK 4 tracks the user's resizing
    in the default size, and keeps the un-maximized one while maximized."""
    width, height = window.get_default_size()
    try:
        paths.config_dir().mkdir(parents=True, exist_ok=True)
        (paths.config_dir() / "window.json").write_text(
            json.dumps({"width": width, "height": height, "maximized": window.is_maximized()})
        )
    except OSError:
        pass


class Window(Adw.ApplicationWindow):
    def __init__(self, **kwargs) -> None:
        width, height, maximized = saved_geometry()
        super().__init__(default_width=width, default_height=height, title="Kiwi Fox", **kwargs)
        if maximized:
            self.maximize()
        self.connect("close-request", self._on_close_request)
        self._rows: dict[str, Adw.ActionRow] = {}
        self._busy: set[str] = set()
        self._busy_what: dict[str, str] = {}  # profile id -> open | quit | stop | install
        self._install_said: dict[str, str] = {}  # profile id -> how far a download is
        # Snapshots: what the folder says about each profile here, and what it
        # holds that is not here; which profiles ran at the last tick (a browser
        # that ended since gets its snapshot).
        self._relations: dict[str, object] = {}
        self._in_use: dict[str, list] = {}
        self._away: list = []
        self._away_rows: list[Adw.ActionRow] = []
        self._snap_polling = False
        self._ticks = 0
        self._was_running: set[str] = set()
        self._silent: set[str] = set()  # profiles whose VPN is not answering
        self._row_states: dict[str, tuple[bool, bool]] = {}  # from the tick's inventory
        self._reading = False  # one tick's read at a time
        self._closed = False
        self._heal = Backoff()

        self.toasts = Adw.ToastOverlay()
        header = Adw.HeaderBar()

        new_button = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="New profile")
        new_button.connect("clicked", self._on_new)
        header.pack_start(new_button)

        # The menu keeps what acts on the profiles now; engines, snapshots and
        # setting up, checking and repairing are in Preferences, behind the gear.
        menu = Gio.Menu()
        menu.append("Stop everything", "win.stop-all")
        menu.append("About Kiwi Fox", "app.about")
        menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu)
        header.pack_end(menu_button)
        prefs_button = Gtk.Button(icon_name="emblem-system-symbolic", tooltip_text="Preferences")
        prefs_button.connect("clicked", lambda *_: self._open_preferences())
        header.pack_end(prefs_button)

        self.refresh_button = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh")
        self.refresh_button.connect("clicked", lambda *_: self.refresh())
        header.pack_end(self.refresh_button)

        self.status_banner = Adw.Banner(revealed=False)
        self.status_banner.set_button_label("Set up")
        self.status_banner.connect("button-clicked", lambda *_: self._run_setup())
        self.snap_banner = Adw.Banner(
            title="Snapshots are locked on this device", button_label="Unlock", revealed=False
        )
        if snapshot_ui is not None:
            self.snap_banner.connect(
                "button-clicked", lambda *_: snapshot_ui.ask_unlock(self, self._snapshots_changed)
            )

        self.page = Adw.PreferencesPage()
        widen(self.page)  # two buttons per row need the room
        # One group per tag (a profile sits under its first tag), the untagged
        # last; a single "Profiles" group while nothing is tagged.
        self._groups: dict[str, Adw.PreferencesGroup] = {}

        self.empty = Adw.StatusPage(
            icon_name="avatar-default-symbolic",
            title="No profiles yet",
            description="One identity per profile, on its own exit",
        )
        create = Gtk.Button(label="Create a profile", halign=Gtk.Align.CENTER)
        create.add_css_class("suggested-action")
        create.add_css_class("pill")
        create.connect("clicked", self._on_new)
        buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
        buttons.append(create)
        # No exit at all yet: the free one an installed kiwi-proxy module offers
        # (vpn: Riseup VPN), shown once a look in the background found it.
        self.free_button = Gtk.Button()
        self.free_button.add_css_class("pill")
        self.free_button.connect("clicked", self._on_free)
        self.free_row = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, visible=False)
        self.free_row.append(self.free_button)
        # The free plugins not installed here, named: someone new learns where
        # a free exit comes from.
        self.free_hint = Gtk.Label(
            wrap=True, max_width_chars=48, justify=Gtk.Justification.CENTER, visible=False
        )
        self.free_hint.add_css_class("dim-label")
        self.free_hint.set_selectable(True)
        self._free_offer = None
        buttons.append(self.free_row)
        buttons.append(self.free_hint)
        if snapshot_ui is not None:
            from_folder = Gtk.Button(label="Use a snapshot folder", halign=Gtk.Align.CENTER)
            from_folder.add_css_class("pill")
            from_folder.set_tooltip_text(
                "Bring the profiles of another device here, from snapshots"
            )
            from_folder.connect(
                "clicked", lambda *_: snapshot_ui.choose_folder(self, self._snapshots_changed)
            )
            buttons.append(from_folder)
        self.empty.set_child(buttons)
        self.away_group = Adw.PreferencesGroup(
            title="In your snapshot folder, not on this device", visible=False
        )
        # Profiles whose profile.json does not read as it is: shown, never
        # skipped; one waiting for the owner's choice is chosen for here.
        self.review_group = Adw.PreferencesGroup(title="Needs Your Choice", visible=False)
        explain(
            self.review_group,
            "These profiles were saved with a setting this Kiwi Fox does not know. Nothing was "
            "changed: choose the setting, and the original is kept beside it. A profile that "
            "cannot be read at all is named by its id and the fields that do not read.",
            app=APP,
        )
        self._review_rows: list[Gtk.Widget] = []

        self.stack = Gtk.Stack()
        self.stack.add_named(self.page, "list")
        self.stack.add_named(self.empty, "empty")

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.add_top_bar(self.status_banner)
        view.add_top_bar(self.snap_banner)
        self.notice = Notice()  # news under the header: newer snapshots, with Import
        view.add_top_bar(self.notice)
        view.set_content(self.stack)
        self.toasts.set_child(view)
        self.set_content(self.toasts)

        for name, handler in (
            ("setup", lambda *_: self._run_setup()),
            ("engines", lambda *_: self._open_engines()),
            ("doctor", lambda *_: self._check_environment(announce=True)),
            ("stop-all", lambda *_: self._stop_all()),
            ("preferences", lambda *_: self._open_preferences()),
            ("snapshot-all", lambda *_: self._snapshot_all()),
            ("storage", lambda *_: storage_ui and storage_ui.check_and_repair(self, self.refresh)),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", handler)
            self.add_action(action)

        self.refresh()
        self._check_environment()
        self._was_running = {p.id for p in store.list_profiles() if launch.running(p)}
        self._repair_on_start()
        self._look_for_engines()
        self._catch_up()
        self._look_for_free()
        GLib.timeout_add_seconds(REFRESH_SECONDS, self._tick)

    # ------------------------------------------------------------------ list

    # ------------------------------------------------------------- free exit
    def _look_for_free(self) -> None:
        try:
            from kiwi_proxy import free  # kiwi-proxy 0.30+
        except ImportError:
            return
        if exits.list_exits():
            return

        def found(offer) -> None:
            if self._closed:
                return
            more = getattr(free, "hint", lambda: None)()
            if more:
                self.free_hint.set_label(
                    more.replace("; ", "\n").replace("Free exits: ", "Free exits:\n")
                )
                self.free_hint.set_visible(True)
            if offer is None:
                return
            self._free_offer = offer
            self.free_button.set_label(f"Add a Free Exit ({offer.label.replace(' (free)', '')})")
            if offer.help and (why := info_button(offer.help, app="providers", anchor="free-vpn")):
                self.free_row.append(why)
            self.free_row.set_visible(True)

        worker.run(free.suggestion, found, lambda _exc: None)

    def _on_free(self, *_args) -> None:
        from kiwi_proxy import free

        offer = self._free_offer
        if offer is None:
            return
        self.free_button.set_sensitive(False)
        self.free_button.set_label("Adding…")

        def done(ex) -> None:
            self.free_row.set_visible(False)
            self._toast(f"{ex.name} added: create a profile on it")

        def failed(exc: Exception) -> None:
            self.free_button.set_sensitive(True)
            self.free_button.set_label(f"Add a Free Exit ({offer.label.replace(' (free)', '')})")
            self._alert("No free exit added", str(exc))

        worker.run(lambda: free.add(offer), done, failed)

    def _on_close_request(self, *_args) -> bool:
        self._closed = True  # reads still running answer into nothing
        remember_geometry(self)
        return False  # and close

    def _tick(self) -> bool:
        self._ticks += 1
        if self._ticks % SNAPSHOT_TICKS == 0:
            self._poll_snapshots()
        if not self._reading:
            # Everything the tick shows is read once, off the main loop: the
            # profiles, the problems, which containers and browsers run (one
            # podman query) and which VPNs are silent.
            self._reading = True
            worker.run(self._read_tick, self._show_tick, self._tick_failed)
        return True

    @staticmethod
    def _read_tick():
        profiles = store.list_profiles()
        review = store.problems()
        states = launch.states(profiles)
        open_ = [p for p in profiles if states[p.id][1]]
        return profiles, review, states, launch.silent_exits(open_)

    def _tick_failed(self, _exc: Exception) -> None:
        self._reading = False  # podman did not answer: keep showing what was shown

    def _show_tick(self, result) -> None:
        self._reading = False
        if self._closed:
            return
        profiles, review, states, silent = result
        self._silent = silent
        running = {i for i, (_c, browser) in states.items() if browser}
        ended = self._was_running - running - self._busy
        self._was_running = running
        for profile in profiles:
            if profile.id in ended:
                self._after_stop(profile)  # its browser was closed: snapshot what ran
        self.refresh(rebuild=False, profiles=profiles, review=review, states=states)
        if running and self._heal.start():
            # An exit whose tunnel node died comes back on its own (kiwi-proxy's
            # heal), off the main loop. One heal at a time; while heals keep
            # finding something, the next waits longer; with nothing to heal it
            # looks again every 20 s.
            def healed(names) -> None:
                if names:
                    self._heal.finished()
                else:
                    self._heal.busy = False
                    self._heal.settle(pause=20)

            def heal_failed(_exc: Exception) -> None:
                self._heal.finished()

            worker.run(launch.heal_exits, healed, heal_failed)

    def refresh(self, rebuild: bool = True, *, profiles=None, review=None, states=None) -> None:
        """Rebuild or update the list. The tick hands in what it read off the
        main loop; any other caller reads here, and rows ask podman themselves."""
        profiles = store.list_profiles() if profiles is None else profiles
        review = store.problems() if review is None else review
        self._row_states = states or {}
        self.stack.set_visible_child_name("list" if profiles or self._away or review else "empty")
        if rebuild:
            for group in self._groups.values():
                self.page.remove(group)
            self._groups.clear()
            self._rows.clear()
            if self.away_group.get_parent() is not None:
                self.page.remove(self.away_group)
            if self.review_group.get_parent() is not None:
                self.page.remove(self.review_group)
            self.page.add(self.review_group)
            self._show_review(review)
            for title, members in grouped_by_tag(profiles):
                group = Adw.PreferencesGroup(title=title)
                self.page.add(group)
                self._groups[title] = group
                for profile in members:
                    row = self._build_row(profile)
                    self._rows[profile.id] = row
                    group.add(row)
            self.page.add(self.away_group)
            self._poll_snapshots()
        for profile in profiles:
            row = self._rows.get(profile.id)
            if row:
                self._update_row(row, profile)

    def _show_review(self, review) -> None:
        for row in self._review_rows:
            self.review_group.remove(row)
        self._review_rows = []
        for x in review:
            if x.choice:
                field, allowed, found = x.choice
                row = Adw.ComboRow(
                    title=x.name,
                    subtitle=f"WebGL “{found}” is not a setting Kiwi Fox knows"
                    if field == "webgl"
                    else f"{field} “{found}” is not a setting Kiwi Fox knows",
                    model=Gtk.StringList.new(list(allowed)),
                    use_markup=False,
                )
                if "preset" in allowed:
                    row.set_selected(allowed.index("preset"))  # the default, still chosen by you
                apply = Gtk.Button(label="Use", valign=Gtk.Align.CENTER)
                apply.add_css_class("suggested-action")
                apply.connect("clicked", self._on_review_choice, x, row)
                row.add_suffix(apply)
            else:
                row = Adw.ActionRow(
                    title=x.id[:8], subtitle=f"can't be read: {x.reason}", use_markup=False
                )
                row.set_subtitle_lines(0)
            self.review_group.add(row)
            self._review_rows.append(row)
        self.review_group.set_visible(bool(review))

    def _on_review_choice(self, _button, problem, row) -> None:
        field, allowed, _found = problem.choice
        value = allowed[row.get_selected()]

        def done(profile) -> None:
            self._toast(f"{profile.name}: {field} is now {value}")
            self.refresh()

        worker.run(
            lambda: store.choose(problem.id, field, value),
            done,
            lambda exc: self._alert(f"{problem.name} was not changed", str(exc)),
        )

    def _build_row(self, profile) -> Adw.ActionRow:
        row = Adw.ActionRow(title=profile.name, activatable=True)
        row.connect("activated", lambda *_: ProfileDetails(profile, self._after_edit).present(self))
        # Its Kiwi Fox in its own colour: profiles told apart at a glance.
        mark = Gtk.Image(pixel_size=32)
        row.add_prefix(mark)
        row.color_mark = mark  # type: ignore[attr-defined]

        browser_button = Gtk.Button(valign=Gtk.Align.CENTER)
        browser_button.connect("clicked", self._on_browser, profile)
        row.add_suffix(browser_button)
        row.browser_button = browser_button  # type: ignore[attr-defined]
        edit = Gtk.Button(label="Edit", valign=Gtk.Align.CENTER)
        edit.set_action_name("win.edit")
        edit.set_action_target_value(GLib.Variant.new_string(profile.id))
        row.add_suffix(edit)
        self._ensure_row_actions()
        more = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            valign=Gtk.Align.CENTER,
            menu_model=self._row_menu(profile, waiting=False),
        )
        more.add_css_class("flat")
        row.add_suffix(more)
        row.more = more  # type: ignore[attr-defined]
        row.waiting = False  # type: ignore[attr-defined]
        return row

    @staticmethod
    def _row_menu(profile, *, waiting: bool) -> Gio.Menu:
        menu = Gio.Menu()
        if waiting:
            menu.append("Disconnect", f"win.disconnect::{profile.id}")
        menu.append("Details", f"win.details::{profile.id}")
        if profile.exit:
            menu.append("Open in Kiwi Proxy", "win.open-proxy")
        menu.append("Duplicate", f"win.duplicate::{profile.id}")
        if snapshot_ui is not None:
            menu.append("Snapshots…", f"win.snapshots::{profile.id}")
        menu.append("Delete", f"win.delete::{profile.id}")
        return menu

    def _ensure_row_actions(self) -> None:
        if self.lookup_action("details"):
            return
        action = Gio.SimpleAction.new("open-proxy", None)
        action.connect("activate", lambda *_: self._open_kiwi_proxy())
        self.add_action(action)
        for name, handler in (
            ("details", self._act_details),
            ("edit", self._act_edit),
            ("disconnect", self._act_disconnect),
            ("duplicate", self._act_duplicate),
            ("delete", self._act_delete),
            ("snapshots", self._act_snapshots),
            ("forget-snapshots", self._act_forget_snapshots),
        ):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", handler)
            self.add_action(action)

    def _update_row(self, row: Adw.ActionRow, profile) -> None:
        from ..core import icons

        # The same icon as its app-grid entry: chosen icon, colour and all.
        shown = icons.shown_icon(profile)
        mark = row.color_mark  # type: ignore[attr-defined]
        if getattr(mark, "shown", None) != shown:
            mark.shown = shown  # type: ignore[attr-defined]
            if shown.startswith("/"):
                mark.set_from_file(shown)
            else:
                mark.set_from_icon_name(shown)
        if profile.id in self._row_states:
            container, browser = self._row_states[profile.id]
        else:
            container = launch.container_running(profile)
            browser = container and launch.running(profile)
        exit_bits = []
        if seen := store.seen_exit(profile):
            exit_bits.append(seen.country or "?")
            if seen.city:
                exit_bits.append(seen.city)
        where = " · ".join(exit_bits) or "not measured yet"
        subtitle = f"{TITLES[profile.engine]} · {exit_label(profile)} · {where}"
        if profile.tags:
            subtitle += " · " + " ".join(f"#{t}" for t in profile.tags)
        # Its container is not the user's to manage: it comes and goes with the
        # browser. Only one kept on purpose (Preferences) shows, with a way out.
        waiting = container and not browser
        state = ["browser open" if browser else "browser closed"]
        if waiting and profile.id not in self._busy:
            state.append("still connected")
        if row.waiting != waiting:  # type: ignore[attr-defined]
            row.waiting = waiting  # type: ignore[attr-defined]
            row.more.set_menu_model(self._row_menu(profile, waiting=waiting))  # type: ignore[attr-defined]
        if browser and profile.id in self._silent:
            state.append("VPN not answering")
        if note := self._snapshot_note(profile):
            state.append(note)
        subtitle += "\n" + " · ".join(state)
        row.set_subtitle(subtitle)
        row.set_subtitle_lines(0)
        browser_button = row.browser_button  # type: ignore[attr-defined]
        busy = self._busy_what.get(profile.id) if profile.id in self._busy else None
        browser_button.set_sensitive(busy is None)
        browser_button.remove_css_class("suggested-action")
        if busy == "install":
            browser_button.set_label(self._install_said.get(profile.id, "Installing…"))
        else:
            browser_button.set_label(
                "Working…" if busy else "Quit browser" if browser else "Start browser"
            )
        if not browser and busy is None:
            browser_button.add_css_class("suggested-action")

    # --------------------------------------------------------------- actions
    def _profile(self, ident: str):
        return next((p for p in store.list_profiles() if p.id == ident), None)

    def _act_details(self, _action, param) -> None:
        if profile := self._profile(param.get_string()):
            ProfileDetails(profile, self._after_edit).present(self)

    def _after_edit(self, profile) -> None:
        self.refresh()
        self._toast(f"Saved {profile.name}")

        def done(note) -> None:
            if note:
                self._toast(note)
            self._poll_snapshots()

        worker.run(lambda: profile_snapshots.changed(profile), done, lambda _exc: None)

    def _act_disconnect(self, _action, param) -> None:
        if profile := self._profile(param.get_string()):
            self._do(profile, "stop")

    def _open_engines(self) -> None:
        self._open_preferences(engines=True)

    def _look_for_engines(self) -> None:
        """Once a day: new engine releases, as the preference says."""
        from ..core import engine_versions as ev
        from ..core.engines import TITLES as ENGINE_TITLES

        def done(found) -> None:
            for item in found.news:
                name = f"{ENGINE_TITLES[item.engine]} {item.version}"
                if item.installed:
                    self._toast(f"Installed {name}")
                elif item.error:
                    self._toast(f"{name} is out; it could not be installed: {item.error}")
                else:
                    toast = Adw.Toast(title=f"{name} is out", button_label="Engines…", timeout=0)
                    toast.connect("button-clicked", lambda *_: self._open_engines())
                    self.toasts.add_toast(toast)

        worker.run(ev.news, done, lambda _exc: None)

    def _act_edit(self, _action, param) -> None:
        if profile := self._profile(param.get_string()):
            ProfileEditor(profile, self._after_edit, self._after_edit).present(self)

    def _act_duplicate(self, _action, param) -> None:
        profile = self._profile(param.get_string())
        if not profile:
            return
        # A duplicate must be a *different* machine with a different exit, or it
        # defeats the point; so this opens the dialog pre-filled rather than copying.
        dialog = NewProfileDialog(self, self._after_create)
        dialog.name_row.set_text(f"{profile.name}-2")
        dialog.select_engine(profile.engine)
        dialog.exits.select(profile.exit)
        dialog.present(self)

    def _act_delete(self, _action, param) -> None:
        profile = self._profile(param.get_string())
        if not profile:
            return
        if profile.engine == "camoufox":
            body = (
                "Its identity cannot be regenerated: the seed, fingerprint and browser "
                "data are removed. Logins tied to this identity will be lost."
            )
        else:
            body = (
                "Its browser data are removed. Logins tied to this profile will be lost. "
                "A proxy kiwi-fox made for it alone goes too; one made in kiwi-proxy stays."
            )
        if count := store.downloads(profile.id):
            body += (
                f"\n\nIts {count} downloaded file{'s go' if count != 1 else ' goes'} too. Copy "
                "what you want to keep first."
            )
        dialog = Adw.AlertDialog(heading=f"Delete {profile.name}?", body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")

        def on_response(_d, response: str) -> None:
            if response != "delete":
                return
            launch.down(profile)
            store.delete(profile.id, purge=True)
            self.refresh()
            self._toast(f"Deleted {profile.name}")

        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_new(self, *_args) -> None:
        NewProfileDialog(self, self._after_create).present(self)

    def _after_create(self, profile) -> None:
        self.refresh()
        self._toast(f"Created {profile.name}")

    def _on_browser(self, _button, profile) -> None:
        if profile.id in self._busy:  # a second click while the first is still at work
            return
        if launch.running(profile):
            self._do(profile, "quit")
            return
        if snapshot_ui is None:
            self._open(profile)
            return
        # Busy from the first click on: the look at the snapshot folder can take a
        # while, and a second click started a second look, whose end closed the
        # browser the first had started.
        self._busy.add(profile.id)
        self._busy_what[profile.id] = "open"
        self.refresh(rebuild=False)

        def look():
            return profile_snapshots.before_start(profile)

        def decide(check) -> None:
            self._not_busy(profile)
            if not check.needs_asking:
                self._open(profile)
                return
            self._ask_before_start(profile, check)

        def failed(exc: Exception) -> None:
            self._not_busy(profile)
            self._toast(
                f"Snapshot folder not checked ({exc}); started {profile.name} as it is here"
            )
            self._open(profile)

        worker.run(look, decide, failed)

    def _not_busy(self, profile) -> None:
        self._busy.discard(profile.id)
        self._busy_what.pop(profile.id, None)
        self.refresh(rebuild=False)

    def _open(self, profile) -> None:
        """Start the browser, the intent of the click: never a quit, even when the
        browser came up meanwhile."""
        if launch.running(profile):
            self.refresh()
            return
        missing = profile_snapshots.missing_engine(profile)
        # "newest" beside an installed one: it ran on a newer one before. It starts.
        if missing and not (missing[1] == "newest" and installed_versions(missing[0])):
            self._offer_engine(profile, missing, then_start=True)
            return
        self._do(profile, "open")

    def _ask_before_start(self, profile, check) -> None:
        def newer() -> None:
            rel = check.relation
            if not (rel and rel.newer_elsewhere):
                self._open(profile)
                return

            def restore_then_start() -> None:
                def work():
                    return profile_snapshots.restore(profile.id, rel.head.id)

                def done(restored) -> None:
                    self._snapshots_changed()
                    if missing := profile_snapshots.missing_engine(restored):
                        self._offer_engine(restored, missing)
                        return
                    self._open(restored)

                worker.run(
                    work,
                    done,
                    lambda exc: self._alert(f"Could not restore {profile.name}", str(exc)),
                )

            def keep_mine() -> None:
                worker.run(
                    lambda: profile_snapshots.keep_mine(profile, check),
                    lambda _m: (self._snapshots_changed(), self._open(profile)),
                    lambda exc: self._alert("No snapshot taken", str(exc)),
                )

            snapshot_ui.ask_newer(
                self,
                profile.name,
                rel,
                verb="start",
                on_restore=restore_then_start,
                on_as_is=lambda: self._open(profile),
                on_keep_mine=keep_mine,
            )

        if check.in_use:
            from .start_prompt import in_use_dialog

            def answered(response: str) -> None:
                if response == "start":
                    newer()
                elif response == "clear":
                    worker.run(
                        check.not_in_use,
                        lambda _r: (self._snapshots_changed(), newer()),
                        lambda _exc: newer(),
                    )

            in_use_dialog(profile.name, check, answered).present(self)
        else:
            newer()

    def _do(self, profile, what: str) -> None:
        """open | quit (the browser) · stop (a container kept after its browser)."""
        self._busy.add(profile.id)
        self._busy_what[profile.id] = what
        self.refresh(rebuild=False)

        def work():
            if what == "quit":
                launch.quit_browser(profile)
                return "quit"
            if what == "stop":
                launch.stop(profile)
                return None
            return launch.launch(profile)

        def done(result) -> None:
            self._busy.discard(profile.id)
            self._busy_what.pop(profile.id, None)
            self.refresh()
            if result == "quit":
                kept = settings.load().keep_container
                self._toast(f"Closing {profile.name}" + ("; it stays connected" if kept else ""))
                return
            if result is None:
                self._was_running.discard(profile.id)
                self._toast(f"{profile.name} is disconnected")
                self._after_stop(profile)
                return
            self._was_running.add(profile.id)
            for issue in result.warnings:
                self._toast(str(issue))
            if result.exit_info:
                self._toast(
                    f"{profile.name}: {result.exit_info.ip} {result.exit_info.country or '?'}"
                )
            else:
                self._toast(f"Launched {profile.name}")

        def failed(exc: Exception) -> None:
            self._busy.discard(profile.id)
            self._busy_what.pop(profile.id, None)
            self.refresh()
            verb = {"open": "start", "quit": "close", "stop": "disconnect"}[what]
            self._alert(f"Could not {verb} {profile.name}", str(exc))

        worker.run(work, done, failed)

    def _repair_on_start(self) -> None:
        if not settings.load().repair_on_start:
            return

        def done(lines) -> None:
            for line in lines[:3]:
                self._toast(line[0].upper() + line[1:])
            if lines:
                self.refresh()

        worker.run(launch.repair, done, lambda _exc: None)

    def _open_kiwi_proxy(self) -> None:
        info = Gio.DesktopAppInfo.new(f"{PROXY_APP_ID}.desktop")
        try:
            if info is not None:
                info.launch([], None)
            else:
                import subprocess

                subprocess.Popen(["kiwi-proxy-gui"])  # noqa: S603, S607
        except Exception:  # noqa: BLE001 - say so
            self._toast("Kiwi Proxy could not be opened: kiwi install kiwi-proxy")

    def _stop_all(self) -> None:
        def work():
            notes = []
            for profile in store.list_profiles():
                was = launch.running(profile)
                launch.stop(profile)
                if was and (note := profile_snapshots.after_stop(profile)):
                    notes.append(note)
            launch.reap()
            return notes

        def done(notes) -> None:
            self._was_running.clear()
            self.refresh()
            self._toast("Everything stopped")
            for note in notes:
                self._toast(note)

        worker.run(work, done)

    # ------------------------------------------------------------- snapshots
    def _snapshot_note(self, profile) -> str:
        """The second line of a row: what the snapshot folder says."""
        if snap is None:
            return ""
        bits = []
        for device, since in self._in_use.get(profile.id, []):
            if hasattr(snap, "age_text"):
                bits.append(f"in use on {device} for {snap.age_text(since)}")
            else:
                bits.append(f"in use on {device} since {snap.when_text(since)}")
        rel = self._relations.get(profile.id)
        if rel is not None and rel.state != "only_here":
            bits.append(rel.describe())
        return " · ".join(bits)

    def _poll_snapshots(self) -> None:
        """Read the snapshot folder off the main loop."""
        if snap is None or self._snap_polling:
            return
        self._snap_polling = True

        def work():
            st = snap.status()
            if st.settings is None or not st.folder_present or not st.unlocked:
                return st, {}, {}, []
            opened = snap.folder()
            here = {p.id for p in store.list_profiles()}
            grouped: dict[str, list] = {}
            for meta in opened.metas():
                if meta.kind == profile_snapshots.KIND:
                    grouped.setdefault(meta.item, []).append(meta)
            relations, in_use, away = {}, {}, []
            for pid in here:
                relations[pid] = snap.relation(
                    profile_snapshots.KIND,
                    pid,
                    here=True,
                    metas=grouped.get(pid, []),
                    folder_id=opened.id,
                )
                if pid in grouped:
                    in_use[pid] = snap.in_use_elsewhere(profile_snapshots.KIND, pid)
            for pid, metas in grouped.items():
                if pid not in here:
                    away.append((pid, metas[0].name, metas))
            away.sort(key=lambda a: a[1])
            return st, relations, in_use, away

        def done(result) -> None:
            self._snap_polling = False
            st, relations, in_use, away = result
            self.snap_banner.set_revealed(
                bool(st.settings and st.folder_present and not st.unlocked)
            )

            def key(rels):
                return {k: (v.state, v.head.id if v.head else None) for k, v in rels.items()}

            changed = (
                key(relations) != key(self._relations)
                or in_use != self._in_use
                or [a[:2] for a in away] != [a[:2] for a in self._away]
            )
            self._relations, self._in_use, self._away = relations, in_use, away
            self._tell_newer()
            if changed:
                self._show_away()
                self.refresh(rebuild=False)

        def failed(_exc: Exception) -> None:
            self._snap_polling = False

        worker.run(work, done, failed)

    # ------------------------------------------------------- newer snapshots
    def _newer(self) -> list:
        """The profiles here whose newest snapshot in the folder is newer than
        this device's copy, with nothing changed here since (changed on both
        sides is the start question, not an import)."""
        found = []
        for pid, rel in self._relations.items():
            profile = self._profile(pid)
            if profile is not None and rel.state == "folder_newer" and rel.head is not None:
                found.append((profile, rel))
        return sorted(found, key=lambda pair: pair[0].name.lower())

    def _tell_newer(self) -> None:
        newer = self._newer()
        if not newer:
            self.notice.clear()
            return
        self.notice.say(
            notice_text([p.name for p, _rel in newer]),
            "Import",
            self._import_newer,
            key=tuple((p.id, rel.head.id) for p, rel in newer),
        )

    def _import_newer(self) -> None:
        """Restore the newer copies; a profile whose browser runs is left alone."""
        newer = self._newer()
        busy = [p.name for p, _rel in newer if launch.running(p)]
        todo = [(p, rel) for p, rel in newer if p.name not in busy]

        def work():
            done, failed, engines = [], [], []
            for profile, rel in todo:
                try:
                    restored = profile_snapshots.restore(profile.id, rel.head.id)
                    done.append(restored)
                    if missing := profile_snapshots.missing_engine(restored):
                        engine, version = missing
                        engines.append(
                            f"{restored.name} needs {TITLES.get(engine, engine)} {version}: "
                            "install it under Preferences → Engines"
                        )
                except Exception as exc:  # noqa: BLE001 - said per profile
                    failed.append(f"{profile.name}: {exc}")
            return done, failed, engines

        def finished(result) -> None:
            done, failed, engines = result
            self._snapshots_changed()
            bits = []
            if done:
                bits.append(f"Imported {', '.join(p.name for p in done)}")
            if busy:
                bits.append(
                    f"{', '.join(busy)} {'is' if len(busy) == 1 else 'are'} running: "
                    "stop, then import"
                )
            if bits:
                self._toast("; ".join(bits))
            if failed or engines:
                self._alert(
                    "Imported, with something left to do" if done else "Not imported",
                    "\n".join(failed + engines),
                )

        worker.run(work, finished, lambda exc: self._alert("Not imported", str(exc)))

    def _show_away(self) -> None:
        for row in self._away_rows:
            self.away_group.remove(row)
        self._away_rows = []
        for pid, name, metas in self._away:
            head = metas[0]
            engine = TITLES.get(head.extra.get("engine", ""), head.extra.get("engine", ""))
            version = head.extra.get("engine_version") or ""
            row = Adw.ActionRow(use_markup=False)
            row.set_title(name)
            row.set_subtitle(
                " · ".join(
                    x
                    for x in (
                        f"{engine} {version}".strip(),
                        f"from {head.device}, {snap.when_text(head.created)}",
                        snap.size_text(getattr(head, "total", head.size)),
                    )
                    if x
                )
            )
            restore = Gtk.Button(label="Restore", valign=Gtk.Align.CENTER)
            restore.connect("clicked", self._on_restore_away, pid, name, head)
            row.add_suffix(restore)
            menu = Gio.Menu()
            menu.append("Snapshots…", f"win.snapshots::{pid}")
            menu.append("Delete from the snapshot folder", f"win.forget-snapshots::{pid}")
            more = Gtk.MenuButton(
                icon_name="view-more-symbolic", valign=Gtk.Align.CENTER, menu_model=menu
            )
            more.add_css_class("flat")
            row.add_suffix(more)
            self.away_group.add(row)
            self._away_rows.append(row)
        self.away_group.set_visible(bool(self._away))
        self.stack.set_visible_child_name(
            "list" if self._away or store.list_profiles() else "empty"
        )

    def _on_restore_away(self, _button, pid: str, name: str, head) -> None:
        if exit_name := profile_snapshots.missing_exit(head):
            self._alert(
                f"Restore {exit_name} in Kiwi Proxy first",
                f"{name} goes out through the exit {exit_name}, which is not on this device. "
                "Kiwi Proxy restores exits from the same snapshot folder; then restore "
                f"{name} here.",
            )
            return
        self._restore(pid, head.id, name)

    def _restore(self, pid: str, sid: str, name: str) -> None:
        def done(restored) -> None:
            self._toast(f"Restored {restored.name}")
            self._snapshots_changed()
            if missing := profile_snapshots.missing_engine(restored):
                self._offer_engine(restored, missing)

        worker.run(
            lambda: profile_snapshots.restore(pid, sid),
            done,
            lambda exc: self._alert(f"Could not restore {name}", str(exc)),
        )

    def _offer_engine(self, profile, missing: tuple[str, str], *, then_start=False) -> None:
        """The version a profile needs is not here: download it, or (Camoufox) use
        an installed one its fingerprint fits."""
        from ..core import engine_versions as ev

        engine, version = missing
        other = None
        if engine == "camoufox":
            have = reversed(ev.installed_versions("camoufox"))
            other = next((v for v in have if ev.key(v) > ev.key(version)), None)
            if other and ev.fits(profile, other):
                other = None
        title = f"{TITLES.get(engine, engine)} {'' if version == 'newest' else version}".strip()
        dialog = Adw.AlertDialog(
            heading=f"{profile.name} needs {title}",
            body=f"This device does not have {title}. It is downloaded from its publisher "
            "and its signature or checksum is checked, as at any first install."
            + (
                f"\n\nOr use {other}, which is installed and newer. The profile keeps its "
                "logins and settings, and websites see the newer browser version."
                if other
                else ""
            ),
        )
        dialog.add_response("later", "Later")
        if other:
            dialog.add_response("other", f"Use {other}")
        dialog.add_response("install", f"Install {version if version != 'newest' else 'It'}")
        dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_close_response("later")

        def go_on() -> None:
            self.refresh()
            if then_start and (now := self._profile(profile.id)):
                self._open(now)

        def say(done: int, total: int) -> None:
            self._install_said[profile.id] = f"Downloading {100 * done // total} %"
            self.refresh(rebuild=False)

        def progress(done: int, total: int) -> None:
            percent = 100 * done // total if total else 0
            if percent != seen[0]:  # not once per block read
                seen[0] = percent
                GLib.idle_add(say, done, total)

        def installed(_r) -> None:
            self._install_said.pop(profile.id, None)
            self._not_busy(profile)
            self._toast(f"{title} installed")
            go_on()

        def failed(exc: Exception) -> None:
            self._install_said.pop(profile.id, None)
            self._not_busy(profile)
            self._alert(f"Could not install {title}", str(exc))

        seen = [0]

        def on_response(_d, response: str) -> None:
            if response == "other":
                worker.run(
                    lambda: ev.move(profile, other),
                    lambda _r: go_on(),
                    lambda exc: self._alert(f"Could not change {profile.name}", str(exc)),
                )
            elif response == "install":
                self._busy.add(profile.id)
                self._busy_what[profile.id] = "install"
                self.refresh(rebuild=False)
                worker.run(
                    lambda: profile_snapshots.fetch_engine(engine, version, progress),
                    installed,
                    failed,
                )

        dialog.connect("response", on_response)
        dialog.present(self)

    def _after_stop(self, profile) -> None:
        """A profile's browser ended: snapshot it when it ran, off the main loop."""

        def done(note) -> None:
            if note:
                self._toast(note)
            self._poll_snapshots()

        worker.run(lambda: profile_snapshots.after_stop(profile), done, lambda _exc: None)

    def _catch_up(self) -> None:
        """At start: snapshot stopped profiles that ran since their last snapshot
        (their browser ended while no window watched), one after the other."""
        if snap is None or snap.load_settings() is None:
            return
        stopped = [p for p in store.list_profiles() if not launch.running(p)]

        def work():
            return [n for p in stopped if (n := profile_snapshots.after_stop(p))]

        def done(notes) -> None:
            for note in notes[:3]:
                self._toast(note)
            self._poll_snapshots()

        worker.run(work, done, lambda _exc: None)

    def _snapshots_changed(self) -> None:
        self._relations = {}
        self.refresh()

    def _general_page(self) -> Adw.PreferencesPage:
        s = settings.load()
        page = Adw.PreferencesPage(title="General", icon_name="preferences-system-symbolic")
        group = Adw.PreferencesGroup(title="Browser")
        quits = Adw.ComboRow(
            title="When the browser quits",
            model=Gtk.StringList.new(["Disconnect", "Stay connected"]),
        )
        explain(
            quits,
            "Disconnect lets go of the exit; Kiwi Proxy takes the exit down when nothing "
            "else uses it. Stay connected keeps the profile's container running, so its "
            "browser starts again at once; Disconnect is then in the profile's menu.",
            app=APP,
            anchor="browser-and-container",
        )
        quits.set_selected(1 if s.keep_container else 0)

        def on_quits(row, _param) -> None:
            cur = settings.load()
            cur.keep_container = row.get_selected() == 1
            settings.save(cur)
            worker.run(launch.apply_keep_setting, lambda _r: None, lambda _e: None)

        quits.connect("notify::selected", on_quits)
        group.add(quits)
        repair = Adw.SwitchRow(title="Repair on start", active=s.repair_on_start)
        explain(
            repair,
            "Before anything starts, remove this app's containers an unclean shutdown "
            "left, clear stale profile locks, and give running containers their watcher.",
            app=APP,
            anchor="browser-and-container",
        )

        def on_repair(row, _param) -> None:
            cur = settings.load()
            cur.repair_on_start = row.get_active()
            settings.save(cur)

        repair.connect("notify::active", on_repair)
        group.add(repair)
        page.add(group)
        page.add(self._new_profiles_group(s))
        page.add(self._window_group())
        return page

    def _new_profiles_group(self, s) -> Adw.PreferencesGroup:
        from ..core.engines import TITLES as ENGINE_TITLES

        group = Adw.PreferencesGroup(title="New profiles")
        engines = ["camoufox", "firefox", "librewolf", "zen", "torbrowser"]
        engine = Adw.ComboRow(
            title="Engine", model=Gtk.StringList.new([ENGINE_TITLES[e] for e in engines])
        )
        engine.set_selected(engines.index(s.new_engine) if s.new_engine in engines else 0)

        def on_engine(row, _param) -> None:
            cur = settings.load()
            cur.new_engine = engines[row.get_selected()]
            settings.save(cur)

        engine.connect("notify::selected", on_engine)
        group.add(engine)
        found = sorted(exits.list_exits(), key=lambda e: e.name)
        choices = [("", "Ask every time"), ("none", "No proxy")] + [(e.id, e.name) for e in found]
        exit_row = Adw.ComboRow(
            title="Exit", model=Gtk.StringList.new([label for _k, label in choices])
        )
        keys = [k for k, _l in choices]
        exit_row.set_selected(keys.index(s.new_exit) if s.new_exit in keys else 0)

        def on_exit(row, _param) -> None:
            cur = settings.load()
            cur.new_exit = keys[row.get_selected()]
            settings.save(cur)

        exit_row.connect("notify::selected", on_exit)
        group.add(exit_row)
        return group

    def _window_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Window")
        row = Adw.ActionRow(title="Size")

        def show() -> None:
            w, h, maxed = saved_geometry()
            row.set_subtitle("maximized" if maxed else f"{w} × {h}, kept when you close it")

        reset = Gtk.Button(label="Reset", valign=Gtk.Align.CENTER)

        def on_reset(*_a) -> None:
            with contextlib.suppress(OSError):
                (paths.config_dir() / "window.json").unlink()
            self.unmaximize()
            self.set_default_size(*DEFAULT_SIZE)
            show()

        reset.connect("clicked", on_reset)
        row.add_suffix(reset)
        show()
        group.add(row)
        return group

    def _open_preferences(self, *, engines: bool = False) -> None:
        from .maintenance import MaintenancePage

        general = self._general_page()
        engines_page = EnginesPage(on_changed=self.refresh)
        jobs = [
            ("Set up environment", "images, engines, blocklists", "Set up", "win.setup"),
            ("Check environment", "what is missing", "Check", "win.doctor"),
        ]
        if storage_ui is not None:
            jobs.append(("Check and repair", "Podman's storage, leftovers", "Open…", "win.storage"))
        upkeep = MaintenancePage(self, jobs)
        if snapshot_ui is None:
            dialog = Adw.PreferencesDialog(title="Preferences")
            dialog.add(general)
            dialog.add(engines_page)
            dialog.add(upkeep)
            if engines:
                dialog.set_visible_page(engines_page)
            dialog.present(self)
            return
        page = snapshot_ui.SnapshotsPage(
            "when a profile stops after it ran, and when you change its settings",
            on_changed=self._snapshots_changed,
            take_all=self._take_all,
            take_all_text="every stopped profile; a running one is taken when it stops",
        )
        snapshot_ui.preferences_dialog(
            general, engines_page, page, upkeep, visible=engines_page if engines else None
        ).present(self)

    def _take_all(self) -> str:
        taken = skipped = size = 0
        for profile in store.list_profiles():
            if launch.running(profile):
                skipped += 1
                continue
            size += profile_snapshots.sent(profile_snapshots.take(profile))
            taken += 1
        if not taken and not skipped:
            return "nothing to snapshot yet"
        line = f"{taken} profile{'s' if taken != 1 else ''} · {snap.size_text(size)}"
        if skipped:
            line += f" · {skipped} running, taken when {'they stop' if skipped > 1 else 'it stops'}"
        return line

    def _snapshot_all(self) -> None:
        if snap is None:
            return
        if not snap.load_settings():
            self._open_preferences()
            return
        if not snap.unlocked():
            snapshot_ui.ask_unlock(self, self._snapshot_all)
            return
        self._toast("Taking snapshots…")
        worker.run(
            self._take_all,
            lambda summary: (self._toast(f"Snapshots taken: {summary}"), self._snapshots_changed()),
            lambda exc: self._alert("No snapshot taken", str(exc)),
        )

    def _act_snapshots(self, _action, param) -> None:
        if snap is None:
            return
        pid = param.get_string()
        if not snap.load_settings():
            self._open_preferences()
            return
        if not snap.unlocked():
            snapshot_ui.ask_unlock(self, lambda: self._act_snapshots(_action, param))
            return
        profile = self._profile(pid)
        here = profile is not None
        name = profile.name if here else next((a[1] for a in self._away if a[0] == pid), pid)
        take = (lambda: profile_snapshots.take(store.load(pid))) if here else None
        snapshot_ui.HistoryDialog(
            profile_snapshots.KIND,
            pid,
            name,
            here=here,
            take=take,
            restore=lambda sid: profile_snapshots.restore(pid, sid),
            on_changed=self._snapshots_changed,
            toast=self._toast,
        ).present(self)

    def _act_forget_snapshots(self, _action, param) -> None:
        pid = param.get_string()
        name = next((a[1] for a in self._away if a[0] == pid), pid)
        dialog = Adw.AlertDialog(
            heading=f"Delete the snapshots of {name}?",
            body="Every snapshot of it is deleted from the snapshot folder, on every device "
            "that syncs the folder. This cannot be undone.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")

        def on_response(_d, response: str) -> None:
            if response != "delete":
                return
            worker.run(
                lambda: snap.forget(profile_snapshots.KIND, pid),
                lambda n: (
                    self._toast(f"Deleted {n} snapshot(s) of {name}"),
                    self._snapshots_changed(),
                ),
                lambda exc: self._alert("Could not delete", str(exc)),
            )

        dialog.connect("response", on_response)
        dialog.present(self)

    # ----------------------------------------------------------- environment
    def _check_environment(self, announce: bool = False) -> None:
        def work():
            missing = []
            profiles = store.list_profiles()
            have_podman = podman.available()
            if not have_podman:
                missing.append("podman")
            # The engines the profiles need; any one at all before there are profiles.
            wanted = sorted({p.engine for p in profiles}, key=list(TITLES).index)
            if not wanted and not any(installed_versions(e) for e in TITLES):
                missing.append("a browser engine")
            missing += [TITLES[e] for e in wanted if not installed_versions(e)]
            if have_podman:
                for image in (proxy_paths.GATEWAY_IMAGE, launch.BROWSER_IMAGE):
                    if not podman.image_exists(image):
                        missing.append(image.split("/")[-1].split(":")[0] + " image")
                from ..core import setup as fox_setup

                # After an update the image is still the old one until it is
                # built again (sound, Tor Browser's save dialog came that way).
                if any(fox_setup.image_state(i, n) == "stale" for i, n in fox_setup.IMAGES):
                    missing.append("the browser image of this version (Set up builds it)")
            present = {m.name for m in modules.installed()}
            by_id = {e.id: e for e in exits.list_exits()}
            needed = {
                by_id[p.exit].endpoint.module
                for p in profiles
                if p.exit in by_id and by_id[p.exit].endpoint.module
            }
            for name in sorted(needed):
                if name not in present:
                    missing.append(f"the {name} module ({modules.install_hint(name)})")
            if not (proxy_paths.blocklists_dir() / "blocked-names.txt").exists():
                missing.append("blocklists")
            if not secrets.available():
                missing.append("secret-tool")
            from ..core import gpu

            seen = gpu.measurement()
            if (seen is not None and not seen.get("accelerated")) or gpu.plan().kind == "software":
                missing.append("hardware rendering (software reads as a virtual machine)")
            return missing

        def done(missing) -> None:
            if missing:
                self.status_banner.set_title("Setup incomplete: " + ", ".join(missing))
                self.status_banner.set_revealed(True)
            else:
                self.status_banner.set_revealed(False)
                if announce:
                    self._toast("Environment is ready")

        worker.run(work, done)

    def _run_setup(self) -> None:
        from ..core import setup

        progress = Adw.AlertDialog(heading="Setting up", body="Starting…")
        progress.add_response("close", "Run in background")
        progress.present(self)

        def say(message: str) -> None:
            GLib.idle_add(progress.set_body, message)

        def work():
            return setup.run(progress=say)

        def done(steps) -> None:
            progress.close()
            self._check_environment()
            self.refresh()
            self._alert("Setup finished", "\n".join(steps))

        def failed(exc: Exception) -> None:
            progress.close()
            self._alert("Setup failed", str(exc))

        worker.run(work, done, failed)

    # ---------------------------------------------------------------- toasts
    def _toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=text, timeout=4))

    def _alert(self, heading: str, body: str) -> None:
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("ok", "OK")
        dialog.present(self)


def notice_text(names: list[str]) -> str:
    """ "A newer snapshot of work is in your folder" / "3 newer snapshots in your
    folder: a, b, c" / "… a, b, c and 2 more"."""
    if len(names) == 1:
        return f"A newer snapshot of {names[0]} is in your folder"
    shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    return f"{len(names)} newer snapshots in your folder: {shown}"
