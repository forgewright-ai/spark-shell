# shellcheck extended-analysis=false
# --- a screen being tried: a resolution, a scale or a turn the dialog asked for, live at once and written only when it is
# kept. A timer in a session of its own puts back what was there, whatever ends the dialog or its provider; screens.conf is
# left alone until then, so a crash or a logout leaves the next login as it was
# sets: TRIAL_SECONDS
# reads: REPO STATE_DIR TAB TMP US WM_NAME
TRIAL_SECONDS=15   # before a change nobody kept goes back
trial_seconds() { case ${SPARK_SHELL_TRIAL_SECONDS:-} in [1-9]|[1-5][0-9]|60) printf '%s' "$SPARK_SHELL_TRIAL_SECONDS" ;; *) printf '%s' "$TRIAL_SECONDS" ;; esac; }   # the variable is the suite's alone
# the state, one file a session: KEY US VALUES a line, every value checked or a number before it is written
#   token       this trial's own word: the timer acts on its own trial alone
#   pid         the timer
#   port, ref   the screen tried, and the word its lines go by
#   tried, said what changed, in the compositor's words and as a person reads it
#   undo        the step that takes it back once kept
#   back        what the compositor is told to take it back now
#   was         PORT REF MODE SCALE TURN X Y of each screen on, before
#   keep        a line for screens.conf: screen REF WORDS SIDE OTHER, or place REF X Y
trial_file() {   # -> this session's state in the runtime folder; false with none
    [ -n "${XDG_RUNTIME_DIR:-}" ] || return 1
    eval "_tfs=\${$(wm_env_name):-}"
    printf '%s/spark-shell/trial.%s' "$XDG_RUNTIME_DIR" "$(printf '%s' "$_tfs" | cksum | cut -d' ' -f1)"
}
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
    ( umask 077; mkdir -p "${_trf%/*}" ) 2>/dev/null || { echo "nothing can be noted in $XDG_RUNTIME_DIR, so no change is tried"; exit 1; }
    locked "$_trf.lock" screen 8 "$@"
)
trial_start() {   # trial_start PORT scale|mode|transform VALUE -- the change at once; it goes back unless kept. What the dialog shows is $TMP/screen.trial
    [ "$(screen_find "$1" | cut -f3)" = on ] || { layout_screen "$@"; return; }   # a screen off shows nothing to judge: as any other change
    wm_up || refuse "changes the desktop's screens: run it inside it"
    trial_locked trial_apply "$@"
}
trial_apply() {   # trial_apply PORT KIND VALUE -- under the lock
    trial_settle_now || return 1
    _tar=$(screen_find "$1"); _tap=$(printf '%s' "$_tar" | cut -f1)
    _tai=$(screen_ref "$(printf '%s' "$_tar" | cut -f2)" "$_tap") || refuse "that screen has no name $WM_NAME can be told"
    screen_setting "$_tap" "$2" "$3"   # _cmd
    if trial_in_use "$_tar" "$2" "$3"; then printf 'null' > "$TMP/screen.undo"; echo "$_tap is $(trial_words "$2" "$3") already"; return 0; fi
    case $2 in
        mode) _tab=$(printf '%s' "$_tar" | cut -f4); [ -n "$_tab" ] || refuse "the resolution $_tap has now is not known, so none is tried" ;;
        scale) _tab=$(printf '%s' "$_tar" | cut -f5) ;;
        *) _tab=$(printf '%s' "$_tar" | cut -f11); : "${_tab:=normal}" ;;
    esac
    _tat=$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n'); _tas=$(trial_words "$2" "$3")
    { printf '%s\n' "token$US$_tat" "port$US$_tap" "ref$US$_tai" "identity$US$(screen_target_sum "$_tar")" "tried$US$_cmd" "said$US$_tas" "undo$US$2 $_tap $2=$_tab" "back$US$2 $_tab"; trial_was; } > "$TMP/trial"
    # the state, then the timer, then the change: cut short anywhere, what was there comes back
    trial_put < "$TMP/trial" 2>/dev/null || refuse "nothing can be noted in $XDG_RUNTIME_DIR, so no change is tried"
    trial_timer_start "$_tat"; printf '%s\n' "pid$US$_tti" >> "$TMP/trial"
    trial_put < "$TMP/trial" || { trial_end; echo 'the display recovery timer could not be recorded; nothing changed'; return 1; }
    screen_send "$_tai" "$_tap" "$_cmd" || { trial_end; refuse "$WM_NAME refused: output $_tap $_cmd"; }
    SCREEN_TRIED=$TMP/trial.keep; : > "$SCREEN_TRIED"
    screen_save "$_tai" "$_cmd" || { SCREEN_TRIED=''; trial_restore; return 1; }
    [ "$2" != transform ] || screen_beside_again "$_tai" || { SCREEN_TRIED=''; trial_restore; return 1; }
    screen_origin >/dev/null || { SCREEN_TRIED=''; trial_restore; return 1; }
    SCREEN_TRIED=''
    read_once_end
    trial_in_use "$(screen_find "$_tap")" "$2" "$3" || { trial_restore; echo 'the display did not confirm the requested setting'; return 1; }
    cat "$_trf" "$TMP/trial.keep" > "$TMP/trial.complete" && trial_put < "$TMP/trial.complete" || {
        trial_restore; echo 'the display recovery record could not be completed'; return 1;
    }
    layout_refit_soon screen
    jq -cn --arg said "$_tas" --argjson s "$(trial_seconds)" --arg n "$_tap" --arg trial "$_tat" \
        '{said: $said, seconds: $s, keep: {name: "display_keep", arguments: {screen: $n, trial:$trial}}, back: {name: "display_back", arguments: {screen: $n, trial:$trial}}}' > "$TMP/screen.trial"
    echo "$_tap $_tas, back in $(trial_seconds) seconds unless kept"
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
        transform:90) printf 'turned right' ;;
        transform:180) printf 'upside down' ;;
        transform:270) printf 'turned left' ;;
        *) printf 'upright' ;;
    esac
}
trial_was() {   # -> a was line a screen on
    screen_rows | awk -F '\t' -v OFS='\t' '$3 == "on" { print $1, $2, ($4 == "" ? "-" : $4), $5, ($11 == "" ? "normal" : $11), $6, $7 }' \
        | while IFS="$TAB" read -r _twn _twi _twm _tws _twt _twx _twy; do
            _twidentity=$(screen_target_sum "$_twn$TAB$_twi")
            _twi=$(screen_ref "$_twi" "$_twn") || continue
            printf '%s\n' "was$US$_twn$US$_twi$US$_twm$US$_tws$US$_twt$US$_twx$US$_twy$US$_twidentity"
        done
}
trial_record_move() (   # PORT COMMAND -- durable, guarded intent survives interruption before readback
    _trf=$(trial_file) && [ -s "$_trf" ] || exit 1
    read_once_end
    _move_row=$(screen_find "$1")
    _move_prior=$(awk -F '\037' -v n="$1" '$2 == n { if ($1 == "was") before=$0; if ($1 == "after") after=$0 } END {print (after == "" ? before : after)}' "$_trf")
    [ -n "$_move_prior" ] && [ "$(screen_target_sum "$_move_row")" = "$(printf '%s' "$_move_prior" | cut -d "$US" -f9)" ] || exit 1
    [ "$(printf '%s' "$_move_row" | cut -f6,7)" = "$(printf '%s' "$_move_prior" | cut -d "$US" -f7,8 | tr "$US" '\t')" ] || exit 1
    awk -F '\037' -v OFS='\037' -v n="$1" -v command="$2" '
        {print}
        $1 == "was" && $2 == n { split(command, words, " "); $1="after"; $7=words[2]; $8=words[3]; intended=$0 }
        END {if (intended != "") print intended; else exit 1}' "$_trf" > "$TMP/trial.move" && trial_put < "$TMP/trial.move"
)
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
    echo "$1; recovery is unconfirmed and those changes are preserved"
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
        screen_send "$(trial_get ref)" "$_trp" "$_back" || { echo 'the display refused recovery; the trial record is retained'; return 1; }
        read_once_end
        trial_in_use "$(screen_find "$_trp")" "$_trkind" "$_trbefore" || { echo 'display recovery could not be verified; the trial record is retained'; return 1; }
    fi
    # A turn can reposition other screens. Restore just those positions, comparing
    # each with its recorded post-change position; unrelated mode/scale edits stay.
    _trfailed=''; _trconflict=''
    while IFS="$US" read -r _trk _trn _tri _trm _trs _trt _trx _try _tridentity; do
        [ "$_trk" = was ] || continue
        _tra=$(awk -F '\037' -v n="$_trn" '$1 == "after" && $2 == n {print $7 "\t" $8}' "$_trf")
        [ -n "$_tra" ] || continue
        read_once_end
        _trr=$(screen_find "$_trn")
        [ "$(screen_target_sum "$_trr")" = "$_tridentity" ] || { _trconflict=1; continue; }
        _trnow=$(printf '%s' "$_trr" | cut -f6,7)
        [ "$_trnow" != "$_trx$TAB$_try" ] || continue
        if ! printf '%s\n' "$_tra" | grep -qxF -- "$_trnow"; then _trconflict=1; continue; fi
        screen_send "$_tri" "$_trn" "position $_trx $_try" || { _trfailed=1; continue; }
        read_once_end
        [ "$(screen_find "$_trn" | cut -f6,7)" = "$_trx$TAB$_try" ] || _trfailed=1
    done < "$_trf"
    [ -z "$_trfailed" ] || { echo 'some screen positions changed or could not be restored; the trial record is retained'; return 1; }
    [ -z "$_trconflict" ] || { trial_conflict 'other screens changed since this trial'; return 1; }
    trial_end
    layout_refit_soon screen
}
trial_write() {   # under the lock: persist only a trial the native compositor still confirms
    _twtried=$(trial_get tried)
    read_once_end
    [ "$(screen_target_sum "$(screen_find "$(trial_get port)")")" = "$(trial_get identity)" ] || { echo 'the display target changed; the trial is not kept'; return 1; }
    trial_in_use "$(screen_find "$(trial_get port)")" "${_twtried%% *}" "${_twtried#* }" || { echo 'the display changed since this trial; inspect it before keeping it'; return 1; }
    screen_trial_save "$_trf" || return 1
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
trial_settle_now() { [ ! -s "$_trf" ] || { echo 'a display trial is pending: explicitly keep it or go back before another change'; return 1; }; }
trial_answer() {   # trial_answer keep|back PORT TOKEN -- the person's word on this exact trial
    trial_locked trial_answer_now "$@"
}
trial_answer_now() {
    [ -s "$_trf" ] && [ "$(trial_get port)" = "$2" ] || { echo "nothing is being tried on $2: it was kept, or it went back"; return 1; }
    [ -n "${3:-}" ] && [ "$(trial_get token)" = "$3" ] || { echo 'that display trial is no longer current; inspect the screen again'; return 1; }
    if [ "$1" = back ]; then trial_restore || return 1; echo "$2 is back as it was"; return 0; fi
    _tns=$(trial_get said); _tnu=$(trial_get undo)
    _tnport=$(trial_get port); _tnidentity=$(screen_find "$_tnport" | cut -f2)
    _tntoken=$(receipt_begin display "$(jq -cn --arg port "$_tnport" --arg identity "$_tnidentity" '{port:$port,identity:$identity}')" "$(jq -cn --arg command "$(trial_get back)" '{command:$command}')" '{}') || return 1
    printf 'unconfirmed\n' > "$TMP/action.status"
    trial_write > "$TMP/trial.said" || { cat "$TMP/trial.said"; return 1; }
    _tnguard=$(screen_guard) && receipt_finish "$_tntoken" "$(jq -cn --arg guard "$_tnguard" '{guard:$guard}')" || { echo 'display kept, but its recovery record is unconfirmed'; return 1; }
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
