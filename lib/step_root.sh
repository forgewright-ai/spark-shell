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
            mkdir -p "$R/var/service" && { [ -e "$R/var/service/$2" ] || ln -s "/etc/sv/$2" "$R/var/service/$2"; } && sv up "$R/var/service/$2" ;;
        *) key bad-argument; return 2 ;;
    esac
}
stops() {   # stops INIT SERVICE -- off now and at every start; nothing when it is not there
    case $1 in
        systemd) systemctl disable --now "$2" >/dev/null 2>&1 || : ;;
        runit) [ ! -e "$R/var/service/$2" ] || { sv down "$R/var/service/$2" >/dev/null 2>&1 || :; rm -f "$R/var/service/$2"; } ;;
    esac
}
[ "$#" -ge 1 ] || { key bad-argument; exit 2; }
word "$@"
_step=$1; shift
case $_step in
    *) key bad-argument; exit 2 ;;
esac
