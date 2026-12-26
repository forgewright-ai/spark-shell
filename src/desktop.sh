# shellcheck extended-analysis=false
# on_console -> 0 on /dev/tty1 and up (not XDG_VTNR: Void has no logind)
# sets: IDLE_ALPHA IDLE_APP IDLE_FROM IDLE_HUSH IDLE_STILL INPUT_KEYS KB_MAX LOCK_SIDE_MOST LOCK_WAIT POINTER_SPEEDS
# reads: BAR_PROC BAR_SYS BAR_WS_ORDER CONFIG_UNSET CONSOLE_COLORS DISTRO KB_RE LANG_NOW LAYOUT_PENDING LAYOUT_SEEN MODE OS PANEL_SEP PANEL_TICK REPO ROOT SAVER_NAMES SAVER_OWN SCREENS_CONF STATE_DIR TAB TERM_NAME TMP US VAULT_PY WALL_CACHE WM_NAME
on_console() { case $(tty 2>/dev/null) in /dev/tty[1-9]*) return 0 ;; *) return 1 ;; esac; }
# runtime_dir -- XDG_RUNTIME_DIR when unset (Void has no logind)
runtime_dir() {
    [ -z "${XDG_RUNTIME_DIR:-}" ] || return 0
    _uid=$(id -u); _rd=${TMPDIR:-/tmp}; _rd=${_rd%/}/$_uid-runtime-dir
    [ -e "$_rd" ] || [ -L "$_rd" ] || mkdir -m 0700 "$_rd" 2>/dev/null || true
    if [ -d "$_rd" ] && [ ! -L "$_rd" ] && [ "$(ls -ldn "$_rd" | awk '{print $3}')" = "$_uid" ] && chmod 0700 "$_rd"; then
        XDG_RUNTIME_DIR=$_rd; export XDG_RUNTIME_DIR; return 0
    fi
    # another account's, or a link: one of a name nobody could take first, kept where you alone write, for ssh and the next login
    XDG_RUNTIME_DIR=$(runtime_kept) || { XDG_RUNTIME_DIR=$(mktemp -d "$_rd.XXXXXXXX" 2>/dev/null) && mkdir_private "$STATE_DIR" && printf '%s\n' "$XDG_RUNTIME_DIR" > "$STATE_DIR/runtime-dir"; } \
        || refuse "$_rd is not a private directory of yours, and no other could be made (XDG_RUNTIME_DIR)"
    export XDG_RUNTIME_DIR
}
runtime_private() { [ -d "$1" ] && [ ! -L "$1" ] && case $(ls -ldn "$1" | awk '{print $1, $3}') in "drwx------ ${_uid:=$(id -u)}"|"drwx------. $_uid") ;; *) false ;; esac; }   # runtime_private DIR -> 0 when it is a directory of yours that nobody else enters
runtime_kept() { _rk=$(cat "$STATE_DIR/runtime-dir" 2>/dev/null) && [ -n "$_rk" ] && runtime_private "$_rk" && printf '%s\n' "$_rk"; }   # -> the one made where the usual name was taken, while it stands
# runtime_adopt -- from ssh or a service; never makes the directory
runtime_adopt() {
    [ -z "${XDG_RUNTIME_DIR:-}" ] && [ "$OS" != Darwin ] || return 0
    _uid=$(id -u); _rd=${TMPDIR:-/tmp}; _rd=${_rd%/}/$_uid-runtime-dir
    # the kept one first while a sway of yours is in it: the usual name may be yours again, with no session
    if _rk=$(runtime_kept) && ls "$_rk/sway-ipc.$_uid."*.sock >/dev/null 2>&1; then _rd=$_rk; else runtime_private "$_rd" || _rd=$(runtime_kept) || return 0; fi
    XDG_RUNTIME_DIR=$_rd; export XDG_RUNTIME_DIR; RUNTIME_ADOPTED=yes   # found, not handed over: no session of the caller's
}

