#!/usr/bin/env bash
# install.sh — kiwi-fox, installed by `kiwi` (see kiwi.manifest)
#
# User scope only: rootless podman needs no root, so a plain user install is
# fully functional and nothing outside $HOME is ever written.
#
#   KIWI_SCOPE  user        KIWI_PREFIX  ~/.local
#   KIWI_ACTION install|update|uninstall
#   KIWI_GUI    0 on a headless machine
#   KIWI_PURGE  1 only when the user asked for --purge
set -euo pipefail

KIWI_SCOPE="${KIWI_SCOPE:-user}"
KIWI_PREFIX="${KIWI_PREFIX:-$HOME/.local}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP=kiwi-fox
DESKTOP_ID=eu.kiwinetwork.KiwiFox   # the GTK application id: entry and icon carry it
LIBDIR="$KIWI_PREFIX/lib/$APP"
# The proxy engine: gateways, providers, DNS. A separate kiwi app (DEPENDS),
# whose package the launchers put on the path.
PROXY_LIB="$KIWI_PREFIX/lib/kiwi-proxy"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/$APP"
UNITDIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

if [[ "$KIWI_SCOPE" != user ]]; then
    echo "install.sh: $APP is user-scope only; nothing to do for scope '$KIWI_SCOPE'"
    exit 0
fi

# The launcher's icon is replaced on update (it comes from kiwi-icons), and an
# icon-theme.cache that predates it keeps the old one in the app grid until the
# cache is rebuilt — the same refresh kiwi-updater does for its own icon.
# kiwi-fox refreshed DNS blocklists itself until 0.3.0; kiwi-proxy's timer
# does it now, so the old units go.
retire_blocklist_timer() {
    [[ -e "$UNITDIR/$APP-blocklists.timer" || -e "$UNITDIR/$APP-blocklists.service" ]] || return 0
    systemctl --user disable --now "$APP-blocklists.timer" 2>/dev/null || true
    rm -f "$UNITDIR/$APP-blocklists."{service,timer}
    systemctl --user daemon-reload 2>/dev/null || true
}

refresh_desktop_caches() {
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -qtf "$KIWI_PREFIX/share/icons/hicolor" 2>/dev/null || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q "$KIWI_PREFIX/share/applications" 2>/dev/null || true
    fi
}

# An update never touches the files that run: the new ones are put beside them, tried,
# and take their place in one step. Whatever stops it before that (a full disk, a
# shutdown) leaves the installed version as it was. The same in kiwi-proxy, kiwi-fox
# and kiwi-custodia.
stage() {
    if [[ ! -e "$LIBDIR" && -d "$LIBDIR.old" ]]; then
        mv -T "$LIBDIR.old" "$LIBDIR"   # an update that ended between the two moves below
    fi
    rm -rf "$LIBDIR.old" "$LIBDIR".new.*
    NEW="$LIBDIR.new.$$"
    trap 'rm -rf "$NEW"' EXIT
    mkdir -p "$NEW" "$KIWI_PREFIX/bin"
}

starts() { # libdir module -> does the program there answer?
    PYTHONPATH="$1:${PROXY_LIB:-$1}" python3 -B -m "$2" --version >/dev/null 2>&1
}

activate() { # module
    if [[ -d "$LIBDIR" ]] && starts "$LIBDIR" "$1" && ! starts "$NEW" "$1"; then
        echo "install.sh: the new version does not start here; the installed one stays:" >&2
        PYTHONPATH="$NEW:${PROXY_LIB:-$NEW}" python3 -B -m "$1" --version 2>&1 | tail -3 >&2
        exit 1
    fi
    if [[ ! -e "$LIBDIR" ]]; then
        mv -T "$NEW" "$LIBDIR"
    elif ! mv -T --exchange "$NEW" "$LIBDIR" 2>/dev/null; then   # coreutils 9.5 and later
        mv -T "$LIBDIR" "$LIBDIR.old"
        mv -T "$NEW" "$LIBDIR"
        rm -rf "$LIBDIR.old"
    fi
    rm -rf "$NEW"   # after an exchange: the version before
}

put() { # file mode -> stdin into the file, in one step
    cat > "$1.new.$$"
    chmod "$2" "$1.new.$$"
    mv -T "$1.new.$$" "$1"
}

