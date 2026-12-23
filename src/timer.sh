# shellcheck extended-analysis=false
# --- timer (#a5-timer): the time domain beside reminders. Words: timer, length, time left; the stopwatch
# sets: STOPWATCH_FILE TIMER_DIR
# reads: PANEL_SEP STATE_DIR TAB TMP
TIMER_DIR=$STATE_DIR/timers
STOPWATCH_FILE=$STATE_DIR/stopwatch
# A timer is one small file in TIMER_DIR, never sourced: LENGTH (seconds), WORDS, and either END (the time of day it ends, so
# a clock change or a suspend never moves it) or LEFT (the seconds left while it is paused); RUNG once its end has rung.
# A stopped one waits in TIMER_DIR/.stopped for its undo. The bar's loop looks for an end each second (timer_tick).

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
timer_value() { sed -n "s/^$2=//p" "$1" 2>/dev/null | head -1; }   # timer_value FILE KEY -> its value; a file is read, never run
timer_ok() {   # timer_ok FILE -> 0 when it reads: a length, and an end or a time left, each a number
    [ -f "$1" ] && [ ! -L "$1" ] || return 1
    _tvl=$(timer_value "$1" LENGTH); _tve=$(timer_value "$1" END); _tvf=$(timer_value "$1" LEFT)
    case $_tvl in ''|*[!0-9]*) return 1 ;; esac
    case $_tve$_tvf in ''|*[!0-9]*) return 1 ;; esac
    [ -z "$_tve" ] || [ -z "$_tvf" ]
}
timer_any() { for _tay in "$TIMER_DIR"/t-*; do [ -e "$_tay" ] && return 0; done; return 1; }   # no fork: the bar asks each second
timer_files() {   # -> each timer's file that reads, the soonest end first; one that does not read is named once on stderr, never acted on
    timer_any || return 0
    for _tf in "$TIMER_DIR"/t-*; do
        timer_ok "$_tf" || { echo "$(tl 'a timer file does not read, and is left alone: %s' "${_tf##*/}")" >&2; continue; }
        _tfe=$(timer_value "$_tf" END); [ -n "$_tfe" ] || _tfe=$(( $(date +%s) + $(timer_value "$_tf" LEFT) ))
        printf '%s\t%s\n' "$_tfe" "$_tf"
    done | sort -n | cut -f2
}
timer_left() {   # timer_left FILE -> the seconds left now: 0 at or after its end
    [ -z "$(timer_value "$1" RUNG)" ] || { printf 0; return; }  # a clock change cannot reactivate history
    _tle=$(timer_value "$1" END)
    if [ -n "$_tle" ]; then _tll=$((_tle - $(date +%s))); [ "$_tll" -gt 0 ] || _tll=0; printf '%s' "$_tll"
    else timer_value "$1" LEFT; fi
}
timer_words_left() {   # timer_words_left SECONDS -> minutes until the last minute, then seconds: 12 min, 45 s
    if [ "$1" -gt 60 ]; then echo "$(tl '%s min' $(( ($1 + 59) / 60 )))"; else echo "$(tl '%s s' "$1")"; fi
}
timer_write() {   # timer_write FILE KEY=VALUE... -- the whole file in one step, private
    mkdir_private "${1%/*}" || return 1
    _twn=$(mktemp "${1%/*}/.new.XXXXXX") || return 1
    _twf=$1; shift; printf '%s\n' "$@" > "$_twn" && mv -f "$_twn" "$_twf" || { rm -f "$_twn"; return 1; }
}
timer_put() { timer_write "$1" "LENGTH=$2" "$3" "WORDS=$(timer_value "$1" WORDS)"; }   # timer_put FILE LENGTH END=TIME|LEFT=SECONDS -- its words kept, not rung
timer_id_ok() { case $1 in t-[0-9]*) ;; *) return 1 ;; esac; case $1 in *[!a-z0-9-]*) return 1 ;; esac; }
timer_file() {   # timer_file ID -- _tf its file, when it is one of ours and reads; else says so, false
    _tf=$TIMER_DIR/$1
    timer_id_ok "$1" && timer_ok "$_tf" || { echo "$(tl 'no timer is called %s now' "$1")"; return 1; }
}
timer_room() {   # false, saying so, while five timers run
    _trc=$(timer_files 2>/dev/null | while IFS= read -r _trf; do
        [ "$(timer_left "$_trf")" -le 0 ] || echo active
    done | wc -l)
    [ "$_trc" -lt 5 ] || { echo "$(tl 'five timers run already, the most there can be')"; return 1; }
}
timer_start() {   # timer_start LENGTH WORDS... -> the new timer's id; refused with the reason: not a length, over 24 hours, a sixth
    _tsl=$(timer_length "$1") || { echo "$(tl 'a length is like 10m, 1h30m or 90s, 24 hours at most')"; return 1; }
    shift; _tsw=$(printf '%s' "$*" | tr -d '\000-\037\177' | sed 's/^ *//' | cut_chars 60)
    timer_room || return 1
    _tsn=$(date +%s); _tsi=0
    while [ -e "$TIMER_DIR/t-$_tsn-$$-$_tsi" ]; do _tsi=$((_tsi + 1)); done   # one provider starts two in a second: each its own file
    _tsf=$TIMER_DIR/t-$_tsn-$$-$_tsi
    timer_write "$_tsf" "LENGTH=$_tsl" "END=$((_tsn + _tsl))" "WORDS=$_tsw" || { echo "$(tl 'the timer could not be kept')"; return 1; }
    printf '%s\n' "${_tsf##*/}"
}
timer_pause() {   # timer_pause ID -- a running timer paused, a paused one going on; an ended one stays as it is
    timer_file "$1" || return 1
    _tpl=$(timer_value "$_tf" LENGTH); _tpe=$(timer_value "$_tf" END)
    if [ -z "$_tpe" ]; then
        _tpn=$(timer_value "$_tf" LEFT)
        timer_put "$_tf" "$_tpl" "END=$(( $(date +%s) + _tpn ))" && echo "$(tl 'going on, %s left' "$(timer_words_left "$_tpn")")"
        return
    fi
    _tpn=$(timer_left "$_tf"); [ "$_tpn" -gt 0 ] || { echo "$(tl 'the timer has ended')"; return 1; }
    timer_put "$_tf" "$_tpl" "LEFT=$_tpn" && echo "$(tl 'paused, %s left' "$(timer_words_left "$_tpn")")"
}
timer_add() {   # timer_add ID MINUTES -- one minute or five more; a paused timer keeps them too, an ended one runs again for them
    case $2 in 1|5) ;; *) echo "$(tl 'a timer takes one minute or five more')"; return 1 ;; esac
    timer_file "$1" || return 1
    _tarem=$(timer_left "$_tf")
    [ "$_tarem" -gt 0 ] || timer_room || return 1
    _tal=$(( $(timer_value "$_tf" LENGTH) + $2 * 60 )); _tae=$(timer_value "$_tf" END)
    if [ -z "$_tae" ]; then
        _tan=$(( $(timer_value "$_tf" LEFT) + $2 * 60 ))
        timer_put "$_tf" "$_tal" "LEFT=$_tan" && echo "$(tl 'paused, %s left' "$(timer_words_left "$_tan")")"
        return
    fi
    _tan=$(date +%s)
    # A rung timer is over even if the clock moved back before its deadline.
    if [ "$_tarem" -eq 0 ] || [ "$_tae" -le "$_tan" ]; then _tae=$_tan; fi
    _tae=$((_tae + $2 * 60))
    timer_put "$_tf" "$_tal" "END=$_tae" && echo "$(tl '%s left' "$(timer_words_left $((_tae - _tan)))")"
}
timer_stop() {   # timer_stop ID -- an ended timer done; another stopped, kept aside a day for its undo
    timer_file "$1" || return 1
    if [ -n "$(timer_value "$_tf" RUNG)" ]; then rm -f "$_tf" && echo "$(tl 'done')"; return; fi
    mkdir_private "$TIMER_DIR/.stopped" && mv -f "$_tf" "$TIMER_DIR/.stopped/$1" || { echo "$(tl 'the timer could not be stopped')"; return 1; }
    find "$TIMER_DIR/.stopped" -type f -mmin +1440 -exec rm -f {} + 2>/dev/null || :
    echo "$(tl 'the timer is stopped')"
}
timer_restore() {   # timer_restore ID -- a stopped timer back as it was, while its end has not passed: the stop's undo
    _tbf=$TIMER_DIR/.stopped/$1
    timer_id_ok "$1" && timer_ok "$_tbf" || { echo "$(tl 'that timer cannot come back')"; return 1; }
    _tbe=$(timer_value "$_tbf" END)
    [ -z "$_tbe" ] || [ "$_tbe" -gt "$(date +%s)" ] || { echo "$(tl 'that timer has ended, so it does not come back')"; return 1; }
    timer_room || return 1
    mv -f "$_tbf" "$TIMER_DIR/$1" && echo "$(tl 'the timer is back')"
}
timer_again() {   # timer_again ID -- an ended timer started again, the same length
    timer_file "$1" || return 1
    [ "$(timer_left "$_tf")" -gt 0 ] || timer_room || return 1
    _tgl=$(timer_value "$_tf" LENGTH)
    timer_put "$_tf" "$_tgl" "END=$(( $(date +%s) + _tgl ))" && echo "$(tl 'again, %s' "$(timer_words_left "$_tgl")")"
}
timer_ring() {   # -> the id of each timer whose end has come, rung once: the reminder's chime and a notification with its words,
    # and how late when its end passed a while ago (the machine off, no bar, a suspend). The bar and bar due both ask: one at a time.
    # timer_ring wait: the ringer's, which waits up to a second for the lock. It woke at the end itself, and the bar's tick holds the
    # lock while it reads the timers each second: a ringer that gave up left the end to the next tick, a second late (#346)
    timer_any || return 0
    _trk=0; until lock_take_fresh "$TIMER_DIR/.ring"; do
        [ "${1:-}" = wait ] && [ "$_trk" -lt 10 ] || return 0
        sleep 0.1; _trk=$((_trk + 1))
    done
    _trn=$(date +%s)
    timer_files 2>/dev/null | while IFS= read -r _trf; do
        _tre=$(timer_value "$_trf" END); [ -n "$_tre" ] && [ "$_tre" -le "$_trn" ] && [ -z "$(timer_value "$_trf" RUNG)" ] || continue
        _trw=$(timer_value "$_trf" WORDS); [ -n "$_trw" ] || _trw=$(tl 'the timer')
        _trl=$((_trn - _tre)); _trs=$(tl 'the time is up')
        [ "$_trl" -le 60 ] || _trl=$((_trl - _trl % 60))   # whole minutes ago, rounded down
        [ "$_trl" -le 2 ] || _trs=$(tl 'it ended %s ago' "$(timer_words_left "$_trl")")
        printf 'RUNG=%s\n' "$_trn" >> "$_trf"
        [ -n "${SPARK_SHELL_NO_CHIME:-}" ] || rem_chime
        notify_send x-spark-shell.timer "$_trw" "$_trs" clock 'open the calendar'
        printf '%s\n' "${_trf##*/}"
    done
    lock_drop "$TIMER_DIR/.ring"
}
timer_next() {   # -> SECONDS<tab>WORDS of the running timer to end next, for the bar; nothing while none runs
    timer_files 2>/dev/null | while IFS= read -r _tnf; do
        _tne=$(timer_value "$_tnf" END); [ -n "$_tne" ] || continue
        _tnl=$((_tne - $(date +%s))); [ "$_tnl" -gt 0 ] || continue
        printf '%s\t%s\n' "$_tnl" "$(timer_value "$_tnf" WORDS)"; break
    done
}
timer_ends() {   # -> {"ID": END} of each running timer: the calendar counts its time left down to END each second
    timer_files 2>/dev/null | while IFS= read -r _tef; do
        _tee=$(timer_value "$_tef" END); [ -z "$_tee" ] || [ "$_tee" -le "$(date +%s)" ] || [ -n "$(timer_value "$_tef" RUNG)" ] || printf '%s\t%s\n' "${_tef##*/}" "$_tee"
    done | jq -Rn '[inputs | split("\t") | {key: .[0], value: (.[1] | tonumber)}] | from_entries'
}
timer_wait_end() {   # timer_wait_end END -- until END, so it rings at its own moment; then a fifth of a second at a time, 15
    # turns at most, and a clock set back stops it: the bar's loop never waits for the size of a jump
    # one sleep to the end's own fraction of a second where date says nanoseconds (GNU): the steps below woke up to 0.2 s
    # after it, and a loaded machine was 0.54 s late (red, #348). Three seconds at most, as the steps; a sleep that ends
    # early, or a clock set back, leaves the steps to finish
    _twn=$(date +%s.%N 2>/dev/null) || _twn=''
    case $_twn in *[!0-9.]*|''|*.*.*) ;; *.*)
        _tws=$(LC_ALL=C awk -v e="$1" -v n="$_twn" 'BEGIN { d = e - n; if (d > 0 && d <= 3) printf "%.3f", d }')
        [ -z "$_tws" ] || sleep "$_tws" ;;
    esac
    _twe0=$(date +%s); _twet=0
    while _twed=$(date +%s); [ "$_twed" -lt "$1" ] && [ "$_twed" -ge "$_twe0" ] && [ "$_twet" -lt 15 ]; do sleep 0.2; _twet=$((_twet + 1)); done
}
timer_ringer() {   # timer_ringer -- one process that sleeps to the next end, rings it and asks the bar for its line:
    # the loop's own turns (a line drawn, a disk looked at) can take more than a second, and an end rung at the next look was a
    # second late (#346). One for each end, known by the timer's own END: two ticks either side of a second once worked out two
    # ends and started two ringers (red, #348)
    _trn=$(date +%s)
    _trr=$(timer_files 2>/dev/null | while IFS= read -r _trf; do
        _tre=$(timer_value "$_trf" END); [ -n "$_tre" ] && [ "$_tre" -gt "$_trn" ] || continue
        echo "$_tre"; break
    done)
    [ -n "$_trr" ] || return 0
    _trp=''; _tro=''; read -r _trp _tro 2>/dev/null < "$TMP/timer.ringer" || :
    [ "$_tro" != "$_trr" ] || ! kill -0 "$_trp" 2>/dev/null || return 0
    _trs=$((_trr - _trn))
    ( [ "$_trs" -le 2 ] || sleep $((_trs - 2)); timer_wait_end "$_trr"; [ -z "$(timer_ring wait)" ] || bar_redraw ) </dev/null >/dev/null 2>&1 &
    printf '%s %s\n' "$!" "$_trr" > "$TMP/timer.ringer"
}
timer_tick() {   # each second of the bar's loop: each end come rung. 0: an end rung, the line is drawn again; 2: the last minute
    # of one under way, whose seconds the line shows, _ttn its SECONDS<tab>WORDS; 1: nothing to say. An end five seconds off
    # gets its ringer, which wakes at the end itself
    timer_any || return 1
    _ttn=$(timer_next); _ttl=${_ttn%%"$TAB"*}
    [ -z "$_ttn" ] || [ "$_ttl" -gt 5 ] || timer_ringer
    [ -z "$(timer_ring)" ] || return 0
    [ -n "$_ttn" ] && [ "$_ttl" -le 61 ] || return 1
    return 2
}
timer_can_ring() {   # 0 when something here looks for an end: our bar each second
    sparkbar_draws 2>/dev/null || bar_loop_pid >/dev/null 2>&1
}

