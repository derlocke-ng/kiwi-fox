# Browser engines

A profile runs one of five browsers, which kiwi-fox calls **engines**. You
choose the engine when you create the profile, and it stays fixed after that,
because the browser data of one engine cannot be carried into another. This
page says what each engine shows a page, how kiwi-fox downloads and checks it,
and how you manage its versions.

| Engine | What a page sees |
|---|---|
| `camoufox` (the default) | An ordinary Windows 11 machine with its own region. The values are spoofed, fit together and stay the same from one session to the next. |
| `firefox` | Stock Mozilla Firefox, which spoofs nothing. A page sees this machine's own values. |
| `librewolf` | LibreWolf as it comes: Firefox with LibreWolf's own hardening, and uBlock Origin. kiwi-fox spoofs nothing. |
| `zen` | Zen Browser: Firefox's engine in Zen's own interface. A page sees an ordinary Linux Firefox with this machine's own values. |
| `torbrowser` | The unmodified Tor Browser with its own uniform fingerprint, through an exit on the Tor network. |

Every engine runs in the same kind of container and through the same gateway,
as [Isolation and its limits](isolation.md) describes. Every engine is mounted
read-only into the container, so a profile cannot change it.

## Install an engine

```bash
kiwi-fox engine fetch                       # Camoucat, the newest release
kiwi-fox engine fetch --engine firefox      # Mozilla's Firefox
kiwi-fox engine fetch --engine librewolf    # LibreWolf
kiwi-fox engine fetch --engine zen          # Zen Browser
kiwi-fox engine fetch --engine torbrowser   # Tor Browser
kiwi-fox engine list                        # what is installed, and where
```

`kiwi-fox setup` installs Camoucat. The other engines are installed only
when you ask for them. Engines are kept in
`~/.local/share/kiwi-fox/engines/`, one folder per engine and version. In the
app, the **Engines** page of Preferences lists every version of each engine, with
Install and Remove. The downloaded archive is deleted once the engine is installed.

## Camoucat

