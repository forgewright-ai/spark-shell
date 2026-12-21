# shellcheck extended-analysis=false
# --- screen keyboard
# sets: SCREEN_KEYBOARD SCREEN_KEYBOARD_AIR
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
    _skf=$(screen_keyboard_file); rm -f "$_skf" "$_skf.bounds"; [ "${1:-}" = refresh ] || rm -f "$_skf.moved"
    theme_load 2>/dev/null || :
    _skband=off; [ "$KEYBOARD_BAND" != on ] || _skband=$PANEL_BAND
    _skl="BAR_FONT='$(bar_line_font | tr -d "'")' BAR_FG=$HEX_FG BAR_ACCENT=$HEX_ACCENT BAR_MUTED=$HEX_MUTED BAR_GROUND=$HEX_BG BAR_LIT=$PANEL_HI BAR_KEYBOARD_BAND=$_skband"   # the bar's look (sparkbar_run)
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
# home's own (#a5-touch-home): a plain field tapped by a finger brings the docked keyboard, and home fits above its
# strip, as sway moves no floating window out of a layer's room. What home had and whether the keyboard was its
# doing are kept, so the keyboard it opened goes with it and its size comes back, unless the person moved it since.
screen_keyboard_home_file() { sparkbar_file keyboard.home; }
screen_keyboard_area() { wm_workspaces | jq -r '[.[] | select(.focused)][0].rect // empty | "\(.x) \(.y) \(.width) \(.height)"' 2>/dev/null; }   # -> X Y W H, the windows' room
screen_keyboard_home_rect() { wm_tree | jq -r '[.. | objects | select(.app_id? == "spark-dialog")][0].rect // empty | "\(.x) \(.y) \(.width) \(.height)"' 2>/dev/null; }   # -> X Y W H of home
SCREEN_KEYBOARD_AIR=16   # home's air above the strip and under the top, in pixels
# Read only geometry published by the running keyboard. A floating surface reserves no sway space.
screen_keyboard_float() {
    _skbounds=$(screen_keyboard_file).bounds
    [ -s "$_skbounds" ] && read -r _skowner _sktop _sksize < "$_skbounds" || return 1
    [ "$_skowner" = "$(screen_keyboard_pid)" ] || return 1
    case $_sktop:$_sksize in *[!0-9:]*|:*|*:|*:*:*) return 1 ;; esac
    [ "$_sksize" -gt 0 ] && [ "$_sksize" -le 100000 ] && [ "$_sktop" -le 100000 ]
}
screen_keyboard_dock_home() {   # screen_keyboard_dock_home MIN -- the keyboard docked and home fitted above it; status 3 where its room is under MIN pixels
    _skm=$1; [ "$OS" != Darwin ] && wm_up || { echo "$(tl 'the on-screen keyboard needs the desktop')"; return 1; }
    _skh=$(screen_keyboard_home_rect); [ -n "$_skh" ] || { echo "$(tl 'home is not open')"; return 1; }
    _sko=no; _ska=$(screen_keyboard_area)
    if ! screen_keyboard_pid >/dev/null; then
        screen_keyboard_on >/dev/null || { echo "$(tl 'the on-screen keyboard did not start')"; return 1; }
        _sko=$(screen_keyboard_pid); _ski=0   # the strip's room: sway shrinks the windows' area once it has docked
        while [ "$_ski" -lt 20 ] && [ "$(screen_keyboard_area)" = "$_ska" ]; do screen_keyboard_float && break; sleep 0.1; _ski=$((_ski + 1)); done
    fi
    # shellcheck disable=SC2046   # X Y W H, four words
    set -- $(screen_keyboard_area); _skr=${4:-0}; _skmove='move position center'
    if screen_keyboard_float; then
        # Use the larger clear band. Only home moves, even when the keyboard was reopened here.
        _skbottom=$((_sktop + _sksize)); _skabove=$_sktop; _skbelow=$((_skr - _skbottom))
        _sky=${2:-0}
        _skneed=$((_skm + 2 * SCREEN_KEYBOARD_AIR))
        if [ "$_skabove" -lt "$_skneed" ] && [ "$_skbelow" -lt "$_skneed" ] && [ "$_skr" -ge "$_skneed" ] && [ "$_skabove" -ge "$((_skneed / 2))" ]; then
            # The search and first match fit at the top. Keep the full minimum frame there
            # so home can draw them, even if the floating keys cover the last few rows.
            _skr=$_skneed
        elif [ "$_skabove" -ge "$_skbelow" ]; then _skr=$_skabove
        else _skr=$_skbelow; _sky=$((_sky + _skbottom)); fi
        _skmove="move absolute position ${_skh%% *} $((_sky + SCREEN_KEYBOARD_AIR))"
    fi
    _skr=$((_skr - 2 * SCREEN_KEYBOARD_AIR))
    if [ "$_skr" -lt "$_skm" ]; then   # not even the search field, one match and the keys: the keypad, as before
        [ "$_sko" != "$(screen_keyboard_pid)" ] || screen_keyboard_off >/dev/null
        echo "$(tl 'too little room above the on-screen keyboard: %s pixels' "$_skr")"; return 3
    fi
    # shellcheck disable=SC2086   # X Y W H, four words
    set -- $_skh; _skn=$4; [ "$_skn" -le "$_skr" ] || _skn=$_skr
    wm_cmd "[app_id=\"spark-dialog\"] resize set height $_skn px, $_skmove" >/dev/null 2>&1 || :
    printf '%s %s %s\n' "$_sko" "$_skh" "$(screen_keyboard_home_rect)" > "$(screen_keyboard_home_file)"
    if [ "$_skmove" = 'move position center' ]; then echo "$(tl 'home is above the on-screen keyboard')"
    else echo "$(tl 'home fits around the floating keyboard')"; fi
}
screen_keyboard_undock_home() {   # the keyboard home opened goes; home's size and place back, unless the person moved or sized it since
    _skf=$(screen_keyboard_home_file); [ -s "$_skf" ] || return 0
    read -r _sko _sx _sy _sw _sh _so < "$_skf"; rm -f "$_skf"
    # A new keyboard or one the person moved belongs to them.
    [ "$_sko" != "$(screen_keyboard_pid)" ] || [ -e "$(screen_keyboard_file).moved" ] || screen_keyboard_off >/dev/null
    if [ "$(screen_keyboard_home_rect)" = "$_so" ]; then
        # absolute: the tree's rect is in the outputs' layout, and a plain move position counts from the workspace's corner
        wm_cmd "[app_id=\"spark-dialog\"] resize set height $_sh px, move absolute position $_sx $_sy" >/dev/null 2>&1 || :
        echo "$(tl 'home is back as it was')"
    else echo "$(tl 'home stays where it was put')"; fi
}
screen_keyboard_band() {
    case $1 in on|off) ;; *) echo "$(tl '%s: %s takes on or off' keyboard band)"; return 1 ;; esac
    if [ "$KEYBOARD_BAND" != "$1" ]; then
        config_set KEYBOARD_BAND "$1" >/dev/null || return 1
        KEYBOARD_BAND=$1
        if screen_keyboard_pid >/dev/null; then
            screen_keyboard_off >/dev/null && screen_keyboard_on refresh >/dev/null || return 1
        fi
    fi
    echo "$(tl 'keyboard band %s' "$1")"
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