# the stopwatch: one file, its start while it runs, what it ran before, and its laps; it runs with the dialog shut
stopwatch_value() { timer_value "$STOPWATCH_FILE" "$1"; }
stopwatch_ok() {   # 0 when its file reads, or there is none: START, BEFORE and each LAP a number
    [ -e "$STOPWATCH_FILE" ] || [ -L "$STOPWATCH_FILE" ] || return 0
    [ -f "$STOPWATCH_FILE" ] && [ ! -L "$STOPWATCH_FILE" ] && ! grep -qv '^\(START\|BEFORE\|LAP\)=[0-9][0-9]*$' "$STOPWATCH_FILE"
}
stopwatch_bad() { echo "$(tl 'the stopwatch file does not read, and is left alone: %s' "${STOPWATCH_FILE##*/}")"; }
stopwatch_time() {   # -> the seconds it has run: before its last stop, plus since its start while it runs. A clock set back past its
    # start: 0, and false
    _sws=$(stopwatch_value START); _swb=$(stopwatch_value BEFORE); _swr=0
    [ -z "$_sws" ] || _swr=$(( $(date +%s) - _sws ))
    [ "$_swr" -ge 0 ] || { printf 0; return 1; }
    printf '%s' $(( ${_swb:-0} + _swr ))
}
stopwatch_since() {   # -> the second it would have read zero while it runs, else null: the calendar counts it up each second (#406)
    _swz=$(stopwatch_value START)
    if [ -n "$_swz" ] && stopwatch_ok && _swr=$(stopwatch_time); then printf '%s' $(( $(date +%s) - _swr )); else printf null; fi
}
stopwatch_laps() { sed -n 's/^LAP=//p' "$STOPWATCH_FILE" 2>/dev/null; }   # -> each lap's time run, the first first
stopwatch_toggle() {   # started from where it stood, or stopped where it is; its laps kept
    stopwatch_ok || { stopwatch_bad; return 1; }
    _swn=$(stopwatch_time) || _swn=0
    # shellcheck disable=SC2046   # each lap a word: LAP=SECONDS
    if [ -n "$(stopwatch_value START)" ]; then
        timer_write "$STOPWATCH_FILE" "BEFORE=$_swn" $(stopwatch_laps | sed 's/^/LAP=/') && echo "$(tl 'the stopwatch stopped at %s' "$(timer_clock "$_swn")")"
    else
        timer_write "$STOPWATCH_FILE" "START=$(date +%s)" "BEFORE=$_swn" $(stopwatch_laps | sed 's/^/LAP=/') && echo "$(tl 'the stopwatch runs')"
    fi
}
stopwatch_lap() {   # a lap marked at the time run; 99 at most, said at the last
    stopwatch_ok || { stopwatch_bad; return 1; }
    [ -n "$(stopwatch_value START)" ] || { echo "$(tl 'the stopwatch is not running')"; return 1; }
    _swc=$(stopwatch_laps | grep -c . || :)
    [ "$_swc" -lt 99 ] || { echo "$(tl 'the stopwatch keeps 99 laps at most')"; return 1; }
    _swn=$(stopwatch_time) || _swn=0
    printf 'LAP=%s\n' "$_swn" >> "$STOPWATCH_FILE" || return 1
    _swl=$(tl 'lap %s at %s' $((_swc + 1)) "$(timer_clock "$_swn")")
    [ "$_swc" -lt 98 ] || _swl="$_swl $PANEL_SEP $(tl 'the stopwatch keeps 99 laps at most')"
    echo "$_swl"
}
stopwatch_clear() { rm -f "$STOPWATCH_FILE" && echo "$(tl 'the stopwatch is cleared')"; }
timer_clock() {   # timer_clock SECONDS -> 1:05:09, or 05:09 under an hour
    if [ "$1" -ge 3600 ]; then printf '%d:%02d:%02d' $(($1 / 3600)) $(($1 % 3600 / 60)) $(($1 % 60)); else printf '%02d:%02d' $(($1 / 60)) $(($1 % 60)); fi
}
timer_act() {   # timer_act ACTION ARG -> one line; 1 when refused: the calendar's timers and stopwatch, as the clock section's steps
    case $1 in
        timer-start) _tas=${2%% *}; _tas=$(timer_start "$_tas" "${2#"$_tas"}") || { printf '%s\n' "$_tas"; return 1; }
            timer_started "$_tas" ;;
        timer-pause) timer_pause "$2" ;;
        timer-stop) timer_stop "$2" ;;
        timer-restore) timer_restore "$2" ;;
        timer-add) timer_add "${2%% *}" "${2##*minutes=}" ;;
        timer-again) timer_again "$2" ;;
        stopwatch-run) stopwatch_toggle ;;
        stopwatch-lap) stopwatch_lap ;;
        stopwatch-clear) stopwatch_clear ;;
        *) echo "$(tl '%s is not something the calendar does' "$1")"; return 1 ;;
    esac || return 1
    bar_redraw   # the bar says it now, not at its next line
}
timer_started() {   # timer_started ID -> the start's receipt: its length, and a word when nothing here can ring it
    _tdl=$(tl 'a timer of %s' "$(timer_words_left "$(timer_value "$TIMER_DIR/$1" LENGTH)")")
    if timer_can_ring; then echo "$_tdl"; else echo "$_tdl $(tl '%s no bar of ours runs, so it cannot ring; the calendar shows the time left' "$PANEL_SEP")"; fi
}
timer_rows() {   # the calendar's timers, under their heading: a new one, each with its time left and its words (paused, ended), a
    # file that does not read named; the stopwatch, its laps. Each row's key starts timer-: the calendar takes these rows
    _trh=$(tl timers)
    printf -- '-\t%s\ttimer-start\t%s||||timer-new\n' "$(tl 'new timer')" "$_trh"
    timer_files 2> "$TMP/timer.bad" | while IFS= read -r _trf; do
        _tri=${_trf##*/}; _trw=$(timer_value "$_trf" WORDS); [ -n "$_trw" ] || _trw=$(tl timer)
        if [ "$(timer_left "$_trf")" -eq 0 ]; then _tra="timer-again $_tri"; _trs=$(tl ended)
        else _tra="timer-pause $_tri"; _trs=$(tl '%s left' "$(timer_words_left "$(timer_left "$_trf")")")
            [ -z "$(timer_value "$_trf" LEFT)" ] || _trs=$(tl 'paused, %s left' "$(timer_words_left "$(timer_left "$_trf")")"); fi
        printf -- '-\t%s\t%s\t%s|%s|||timer-%s\n' "$_trw" "$_tra" "$_trh" "$_trs" "$_tri"   # the time left a column: the calendar counts it down
    done
    _trn=0; while IFS= read -r _trb; do _trn=$((_trn + 1)); printf -- '-\t%s\tshow\t%s||||timer-bad-%s\n' "$_trb" "$_trh" "$_trn"; done < "$TMP/timer.bad"
    stopwatch_ok || { printf -- '-\t%s\tshow\t%s||||timer-stopwatch\n' "$(stopwatch_bad)" "$_trh"; return 0; }
    if ! _swr=$(stopwatch_time); then _swt="$(tl stopwatch) 00:00 $PANEL_SEP $(tl 'the clock changed')"
    elif [ -e "$STOPWATCH_FILE" ]; then _swt="$(tl stopwatch) $(timer_clock "$_swr")"
    else _swt=$(tl stopwatch); fi
    printf -- '-\t%s\tstopwatch-run\t%s||||timer-stopwatch\n' "$_swt" "$_trh"
    _swc=0; for _swl in $(stopwatch_laps); do _swc=$((_swc + 1)); printf -- '-\t%s\tshow\t%s||||timer-lap-%s\n' "$(tl 'lap %s at %s' "$_swc" "$(timer_clock "$_swl")")" "$_trh" "$_swc"; done
}
