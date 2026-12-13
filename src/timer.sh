# shellcheck extended-analysis=false
# --- timer (#a5-timer): the time domain beside reminders. Words: timer, length, time left; the stopwatch
# sets: STOPWATCH_FILE TIMER_DIR
# reads: PANEL_SEP STATE_DIR
TIMER_DIR=$STATE_DIR/timers
STOPWATCH_FILE=$STATE_DIR/stopwatch
# A timer is one small file in TIMER_DIR, never sourced: LENGTH (seconds), WORDS, and either END (the time of day it ends, so
# a clock change or a suspend never moves it) or LEFT (the seconds left while it is paused); RUNG once its end has rung.

timer_length() {   # timer_length WORD -> its seconds: 10m, 1h30m, 90s, 2h; 24 hours at most; false for anything else
    case $1 in ''|*[!0-9hms]*) return 1 ;; esac
    printf '%s' "$1" | awk '{
        s = $0; t = 0; seen = ""
        while (s != "") {
            if (!match(s, /^[0-9]+[hms]/)) exit 1
            n = substr(s, 1, RLENGTH - 1) + 0; u = substr(s, RLENGTH, 1)
            if (index(seen, u) || (u == "h" && n > 24) || (u == "m" && n > 1440) || n > 86400) exit 1
            seen = seen u; t += n * (u == "h" ? 3600 : (u == "m" ? 60 : 1)); s = substr(s, RLENGTH + 1)
        }
        if (t < 1 || t > 86400) exit 1
        print t }'
}
timer_value() { sed -n "s/^$2=//p" "$1" | head -1; }   # timer_value FILE KEY -> its value; a file is read, never run
timer_ok() {   # timer_ok FILE -> 0 when it reads: a length, and an end or a time left, each a number
    _tvl=$(timer_value "$1" LENGTH); _tve=$(timer_value "$1" END); _tvf=$(timer_value "$1" LEFT)
    case $_tvl in ''|*[!0-9]*) return 1 ;; esac
    case $_tve$_tvf in ''|*[!0-9]*) return 1 ;; esac
    [ -z "$_tve" ] || [ -z "$_tvf" ]
}
timer_files() {   # -> each timer's file that reads, the soonest end first; one that does not read is named once on stderr, never acted on
    [ -d "$TIMER_DIR" ] || return 0
    for _tf in "$TIMER_DIR"/t-*; do
        [ -f "$_tf" ] && [ ! -L "$_tf" ] || continue
        timer_ok "$_tf" || { echo "$(tl 'a timer file does not read, and is left alone: %s' "${_tf##*/}")" >&2; continue; }
        _tfe=$(timer_value "$_tf" END); [ -n "$_tfe" ] || _tfe=$(( $(date +%s) + $(timer_value "$_tf" LEFT) ))
        printf '%s\t%s\n' "$_tfe" "$_tf"
    done | sort -n | cut -f2
}
timer_left() {   # timer_left FILE -> the seconds left now: 0 at or after its end
    _tle=$(timer_value "$1" END)
    if [ -n "$_tle" ]; then _tll=$((_tle - $(date +%s))); [ "$_tll" -gt 0 ] || _tll=0; printf '%s' "$_tll"
    else timer_value "$1" LEFT; fi
}
timer_words_left() {   # timer_words_left SECONDS -> minutes until the last minute, then seconds: 12 min, 45 s
    if [ "$1" -gt 60 ]; then echo "$(tl '%s min' $(( ($1 + 59) / 60 )))"; else echo "$(tl '%s s' "$1")"; fi
}
timer_write() {   # timer_write FILE KEY=VALUE... -- the whole file in one step, private
    mkdir_private "$TIMER_DIR" || return 1
    _twn=$(mktemp "$TIMER_DIR/.new.XXXXXX") || return 1
    _twf=$1; shift; printf '%s\n' "$@" > "$_twn" && mv -f "$_twn" "$_twf" || { rm -f "$_twn"; return 1; }
}
timer_start() {   # timer_start LENGTH WORDS... -> the receipt and the new timer's id; refused: a sixth, over 24 hours, not a length
    _tsl=$(timer_length "$1") || { echo "$(tl 'a length is like 10m, 1h30m or 90s, 24 hours at most')"; return 1; }
    shift; _tsw=$(printf '%s' "$*" | tr -d '\000-\037\177' | cut_chars 60)
    [ "$(timer_files 2>/dev/null | grep -c . || :)" -lt 5 ] || { echo "$(tl 'five timers run already, the most there can be')"; return 1; }
    _tsn=$(date +%s); _tsf=$TIMER_DIR/t-$_tsn-$$
    timer_write "$_tsf" "LENGTH=$_tsl" "END=$((_tsn + _tsl))" "WORDS=$_tsw" || { echo "$(tl 'the timer could not be kept')"; return 1; }
    printf '%s\n' "${_tsf##*/}"
}
timer_file() {   # timer_file ID -> its file, when it is one of ours and reads
    case $1 in t-[0-9]*) ;; *) return 1 ;; esac
    case $1 in *[!a-z0-9-]*) return 1 ;; esac
    [ -f "$TIMER_DIR/$1" ] && [ ! -L "$TIMER_DIR/$1" ] && timer_ok "$TIMER_DIR/$1" || return 1
    printf '%s' "$TIMER_DIR/$1"
}
timer_pause() {   # timer_pause ID -- a running timer paused, a paused one going on; an ended one stays as it is
    _tpf=$(timer_file "$1") || { echo "$(tl 'no timer is called %s now' "$1")"; return 1; }
    _tpe=$(timer_value "$_tpf" END); _tpl=$(timer_value "$_tpf" LENGTH); _tpw=$(timer_value "$_tpf" WORDS)
    if [ -n "$_tpe" ]; then
        _tpn=$((_tpe - $(date +%s))); [ "$_tpn" -gt 0 ] || { echo "$(tl 'the timer has ended')"; return 1; }
        timer_write "$_tpf" "LENGTH=$_tpl" "LEFT=$_tpn" "WORDS=$_tpw" && echo "$(tl 'paused, %s left' "$(timer_words_left "$_tpn")")"
    else
        _tpn=$(timer_value "$_tpf" LEFT)
        timer_write "$_tpf" "LENGTH=$_tpl" "END=$(( $(date +%s) + _tpn ))" "WORDS=$_tpw" && echo "$(tl 'going on, %s left' "$(timer_words_left "$_tpn")")"
    fi
}
timer_add() {   # timer_add ID MINUTES -- one minute or five more; a paused timer keeps them too
    case $2 in 1|5) ;; *) echo "$(tl 'a timer takes one minute or five more')"; return 1 ;; esac
    _taf=$(timer_file "$1") || { echo "$(tl 'no timer is called %s now' "$1")"; return 1; }
    _tae=$(timer_value "$_taf" END); _tal=$(timer_value "$_taf" LENGTH); _taw=$(timer_value "$_taf" WORDS)
    if [ -n "$_tae" ]; then
        _tan=$(date +%s); [ "$_tae" -gt "$_tan" ] || _tae=$_tan   # an ended timer starts again from now
        timer_write "$_taf" "LENGTH=$((_tal + $2 * 60))" "END=$((_tae + $2 * 60))" "WORDS=$_taw" || return 1
        echo "$(tl '%s left' "$(timer_words_left $((_tae + $2 * 60 - _tan)))")"
    else
        _tal2=$(timer_value "$_taf" LEFT)
        timer_write "$_taf" "LENGTH=$((_tal + $2 * 60))" "LEFT=$((_tal2 + $2 * 60))" "WORDS=$_taw" && echo "$(tl 'paused, %s left' "$(timer_words_left $((_tal2 + $2 * 60)))")"
    fi
}
timer_stop() {   # timer_stop ID -- gone; its file kept aside for the undo while its end has not passed
    _tof=$(timer_file "$1") || { echo "$(tl 'no timer is called %s now' "$1")"; return 1; }
    mkdir_private "$TIMER_DIR/.stopped" && mv -f "$_tof" "$TIMER_DIR/.stopped/$1" || { echo "$(tl 'the timer could not be stopped')"; return 1; }
    echo "$(tl 'the timer is stopped')"
}
timer_back() {   # timer_back ID -- a stopped timer back as it was, while its end has not passed
    _tbf=$TIMER_DIR/.stopped/$1
    case $1 in t-[0-9]*) ;; *) return 1 ;; esac
    case $1 in *[!a-z0-9-]*) return 1 ;; esac
    [ -f "$_tbf" ] && timer_ok "$_tbf" || { echo "$(tl 'that timer cannot come back')"; return 1; }
    _tbe=$(timer_value "$_tbf" END)
    [ -z "$_tbe" ] || [ "$_tbe" -gt "$(date +%s)" ] || { echo "$(tl 'that timer has ended, so it does not come back')"; return 1; }
    mv -f "$_tbf" "$TIMER_DIR/$1" && echo "$(tl 'the timer is back')"
}
timer_done() {   # timer_done ID -- an ended timer, rung, put away
    _tdf=$(timer_file "$1") || { echo "$(tl 'no timer is called %s now' "$1")"; return 1; }
    rm -f "$_tdf" && echo "$(tl 'done')"
}
timer_again() {   # timer_again ID -- an ended timer started again, the same length
    _tgf=$(timer_file "$1") || { echo "$(tl 'no timer is called %s now' "$1")"; return 1; }
    _tgl=$(timer_value "$_tgf" LENGTH); _tgw=$(timer_value "$_tgf" WORDS)
    timer_write "$_tgf" "LENGTH=$_tgl" "END=$(( $(date +%s) + _tgl ))" "WORDS=$_tgw" && echo "$(tl 'again, %s' "$(timer_words_left "$_tgl")")"
}
timer_ring() {   # each timer whose end has come rings once: the reminder's chime and a notification with its words, and how
    # late when its end passed a while ago (the machine off, no bar, a suspend); RUNG kept in its own file
    _trn=$(date +%s)
    timer_files 2>/dev/null | while IFS= read -r _trf; do
        _tre=$(timer_value "$_trf" END); [ -n "$_tre" ] && [ "$_tre" -le "$_trn" ] || continue
        [ -z "$(timer_value "$_trf" RUNG)" ] || continue
        _trw=$(timer_value "$_trf" WORDS); [ -n "$_trw" ] || _trw=$(tl 'the timer')
        _trl=$((_trn - _tre)); _trs=$(tl 'the time is up')
        [ "$_trl" -le 2 ] || _trs=$(tl 'it ended %s ago' "$(timer_words_left "$_trl")")
        printf 'RUNG=%s\n' "$_trn" >> "$_trf"
        [ -n "${SPARK_SHELL_NO_CHIME:-}" ] || rem_chime
        notify_send x-spark-shell.timer "$_trw" "$_trs" clock 'open the calendar'
    done
}
timer_next() {   # -> SECONDS<tab>WORDS of the running timer to end next, for the bar; nothing while none runs
    timer_files 2>/dev/null | while IFS= read -r _tnf; do
        _tne=$(timer_value "$_tnf" END); [ -n "$_tne" ] || continue
        _tnl=$((_tne - $(date +%s))); [ "$_tnl" -gt 0 ] || continue
        printf '%s\t%s\n' "$_tnl" "$(timer_value "$_tnf" WORDS)"; break
    done
}