# cmd_desktop [WORDS] -- sway as a child, never exec: the EXIT trap cleans TMP
home_open() { python3 -I "$REPO/lib/home.py" open "$REPO/spark-shell" "${1:-}"; }   # home_open [VIEW]
home_view() {   # home_view FILE -- the file in home's view: the pictures' app xdg-open runs (spark-shell-pictures.desktop); a file the view cannot show, home says why
    [ "$#" = 1 ] && [ -n "$1" ] || refuse "$(tl 'home --file takes one file')"
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own picture viewer')"
    case $1 in *[[:cntrl:]]*) refuse "$(tl 'a name with a control character is not viewed')" ;; esac
    _hv=$1; case $_hv in -*) _hv=./$_hv ;; esac   # a name, never an option of realpath's
    _hv=$(realpath "$_hv" 2>/dev/null) && [ -f "$_hv" ] || refuse "$(tl '%s is not a file' "$1")"
    python3 -I "$REPO/lib/home.py" open "$REPO/spark-shell" --file "$_hv"
}
link_attaches() {   # link_attaches ADDRESS -> 0 for a mail address with a field that attaches a file of this machine, or one spelled in % to hide its name: xdg-email would attach it
    printf '%s\n' "$1" | LC_ALL=C awk '
        function hex(c) { return c == "" ? -1 : index("0123456789abcdef", c) - 1 }
        function decode(s,   o, i, a, b) {
            o = ""
            for (i = 1; i <= length(s); i++) {
                if (substr(s, i, 1) == "%" && (a = hex(substr(s, i + 1, 1))) >= 0 && (b = hex(substr(s, i + 2, 1))) >= 0) { o = o sprintf("%c", a * 16 + b); i += 2 }
                else o = o substr(s, i, 1)
            }
            return o
        }
        { $0 = tolower($0); if (!/^mailto:/) exit 1
          n = split($0, f, /[&?;]/); for (i = 2; i <= n; i++) { k = f[i]; sub(/=.*/, "", k); k = tolower(decode(k)); if (k ~ /attach|%/) exit 0 }; exit 1 }'
}
link_open() {   # link_open ADDRESS -- a web or mail address from the terminal to the system's opener (xdg-open), as one argument; a file, data or script address, a mail with a file attached, or any other, opens nothing
    case ${1:-} in
        *[[:cntrl:][:space:]]*) ;;
        [Hh][Tt][Tt][Pp]://?*|[Hh][Tt][Tt][Pp][Ss]://?*|[Mm][Aa][Ii][Ll][Tt][Oo]:?*)
            ! link_attaches "$1" || { echo "$(tl 'a link cannot attach a file to a mail')" >&2; return 1; }
            python3 -I "$REPO/lib/launch.py" "$OS" --url "$1" >/dev/null 2>&1 && return 0
            link_nothing; return 1 ;;
    esac
    echo "$(tl 'only a web or a mail address opens from here')" >&2
    return 1
}
link_nothing() {   # a link the system's opener did not take: a card, since a click in foot shows no terminal line, and the line too
    _lnw=$(tl 'nothing on this machine opens links')
    notify_send x-spark-shell.links "$_lnw" ''
    echo "$_lnw" >&2
}
cmd_desktop() {
    case ${1:-} in --link) shift; link_open "$@"; return ;; esac   # foot's: a link clicked in the terminal
    case ${1:-} in --trial) shift; trial_timer "$@"; return ;; esac   # before the config: a bad line in it never keeps a screen from going back
    case ${1:-}:${2:-} in pad:show) config_mend ;; esac   # they set PAD_SHOW again: a bad value of it does not stop them
    config_load
    [ "$OS" = Darwin ] || pm_detect
    case ${1:-} in
        on) shift; cmd_on desktop "$@"; return ;;
        off) shift; cmd_off desktop "$@"; return ;;
        wallpaper) refuse "$(tl 'the wallpaper is a theme word now: spark-shell theme wallpaper %s' "${2:-X}")" ;;
        apps|tools) cmd_apps_verb; return ;;
        keep) shift; layout_save "$@"; return ;;
        forget) shift; layout_delete "$@"; return ;;
        --ask) cmd_panel layout; return ;;
        --pending) layout_pending; return ;;
        --full-back) shift; files_full_watch "$@"; return ;;   # the files provider's: a video played over full screen has ended
        --motion) theme_load 2>/dev/null || :; ART_STILLS_READ=1; motion_follow; return ;;   # sway's exec_always: it has read the stills file just now
        --screens) theme_load 2>/dev/null || :; art_screens_changed; return ;;   # the bar's output events: a screen came, went, moved or turned
        --chat) python3 -I "$REPO/lib/home.py" open "$REPO/spark-shell" chat; return ;;
        home) if [ "${2:-}" = --file ]; then shift 2; home_view "$@"; else home_open "${2:-}"; fi; return ;;
        voice) shift; voice_cmd "$@"; return ;;
        memory) shift; memory_cmd_desktop "$@"; return ;;
        keys) layout_keys; return ;;
        lock) theme_load 2>/dev/null || :; if [ "${2:-}" = --warm ]; then lock_warm; else layout_lock; fi; return ;;   # --warm: the lock's stills made ahead (lock_warm_soon)
        idle) shift; theme_load 2>/dev/null || :; layout_idle "$@"; return ;;   # a failed palette must not keep the lock away
        network) shift; layout_network "$@"; return ;;
        time) shift; layout_time "$@"; return ;;
        display) shift; layout_display "$@"; return ;;
        keyboard) shift; layout_keyboard "$@"; return ;;
        mouse|touchpad) _di=$1; shift
            [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS -- use System Settings')"
            if [ "$#" = 0 ]; then panel_title "$_di"; else [ "$#" = 2 ] || refuse "$(tl '%s takes a setting and its value: %s' "$_di" "$(input_said "$_di")")"; input_setting "$_di" "$1" "$2"; fi
            return ;;
        pointer) refuse "$(tl 'no pointer command -- run spark-shell desktop mouse')" ;;
        portals) layout_portals; return ;;
        --machine) case ${2:-all} in all|now|tick) machine_write "${2:-all}"; return ;; *) refuse "--machine takes all, now or tick" ;; esac ;;   # the tests' door to machine_write
        screen|screens) shift; layout_screen "$@"; return ;;
        touch) shift; layout_touch "$@"; return ;;
        window) shift; layout_window "$@"; return ;;
        pad) shift; layout_pad "$@"; return ;;
        capture) shift; layout_capture "$@"; return ;;
        notifications) shift; layout_notifications "$@"; return ;;
        hold) shift; layout_hold "$@"; return ;;
        clipboard) shift; cmd_clipboard "$@"; return ;;
        media) shift; layout_media "$@"; return ;;
        storage) shift; layout_storage "$@"; return ;;
        power) shift; layout_power "$@"; return ;;
        --first)   # home at the first login, nothing at the later ones; it ends, and leaves no shell (#502). A sway config
            # changed by hand may still run it in a terminal window: there, on a pts, it ends in your shell, as before. What
            # sway starts holds sway's own stdin, the console (/dev/tty1), and that is no window
            kb_keep   # before the stamp: a first login follows the system's layout from now on
            if [ ! -f "$LAYOUT_SEEN" ]; then
                { mkdir_private "$(dirname "$LAYOUT_SEEN")" && : > "$LAYOUT_SEEN"; } 2>/dev/null || true
                if [ -n "${WAYLAND_DISPLAY:-}" ] && term_here; then bar_panel_open ''; fi
            fi
            case $(tty 2>/dev/null) in /dev/pts/*) ;; *) return 0 ;; esac
            # the config's exports stay out of the shell (PROMPT is zsh's)
            # shellcheck disable=SC2086   # the -u words, split on purpose
            rm -rf "$TMP"; trap - EXIT; exec env $CONFIG_UNSET "${SHELL:-/bin/sh}" ;;
        ''|-*) ;;
        *) layout_need "$@"; return ;;
    esac
    layout_start ''
}
# the idle screen goes once the lock is up (the lock returns then)
idle_exec() {   # idle_exec -> the idle watcher's command
    _l="$REPO/spark-shell desktop lock || $(wm_lock_fallback)"
    _ii=0; [ "${DISPLAY_IDLE:-10}" = 0 ] || _ii=$((DISPLAY_IDLE * 60))
    _il=0; [ "${DISPLAY_LOCK:-15}" = 0 ] || _il=$((DISPLAY_LOCK * 60))
    wm_idle_cmd "$_l" "$_ii" "$_il"
}
# a foot window a screen, tiled alone, no gaps: fullscreen foot is solid
IDLE_APP="spark-idle"
IDLE_ALPHA=0.8
IDLE_FROM=$STATE_DIR/idle.from   # PORT<tab>NAME a line, the focused screen last
layout_idle() {   # layout_idle [off|--clock|--side]
    case ${1:-} in
        --clock) trap 'idle_back; exit 0' INT TERM HUP; idle_clock; idle_back; return ;;
        --side) trap 'idle_back; exit 0' INT TERM HUP; idle_side; idle_back; return ;;
        off) wm_up || return 0
            idle_back
            return 0 ;;
        '') ;;
        *) refuse "$(tl 'idle takes off, or nothing: the idle screen now')" ;;
    esac
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own desktop')"
    wm_up || refuse "$(tl "the idle screen is the desktop's: run it inside it")"
    term_here || refuse "$(term_missing)"
    ! idle_up || return 0
    theme_load
    _sz=$(look_font_size); : "${_sz:=12}"
    # the focused screen's last, so the focus ends there
    screens_json | jq -r '[.[] | select(.active and (.current_workspace // "") != "" and .current_workspace != "idle" and (.current_workspace | startswith("idle ") | not))]
        | (map(select(.focused | not)) + map(select(.focused)))[] | [.name, .current_workspace] | @tsv' > "$TMP/idle.from" 2>/dev/null || :
    [ ! -s "$TMP/idle.from" ] || { mkdir_private "$STATE_DIR"; cat "$TMP/idle.from" > "$IDLE_FROM"; }
    wm_bars_mode invisible >/dev/null 2>&1 || :
    idle_rest_begin
    _ia=$IDLE_ALPHA; [ "$DISPLAY_SAVER" != art ] || _ia=0   # the art: each screen's own still, nothing over it but the clock
    _fs=$(font_spec); _foot=$(term_window_cmd "$IDLE_APP" "${_fs%%:*}" "$((_sz * 2))" "$_ia" "$HEX_BG" "$REPO/spark-shell desktop idle")
    # the main screen last: the focus ends on the clock
    _main=$(idle_main)
    screens_json | jq -r --arg m "$_main" '.[] | select(.active and .name != $m) | .name' 2>/dev/null | while IFS= read -r _o; do
        case $_o in *[\"\\]*) continue ;; esac
        wm_send "mouse_warping none; focus output \"$_o\"; workspace \"idle $_o\"; gaps inner current set 0; gaps outer current set 0; exec $_foot --side; mouse_warping output" >/dev/null 2>&1 || :
    done
    _at=''; case $_main in ''|*[\"\\]*) ;; *) _at="focus output \"$_main\"; " ;; esac
    wm_send "mouse_warping none; ${_at}workspace idle; exec $_foot --clock; mouse_warping output" >/dev/null 2>&1 || refuse "$(tl 'could not open the idle screen')"
}
idle_main() {   # -> the main screen when on, else the focused one
    screens_json | jq -r --arg m "$(screen_main || :)" '[.[] | select(.active)] as $on
        | ([$on[] | select($m != "" and (.name == $m or ([.make, .model, .serial] | map(if . == null or . == "" then "Unknown" else . end) | join(" ")) == $m))]
           + [$on[] | select(.focused)] + $on)[0].name // empty' 2>/dev/null || :
}
idle_windows() {   # -> "ID PID" of each window of the idle screen, by its program's words: a terminal's program, or a host it is on, can take any app id (foot's OSC 176). One whose words cannot be read counts
    wm_tree | jq -r --arg a "$IDLE_APP" '.. | objects | select(.app_id? == $a) | "\(.id) \(.pid // 0)"' 2>/dev/null | while read -r _iwi _iwp; do
        [ ! -r "$BAR_PROC/$_iwp/cmdline" ] || tr '\0' ' ' < "$BAR_PROC/$_iwp/cmdline" | grep -qF -- "$IDLE_APP" || continue
        printf '%s %s\n' "$_iwi" "$_iwp"
    done
}
idle_up() { idle_windows | grep -q .; }
idle_back() {   # never a toggle: off and each window's end may all run it
    wm_up || return 0
    if wm_workspaces | jq -e '[.[] | select((.visible or .focused) and (.name == "idle" or (.name | startswith("idle "))))] | length > 0' >/dev/null 2>&1; then
        _ib=''
        [ -f "$IDLE_FROM" ] && while IFS="$TAB" read -r _io _iw; do
            [ -n "$_iw" ] || { _iw=$_io; _io=''; }
            case $_io$_iw in *[\"\\]*) continue ;; esac   # sway cannot quote it
            case $_iw in ''|idle|'idle '*) continue ;; esac
            [ -z "$_io" ] || _ib="$_ib focus output \"$_io\";"
            _ib="$_ib workspace \"$_iw\";"
        done < "$IDLE_FROM" || :
        if [ -n "$_ib" ]; then wm_send "mouse_warping none;$_ib mouse_warping output" >/dev/null 2>&1 || :   # one command: two ways out cannot cross
        else wm_send "workspace back_and_forth" >/dev/null 2>&1 || :; fi
    fi
    [ "$DESKTOP_BAR" != yes ] || wm_bars_mode dock >/dev/null 2>&1 || :
    idle_rest_end
    idle_close
}
IDLE_STILL=$STATE_DIR/idle.still   # the loops were stopped for the idle screen: they play again after it
IDLE_HUSH=$STATE_DIR/idle.hush   # the idle screen holds the notifications: they show after it
idle_rest_begin() {   # the art shows still and clean: the loops stopped (on battery, under any saver), the notifications out of sight; each noted to undo
    if [ "$DISPLAY_SAVER" = art ] || on_battery; then
        if [ -n "$(motion_ours)" ] || [ -f "$(motion_want)" ]; then mkdir_private "$STATE_DIR"; : > "$IDLE_STILL"; motion_stop; fi
    fi
    if [ "$DISPLAY_SAVER" = art ] && notify_hush; then mkdir_private "$STATE_DIR"; : > "$IDLE_HUSH"; fi
}
idle_rest_end() {   # what the idle screen held, back as it was; nothing it did not change
    if [ -f "$IDLE_HUSH" ]; then rm -f "$IDLE_HUSH"; notify_unhush; fi
    if [ -f "$IDLE_STILL" ]; then rm -f "$IDLE_STILL"; theme_load 2>/dev/null || :; motion_follow; fi
}
idle_relook() {   # a theme applied: the clock of an idle screen that is up draws in the new palette. A saver and the clock alone take
    # it from their terminal's slots, which the theme repainted; the clock over the art is told (USR1), as it draws in the palette's own colors
    idle_windows | while read -r _ _irw; do
        for _irc in $(pgrep -P "$_irw" 2>/dev/null); do
            ! tr '\0' ' ' 2>/dev/null < "$BAR_PROC/$_irc/cmdline" | grep -qF -- 'desktop idle --clock' || kill -USR1 "$_irc" 2>/dev/null || :
        done
    done
}
idle_close() {   # all but this shell's parent foot
    idle_windows | while read -r _ic _icp; do [ "$_icp" = "${PPID:-0}" ] || wm_on "con_id=$_ic" "kill" >/dev/null 2>&1 || :; done
}
idle_wait() {   # idle_wait SECONDS -> 0 on input, 1 when the time ran out or the clock was told a theme applied
    _iw=0
    while [ "$_iw" -lt "$1" ] && [ -z "${_irl:-}" ]; do
        [ -z "$(dd bs=1 count=1 2>/dev/null | od -An -tx1 | tr -d ' \n')" ] || return 0
        _iw=$((_iw + 1))
    done
    return 1
}
idle_clock_end() { { printf '\033[?1003l\033[?25h\033[0m'; [ -z "${_ist:-}" ] || stty "$_ist"; } 2>/dev/null || :; }   # mouse reports off, cursor back
saver_version() { sed -n 's/^VERSION = "\(.*\)".*/\1/p' "$REPO/lib/saver.py" 2>/dev/null; }   # read without python3
saver_list() {   # -> the savers that run here, the one in use among them: clock and art, and the animations where python3 runs one
    _svl="$SAVER_OWN"; ! saver_can || _svl="$SAVER_OWN $SAVER_NAMES"
    case " $_svl " in *" ${DISPLAY_SAVER:-clock} "*) ;; *) _svl="$_svl ${DISPLAY_SAVER:-clock}" ;; esac
    printf '%s\n' "$_svl"
}
saver_step() {   # saver_step NAME -> the receipt; 1 when refused (theme saver, display saver before v0.193)
    _p=$(saver_problem "$1"); [ -z "$_p" ] || { echo "$_p"; return 1; }
    config_set DISPLAY_SAVER "$1" >/dev/null; DISPLAY_SAVER=$1; export DISPLAY_SAVER
    echo "$(tl 'idle screen shows %s' "$(saver_words "$1")")"
}
saver_can() { case ${SAVER_CAN_NOW:-} in 1) return 0 ;; 0) return 1 ;; esac; _sver=$(saver_version); [ -n "$_sver" ] && [ "$(python3 -I "$REPO/lib/saver.py" --version 2>/dev/null)" = "$_sver" ]; }   # a real python3, not a stub
saver_enum() { _sve=''; for _sn in $SAVER_OWN $SAVER_NAMES; do _sve="${_sve:+$_sve|}$_sn"; done; printf '%s' "$_sve"; }   # clock|art|... for a tool's enum, with no process started
saver_known() { for _sn in $SAVER_OWN $SAVER_NAMES; do [ "$_sn" != "$1" ] || return 0; done; return 1; }   # saver_known NAME
saver_words() { case $1 in clock) echo "$(tl 'the clock alone')" ;; art) echo "$(tl 'the art, the clock over it')" ;; *) echo "$(tl 'the %s screensaver' "$1")" ;; esac; }   # saver_words NAME
saver_problem() {   # saver_problem NAME -> why not, or nothing
    if ! saver_known "$1"; then echo "$(tl 'saver takes clock, art, spark, starfield or drift')"; return 0; fi
    case " $SAVER_OWN " in *" $1 "*) return 0 ;; esac
    saver_can || echo "$(tl 'saver %s needs python3, which cannot run it here' "$1")"
}
idle_plate() {   # the clock's colors over the art: the palette's own, on a plate of its background, whatever the terminal's slots
    theme_load 2>/dev/null || :
    _pl=$(hex_rgb "#${HEX_BG:-242424}" | awk '{ printf "48;2;%d;%d;%d", $1, $2, $3 }'); _pa=$(hex_rgb "#${HEX_ACCENT:-24acd4}" | awk '{ printf "38;2;%d;%d;%d", $1, $2, $3 }'); _pd=$(hex_rgb "#${HEX_FG:-ffffff}" | awk '{ printf "38;2;%d;%d;%d", $1, $2, $3 }')
}
idle_clock() {   # the time and the date, each minute; USR1 (idle_relook): a theme applied, the next frame wears it
    _irl=''; trap '_irl=1' USR1   # first: a saver running meanwhile is no reason for the window to close
    case " $SAVER_OWN " in *" ${DISPLAY_SAVER:-clock} "*) ;; *) if saver_can; then python3 -I "$REPO/lib/saver.py" "$DISPLAY_SAVER" && return 0; fi ;; esac   # a failure falls through to the clock
    [ "${DISPLAY_SAVER:-clock}" != art ] || [ "$(art_of "${THEME:-none}" | jq -r .clock 2>/dev/null)" != false ] || { idle_side; return 0; }   # a family that rests without a clock
    _pl=''; [ "${DISPLAY_SAVER:-clock}" != art ] || idle_plate
    printf '\033[?25l'; trap 'idle_clock_end; idle_back; exit 0' INT TERM HUP
    _a='38;5;16'; _m='38;5;20'   # foot.ini's slots 16 and 20: accent and muted
    _ist=''   # a byte at a time, every mouse move reported
    if [ -t 0 ]; then _ist=$(stty -g 2>/dev/null) && stty -icanon -echo min 0 time 10 2>/dev/null && printf '\033[?1003h' || _ist=''; fi
    while :; do
        if [ -n "$_irl" ]; then _irl=''; [ -z "$_pl" ] || idle_plate; fi   # the slots' colors the theme repainted itself
        bat_look || :   # the battery's warning and its last level come with the idle screen up too, the bar hidden or not
        # shellcheck disable=SC2046   # two numbers, split on purpose
        set -- $(stty size 2>/dev/null || echo 24 80)
        _h=${1:-24}; _d=$(lang_date '%A %e %B' | tr -s ' ')
        printf '\033[2J'
        if [ "$_h" -ge 9 ] && [ "${2:-80}" -ge 38 ] && [ -n "$_pl" ]; then   # over the art: each line on its plate, a cell of it either side
            clock_rows | { _y=$((_h - 7)); while IFS= read -r _l; do printf '\033[%s;2H\033[%s;%sm %s ' "$_y" "$_pl" "$_pa" "$_l"; _y=$((_y + 1)); done; }
            printf '\033[0m\033[%s;2H\033[%s;%sm %s \033[0m' $((_h - 1)) "$_pl" "$_pd" "$_d"
        elif [ "$_h" -ge 9 ] && [ "${2:-80}" -ge 38 ]; then
            clock_rows | { _y=$((_h - 7)); while IFS= read -r _l; do printf '\033[%s;3H\033[%sm%s' "$_y" "$_a" "$_l"; _y=$((_y + 1)); done; }
            printf '\033[0m\033[%s;3H\033[%sm%s\033[0m' $((_h - 1)) "$_m" "$_d"
        else
            printf '\033[%s;3H\033[%sm%s\033[%s;3H\033[%sm%s\033[0m' $((_h - 2)) "$_a" "$(clock_text)" $((_h - 1)) "$_m" "$_d"
        fi
        _s=$(date +%S); _s=${_s#0}
        if [ -n "$_ist" ]; then ! idle_wait $((60 - ${_s:-0})) || break
        else
            sleep $((60 - ${_s:-0})) & _isl=$!
            wait "$_isl" || [ -n "$_irl" ] || break
            kill "$_isl" 2>/dev/null || :   # told mid-minute: its sleep is waited on no more
        fi
    done
    idle_clock_end
}
idle_side() {   # the saver without its clock, or nothing
    case ${DISPLAY_SAVER:-clock} in
        clock|art|drift) ;;   # nothing to draw without the clock
        *) if saver_can; then python3 -I "$REPO/lib/saver.py" "$DISPLAY_SAVER" --no-clock && return 0; fi ;;
    esac
    printf '\033[?25l\033[2J'; trap 'idle_clock_end; idle_back; exit 0' INT TERM HUP
    _ist=''
    if [ -t 0 ]; then _ist=$(stty -g 2>/dev/null) && stty -icanon -echo min 0 time 10 2>/dev/null && printf '\033[?1003h' || _ist=''; fi
    while :; do
        if [ -n "$_ist" ]; then ! idle_wait 60 || break
        else sleep 60 & wait $! || break; fi
    done
    idle_clock_end
}
idle_restart() {
    wm_up || return 0
    # never another session's swayidle
    wm_idle_stop "$REPO/spark-shell desktop lock"
    wm_exec "$(idle_exec)" >/dev/null 2>&1 || :
}
idle_words() { if [ "$1" = 0 ]; then echo "$(tl never)"; elif [ "$1" = 1 ]; then echo "$(tl 'after 1 minute')"; else echo "$(tl 'after %s minutes' "$1")"; fi; }   # idle_words MINUTES
layout_display() {   # layout_display [idle|lock N | saver [NAME] | brightness N|up|down [NAME]]
    case ${1:-} in
        '') _sv=''; [ "$DISPLAY_SAVER" = clock ] || _sv=" $PANEL_SEP $(tl '%s screensaver' "$DISPLAY_SAVER")"
            echo "$(tl 'idle screen %s%s %s lock screen %s' "$(idle_words "$DISPLAY_IDLE")" "$_sv" "$PANEL_SEP" "$(idle_words "$DISPLAY_LOCK")")"
            [ "$OS" = Darwin ] || if wm_session; then light_levels | jq -r 'to_entries[] | "brightness \(.key) \(.value)%"'; else _b=$(light_get); [ -z "$_b" ] || echo "brightness $_b%"; fi ;;
        idle|lock) _k=DISPLAY_IDLE; [ "$1" = idle ] || _k=DISPLAY_LOCK
            case ${2:-} in 0|[1-9]|[1-9][0-9]|[1-9][0-9][0-9]) ;; never) set -- "$1" 0 ;; *) refuse "$(tl 'display %s takes minutes, 0 to 999 (0: never)' "$1")" ;; esac
            [ "$DESKTOP" = sway ] || refuse "DESKTOP=$DESKTOP -- spark-shell on desktop first"
            config_set "$_k" "$2" >/dev/null; eval "$_k=\$2"; export "${_k?}"
            desktop_file_apply; idle_restart
            if [ "$1" = idle ]; then echo "$(tl 'idle screen %s' "$(idle_words "$2")")"; else echo "$(tl 'lock screen %s' "$(idle_words "$2")")"; fi ;;
        saver) verb_moved 'desktop display saver' 'theme saver'   # theme's since v0.193
            if [ -z "${2:-}" ]; then
                for _x in $SAVER_OWN $SAVER_NAMES; do if [ "$_x" = "$DISPLAY_SAVER" ]; then echo "$PANEL_TICK $_x"; else echo "  $_x"; fi; done; return 0; fi
            _p=$(saver_problem "$2"); [ -z "$_p" ] || refuse "display $_p"
            [ "$DESKTOP" = sway ] || refuse "DESKTOP=$DESKTOP -- spark-shell on desktop first"
            saver_step "$2" ;;
        brightness) light_set "${2:-}" "${3:-}" ;;
        *) refuse "display takes idle N, lock N, saver NAME or brightness N|up|down [NAME]" ;;
    esac
}

