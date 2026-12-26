# Changelog

## Unreleased

- **Snapshots can send only what changed** in a profile: with Kiwi Proxy 0.35.0, turn on "Send
  only what changed" in Preferences, Snapshots, once all your devices are updated. The size shown for a
  snapshot is what it added; for a profile that is only in the folder, what restoring it fetches.
- Restoring by a short snapshot id that several snapshots share is refused; it took the newest.

## 0.29.0

- **"In use on another device" says for how long, and can be cleared.** A computer that
  crashed left its mark for good, and every start asked again. The question now has "Not in
  use any more", also in the terminal. The button needs Kiwi Proxy 0.34.0.

## 0.28.1

- **The download of a browser is deleted once it is installed.** Kiwi Fox kept every one,
  up to 1.7 GB each. The next install also deletes the ones that earlier versions left in
  `~/.cache/kiwi-fox`.

## 0.28.0

- **A profile has two buttons: Start browser and Edit.** The container behind it comes and
  goes with the browser and no longer has a button of its own. If you keep it running after
  the browser (Preferences, General, "Stay connected"), Disconnect is in the profile's menu.
- **The browser's version is changed in Edit** (Change Version…), no longer in the menu. The
  newest release is offered there too, and downloaded when you choose it.
- **One place for browser versions:** Preferences, Engines lists every version of every
  browser, with Install and Remove. The separate window behind five "Manage…" buttons is gone.
- **Starting a profile whose browser version is missing** offers to install it, or to use a
  newer installed one that fits the profile, instead of showing a command.
- **Fixed: Camoucat's own window had a random font** (a serif one on 152, a code font on 158
  and 159). It is now Segoe UI, as on Windows, in your desktop's font size.
- **Fixed: Camoucat 159 was taken for a beta** and never offered as the newest release. A
  version's newest stable build is now installed, not its newest beta, and old versions stay
  available when many new builds come out.
- **Fixed: `kiwi-fox engine fetch` left Camoucat without a default search engine.** It now
  prepares the engine the same way the app does.
- An old profile with a camera and no microphone no longer shows a warning at each start.
  Kiwi Fox adds the microphone itself.
- Preferences no longer says "signature verified" for Zen, which signs nothing. Its download
  is checked against GitHub's checksum, as before.

## 0.27.1

- **Quitting a browser from Kiwi Fox loses fewer tabs.** Firefox before 163 just ends when
  another program closes it, without saving its tabs a last time, so up to 15 seconds of
  them were lost, and up to a minute in Zen. Every browser that keeps its tabs now saves
  them every 5 seconds. From 163 on, Firefox closes properly and loses nothing.

## 0.27.0

- **Zen Browser is a fifth engine** (`--engine zen`, or Browser in New profile): Firefox's
  engine with Zen's side bar and workspaces, behind the profile's own exit. uBlock Origin
  comes with it. Tabs, workspaces and mods travel in snapshots. Nothing is spoofed.
- `new` names the browser and version it really made the profile with. It said "stock
  Firefox (none installed yet)" for LibreWolf, and with Firefox installed.

## 0.26.1

- Two apps or commands that build the browser image at the same moment no longer both build it:
  the second waits, then finds it current.
- New screenshots for Kiwi Apps, from the current window.

## 0.26.0

- **Camoucat 158 draws serif, monospace and the other generic fonts as Windows does.**
  It loaded its whole font bundle itself, and every generic family then drew in one
  font, which no Windows machine does; a page could see it. 158 profiles now get their
  Windows fonts the way 159 does.
- **A double click on Start browser no longer closes the browser again.** While the
  snapshot folder was looked at, a second click started a second look, whose end
  found the browser up and closed it. The row now says Working… from the first click.
- When the snapshot folder cannot be looked at, the browser still starts, and a note
  says that the folder was not checked.

## 0.25.0

- **Camoufox is called Camoucat in the app, the command and the docs**, as it calls
  itself since December 2026. Profiles, folders and `--engine camoufox` stay as they
  are.

## 0.24.0

- **Tor Browser's open sites and onion-site keys are its own.** It signs in to the
  exit's control port as its profile. Other browsers and boxes on the same exit
  could ask there for both (with kiwi-proxy 0.33).


## 0.23.0

- **Language packs and GPU probe helpers are checked against Mozilla's signature**,
  as Firefox itself is. They were taken as downloaded. A language pack from
  before this is checked at the next start that can reach Mozilla.
