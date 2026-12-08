# shellcheck extended-analysis=false
# --- a screen being tried: a resolution, a scale or a turn the dialog asked for, live at once and written only when it is
# kept. A timer in a session of its own puts back what was there, whatever ends the dialog or its provider; screens.conf is
# left alone until then, so a crash or a logout leaves the next login as it was
# sets: TRIAL_SECONDS
# reads: REPO STATE_DIR TMP US WM_NAME
TRIAL_SECONDS=15   # before a change nobody kept goes back
trial_seconds() { case ${SPARK_SHELL_TRIAL_SECONDS:-} in [1-9]|[1-5][0-9]|60) printf '%s' "$SPARK_SHELL_TRIAL_SECONDS" ;; *) printf '%s' "$TRIAL_SECONDS" ;; esac; }   # the variable is the suite's alone
# the state, one file a session: KEY US VALUES a line, every value checked or a number before it is written
#   token       this trial's own word: the timer acts on its own trial alone
#   pid         the timer
#   port, ref   the screen tried, and the word its lines go by
#   tried, said what changed, in the compositor's words and as a person reads it
#   undo        the step that takes it back once kept
#   back        what the compositor is told to take it back now
# the other screens' places follow from the arrangement (src/screen.sh): they need no line here
trial_file() { screen_session_file trial; }   # -> this session's state in the runtime folder; false with none
trial_controls() (   # exact recovery handles remain available after a provider or timer failed
    _trf=$(trial_file) && [ -s "$_trf" ] || { printf null; exit; }
    cp "$_trf" "$TMP/trial.inspect" 2>/dev/null || { printf null; exit; }
    _trf=$TMP/trial.inspect
    _tcp=$(trial_get port); _tct=$(trial_get token)
    screen_port_ok "$_tcp" && [ "${#_tct}" = 16 ] || { printf null; exit; }
    case $_tct in *[!0-9a-f]*) printf null; exit ;; esac
    jq -cn --arg port "$_tcp" --arg token "$_tct" '{screen:$port,trial:$token}'
)
trial_get() { awk -F '\037' -v k="$1" '$1 == k { print $2; exit }' "$_trf" 2>/dev/null || :; }   # trial_get KEY -> its first value
trial_put() { ( umask 077; mkdir -p "${_trf%/*}" && _tpn=$(mktemp "$_trf.XXXXXX") && cat > "$_tpn" && mv -f "$_tpn" "$_trf" ); }   # stdin -> the state, whole, 0600
trial_locked() { display_locked trial_locked_now "$@"; }
trial_locked_now() (   # trial_locked COMMAND... -- one at a time, _trf the state: the dialog's calls and the timer
    _trf=$(trial_file) || { echo 'a screen is tried with XDG_RUNTIME_DIR set, and it is not here'; exit 1; }
    ( umask 077; mkdir -p "${_trf%/*}" ) 2>/dev/null || { echo "$(tl 'nothing can be noted in %s, so no change is tried' "$XDG_RUNTIME_DIR")"; exit 1; }
    locked "$_trf.lock" screen 8 "$@"
)
trial_start() {   # trial_start PORT scale|mode|transform VALUE -- the change at once; it goes back unless kept. What the dialog shows is $TMP/screen.trial
    [ "$(screen_find "$1" | cut -f3)" = on ] || { layout_screen "$@"; return; }   # a screen off shows nothing to judge: as any other change
    wm_up || refuse "$(tl "changes the desktop's screens: run it inside it")"
    trial_locked trial_apply "$@"
}
trial_apply() {   # trial_apply PORT KIND VALUE -- under the lock
    trial_settle_now || return 1
    _tar=$(screen_find "$1"); _tap=$(printf '%s' "$_tar" | cut -f1)
    _tai=$(screen_ref "$(printf '%s' "$_tar" | cut -f2)" "$_tap") || refuse "$(tl 'that screen has no name %s can be told' "$WM_NAME")"
    screen_setting "$_tap" "$2" "$3"   # _cmd
    if trial_in_use "$_tar" "$2" "$3"; then printf 'null' > "$TMP/screen.undo"; echo "$(tl '%s is %s already' "$_tap" "$(trial_words "$2" "$3")")"; return 0; fi
    case $2 in
        mode) _tab=$(printf '%s' "$_tar" | cut -f4); [ -n "$_tab" ] || refuse "$(tl 'the resolution %s has now is not known, so none is tried' "$_tap")" ;;
        scale) _tab=$(printf '%s' "$_tar" | cut -f5) ;;
        *) _tab=$(printf '%s' "$_tar" | cut -f11); : "${_tab:=normal}" ;;
    esac
    _tat=$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n'); _tas=$(trial_words "$2" "$3")
    printf '%s\n' "token$US$_tat" "port$US$_tap" "ref$US$_tai" "identity$US$(screen_target_sum "$_tar")" "tried$US$_cmd" "said$US$_tas" "undo$US$2 $_tap $2=$_tab" "back$US$2 $_tab" > "$TMP/trial"
    # the state, then the timer, then the change: cut short anywhere, what was there comes back
    trial_put 2>/dev/null < "$TMP/trial" || refuse "$(tl 'nothing can be noted in %s, so no change is tried' "$XDG_RUNTIME_DIR")"
    trial_timer_start "$_tat"; printf '%s\n' "pid$US$_tti" >> "$TMP/trial"
    trial_put < "$TMP/trial" || { trial_end; echo "$(tl 'the display recovery timer could not be recorded; nothing changed')"; return 1; }
    screen_send "$_tai" "$_tap" "$_cmd" || { trial_end; refuse "$(tl '%s refused: output %s %s' "$WM_NAME" "$_tap" "$_cmd")"; }
    read_once_end
    trial_in_use "$(screen_find "$_tap")" "$2" "$3" || { trial_restore; echo "$(tl 'the display did not confirm the requested setting')"; return 1; }
    screen_arrange "$_tap" || { trial_restore; echo "$(tl 'the screens could not be placed edge to edge; the trial went back')"; return 1; }   # its size changed: the others move, live alone
    layout_refit_soon screen
    jq -cn --arg said "$_tas" --argjson s "$(trial_seconds)" --arg n "$_tap" --arg trial "$_tat" \
        '{said: $said, seconds: $s, keep: {name: "display_keep", arguments: {screen: $n, trial:$trial}}, back: {name: "display_back", arguments: {screen: $n, trial:$trial}}}' > "$TMP/screen.trial"
    echo "$(tl '%s %s, back in %s seconds unless kept' "$_tap" "$_tas" "$(trial_seconds)")"
}
trial_in_use() {   # trial_in_use ROW KIND VALUE -> 0 when the screen has it already
    case $2 in
        mode) _tiu=$(printf '%s' "$1" | cut -f4); [ "$_tiu" = "$3" ] || [ "${_tiu%%@*}" = "$3" ] ;;
        scale) awk -v a="$(printf '%s' "$1" | cut -f5)" -v b="$3" 'BEGIN { d = a - b; exit !(d < 0.005 && d > -0.005) }' ;;   # the compositor rounds a scale to a 120th
        *) _tiu=$(printf '%s' "$1" | cut -f11); [ "${_tiu:-normal}" = "$3" ] ;;
    esac
}
trial_words() {   # trial_words KIND VALUE -> 1920x1080 60 Hz, scale 150%, turned right
    case $1:$2 in
        mode:*@*Hz) _twr=${2#*@}; printf '%s %s Hz' "${2%%@*}" "$(awk -v r="${_twr%Hz}" 'BEGIN { s = sprintf("%.2f", r); sub(/[.]?0+$/, "", s); print s }')" ;;
        mode:*) printf '%s' "$2" ;;
        scale:*) awk -v s="$2" 'BEGIN { printf "scale %d%%", s * 100 + 0.5 }' ;;
        transform:90) printf '%s' "$(tl 'turned right')" ;;
        transform:180) printf '%s' "$(tl 'upside down')" ;;
        transform:270) printf '%s' "$(tl 'turned left')" ;;
        *) printf '%s' "$(tl 'upright')" ;;
    esac
}
trial_timer_start() {   # trial_timer_start TOKEN -- _tti its pid: its own session, no wire of the provider's held open
    set -- sh "$REPO/spark-shell" desktop --trial "$1" "$(trial_seconds)"
    if command -v setsid >/dev/null 2>&1; then setsid "$@" </dev/null >/dev/null 2>&1 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- &
    else python3 -I -c 'import os,sys; os.setsid(); os.execvp(sys.argv[1],sys.argv[1:])' "$@" </dev/null >/dev/null 2>&1 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- & fi
    _tti=$!
}
trial_timer() {   # trial_timer TOKEN SECONDS -- the timer itself: what was there back, when its trial still stands
    case ${1:-} in ''|*[!0-9a-f]*) return 1 ;; esac
    case ${2:-} in ''|*[!0-9]*) return 1 ;; esac
    trap '' HUP
    sleep "$2" & _tts=$!
    trap 'kill "$_tts" 2>/dev/null || :; exit 143' TERM
    wait "$_tts" || :
    trial_locked trial_over "$1" || :
}
trial_over() { [ "$(trial_get token)" != "$1" ] || trial_restore; }   # trial_over TOKEN -- under the lock
trial_conflict() {   # preserve evidence and external state without blocking future display operations
    receipt_begin display "$(jq -cn --arg port "$(trial_get port)" '{port:$port}')" \
        "$(jq -cn --rawfile trial "$_trf" '{trial:$trial}')" "$(jq -cn --arg reason "$1" '{reason:$reason}')" >/dev/null || return 1
    trial_end
    echo "$(tl '%s; recovery is unconfirmed and those changes are preserved' "$1")"
    printf 'unconfirmed\n' > "$TMP/action.status"
    return 1
}
trial_restore() {   # undo only the fields this trial changed, and only while they still match its result
    _trp=$(trial_get port); _tried=$(trial_get tried); _back=$(trial_get back)
    _trkind=${_tried%% *}; _trvalue=${_tried#* }; _trbefore=${_back#* }
    read_once_end
    _trrow=$(screen_find "$_trp")
    [ -n "$_trrow" ] && [ "$(screen_target_sum "$_trrow")" = "$(trial_get identity)" ] || { trial_conflict 'the display target changed'; return 1; }
    if ! trial_in_use "$_trrow" "$_trkind" "$_trbefore"; then
        trial_in_use "$_trrow" "$_trkind" "$_trvalue" || { trial_conflict 'the display changed since this trial'; return 1; }
        screen_send "$(trial_get ref)" "$_trp" "$_back" || { echo "$(tl 'the display refused recovery; the trial record is retained')"; return 1; }
        read_once_end
        trial_in_use "$(screen_find "$_trp")" "$_trkind" "$_trbefore" || { echo "$(tl 'display recovery could not be verified; the trial record is retained')"; return 1; }
    fi
    screen_arrange || { echo "$(tl 'the screens could not be placed again; the trial record is retained')"; return 1; }   # the others back where the setting before puts them
    trial_end
    layout_refit_soon screen
}
trial_write() {   # under the lock: persist only a trial the native compositor still confirms
    _twtried=$(trial_get tried)
    read_once_end
    [ "$(screen_target_sum "$(screen_find "$(trial_get port)")")" = "$(trial_get identity)" ] || { echo "$(tl 'the display target changed; the trial is not kept')"; return 1; }
    trial_in_use "$(screen_find "$(trial_get port)")" "${_twtried%% *}" "${_twtried#* }" || { echo "$(tl 'the display changed since this trial; inspect it before keeping it')"; return 1; }
    printf '%s\n' "$(trial_get ref)$US$_twtried" > "$TMP/trial.edits"
    screen_arrange "$(trial_get port)" || { echo "$(tl 'the screens could not be placed edge to edge; inspect them before keeping it')"; return 1; }
    cat "$TMP/arranged" >> "$TMP/trial.edits"
    screen_conf_save "$TMP/trial.edits" || return 1
    trial_end
    login_screens_follow || return 1
    layout_refit_soon screen
}

trial_end() {   # under the lock: the state gone, its timer with it
    _tep=$(trial_get pid); _tet=$(trial_get token); rm -f "$_trf"
    case $_tep in ''|*[!0-9]*|"$$") return 0 ;; esac   # never itself
    if { tr '\0' '\n' < "/proc/$_tep/cmdline"; } 2>/dev/null | grep -qxF -- "$_tet"; then kill "$_tep" 2>/dev/null || :; fi   # this trial's, by its token; with no /proc it ends by itself and finds nothing
    return 0
}
trial_settle() {   # a new mutation cannot implicitly authorize a pending trial
    _tsf=$(trial_file) && [ -s "$_tsf" ] || return 0
    trial_locked trial_settle_now
}
trial_settle_now() { [ ! -s "$_trf" ] || { echo "$(tl 'a display trial is pending: explicitly keep it or go back before another change')"; return 1; }; }
trial_answer() {   # trial_answer keep|back PORT TOKEN -- the person's word on this exact trial
    trial_locked trial_answer_now "$@"
}
trial_answer_now() {
    [ -s "$_trf" ] && [ "$(trial_get port)" = "$2" ] || { echo "$(tl 'nothing is being tried on %s: it was kept, or it went back' "$2")"; return 1; }
    [ -n "${3:-}" ] && [ "$(trial_get token)" = "$3" ] || { echo "$(tl 'that display trial is no longer current; inspect the screen again')"; return 1; }
    if [ "$1" = back ]; then trial_restore || return 1; echo "$(tl '%s is back as it was' "$2")"; return 0; fi
    _tns=$(trial_get said); _tnu=$(trial_get undo)
    _tnport=$(trial_get port); _tnidentity=$(screen_find "$_tnport" | cut -f2)
    _tntoken=$(receipt_begin display "$(jq -cn --arg port "$_tnport" --arg identity "$_tnidentity" '{port:$port,identity:$identity}')" "$(jq -cn --arg command "$(trial_get back)" '{command:$command}')" '{}') || return 1
    printf 'unconfirmed\n' > "$TMP/action.status"
    trial_write > "$TMP/trial.said" || { cat "$TMP/trial.said"; return 1; }
    _tnguard=$(screen_guard) && receipt_finish "$_tntoken" "$(jq -cn --arg guard "$_tnguard" '{guard:$guard}')" || { echo "$(tl 'display kept, but its recovery record is unconfirmed')"; return 1; }
    tool_call_json display_restore "$_tntoken" > "$TMP/screen.undo"
    echo "$2 $_tns kept"
    cat "$TMP/trial.said"
}

display_locked() {   # trials, direct changes and recovery share one domain lock
    if [ "${DISPLAY_LOCKED:-}" = 1 ]; then "$@"; return; fi
    mkdir_private "$STATE_DIR" || return 1
    locked "$STATE_DIR/display.lock" display 8 display_locked_run "$@"
}
display_locked_run() { DISPLAY_LOCKED=1; "$@"; }