# Input settings: the keyboard's, the mouse's and the touchpad's (v0.169), each written as its own config key
INPUT_KEYS='MOUSE_SPEED MOUSE_ACCEL MOUSE_SCROLL MOUSE_SCROLL_SPEED MOUSE_PRIMARY TOUCHPAD_SPEED TOUCHPAD_TAP TOUCHPAD_SCROLL TOUCHPAD_SCROLL_SPEED TOUCHPAD_CLICK TOUCHPAD_TYPING_OFF TOUCHPAD_MOUSE_OFF KEY_REPEAT_DELAY KEY_REPEAT_RATE KEY_CAPS KEY_COMPOSE'
input_spec() {
    case $1:$2 in
        mouse:speed) input_key=MOUSE_SPEED; input_targets=pointer; input_command=pointer_accel ;;
        mouse:acceleration) input_key=MOUSE_ACCEL; input_targets=pointer; input_command=accel_profile ;;
        mouse:natural-scroll) input_key=MOUSE_SCROLL; input_targets=pointer; input_command=natural_scroll ;;
        mouse:scroll-speed) input_key=MOUSE_SCROLL_SPEED; input_targets=pointer; input_command=scroll_factor ;;
        mouse:primary) input_key=MOUSE_PRIMARY; input_targets=pointer; input_command=left_handed ;;
        touchpad:speed) input_key=TOUCHPAD_SPEED; input_targets=touchpad; input_command=pointer_accel ;;
        touchpad:tap) input_key=TOUCHPAD_TAP; input_targets=touchpad; input_command=tap ;;
        touchpad:natural-scroll) input_key=TOUCHPAD_SCROLL; input_targets=touchpad; input_command=natural_scroll ;;
        touchpad:scroll-speed) input_key=TOUCHPAD_SCROLL_SPEED; input_targets=touchpad; input_command=scroll_factor ;;
        touchpad:right-click) input_key=TOUCHPAD_CLICK; input_targets=touchpad; input_command=click_method ;;
        touchpad:typing-off) input_key=TOUCHPAD_TYPING_OFF; input_targets=touchpad; input_command=dwt ;;
        touchpad:mouse-off) input_key=TOUCHPAD_MOUSE_OFF; input_targets=touchpad; input_command=events ;;
        keyboard:repeat-delay) input_key=KEY_REPEAT_DELAY; input_targets=keyboard; input_command=repeat_delay ;;
        keyboard:repeat-rate) input_key=KEY_REPEAT_RATE; input_targets=keyboard; input_command=repeat_rate ;;
        keyboard:caps) input_key=KEY_CAPS; input_targets=keyboard; input_command=xkb_options ;;
        keyboard:compose) input_key=KEY_COMPOSE; input_targets=keyboard; input_command=xkb_options ;;
        *) return 1 ;;
    esac
}
input_json() {   # -> the input settings as JSON, KEY: value, for the rows' steps and switches
    for _ij in $INPUT_KEYS; do eval "_iv=\${$_ij:-}"; printf '%s\t%s\n' "$_ij" "$_iv"; done | jq -Rn '[inputs | split("\t") | {(.[0]): .[1]}] | add // {}'
}
input_said() {   # input_said mouse|touchpad|keyboard -> what its verbs take, for a refusal
    case $1 in
        mouse) echo 'speed -1 to 1, acceleration adaptive|flat, natural-scroll on|off, scroll-speed 0.5|1|1.5|2|3, primary left|right' ;;
        keyboard) echo 'repeat-delay 100 to 2000, repeat-rate 0 to 100, caps caps|control|escape, compose none|ralt|menu|rwin' ;;
        *) echo 'speed -1 to 1, tap on|off, natural-scroll on|off, scroll-speed 0.5|1|1.5|2|3, right-click standard|fingers|corners, typing-off on|off, mouse-off on|off' ;;
    esac
}
input_valid() {
    case $1 in
        MOUSE_SCROLL|TOUCHPAD_TAP|TOUCHPAD_SCROLL|TOUCHPAD_TYPING_OFF|TOUCHPAD_MOUSE_OFF) case $2 in on|off) return 0 ;; esac ;;
        MOUSE_ACCEL) case $2 in adaptive|flat) return 0 ;; esac ;;
        MOUSE_PRIMARY) case $2 in left|right) return 0 ;; esac ;;
        TOUCHPAD_CLICK) case $2 in standard|fingers|corners) return 0 ;; esac ;;
        MOUSE_SCROLL_SPEED|TOUCHPAD_SCROLL_SPEED) case $2 in 0.5|1|1.5|2|3) return 0 ;; esac ;;
        KEY_CAPS) case $2 in caps|control|escape) return 0 ;; esac ;;
        KEY_COMPOSE) case $2 in none|ralt|menu|rwin) return 0 ;; esac ;;
        MOUSE_SPEED|TOUCHPAD_SPEED) [ ${#2} -le 32 ] && printf '%s\n' "$2" | LC_ALL=C awk '/^-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?$/ { if ($0 + 0 >= -1 && $0 + 0 <= 1) ok = 1 } END { exit !ok }' && return 0 ;;
        KEY_REPEAT_DELAY|KEY_REPEAT_RATE)
            case $2 in ''|*[!0-9]*|0[0-9]*) return 1 ;; esac
            if [ "$1" = KEY_REPEAT_DELAY ]; then [ "$2" -ge 100 ] && [ "$2" -le 2000 ] && return 0
            else [ "$2" -le 100 ] && return 0; fi ;;
    esac
    return 1
}
input_label() {   # input_label SECTION VERB -> the setting's name in a done or an undo line, its section first: touchpad right click
    case $1:$2 in
        mouse:speed) tl 'mouse speed' ;; mouse:acceleration) tl 'mouse acceleration' ;; mouse:natural-scroll) tl 'mouse natural scroll' ;;
        mouse:scroll-speed) tl 'mouse scroll speed' ;; mouse:primary) tl 'mouse primary button' ;;
        touchpad:speed) tl 'touchpad speed' ;; touchpad:tap) tl 'touchpad tap to click' ;; touchpad:natural-scroll) tl 'touchpad natural scroll' ;;
        touchpad:scroll-speed) tl 'touchpad scroll speed' ;; touchpad:right-click) tl 'touchpad right click' ;;
        touchpad:typing-off) tl 'touchpad pause while typing' ;; touchpad:mouse-off) tl 'touchpad pause with a mouse' ;;
        keyboard:repeat-delay) tl 'keyboard repeat delay' ;; keyboard:repeat-rate) tl 'keyboard repeat rate' ;;
        keyboard:caps) tl 'keyboard caps lock key' ;; keyboard:compose) tl 'keyboard compose key' ;;
        *) printf '%s %s' "$1" "$2" ;;
    esac
}
input_word() {   # input_word KEY VALUE -> the value as the page says it: standard, two fingers, 600 ms, 25/s
    case $1:$2 in
        MOUSE_SPEED:*|TOUCHPAD_SPEED:*) _iw=$(pointer_speed_word "$2"); if [ "$_iw" = "$2" ]; then lang_num "$2"; else tl "$_iw"; fi ;;
        *_SCROLL_SPEED:1) tl 'standard' ;; *_SCROLL_SPEED:*) lang_num "${2}x" ;;
        KEY_REPEAT_DELAY:*) tl '%s ms' "$2" ;; KEY_REPEAT_RATE:0) tl 'off' ;; KEY_REPEAT_RATE:*) printf '%s/s' "$2" ;;
        KEY_CAPS:caps) tl 'caps lock' ;; KEY_CAPS:control) tl 'ctrl' ;; KEY_CAPS:escape) tl 'esc' ;;
        KEY_COMPOSE:ralt) tl 'right alt' ;; KEY_COMPOSE:rwin) tl 'right super' ;;
        TOUCHPAD_CLICK:fingers) tl 'two fingers' ;; TOUCHPAD_CLICK:corners) tl 'bottom right corner' ;;
        *) tl "$2" ;;
    esac
}
input_caps() { case $1 in control) echo ctrl:nocaps ;; escape) echo caps:escape ;; *) echo caps:capslock ;; esac; }
POINTER_SPEEDS='-1:slowest -0.5:slow 0:standard 0.5:fast 1:fastest'   # a speed and its word, for the rows and the status
pointer_speed_word() {   # pointer_speed_word SPEED -> its word, or the number where it has none
    for _psw in $POINTER_SPEEDS; do [ "${_psw%%:*}" != "$1" ] || { echo "${_psw#*:}"; return 0; }; done
    echo "$1"
}
input_xkb() {   # input_xkb CAPS COMPOSE -> the keyboard's xkb options: what Caps Lock is, then the compose key's
    case $2 in ralt|menu|rwin) printf '%s,compose:%s\n' "$(input_caps "$1")" "$2" ;; *) input_caps "$1" ;; esac
}
input_sway() {   # input_sway KEY VALUE -> the value as sway's input command takes it
    case $1:$2 in
        KEY_CAPS:*) input_xkb "$2" "$KEY_COMPOSE" ;;
        KEY_COMPOSE:*) input_xkb "$KEY_CAPS" "$2" ;;
        MOUSE_PRIMARY:right) echo enabled ;; MOUSE_PRIMARY:*) echo disabled ;;
        TOUCHPAD_CLICK:corners) echo button_areas ;; TOUCHPAD_CLICK:fingers) echo clickfinger ;; TOUCHPAD_CLICK:*) ;;   # standard: the touchpad's own, said by no line
        TOUCHPAD_MOUSE_OFF:on) echo disabled_on_external_mouse ;; TOUCHPAD_MOUSE_OFF:*) echo enabled ;;
        *:on) echo enabled ;; *:off) echo disabled ;;
        *) printf '%s\n' "$2" ;;
    esac
}
input_live() {
    _input_value=$(input_sway "$1" "$2")
    [ -n "$_input_value" ] || return 0   # the device's own: no command says it, input_setting reloads
    for _input_type in $input_targets; do
        wm_input_type "$_input_type" "$input_command" "$_input_value" >/dev/null 2>&1 || return 1
    done
}
input_setting() {
    [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ] || { echo "$(tl 'input settings need the sway desktop')"; return 1; }
    input_spec "$1" "$2" && input_valid "$input_key" "$3" || { echo "$(tl '%s %s takes %s' "$1" "$2" "$(input_takes "$1" "$2")")"; return 1; }
    input_old=
    eval "input_old=\$$input_key"
    if wm_session; then
        if ! input_live "$input_key" "$3"; then
            input_live "$input_key" "$input_old" || :
            echo "$(tl '%s did not apply %s %s, setting unchanged' "$WM_NAME" "$1" "$2")"; return 1
        fi
    fi
    config_set "$input_key" "$3" >/dev/null
    export "$input_key=$3"
    desktop_file_apply
    [ -n "$(input_sway "$input_key" "$3")" ] || ! wm_session || desktop_reload   # the device's own has no command: a reload resets each device, then gives it the config's lines
    echo "$(tl '%s: %s' "$(input_label "$1" "$2")" "$(input_word "$input_key" "$3")")"
}
input_takes() {   # input_takes SECTION VERB -> what it takes, as input_said says it: on|off
    input_said "$1" | tr ',' '\n' | sed 's/^ //' | awk -v v="$2" '$1 == v { $1 = ""; sub(/^ /, ""); print; exit }'
}