- A Camoufox or Camoucat release for which GitHub lists no checksum is not
  installed.
- **`engine check` no longer says "newest" when it reached nobody.** It says so, with
  the time of the last answer, and so does the Engines window. A failed check or
  install ends with an error and is tried again after an hour.
- **A failed engine install leaves the version there as it was**, and two installs at
  once do not share a folder. An engine's archive can change no permissions
  outside its own folder.
- **A snapshot notes the engine version the profile really starts with**, also when
  it comes from a default version. After a restore, Kiwi Fox says when this
  device has only older versions than the profile ran on.
- **The self-check always ends.** It waited for ever when its window was not in front,
  because the browser then keeps its device list back. It takes only its own
  report, not one a page in another browser on the exit sends, and leaves no
  server behind.

## 0.22.0

- **A proxy that is gone never turns into "No proxy".** Editing a profile whose proxy
  was removed preselected no proxy, and saving sent it out directly. It is now
  shown as gone, and nothing is saved before you choose.
- **A snapshot is checked before it moves in:** a newer Kiwi Fox's, another
  profile's, or one that does not read is refused, and the profile here stays as
  it was. An id or an engine version that is a path is never taken.
- **What Kiwi Fox writes into a browser's folder never follows a link** the browser
  put there.
- A line break in a name or a tag cannot add a line to the app-grid entry.
- The question before deleting a profile says how many downloaded files go with it.
- **An interrupted update leaves the program working.** New files are put beside the
  installed ones, tried, and swapped in one step. Before, a full disk or a
  shutdown during an update left a command that did not start.

## 0.21.1

- **Restoring a profile can no longer lose downloads.** If it failed halfway, the
  downloads folder was deleted. It now moves last, and everything goes back to
  where it was when a step fails.
- A restore keeps the files in the browser's own `~/Downloads` too. They are in
  no snapshot, and were deleted with the old copy.

## 0.21.0

- **Camoucat:** Camoufox renamed itself Camoucat (159.0-beta.45, 13 December
  2026), and Kiwi Fox found no new release since. It now fetches and runs
  Camoucat builds as its Camoufox engine; the Camoufox engines you have keep
  working. A download is checked against GitHub's checksum before it is
  unpacked.
- **No profile starts without its fingerprint:** an engine is installed and
  started only if Kiwi Fox can tell it reads the fingerprint (the release
  declares a launch interface Kiwi Fox speaks, the engine reads
  `CAMOU_CONFIG`, and its Windows fonts are found). Otherwise the launch says why and starts nothing;
  `kiwi-fox engine list` shows such an engine as refused.
- Camoucat 159 no longer loads its bundled fonts by itself; Kiwi Fox names the
  Windows font folders for it, so a profile keeps its fonts.
- Camoucat 159's files are packed in a layout Kiwi Fox cannot edit. The tweaks
  are skipped (it no longer needs them), and so is DuckDuckGo as the default
  search: choose the search engine in the browser's settings.
- Camoucat is downloaded for 64-bit ARM too. It is not yet tested on an ARM machine.

## 0.20.0

- **64-bit ARM:** Firefox, Tor Browser and LibreWolf are downloaded for the
  machine's architecture (x86-64 or aarch64); the browser image is built and
  tested on ARM in CI as well. Camoufox is not yet: its project renamed
  itself (Camoucat) and needs its own look first.

- The browser image builds with older Podman too, such as Ubuntu 24.04's 4.9.

- The empty window also names the free plugins not installed (kiwi-proxy 0.31+):
  `kiwi install kiwi-plugin-vpn` for Riseup VPN, `kiwi install kiwi-plugin-tor`
  for Tor.

## 0.19.0

- **With no exit yet, the empty window offers Add a Free Exit** (kiwi-proxy
  0.30+ with its VPN module): a Riseup VPN exit, free, no account.

- `tools/notice-check.sh` checks that the notice bar is still kiwi-template's;
  CI runs it. Workflow actions are pinned to commit SHAs.

- **The window reads in the background:** each refresh reads the profiles
  once and asks podman once which containers run (it was two or three podman
  commands per profile, on the main loop, every 4 seconds). If podman doesn't
  answer, the window keeps showing what it showed.
- Healing a dead tunnel runs one at a time, and waits longer between tries
  while it keeps finding something.
- A launch hands its pre-flight plan to kiwi-proxy (0.30+), which uses it
  instead of starting the provider and checking the exit again.

