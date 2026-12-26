# shellcheck extended-analysis=false
# --- the screen's hold: a program that plays a video asks the session's screen saver name (org.freedesktop.ScreenSaver)
# to hold the screen, and lets go when it stops. lib/screen_hold.py answers; while a hold stands it keeps
# `spark-dialog hold` running, which holds the compositor's own idle inhibitor, so the idle screen and the lock wait
# and both start again from zero when the last hold goes. Locking by key or from power always works
# sets: HOLD_PY
# reads: DIALOG_BIN MODE OS REPO STATE_DIR TAB TMP
HOLD_PY=$REPO/lib/screen_hold.py
hold_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-hold.$1"; }   # hold_file state|log -> the service's file of that kind, in the runtime folder
hold_can() {   # what the service takes: a session bus, the dialog for its helper, python3 with the distribution's D-Bus bindings
    [ "$OS" != Darwin ] && notify_bus && [ -x "$DIALOG_BIN" ] && command -v python3 >/dev/null 2>&1 && python3 -I -c 'import dbus.service, dbus.mainloop.glib; from gi.repository import GLib' >/dev/null 2>&1
}
hold_pid() {   # -> the running service's pid, from its state file; false when none runs, or the pid is another program now
    _hpf=$(hold_file state); [ -s "$_hpf" ] || return 1
    _hpp=$(jq -r '.pid // ""' "$_hpf" 2>/dev/null) || return 1
    case $_hpp in ''|*[!0-9]*) return 1 ;; esac
    [ "$(cat "/proc/$_hpp/comm" 2>/dev/null)" = spark-hold ] || return 1
    printf '%s\n' "$_hpp"
}
# desktop hold start [--bus]: the service for this desktop. sway starts it at login, on desktop in a session that had
# none, and the session bus (--bus) when a program asks and none runs: the service is then this very process. It runs
# on the sway desktop alone: with no compositor there is nothing to hold. The name is taken without waiting in line,
# so a screen saver service of yours keeps it
hold_serve() {   # hold_serve [--bus] -> false when the bus asked and no service came of it
    hold_can || { case ${1:-} in --bus) return 1 ;; esac; return 0; }
    ! hold_pid >/dev/null || return 0
    if [ -z "${WAYLAND_DISPLAY:-}" ] && _hsp=$(wm_pid) && [ -n "$_hsp" ] && [ -S "$(wm_socket_of "$_hsp")" ]; then
        wm_exec_at "$(wm_socket_of "$_hsp")" "$REPO/spark-shell desktop hold start" >/dev/null 2>&1 || :
        case ${1:-} in --bus) _hsn=0; until hold_pid >/dev/null; do [ "$_hsn" -lt 50 ] || return 1; sleep 0.1; _hsn=$((_hsn + 1)); done ;; esac
        return 0
    fi
    wm_session && [ -n "${WAYLAND_DISPLAY:-}" ] || { case ${1:-} in --bus) return 1 ;; esac; return 0; }
    case ${1:-} in --bus)
        rm -rf "$TMP"   # no end of this shell comes after the exec to remove it
        exec python3 -I "$HOLD_PY" "$(hold_file state)" "$DIALOG_BIN" hold </dev/null >/dev/null 2>"$(hold_file log)" ;;
    esac
    apart python3 -I "$HOLD_PY" "$(hold_file state)" "$DIALOG_BIN" hold </dev/null >/dev/null 2>"$(hold_file log)" &
}
hold_stop() {   # the service ends, every hold with it, and the name is free. Three seconds at most
    _hxp=$(hold_pid) || return 0
    kill "$_hxp" 2>/dev/null || return 0
    _hxn=0; while notify_runs "$_hxp" && [ "$_hxn" -lt 30 ]; do sleep 0.1; _hxn=$((_hxn + 1)); done
}
hold_off() {   # off, off desktop: the service ends with the desktop's files
    hold_pid >/dev/null || return 0
    if [ "$MODE" = dry ]; then row would hold "the screen's hold service ended"; return 0; fi
    hold_stop; row ok hold "the screen's hold service ended"
}
hold_apply() {   # on desktop's hold row: the service is up in a session that runs, with no login
    [ "$MODE" = apply ] && hold_can && wm_up || return 0
    ! hold_pid >/dev/null || return 0
    wm_exec "$REPO/spark-shell desktop hold start" >/dev/null 2>&1 || return 0
    ok hold "a program that plays a video can hold the idle screen and the lock now"
}
hold_why() {   # -> the log's last line in plain signs, in brackets: why the helper ended, in its own words; nothing where it left none
    _hyl=$(tail -n 1 "$(hold_file log)" 2>/dev/null | tr -cd 'A-Za-z0-9 ._:/-' | cut -c1-120)
    [ -z "$_hyl" ] || printf ' (%s)' "$_hyl"
}
hold_helper() {   # -> what is wrong with the helper while a hold stands, or nothing
    _hhs=$(jq -r 'select((.holds | length) > 0) | "\(.helper) \(.ended)"' "$(hold_file state)" 2>/dev/null) || return 0
    case $_hhs in
        'down '*) echo "$(tl 'its helper is not running, so the idle screen and the lock come up as usual')$(hold_why)" ;;
        'up 0'|'') ;;
        up\ *) echo "$(tl 'its helper ended and was started again, %s times' "${_hhs#up }")$(hold_why)" ;;
    esac
}
hold_said() {   # -> who holds the screen and since when, a line a program (its name from its own process, never its word), or that nothing does
    hold_pid >/dev/null || { echo "$(tl 'nothing holds the screen')"; return 0; }
    _hdl=$(jq -r '.holds[] | "\(.program | gsub("[^A-Za-z0-9._+-]"; "?"))\t\(.since)"' "$(hold_file state)" 2>/dev/null) || _hdl=''
    [ -n "$_hdl" ] || { echo "$(tl 'nothing holds the screen')"; return 0; }
    printf '%s\n' "$_hdl" | while IFS="$TAB" read -r _hdp _hds; do
        echo "$(tl 'the screen is held by %s since %s' "$_hdp" "$(when_of "$_hds" %H:%M)")"
    done
    hold_helper
}
check_hold() {   # check's row: who holds, or what keeps a hold from working
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk hold ok "na (no desktop)"; return 0; fi
    if ! hold_can; then chk hold warn "a video cannot hold the idle screen: the dialog, a session bus or python3's D-Bus bindings are missing" "spark-shell on desktop"; return 0; fi
    if [ -z "${WAYLAND_DISPLAY:-}" ]; then chk hold ok "a program that plays a video holds the idle screen and the lock on the desktop"; return 0; fi
    hold_pid >/dev/null || { chk -t hold ok 'nothing holds the screen'; return 0; }   # the bus starts the service at the first ask
    _chw=$(hold_helper)
    if [ -n "$_chw" ]; then chk hold warn "$(in_english hold_said | paste -sd ';' - | sed 's/;/; /g')" "spark-shell desktop hold"
    else chk hold ok "$(in_english hold_said | paste -sd ';' - | sed 's/;/; /g')"; fi
}
layout_hold() {   # layout_hold [start [--bus] | stop]
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which holds its own screen')"
    case ${1:-} in
        '') hold_said ;;
        start) shift; hold_serve "$@" || exit 1 ;;   # sway's at login, and the bus's (--bus) when a program asks and no service runs
        stop) hold_stop ;;
        *) refuse "$(tl 'hold takes start or stop, or nothing to say who holds the screen')" ;;
    esac
}