do_install() {
    stage
    cp -r "$SRC/src/kiwi_fox" "$NEW/kiwi_fox"
    cp -r "$SRC/containers" "$NEW/containers"
    # the icons a profile's app-grid entry can pick (colored Kiwi Fox variants)
    mkdir -p "$NEW/data"
    cp -r "$SRC/data/profile-icons" "$NEW/data/profile-icons"
    activate kiwi_fox

    put "$KIWI_PREFIX/bin/$APP" 755 <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$LIBDIR:$PROXY_LIB\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m kiwi_fox "\$@"
EOF

    if [[ "${KIWI_GUI:-1}" == 1 ]]; then
        put "$KIWI_PREFIX/bin/$APP-gui" 755 <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$LIBDIR:$PROXY_LIB\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m kiwi_fox.ui "\$@"
EOF
        # Entry and icon are named after the GTK application id, so GNOME links
        # the window to them; Exec is the launcher's absolute path, as the app
        # grid may not have ~/.local/bin on its PATH.
        mkdir -p "$KIWI_PREFIX/share/applications"
        sed "s|^Exec=.*|Exec=$KIWI_PREFIX/bin/$APP-gui|" "$SRC/data/$DESKTOP_ID.desktop" \
            > "$KIWI_PREFIX/share/applications/$DESKTOP_ID.desktop"
        install -Dm644 "$SRC/data/$DESKTOP_ID.svg" \
            "$KIWI_PREFIX/share/icons/hicolor/scalable/apps/$DESKTOP_ID.svg" 2>/dev/null || true
        rm -f "$KIWI_PREFIX/share/applications/$APP.desktop" \
            "$KIWI_PREFIX/share/icons/hicolor/scalable/apps/$APP.svg"   # the names before 0.5.0
        refresh_desktop_caches
        # The profiles' own entries (those that have one) follow this install:
        # their Exec names this launcher.
        "$KIWI_PREFIX/bin/$APP" desktop sync >/dev/null 2>&1 || true
    fi

    # Images and the engine are NOT built or downloaded here: that is slow,
    # needs network at the wrong moment, and belongs to first run.
    retire_blocklist_timer

    if [[ ! -f "$PROXY_LIB/kiwi_proxy/gateway.py" ]]; then
        echo "note: kiwi-proxy is not installed at $PROXY_LIB — $APP needs it:"
        echo "    kiwi install kiwi-proxy"
    fi

    echo "installed $APP to $KIWI_PREFIX"
    echo
    echo "First run:  $APP setup"
    echo "  the browser image and Camoufox (~1.3 GB), then kiwi-proxy's setup: the"
    echo "  gateway image, DNS data and the images of any provider modules"
    echo
    if [[ "${KIWI_GUI:-1}" == 1 ]]; then
        echo "Then create a profile in Kiwi Fox (app grid, or $APP-gui), or here:"
    else
        echo "Then create a profile:"
    fi
    echo "  kiwi-proxy add work socks5://user:pass@host:port   a proxy, in kiwi-proxy (or its app)"
    echo "  $APP new work --exit work                        Camoufox, a Windows 11 identity, on it"
    echo "  $APP new plain --exit work --engine firefox      stock Firefox"
    echo "  $APP new anon --exit tor-de --engine torbrowser  Tor Browser, on a tor-module proxy"
    echo "  $APP new bare --no-proxy                         this machine's own connection"
    echo
    echo "Other engines:          $APP engine fetch --engine firefox   (or librewolf, zen, torbrowser)"
    echo "Provider modules:       kiwi install kiwi-plugin-tor   (or -vpn, -9proxy, -myst)"
}

do_update() { do_install; }

# The proxies kiwi-fox made as shortcuts (owner kiwi-fox) and their gateways;
# the user's own exits stay. Only with --purge, with the identities.
purge_exits() {
    [[ -f "$PROXY_LIB/kiwi_proxy/exits.py" ]] || return 0
    PYTHONPATH="$PROXY_LIB" python3 - <<'EOF' || true
from kiwi_proxy import exits, gateway

for ex in exits.list_exits():
    if ex.owner == "kiwi-fox":
        gateway.down(ex.id)
        exits.delete(ex.id)
EOF
}

do_uninstall() {
    local purge=0
    [[ "${KIWI_PURGE:-0}" == 1 || "${2:-}" == --purge ]] && purge=1
    # While the command still exists: close every window, release its gateway.
    "$KIWI_PREFIX/bin/$APP" stop >/dev/null 2>&1 || true
    retire_blocklist_timer
    rm -f "$KIWI_PREFIX/bin/$APP" "$KIWI_PREFIX/bin/$APP-gui"
    rm -f "$KIWI_PREFIX/share/applications/$DESKTOP_ID.desktop" \
        "$KIWI_PREFIX/share/applications/$APP.desktop"
    # The profiles' entries would launch a command that is gone.
    rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/$DESKTOP_ID.profile-"*.desktop
    rm -f "$KIWI_PREFIX/share/icons/hicolor/scalable/apps/$DESKTOP_ID.svg" \
        "$KIWI_PREFIX/share/icons/hicolor/scalable/apps/$APP.svg"
    refresh_desktop_caches
    rm -rf "$LIBDIR"

    # An ordinary uninstall leaves profiles, fingerprints and their exits alone,
    # so reinstalling resumes where you left off. --purge deletes identities
    # that cannot be regenerated.
    if (( purge )); then
        echo "purging $DATA — profiles and their identities are being deleted"
        purge_exits
        rm -rf "$DATA"
    else
        echo "kept $DATA (pass --purge to remove profiles and identities)"
    fi
    echo "uninstalled $APP"
}

case "${1:-install}" in
    install)   do_install ;;
    update)    do_update ;;
    uninstall) do_uninstall "$@" ;;
    *) echo "usage: $0 install|update|uninstall [--purge]" >&2; exit 1 ;;
esac
