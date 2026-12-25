#!/bin/sh
# step_root.sh STEP ARG... -- the root half of a step a person started from its row in home (src/system.sh system_step).
# sudo runs it from the step's terminal window, with no terminal of its own: its output is a file the window shows.
# Closing the window cuts nothing in half: the hangup and the keys that stop a program are ignored here, and what
# this starts ignores them too. Every argument is a word the provider wrote from the code and the distro files: a
# package manager, an init system, package and service names. Nothing here is asked of a person.
# A line that starts with @ is a key the window says in the person's language; every other line is a program's own.
# SPARK_SHELL_ROOT (the tests) prefixes every system path; sudo clears it on a machine.
trap '' HUP INT QUIT TERM
set -u
umask 022
R=${SPARK_SHELL_ROOT:-}
key() { printf '@%s\n' "$*"; }
word() {   # word VALUE... -- each a plain word, or the step ends here before anything is done
    for _w in "$@"; do case $_w in ''|-*|*[!A-Za-z0-9._+-]*) key bad-argument; exit 2 ;; esac; done
}
installs() {   # installs PM PACKAGE... -- the manager's own way, no recommended package more: each is a program and maybe a listener
    _ipm=$1; shift
    key installing "$*"
    case $_ipm in
        apt) apt-get update -qq && env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "$@" ;;
        pacman) pacman -S --needed --noconfirm "$@" ;;
        xbps) xbps-install -Sy "$@" ;;
        dnf) dnf install -y --setopt=install_weak_deps=False "$@" ;;
        zypper) zypper --non-interactive install --no-recommends "$@" ;;
        *) key bad-argument; return 2 ;;
    esac
}
starts() {   # starts INIT SERVICE -- on now and at every start
    key starting "$2"
    case $1 in
        systemd) systemctl enable --now "$2" ;;
        runit) [ -d "$R/etc/sv/$2" ] || { key no-service "$2"; return 1; }
            mkdir -p "$R/var/service" && { [ -e "$R/var/service/$2" ] || ln -s "/etc/sv/$2" "$R/var/service/$2"; } || return 1
            # runsvdir takes a new link within seconds: sv answers only once its supervise folder is there
            _st=0; until [ -e "$R/etc/sv/$2/supervise/control" ]; do [ "$_st" -lt "${STEP_RUNIT:-10}" ] || break; sleep 1; _st=$((_st + 1)); done
            sv up "$R/var/service/$2" ;;
        *) key bad-argument; return 2 ;;
    esac
}
stops() {   # stops INIT SERVICE -- off now and at every start; nothing when it is not there
    case $1 in
        systemd) systemctl disable --now "$2" >/dev/null 2>&1 || : ;;
        runit) [ ! -e "$R/var/service/$2" ] || { sv down "$R/var/service/$2" >/dev/null 2>&1 || :; rm -f "$R/var/service/$2"; } ;;
    esac
}
net_now() {   # net_now NAME -> what the step must not lose, a line each: a wired link's address, the default route, NAME resolving
    for _d in "${SPARK_SHELL_SYS:-/sys}"/class/net/*; do
        [ -e "$_d/device" ] && [ ! -d "$_d/wireless" ] && [ "$(cat "$_d/type" 2>/dev/null)" = 1 ] || continue
        LC_ALL=C ip -o addr show dev "${_d##*/}" scope global 2>/dev/null | awk '{ print "address", $2, $4 }'
    done
    LC_ALL=C ip route show default 2>/dev/null | awk '$1 == "default" { print "route", $3, $5; exit }'
    ! getent hosts "$1" >/dev/null 2>&1 || echo "names $1"
}
net_lost() { printf '%s\n' "$1" | while IFS= read -r _l; do [ -z "$_l" ] || printf '%s\n' "$2" | grep -qxF -- "$_l" || printf '%s\n' "$_l"; done; }   # net_lost BEFORE AFTER -> the lines of BEFORE that AFTER lacks
net_said() { printf '%s\n' "$1" | while read -r _k _a _b; do case $_k in address) key lost-address "$_a $_b" ;; route) key lost-route "$_a" ;; names) key lost-names "$_a" ;; esac; done; }
WIRED=$R/etc/NetworkManager/conf.d/spark-shell-wired.conf   # ours: wired links stay with what holds them
wifi_setting() {   # -> the file that already sets unmanaged-devices, ours aside
    for _f in "$R/etc/NetworkManager/NetworkManager.conf" "$R"/etc/NetworkManager/conf.d/*.conf; do
        [ -f "$_f" ] && [ "$_f" != "$WIRED" ] || continue
        ! grep -q '^[[:space:]]*unmanaged-devices[[:space:]]*=' "$_f" || { printf '%s\n' "$_f"; return 0; }
    done
    return 1
}
RESOLV=$R/etc/resolv.conf
resolv_keep() {   # resolv_keep -- /etc/resolv.conf as it is before the install, a link or a file, kept in $_kept
    _kept=$(mktemp -d "${TMPDIR:-/tmp}/spark-shell-step.XXXXXX") || return 1
    if [ -L "$RESOLV" ]; then readlink "$RESOLV" > "$_kept/link"
    elif [ -f "$RESOLV" ]; then cp -p "$RESOLV" "$_kept/file"
    else : > "$_kept/none"; fi
}
resolv_back() {   # resolv_back -- /etc/resolv.conf as resolv_keep found it, where NetworkManager changed it
    [ -n "${_kept:-}" ] && [ -d "$_kept" ] || return 0
    if [ -f "$_kept/link" ]; then
        [ -L "$RESOLV" ] && [ "$(readlink "$RESOLV")" = "$(cat "$_kept/link")" ] || { rm -f "$RESOLV"; ln -s "$(cat "$_kept/link")" "$RESOLV"; }
    elif [ -f "$_kept/file" ]; then
        { [ ! -L "$RESOLV" ] && cmp -s "$_kept/file" "$RESOLV"; } || { rm -f "$RESOLV"; cp -p "$_kept/file" "$RESOLV"; }
    fi
}
wifi_back() {   # NetworkManager off, our file gone and resolv.conf as it was: as before the step, the package aside
    stops "$1" NetworkManager
    rm -f "$WIRED"
    resolv_back
}
wifi_undo() {   # wifi_undo INIT BEFORE NAME -- back as before the step, then the check again; says whether all came back
    key undoing
    wifi_back "$1"
    _t=0; _left=$(net_lost "$2" "$(net_now "$3")")
    while [ -n "$_left" ] && [ "$_t" -lt "${STEP_SETTLE:-30}" ]; do sleep 2; _t=$((_t + 2)); _left=$(net_lost "$2" "$(net_now "$3")"); done
    if [ -z "$_left" ]; then key "${4:-back}"; else net_said "$_left"; key not-back; fi
}
wifi_ready() {   # -> 0 where NetworkManager has a wi-fi device it can use: not "unavailable" (no supplicant, no firmware, the radio off) and not unmanaged
    LC_ALL=C nmcli -t -f TYPE,STATE device 2>/dev/null | awk -F: '$1 == "wifi" && $2 != "unavailable" && $2 != "unmanaged" { y = 1 } END { exit !y }'
}
step_wifi() {   # step_wifi PM INIT WIRED NAME PACKAGE... -- NetworkManager and what it needs installed and started; WIRED yes: our file first. Undone where a wired link, the route or NAME is lost
    [ "$#" -ge 5 ] || { key bad-argument; exit 2; }
    case $2:$3 in systemd:yes|systemd:no|runit:yes|runit:no) ;; *) key bad-argument; exit 2 ;; esac
    _pm=$1; _init=$2; _wired=$3; _name=$4; shift 4   # the packages last, a word each (word checked them all)
    ! wifi_setting >/dev/null || { key setting "$(wifi_setting)"; exit 1; }
    _before=$(net_now "$_name")
    if [ "$_wired" = yes ]; then
        key wired "${WIRED#"$R"}"
        mkdir -p "${WIRED%/*}" && printf '[keyfile]\nunmanaged-devices=type:ethernet\n' > "$WIRED.new" && chmod 0644 "$WIRED.new" \
            && { [ "$(id -u)" != 0 ] || chown root:root "$WIRED.new"; } && mv -f "$WIRED.new" "$WIRED" || { rm -f "$WIRED.new"; exit 1; }
    fi
    resolv_keep || { rm -f "$WIRED"; exit 1; }
    trap 'rm -rf "$_kept"' EXIT
    # a failed install may have started NetworkManager already (Debian's package does): undone and checked as a loss is
    installs "$_pm" "$@" || { wifi_undo "$_init" "$_before" "$_name" back-only; exit 1; }   # what the package left installed is not known: said as the network alone
    if [ "$_init" = runit ]; then starts runit dbus || { wifi_undo runit "$_before" "$_name"; exit 1; }; fi
    starts "$_init" NetworkManager || { wifi_undo "$_init" "$_before" "$_name"; exit 1; }
    # Void's NetworkManager answers the group network: the person who asked joins it (Void is not on the list yet)
    if [ -n "${SUDO_USER:-}" ] && grep -q '^network:' "$R/etc/group" 2>/dev/null && ! id -nG "$SUDO_USER" 2>/dev/null | tr ' ' '\n' | grep -qx network; then
        usermod -aG network "$SUDO_USER" && key group network
    fi
    # whole for STEP_WHOLE seconds in a row before it counts (a route or names lost a few seconds on is caught); a loss
    # gets STEP_SETTLE seconds to come back
    key checking
    _t=0; _whole=0
    while :; do
        _lost=$(net_lost "$_before" "$(net_now "$_name")")
        if [ -z "$_lost" ]; then [ "$_whole" -lt "${STEP_WHOLE:-10}" ] || break; _whole=$((_whole + 2))
        else _whole=0; [ "$_t" -lt "${STEP_SETTLE:-30}" ] || break; fi
        sleep 2; _t=$((_t + 2))
    done
    [ -z "$_lost" ] || { net_said "$_lost"; wifi_undo "$_init" "$_before" "$_name"; exit 1; }
    # the wired side is whole; wi-fi itself must work too: a device NetworkManager can use, given the seconds it takes
    # after the start. Not undone where it never does: the person has lost nothing, and the cause is not said (a missing
    # supplicant, missing firmware and a radio turned off by a key all look alike here)
    key checking-wifi
    _t=0
    until wifi_ready; do
        [ "$_t" -lt "${STEP_SETTLE:-30}" ] || { key wifi-unavailable; exit 1; }
        sleep 2; _t=$((_t + 2))
    done
}
cups_local() {   # cupsd.conf listens on this computer alone: Listen and SSLListen a loopback name or address, or a socket's path; no Port or SSLPort
    [ -r "$R/etc/cups/cupsd.conf" ] || return 1
    awk 'BEGIN { bad = 0 } { k = tolower($1) } k == "port" || k == "sslport" { bad = 1 }
        k == "listen" || k == "ssllisten" { v = $2; if (v ~ /^\//) next; sub(/:[0-9]+$/, "", v); if (v != "localhost" && v != "127.0.0.1" && v != "[::1]") bad = 1 }
        END { exit bad }' "$R/etc/cups/cupsd.conf"
}
step_printing() {   # step_printing PM INIT PACKAGE... -- CUPS and the scanner tool installed, CUPS started listening on this computer alone; cups-browsed off; no group changed
    [ "$#" -ge 3 ] || { key bad-argument; exit 2; }
    case $2 in systemd) _svc=cups ;; runit) _svc=cupsd ;; *) key bad-argument; exit 2 ;; esac
    _pm=$1; _init=$2; shift 2
    # a cupsd.conf here already that listens on the network is the person's own setup: nothing is installed or stopped
    [ ! -e "$R/etc/cups/cupsd.conf" ] || cups_local || { key cups-network; exit 1; }
    installs "$_pm" "$@" || exit 1
    stops "$_init" cups-browsed   # it would listen on the network for printers to share: never started here
    # the package's own listens on the network: CUPS off, and what starts it on demand too (systemd's socket and path)
    cups_local || { key cups-network; stops "$_init" "$_svc"; [ "$_init" != systemd ] || { stops systemd cups.socket; stops systemd cups.path; }; exit 1; }
    starts "$_init" "$_svc" || exit 1
    key checking-cups
    _t=0
    until LC_ALL=C lpstat -r 2>/dev/null | grep -qx 'scheduler is running'; do   # the C locale: CUPS translates the line
        [ "$_t" -lt "${STEP_SETTLE:-30}" ] || { key cups-silent; exit 1; }
        sleep 2; _t=$((_t + 2))
    done
    printing_group
}
printing_group() {   # the person who ran the step joins lpadmin, where CUPS gives printing to that group (cups-files.conf
    # SystemGroup) and it exists: no other group (never sys or root), and SystemGroup is never changed. CUPS reads the
    # group on every request, so it holds at once, with no new login. A failed join is said; CUPS stays. Where no
    # group of SystemGroup's holds the person (Arch's and Fedora's sys root wheel, for one not in wheel), the step ends
    # well and says an administrator adds printers; the window waits for it to be read
    _u=${SUDO_USER:-}
    case $_u in ''|root|-*|*[!A-Za-z0-9._-]*) return 0 ;; esac
    _sg=$(awk 'tolower($1) == "systemgroup" { for (i = 2; i <= NF; i++) print $i }' "$R/etc/cups/cups-files.conf" 2>/dev/null)
    _ug=$(id -nG "$_u" 2>/dev/null | tr ' ' '\n')
    if printf '%s\n' "$_sg" | grep -qx lpadmin && grep -q '^lpadmin:' "$R/etc/group" 2>/dev/null && ! printf '%s\n' "$_ug" | grep -qx lpadmin; then
        if usermod -aG lpadmin "$_u"; then key lpadmin-joined; return 0; else key lpadmin-failed; exit 1; fi
    fi
    for _g in $_ug; do [ "$_g" = root ] || ! printf '%s\n' "$_sg" | grep -qxF -- "$_g" || return 0; done
    key printing-admin-only; key keep
}
[ "$#" -ge 1 ] || { key bad-argument; exit 2; }
[ "$*" != cups-local ] || { cups_local; exit; }   # the check alone, as CI reads each family's own cupsd.conf
word "$@"
_step=$1; shift
case $_step in
    wifi) step_wifi "$@" ;;
    printing) step_printing "$@" ;;
    *) key bad-argument; exit 2 ;;
esac