# TOUCH: a touchscreen or a pen tablet, each on the screen screens.conf maps it to by its id (sway's map_to_output, read at
# each login and by the login screen). A mapped one turns with its screen and is off while that screen is unplugged.
# Automatic is sway's own choice: a built-in one on the built-in screen, any other across all the screens
touch_devices() {   # -> ID<tab>NAME<tab>SHARED a touchscreen or pen; SHARED 1 where two have one id, which sway cannot tell apart
    wm_session || return 0
    wm_inputs | jq -r 'def text: tostring | explode | map(select(. > 31 and . != 127)) | implode | .[0:60];
        [.[]? | select(.type == "touch" or .type == "tablet_tool")] | group_by(.identifier) | .[]
        | [(.[0].identifier | tostring), (.[0].name // "" | text), (if length > 1 then "1" else "" end)] | @tsv' 2>/dev/null || :
}
touch_id_ok() { case $1 in *' '*) return 1 ;; esac; screen_id_ok "$1"; }   # touch_id_ok ID -> 0 for an id screens.conf may hold: a screen id's characters, no space (sway puts _ for one)
touch_conf() {   # touch_conf ID < LINES -> the screen ID's last map_to_output line names, quoted or not; touch_conf ID LINE < LINES -> the lines, ID's mapping put in place of the first such line (LINE empty: none)
    awk -v d="$1" -v n="${2:-}" -v put="$#" '
        $1 == "input" && ($2 == d || $2 == "\"" d "\"") && $3 == "map_to_output" {
            r = $0; sub(/^[ \t]*input[ \t]+[^ \t]+[ \t]+map_to_output[ \t]+/, "", r); sub(/[ \t]+$/, "", r)
            if (r ~ /^".*"$/) r = substr(r, 2, length(r) - 2)
            last = r; if (put == 2 && !done && n != "") print n; done = 1; next }
        put == 2 { print }
        END { if (put == 2 && !done && n != "") print n; if (put == 1 && last != "") print last }'
}
touch_mapped() { [ ! -f "$SCREENS_CONF" ] || touch_conf "$1" < "$SCREENS_CONF"; }   # touch_mapped ID -> the screen screens.conf puts it on, as it names it; nothing for automatic
touch_port() {   # touch_port REF [on] -> the port of the plugged-in screen REF names, as sway matches it (any case); with on, only an active one
    screen_rows | awk -F '\t' -v r="$1" -v on="${2:-}" '(tolower($2) == tolower(r) || tolower($1) == tolower(r)) && (on == "" || $3 == "on") { print $1; exit }'
}
touch_builtin() {   # touch_builtin ID -> 0 where the device hangs off a platform device, as sway tells a built-in one (udev's ID_PATH platform-...)
    _tbv=${1%%:*}; _tbn=${1#*:}; _tbp=${_tbn%%:*}; _tbn=${_tbn#*:}
    _tbs=$(cd -P "$BAR_SYS/devices" 2>/dev/null && pwd) || return 1
    for _tbd in "$BAR_SYS"/class/input/input*; do
        [ "$(LC_ALL=C awk '{ gsub(/^[ \t]+|[ \t]+$/, ""); gsub(/[^[:graph:]]/, "_"); print; exit }' "$_tbd/name" 2>/dev/null)" = "$_tbn" ] || continue   # sway's spelling of a name
        _tbx=$(cat "$_tbd/id/vendor" "$_tbd/id/product" 2>/dev/null | tr '\n' ' ')
        case $_tbx in *[!0-9a-fA-F\ ]*|'') continue ;; esac
        # shellcheck disable=SC2046,SC2086   # two hex words, split on purpose
        [ "$(printf '%d %d ' $(printf '0x%s ' $_tbx))" = "$_tbv $_tbp " ] || continue   # sysfs says them in hex, sway in decimal
        [ "$(cat "$_tbd/id/bustype" 2>/dev/null)" != 0005 ] || continue   # Bluetooth: udev gives it no ID_PATH, so sway never calls it built in
        _tbd=$(cd -P "$_tbd" 2>/dev/null && pwd) || continue; _tbf=''
        while [ "${_tbd#"$_tbs"/}" != "$_tbd" ]; do
            case $(cd -P "$_tbd/subsystem" 2>/dev/null && pwd) in */bus/platform) _tbf=1 ;; */bluetooth) _tbf=''; break ;; esac
            _tbd=${_tbd%/*}
        done
        [ -z "$_tbf" ] || return 0
    done
    return 1
}
touch_auto() {   # touch_auto ID -> what sway's own choice puts it on now: the one active built-in screen's port for a built-in one, else *
    if touch_builtin "$1"; then
        _tab=$(screen_rows | awk -F '\t' '$3 == "on" && $1 ~ /^(eDP|LVDS|DSI)-/ { n++; p = $1 } END { if (n == 1) print p }')
        [ -z "$_tab" ] || { printf '%s' "$_tab"; return 0; }
    fi
    printf '*'
}
touch_json() {   # -> [{id, name, screen, auto, shared, ok}] for the display page: screen its port, auto, or nothing where its screen is unplugged
    touch_devices | while IFS="$TAB" read -r _tji _tjn _tjs; do
        _tjr=$(touch_mapped "$_tji"); if [ -z "$_tjr" ]; then _tjw=auto; else _tjw=$(touch_port "$_tjr"); fi
        _tjo=''; ! touch_id_ok "$_tji" || _tjo=1
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$_tji" "$_tjn" "$_tjw" "$(touch_auto "$_tji")" "$_tjs" "$_tjo"
    done | jq -Rn '[inputs | split("\t") | {id: .[0], name: .[1], screen: .[2], auto: .[3], shared: (.[4] == "1"), ok: (.[5] == "1")}]'
}
touch_words() {   # touch_words ID -> where it is: on a screen, on one unplugged, or automatic and what that means now
    _twr=$(touch_mapped "$1")
    if [ -z "$_twr" ]; then _twa=$(touch_auto "$1"); if [ "$_twa" = '*' ]; then echo "$(tl 'automatic: all the screens')"; else echo "automatic: $_twa"; fi
    elif _twp=$(touch_port "$_twr" on) && [ -n "$_twp" ]; then echo "on $_twp"
    else _twp=$(touch_port "$_twr")
        if [ -n "$_twp" ]; then echo "$(tl 'on %s, which is off: no touch till it is on' "$_twp")"; else echo "$(tl 'on %s, unplugged: off till it is back' "$_twr")"; fi; fi
}
layout_touch() { if [ "$#" = 0 ]; then layout_touch_now; else display_locked layout_touch_now "$@"; fi; }   # a change under the display's lock, as a screen's; the list takes none
layout_touch_now() (   # layout_touch [DEVICE SCREEN|auto] -- each touchscreen and pen and its screen, or one put on a screen. DEVICE its id, or its name where one has it
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which maps its own touch')"
    wm_up || refuse "$(tl "maps the desktop's touchscreens: run it inside it")"
    command -v jq >/dev/null 2>&1 || refuse "$(tl 'jq is not installed, and it reads the devices (spark-shell on)')"
    touch_devices > "$TMP/touch.l"
    if [ "$#" = 0 ]; then
        [ -s "$TMP/touch.l" ] || { echo "$(tl 'no touchscreen or pen here')"; exit 0; }
        while IFS="$TAB" read -r _ti _tn _ts; do echo "$_tn  $_ti  $(touch_words "$_ti")"; done < "$TMP/touch.l"; exit 0
    fi
    [ "$#" = 2 ] || refuse "$(tl 'touch takes a device and a screen, or auto (spark-shell desktop touch lists them)')"
    _tr=$(awk -F '\t' -v d="$1" '$1 == d' "$TMP/touch.l"); [ -n "$_tr" ] || _tr=$(awk -F '\t' -v d="$1" '$2 == d' "$TMP/touch.l")
    [ -n "$_tr" ] || refuse "$(tl 'no touchscreen or pen %s (spark-shell desktop touch lists them)' "$1")"
    [ "$(printf '%s\n' "$_tr" | grep -c .)" = 1 ] || refuse "$(tl 'two devices are called %s: name one by its id (spark-shell desktop touch lists them)' "$1")"
    _ti=$(printf '%s' "$_tr" | cut -f1); _tn=$(printf '%s' "$_tr" | cut -f2)
    [ -z "$(printf '%s' "$_tr" | cut -f3)" ] || refuse "$(tl 'two devices share the id %s: %s cannot put them on screens apart' "$_ti" "$WM_NAME")"
    touch_id_ok "$_ti" || refuse "$(tl '%s has an id %s cannot be told' "$_tn" "$WM_NAME")"
    if [ "$2" = auto ]; then _tref=''; _tsend=$(touch_auto "$_ti"); _said="$_tn automatic"
    else
        _r=$(screen_find "$2") || _r=''; [ -n "$_r" ] || refuse "$(tl 'no screen named %s (spark-shell desktop screen lists them)' "$2")"
        _tp=$(printf '%s' "$_r" | cut -f1)
        [ "$(printf '%s' "$_r" | cut -f3)" = on ] || refuse "$(tl '%s is off: turn it on first' "$_tp")"
        _tref=$(screen_ref "$(printf '%s' "$_r" | cut -f2)" "$_tp") || refuse "$(tl 'that screen has no name %s can be told' "$WM_NAME")"
        _tsend=$_tref; _said="$_tn on $_tp"
    fi
    trial_settle || exit 1
    [ "$(touch_devices | awk -F '\t' -v d="$_ti" '$1 == d')" = "$_tr" ] || refuse "$(tl 'the device changed before apply; inspect it again')"
    _tkr=$(touch_mapped "$_ti"); _tkp=''; [ -z "$_tkr" ] || _tkp=$(touch_port "$_tkr" on); _tkt=''
    if [ -n "$_tkp" ]; then   # on a screen now: the way back is a receipt that names that screen, refused once another is on its port (as a screen's own steps)
        _tkt=$(receipt_begin display "$(jq -cn --arg port "$_tkp" --arg identity "$(screen_find "$_tkp" | cut -f2)" '{port:$port,identity:$identity}')" "$(jq -cn --arg command "touch $_ti" '{command:$command}')" '{}') \
            || refuse "$(tl 'display recovery record could not be written; nothing changed')"
    fi
    printf 'unconfirmed\n' > "$TMP/action.status"
    wm_input "\"$_ti\"" map_to_output "\"$_tsend\"" >/dev/null 2>&1 || refuse "$(tl '%s refused to map %s' "$WM_NAME" "$_tn")"
    printf '%s\n' "$_ti${US}touch ${_tref:-auto}" > "$TMP/touch.edits"
    screen_conf_save "$TMP/touch.edits" || exit 1
    [ "$(touch_mapped "$_ti")" = "$_tref" ] || refuse "$(tl 'the mapping could not be confirmed in screens.conf')"
    login_screens_follow || exit 1
    if [ -n "$_tkt" ]; then
        _tkg=$(screen_guard) || refuse "$(tl 'display readback failed; the result is unconfirmed')"
        receipt_finish "$_tkt" "$(jq -cn --arg guard "$_tkg" '{guard:$guard}')" || refuse "$(tl 'display changed, but its recovery record is unconfirmed')"
        tool_call_json display_restore "$_tkt" > "$TMP/screen.undo"
    fi
    echo "$_said"
)

# KEYBOARD: layouts by xkb name, a variant after a plus (us br+intl)
# The system's layout (#502): where KEYBOARD holds none, the desktop types as the installer set the machine. The family's
# keyboard file is read as text by the login screen's own reader (template/login/keyboard), never run; nothing is written
# shellcheck source=../template/login/keyboard
[ -z "${REPO:-}" ] || [ ! -r "$REPO/template/login/keyboard" ] || . "$REPO/template/login/keyboard"
kb_file() {   # -> the family's keyboard file: none on Void, macOS or a Linux of no family
    [ -n "${DISTRO:-}" ] || pm_detect
    case ${DISTRO:-} in debian) echo /etc/default/keyboard ;; arch|fedora|opensuse) echo /etc/X11/xorg.conf.d/00-keyboard.conf ;; esac
}
# an account that used the desktop before it read the system's layout keeps us: no update changes what its keys type at
# a password box. The sign is its first login's stamp (desktop.seen); the record, made once by on or a first login, keeps it
kb_kept() {   # -> 0 where this account keeps us
    _kk=$(head -c 16 "$STATE_DIR/keyboard" 2>/dev/null) || _kk=''
    case $_kk in us) return 0 ;; system) return 1 ;; esac
    [ -f "$LAYOUT_SEEN" ]
}
kb_keep() {   # the account's record (STATE_DIR/keyboard: us or system), once, from what it has before this run writes anything
    [ "$MODE" != dry ] && [ "$OS" = Linux ] && [ ! -f "$STATE_DIR/keyboard" ] || return 0
    if kb_kept; then _kk=us; else _kk=system; fi
    { mkdir_private "$STATE_DIR" && printf '%s\n' "$_kk" > "$STATE_DIR/keyboard"; } 2>/dev/null || :
}
kb_system() {   # -> KB_SYS_LAYOUT and KB_SYS_VARIANT from the family's file (br,us and ,intl); false where it gives none or us is kept
    KB_SYS_LAYOUT='' KB_SYS_VARIANT=''
    ! kb_kept || return 1
    _kbf=$(kb_file); [ -n "$_kbf" ] || return 1
    keyboard_system "$ROOT$_kbf" "${SPARK_SHELL_XKB_LST:-/usr/share/X11/xkb/rules/evdev.lst}"
}
kb_env() {   # -> sway's environment words for the system's layout, where KEYBOARD holds none and the environment no layout of yours
    [ -z "${KEYBOARD:-}" ] && [ -z "${XKB_DEFAULT_LAYOUT:-}" ] && kb_system || return 0
    printf 'XKB_DEFAULT_LAYOUT=%s\nXKB_DEFAULT_VARIANT=%s\n' "$KB_SYS_LAYOUT" "$KB_SYS_VARIANT"
}
kb_layouts() {   # -> the layouts in use as KEYBOARD's words (br us+intl): yours, else the session's, else the system's, else us
    if [ -n "${KEYBOARD:-}" ]; then printf '%s\n' "$KEYBOARD"; return 0; fi
    _kyl=${XKB_DEFAULT_LAYOUT:-}; _kyv=${XKB_DEFAULT_VARIANT:-}
    case $_kyl$_kyv in *[!a-z0-9_,-]*) _kyl='' ;; esac
    if [ -z "$_kyl" ]; then
        if kb_system; then _kyl=$KB_SYS_LAYOUT; _kyv=$KB_SYS_VARIANT; else echo us; return 0; fi
    fi
    printf '%s\n%s\n' "$_kyl" "$_kyv" | awk 'NR == 1 { n = split($0, l, ",") } NR == 2 { split($0, v, ",") }
        END { for (i = 1; i <= n; i++) if (l[i] != "") { printf "%s%s%s", s, l[i], (v[i] != "" ? "+" v[i] : ""); s = " " } print "" }'
}
kb_parts() {   # -> _ls, _vs: KEYBOARD's layouts and variants as sway lists them (us,br and intl,); _any when a variant is named
    _ls=''; _vs=''; _any=''
    for _x in $KEYBOARD; do
        case $_x in *+*) _v=${_x#*+}; _x=${_x%%+*}; _any=1 ;; *) _v='' ;; esac
        _ls="${_ls:+$_ls,}$_x"; _vs="$_vs${_vs:+,}$_v"; [ -n "$_vs" ] || _vs=' '
    done
    _vs=$(printf '%s' "$_vs" | sed 's/^ //')
}
kb_line() {   # kb_line layout|variant -> the template's input line
    if [ -z "${KEYBOARD:-}" ]; then echo "# the keyboard: sway's own layout (spark-shell desktop keyboard us br sets some)"; return; fi
    kb_parts
    if [ "$1" = layout ]; then wm_input_line keyboard xkb_layout "$_ls"
    elif [ -n "$_any" ]; then wm_input_line keyboard xkb_variant "$_vs"
    else echo "# no variant"; fi
}
kb_live() {   # the running sway's keyboards take KEYBOARD's layouts and variants now, open windows kept; false where sway refused a step
    kb_parts
    # sway compiles the keymap at each step and refuses one xkb does not have: the old variant goes first, as it may not
    # exist in the new layout, then the layouts, then their variants
    wm_input_type keyboard xkb_variant '' >/dev/null 2>&1 || return 1
    wm_input_type keyboard xkb_layout "$_ls" >/dev/null 2>&1 || return 1
    [ -z "$_any" ] || wm_input_type keyboard xkb_variant "$_vs" >/dev/null 2>&1
}
kb_names() { wm_inputs | jq -r '[.[] | select(.type == "keyboard" and (.xkb_layout_names // [] | length) > 0)][0] | if . == null then empty else (.xkb_active_layout_index | tostring) + "\t" + (.xkb_layout_names | join("\t")) end' 2>/dev/null || :; }   # -> ACTIVE<tab>NAME<tab>NAME..., sway's long names
kb_switch() {   # kb_switch next|INDEX -> 0 when the keyboards took it; the layout they are on kept for the next login and the next keyboard
    wm_kb_layout "$1" >/dev/null 2>&1 || return 1
    _ksi=$(kb_names | cut -f1)
    [ -z "$_ksi" ] || [ "$_ksi" = "$KEYBOARD_INDEX" ] || { config_set KEYBOARD_INDEX "$_ksi" >/dev/null; KEYBOARD_INDEX=$_ksi; }
}
kb_restore() {   # the kept layout on each keyboard that has it and is on another: at login, after a reload, on a keyboard plugged in
    [ "$KEYBOARD_INDEX" -lt "$(printf '%s\n' $(kb_layouts) | grep -c .)" ] || return 0
    ! wm_kb_elsewhere "$KEYBOARD_INDEX" || wm_kb_layout "$KEYBOARD_INDEX" >/dev/null 2>&1 || :
}
input_event() {   # input_event EVENT -- a device come, gone or changed: the open pages look again, a new keyboard takes the kept layout
    devices_seen
    ! wm_event_keyboard "$1" || { config_load; kb_restore; }
}
devices_seen() {   # the stamp an open keyboard, mouse, touchpad or display page wakes on
    _dsf=$(screen_session_file devices) || return 0
    date +%s.$$ > "$_dsf.new" 2>/dev/null && mv -f "$_dsf.new" "$_dsf" || rm -f "$_dsf.new"
}
kb_known() {   # kb_known LAYOUT -> 0 when xkb lists it (or has no list)
    _lst=${SPARK_SHELL_XKB_LST:-/usr/share/X11/xkb/rules/evdev.lst}
    [ -r "$_lst" ] || return 0
    awk -v n="${1%%+*}" '/^! layout/ {on = 1; next} /^!/ {on = 0} on && $1 == n {f = 1} END {exit !f}' "$_lst"
}
kb_values() {   # -> the layout pick's values as JSON: yours first, the one in use their at, then every layout xkb lists, in the language
    _kva=$(kb_active); _kvm=$(kb_layouts)
    python3 -I "$REPO/lib/layouts.py" "${SPARK_SHELL_XKB_LST:-/usr/share/X11/xkb/rules/evdev.lst}" "${LANG_NOW:-en}" "${SPARK_SHELL_XKB_LOCALE:-/usr/share/locale}" "$_kvm" "${_kva:-${_kvm%% *}}"
}
kb_said() {   # kb_said LAYOUT... -> the done line: layout us, layouts us br
    if [ "$#" = 1 ]; then tl 'layout %s' "$1"; else tl 'layouts %s' "$*"; fi; echo
}
KB_MAX=4   # xkb switches between four layouts at most
layout_keyboard() {   # layout_keyboard [use LAYOUT | next | add LAYOUT | remove LAYOUT | LAYOUT...]
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS -- use System Settings')"
    case ${1:-} in
        repeat-delay|repeat-rate|caps|compose) [ "$#" = 2 ] || refuse "$(tl 'keyboard %s takes one value' "$1")"; input_setting keyboard "$1" "$2" ;;
        osk) case ${2:-}:$# in
                dock-home:3) case $3 in ''|*[!0-9]*) refuse "$(tl 'dock-home takes the pixels home needs')" ;; esac; screen_keyboard_dock_home "$3" || exit $? ;;
                undock-home:2) screen_keyboard_undock_home || exit 1 ;;
                *:2) screen_keyboard_set "$2" || exit 1 ;;
                *) refuse "$(tl 'keyboard osk takes on, off or toggle')" ;;
            esac ;;
        header) [ "$#" = 2 ] || refuse "$(tl '%s: %s takes on or off (keyboard header)' keyboard header)"; screen_keyboard_band "$2" || exit 1 ;;
        add) [ "$#" = 2 ] || refuse "$(tl 'keyboard add takes one layout: us, br, de+nodeadkeys')"
            _kl=$(kb_layouts)   # the layouts in use: the session's where none is saved (br,us from the system: br us)
            case " $_kl " in *" $2 "*) kb_said $_kl; return 0 ;; esac
            [ "$(printf '%s\n' $_kl | grep -c .)" -lt "$KB_MAX" ] || refuse "$(tl 'four layouts at most -- remove one first')"
            layout_keyboard $_kl "$2" ;;   # sway's own layout stays, the new one beside it
        remove) [ "$#" = 2 ] || refuse "$(tl 'keyboard remove takes one layout')"
            _kl=$(kb_layouts)
            case " $_kl " in *" $2 "*) ;; *) refuse "$(tl '%s is not one of your layouts: %s' "$2" "$_kl")" ;; esac
            _kr=$(printf '%s\n' $_kl | grep -vxF -- "$2" | tr '\n' ' ' | sed 's/ $//')
            [ -n "$_kr" ] || refuse "$(tl '%s is the only layout -- add another first' "$2")"
            layout_keyboard $_kr ;;
        '') if [ -z "$KEYBOARD" ]; then echo "$(tl 'keyboard %s (default) -- run spark-shell desktop keyboard us br' "$(kb_layouts)")"; return 0; fi
            _a=$(kb_names | cut -f1); _i=0
            for _x in $KEYBOARD; do if [ "$_i" = "${_a:-0}" ]; then echo "$PANEL_TICK $_x"; else echo "  $_x"; fi; _i=$((_i + 1)); done ;;
        use) [ "$#" = 2 ] || refuse "$(tl '%s %s takes %s' keyboard use LAYOUT)"
            wm_up || refuse "$(tl 'a layout switch needs the desktop')"   # before anything is saved
            _kl=$(kb_layouts)
            case " $_kl " in *" $2 "*) ;; *)   # not yours yet: added, then switched to; a fifth is refused in its own words
                [ "$(printf '%s\n' $_kl | grep -c .)" -lt "$KB_MAX" ] || refuse "$(tl 'four layouts at most -- remove one first')"
                layout_keyboard add "$2" >/dev/null ;; esac
            _i=$(printf '%s\n' $(kb_layouts) | awk -v n="$2" '$0 == n {print NR - 1; exit}')
            kb_switch "${_i:-0}" || refuse "$(tl '%s did not switch the layout' "$WM_NAME")"
            bar_redraw; kb_said "$2" ;;
        next) wm_up || refuse "$(tl 'a layout switch needs the desktop')"
            kb_switch next || refuse "$(tl '%s did not switch the layout' "$WM_NAME")"
            bar_redraw; kb_said "$(kb_active)" ;;
        *) [ "$DESKTOP" = sway ] || refuse "DESKTOP=$DESKTOP -- spark-shell on desktop first"
            _w=$(printf '%s ' "$@" | sed 's/ $//')
            printf '%s\n' "$_w" | grep -qE "$KB_RE" || refuse "$(tl '%s: layouts by their xkb names, a space between, a variant after a plus (us us+intl)' "$_w")"
            for _x in $_w; do kb_known "$_x" || refuse "$(tl '%s is not an xkb layout: us, br, de, fr, gb' "$_x")"; done
            _kn=$(printf '%s\n' $_w | grep -c .)   # more than four only where a config already held more and loses one
            [ "$_kn" -le "$KB_MAX" ] || [ "$_kn" -lt "$(printf '%s\n' $KEYBOARD | grep -c .)" ] || refuse "$(tl 'four layouts at most -- remove one first')"
            config_set KEYBOARD "$_w" >/dev/null; KEYBOARD=$_w; export KEYBOARD
            config_set KEYBOARD_INDEX 0 >/dev/null; KEYBOARD_INDEX=0   # a new list: sway starts it on its first
            desktop_file_apply
            if wm_up && ! kb_live; then echo "$(tl '%s did not take %s: it holds from your next login' "$WM_NAME" "$_w")"; bar_redraw; return 0; fi
            bar_redraw
            kb_said $_w ;;
    esac
}


# screen_x11_main -- the main screen as X11's primary (Xwayland names none)
screen_x11_main() {
    [ -n "${DISPLAY:-}" ] && command -v xrandr >/dev/null 2>&1 || return 0
    _xm=$(screen_main); [ -n "$_xm" ] || return 0
    _xp=$(screen_rows | awk -F '\t' -v i="$_xm" '($2 == i || $1 == i) && $3 == "on" { print $1; exit }')
    [ -n "$_xp" ] || return 0
    ! xrandr --listmonitors 2>/dev/null | grep -qF " +*$_xp " || return 0   # named already
    xrandr --output "$_xp" --primary >/dev/null 2>&1 || return 1
    xrandr --listmonitors 2>/dev/null | grep -qF " +*$_xp "
}
layout_screen() { case $#:${1:-} in 0:|1:|1:--watch|1:--ensure-visible|1:--x11-main) layout_screen_now "$@" ;; *) display_locked screen_operation "$@" ;; esac; }   # a change under the display's lock; the list and the watcher take none
layout_screen_now() {   # layout_screen [NAME [scale N | mode WxH[@RHz] | transform normal|90|180|270 | on | off | main | vrr on|off | hdr on|off | mirror OTHER|none | position X Y | left-of|right-of|above|below OTHER]]
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own display settings')"
    wm_up || refuse "$(tl "changes the desktop's screens: run it inside it")"
    command -v jq >/dev/null 2>&1 || refuse "$(tl 'jq is not installed, and it reads the screens (spark-shell on)')"
    case $#:${1:-} in
        1:--watch) screen_watch; return ;;
        1:--ensure-visible) screen_settle; return ;;   # once: one on, all arranged, the mirrors running
        1:--x11-main) screen_x11_main; return ;;
        0:|1:) screen_rows | while IFS="$TAB" read -r n id on m sc x y w h _mo tr _; do
                _tw=''; [ "${tr:-normal}" = normal ] || _tw="  turned $tr"
                _mw=$(screen_mirror_of "$n"); [ -z "$_mw" ] || _mw="  shows $_mw"
                if [ "$on" = on ]; then echo "$(tl '%s  %s  %s  scale %s  at %s,%s%s%s' "$n" "${id:-$(tl 'a screen')}" "$m" "$sc" "$x" "$y" "$_tw" "$_mw")"; else echo "$n  ${id:-$(tl 'a screen')}  $(tl 'off')"; fi
            done; return 0 ;;
    esac
    _r=$(screen_find "$1") || _r=''; [ -n "$_r" ] || refuse "$(tl 'no screen named %s (spark-shell desktop screen lists them)' "$1")"
    _n=$(printf '%s' "$_r" | cut -f1)
    _id=$(screen_ref "$(printf '%s' "$_r" | cut -f2)" "$_n") || refuse "$(tl 'that screen has no name %s can be told' "$WM_NAME")"
    trial_settle || return 1
    read_once_end
    [ "$(screen_find "$_n" | cut -f1,2)" = "$(printf '%s' "$_r" | cut -f1,2)" ] || refuse "$(tl 'the screen changed before apply; inspect it again')"
    _on=$(printf '%s' "$_r" | cut -f3); _cmd=''; _edit=''; _at=''; _o=''
    case ${2:-} in
        scale|mode|transform) screen_setting "$_n" "$2" "${3:-}" ;;
        main) [ "$_on" = on ] || refuse "$(tl '%s is off: a screen off is no main one' "$_n")"
            printf 'unconfirmed\n' > "$TMP/action.status"
            printf '%s\n' "main$US$_id" > "$TMP/screen.edits"
            screen_conf_save "$TMP/screen.edits" || return 1
            wm_workspace 1 output "\"$_id\"" >/dev/null 2>&1 || :   # sway's now too, for a new workspace 1
            login_screens_follow || return 1
            screen_x11_main || return 1
            echo "$(tl '%s is the main screen: workspace 1 and the login screen go to it from the next start' "$_n")"; return 0 ;;
        on) _cmd=enable; _said="$_n on" ;;
        off) [ "$(screen_rows | awk -F '\t' '$3 == "on"' | grep -c .)" -gt 1 ] || refuse "$(tl '%s is the only screen on: it stays on' "$_n")"
            _cmd=disable; _said="$_n off"
            [ "$_on" != on ] || _edit="$_id${US}position $(printf '%s' "$_r" | cut -f6,7 | tr '\t' ' ')" ;;   # its place, kept for when it comes back
        vrr|hdr) case ${3:-} in on|off) ;; *) refuse "$(tl '%s takes on or off' "$2")" ;; esac
            _f=13; _w=HDR; [ "$2" = hdr ] || { _f=12; _w='variable refresh rate'; }
            [ -n "$(printf '%s' "$_r" | cut -f$_f)" ] || refuse "$(tl '%s has no %s' "$_n" "$_w")"
            _cmd="$2 $3"; [ "$2" = hdr ] || _cmd="adaptive_sync $3"; _said="$_n $_w $3" ;;
        mirror) [ "$_on" = on ] || refuse "$(tl '%s is off: turn it on to mirror another screen' "$_n")"
            case ${3:-} in
                none) _edit="$_id${US}mirror none"; _said="$_n shows its own picture" ;;
                *) command -v wl-mirror >/dev/null 2>&1 || refuse "$(tl 'mirroring needs wl-mirror (spark-shell on desktop installs it)')"
                    _o=$(screen_find "${3:-}") || _o=''; [ -n "$_o" ] || refuse "$(tl 'no screen named %s (spark-shell desktop screen lists them)' "${3:-}")"
                    [ "$(printf '%s' "$_o" | cut -f1)" != "$_n" ] || refuse "$(tl 'a screen does not mirror itself')"
                    [ "$(printf '%s' "$_o" | cut -f3)" = on ] || refuse "$(tl 'the other screen is off')"
                    [ -z "$(screen_mirror_of "$(printf '%s' "$_o" | cut -f1)")" ] || refuse "$(tl '%s shows another screen already' "$(printf '%s' "$_o" | cut -f1)")"
                    _oi=$(screen_ref "$(printf '%s' "$_o" | cut -f2)" "$(printf '%s' "$_o" | cut -f1)") || refuse "$(tl 'that screen has no name %s can be told' "$WM_NAME")"
                    _edit="$_id${US}mirror $_oi"; _said="$_n shows $(printf '%s' "$_o" | cut -f1)" ;;
            esac ;;
        position) printf '%s\n' "${3:-}" "${4:-}" | awk 'BEGIN {ok=1} !/^-?[0-9]+$/ || $0 < -65535 || $0 > 65535 {ok=0} END {exit !ok}' || refuse "$(tl 'position takes two whole coordinates, -65535 to 65535')"
            [ "$_on" = on ] || refuse "$(tl '%s is off: a screen off has no place' "$_n")"
            _at="$3 $4"; _said="$_n at" ;;
        left-of|right-of|above|below)
            [ "$_on" = on ] || refuse "$(tl '%s is off: a screen off has no place' "$_n")"
            _o=$(screen_find "${3:-}") || _o=''; [ -n "$_o" ] || refuse "$(tl 'no screen named %s (spark-shell desktop screen lists them)' "${3:-}")"
            [ "$(printf '%s' "$_o" | cut -f3)" = on ] || refuse "$(tl 'the other screen is off')"
            [ "$(printf '%s' "$_o" | cut -f1)" != "$_n" ] || refuse "$(tl 'a screen is not placed beside itself')"
            # shellcheck disable=SC2046   # six numbers, split on purpose
            set -- "$2" $(printf '%s' "$_o" | cut -f6-9) $(printf '%s' "$_r" | cut -f8-9)   # SIDE OX OY OW OH W H
            case $1 in left-of) _x=$2; _y=$3 ;; right-of) _x=$(($2 + $4)); _y=$3 ;; above) _x=$2; _y=$(($3 - $7)) ;; *) _x=$2; _y=$(($3 + $5)) ;; esac   # left of it: its place, the other pushed on
            _at="$_x $_y"; _said="$_n $1 $(printf '%s' "$_o" | cut -f1)" ;;
        *) refuse "screen NAME takes scale N, mode WxH, transform normal|90|180|270, on, off, main, vrr on|off, hdr on|off, mirror OTHER|none, position X Y, or left-of, right-of, above or below another screen" ;;
    esac
    read_once_end
    [ "$(screen_find "$_n" | cut -f1,2)" = "$(printf '%s' "$_r" | cut -f1,2)" ] || refuse "$(tl 'the screen changed before apply; inspect it again')"
    [ -z "$_o" ] || [ "$(screen_find "$(printf '%s' "$_o" | cut -f1)")" = "$_o" ] || refuse "$(tl 'the other screen changed before apply; inspect it again')"
    screen_conf_adopt || :
    printf 'unconfirmed\n' > "$TMP/action.status"
    if [ -n "$_cmd" ]; then
        screen_send "$_id" "$_n" "$_cmd" || refuse "$(tl '%s refused: output %s %s' "$WM_NAME" "$_n" "$_cmd")"
        read_once_end
        screen_confirm "$_n" "$_cmd" || refuse "$(tl 'the requested display setting could not be verified; inspect the screen before retrying')"
    fi
    { [ -z "$_cmd" ] || printf '%s\n' "$_id$US$_cmd"; [ -z "$_edit" ] || printf '%s\n' "$_edit"; } > "$TMP/screen.edits"
    [ ! -s "$TMP/screen.edits" ] || screen_conf_save "$TMP/screen.edits" || return 1   # the setting kept as it is live, before the others move
    # shellcheck disable=SC2086   # X Y, split on purpose
    screen_arrange "$_n" $_at || refuse "$(tl 'the screens could not be placed edge to edge; inspect them before retrying')"
    screen_conf_save "$TMP/arranged" || return 1   # each screen's place, and this set's layout: a set of screens gets its own back
    screen_mirrors || :   # on, off or mirrored: each wl-mirror follows
    login_screens_follow || return 1
    layout_refit_soon
    [ "${2:-}" != mirror ] || screen_mirror_seen "$_n" "$(printf '%s' "$_o" | cut -f1)" || refuse "$(tl 'the mirror could not be confirmed; inspect the screen before retrying')"
    [ "$_said" != "$_n at" ] || _said="$_n at $(awk -F '\t' -v n="$_n" '$1 == n { print $3 "," $4 }' "$TMP/arrange")"
    echo "$_said"
}

# Notifications, storage and power
layout_notifications() {   # layout_notifications [do-not-disturb on|off | dismiss | restore ID | open | start]
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own notifications')"
    case ${1:-} in
        start) shift; notify_serve "$@" || exit 1 ;;   # sway's at login, and the bus's (--bus) when a program notifies and no server runs
        '') notify_up && [ -z "$(notify_other)" ] || { notify_why; return 0; }
            if notify_dnd; then echo "$(tl 'do not disturb on')"; else echo "do not disturb off"; fi
            notify_list history | while IFS="$US" read -r _ni _na _ns; do printf '  %s: %s\n' "${_na:-an app}" "$_ns"; done ;;   # an app's words: printed as they are, never read by echo
        do-not-disturb) case ${2:-} in on|off) ;; *) refuse "$(tl 'do-not-disturb takes on or off')" ;; esac
            notify_act do-not-disturb "$2" || exit 1 ;;
        dismiss|open) notify_act "$1" || exit 1 ;;
        restore) notify_act restore "${2:-}" || exit 1 ;;
        *) refuse "notifications takes do-not-disturb on|off, dismiss, restore ID or open" ;;
    esac
}
layout_storage() {   # layout_storage [mount|unmount|open|eject NAME | connect|disconnect|forget URL | login URL on|off]
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS -- use Finder')"
    case ${1:-} in
        '') storage_list > "$TMP/storage.l"
            [ -s "$TMP/storage.l" ] || echo "no drive plugged in"
            while IFS="$US" read -r _sk _sn _sd _ss _sm _sdr _sf; do
                if [ "$_sk" = drive ]; then echo "$_sn  $(files_size "$_ss")"
                elif [ -n "$_sm" ]; then echo "$(tl '  %s  mounted at %s' "$_sn" "$_sm")"
                else echo "  $_sn  $(files_size "$_ss")"; fi
            done < "$TMP/storage.l"
            netdrive_rows | while IFS="$US" read -r _na _nn _np _nu _nl _; do   # a share's name is the server's words: printed as they are
                case $_np in '') _nw=$(tl 'not connected') ;; -) _nw=$(tl connected) ;; *) _nw=$(tl 'connected at %s' "$_np") ;; esac
                [ "$_nl" != login ] || _nw="$_nw, $(tl 'connects at login')"
                printf '%s  %s  %s\n' "$_nn" "$_nw" "$_na"
            done
            _sh=$(storage_here); [ -z "$_sh" ] || echo "$(tl 'this computer  %s' "$_sh")"
            storage_disks | while IFS="$US" read -r _kk _kn _kd _ks _kf _km; do   # the disks inside: to look at
                if [ "$_kk" = disk ]; then echo "$_kn ($(basename "$_kd"))  $(files_size "$_ks")"
                else echo "  $_kn  $(storage_part_words "$_ks" "$_kf" "$_km")"; fi
            done ;;
        mount|unmount|open|eject|lock) [ -n "${2:-}" ] || refuse "$(tl "%s takes a drive's name -- run spark-shell desktop storage" "$1")"
            _sa=$1; shift; storage_act "$_sa" "$*" || exit 1 ;;
        unlock) [ -n "${2:-}" ] && [ "$#" -eq 2 ] || refuse "$(tl "unlock takes an encrypted volume's name -- run spark-shell desktop storage")"
            _src=0; _sout=$(storage_act unlock "$2") || _src=$?
            if [ "$_src" -ne 0 ] && [ "$(cat "$TMP/action.status" 2>/dev/null)" = needs-password ] && storage_list > "$TMP/storage.l" && netdrive_password "$(storage_find fs "$2" | cut -d "$US" -f2)"; then
                _src=0; _sout=$(storage_act unlock "$2") || _src=$?   # PANEL_PASS from the terminal, echo off: never an argument, never a file
            fi
            PANEL_PASS=''; printf '%s\n' "$_sout"; [ "$_src" -eq 0 ] || exit 1 ;;
        connect) [ -n "${2:-}" ] && [ "$#" -eq 2 ] || refuse "$(tl "connect takes a share's address: smb://server/share, smb://user@server/share or nfs://server/path")"
            _src=0; _sout=$(storage_act connect "$2") || _src=$?
            if [ "$_src" -ne 0 ] && [ "$(jq -r .status "$TMP/netdrive.result" 2>/dev/null)" = needs-password ] && netdrive_password "$(jq -r .name "$TMP/netdrive.item")"; then
                _src=0; _sout=$(storage_act connect "$2") || _src=$?   # PANEL_PASS from the terminal: never an argument, never a file
            fi
            printf '%s\n' "$_sout"; [ "$_src" -eq 0 ] || exit 1 ;;
        disconnect|forget) [ -n "${2:-}" ] && [ "$#" -eq 2 ] || refuse "$(tl "%s takes a share's address -- run spark-shell desktop storage" "$1")"
            storage_act "$1" "$2" || exit 1 ;;
        --login) netdrive_login ;;   # the desktop's start: the shares saved to connect at login
        login) case ${3:-} in on|off) [ "$#" -eq 3 ] ;; *) false ;; esac || refuse "$(tl "login takes a saved share's address and on or off")"
            storage_act login "$2 state=$3" || exit 1 ;;
        *) refuse "$(tl "storage takes mount, unmount, open, eject, unlock or lock and a drive's name, or connect, disconnect, forget or login and a share's address")" ;;
    esac
}
layout_power() {   # layout_power [lock|suspend|logout|restart|shutdown|battery-warning on|off|battery-shutdown on|off]
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS -- use the Apple menu')"
    case ${1:-} in
        '') _pu=$(power_up); [ -z "$_pu" ] || echo "$_pu"
            _pt=$(power_tool)
            if [ -z "$_pt" ]; then power_why
            elif power_sleeps; then echo "$(tl 'suspend, restart and shut down are in home')"
            else echo "$(tl 'restart and shut down are in home, and this computer cannot suspend')"; fi
            power_keys ;;
        lock|suspend|logout|restart|shutdown) power_now "$1" || exit 1 ;;
        lock-first) power_lock_first || exit 1 ;;   # the sleep hook's, from outside the desktop
        lock-owed) power_lock_owed ;;   # the session's watcher's, under logind: the lock did not come up in its time
        lock-wake) power_lock_wake || exit 1 ;;   # on waking, from the watcher or the resume hook
        sleep-watch) power_sleep_watch ;;   # the session's own, under logind: the lock before a suspend
        battery-end) bat_end_run ;;   # the countdown to a clean shut down at the battery's last level, started by a look
        battery-warning|battery-shutdown) bat_switch "${1#battery-}" "${2:-}" || exit 1 ;;   # the page's two low battery switches (group four)
        *) refuse "$(tl 'power takes lock, suspend, logout, restart or shutdown, or battery-warning or battery-shutdown and on or off')" ;;
    esac
}

LOCK_WAIT=3   # seconds a lock has to read its pictures and be up; then it is one of a plain color. A machine about to sleep waits 5 for it
lock_awaited() {   # -> 0 when this session is locked, or as soon as a lock that is starting has locked it: that one is never taken for a lock. LOCK_STUCK yes when it takes too long
    LOCK_STUCK=''; ! wm_lock_up || return 0
    _la=0
    while wm_lock_running || { [ "$_la" -gt 0 ] && sleep 0.2 && wm_lock_running; }; do   # gone for a moment: from its pictures to its color
        [ "$_la" -lt 35 ] || { LOCK_STUCK=yes; return 1; }
        sleep 0.1; _la=$((_la + 1)); ! wm_lock_up || return 0
    done
    return 1
}
# layout_lock -- the lock in the palette; 0 says the session is locked. Its pictures may be a stranger's: spark-dialog's
# own lock reads them only once the compositor hides every screen, so no picture holds the screen open. swaylock (where
# spark-shell did not set the native lock up) reads them before it locks: past LOCK_WAIT it is ended and one with no
# picture takes its place. Never two at once, and the first one's end opens nothing
layout_lock() {
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own lock')"
    [ -n "${WAYLAND_DISPLAY:-}" ] || refuse "locks the desktop: run it inside it (Super+Escape)"
    wm_lock_here || refuse "$(wm_missing lock)"
    ! lock_awaited || return 0
    : "${HEX_BG:=242424}" "${HEX_FG:=ffffff}" "${HEX_ACCENT:=24acd4}" "${HEX_MUTED:=616161}" "${HEX_ANSI_1:=f62b5a}" "${HEX_ANSI_3:=e3c401}"   # foot's own, when no palette loaded
    if wall_there || [ "$WALLPAPER" = default ]; then _lg=$(wall_ground | tr -d '#')
    elif wall_color; then _lg=$(wall_hex "$WALLPAPER" | tr -d '#')
    else _lg=$HEX_BG; fi
    if wm_lock_native; then
        # the vault's helper: a finger or a key opens no keyring, and the card then asks for its password
        set -- --font "$(bar_font "$(font_spec)")" --ground "$_lg" --vault "$VAULT_PY"
        if wall_there; then
            _lw=''
            while IFS="$TAB" read -r _ln _lf _ls; do
                [ -n "$_ln" ] || continue
                if ! _lf=$(lock_picture "$_lf" "$_ls"); then _lw=1
                elif [ "$_ln" = - ]; then set -- "$@" --picture "$_lf"
                else set -- "$@" --picture "$_ln=$_lf"; fi
            done <<EOF
$(lock_sources)
EOF
            [ -z "$_lw" ] || lock_warm_soon   # a still not made yet: this lock shows the bare ground there, the next one the picture
        fi
        export HEX_BG HEX_FG HEX_ACCENT HEX_MUTED HEX_ANSI_1 HEX_ANSI_2 PANEL_BG PANEL_HI PANEL_MUTED PANEL_BAND
        # 0: locked, and the lock closed the vault with it (its PAM opens it again with the password). 1: refused, as
        # another locked meanwhile. Anything else (no session lock in this compositor, a dialog older than this):
        # swaylock locks, where it is installed
        _lrc=0; wm_lock_dialog "$@" || _lrc=$?
        if [ "$_lrc" = 0 ] || wm_lock_up; then return 0; fi
        [ "$_lrc" != 1 ] && wm_swaylock_here || return 1
        set --
    fi
    _timed=''
    if wall_there; then set -- --image "$(wall_path)" --scaling fill
        # each screen its own still where one is made, as the desktop shows it: a panel, a portrait, a scene's view, the art fitted; never a loop
        while IFS="$TAB" read -r _ln _li _la _lt _ls _lr _lx _lm; do
            [ -n "$_ln" ] && [ "$_lr" != landscape ] || continue
            _lf=$(art_screen_file "$_lx" "$_lm" "$_ls") && [ -n "$_lf" ] && set -- "$@" --image "$_ln:$_lf"
        done <<EOF
$(art_screens 2>/dev/null)
EOF
        _timed=1
    else set -- --color "$_lg"; fi
    if [ -n "$_timed" ]; then
        if [ -z "$LOCK_STUCK" ] && lock_ring wm_lock_within "$LOCK_WAIT" "$@"; then vault_close; return 0; fi
        if wm_lock_up; then vault_close; return 0; fi   # it locked as its time ran out
        set -- --config /dev/null --color "$_lg"   # nor a picture of swaylock's own settings
    fi
    lock_ring wm_lock "$@" || wm_lock_up || return 1   # refused, as another locked meanwhile: locked
    vault_close   # the keyring with the desktop: swaylock's own PAM opens none, the vault's step asks its password
}
# spark-dialog's lock reads a PNG of 4096 pixels a side at most: a picture of another kind (a theme's JPEG) or larger
# would leave it the bare ground. It gets a PNG still of such a picture, kept beside the wallpapers. The lock never
# makes one: a conversion has no time limit, and a lock before a sleep has seconds. A still that is not made leaves
# that lock the bare ground and is made apart for the next; a change of wallpaper or theme makes them ahead
LOCK_SIDE_MOST=4096
lock_reads() {   # lock_reads FILE -- the lock reads FILE as it is
    _lrs=$(png_size "$1")
    [ -n "$_lrs" ] && [ "${_lrs% *}" -le "$LOCK_SIDE_MOST" ] && [ "${_lrs#* }" -le "$LOCK_SIDE_MOST" ]
}
lock_still_size() {   # lock_still_size WxH -> WxH brought within the side the lock reads; nothing for no size
    printf '%s' "$1" | awk -F x -v m="$LOCK_SIDE_MOST" '$1 > 0 && $2 > 0 { s = ($1 > $2 ? $1 : $2) > m ? m / ($1 > $2 ? $1 : $2) : 1; printf "%dx%d", $1 * s, $2 * s }'
}
lock_still() {   # lock_still FILE WxH -> where FILE's PNG still filling WxH is kept; false for no size
    _lsz=$(lock_still_size "$2"); [ -n "$_lsz" ] || return 1
    printf '%s/lock/%s-%s.png' "$WALL_CACHE" "$(printf '%s' "$1" | cksum | cut -d' ' -f1)" "$_lsz"
}
lock_still_fresh() { [ -s "$2" ] && [ ! "$1" -nt "$2" ]; }   # lock_still_fresh FILE STILL -- STILL is made, and FILE has not changed since
lock_picture() {   # lock_picture FILE WxH -> FILE when the lock reads it, else its still when one is made and fresh; false when none is
    if lock_reads "$1"; then printf '%s' "$1"; return 0; fi
    _lpo=$(lock_still "$1" "$2") && lock_still_fresh "$1" "$_lpo" || return 1
    printf '%s' "$_lpo"
}
lock_sources() {   # -> NAME<tab>FILE<tab>WxH for each picture the lock shows: a screen's own still, then the wallpaper for every other screen (NAME -), at the largest screen's size
    _lss=$(art_screens 2>/dev/null) || _lss=''
    printf '%s\n' "$_lss" | while IFS="$TAB" read -r _ln _li _la _lt _ls _lr _lx _lm; do
        [ -n "$_ln" ] && [ "$_lr" != landscape ] || continue
        _lf=$(art_screen_file "$_lx" "$_lm" "$_ls") && [ -n "$_lf" ] || continue
        printf '%s\t%s\t%s\n' "$_ln" "$_lf" "$_ls"
    done
    _lb=$(printf '%s\n' "$_lss" | awk -F '\t' 'split($5, s, "x") == 2 && s[1] * s[2] > m { m = s[1] * s[2]; b = $5 } END { print b }')
    printf -- '-\t%s\t%s\n' "$(wall_path)" "${_lb:-3840x2160}"
}
lock_still_make() {   # lock_still_make FILE WxH -- FILE's still made, where the lock cannot read FILE and no fresh one is kept; whole or not at all
    ! lock_reads "$1" || return 0
    _lmo=$(lock_still "$1" "$2") || return 1
    ! lock_still_fresh "$1" "$_lmo" || return 0
    mkdir_state "$WALL_CACHE/lock"
    if pic_fill "$1" "$(lock_still_size "$2")" "$_lmo.$$" && mv "$_lmo.$$" "$_lmo"; then return 0; fi
    rm -f "$_lmo.$$"; return 1
}
lock_warm() {   # every still the lock would show, made now where it is not
    wall_there || return 0
    lock_sources | while IFS="$TAB" read -r _wn _wf _ws; do lock_still_make "$_wf" "$_ws" || :; done
}
lock_warm_soon() {   # lock_warm apart from its caller: a lock, or a change of wallpaper or theme, never waits for a picture
    wall_there || return 0
    apart sh "$REPO/spark-shell" desktop lock --warm </dev/null >/dev/null 2>&1 &
}
lock_ring() {   # lock_ring CMD ARG... -- CMD ARG... and the ring in the palette
    # e6: 90% of the background, the layout box too (swaylock's own is black)
    _in=${HEX_BG}e6
    _sz=$(look_font_size); : "${_sz:=12}"; _fs=$(font_spec)
    "$@" --font "${_fs%%:*}" --font-size $((_sz * 5 / 3)) --indicator-radius 72 --indicator-thickness 6 --show-failed-attempts \
        --inside-color "$_in" --ring-color "$HEX_ACCENT" --key-hl-color "$HEX_FG" --bs-hl-color "$HEX_ANSI_1" --text-color "$HEX_FG" \
        --line-color 00000000 --separator-color 00000000 --line-clear-color 00000000 --line-ver-color 00000000 --line-wrong-color 00000000 \
        --inside-clear-color "$_in" --ring-clear-color "$HEX_MUTED" --text-clear-color "$HEX_FG" \
        --inside-ver-color "$_in" --ring-ver-color "$HEX_FG" --text-ver-color "$HEX_FG" \
        --inside-wrong-color "$_in" --ring-wrong-color "$HEX_ANSI_1" --text-wrong-color "$HEX_ANSI_1" \
        --layout-text-color "$HEX_FG" --layout-bg-color "$_in" --layout-border-color 00000000 \
        --caps-lock-key-hl-color "$HEX_ANSI_3" --text-caps-lock-color "$HEX_ANSI_3" \
        --ring-caps-lock-color "$HEX_ANSI_3" --inside-caps-lock-color "$_in" --line-caps-lock-color 00000000 --caps-lock-bs-hl-color "$HEX_ANSI_1"
}
# under the pictures folder user-dirs.dirs names, so ~/Pictures gets no twin
layout_capture() {   # layout_capture screen|area|window [--wait N]
    CAPTURE_DIR=$(user_pictures)/screenshots
    _what=${1:-screen}; _wait=0
    if [ "${2:-}" = --wait ]; then _wait=${3:-}; fi
    case $_what in screen|area|window) ;; *) refuse "$(tl 'capture takes screen, area or window')" ;; esac
    case $_wait in ''|*[!0-9]*) refuse "--wait takes whole seconds" ;; esac
    [ "$OS" != Darwin ] || refuse "not on macOS, which has its own (Shift+Command+5)"
    [ -n "${WAYLAND_DISPLAY:-}" ] || refuse "$(tl 'captures the desktop: run it inside it (Print)')"
    wm_capture_here || refuse "$(wm_missing capture)"
    [ "$_what" != area ] || wm_pick_here || refuse "$(wm_missing pick)"
    [ "$_wait" = 0 ] || sleep "$_wait"
    mkdir -p "$CAPTURE_DIR"
    _b=$(date +%Y-%m-%d-%H%M%S); _f=$CAPTURE_DIR/$_b.png; _n=2
    while [ -e "$_f" ]; do _f=$CAPTURE_DIR/$_b-$_n.png; _n=$((_n + 1)); done
    case $_what in
        screen) _o=$(wm_outputs | jq -r '.[] | select(.focused) | .name' 2>/dev/null | head -1)
            if [ -n "$_o" ]; then set -- -o "$_o"; else set --; fi ;;
        area) _g=$(wm_pick) && [ -n "$_g" ] || { echo "$(tl 'no area picked: nothing captured')"; return 1; }
            set -- -g "$_g" ;;
        window) _g=$(wm_tree | jq -r '[.. | objects | select(.focused? == true and .type? != "workspace" and .type? != "output")][0] | if . == null then "" else "\(.rect.x),\(.rect.y) \(.rect.width)x\(.rect.height)" end' 2>/dev/null || :)
            [ -n "$_g" ] || refuse "$(tl 'no window in front to capture')"
            set -- -g "$_g" ;;
    esac
    wm_capture "$@" "$_f" || { rm -f "$_f"; refuse "$(wm_missing capture-failed)"; }   # -c: the pointer in the picture
    _c=''
    if wm_copy_here && wm_copy --type image/png 2>/dev/null < "$_f"; then _c=', and on the clipboard'; fi
    # shellcheck disable=SC2088   # the path as you read it, a tilde and all
    echo "~/${_f#"$HOME"/}$_c"
}
layout_cleanup() {
    sound_stop
    memory_stop
    semantic_stop
    notify_stop
    jobs_end
    machine_rm now
}
# Open the log once, before sway. Its directory can disappear while the desktop
# is locked. Never reopen that path on the way out or return a cleanup error to tty1.
layout_managed() {
    wm_start "$@" >&3 2>&1 3>&- || st=$?
    printf '%s\033[2J\033[H\033[?25l' "$_vt_ground"
    layout_cleanup >&3 2>&1 3>&- || :
}
layout_start() {   # layout_start PENDING -- sway on this console, PENDING a layout's words
    pending=$1
    [ -z "$(desktop_na)" ] || refuse "$(desktop_na)"
    # the login screen still runs this: your shell, not a dead end
    if [ "$DESKTOP" != sway ] && on_console && [ -z "${WAYLAND_DISPLAY:-}" ]; then
        echo "$(tl 'The desktop is off (spark-shell on desktop brings it back). This is your shell.')"
        rm -rf "$TMP"; trap - EXIT
        # shellcheck disable=SC2086   # the -u words, split on purpose
        exec env $CONFIG_UNSET "${SHELL:-/bin/sh}" -l
    fi
    [ "$DESKTOP" = sway ] || refuse "DESKTOP=$DESKTOP -- spark-shell on desktop"
    [ -z "$(desktop_tools)" ] || refuse "$(tl 'not installed:%s (spark-shell on)' "$(desktop_tools)")"
    [ -f "$(wm_config_file)" ] && [ -f "$(term_config_file)" ] || refuse "$(tl 'the %s and %s settings are missing (spark-shell on)' "$WM_NAME" "$TERM_NAME")"
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then layout_list; return 0; fi
    on_console || refuse "$(tl 'needs a console login (tty1 to tty9): ssh and terminal windows cannot start sway')"
    runtime_dir
    log_dir=${XDG_STATE_HOME:-$HOME/.local/state}/spark-shell
    mkdir_private "$log_dir"
    [ -z "${pending:-}" ] || printf '%s\n' "$pending" > "$LAYOUT_PENDING"
    rm -f "$BAR_WS_ORDER" "$STATE_DIR/ws-pool"   # a new login
    st=0; _started=$(date +%s)
    art_stills_prune   # a still whose picture is gone would stop sway on its line
    sound_start "$log_dir/sound.log"
    memory_start "$log_dir/guard.log"
    # no session bus from logind (Void): dbus-run-session, so a program's notification reaches the server
    _bus=''; notify_bus || ! command -v dbus-run-session >/dev/null 2>&1 || _bus=dbus-run-session
    # the console blank and its cursor hidden as sway takes it (#a2-sign-in-blink): what was printed here never shows again at the
    # logoff, and no cursor blinks between the two screens. Only here, past every refusal: a desktop that never starts keeps
    # its shell readable, the cursor back on every way out
    _vt_ground=''
    if [ "${TERM:-}" = linux ]; then
        # Replay the same safe palette on return, before teardown. A running
        # session can have changed the VT even while Sway had the display.
        _vt_ground=$(login_console_ground) || _vt_ground=''
        printf '%s\033[2J\033[H\033[?25l' "$_vt_ground"; CURSOR_AWAY=1   # core's EXIT trap shows it again, a signal too
    fi
    if [ -n "$_vt_ground" ]; then
        # shellcheck disable=SC2086
        set -- $CONFIG_UNSET $_bus
        # Only a failed redirection can take the fallback. The function records sway's status in st.
        layout_managed "$@" 2>/dev/null 3>"$log_dir/$WM_NAME.log" || layout_managed "$@" 3>/dev/null
    else
        # shellcheck disable=SC2086
        wm_start $CONFIG_UNSET $_bus 2>"$log_dir/$WM_NAME.log" || st=$?
        layout_cleanup
    fi
    # a desktop that ran and then crashed ends the login as leaving it does: its screen may have been locked, and the
    # shell under it is open to whoever sits there. One that never came up keeps its shell, for the reason to be read
    [ "$st" = 0 ] || [ $(( $(date +%s) - _started )) -lt 10 ] || st=0
    if [ "${TERM:-}" = linux ]; then   # a desktop that ran: the console blank as the login screen comes back; one that never came up: the cursor back alone
        if [ "$st" != 0 ]; then   # the shell's own colors, not the login's ground: these words are to be read
            [ ! -r "$CONSOLE_COLORS" ] || cat "$CONSOLE_COLORS"
            printf '\033[2J\033[H\033[?25h'
        elif [ -n "$_vt_ground" ]; then :
        else printf '\033[2J\033[H\033[?25h'; fi
        CURSOR_AWAY=''
    fi
    [ "$st" = 0 ] || desktop_lost "$log_dir/$WM_NAME.log"
    exit "$st"
}

# cmd_login [on|off]
cmd_login() {
    case ${1:-} in
        on) shift; cmd_on login "$@" ;;
        off) shift; cmd_off login "$@" ;;
        '') config_load; [ "$OS" = Darwin ] || pm_detect; status_login ;;
        *) refuse_in login "on or off: spark-shell login on" ;;
    esac
}

