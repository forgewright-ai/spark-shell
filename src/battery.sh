# shellcheck extended-analysis=false
# --- the battery (#a6-low-battery): the machine's own level, read one way for all that follows; the low battery warning,
# once at 15 percent and once more at 5; and at the last level a clean shut down after a countdown that can be
# cancelled. A look runs from the bar's status line, the idle clock and the wake; no process of its own but the
# countdown's while it runs. Nothing is said or done while it charges, with no battery, or for a device's battery
# sets: BATTERY_END_COUNT BATTERY_END_FLOOR BATTERY_END_SPARE
# reads: BAR_PROC BAR_SYS CONFIG NOTIFY_S1 NOTIFY_STANDS_FOR OS PANEL_DOT REPO ROOT STATE_DIR
BATTERY_END_COUNT=60    # seconds between the card and the shut down (SPARK_SHELL_BATTERY_COUNT, tests: a whole number, 1 or more)
case ${SPARK_SHELL_BATTERY_COUNT:-} in ''|*[!0-9]*) ;; *) [ "$SPARK_SHELL_BATTERY_COUNT" -lt 1 ] || BATTERY_END_COUNT=$SPARK_SHELL_BATTERY_COUNT ;; esac   # 0 or junk: 60, never "now"
BATTERY_END_FLOOR=3     # percent: the last level, where no upower acts sooner
BATTERY_END_SPARE=30    # seconds: the countdown ends this long before upower's own time
bat_machine() {   # -> "PERCENT STATUS SECONDS": the machine's own batteries as one (two packs are one machine), energy summed
    # where they say it, else charge, else their capacity's mean; STATUS Charging when one charges, Discharging when one
    # discharges, else the first's; SECONDS to empty while discharging, where a rate is said. Nothing with no battery
    _bmn=0
    for _bmd in "$BAR_SYS"/class/power_supply/*; do
        [ -f "$_bmd/capacity" ] && bat_own "$_bmd" || continue
        _bmn=$((_bmn + 1))
        printf '%s %s %s %s %s %s %s %s\n' "$(cat "$_bmd/capacity" 2>/dev/null)" "$(cat "$_bmd/status" 2>/dev/null || echo Unknown)" \
            "$(cat "$_bmd/energy_now" 2>/dev/null || echo -)" "$(cat "$_bmd/energy_full" 2>/dev/null || echo -)" "$(cat "$_bmd/power_now" 2>/dev/null || echo -)" \
            "$(cat "$_bmd/charge_now" 2>/dev/null || echo -)" "$(cat "$_bmd/charge_full" 2>/dev/null || echo -)" "$(cat "$_bmd/current_now" 2>/dev/null || echo -)"
    done | awk '
        function n(v) { return v ~ /^[0-9]+$/ && length(v) <= 15 }
        n($1) {
            k++; cap += $1; if (st == "") st = $2
            if ($2 == "Charging") ch = 1; else if ($2 == "Discharging") dis = 1
            if (n($3)) { now += $3; if (n($4)) { full += $4; f++ } if (n($5)) rate += $5; e++ }
            else if (n($6)) { now += $6; if (n($7)) { full += $7; f++ } if (n($8)) rate += $8; e++ }
        }
        END {
            if (!k) exit
            p = (f == k && full > 0) ? int(now * 100 / full + 0.5) : int(cap / k + 0.5)
            if (ch) st = "Charging"; else if (dis) st = "Discharging"
            s = (st == "Discharging" && e == k && rate > 0) ? int(now * 3600 / rate) : ""
            print p, st, s
        }'
}
bat_left_said() { [ -n "${1:-}" ] || return 0; tl '%d:%02d left' $(($1 / 3600)) $(($1 % 3600 / 60)); }   # bat_left_said SECONDS -> "0:30 left"
# the warning: one notification at 15 percent with the time left, one critical one at 5 sent to take its place; a level
# warns again only after the battery charged 5 points above it. The level last warned at is a small file
bat_log() {   # bat_log WORDS PERCENT -- a line of the battery's own log, each step with its time and level: a run-down read afterwards
    mkdir_private "$STATE_DIR" && printf '%s %s, battery %s%%\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" "${2:-?}" >> "$STATE_DIR/battery.log" || :
}
bat_warn_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-battery.warned"; }
bat_warn() {   # bat_warn "PERCENT STATUS SECONDS", the machine's level as bat_machine says it
    [ "${BATTERY_WARNING:-yes}" != no ] && [ -n "$1" ] || return 0
    set -- $1   # PERCENT STATUS SECONDS
    _bwf=$(bat_warn_file); _bwl=$(cat "$_bwf" 2>/dev/null) || _bwl=''
    case $_bwl in 5) [ "$1" -lt 10 ] || { _bwl=15; echo 15 > "$_bwf"; } ;; 15) ;; *) _bwl='' ;; esac
    [ "$_bwl" != 15 ] || [ "$1" -lt 20 ] || { _bwl=''; rm -f "$_bwf"; }
    [ "$2" = Discharging ] || return 0
    if [ "$1" -le 5 ] && [ "$_bwl" != 5 ]; then
        echo 5 > "$_bwf"
        notify_send --critical x-spark-shell.battery "$(tl 'Battery at %s percent: plug in or save your work' "$1")" "$(bat_left_said "${3:-}")"
        bat_log "warned at 5 percent" "$1"
    elif [ "$1" -le 15 ] && [ -z "$_bwl" ]; then
        echo 15 > "$_bwf"
        notify_send --replaces x-spark-shell.battery "$(tl 'Battery at %s percent' "$1")" "$(bat_left_said "${3:-}")"
        bat_log "warned at 15 percent" "$1"
    fi
}
# the last level: upower, where it runs, acts by its own config (suspend at 2 percent by default, which woke the owner's
# tablet by itself and let it run flat); the countdown starts above whichever of its levels comes first, read from its
# files, never assumed
bat_upower() {   # -> "PERCENT SECONDS" where upower acts: its percentage, or "- SECONDS" on its time policy; nothing with no config of its
    _buc=$ROOT/etc/UPower
    [ -f "$_buc/UPower.conf" ] || [ -d "$_buc/UPower.conf.d" ] || return 0
    # shellcheck disable=SC2046   # the files in order, the drop-ins after the main one
    LC_ALL=C awk -F '=' '
        function whole(x) { return (x ~ /^[0-9]+(\.[0-9]+)?$/) ? int(x) + (x > int(x)) : -1 }   # upower writes 2.0: a part of a percent counts as the next one
        /^[[:space:]]*\[/ { up = ($0 ~ /^[[:space:]]*\[UPower\]/); next }
        up && $1 ~ /^(UsePercentageForPolicy|PercentageAction|TimeAction)$/ { gsub(/[[:space:]]/, "", $2); v[$1] = $2 }
        END {
            p = whole(v["PercentageAction"]); if (p < 0) p = 2
            t = whole(v["TimeAction"]); if (t < 0) t = 120
            if (tolower(v["UsePercentageForPolicy"]) == "false") print "-", t; else print p, "-"
        }' $(ls "$_buc/UPower.conf" "$_buc"/UPower.conf.d/*.conf 2>/dev/null)
}
bat_end_due() {   # bat_end_due PERCENT [SECONDS] -- at the last level: at BATTERY_END_FLOOR or less, above upower's percentage, or
    # on upower's time policy, near enough its time that the countdown ends before it
    _bep=$BATTERY_END_FLOOR; _bet=''
    _beu=$(bat_upower)
    case ${_beu%% *} in ''|-) ;; *) [ "${_beu%% *}" -lt "$_bep" ] || _bep=$((${_beu%% *} + 1)) ;; esac
    case ${_beu#* } in ''|-) ;; *) _bet=$((${_beu#* } + BATTERY_END_COUNT + BATTERY_END_SPARE)) ;; esac
    [ "$1" -le "$_bep" ] && return 0
    [ -n "$_bet" ] && [ -n "${2:-}" ] && [ "$2" -le "$_bet" ]
}
bat_end_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-battery.end"; }   # "cancelled PERCENT" while a cancel holds
bat_end_pid_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-battery.end.pid"; }   # "PID START" of the countdown
bat_start_of() { awk '{ sub(/^.*\) /, ""); print $20 }' "$BAR_PROC/$1/stat" 2>/dev/null; }   # bat_start_of PID -> its start time, in ticks since boot
bat_end_running() {   # a countdown runs: the pid its file names runs battery-end and started when the file says
    read -r _berp _bers 2>/dev/null < "$(bat_end_pid_file)" || return 1
    case $_berp in ''|*[!0-9]*) return 1 ;; esac
    [ -n "$_bers" ] && [ "$(bat_start_of "$_berp")" = "$_bers" ] || return 1
    tr '\000' ' ' 2>/dev/null < "$BAR_PROC/$_berp/cmdline" | grep -q ' power battery-end'
}
bat_end_watch() {   # bat_end_watch "PERCENT STATUS SECONDS" -- the countdown started at the last level
    [ "${BATTERY_SHUTDOWN:-yes}" != no ] && [ -n "$1" ] || return 0
    set -- $1
    _bes=$(cat "$(bat_end_file)" 2>/dev/null) || _bes=''
    case $_bes in cancelled\ *) _bec=${_bes#cancelled }; case $_bec in *[!0-9]*|'') _bec=0 ;; esac
        [ "$1" -lt $((_bec + 5)) ] || { rm -f "$(bat_end_file)"; _bes=''; } ;; esac   # charged 5 points above: armed again
    [ "$2" = Discharging ] && bat_end_due "$1" "${3:-}" || return 0
    case $_bes in cancelled\ *) return 0 ;; esac
    ! bat_end_running || return 0
    apart "$REPO/spark-shell" desktop power battery-end </dev/null >/dev/null 2>&1 &
}
bat_fresh() {   # the two switches as the config holds them now: a look runs in the bar's loop and the idle clock, which
    # read the config when they started, and the power page writes it from a process of its own. No program is run
    [ -r "$CONFIG" ] || return 0
    while IFS='=' read -r _bfk _bfv || [ -n "$_bfk" ]; do
        case $_bfk in BATTERY_WARNING|BATTERY_SHUTDOWN) ;; *) continue ;; esac
        _bfv=${_bfv%"$(printf '\r')"}; case $_bfv in \"*\") _bfv=${_bfv#\"}; _bfv=${_bfv%\"} ;; esac
        case $_bfk:$_bfv in BATTERY_WARNING:yes|BATTERY_WARNING:no) BATTERY_WARNING=$_bfv ;; BATTERY_SHUTDOWN:yes|BATTERY_SHUTDOWN:no) BATTERY_SHUTDOWN=$_bfv ;; esac
    done < "$CONFIG"
}
bat_look() {   # a look at the battery: the warning and the last level, from one read
    [ "$OS" != Darwin ] || return 0
    bat_fresh
    _blm=$(bat_machine)
    bat_warn "$_blm" || :
    bat_end_watch "$_blm" || :
}
# the countdown: one critical card with a cancel; the battery read each second; at its deadline, on the wall clock, one
# last read and the power module's own shut down. Each countdown takes its own deadline: one left by a countdown that
# died is never taken, and a sleep inside a countdown is met by the countdown itself, its clock past its deadline at
# the wake. Charging, a level above the last, or the cancel ends it; a cancel holds until 5 points of charge above it
bat_end_take() { locked "$(bat_end_pid_file).lock" battery 3 bat_end_claim 2>/dev/null; }   # the countdown is this one's; 1 when another runs, or one was cancelled
bat_end_claim() {   # under the lock: two started at the same moment read the pid file one after the other, never half written
    ! bat_end_running || return 1
    ! grep -q '^cancelled ' "$(bat_end_file)" 2>/dev/null || return 1   # the cancel came after the look that started this one
    printf '%s %s\n' "$$" "$(bat_start_of "$$")" > "$(bat_end_pid_file)"
}
bat_end_run() {
    bat_fresh; [ "${BATTERY_SHUTDOWN:-yes}" != no ] || return 0   # turned off since the look that started this one
    bat_end_take || return 0
    _bef=$(bat_end_file); _bek=$_bef.cancel; rm -f "$_bek"
    _bed=$(( $(date +%s) + BATTERY_END_COUNT ))
    _bem=$(bat_machine)
    bat_log "countdown started: shuts down in $BATTERY_END_COUNT s" "${_bem%% *}"
    if [ -n "${WAYLAND_DISPLAY:-}" ] && command -v notify-send >/dev/null 2>&1; then
        { _bea=$(notify-send -a spark-shell -u critical -h "string:$NOTIFY_STANDS_FOR:x-spark-shell.battery" -h "string:$NOTIFY_S1:1" -c x-spark-shell.battery \
              -A "cancel=$(tl 'cancel')" -- "$(tl 'Battery at %s percent: shutting down at %s' "${_bem%% *}" "$(date -d "@$_bed" +%H:%M:%S 2>/dev/null)")" \
              "$(tl 'Plug in to keep it on, or cancel.')" 2>/dev/null); [ "$_bea" != cancel ] || : > "$_bek"; } </dev/null >/dev/null 2>&1 &
    fi
    while :; do
        _bem=$(bat_machine)
        if [ -e "$_bek" ]; then echo "cancelled ${_bem%% *}" > "$_bef"; rm -f "$_bek" "$(bat_end_pid_file)"; bat_log "countdown cancelled" "${_bem%% *}"; return 0; fi
        # shellcheck disable=SC2086   # three words, split on purpose
        set -- $_bem
        bat_fresh
        if [ "${BATTERY_SHUTDOWN:-yes}" = no ]; then   # turned off on the power page while it counts
            rm -f "$(bat_end_pid_file)"; bat_log "countdown ended: turned off" "${1:-}"
            notify_send --replaces x-spark-shell.battery "$(tl 'The machine stays on')" "$(tl 'Battery at %s percent' "${1:-?}")"
            return 0
        fi
        if [ "${2:-}" != Discharging ] || ! bat_end_due "${1:-100}" "${3:-}"; then
            rm -f "$(bat_end_pid_file)"
            if [ "${2:-}" != Discharging ]; then bat_log "countdown ended: $(printf %s "${2:-no battery}" | tr "[:upper:]" "[:lower:]")" "${1:-}"; else bat_log "countdown ended: above the last level" "${1:-}"; fi
            notify_send --replaces x-spark-shell.battery "$(tl 'The machine stays on')" "$(tl 'Battery at %s percent' "${1:-?}")"
            return 0
        fi
        [ "$(date +%s)" -lt "$_bed" ] || break
        sleep 1
    done
    rm -f "$(bat_end_pid_file)"
    bat_log "shutting down" "${1:-}"
    _beo=$(power_now shutdown 2>&1) && return 0
    bat_log "could not shut down: $(printf '%s\n' "$_beo" | tail -1)" "${1:-}"
    echo "cancelled ${1:-0}" > "$_bef"   # it could not: no second try until it charged
    notify_send --s1 x-spark-shell.battery "$(tl 'The machine could not shut down')" "$(printf '%s\n' "$_beo" | tail -1)"
}
bat_switch() {   # bat_switch warning|shutdown on|off -> one line; the setting kept
    case $1:$2 in
        warning:on|warning:off) _bsv=yes; [ "$2" = on ] || _bsv=no; config_set BATTERY_WARNING "$_bsv" >/dev/null; BATTERY_WARNING=$_bsv
            bat_said warning "$2" ;;
        shutdown:on|shutdown:off) _bsv=yes; [ "$2" = on ] || _bsv=no; config_set BATTERY_SHUTDOWN "$_bsv" >/dev/null; BATTERY_SHUTDOWN=$_bsv
            [ "$_bsv" = yes ] || rm -f "$(bat_end_file)"
            bat_said shutdown "$2" ;;
        *) echo "$(tl 'it takes on or off')"; return 1 ;;
    esac
}
bat_said() {   # bat_said warning|shutdown on|off -> the setting said, as its row and its undo say it
    case $1:$2 in
        warning:on) tl 'low battery warning on' ;; warning:off) tl 'low battery warning off' ;;
        shutdown:on) tl 'shut down at low battery on' ;; shutdown:off) tl 'shut down at low battery off' ;;
    esac; echo
}
bat_state() { case $1 in warning) [ "${BATTERY_WARNING:-yes}" != no ] && echo on || echo off ;; shutdown) [ "${BATTERY_SHUTDOWN:-yes}" != no ] && echo on || echo off ;; esac; }   # bat_state warning|shutdown -> on|off
panel_rows_battery() {   # the power page's battery rows, where the machine has a battery: the warning and the shut down, each on or off
    [ "$OS" != Darwin ] && [ -n "$(bat_machine)" ] || return 0
    for _brk in warning shutdown; do
        _brs=$(bat_state "$_brk"); _brn=off; [ "$_brs" = on ] || _brn=on
        _brt=$(tl 'warn at %s%%' 15); [ "$_brk" = warning ] || _brt=$(tl 'shut down at %s%%' "$BATTERY_END_FLOOR")   # named with their charge (group four)
        if [ "$_brs" = on ]; then printf '%s\t%s\tbattery-%s off\tlow battery|%s\n' "$PANEL_DOT" "$_brt" "$_brk" "$(tl on)"
        else printf -- '-\t%s\tbattery-%s on\tlow battery|%s\n' "$_brt" "$_brk" "$(tl off)"; fi
    done
}
