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
# --- network discovery (src/printers.sh discovery_step): avahi-daemon looks for printers and scanners on the network
# and announces nothing of this computer. It runs on a settings file of ours, never the person's avahi-daemon.conf:
# systemd starts it with our file through a drop-in, runit through a service folder of ours. Off names both systemd
# units, the service and its socket (the socket alone could start it again). Our firewall lets in only what discovery
# needs while it is on, through the firewall's own helper (firewall_root.py discovery): on is the service, then the
# rule; off is the rule, then the service
AVAHI_CONF=$R/etc/spark-shell/avahi-daemon.conf
AVAHI_DROPIN=$R/etc/systemd/system/avahi-daemon.service.d/spark-shell.conf
AVAHI_SV=$R/etc/sv/spark-shell-avahi
FIREWALL_HELPER=$R/usr/libexec/spark-shell/firewall/firewall_root.py
avahi_conf() {   # our settings: look for others' services, publish nothing, no wide area, no reflector
    printf '%s\n' '# spark-shell network discovery: written and removed by its step' \
        '[server]' 'use-ipv4=yes' 'use-ipv6=yes' 'ratelimit-interval-usec=1000000' 'ratelimit-burst=1000' \
        '[wide-area]' 'enable-wide-area=no' \
        '[publish]' 'disable-publishing=yes' 'disable-user-service-publishing=yes' 'publish-hinfo=no' 'publish-workstation=no' \
        '[reflector]' 'enable-reflector=no'
}
avahi_dropin() { printf '%s\n' '[Service]' 'ExecStart=' "ExecStart=/usr/sbin/avahi-daemon -s -f ${AVAHI_CONF#"$R"}"; }
avahi_run() { printf '%s\n' '#!/bin/sh' 'sv check dbus >/dev/null || exit 1' "exec /usr/bin/avahi-daemon -s -f ${AVAHI_CONF#"$R"}"; }
ours_write() {   # ours_write PATH MODE WRITER -- root's, not writable by others, whole or not at all
    mkdir -p "${1%/*}" && chmod 0755 "${1%/*}" && "$3" > "$1.new" && chmod "$2" "$1.new" \
        && { [ "$(id -u)" != 0 ] || chown root:root "$1.new"; } && mv -f "$1.new" "$1" || { rm -f "$1.new"; return 1; }
}
ours_remove() {   # ours_remove PATH WRITER -- a file we wrote goes; one changed since is moved aside as PATH.kept, never
    # over an older one (PATH.kept.2 and on), and said: nothing of ours stays where it would start or open anything
    [ -e "$1" ] || [ -L "$1" ] || return 0
    if [ -f "$1" ] && [ ! -L "$1" ] && [ "$("$2")" = "$(cat "$1")" ]; then rm -f "$1"; rmdir "${1%/*}" 2>/dev/null || :; return 0; fi
    _ork=$1.kept; _orn=2
    while [ -e "$_ork" ] || [ -L "$_ork" ]; do _ork=$1.kept.$_orn; _orn=$((_orn + 1)); done
    mv "$1" "$_ork" && key discovery-kept "${1#"$R"}" && key discovery-kept-as "${_ork#"$R"}"
}
avahi_running() { pgrep -x avahi-daemon >/dev/null 2>&1; }
discovery_rule() {   # discovery_rule on|off [check] -> our firewall's answer: none, same, ready, confirmed, left (network
    # finishes it), changed (rules changed outside it) or failed; old: an installed helper older than the rule
    [ -f "$FIREWALL_HELPER" ] || { echo none; return 0; }   # our firewall was never set up here
    _dro=$("$FIREWALL_HELPER" discovery "$@" 2>/dev/null) || :
    case $_dro in
        *'"status":"none"'*) echo none ;; *'"status":"same"'*) echo same ;; *'"status":"ready"'*) echo ready ;;
        *'"status":"confirmed"'*) echo confirmed ;; *'"status":"left"'*) echo left ;; *'"status":"changed"'*) echo changed ;;
        *) "$FIREWALL_HELPER" discovery on check >/dev/null 2>&1 && echo failed || echo old ;;
    esac
}
discovery_pending() { key discovery-pending; [ "$1" != left ] || key discovery-finish; }   # network finishes a trial or a change cut short
discovery_back() {   # discovery_back INIT -- the service off, both units named, and only the files we wrote gone
    case $1 in
        systemd) systemctl disable --now avahi-daemon.socket avahi-daemon.service >/dev/null 2>&1 || :
            ours_remove "$AVAHI_DROPIN" avahi_dropin; systemctl daemon-reload >/dev/null 2>&1 || : ;;
        runit) { [ ! -e "$R/var/service/spark-shell-avahi" ] && [ ! -L "$R/var/service/spark-shell-avahi" ]; } || { sv down "$R/var/service/spark-shell-avahi" >/dev/null 2>&1 || :; rm -f "$R/var/service/spark-shell-avahi"; }
            ours_remove "$AVAHI_SV/run" avahi_run; rm -rf "$AVAHI_SV/supervise"; rmdir "$AVAHI_SV" 2>/dev/null || : ;;
    esac
    ours_remove "$AVAHI_CONF" avahi_conf
}
discovery_failed() { [ -z "${1:-}" ] || key discovery-silent avahi-daemon; discovery_back "$_init"; key discovery-back; exit 1; }
step_discovery_on() {   # step_discovery_on PM INIT PACKAGE... -- installed where missing, started now and with the computer on our file, then the rule
    [ "$#" -ge 3 ] || { key bad-argument; exit 2; }
    case $2 in systemd|runit) ;; *) key bad-argument; exit 2 ;; esac
    _pm=$1; _init=$2; shift 2
    # before anything: an older firewall helper, or our firewall in the middle of a change, changes nothing
    _drc=$(discovery_rule on check)
    case $_drc in old) key discovery-helper-old; key discovery-run-desktop; exit 1 ;; left|changed) discovery_pending "$_drc"; exit 1 ;; failed) key discovery-back; exit 1 ;; esac
    # the person's own avahi-daemon, linked or running: ours is not started and theirs is not changed
    # (systemd: its socket alone active is theirs too, as the pages count it)
    if avahi_running || { [ "$_init" = systemd ] && systemctl is-active -q avahi-daemon.socket 2>/dev/null; } \
        || { [ "$_init" = runit ] && { [ -e "$R/var/service/avahi-daemon" ] || [ -L "$R/var/service/avahi-daemon" ]; }; }; then key discovery-theirs; exit 1; fi
    ours_write "$AVAHI_CONF" 0644 avahi_conf || exit 1
    if [ "$_init" = systemd ]; then   # the drop-in first: a package that starts the service at install starts it on our file
        { ours_write "$AVAHI_DROPIN" 0644 avahi_dropin && systemctl daemon-reload; } || discovery_failed
    fi
    installs "$_pm" "$@" || discovery_failed
    key starting avahi-daemon
    case $_init in
        systemd) systemctl enable avahi-daemon.socket avahi-daemon.service && systemctl restart avahi-daemon.service ;;
        runit) ours_write "$AVAHI_SV/run" 0755 avahi_run && starts runit dbus >/dev/null && starts runit spark-shell-avahi >/dev/null ;;
    esac || discovery_failed silent
    _t=0
    until avahi_running; do [ "$_t" -lt "${STEP_SETTLE:-30}" ] || discovery_failed silent; sleep 1; _t=$((_t + 1)); done
    _drc=$(discovery_rule on)
    case $_drc in
        none|same|confirmed) ;;
        left|changed) discovery_pending "$_drc"; discovery_failed ;;
        old) key discovery-helper-old; key discovery-run-desktop; discovery_failed ;;
        *) discovery_failed ;;   # a failed rule: the service goes back off
    esac
}
step_discovery_off() {   # step_discovery_off INIT -- the service and its socket off, also after a restart, then the rule out
    # off always works (the security reviewer, 2026-12-25): the service stops whatever the firewall's state; a rule a
    # helper out of date or silent cannot take out stays, and is said
    [ "$#" -eq 1 ] || { key bad-argument; exit 2; }
    case $1 in systemd|runit) ;; *) key bad-argument; exit 2 ;; esac
    _init=$1
    if [ "$_init" = runit ] && { [ -e "$R/var/service/avahi-daemon" ] || [ -L "$R/var/service/avahi-daemon" ]; }; then   # the person's own, turned off at their word
        sv down "$R/var/service/avahi-daemon" >/dev/null 2>&1 || :; rm -f "$R/var/service/avahi-daemon"
    fi
    discovery_back "$_init"
    _t=0
    while avahi_running; do [ "$_t" -lt "${STEP_SETTLE:-30}" ] || { key discovery-stuck avahi-daemon; key discovery-still-on; exit 1; }; sleep 1; _t=$((_t + 1)); done
    case $(discovery_rule off check) in
        old) key discovery-rule-left; key discovery-run-desktop; return 0 ;;   # a helper older than the rule: it stays
    esac
    case $(discovery_rule off) in none|same|confirmed) ;; *) key discovery-rule-left ;; esac
}
step_discovery() {   # step_discovery on PM INIT PACKAGE... | off INIT
    _dw=${1:-}; [ "$#" -eq 0 ] || shift
    case $_dw in on) step_discovery_on "$@" ;; off) step_discovery_off "$@" ;; *) key bad-argument; exit 2 ;; esac
}
# The package step (the security reviewer's terms D and H): a downloaded package installed for an administrator who
# typed yes in the step's window, never a model's. What it takes, checked here: the family's tool (apt, dnf, zypper),
# the window's process, the person's file (a path of plain characters, never one that starts with a dash), its sha256
# and the trial run's as the person read them, and the package's name. Root makes its own copy of the file, opened with
# the person's own rights and no link followed, and checks its sum; runs the trial again on that copy and stops when
# it differs; stops when the window was closed before the package tool starts. From there it runs to its end: closing
# the window or a key that stops a program cuts nothing in half (the trap above), and the last line, @ended, is how it
# truly ended, for the record. The copy's folder is root's alone and goes at every ending, and one a cut-off run left
# goes with the next.
PKG_DIR=$R/var/lib/spark-shell
step_package() {   # step_package PM WINDOW FILE SUM PLAN NAME
    unset SPARK_SHELL_TRIAL   # root's trial runs are its own, never the person's kept one
    [ "$#" -eq 6 ] || { key bad-argument; exit 2; }
    _pm=$1; _win=$2; _file=$3; _sum=$4; _plan=$5; _name=$6
    case $_pm in apt) _ext=deb ;; dnf|zypper) _ext=rpm ;; *) key bad-argument; exit 2 ;; esac
    case $_win in ''|*[!0-9]*) key bad-argument; exit 2 ;; esac
    case $_file in /*) ;; *) key bad-argument; exit 2 ;; esac
    [ "$(printf '%s' "$_file" | LC_ALL=C tr -d '\001-\037\177')" = "$_file" ] || { key bad-argument; exit 2; }   # no control character: one line a key
    for _h in "$_sum" "$_plan"; do case $_h in *[!0-9a-f]*) key bad-argument; exit 2 ;; esac; [ "${#_h}" -eq 64 ] || { key bad-argument; exit 2; }; done
    word "$_name"
    # who asked: sudo's own word, never empty and never root, and the switch on for that account and its number
    case ${SUDO_USER:-} in ''|root|-*|*[!A-Za-z0-9._-]*) key not-allowed; exit 2 ;; esac
    _uid=$(id -u "$SUDO_USER" 2>/dev/null) || { key not-allowed; exit 2; }
    [ "$_uid" != 0 ] && [ "${SUDO_UID:-$_uid}" = "$_uid" ] || { key not-allowed; exit 2; }
    grep -qxF -- "$SUDO_USER:$_uid" "$R/var/lib/spark-shell-accounts/downloads" 2>/dev/null || { key not-allowed; exit 2; }
    SUDO_UID=$_uid; SUDO_GID=$(id -g "$SUDO_USER"); export SUDO_UID SUDO_GID
    _lib=$(cd "${0%/*}" && pwd -P) || exit 1
    mkdir -p "$PKG_DIR" && chmod 0755 "$PKG_DIR" || exit 1
    exec 8>"$PKG_DIR/install.lock"; ! command -v flock >/dev/null 2>&1 || flock 8   # one at a time
    for _old in "$PKG_DIR"/install.*; do [ ! -d "$_old" ] || [ -L "$_old" ] || rm -rf -- "$_old"; done   # a cut-off run's
    _dir=$(umask 077; mktemp -d "$PKG_DIR/install.XXXXXX") || exit 1
    trap 'rm -rf -- "$_dir"' EXIT
    _copy=$_dir/package.$_ext
    _got=$(python3 -I "$_lib/package_file.py" copy "$_file" "$_copy") || { key changed; key ended stopped; exit 1; }
    [ "$_got" = "$_sum" ] || { key changed; key ended stopped; exit 1; }
    _later=
    if [ "$_plan" = 0000000000000000000000000000000000000000000000000000000000000000 ]; then
        # the tool made no trial run without root (the reviewer's ruling): root's half makes it on its own copy, reads
        # what it plans, and asks the second yes itself, from the window's own terminal, when it adds packages
        _later=1
        _s0=$(python3 -I "$_lib/package_file.py" state "$_pm")
        _prc=0; _pl=$(python3 -I "$_lib/package_file.py" plan "$_pm" "$_copy") || _prc=$?
        [ "$(python3 -I "$_lib/package_file.py" state "$_pm")" = "$_s0" ] || { key trial-changed; key ended declined; exit 1; }
        case $_prc in
            0) ;;
            3) key removes; key ended declined; exit 1 ;;
            4) key needs "$(printf '%s\n' "$_pl" | sed -n 's/^needs //p')"; key ended declined; exit 1 ;;
            5) key adds-source; key ended declined; exit 1 ;;
            *) key trial-unread; key ended declined; exit 1 ;;
        esac
        _plan=$(printf '%s\n' "$_pl" | sed -n 's/^sum //p')
        if printf '%s\n' "$_pl" | grep -q '^also '; then
            key also-heading
            printf '%s\n' "$_pl" | sed -n 's/^also /@also /p'
            python3 -I "$_lib/package_file.py" ask "$R/proc/$_win/fd/0" || { key not-installed; key ended declined; exit 1; }
        fi
    fi
    _again=$(python3 -I "$_lib/package_file.py" trial "$_pm" "$_copy") || _again=''
    [ "$_again" = "$_plan" ] || { key trial-changed; [ -z "$_later" ] || { key ended declined; exit 1; }; key ended stopped; exit 1; }
    kill -0 "$_win" 2>/dev/null || { key ended stopped; exit 1; }   # the window was closed: the tool never starts
    _before=$(python3 -I "$_lib/package_file.py" state "$_pm")
    key installing "$_name"
    _rc=0
    case $_pm in   # the same copy the trial read; no flag that skips a signature check, removes or moves a package down
        apt) env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-remove --no-install-recommends "$_copy" || _rc=$? ;;
        dnf) dnf install -y --setopt=install_weak_deps=False "$_copy" || _rc=$? ;;
        zypper) zypper --non-interactive --no-refresh install --no-recommends "$_copy" || _rc=$? ;;
    esac 8>&-   # the lock stays with this step alone, even if the tool starts a service
    _after=$(python3 -I "$_lib/package_file.py" state "$_pm")
    if [ "$_rc" -eq 0 ]; then key installed; else key stopped; fi
    printf '%s\n' "$_before" > "$_dir/before"; printf '%s\n' "$_after" > "$_dir/after"
    sort "$_dir/before" -o "$_dir/before"; sort "$_dir/after" -o "$_dir/after"
    comm -13 "$_dir/before" "$_dir/after" | while read -r _k _v; do
        case $_k in service) key new-service "${_v%.service}" ;; source) key new-source "$_v" ;; key) key new-key "$_v" ;; esac
    done
    if [ "$_rc" -ne 0 ]; then   # the package tool left half done: the system's own repair, said, never run here
        [ "$_pm" != apt ] || [ -z "$(dpkg --audit 2>/dev/null)" ] || key unfinished 'sudo dpkg --configure -a'
        key ended stopped; exit 1
    fi
    key ended installed
}
[ "$#" -ge 1 ] || { key bad-argument; exit 2; }
[ "$*" != cups-local ] || { cups_local; exit; }   # the check alone, as CI reads each family's own cupsd.conf
[ "$1" != package ] || { shift; step_package "$@"; exit; }
word "$@"
_step=$1; shift
case $_step in
    wifi) step_wifi "$@" ;;
    printing) step_printing "$@" ;;
    discovery) step_discovery "$@" ;;
    *) key bad-argument; exit 2 ;;
esac
