# shellcheck extended-analysis=false
# --- screen keyboard
# sets: SCREEN_KEYBOARD
# reads: OS
# The on-screen keyboard (A3.2): spark-bar's keyboard job, a strip at the screen's foot that types into the focused
# app through the compositor's virtual keyboard. The bar's binary runs it only while it shows: no process at rest.
# Nothing here sees a key; a step shows or hides the strip, nothing more.
SCREEN_KEYBOARD=keyboard   # spark-bar's job: spark-bar keyboard PIDFILE

screen_keyboard_file() { sparkbar_file keyboard; }   # its pid, written by the job itself
screen_keyboard_pid() {   # -> the running keyboard's pid; false when none shows
    _skf=$(screen_keyboard_file); [ -s "$_skf" ] || return 1
    _skp=''; read -r _skp 2>/dev/null < "$_skf" || [ -n "$_skp" ] || return 1
    case $_skp in ''|*[!0-9]*) return 1 ;; esac
    kill -0 "$_skp" 2>/dev/null || return 1
    [ ! -r "/proc/$_skp/cmdline" ] || { tr '\0' ' ' < "/proc/$_skp/cmdline"; } 2>/dev/null | grep -q "spark-bar $SCREEN_KEYBOARD " || return 1   # never another program on a reused pid
    printf '%s\n' "$_skp"
}
screen_keyboard_on() {
    ! screen_keyboard_pid >/dev/null || { echo "$(tl 'the on-screen keyboard is on')"; return 0; }
    [ "$OS" != Darwin ] && wm_up || { echo "$(tl 'the on-screen keyboard needs the desktop')"; return 1; }
    _skb=$(sparkbar_cmd) || { echo "$(tl 'the on-screen keyboard needs spark-bar (spark-shell on desktop)')"; return 1; }
    _skf=$(screen_keyboard_file); rm -f "$_skf"
    theme_load 2>/dev/null || :
    _skl="BAR_FONT='$(bar_line_font | tr -d "'")' BAR_FG=$HEX_FG BAR_ACCENT=$HEX_ACCENT BAR_MUTED=$HEX_MUTED BAR_GROUND=$HEX_BG BAR_LIT=$PANEL_HI"   # the bar's look (sparkbar_run)
    wm_exec "env $_skl '$_skb' $SCREEN_KEYBOARD '$_skf'" >/dev/null 2>&1 || { echo "$(tl 'the on-screen keyboard did not start')"; return 1; }   # sway's child, in the session's environment, as the bar
    _ski=0; while [ "$_ski" -lt 20 ] && ! screen_keyboard_pid >/dev/null; do sleep 0.1; _ski=$((_ski + 1)); done
    screen_keyboard_pid >/dev/null || { echo "$(tl 'the on-screen keyboard did not start')"; return 1; }
    bar_redraw; echo "$(tl 'the on-screen keyboard is on')"
}
screen_keyboard_off() {
    _skp=$(screen_keyboard_pid) || { echo "$(tl 'the on-screen keyboard is off')"; return 0; }
    sparkbar_stop "$_skp"
    ! screen_keyboard_pid >/dev/null || { echo "$(tl 'the on-screen keyboard did not close')"; return 1; }   # an ended job nobody reaped yet is gone
    bar_redraw; echo "$(tl 'the on-screen keyboard is off')"
}
screen_keyboard_set() {   # screen_keyboard_set on|off|toggle -> what it did
    case ${1:-} in
        toggle) if screen_keyboard_pid >/dev/null; then screen_keyboard_off; else screen_keyboard_on; fi ;;
        on) screen_keyboard_on ;;
        off) screen_keyboard_off ;;
        *) echo "$(tl 'the on-screen keyboard takes on or off')"; return 1 ;;
    esac
}
screen_keyboard_state() { if screen_keyboard_pid >/dev/null; then echo on; else echo off; fi; }