- **Profile records and settings are private and written whole:** 0600 files
  (0700 for folders Kiwi Fox creates), a unique temporary file beside each,
  then one rename. Folders you already have keep their mode.
- With kiwi-proxy 0.30, no browser is started into a gateway that is not
  ready: the start says why (its resolver did not answer, say).
- **Profiles that do not read are shown, not skipped.** A profile saved with a
  setting no release knows (WebGL `on`, from an early build) is listed as
  **needs review** (`list`, the window's **Needs Your Choice**) and fixed by
  choosing (`kiwi-fox review NAME --webgl …`, or **Use** in the window). The
  original is kept as `profile.json.orig` (0600) before anything is written. A
  record damaged otherwise is named by its id and fields only.
- **A pre-0.4 profile's password is moved, or the move is tried again.** A
  keyring that fails no longer leaves the profile saved as moved without its
  password; it stays as it is until the move works.
- **The browser image is based on Fedora 45**, both its stages. Fedora 43
  reached its end of life on 2 December 2026.

## 0.18.0

- **A notice under the header when the snapshot folder holds newer copies**
  of profiles here, with **Import** and ✕. Import restores them (a profile
  whose browser runs is left alone until it stops) and says when one needs an
  engine this computer lacks. ✕ hides the notice until another newer snapshot
  comes. The bar is kiwi-template's kit notice (kit 0.1.4).
- The installer's closing hint names LibreWolf among the engines to fetch.

## 0.17.0

- **LibreWolf, a fourth engine.** `kiwi-fox engine fetch --engine librewolf`,
  then `new NAME --engine librewolf` (or pick it in **New profile**). It runs
  as it comes, with LibreWolf's own hardening and uBlock Origin; Kiwi Fox
  spoofs nothing. The download is LibreWolf's own Linux build, checked against
  the LibreWolf Maintainers' OpenPGP key, pinned by fingerprint. Checked on
  the VM: it installs, starts, and plays sound.
- **This Computer's Network**, for a profile without a proxy: a switch in
  **Edit…** (`set --host-network on|off`) that puts the browser on your
  computer's own network, so it reaches `localhost` and your LAN, for a
  development server or a router's page. Such a browser is not isolated from
  your network. Checked on the VM: with it on, the browser reaches a server on
  the VM's `localhost`; with it off, it does not.
- For a browser without a proxy that stays sealed and gets kiwi's ad-blocking,
  use kiwi-proxy 0.26.0's new **Direct** exit.

## 0.16.0

- **Sound.** Pages can play audio in every engine: the container gets the
  desktop's audio connection, and the browser image the library for it. A
  **Sound** switch per profile (Edit…, `set --sound on|off`) turns it off.
  Checked on the VM: the desktop's audio server sees Firefox, Tor Browser and
  Camoufox playing. Needs the browser image rebuilt once: **Set up
  environment**; the app now says when the image is from an older version.
- **Tor Browser no longer crashes on a save dialog.** Saving a file or choosing
  the download folder took the browser down: Tor Browser 16 keeps its font
  configuration in `Browser/fonts`, the start script looked in the older place,
  and GTK's file dialog, left without any font, sized itself beyond what a
  window can be. Also fixed by the rebuilt image.
- **Icons of your own**: PNG or SVG files in `~/.config/kiwi-fox/icons/` are
  offered for every profile; a folder button beside the icon opens it.
- `KF_UI_FONT=off` leaves the browser's interface font alone.

## 0.15.0

- **The browser's interface uses the desktop's font size.** In its container
  the browser had no desktop settings, so tabs, menus and the address bar came
  out in GTK's fallback, "Sans 10" (13.3 px). Each start now hands it the
  desktop's interface font and text scaling. Stock Firefox also gets the font's
  files; Camoufox and Tor Browser get the size only, so the font cannot show up
  among the fonts a page can list. Checked on the VM: the interface changed,
  and what a page reads of the system fonts did not (Camoufox 12 px Segoe UI,
  Tor Browser 15 px Arimo, before and after).

## 0.14.2

- **A profile has one icon everywhere.** The list showed Kiwi Fox's icon even
  when the profile had Tor Browser's, Firefox's or the generic one; it now shows
  what the app grid shows. An engine's icon sits on a disc in the profile's
  colour, so coloured Tor Browsers and Firefoxes can be told apart too. The
  icon can be chosen without an app-grid entry.

## 0.14.1

- **The documentation follows the kiwi-docs guide**, so kiwi-network.eu can show
  it: a short README, and pages in `docs/` for installing, using, profiles and
  engines, Camoufox, proxies, isolation, snapshots and development, with the
  detection notes and decisions. No change to the app.

## 0.14.0

- **Each profile has a colour.** Its Kiwi Fox icon, in the list and in its
  app-grid entry, comes in a colour of its own from the kiwi-icons kit (ember,
  ocean, forest, violet, ...), so profiles can be told apart at a glance. A new
  profile gets a colour no other profile has, far apart on the colour wheel from
  the ones before; the profile's dialog has a Colour row to change it. Profiles
  made before keep Kiwi Fox's own colours until you pick one. The kit
  (`kiwi_icon.py`) is copied unchanged from github.com/derlocke-ng/kiwi-icons.

## 0.13.0

- **Location is a per-profile setting, and by default Firefox asks** (New
  profile, Edit, `--location ask|exit`). 0.12 gave every site the exit's
  position without asking; measured since, a browser that grants every site its
  location is rare (amiunique: 0.03% for that permission set, 9.71% with
  "prompt"), and the leak it was meant to prevent does not exist: allowed
  without a spoofed position, a page gets "position unavailable", because the
  browser has no location service to ask (checked on the VM). "The exit's
  location" is still there for whoever wants it.
- **docs/detection-notes.md** has what fingerprint.com's playground and
  amiunique.org saw of Camoufox 158 profiles with different settings, what is
  good and what is not, and corrects an old line: `Math` results differ between
  Linux and Windows.

## 0.12.0

- **A Windows identity behaves like Windows, on Linux too** (Camoufox 158;
  the settings Camoufox's own launcher uses, measured upstream against stock
  Firefox 158 on Windows 11): Math.sin/cos/tan/pow as the Windows CRT computes
  them (checked on the VM: 12 of 12 cases where Linux differs), Windows'
  keyboard tables, middle click, word selection, fullscreen and scrollbars, and
  no IPv6. Older engines ignore what they do not know.
- **Media devices have Windows names after a grant** ("Microphone Array
  (Realtek(R) Audio)"), drawn per profile from Camoufox's catalogue; a sound
  card's microphone and speakers share a group. Before a grant, none, as in
  Firefox. The counts are each profile's own, unchanged.
- **Geolocation is the exit's.** A site that asks gets the coordinates the
  exit was measured at, without a prompt, as for a user who chose "Always
  allow"; never this machine's. The position and the permission come only
  together: an exit not yet measured gives neither. Needs kiwi-proxy 0.20.
- Not needed: Camoufox's `media:spoof_codecs`. The browser already claims
  H.264, HEVC, AV1 and AAC (checked on the VM).

## 0.11.0

- **Preferences behind a gear, a slim menu.** The gear beside the menu opens
  Preferences; the menu keeps **Stop everything** and **About**. Browser engines
  are the Engines page, "Snapshot everything now" is on the Snapshots page, and
  Set up environment, Check environment and Check and repair are on a new
  **Maintenance** page.

## 0.10.8

- **Installing an engine from Preferences → Engines hung the page**: it rebuilt
  itself in a loop and showed the new version only after a restart. The
  background worker's callbacks now run once, whatever they return.

## 0.10.7

- A profile whose browser is open on a VPN exit says "VPN not answering" while
  the VPN server does not answer (Kiwi Proxy 0.18 asks the tunnel itself). The
  tunnel reconnects by itself once the server answers again; nothing leaves
  meanwhile.

## 0.10.6

- A profile on a VPN exit says where it goes ("vpn · 94.16.108.143"), not the
  exit's internal id; other modules' leases by their own word ("port 60001",
  "node 0x…"). A full regression on the VM (snapshots, boxes, containers, Tor
  lists, Tor Browser's control port and New Identity, engine versions) passes
  against kiwi-proxy 0.16.

## 0.10.5

- A profile's DNS line names every service its exit asks, as kiwi-proxy 0.14 can
  ask several ("via the fastest of quad9, mullvad, cloudflare, google"). Checked
  on the VM: a Camoufox profile on a VPN exit loads pages through the VPN.

## 0.10.4

- **Tor Browser in dark.** Its window follows the profile's appearance (the
  desktop's by default), like the other browsers; pages still see light, as in
  every Tor Browser. Edit… shows Appearance for Tor Browser profiles too, and
  `kiwi-fox new --engine torbrowser --appearance` keeps it.
- Preferences → Engines: "157.0.1 · not installed", the middle dot like the other rows.

## 0.10.3

- **New Identity, the circuit display and onion-site keys in Tor Browser.** On a
  Tor exit with kiwi-proxy 0.10's control filter, Tor Browser talks to its own
  Tor through the gateway (TOR_SKIP_LAUNCH, 127.0.0.1:9151) instead of running
  proxy-only; with an older kiwi-proxy it stays proxy-only, as before.

## 0.10.2

- **An icon per profile in the app grid** (Edit… → Its icon, `kiwi-fox set
  --icon`): Kiwi Fox's own, a colored Kiwi Fox (orange to start with; more go into
  `data/profile-icons/kiwi-fox-*.svg`), the icon an installed engine ships (your
  own copy of Firefox's, Camoufox's or Tor Browser's; a copy is kept if the engine
  goes), or the icon theme's generic browser.
- **A Tor exit's Only and Never lists** show wherever a profile names its exit;
  the old single country showed nothing for them.
- DNS reads in words: "names at the exit", "a resolver in the gateway, via
  google", not "remote" and "resolver via google" for an exit that does not use it.

## 0.10.1

- **Tor Browser 16.0.2 was offered and its download was a 404.** A version folder
  on dist.torproject.org need not hold a Linux release; the list now keeps only
  versions whose Linux download is there (16.0.1 today).

## 0.10.0

**Engine versions.**

- **Browser engines** (the menu) lists every version of Camoufox, Firefox and Tor
  Browser: installed or not, which profiles use it, Install and Remove, older
  releases behind an expander, and "Repair search" on a Camoufox build whose
  address bar cannot search. "Look for new versions" asks the publishers now.
- **A version in use cannot be removed**; the dialog names the profiles.
  Installing never removes one.
- **Per profile, Version… in its menu:** a Firefox or Tor Browser profile follows
  the newest installed version or is pinned to one; a Camoufox profile moves to
  another version only when its fingerprint fits it (its user agent moves along).
  Going back is one more click, and the browser is told the downgrade is meant.
- **Preferences → Engines:** when a new version is out (tell me and I install it,
  the default; install it by itself; do nothing), and per engine the version new
  Camoufox profiles get or unpinned profiles use. Kiwi Fox looks once a day.
- **Tor Browser** is never offered below the floor the app enforces, and pinning
  an older one than the newest installed warns that it stands out and misses fixes.
- New Firefox and Tor Browser profiles follow the newest installed version; they
  were pinned to the version of the day before. Existing pins stay as they are.
- Command line: `kiwi-fox engine list --available`, `engine remove`, `engine
  default`, `engine check`, `engine use PROFILE VERSION|newest`, `prefs
  --engine-updates tell|auto|off`.

## 0.9.1

- **Preferences → General, complete:** besides the browser and container, what a
  new profile starts with (engine, and an exit or "Ask every time") and the window
  size with a Reset.
- **Short texts, the rest behind a (?)** that opens the explanation and a link to
  kiwi-network.eu (shared with Kiwi Proxy 0.8.3).
- The menu in the same order as the other two apps, with About Kiwi Fox; the list
  of profiles up to 920 px wide.

## 0.9.0

**The browser and its container, two buttons.** Needs kiwi-proxy 0.8.2.

- **Start browser / Quit browser and Start container / Stop container** on every
  profile, with "browser open · container running" on its row. The container's
  first process is now a small supervisor (the launcher, mounted from the app so
  no image rebuild is needed): it starts the browser, quits it on request, and
  ends with it unless told to keep running. `kiwi-fox up` starts the container
  alone, `kiwi-fox quit` closes the browser, `kiwi-fox list` says open, container
  or stopped.
- **When the browser quits, its container stops**, and lets go of the exit, which
  Kiwi Proxy takes down when nothing else uses it. Preferences → General → "When
  the browser quits" keeps it running instead (`kiwi-fox prefs --keep-container
  on`).
- **The same however it was started.** Before, only `kiwi-fox run --wait` tore
  down: a profile started from the window or the app grid left its container
  exited and its exit up. Every container now gets a watcher, a transient systemd
  user unit, that snapshots the profile when its browser closes and removes the
  container and lets go of the exit when it ends.
- **Repair on start** (Preferences → General, on): leftovers of an unclean
  shutdown are removed, stale locks cleared, running containers given a watcher.
  `kiwi-fox repair` by hand.
- **Check and repair** in the menu: podman's quick storage check, naming every
  broken container and whose it is; Repair removes Kiwi's, and others only when
  you say so.
- **A dead proxy fails at once:** a refused port in under a second, no answer in
  five (it took 37 to 52 seconds). The check is kiwi-proxy 0.8.2's.
- "Open in Kiwi Proxy" in a profile's menu. A restore stops a container that
  runs without its browser first, so it does not keep the replaced folder.
- Preferences has a General page now (Ctrl+,), also without snapshots set up.

## 0.8.0

**Profiles on your other devices.** Profiles go into kiwi-proxy's encrypted
snapshot folder, which your sync client (Nextcloud) carries to your other devices.
Needs kiwi-proxy 0.8.1.

- **What a snapshot holds:** the profile's settings, its fingerprint and its
  browser data — logins, cookies, history, bookmarks, site storage, extensions,
  open tabs, and the database journals an unclean stop leaves. Left out: caches,
  safe-browsing lists, remote settings, crash reports, lock files and the
  downloads. A profile of 243 MB is a 9 MB snapshot.
- **When:** after a profile ran and its browser stopped (the window notices, as do
  `kiwi-fox stop` and `run --wait`; the window catches up on what stopped while it
  was closed), after its settings change, and when asked. Never while it runs.
- **Before it starts:** when the folder holds a newer copy from another device,
  Launch asks: restore and start, start as it is, or cancel; when both changed,
  you choose which wins. The same question comes up in a small window when the
  profile is started from the app grid, and in the terminal for `kiwi-fox run`
  (`--restore` and `--as-is` answer it ahead).
- **In use elsewhere:** a profile open on another device says so in its row and
  asks before it starts here.
- **Restoring:** "In your snapshot folder, not on this device" lists profiles to
  bring here; Snapshots… in a profile's menu shows its history. A profile whose
  exit is not here says to restore that exit in Kiwi Proxy first. A missing engine
  version is offered for install. What was here is kept as a snapshot first.
- **In the app:** Preferences (Ctrl+,) with the Snapshots page, "Snapshot
  everything now", a banner when snapshots are locked, "Use a snapshot folder" on
  a device without profiles.
- **On the command line:** `kiwi-fox snapshot list | now | history | restore |
  forget`; `setup`, `status`, `unlock`, `lock` and `set` are kiwi-proxy's, the same
  folder for every app.

## 0.7.1

- **A bigger window, and the size you leave it at.** The window opened at
  760×620, smaller than its own dialogs (a profile editor is 660×780), so those
  came up squeezed. It now opens at 1040×840, and the size and maximized state
  it has when closed are kept in `config/window.json` for the next start.

## 0.7.0

- **Stock Firefox renders like a Linux desktop.** The browser image's Firefox
  font set was DejaVu alone, so every page asking for Arial, Verdana, Georgia or
  Segoe came out in DejaVu Sans and looked wrong. It now carries Liberation (the
  same metrics as Arial, Times and Courier) and Noto Sans, Serif and Mono, and
  fontconfig's own rules pick them. Camoufox's per-profile fonts are untouched.
  `kiwi-fox setup` rebuilds the image.
- **Where a profile leaves is kiwi-proxy's measurement.** The exit is kiwi-proxy's
  and so is measuring it: a profile's row and details show the exit's own record
  (`kiwi-proxy check`, `up`, a launch, another profile on the same proxy). A
  launch records what it measured on the exit — a provider exit (Tor, Mysterium)
  is measured through the gateway, which the pre-flight could not reach — so both
  apps show the same thing. A profile with no proxy keeps its own record of this
  machine's connection.

## 0.6.2

- Help text and docs still showed `kiwi-fox new … --module tor`, which 0.6.0
  removed: a profile takes one of kiwi-proxy's proxies with `--exit`, and the
  exit on a module is made with `kiwi-proxy add NAME --module tor --country de`.
  `kiwi-fox module countries tor` lists where a module can exit (kiwi-proxy 0.4).

## 0.6.1

- The tag-grouping helper lives in the store, not the GTK window module, so
  the unit tests run without GTK again (0.6.0's CI test job failed on it;
  nothing in the app changed).

## 0.6.0

The window shows up as the profile, proxies are kiwi-proxy's alone, and tags.

- **The running browser shows the profile's name and icon.** The window used to
  announce itself as `camoufox`, which no entry matches, so the dock showed a
  blank. The browser now starts with `--name` (Wayland app id) and `--class`
  (X11 class) set to the profile's own entry id when it has one, else to Kiwi
  Fox's, measured on the engine itself. Profile entries carry the matching
  `StartupWMClass`.
- **kiwi-fox makes no proxies.** `new` takes `--exit PROXY` or `--no-proxy`,
  nothing else; an endpoint given to it is answered with the `kiwi-proxy add`
  to run. `--module`, `--lease`, `--dns-mode` and `--upstream` are gone from
  `new`. The GUI's picker lost Add and Edit and gained **Open Kiwi Proxy** and
  a refresh. Exits 0.3 registered under a profile's id still go with their
  last profile.
- **Tags.** `--tag` on `new` and `set` (repeatable or comma-separated),
  `--untag`, `--no-tags`; `list --tag` filters and `--by-tag` groups; `show`
  prints them. The GUI groups the list by each profile's first tag, with the
  untagged last, shows the rest on the row, and both dialogs have a Tags row.
  A profile's desktop entry lists its tags as keywords.
- **The Firefox engine downloads again.** `engine fetch --engine firefox`
  failed with "SHA-512 did not match": the checksum was looked up by file name
  in Mozilla's SHA512SUMS, which lists that name once per locale and
  architecture, so the en-US x86_64 tarball was checked against an aarch64
  Acholi build. It is looked up by its full path now.

## 0.5.0

Kiwi Fox in the app grid, and its profiles too.

- **The window has its icon again.** GNOME matches a window to its entry by the
  app-id; ours was `dev.kiwinetwork.KiwiFox` beside a `kiwi-fox.desktop`, so the
  shell showed a blank icon and no name. The id is `eu.kiwinetwork.KiwiFox` now,
  like the other kiwi apps; the entry and the icon are named after it; the
  install writes the launcher's absolute path into `Exec` and removes the old
  file names. The app is **Kiwi Fox** in the grid, the title and About — the
  command keeps its dash, the app does not.
- **A profile can be in the app grid.** `--desktop-entry` on `new` or `set`
  (`--no-desktop-entry` takes it away), or the "Show in the app grid" switch in
  the GUI, writes a desktop entry of its own: the profile's name, the Kiwi Fox
  icon, `kiwi-fox run <id>`, and a Stop action. The store keeps it in line — a
  rename rewrites it, deleting the profile removes it — and `kiwi-fox desktop
  sync` rewrites every entry, which the install runs so a moved launcher is
  followed. An uninstall removes them all.

## 0.4.0

A proxy is defined once, in kiwi-proxy, and shared.

- **A profile references a kiwi-proxy exit** instead of owning one. Define the
  proxy in kiwi-proxy — `kiwi-proxy add kiwi-master-tor socks5://10.8.0.1:9050
  --dns remote`, or the Kiwi-Proxy app — and put profiles on it: `kiwi-fox new
  work --exit kiwi-master-tor`, or the GUI's Proxy picker, which lists
  kiwi-proxy's exits and opens kiwi-proxy's own editor for a new one. Profiles on
  one proxy share its gateway. Ad-blocking, DNS mode and credentials are the
  proxy's; a change there reaches every profile on it at the next launch.
- **No proxy at all** is a choice: `--no-proxy`, or the picker's first entry. The
  browser then runs on this machine's own connection with no proxy configured,
  in a network namespace of its own, nothing sealed. Not for Tor Browser, and
  not for `selfcheck`.
- **The shortcuts stay.** `kiwi-fox new NAME ENDPOINT` and `new NAME --module
  tor` make the proxy in kiwi-proxy, named after the profile. It goes with its
  last profile when kiwi-fox made it, and stays when you did.
- **Profiles from 0.3 migrate on first sight.** Each keeps the exit that was
  registered under its own id, so gateway names and Tor circuits are unchanged;
  its password moves into kiwi-proxy's secret store. Several profiles on the
  same upstream can be merged by hand: `kiwi-fox set NAME --exit OTHER`, then
  `kiwi-proxy rm` the spare.
- `kiwi-fox set` takes `--exit` and `--no-proxy`; its `--endpoint`, `--dns-mode`
  and `--upstream` are gone (they are `kiwi-proxy set`'s). On `new`, `--dns-mode`
  and `--upstream` describe a proxy made there. `list` and the GUI name the
  proxy; `show` says what is behind it.
- Tor Browser is held to an exit on the tor module that passes SOCKS auth
  through, which kiwi-proxy 0.3 makes the default; a Camoufox profile can share
  that exit.
- Needs kiwi-proxy 0.3.0 (ad-blocking in remote DNS mode, the passthrough
  default); `kiwi update` brings both.

## 0.3.2

The browser image builds again.

- **`kiwi-fox setup` failed on Fedora 43** at the step that gives the Firefox
  engine its fonts. It globbed `/usr/share/fonts/google-noto-emoji*`, but the
  package is `google-noto-color-emoji-fonts` and its directory is named after it,
  so the copy failed and `2>/dev/null` hid why. The font files now come from the
  packages' own file lists, whatever the directories are called. Built and
  checked on a desktop; nothing in CI builds this image.
- Needs kiwi-proxy 0.2.1: before it no gateway could start, so no profile could
  launch even with the image built. `kiwi update` brings both.

## 0.3.1

The GUI and the texts catch up with 0.3.0.

- **GUI for every engine and exit.** New profile chooses the browser — Camoufox,
  Firefox or Tor Browser — and the exit: an endpoint, or an installed provider
  module with its country and lease. The Windows identity and graphics sections
  are Camoufox's; Tor Browser is held to the tor module.
- **Firefox and Tor Browser profiles open in the GUI.** Details and Edit raised
  "has no fingerprint" for them. Rows now say which browser and exit ("Tor
  Browser · tor · DE"), and Duplicate keeps both.
- **Browser engines** in the menu downloads and updates Firefox and Tor Browser
  (signature-verified) and sets Camoufox up.
- The environment check names the engines and modules the profiles need, and no
  longer fails silently on a machine without podman.
- **`kiwi-fox set` works on Firefox and Tor Browser profiles** (name, endpoint,
  DNS, appearance); it loaded a fingerprint first. `webgl`, `fonts`, `selfcheck`
  and `compare` say they are about Camoufox's Windows machine instead of "has no
  fingerprint".
- A missing Firefox or Tor Browser is a plain error with the right
  `kiwi-fox engine fetch … --engine …`, not a traceback or the wrong command.
- Texts: the install message, `setup`/`list`/`new` help and hints, the README,
  the desktop entry and the About dialog describe three engines, provider modules
  and kiwi-proxy. `kiwi-fox list` shows the browser.
- New screenshots (`make screenshots` renders them from the GUI), and the GUI tests
  run in CI.

## 0.3.0

The proxy engine is its own app now: [kiwi-proxy](https://github.com/derlocke-ng/kiwi-proxy).
kiwi-fox keeps everything browser-shaped and drives kiwi-proxy for the network
half, which kiwi-pentesting, applications on the host and kiwi-server machines can
use too.

- **kiwi-proxy.** The gateway (the sealed namespace, its credential forwarder and
  resolver), the provider modules and the DNS data moved there, with their tests.
  `kiwi install kiwi-fox` brings it along (`DEPENDS=kiwi-proxy`), `kiwi-fox setup`
  runs its setup, and `kiwi-fox module …` is `kiwi-proxy module …`.
- **One exit per profile.** Every profile is a kiwi-proxy exit under the profile's
  own id, so the gateway (`kf-gw-…`), the Tor circuit token and the labels
  kiwi-pentesting looks for are unchanged. `kiwi-proxy list` shows every
  identity; `kiwi-proxy set` edits its endpoint or DNS and kiwi-fox picks that up.
  Profiles from 0.2 get their exit at `kiwi-fox setup` or their next launch.
- **Shared gateways.** Closing a window releases the gateway instead of removing
  it, so a pentest tool or a `kiwi-proxy up` of the same identity keeps its
  connection; a second launch joins a gateway already up for the identity.
  Deleting a profile takes its gateway down.
- **Tor Browser engine.** `--engine torbrowser`: the unmodified bundle through the
  tor module, Whonix-style — no bundled tor (`TOR_PROVIDER=none`), its own uniform
  fingerprint, a circuit per site through the forwarder's passthrough mode, DNS at
  the exit for `.onion`. The download is verified with gpgv against the Tor
  Browser Developers' key, pinned by fingerprint. Any exit but the tor module is
  refused.

Upgrading: kiwi-proxy takes over the DNS data kiwi-fox had downloaded, and
kiwi-fox's own blocklist timer is removed (kiwi-proxy's replaces it). Provider
modules install into kiwi-proxy's directory from their 0.2.0 releases; until a
module is updated, a launch that needs it says which app to update. Run
`kiwi-fox setup` once after updating.

## Earlier

0.2.0 added the stock Firefox engine, 0.1.4 exits from provider modules. See the
[releases](https://github.com/derlocke-ng/kiwi-fox/releases).