[Camoucat](https://github.com/daijro/camoucat), called Camoufox until December 2026, is a Firefox build that can
report spoofed values to a page. A Camoucat profile uses this to claim a
Windows 11 machine; [The Camoucat identity](camoufox.md) describes what it
claims and how you change it.

In December 2026 the project renamed itself Camoucat. Its releases from
159.0-beta.45 on are called Camoucat, and their browser program is `camoucat`
instead of `camoufox`. kiwi-fox installs and runs both as its Camoucat
engine; an engine you installed before the rename keeps working.

kiwi-fox downloads the engine from the project's releases on GitHub and
compares the download with the SHA-256 checksum GitHub lists for it. A
download that does not match is deleted, and a release without a checksum is
not installed. **Known gap:** the project signs no releases, so kiwi-fox can
check only the checksum.

A Camoucat profile never starts without its fingerprint. kiwi-fox installs and
starts an engine only if it can tell that the engine reads the fingerprint:
the release must declare a launch interface that kiwi-fox knows (the
`interface` field of the release's `manifest.json`), the engine must read the
`CAMOU_CONFIG` variables that carry the fingerprint, and kiwi-fox must find the
engine's Windows fonts. If one of these is not the case, the launch stops with the reason, and `kiwi-fox engine list` shows the
engine as refused.

After a download, kiwi-fox adjusts the build so that it behaves like stock
Firefox. It reverts these changes of Camoucat's and keeps a backup of every
file it edits:

| Tweak | What it restores |
|---|---|
| `search` | Search from the address bar. |
| `chrome` | Firefox's own tab bar, toolbar and window controls. |
| `window-rounding` | A window that can be maximised normally. |
| `policies` | DuckDuckGo as a search engine, and hardware acceleration. |
| `urlbar-tips` | The address bar's tips. |

Camoucat 159 no longer contains the changes that these tweaks revert, so there
is nothing to restore. **Known gap:** it packs its files in a layout that
kiwi-fox cannot edit, so kiwi-fox reports the tweaks as skipped, and it cannot
set DuckDuckGo as the default search. You can choose the search engine in the
browser's settings.

For the other builds it also sets DuckDuckGo as the default search. It adds
Firefox's GPU probe
helpers, which the [hardware rendering check](install.md#hardware-rendering)
uses. They come from Mozilla's own Firefox download, whose signature is
checked. These commands show or change that state:

```bash
kiwi-fox engine tweaks              # which tweaks are applied
kiwi-fox engine tweak --all         # apply them (setup does this)
kiwi-fox engine restore             # put every backed-up original back
kiwi-fox engine repair              # re-enable search in the address bar only
kiwi-fox engine default-search ddg  # another default search; --list shows the ids
kiwi-fox engine helpers             # add the GPU probe helpers; --remove takes them out
```

## Firefox

The `firefox` engine is Mozilla's own build, for when you want an ordinary
Firefox through an isolated exit rather than a disguise. It sets no
fingerprint. A page sees this machine's real values, so nothing is faked and
nothing can contradict a claim.

- kiwi-fox downloads the en-US x86_64 build from `archive.mozilla.org` and
  checks it the way Mozilla documents: the signature over `SHA512SUMS` against
  Mozilla's release key, which kiwi-fox has pinned, then the SHA-512 of the
  download.
- Firefox's own updates are turned off. You update it with
  `kiwi-fox engine fetch --engine firefox`.
- The browser does not offer a page your host addresses as WebRTC candidates,
  so a page cannot read them around the proxy.
- It renders with its own fonts from the browser image (Liberation and Noto),
  so pages that ask for Arial or Times get a font with the same metrics.

```bash
kiwi-fox new plain --exit work --engine firefox
kiwi-fox run plain
```

The identity options of `new` (`--card`, `--form`, `--seed` and the others)
are refused for a Firefox profile. You can change its name, exit, appearance,
icon, tags and app-grid entry with `kiwi-fox set`.

## LibreWolf

The `librewolf` engine is [LibreWolf](https://librewolf.net), a Firefox build
with privacy settings turned on and telemetry taken out. kiwi-fox runs it as it
comes: what a page sees is decided by LibreWolf's own settings (its
`librewolf.cfg`), such as fingerprinting resistance, and it brings uBlock
Origin. Like Firefox, it sets no fingerprint of kiwi-fox's, so the identity
options of `new` are refused.

- kiwi-fox downloads LibreWolf's own Linux build (x86_64), listed by its
  releases on Codeberg and served from `dl.librewolf.net`, and checks its
  OpenPGP signature with `gpgv`. The key is the LibreWolf Maintainers' key,
  pinned by fingerprint and fetched from `keys.openpgp.org`.
- LibreWolf's own updates are off. You update it with
  `kiwi-fox engine fetch --engine librewolf`.
- Its versions look like `160.0.1-1`: Firefox's version, then LibreWolf's
  build number.

```bash
kiwi-fox engine fetch --engine librewolf
kiwi-fox new wolf --exit work --engine librewolf
kiwi-fox run wolf
```

## Zen

The `zen` engine is [Zen Browser](https://zen-browser.app): Firefox's engine in an
interface of its own, with the tabs in a side bar, workspaces and split view. A
page sees an ordinary Linux Firefox and this machine's own values; kiwi-fox spoofs
nothing, so the identity options of `new` are refused. The side bar makes the page
narrower than in Firefox, which a page can measure.

- kiwi-fox downloads Zen's own Linux build from its releases on GitHub and compares
  it with the SHA-256 checksum GitHub lists for it. A download that does not match
  is deleted, and a release without a checksum is not installed. **Known gap:** the
  project signs no releases, so kiwi-fox can check only the checksum.
- uBlock Origin is installed when the profile first starts, through the profile's
  own exit. You can turn it off in Zen.
- Zen's own updates are off. You update it with
  `kiwi-fox engine fetch --engine zen`.
- Workspaces, tabs and mods are part of the profile, so a
  [snapshot](snapshots.md) brings them to your other devices.
- Zen has no DRM licence, so services such as Netflix do not play in it.
- Zen does not open an address it is given at the start, so `run --url` has no
  effect with it.
- Its versions look like `1.27.1b`. They are Zen's own numbers, not Firefox's.

```bash
kiwi-fox engine fetch --engine zen
kiwi-fox new calm --exit work --engine zen
kiwi-fox run calm
```

## Tor Browser

The `torbrowser` engine is the unmodified Tor Browser bundle, connected
through an exit on kiwi-proxy's tor module. It keeps Tor Browser's own uniform
fingerprint, which is the same for every Tor Browser user.

```bash
kiwi install kiwi-plugin-tor
kiwi-fox engine fetch --engine torbrowser
kiwi-proxy add tor-de --module tor --country de
kiwi-fox new anon --engine torbrowser --exit tor-de
kiwi-fox run anon
```

- **It runs without a Tor of its own.** As in Whonix, the browser's bundled
  Tor is not started. The browser connects to the gateway, whose only route is
  the tor module.
- **One circuit per site.** Tor Browser keys a circuit (a path through the Tor
  network) to each first-party site with its SOCKS credentials. The gateway
  passes these credentials through to Tor, so sites stay on separate circuits.
- **New Identity and the circuit display work.** With kiwi-proxy 0.10 or
  newer, the browser reaches the exit's Tor control port through a filter in
  the gateway. With an older kiwi-proxy, it runs without a control port.
  It signs in there as its profile, so nothing else on the exit can ask for its
  open sites or its onion-site keys.
- **DNS is resolved at the exit**, so `.onion` addresses work.
- **It needs a Tor exit that passes SOCKS credentials through.** kiwi-proxy
  makes new Tor exits like that by default. A Tor Browser profile cannot run
  without a proxy or on another kind of exit. If you hold a Tor exit to a few
  countries or relays, `new` warns that this makes you stand out among Tor
  users.
- **The download is verified** with `gpgv` against the Tor Browser
  Developers' signing key, which kiwi-fox has pinned by fingerprint. Versions
  older than 15.0 are refused. kiwi-fox adds one empty marker file to the
  bundle, so that Tor Browser keeps its profile outside the read-only mount;
  it changes nothing else.
- **Pages always see light mode**, as in every Tor Browser. The window itself
  follows the profile's appearance.

## Versions

A Camoucat profile is tied to the Camoucat version it was created with,
because its fingerprint (for example its user agent) is made for that version.
A Firefox, LibreWolf, Zen or Tor Browser profile follows the engine's default version, or the
newest installed one when no default is set, unless you pin it to a version.

```bash
kiwi-fox engine list --available            # every release, installed or not, and who uses it
kiwi-fox engine use shop 158.0.1            # move a Camoucat profile to another version
kiwi-fox engine use plain 147.0             # pin a Firefox or Tor Browser profile
kiwi-fox engine use plain newest            # let it follow the newest again
kiwi-fox engine default 158.0.1             # the version new Camoucat profiles get
kiwi-fox engine default newest --engine firefox
kiwi-fox engine remove 152.0.4              # remove a version no profile uses
```

- `engine use` moves a Camoucat profile only when its fingerprint fits the
  other version, and its user agent moves with it.
- A version that a profile uses cannot be removed; the error names the
  profiles.
- Pinning a Tor Browser profile to an older version than the newest installed
  warns you that it stands out and misses security fixes.

In the app, **Edit**, Browser, **Change Version…** does the same as `engine use`. It
also offers the newest release, and downloads it when you choose it. Preferences,
**Engines** lists every version, with **Install** and **Remove**.

When you start a profile whose version is not installed, the app offers to install it.
For a Camoucat profile it also offers a newer installed version, if the profile's
fingerprint fits it.

Most Camoucat versions have several builds, and many of those are betas. kiwi-fox
installs the newest stable build of a version, and a beta only when there is no other or
when you pass `--prerelease`.

## New releases

kiwi-fox looks for new releases of the engines you use at most once a day.
What it does then is a preference:

| `kiwi-fox prefs --engine-updates` | In the app | What happens |
|---|---|---|
| `tell` (the default) | Tell me, and I install it | It says that a release is out. |
| `auto` | Install it by itself | It installs the release. |
| `off` | Do nothing | Nothing. |

`kiwi-fox engine check` looks now. When a publisher cannot be reached, it says
so and when it last had an answer, and ends with an error; kiwi-fox asks again
after an hour. Installing a release never removes an older
version, and an installed release does not move a Camoucat profile to it.
