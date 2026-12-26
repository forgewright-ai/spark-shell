# shellcheck extended-analysis=false
# --- the memory guard: when available memory falls under the floor, one of your programs is stopped, never the
# desktop's, and a notification says so. The guard (spark-guard, component/guard, pinned like the pad) is the loop
# alone; this module starts and stops it with the desktop, turns its lines into notifications, and holds its
# setting, its check row and its rows of on and off
# sets: MEMORY_BIN MEMORY_FLOOR_PERCENT MEMORY_KEEP MEMORY_NOTICE_WINDOW
# reads: BAR_PROC CONFIG DIALOG_URL MODE OS REPO STATE_DIR SYSTEM_KEEP TMP
MEMORY_BIN=${XDG_DATA_HOME:-$HOME/.local/share}/spark-shell/spark-guard
MEMORY_FLOOR_PERCENT=5     # the guard acts under this share of all memory (FLOOR_PARTS in component/guard/src/memory.rs)
MEMORY_NOTICE_WINDOW=10    # seconds: stops this close to the first are one notification
memory_scripts() { printf ' --script spark-shell=%s --script spark-notices=%s --script spark-hold=%s' "$REPO/spark-shell" "$REPO/lib/notifications.py" "$REPO/lib/screen_hold.py"; }   # of the keep list, the scripts, each NAME=FILE: kept only where an interpreter runs that file; the rest must run a file of a kept name
memory_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-guard.pid"; }   # the running guard's pid
memory_release_tag() {   # -> clone_tag when it pins a guard and its sources match; false otherwise
    _mgr=$(clone_tag) || return 1
    git -C "$REPO" cat-file -e "$_mgr:component/guard/guard.env" 2>/dev/null || return 1
    git -C "$REPO" diff --quiet "$_mgr" -- component/guard component/Cargo.toml component/Cargo.lock 2>/dev/null || return 1
    printf '%s\n' "$_mgr"
}
memory_want_sha() {   # -> the sha256 the release tag's tree pins for this machine, or nothing
    _mgk=GUARD_SHA256_$(wallpaper_target | tr 'a-z-' 'A-Z_'); _mgr=$(memory_release_tag) || return 0
    git -C "$REPO" show "$_mgr:component/guard/guard.env" 2>/dev/null | sed -n "s/^$_mgk=\([0-9a-f]\{64\}\)$/\1/p"
}
memory_pinned() { wallpaper_target >/dev/null && [ "$DIALOG_URL" != none ] && [ -n "$(memory_want_sha)" ]; }   # this clone's release has a guard for this machine
memory_ok() { [ -x "$MEMORY_BIN" ] && _mgw=$(memory_want_sha) && [ -n "$_mgw" ] && [ "$(sha256_of "$MEMORY_BIN")" = "$_mgw" ]; }   # the binary in place is the one the tree pins
memory_cmd() { if [ -n "${SPARK_SHELL_GUARD:-}" ]; then [ -x "$SPARK_SHELL_GUARD" ] && printf '%s' "$SPARK_SHELL_GUARD"; elif memory_ok; then printf '%s' "$MEMORY_BIN"; else return 1; fi; }   # -> SPARK_SHELL_GUARD (another build, as it is), else the pinned guard; false when none
memory_install() {   # the guard's row of on desktop: in place as pinned, or fetched for the signed tag and checked
    [ "$MEMORY_GUARD" = yes ] || { skip guard "MEMORY_GUARD=no"; return 0; }
    _mgt=$(wallpaper_target) || { skip guard "no spark-guard built for $(uname -m) yet: nothing stops a program when memory runs out"; return 0; }
    _mgr=$(memory_release_tag) || { row todo guard "this clone is past its release: spark-guard comes with the next tag"; return 0; }
    _mgw=$(memory_want_sha); [ -n "$_mgw" ] || { skip guard "$_mgr pins no spark-guard"; return 0; }
    if memory_ok; then ok guard "$MEMORY_BIN, the sha256 $_mgr pins"; return 0; fi
    [ "$DIALOG_URL" != none ] || { skip guard "no release to fetch it from (SPARK_SHELL_DIALOG_URL=none)"; return 0; }
    tag_signed "$_mgr" || { row todo guard "$_mgr is not signed by a key in allowed-signers: spark-guard not installed"; return 0; }
    command -v curl >/dev/null 2>&1 || { row todo guard "curl is not installed: spark-guard cannot be fetched (spark-shell on installs it)"; return 0; }
    need guard "fetch spark-guard for $_mgr and check its sha256: when memory runs out it stops one of your programs, never the desktop ($(memory_floor_said))" || return 0
    _mgf=$TMP/spark-guard
    fetching guard "spark-guard for $_mgr"
    fetch_to "$DIALOG_URL/$_mgr/spark-guard-$_mgt" "$_mgf" || { row todo guard "could not fetch spark-guard for $_mgr -- spark-shell on desktop again"; return 0; }
    [ "$(sha256_of "$_mgf")" = "$_mgw" ] || { rm -f "$_mgf"; row todo guard "the spark-guard fetched for $_mgr is not the one the tree pins: not installed"; return 0; }
    mkdir -p "$(dirname "$MEMORY_BIN")" && cp "$_mgf" "$MEMORY_BIN.new" && chmod 755 "$MEMORY_BIN.new" && mv "$MEMORY_BIN.new" "$MEMORY_BIN" \
        || { rm -f "$MEMORY_BIN.new"; row todo guard "could not write $MEMORY_BIN -- spark-shell on again"; acting=0; return 0; }
    row ok guard "spark-guard installed for $_mgr ($MEMORY_BIN), sha256 checked"
    ! memory_pid >/dev/null || memory_stop   # a guard running the build before ends: memory_session starts this one
}
memory_session() {   # on desktop's last guard row: layout_start starts the guard at login alone, so a session that began before, as an update's, has none until this starts it, through sway
    memory_can && wm_up || return 0
    ! memory_pid >/dev/null || return 0
    need guard "start the memory guard for this session: $(memory_floor_said)" || return 0
    memory_start_in_session || { row todo guard "sway did not start the memory guard -- it starts at the next login"; return 0; }
    ok guard "the memory guard runs for this session now"
}
memory_keep() { printf '%s\n' "$SYSTEM_KEEP"; }   # -> the keep list, the names the guard never stops: the one list System's end refuses by
memory_here() { grep -q '^MemAvailable:' "$BAR_PROC/meminfo" 2>/dev/null; }   # the kernel says how much memory is available
memory_can() { [ "$OS" != Darwin ] && [ "$MEMORY_GUARD" = yes ] && memory_here && memory_cmd >/dev/null; }   # the guard is on and can run here
memory_why() {   # -> why the guard cannot run here though it is on; nothing when it can
    if ! memory_here; then echo "$(tl 'this kernel does not say how much memory is available')"
    elif ! memory_cmd >/dev/null; then echo "$(tl 'spark-guard is not installed (spark-shell on desktop)')"; fi
}
memory_state() { if [ "$MEMORY_GUARD" = yes ]; then echo on; else echo off; fi; }   # -> on|off, the setting
memory_floor_said() {   # -> the floor in words: "acts under 5%, 0.8 GB"; nothing where the kernel does not say the total
    _mfk=$(awk '$1 == "MemTotal:" { print $2; exit }' "$BAR_PROC/meminfo" 2>/dev/null) || _mfk=''
    [ -n "$_mfk" ] || return 0
    _mfg=$(LC_ALL=C awk -v k="$_mfk" -v p="$MEMORY_FLOOR_PERCENT" 'BEGIN { printf "%.1f", k * p / 100 / 1048576 }')
    tl 'acts under %s%%, %s GB' "$MEMORY_FLOOR_PERCENT" "$(lang_num "$_mfg")"; echo
}
memory_pid() {   # -> the running guard's pid, from its pid file; false when none runs, or the pid is another program now
    _mpp=''; read -r _mpp 2>/dev/null < "$(memory_file)" || [ -n "$_mpp" ] || return 1
    case $_mpp in ''|*[!0-9]*) return 1 ;; esac
    kill -0 "$_mpp" 2>/dev/null || return 1
    [ ! -r "/proc/$_mpp/comm" ] || [ "$(cat "/proc/$_mpp/comm" 2>/dev/null)" = spark-guard ] || return 1
    printf '%s\n' "$_mpp"
}
# the keeper: the guard again when it ends by itself (a crash, a signal of another's). A stop on purpose takes the pid
# file away first (memory_stop), and the keeper ends there; an end the guard chose (0) and wrong arguments (2) are no
# crash either, as the bar's keeper has it. A guard that ends five times within a minute of its start is given up at
# the fifth end, with no start after it: the keeper's last line says so, and memory_notices makes it a notification
MEMORY_KEEP='n=0; while :; do t=$(date +%s); "$@" & p=$!; echo "$p" > "$0"; wait "$p"; rc=$?; case $rc in 0|2) break ;; esac; [ "$(cat "$0" 2>/dev/null)" = "$p" ] || break; [ $(( $(date +%s) - t )) -lt 60 ] || n=0; n=$((n + 1)); [ "$n" -lt 5 ] || { rm -f "$0"; echo gone; break; }; echo "spark-guard ended ($rc): started again" >&2; sleep 1; [ -e "$0" ] || break; done'
memory_run() {   # the guard under its keeper until it is stopped, its pid in the pid file, each of its lines a notification
    _mrc=$(memory_cmd) || return 1
    # shellcheck disable=SC2046   # the keep list, a name a word
    sh -c "$MEMORY_KEEP" "$(memory_file)" "$_mrc" $(memory_scripts) $(memory_keep) | memory_notices
}
memory_start() {   # memory_start LOG -- layout_start's: the guard for the desktop about to start, where it is on and can run
    memory_can || return 0
    ! memory_pid >/dev/null || return 0
    memory_run >/dev/null 2>"$1" </dev/null 8>&- 9>&- &
}
memory_start_in_session() { wm_exec "$REPO/spark-shell desktop memory start" >/dev/null 2>&1; }   # the guard for a session that runs, started through sway as the bar is; false where sway does not answer
memory_stop() {   # the guard ended, two seconds at most, and its keeper with it: the pid file goes first, which the keeper reads as a stop on purpose
    _msp=$(memory_pid) || _msp=''
    rm -f "$(memory_file)"
    [ -n "$_msp" ] || return 0
    kill "$_msp" 2>/dev/null || :
    _msn=0; while [ "$_msn" -lt 20 ] && kill -0 "$_msp" 2>/dev/null; do sleep 0.1; _msn=$((_msn + 1)); done
}
memory_logged() {   # memory_logged WHAT -- one line on stderr, the guard's log (layout_start's guard.log): the time, what happened, the memory available then
    _mla=$(awk '$1 == "MemAvailable:" { printf "%d MB", $2 / 1024; exit }' "$BAR_PROC/meminfo" 2>/dev/null) || _mla=''
    printf '%s %s, %s available\n' "$(date '+%F %T')" "$1" "${_mla:-?}" >&2
}
memory_notices() {   # stdin, the guard's lines -> a line each in the guard's log, and a notification; stops within MEMORY_NOTICE_WINDOW seconds of the first are counted into one
    _mnc=0; _mnf=''; _mnt=0
    while read -r _mnk _mnn; do
        case $_mnk in
            stopped) memory_logged "stopped $(memory_name "$_mnn")" ;;
            nothing) memory_logged "nothing of yours left to stop" ;;
            gone) memory_logged "the guard ended five times and was not started again" ;;
        esac
        case $_mnk in
            stopped) _mnw=$(date +%s)
                if [ "$_mnc" -gt 0 ] && [ $((_mnw - _mnt)) -lt "$MEMORY_NOTICE_WINDOW" ]; then _mnc=$((_mnc + 1))
                else _mnc=1; _mnf=$(memory_name "$_mnn"); _mnt=$_mnw; fi
                memory_tell "$_mnc" "$_mnf" ;;
            nothing) memory_tell 0 '' ;;
            gone) memory_tell gone '' ;;   # the keeper's: the guard could not be kept running
        esac
    done
}
memory_name() { printf '%s' "$1" | LC_ALL=C tr -c 'A-Za-z0-9 ._+:@-' '?'; }   # memory_name NAME -> a program's name as a notification says it: a program names itself, so only plain characters pass
memory_tell() {   # memory_tell COUNT NAME -- the notification, sent from inside the session; the guard layout_start runs is outside it, so sway runs the notice there
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then memory_notice "$1" "$2"; return 0; fi
    _mtp=$(wm_pid) && [ -n "$_mtp" ] || return 0
    wm_exec_at "$(wm_socket_of "$_mtp")" "$REPO/spark-shell desktop memory notice $1 $(sh_q "$2")" >/dev/null 2>&1 || :
}
memory_notice() {   # memory_notice COUNT NAME | gone -- COUNT programs were stopped, NAME the first; 0: nothing of yours is left to stop; gone: the guard itself could not be kept running. It stays until dismissed, and a click on it opens System
    _mnk=--critical
    case $1 in
        gone) _mns=$(tl 'The memory guard stopped'); _mnb=$(tl 'It ended five times and was not started again. Nothing stops a program when memory runs out: spark-shell check says more.') ;;
        0) _mns=$(tl 'Memory is running out'); _mnb=$(tl 'Nothing of yours is left to stop.'); _mnk=--s1 ;;   # S1: over a full-screen window
        1) _mns=$(tl 'Memory ran out'); _mnb=$(tl 'Stopped %s to keep the desktop running.' "$2") ;;
        *) _mns=$(tl 'Memory ran out'); _mnb=$(tl 'Stopped %s and %s more to keep the desktop running.' "$2" "$(($1 - 1))") ;;
    esac
    notify_send "$_mnk" x-spark-shell.memory "$_mns" "$_mnb" system "$(tl 'open System')"
}
memory_cmd_desktop() {   # spark-shell desktop memory start | notice COUNT NAME -- the session's own: what sway runs for the guard
    case ${1:-} in
        start) memory_can || return 0; ! memory_pid >/dev/null || return 0; memory_run ;;
        notice) case ${2:-} in gone) ;; ''|*[!0-9]*) return 1 ;; esac; memory_notice "$2" "$(memory_name "${3:-}")" ;;
        *) return 1 ;;
    esac
}
memory_switch() {   # memory_switch on|off -> one line; the setting kept, and the guard of a session that runs follows it
    case $1 in
        on) config_set MEMORY_GUARD yes >/dev/null; MEMORY_GUARD=yes
            _mww=$(memory_why); [ -z "$_mww" ] || { echo "$_mww"; return 1; }
            ! wm_up || memory_pid >/dev/null || memory_start_in_session || :
            echo "$(tl 'memory guard on: %s' "$(memory_floor_said)")" ;;
        off) config_set MEMORY_GUARD no >/dev/null; MEMORY_GUARD=no; memory_stop
            echo "$(tl 'memory guard off')" ;;
        *) echo "$(tl 'memory guard takes on or off')"; return 1 ;;
    esac
}
memory_check() {   # the memory row of check
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk memory ok "na (no desktop)"
    elif [ "$MEMORY_GUARD" != yes ]; then chk memory ok "off (MEMORY_GUARD=no)"
    elif ! memory_here; then chk memory warn "the kernel does not say how much memory is available, so the guard cannot run" "a kernel with MemAvailable in /proc/meminfo"
    elif [ -z "${SPARK_SHELL_GUARD:-}" ] && ! memory_pinned; then chk memory ok "na (no release build here)"
    elif [ -z "${SPARK_SHELL_GUARD:-}" ] && [ -e "$MEMORY_BIN" ] && ! memory_ok; then chk memory warn "spark-guard is not the build its release pins, so nothing stops a program when memory runs out" "spark-shell on desktop"
    elif ! memory_cmd >/dev/null; then chk memory warn "spark-guard is not installed, so nothing stops a program when memory runs out" "spark-shell on desktop"
    elif ! wm_session; then chk memory ok "on: $(in_english memory_floor_said), from the next login"
    elif memory_pid >/dev/null; then chk memory ok "on: $(in_english memory_floor_said)"
    else chk memory warn "the memory guard is not running" "spark-shell on desktop"; fi
}
memory_off() {   # off, off desktop: the guard ended, its binary and its key gone
    memory_pid >/dev/null || [ -e "$MEMORY_BIN" ] || grep -q '^MEMORY_GUARD=' "$CONFIG" 2>/dev/null || return 0
    if [ "$MODE" = dry ]; then row would guard "the memory guard ended and removed ($MEMORY_BIN)"; return 0; fi
    memory_stop
    rm -f "$MEMORY_BIN"
    ! grep -q '^MEMORY_GUARD=' "$CONFIG" 2>/dev/null || config_locked config_put sed '/^MEMORY_GUARD=/d' "$CONFIG" || :
    row ok guard "the memory guard ended and removed"
}