# the stopwatch: one file, its start and its laps as times of day; it runs with the dialog shut
stopwatch_value() { [ -f "$STOPWATCH_FILE" ] && [ ! -L "$STOPWATCH_FILE" ] && timer_value "$STOPWATCH_FILE" "$1"; }
stopwatch_ok() { _swo=$(stopwatch_value START) || return 1; case $_swo in ''|*[!0-9]*) return 1 ;; esac; }
stopwatch_run() {   # -> the seconds it has run: since its start, plus what it ran before a stop; 0 when the clock went back past its start
    _sws=$(stopwatch_value START); _swb=$(stopwatch_value BEFORE); _swb=${_swb:-0}
    case $_swb in *[!0-9]*) _swb=0 ;; esac
    if [ -n "$_sws" ]; then _swr=$(( $(date +%s) - _sws )); [ "$_swr" -ge 0 ] || { printf '0'; return 2; }; printf '%s' $((_swr + _swb))
    else printf '%s' "$_swb"; fi
}
stopwatch_toggle() {   # started from where it stood, or stopped where it is
    mkdir_private "$STATE_DIR" || return 1
    _swl=$( [ ! -f "$STOPWATCH_FILE" ] || sed -n 's/^LAP=\([0-9]*\)$/\1/p' "$STOPWATCH_FILE" | head -99)
    if stopwatch_ok; then _swn=$(stopwatch_run) || _swn=0
        { printf 'BEFORE=%s\n' "$_swn"; [ -z "$_swl" ] || printf 'LAP=%s\n' $_swl; } > "$STOPWATCH_FILE.new" && mv -f "$STOPWATCH_FILE.new" "$STOPWATCH_FILE" && echo "$(tl 'the stopwatch stopped at %s' "$(timer_clock "$_swn")")"
    else _swb=$(stopwatch_value BEFORE 2>/dev/null || :)
        { printf 'START=%s\n' "$(date +%s)"; [ -z "$_swb" ] || printf 'BEFORE=%s\n' "$_swb"; [ -z "$_swl" ] || printf 'LAP=%s\n' $_swl; } > "$STOPWATCH_FILE.new" && mv -f "$STOPWATCH_FILE.new" "$STOPWATCH_FILE" && echo "$(tl 'the stopwatch runs')"
    fi
}
stopwatch_lap() {   # a lap marked at the time run; 99 at most, said at the last
    stopwatch_ok || { echo "$(tl 'the stopwatch is not running')"; return 1; }
    _swc=$(grep -c '^LAP=' "$STOPWATCH_FILE" || :)
    [ "$_swc" -lt 99 ] || { echo "$(tl 'the stopwatch keeps 99 laps at most')"; return 1; }
    _swn=$(stopwatch_run) || _swn=0
    printf 'LAP=%s\n' "$_swn" >> "$STOPWATCH_FILE" && echo "$(tl 'lap %s at %s' $((_swc + 1)) "$(timer_clock "$_swn")")"
}
stopwatch_clear() { rm -f "$STOPWATCH_FILE" && echo "$(tl 'the stopwatch is cleared')"; }
timer_clock() {   # timer_clock SECONDS -> 1:05:09, or 05:09 under an hour
    if [ "$1" -ge 3600 ]; then printf '%d:%02d:%02d' $(($1 / 3600)) $(($1 % 3600 / 60)) $(($1 % 60)); else printf '%02d:%02d' $(($1 / 60)) $(($1 % 60)); fi
}
timer_act() {   # timer_act ACTION ARG -> one line; 1 when refused: the calendar's timers and stopwatch, as the clock section's steps
    case $1 in
        timer-start) case $2 in
                back\ *) timer_back "${2#back }" ;;
                *) _tag=$(timer_start $2) || { printf '%s\n' "$_tag"; return 1; }   # LENGTH then its words, split as typed
                   timer_ring_said "$_tag" ;;
            esac ;;
        timer-pause) timer_pause "$2" ;;
        timer-stop) _tsx=$(timer_file "$2") || { echo "$(tl 'no timer is called %s now' "$2")"; return 1; }
            if [ -n "$(timer_value "$_tsx" RUNG)" ]; then timer_done "$2"; else timer_stop "$2"; fi ;;   # an ended one: done
        timer-add) timer_add "${2%% *}" "${2##*minutes=}" ;;
        timer-again) timer_again "$2" ;;
        stopwatch-run) stopwatch_toggle ;;
        stopwatch-lap) stopwatch_lap ;;
        stopwatch-clear) stopwatch_clear ;;
        *) echo "$(tl '%s is not something the calendar does' "$1")"; return 1 ;;
    esac
}
timer_ring_said() {   # timer_ring_said ID -> the start's receipt: its length, and a word when nothing here can ring it
    _trf=$TIMER_DIR/$1
    _trt=$(tl 'a timer of %s' "$(timer_words_left "$(timer_value "$_trf" LENGTH)")")
    if bar_rings_here; then echo "$_trt"; else echo "$_trt $(tl '%s no bar of ours runs, so it cannot ring; the calendar shows the time left' "$PANEL_SEP")"; fi
}
bar_rings_here() {   # 0 when something here looks for an end each second or so: our bar, or tmux's line (macOS: up to 15 seconds late)
    [ -n "${SPARK_SHELL_RINGS:-}" ] && return 0
    sparkbar_draws 2>/dev/null || bar_loop_pid >/dev/null 2>&1 || [ -n "${TMUX:-}" ]
}
timer_rows() {   # the calendar's timers, under their heading: a new one, each with its time left and its words (paused, ended), the stopwatch
    printf -- '-\t%s\ttimer-start\t%s||\n' "$(tl 'new timer')" "$(tl timers)"
    timer_files | while IFS= read -r _trf; do
        _tri=${_trf##*/}; _trw=$(timer_value "$_trf" WORDS); [ -n "$_trw" ] || _trw=$(tl timer)
        if [ -n "$(timer_value "$_trf" RUNG)" ]; then printf -- '-\t%s %s %s\ttimer-again %s\t%s||\n' "$_trw" "$PANEL_SEP" "$(tl ended)" "$_tri" "$(tl timers)"
        elif [ -n "$(timer_value "$_trf" LEFT)" ]; then printf -- '-\t%s %s %s\ttimer-pause %s\t%s||\n' "$_trw" "$PANEL_SEP" "$(tl 'paused, %s left' "$(timer_words_left "$(timer_left "$_trf")")")" "$_tri" "$(tl timers)"
        else printf -- '-\t%s %s %s\ttimer-pause %s\t%s||\n' "$_trw" "$PANEL_SEP" "$(tl '%s left' "$(timer_words_left "$(timer_left "$_trf")")")" "$_tri" "$(tl timers)"; fi
    done
    _swr=$(stopwatch_run) || { printf -- '-\t%s\tstopwatch-run\t%s||\n' "$(tl 'stopwatch 00:00 %s the clock changed' "$PANEL_SEP")" "$(tl timers)"; return 0; }
    _swc=$( [ ! -f "$STOPWATCH_FILE" ] || grep -c '^LAP=' "$STOPWATCH_FILE" || :)
    _swt="$(tl stopwatch) $(timer_clock "$_swr")"; [ "${_swc:-0}" -eq 0 ] || _swt="$_swt $PANEL_SEP $(tln "$_swc" '%s lap' '%s laps')"
    stopwatch_ok || [ "$_swr" -gt 0 ] || _swt=$(tl stopwatch)
    printf -- '-\t%s\tstopwatch-run\t%s||\n' "$_swt" "$(tl timers)"
}

