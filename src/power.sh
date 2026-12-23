# shellcheck extended-analysis=false
# --- the power
# sets: APP_GROUPS POWER_SLEEP_HOOKS POWER_SUDOERS POWER_WAKE_TRIES
# reads: BAR_PROC BAR_SYS LAYOUTS_DIR LAYOUT_LAST LAYOUT_WAIT LOCK_PAM MODE NL OS PANEL_APP PANEL_CACHE PANEL_CROSS PANEL_SEP PANEL_TICK REPO ROOT STATE_DIR SYSTEM_KEEP TAB TERM_CLIENT TERM_NAME THEME_KEYS TMP WALL_NAMES WM_NAME
POWER_SUDOERS=etc/sudoers.d/spark-shell-power
browser_open() {   # browser_open URL -- the page in the person's browser; one line and 1 when nothing can open it
    if [ "$OS" = Darwin ]; then open "$1" >/dev/null 2>&1 || { echo "$(tl 'the browser did not open')"; return 1; }
    else command -v xdg-open >/dev/null 2>&1 || { echo "$(tl 'xdg-open is not installed, so nothing opens the page')"; return 1; }
        ( apart xdg-open "$1" >/dev/null 2>&1 </dev/null & ); fi
    : > "$TMP/opened"
}
about_site() { browser_open https://github.com/forgewright-ai/spark-shell && echo "$(tl 'opened in the browser')"; }
power_tool() {   # -> systemd | sudo | nothing
    if [ "$(init_shape)" = systemd ] && command -v systemctl >/dev/null 2>&1; then echo systemd
    elif [ -s "$STATE_DIR/power.sudoers" ] && command -v sudo >/dev/null 2>&1; then echo sudo; fi
}
power_sleeps() { grep -qwE 'mem|freeze' "$BAR_SYS/power/state" 2>/dev/null; }
power_why() { if [ "$(init_shape)" = runit ]; then tl 'restart and shut down: spark-shell on desktop at a terminal sets them up (sudo once)'; else tl 'restart and shut down: no logind or sudo rule here'; fi; echo; }
power_closes() {   # -> what logout, restart and shutdown close: "closes 2 windows: firefox, foot", "nothing open to close"
    wm_session || { tl 'closes everything open'; echo; return 0; }
    _pcj=$(win_facts | jq -r '[.windows[]? | .label | split(": ")[0]] as $a | ($a | length | tostring) + "\t" + ($a | unique | join(", "))' 2>/dev/null) || { tl 'closes every window'; echo; return 0; }
    _pcn=$(printf '%s' "$_pcj" | cut -f1); _pca=$(printf '%s' "$_pcj" | cut -f2-)
    case ${_pcn:-0} in 0) tl 'nothing open to close' ;; *) tln "$_pcn" 'closes %s window: %s' 'closes %s windows: %s' "$_pca" ;; esac; echo
}
power_span() {   # -> "3 days", "12 minutes": how long the machine has been up, in the language
    _psu=$(awk '{ s = int($1); if (s >= 172800) print "d", int(s / 86400); else if (s >= 86400) print "d 1"; else if (s >= 7200) print "h", int(s / 3600); else if (s >= 3600) print "h 1"; else print "m", int(s / 60) }' "$BAR_PROC/uptime" 2>/dev/null) || return 0
    [ -n "$_psu" ] || return 0
    case $_psu in d*) tln "${_psu#d }" '%s day' '%s days' ;; h*) tln "${_psu#h }" '%s hour' '%s hours' ;; *) tln "${_psu#m }" '%s minute' '%s minutes' ;; esac
}
power_up() {   # -> "up 3 days", "up 12 minutes"
    _pus=$(power_span); [ -z "$_pus" ] || { tl 'up %s' "$_pus"; echo; }
}
power_logind() {   # power_logind KEY DEFAULT -> logind's setting, last drop-in wins
    _pv=$2
    for _pf in "$ROOT/etc/systemd/logind.conf" "$ROOT/usr/lib/systemd/logind.conf.d"/*.conf "$ROOT/run/systemd/logind.conf.d"/*.conf "$ROOT/etc/systemd/logind.conf.d"/*.conf; do
        [ -f "$_pf" ] || continue
        _px=$(sed -n "s/^[[:space:]]*$1=[[:space:]]*\([a-z-]*\).*/\1/p" "$_pf" | tail -1); [ -z "$_px" ] || _pv=$_px
    done
    printf '%s' "$_pv"
}
power_words() { case $1 in poweroff|halt) echo "$(tl 'shuts down')" ;; reboot|kexec) echo restarts ;; suspend|sleep|hybrid-sleep|suspend-then-hibernate) echo suspends ;; hibernate) echo hibernates ;; lock) echo "$(tl 'locks the screen')" ;; ignore) echo "$(tl 'does nothing')" ;; *) echo "does $1" ;; esac; }   # power_words ACTION -> "shuts down"
power_keys() {   # -> what the power button and lid do
    if [ "$(init_shape)" = systemd ]; then
        echo "the power button $(power_words "$(power_logind HandlePowerKey poweroff)")"
        ! ls "$BAR_PROC"/acpi/button/lid/*/state >/dev/null 2>&1 || echo "closing the lid $(power_words "$(power_logind HandleLidSwitch suspend)")"
    elif pgrep -x acpid >/dev/null 2>&1; then echo "$(tl 'the power button and the lid: acpid decides (/etc/acpi/handler.sh)%s' "$([ ! -s "$STATE_DIR/power.sleep" ] || printf ', the desktop locked before a suspend')")"; fi
}
# The lock around a sleep. Before it the desktop locks first; a lock that is not up then is owed: the machine sleeps
# as asked, with its screens off, and on waking the lock comes first and the screens come on only once the compositor
# says the session is locked, so nothing of the session is drawn in between. A lock that fails on waking too is
# tried for ten seconds; then the screens come on and a notification that stays says the session is open
POWER_WAKE_TRIES=10   # seconds the lock is tried for on waking
power_lock_owed_file() { printf '%s/spark-shell-lock.owed' "${XDG_RUNTIME_DIR:-$STATE_DIR}"; }   # there while a sleep began with no lock up
power_lock_log() { mkdir_private "$STATE_DIR"; printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> "$STATE_DIR/lock.log"; }   # power_lock_log WORDS -- a line of the lock's own log
power_session() {   # the desktop's session, reached for what follows when this runs outside it (a sleep hook's su, ssh): its runtime folder, then the compositor's own way in. 1 for no desktop, 2 for one that cannot be reached
    [ -z "${WAYLAND_DISPLAY:-}" ] || return 0
    # a sleep hook's su sets no runtime folder: logind's where it made one, else the one the desktop made itself
    if [ -z "${XDG_RUNTIME_DIR:-}" ]; then
        if runtime_private "/run/user/$(id -u)"; then XDG_RUNTIME_DIR=/run/user/$(id -u); export XDG_RUNTIME_DIR; else runtime_dir; fi
    fi
    wm_reach
}
power_lock_try() {   # the lock, from inside the session or through sway's socket from outside it; 0 once the session is locked
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then "$REPO/spark-shell" desktop lock >/dev/null 2>&1; return; fi
    wm_exec "$REPO/spark-shell desktop lock" >/dev/null 2>&1 || return 1
    _pl=0; while [ "$_pl" -lt 28 ]; do wm_lock_up && return 0; sleep 0.25; _pl=$((_pl + 1)); done   # 7 seconds: a lock that ends over its pictures takes 3 of them
    return 1
}
power_lock_before() {   # the lock before a sleep, from the session or from outside it; 0 once locked, and with no desktop, where there is nothing to lock
    _pbs=0; power_session || _pbs=$?
    [ "$_pbs" != 1 ] || return 0
    [ "$_pbs" = 0 ] && power_lock_try
}
power_lock_first() {   # a sleep hook's: the machine sleeps whatever this says, so a lock that is not up is owed on waking
    ! power_lock_before || return 0
    power_lock_owed; return 1
}
power_lock_owed() {   # the machine is about to sleep with no lock up: recorded, said in the log, and the screens off so that waking shows nothing before the lock
    power_session || return 0
    : > "$(power_lock_owed_file)"
    power_lock_log "the desktop was not locked when the machine went to sleep: it locks first on waking"
    wm_output '*' power off >/dev/null 2>&1 || :
}
power_lock_wake() {   # on waking: with no lock up, the lock first, whatever the record says; the screens on only once it is up, or when its ten seconds are over
    _pws=0; power_session || _pws=$?
    [ "$_pws" = 0 ] || return 0
    bat_look || :   # a countdown's deadline that passed while it slept shuts down now, not 15 seconds later
    if [ -z "${WAYLAND_DISPLAY:-}" ]; then wm_exec "$REPO/spark-shell desktop power lock-wake" >/dev/null 2>&1 || :; return 0; fi   # from a hook: the session does it itself, where a notification can be sent
    if wm_lock_up; then [ ! -e "$(power_lock_owed_file)" ] || { rm -f "$(power_lock_owed_file)"; wm_output '*' power on >/dev/null 2>&1 || :; }; return 0; fi
    wm_output '*' power off >/dev/null 2>&1 || :
    _pwe=$(( $(date +%s) + POWER_WAKE_TRIES )); _pwl=''
    while [ -z "$_pwl" ] && [ "$(date +%s)" -lt "$_pwe" ]; do if power_lock_try || wm_lock_up; then _pwl=1; else sleep 1; fi; done
    rm -f "$(power_lock_owed_file)"; wm_output '*' power on >/dev/null 2>&1 || :
    if [ -n "$_pwl" ]; then power_lock_log "locked on waking"; return 0; fi
    power_lock_log "the lock did not come up on waking: the session is open"
    notify_send --critical x-spark-shell.lock "$(tl 'The screen did not lock')" "$(tl 'The machine woke with the session open. Super+Escape locks it.')"
    return 1
}
power_now() {   # power_now lock|suspend|logout|restart|shutdown -> one line
    case $1 in
        lock) "$REPO/spark-shell" desktop lock || return 1; echo "$(tl locked)" ;;
        suspend) power_sleeps || { echo "$(tl 'this machine cannot suspend')"; return 1; }
            _pt=$(power_tool); [ -n "$_pt" ] || { power_why; return 1; }
            power_lock_before || { echo "$(tl 'the desktop could not be locked, so the machine did not suspend')"; return 1; }   # locked on waking, or no suspend
            echo "suspending"
            if [ "$_pt" = systemd ]; then systemctl suspend >/dev/null 2>&1; else sudo -n /usr/bin/zzz >/dev/null 2>&1; fi || { echo "$(tl 'the machine did not suspend')"; return 1; } ;;
        logout) wm_up || { echo "log out is the desktop's: Super+Shift+e"; return 1; }
            wm_exit >/dev/null 2>&1 || { echo "$(tl '%s did not exit' "$WM_NAME")"; return 1; }
            echo "$(tl 'logging out')" ;;
        restart|shutdown) _pt=$(power_tool); [ -n "$_pt" ] || { power_why; return 1; }
            _pc=reboot; _pw=restarting; [ "$1" = restart ] || { _pc=poweroff; _pw="shutting down"; }
            if [ "$_pt" = systemd ]; then _po=$(systemctl "$_pc" 2>&1) || { echo "$(tl 'could not: %s' "$(printf '%s\n' "$_po" | grep . | tail -1 | scrub_text)")"; return 1; }   # logind refuses while another login is open
            else _po=$(sudo -n "/usr/bin/$_pc" 2>&1) || { echo "$(tl 'could not: %s' "$(printf '%s\n' "$_po" | grep . | tail -1 | scrub_text)")"; return 1; }; fi
            echo "$_pw" ;;
        *) echo "$(tl '%s is not something power does' "$1")"; return 1 ;;
    esac
}
power_act() {   # power_act ACTION [ARG] -> one line; lock once the dialog closes
    case $1 in
        lock) wm_up || { power_now lock; return; }
            # the lock runs in the session, apart from this step: "locked" only once the compositor says it is, never at
            # the launch. A lock that did not come up in time may come still: unconfirmed, not failed
            printf 'unconfirmed\n' > "$TMP/action.status"
            wm_exec "$REPO/spark-shell desktop power lock" >/dev/null 2>&1 || { echo "$(tl 'could not lock')"; return 1; }
            : > "$TMP/opened"
            _pal=0; while [ "$_pal" -lt 28 ]; do wm_lock_up && { rm -f "$TMP/action.status"; echo "$(tl locked)"; return 0; }; sleep 0.25; _pal=$((_pal + 1)); done
            echo "$(tl 'the lock did not come up')"; return 1 ;;
        suspend) power_now suspend > "$TMP/suspend.out" 2>&1 || { cat "$TMP/suspend.out"; return 1; }
            echo "$(tl 'back from suspend')" ;;
        battery-warning) bat_switch warning "$2" ;;
        battery-shutdown) bat_switch shutdown "$2" ;;
        *) power_now "$1" ;;
    esac
}
power_rule() { render_sed "s|@USER@|$(esc "$(id -un)")|g" "$REPO/template/etc/sudoers.d/spark-shell-power"; }
power_apply() {   # on desktop's power row: the sudo rule
    [ "$(init_shape)" = runit ] || return 0
    [ -x "$ROOT/usr/bin/zzz" ] && [ -x "$ROOT/usr/bin/reboot" ] && command -v sudo >/dev/null 2>&1 || { skip power "no zzz, reboot or sudo here: the dialog cannot restart or shut down"; return 0; }
    power_rule > "$TMP/power.sudoers"; _ps=$(cksum < "$TMP/power.sudoers")
    if [ "$(cat "$STATE_DIR/power.sudoers" 2>/dev/null)" = "$_ps" ]; then ok power "you suspend, restart and shut down from the dialog (/$POWER_SUDOERS)"; return 0; fi
    need power "let $(id -un) suspend, restart and shut down with no password, nothing else: /$POWER_SUDOERS (sudo)" && seat_root on "the power" || return 0
    root_do visudo -cf "$TMP/power.sudoers" >/dev/null 2>&1 || { row todo power "visudo refused the sudoers file -- nothing written"; acting=0; return 0; }
    if root_sudoers "$TMP/power.sudoers" "$ROOT/$POWER_SUDOERS"; then
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_ps" > "$STATE_DIR/power.sudoers"
        ok power "you suspend, restart and shut down from the dialog (/$POWER_SUDOERS)"
    else row todo power "the sudoers file could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0; fi
}
POWER_SLEEP_HOOKS='suspend resume'   # zzz's two folders: the lock before a suspend, and first on waking when it was not up
power_sleep_file() { printf "etc/zzz.d/%s/spark-shell-lock-%s" "$1" "$(id -un)"; }   # power_sleep_file suspend|resume -- one a user: each locks its own desktop, and takes away its own
power_sleep_rule() { render_sed "s|@USER@|$(esc "$(id -un)")|g${NL}s|@REPO@|$(esc "$REPO")|g" "$REPO/template/etc/zzz.d/$1/spark-shell-lock"; }   # power_sleep_rule suspend|resume
power_sleep_rules() { for _psh in $POWER_SLEEP_HOOKS; do power_sleep_rule "$_psh" > "$TMP/power.sleep.$_psh" || return 1; done; cat "$TMP/power.sleep.suspend" "$TMP/power.sleep.resume" | cksum; }   # the hooks rendered in TMP -> the sum the record holds
power_sleep_here() { [ "$(init_shape)" = runit ] && [ -x "$ROOT/usr/bin/zzz" ] && [ -d "$ROOT/etc/zzz.d/suspend" ] && [ -d "$ROOT/etc/zzz.d/resume" ]; }   # -> 0 where zzz runs a hook before a suspend and after it (runit, no logind)
power_sleep_written() {   # both hooks are in place as spark-shell writes them, by the record and by their own bytes
    _psw=$(power_sleep_rules) && [ "$(cat "$STATE_DIR/power.sleep" 2>/dev/null)" = "$_psw" ] || return 1
    for _psh in $POWER_SLEEP_HOOKS; do cmp -s "$TMP/power.sleep.$_psh" "$ROOT/$(power_sleep_file "$_psh")" || return 1; done
}
# under logind (systemd, elogind) the session is frozen before the sleep hooks run: the desktop's own watcher locks
# first, on logind's word that the machine is about to sleep, holding a delay lock until it is locked
power_sleep_watch() {
    [ -n "${WAYLAND_DISPLAY:-}" ] || return 0
    command -v python3 >/dev/null 2>&1 || return 0
    # the keys' own line: a config that will not load still locks, through the fallback
    exec python3 -I "$REPO/lib/sleep_lock.py" "'$REPO/spark-shell' desktop lock || $(wm_lock_fallback)" "'$REPO/spark-shell' desktop power lock-owed" "'$REPO/spark-shell' desktop power lock-wake"
}
power_sleep_apply() {   # on desktop's lock row: with no logind a lid or a sleep key suspends through acpid, which tells no session: zzz's own hook locks the desktop first
    power_sleep_here || return 0
    case $(id -un) in *[!A-Za-z0-9._-]*) _pq=no ;; *) root_path_ok "$REPO" && _pq=yes || _pq=no ;; esac
    [ "$_pq" = yes ] || { skip lock "a name with a character a root file does not take: a lid suspends unlocked"; return 0; }
    if power_sleep_written; then ok lock "the desktop locks before a lid or a sleep key suspends (/$(power_sleep_file suspend))"; return 0; fi
    _pq=$(power_sleep_rules)
    need lock "lock the desktop before a lid or a sleep key suspends, and first on waking when it could not: /$(power_sleep_file suspend) and /$(power_sleep_file resume) (sudo)" && seat_root on "the lock" || return 0
    if root_try "$TMP/power.sleep.suspend" "$ROOT/$(power_sleep_file suspend)" 0755 && root_try "$TMP/power.sleep.resume" "$ROOT/$(power_sleep_file resume)" 0755; then
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_pq" > "$STATE_DIR/power.sleep"
        ok lock "the desktop locks before a lid or a sleep key suspends (/$(power_sleep_file suspend))"
    else
        row todo lock "the sleep hook could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0
        # one hook may be in with no record for off to go by: it is taken back, or recorded where it cannot be
        [ -e "$STATE_DIR/power.sleep" ] || root_do rm -f "$ROOT/$(power_sleep_file suspend)" "$ROOT/$(power_sleep_file resume)" 2>/dev/null \
            || { mkdir_private "$STATE_DIR"; printf '%s\n' "$_pq" > "$STATE_DIR/power.sleep"; }
    fi
}
power_sleep_off() {   # by the record only
    [ -e "$STATE_DIR/power.sleep" ] || return 0
    need lock "the hook that locks before a suspend removed, as spark-shell wrote it (sudo)" || return 0
    seat_root off "the lock" || return 0
    if root_do rm -f "$ROOT/$(power_sleep_file suspend)" "$ROOT/$(power_sleep_file resume)"; then rm -f "$STATE_DIR/power.sleep"; row ok lock "the hook that locks before a suspend is gone"
    else row todo lock "/$(power_sleep_file suspend) stays -- spark-shell off desktop again"; fi
}
# The lock's PAM service: spark-dialog lock checks the password through the system's own stack, the file
# a family keeps it in (Debian, Ubuntu and openSUSE common-auth; Arch, Void and Fedora system-auth)
lock_pam_stack() {   # -> the system's stack the lock includes; false when this system has none of them
    for _lps in common-auth system-auth login; do [ ! -f "$ROOT/etc/pam.d/$_lps" ] || { printf '%s' "$_lps"; return 0; }; done
    return 1
}
lock_pam_apply() {   # on desktop's lock row: the native lock's PAM service; with none, the plain lock locks
    [ "$OS" != Darwin ] && [ -d "$ROOT/etc/pam.d" ] || return 0
    _lpk=$(lock_pam_stack) || { skip lock "no PAM stack here to check a password with: the plain lock locks"; return 0; }
    render_sed "s|@LOCK_STACK@|$_lpk|g" "$REPO/template/$LOCK_PAM" > "$TMP/lock.pam"; _lpc=$(cksum < "$TMP/lock.pam")
    if [ "$(cat "$STATE_DIR/lock.pam" 2>/dev/null)" = "$_lpc" ] && [ -f "$ROOT/$LOCK_PAM" ]; then ok lock "the lock checks your password through $_lpk (/$LOCK_PAM)"; return 0; fi
    need lock "the lock's PAM service, your password checked through $_lpk: /$LOCK_PAM (sudo)" && seat_root on "the lock" || return 0
    if root_try "$TMP/lock.pam" "$ROOT/$LOCK_PAM" 0644; then
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_lpc" > "$STATE_DIR/lock.pam"
        ok lock "the lock checks your password through $_lpk (/$LOCK_PAM)"
    else row todo lock "the lock's PAM service could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0; fi
}
lock_pam_off() {   # by the record only: the next lock is the plain one
    [ -e "$STATE_DIR/lock.pam" ] || return 0
    need lock "the lock's PAM service removed, as spark-shell wrote it (sudo)" || return 0
    seat_root off "the lock" || return 0
    if root_do rm -f "$ROOT/$LOCK_PAM"; then rm -f "$STATE_DIR/lock.pam"; row ok lock "the lock's PAM service is gone"
    else row todo lock "/$LOCK_PAM stays -- spark-shell off desktop again"; fi
}
power_off() {   # by the record only
    [ -e "$STATE_DIR/power.sudoers" ] || return 0
    need power "the sudo rule for suspend, restart and shut down removed, as spark-shell wrote it (sudo)" || return 0
    seat_root off "the power" || return 0
    if root_do rm -f "$ROOT/$POWER_SUDOERS"; then rm -f "$STATE_DIR/power.sudoers"; row ok power "the sudo rule for suspend, restart and shut down is gone"
    else row todo power "/$POWER_SUDOERS stays -- spark-shell off desktop again"; fi
}

# an app's group: the first of these in Categories
APP_GROUPS='Network:internet Office:office Graphics:graphics AudioVideo:sound-and-video Audio:sound-and-video Video:sound-and-video Development:development Education:education Science:science Game:games System:system Settings:system Utility:utilities'
app_group() {   # app_group CATEGORIES -> the group's words
    for _apg in $APP_GROUPS; do
        case ";$1;" in *";${_apg%%:*};"*) _apw=${_apg#*:}; while case $_apw in *-*) true ;; *) false ;; esac; do _apw=${_apw%%-*}\ ${_apw#*-}; done; printf '%s\n' "$_apw"; return 0 ;; esac   # dashes as spaces
    done
    echo others
}
app_group_order() {   # app_group_order GROUP -> 1 to 11
    case $1 in internet) echo 1 ;; office) echo 2 ;; graphics) echo 3 ;; 'sound and video') echo 4 ;; development) echo 5 ;;
        education) echo 6 ;; science) echo 7 ;; games) echo 8 ;; system) echo 9 ;; utilities) echo 10 ;; *) echo 11 ;; esac
}
panel_apps_known() {   # -> the apps a layout may open
    ( [ "$OS" = Darwin ] || pm_detect; layout_apps '' ) 2>/dev/null | panel_apps_names
}
panel_apps_names() { sed -n 's/^\([A-Za-z0-9][^:]*\): .*/\1/p' | grep -vx shell; }   # layout_apps's lines -> the names
panel_apps_read() { ( [ "$OS" = Darwin ] || pm_detect; layout_apps '' ) > "$1" 2>/dev/null; }   # panel_apps_read FILE -- layout_apps's lines there
panel_section_rows() {   # panel_section_rows SECTION FIRST -> "MARK SECTION  TEXT<tab>SECTION ACTION [ARG]"
    _full=''; [ "$1" != "$2" ] || _full=full
    panel_rows "$1" $_full | while IFS="$TAB" read -r m t a _x; do
        [ "$1" = "$2" ] || [ "$a" != show ] || continue
        [ "$m" != - ] || m=' '
        printf '%s %s%s%s%s\t%s %s\n' "$(panel_sign "$m")" "${PANEL_DIM:-}" "$(panel_col "$1")" "${PANEL_UNMARK:-}" "$t" "$1" "$a"
    done
}
panel_stream() {   # panel_stream FIRST -> FIRST, recent picks, quick sections, then slow
    if [ "$1" != glance ]; then panel_section_rows "$1" "$1"; return; fi
    _slow=''; : > "$TMP/quick.rows"
    for s in $(panel_sections "$1"); do
        if [ "$s" != "$1" ] && [ "$(panel_cost "$s")" = slow ]; then _slow="$_slow $s"; continue; fi
        if [ "$s" = "$1" ] || [ "$s" = undo ]; then panel_section_rows "$s" "$1"; else panel_section_rows "$s" "$1" >> "$TMP/quick.rows"; fi
    done
    panel_recent_first "$TMP/quick.rows"
    for s in $_slow; do panel_section_rows "$s" "$1"; done
}
panel_recent_first() {   # panel_recent_first ROWS -- the recent picks first
    if [ -s "$PANEL_CACHE/recent" ]; then
        awk -F '\t' 'NR == FNR { want[$1 " " $2] = NR; next } { k = $2; sub(/ +$/, "", k); if (k in want) { picked[want[k]] = $0; next } print > "/dev/stderr" } END { for (i = 1; i <= 5; i++) if (i in picked) print picked[i] }' "$PANEL_CACHE/recent" "$1" 2>"$TMP/rest.rows"
        cat "$TMP/rest.rows"
    else cat "$1"; fi
}
desktop_file_apply() {   # sway's config rendered, nothing redrawn
    for _k in $THEME_KEYS; do unset "$_k"; done; theme_load; EXPR=$(render_expr)
    render_one "$(wm_config_template)" "$(wm_config_file)" >/dev/null 2>&1 || :
}
look_apply() {   # look_apply [DONE] -- a look change, on the screen now; one line, DONE what is kept already, and 1 when not all of it could be written
    for _k in $THEME_KEYS; do unset "$_k"; done; theme_load; EXPR=$(render_expr)
    wall_missing >/dev/null
    wall_follow >/dev/null
    look_burst
    ! desktop_wanted || { desktop_files; default_apps_wear; } >/dev/null 2>&1 || :   # never a desktop's files where there is none
    [ "$failed" -eq 0 ] || { echo "$(tl '%snot all of it could be written: %s' "${1:+$1, but }" "$failed_said")"; return 1; }
}
panel_act() {   # panel_act SECTION ACTION [ARG] -> one line; exit 1 when not done. The steps read _p, _a and _arg
    _p=$1; _a=$2; shift 2; _arg=$*
    case $_a in show) return 0 ;; esac
    case $_p:$_a in lan:address|lan:auto|lan:dns|lan:restore|wifi:address|wifi:auto|wifi:dns|wifi:restore) network_action "$_a" "$_arg" '' "$_p"; return ;; esac
    case $_p in
        wifi) panel_act_wifi ;;
        bt) bt_act "$_a" "$_arg" ;;
        printers) printer_act ;;
        scanners) case $_a in
            find) panel_forget scanners.status
                scanner_status > "$TMP/scanners.json" 2> "$TMP/scanners.error" || { scrub_text < "$TMP/scanners.error"; return 1; }
                _sn=$(jq '.scanners | length' "$TMP/scanners.json"); case $_sn in 0) tl 'no scanner found'; echo ;; *) tln "$_sn" '%s scanner found' '%s scanners found'; echo ;; esac ;;
            document|photo|page) scanner_status > /dev/null 2>&1 || :   # the list a scan is checked against: the rows', five minutes old at most
                _sf=''; case $_a:$_arg in photo:*' format=png'|photo:*' format=jpeg') _sf=${_arg##* format=}; _arg=${_arg% format=*} ;; esac   # a photo's step: PNG
                scanner_run "$_a" "$_arg" ${_sf:+"$_sf"} ;;
            save|discard) scanner_run "$_a" ;;
            *) tl "scanners take document, page, save, discard, photo or find"; echo; return 1 ;;
            esac ;;
        out|mic) panel_act_sound ;;
        theme) [ "$MODE" != dry ] || { echo "theme: a step takes no --dry-run, so nothing was done"; return 1; }
            case $_a in preview|export|publish|install) panel_act_theme ;; *) theme_locked panel_act_theme ;; esac ;;   # an install fetches first, and takes the lock itself
        layout) panel_act_layout ;;
        apps) panel_act_apps ;;
        spark) case $_a in chat) panel_chat ;; *) echo "$(tl '%s is not something spark does here' "$_a")"; return 1 ;; esac ;;
        window) panel_act_window ;;
        notes) notes_act "$_a" "$_arg" ;;
        reminders) rem_act "$_a" "$_arg" ;;
        notifications) notify_act "$_a" "$_arg" ;;
        media) media_act "$_a" "$_arg" ;;
        storage) storage_act "$_a" "$_arg" ;;
        power) power_act "$_a" "$_arg" ;;
        display) panel_act_display ;;
        clock) case $_a in timer-*|stopwatch-*) timer_act "$_a" "$_arg" ;; *) time_setting "$_a" "$_arg" ;; esac ;;   # the timers and the stopwatch (#a5-timer)
        language) rm -f "$TMP/apps.open" "$TMP/apps.names"; lang_setting "$_a" "$_arg" || return 1; default_apps_open_card ;;   # an open firefox or thunderbird named
        mouse) input_setting mouse "$_a" "$_arg" ;;
        touchpad) input_setting touchpad "$_a" "$_arg" ;;
        keyboard) panel_act_keyboard ;;
        about) case $_a in open) panel_about 72 ;; site) about_site ;; *) echo "$(tl '%s is not something about does' "$_a")"; return 1 ;; esac ;;
        system) system_act "$_a" "$_arg" ;;
        bar) panel_act_bar ;;
        home) panel_act_home ;;
        undo) case $_a in all) panel_undo ;; *) echo "$(tl '%s is not something undo does' "$_a")"; return 1 ;; esac ;;
        *) echo "$(tl '%s takes no action' "$_p")"; return 1 ;;
    esac
}
panel_act_wifi() {   # the wifi steps: setup, hidden, connect (a password asked for when the network needs one), disconnect, forget
    case $_a in
        setup) wifi_setup ;;
        hidden)
            _device=$(printf '%s' "$_arg" | jq -r .device)
            _ssid=$(printf '%s' "$_arg" | jq -r .name)
            _security=$(printf '%s' "$_arg" | jq -r .security)
            _pw=${PANEL_PASS:-}
            if [ "$_security" != open ] && [ "$MODE" != dry ] && [ -z "$_pw" ]; then
                _pw=$(panel_secret "password for $_ssid: ") || return 1
            fi
            wifi_profile_act hidden "$_device" "$_pw" "$_ssid" "$_security" ;;
        connect)
            wifi_is_ref "$_arg" || { echo "$(tl 'select an exact native Wi-Fi target from the current networks')"; return 1; }
            case $_arg in
                wifi-ap:*)
                    _sec=$(wifi_profile_selected "$_arg" | jq -er '.security') || return 1
                    [ "$MODE" != dry ] || { wifi_profile_act join "$_arg"; return; }
                    _pw=${PANEL_PASS:-}
                    if [ "$_sec" != open ]; then
                        [ -n "$_pw" ] || _pw=$(panel_secret 'password for the selected Wi-Fi network: ')
                        [ -n "$_pw" ] || { echo "$(tl 'no password given, so not connected')"; return 1; }
                    fi
                    wifi_connect "$_arg" "$_pw" ;;
                *) wifi_profile_act connect "$_arg" ;;
            esac ;;
        disconnect) wifi_disconnect "$_arg" ;;
        forget) wifi_forget "$_arg" ;;
        *) echo "$(tl '%s is not something wifi does' "$_a")"; return 1 ;;
    esac
}
panel_act_sound() {   # the out and mic steps: the device, the level, mute and unmute; the bar's next line says the change at once
    case $_a in
        use) snd_use "$_p" "$_arg" ;;
        level) snd_apply "$_p" "$_arg" ;;
        restore) snd_apply "$_p" "restore:$_arg" ;;
        adjust) snd_adjust "$_p" "$_arg" ;;
        mute) snd_apply "$_p" muted ;;
        unmute) snd_apply "$_p" unmuted ;;
        *) echo "$(tl '%s is not something %s does' "$_a" "$_p")"; return 1 ;;
    esac || return 1
    bar_redraw   # as after the bar's own keys: without it the bar showed the level at its next line, up to 15 s later
}
panel_act_theme() {   # the theme steps: the text, the wallpaper, save, delete, back, a picture, words, the settings, else a palette's name
    case $_a in
        text|font) text_step "$_arg" ;;   # font: synonym
        wallpaper) _r=$(cmd_theme wallpaper "$_arg" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; echo "$(tl 'the wallpaper is %s' "$_arg")" ;;
        wallpaper-color) _h=$(wall_hex "$_arg") || { echo "a color is a name ($(printf '%s' "$WALL_NAMES" | sed 's/ /, /g')) or #rrggbb"; return 1; }
            _r=$(cmd_theme wallpaper "$_h" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; echo "$(tl 'the wallpaper is %s' "$_arg")" ;;
        wallpaper-picture) _pp=$(wall_picture_ok "$_arg") || { echo "$_pp"; return 1; }
            _r=$(cmd_theme wallpaper "$_pp" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; echo "$(tl 'the wallpaper is %s' "${_pp##*/}")" ;;
        save) _r=$(cmd_theme save "$_arg" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; echo "$(tl 'saved %s %s spark-shell theme %s brings it back' "$(layout_name_of "$_arg")" "$PANEL_SEP" "$(layout_name_of "$_arg")")" ;;
        delete) _r=$(THEME_UNDO=1; cmd_theme delete "$_arg" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        restore) _r=$(cmd_theme restore "$_arg" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        color) _r=$(cmd_theme color "${_arg%% *}" "${_arg#* color=}" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        export) _r=$(cmd_theme export "$_arg" spark-theme 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        publish) _r=$(THEME_PUBLISH_SAID=1; cmd_theme publish "$_arg" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        install) _r=$(cmd_theme install "$_arg" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | grep -m1 '^saved ' ;;
        colors|clock|pair|portrait|online) _r=$(cmd_theme "$_a" "$_arg" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        pointer) # shellcheck disable=SC2086   # a cursor theme's name, then its size: two words
            _r=$(cmd_theme pointer $_arg 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        panel|loop|reel) _r=$(cmd_theme "$_a" "${_arg%% *}" "${_arg#* path=}" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        rename|duplicate) _rn=''; case $_arg in *' to='*) _rn=${_arg#* to=} ;; esac
            [ -n "$_rn" ] || { echo "$(tl '%s takes a new name' "$_a")"; return 1; }
            _r=$(cmd_theme "$_a" "${_arg%% *}" "$_rn" 2>&1 </dev/null) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | tail -1 ;;
        back) _r=$(cmd_theme back 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | sed -n 1p ;;
        picture) _r=$(cmd_theme picture "$_arg" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; printf '%s\n' "$_r" | sed -n 1p ;;
        words) theme_words_step "$_arg" ;;
        alpha) case $_arg in 1|1.0|0|0.[0-9]|0.[0-9][0-9]) ;; *) echo "$(tl 'alpha is 0 to 1, as 0.95')"; return 1 ;; esac
            config_set ALPHA "$_arg" >/dev/null; ALPHA=$_arg; export ALPHA; look_apply "alpha is $_arg" || return 1
            echo "$(tl 'alpha at %s' "$_arg")" ;;
        transparency|see-through) case ${_arg%\%} in more|less|[0-9]|[1-4][0-9]|50) alpha_step "${_arg%\%}" ;; *) echo "$(tl 'transparency takes more or less, or a percent from 0 to 50')"; return 1 ;; esac ;;   # see-through: synonym
        preview) theme_preview "$_arg" ;;
        animation) anim_step "$_arg" ;;
        saver) saver_step "$_arg" ;;   # the screensaver: display's before v0.193
        glyphs) case $_arg in words) bar_labels_step on ;; signs) bar_labels_step off ;; *) echo "$(tl 'glyphs takes signs or words')"; return 1 ;; esac ;;   # bar labels since v0.193: the name before, for one update
        icons) home_icons_step "$_arg" ;;   # home icons since v0.193
        spacing) home_spacing_step "$_arg" ;;   # home spacing since v0.193
        family) family_step "$_arg" ;;
        face) face_step "$_arg" ;;
        motion) motion_step "$_arg" ;;
        firefox|thunderbird) default_app_step "$_a" "$_arg" ;;
        theme) rm -f "$TMP/apps.open" "$TMP/apps.names"; _r=$(cmd_theme "$_arg" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; default_apps_open_card; echo "$(tl '%s is on' "$_arg")" ;;   # an older spelling
        *) rm -f "$TMP/apps.open" "$TMP/apps.names"; _r=$(cmd_theme "$_a" 2>&1) || { printf '%s\n' "$_r" | tail -1; return 1; }; default_apps_open_card; echo "$(tl '%s is on' "$(theme_title "$_a")")" ;;   # a palette's name, said by its title; an open firefox or thunderbird named
    esac
}
panel_act_layout() {   # the layout steps: open, delete, restore, rename, back, new, save, add
    case $_a in
        open) layout_kept_file "$_arg" >/dev/null || { echo "$(tl 'no saved layout named %s' "$_arg")"; return 1; }
            ( [ "$OS" = Darwin ] || pm_detect; REFUSE_AS=layout; KEPT_ALSO=1 layout_need "$_arg" ) ;;
        delete) ( REFUSE_AS=layout; layout_delete "$_arg" ) </dev/null ;;
        restore) layout_restore "$_arg" ;;
        rename) _rn=''; case $_arg in *' to='*) _rn=${_arg#* to=} ;; esac
            ( REFUSE_AS=layout; layout_rename "${_arg%% *}" "$_rn" ) </dev/null ;;
        back) ( [ "$OS" = Darwin ] || pm_detect; REFUSE_AS=layout; layout_back ) ;;
        new) [ -n "$_arg" ] || { echo "$(tl 'say what you want to do')"; return 1; }
            ( [ "$OS" = Darwin ] || pm_detect; REFUSE_AS=layout; layout_need "$_arg" ) ;;
        save) panel_layout_save "$_arg" ;;
        add) panel_app_open "$_arg" || return 1
            jq --arg a "$_arg" '.suggested = ((.suggested // []) - [$a])' "$LAYOUT_LAST" > "$LAYOUT_LAST.new" && mv "$LAYOUT_LAST.new" "$LAYOUT_LAST" ;;
        *) echo "$(tl '%s is not something layout does' "$_a")"; return 1 ;;
    esac
}
panel_act_apps() {   # the apps steps: close and focus done to the window, pick, open, a terminal
    case $_a in
        close|focus) panel_act window "$_a" "$_arg" ;;   # done to its window
        pick) ( cmd_apps_verb ) ;;
        open) panel_app_open "$_arg" ;;
        terminal) wm_up || { echo "$(tl 'a terminal window needs the desktop')"; return 1; }
            _wr=0; win_exec "$TERM_NAME" || _wr=$?
            [ "$_wr" -ne 2 ] || { echo "$(tl 'could not open a terminal')"; return 1; }
            [ "$_wr" -eq 0 ] || { echo "$(tl 'the terminal opened no window')"; return 1; }
            : > "$TMP/opened"; echo "$(tl 'opened a terminal')" ;;
        *) echo "$(tl '%s is not something apps does' "$_a")"; return 1 ;;
    esac
}
panel_act_window() {   # the window steps: the arrangement and its undo, move, place, close, capture, focus
    case $_a in
        split|tabs|stacked) config_set WINDOWS "$_a" >/dev/null; WINDOWS=$_a; export WINDOWS; desktop_file_apply
            win_arrange "$_a" || { echo "$(tl 'could not arrange this workspace: new workspaces will use %s' "$(win_words "$_a")")"; return 1; }
            echo "windows $(win_said "$_a")" ;;
        restore) _rd=${_arg%% *}; _rw=${_arg##* now=}   # undo: the default and this workspace
            config_set WINDOWS "$_rd" >/dev/null; WINDOWS=$_rd; export WINDOWS; desktop_file_apply
            win_arrange "$_rw" || { echo "$(tl 'could not arrange this workspace: new workspaces will use %s' "$(win_words "$_rd")")"; return 1; }
            echo "windows $(win_said "$_rw")" ;;
        move) win_move "${_arg%% *}" "${_arg##* to=}" ;;
        place) win_place "${_arg%% *}" "${_arg##* how=}" ;;
        close) win_change close "$_arg" ;;
        end|force) win_end "$_a" "$_arg" ;;
        capture) _cw=${_arg%% *}; _ci=''; case $_arg in *' name='*) _ci=${_arg##* name=} ;; esac
            case $_cw in screen|area|window) ;; *) echo "$(tl 'capture takes screen, area or window')"; return 1 ;; esac
            wm_up || { echo "$(tl 'capture needs the desktop: run spark-shell on desktop')"; return 1; }
            win_capture "$_cw" "$_ci" ;;
        focus) win_change focus "$_arg" ;;
        *) echo "$(tl '%s is not something window does' "$_a")"; return 1 ;;
    esac
}
panel_act_display() {   # the display steps: the idle and lock minutes, the brightness, the screens; a resolution, scale or turn of the dialog's is tried
    case $_a in
        idle|lock) case $_arg in 0|[1-9]|[1-9][0-9]|[1-9][0-9][0-9]) ;; *) echo "$(tl '%s takes minutes, 0 to 999 (0: never)' "$_a")"; return 1 ;; esac
            _k=DISPLAY_IDLE; [ "$_a" = idle ] || _k=DISPLAY_LOCK
            config_set "$_k" "$_arg" >/dev/null; eval "$_k=\$_arg"; export "${_k?}"; desktop_file_apply; idle_restart
            if [ "$_a" = idle ]; then echo "$(tl 'idle screen %s' "$(idle_words "$_arg")")"; else echo "$(tl 'lock screen %s' "$(idle_words "$_arg")")"; fi ;;
        saver) saver_step "$_arg" ;;   # theme saver's since v0.193: the name before, for one update
        brightness) case $_arg in *' screen='*) light_set "${_arg%% *}" "${_arg##* screen=}" ;; *) light_set "$_arg" ;; esac ;;
        restore) display_locked screen_restore "$_arg" ;;
        scale|mode|transform) if provide_person_ok; then screen_action "$_a" "$_arg" try; else screen_action "$_a" "$_arg"; fi ;;
        position|place|screen-on|screen-off|main|vrr|hdr|mirror) screen_action "$_a" "$_arg" ;;
        keep|back) trial_answer "$_a" "${_arg%% *}" "${_arg##* trial=}" ;;
        touch) layout_touch "${_arg%% *}" "${_arg##* screen=}" ;;
        *) echo "$(tl '%s is not something display does' "$_a")"; return 1 ;;
    esac
}
panel_act_keyboard() {   # the keyboard steps: the repeat and caps settings, the next layout, one by name
    case $_a in
        repeat-delay|repeat-rate|caps|compose) input_setting keyboard "$_a" "$_arg" ;;
        screen) screen_keyboard_set "$_arg" ;;
        band) screen_keyboard_band "$_arg" ;;
        add|remove) _kr=$(layout_keyboard "$_a" "$_arg" 2>&1) || { printf '%s\n' "$_kr" | tail -1; return 1; }; printf '%s\n' "$_kr" | tail -1 ;;
        next) wm_up || { echo "$(tl 'a layout switch needs the desktop')"; return 1; }
            kb_switch next || { echo "$(tl '%s took no layout switch' "$WM_NAME")"; return 1; }
            bar_redraw; echo "$(tl 'the keyboard is %s' "$(kb_active)")" ;;
        use) wm_up || { echo "$(tl 'a layout switch needs the desktop')"; return 1; }
            _i=$(printf '%s\n' $KEYBOARD | awk -v n="$(panel_lower "$_arg")" 'tolower($0) == n {print NR - 1; exit}'); [ -n "$_i" ] || { echo "$(tl 'no layout %s in KEYBOARD (%s)' "$_arg" "$KEYBOARD")"; return 1; }
            kb_switch "$_i" || { echo "$(tl '%s took no layout switch' "$WM_NAME")"; return 1; }
            bar_redraw; echo "$(tl 'the keyboard is %s' "$_arg")" ;;
        *) echo "$(tl '%s is not something keyboard does' "$_a")"; return 1 ;;
    esac
}
panel_act_bar() {   # the bar steps: off, on, the place, the size, the text labels, the tray, the motion, the workspaces, the pad; a module's value, a move, an arrangement put back
    case $_a in
        module) arrange_module "$_arg" ;;
        move) arrange_step "$_arg" ;;
        restore) arrange_restore "$_arg" ;;
        off) bar_desktop off desktop >/dev/null || return 1; echo "$(tl 'bar hidden') $PANEL_SEP $(tl '%s opens the dialog' "$(panel_keys "$(layout_keys | awk '$2 == "home.open." {print $1; exit}')")")" ;;
        on) bar_desktop on desktop >/dev/null || return 1; echo "$(tl 'bar shown')" ;;
        top|bottom|left|right) bar_where "$_a" >/dev/null || return 1; echo "$(tl 'bar %s' "$(bar_place_words "$_a")")" ;;
        size|text) bar_size_step "$_arg" ;;   # text: bar size's name before v0.193
        labels) bar_labels_step "$_arg" ;;
        motion) bar_motion_step "$_arg" ;;
        pad-place) _pdp=${_arg%% width=*}; _pdr=${_arg#"$_pdp"}   # the place, then width=, side= and height=, as the pad's verb takes them
            _pdw=$(printf '%s' "$_pdr" | sed -n 's/.* width=\([^ ]*\).*/\1/p'); _pds=$(printf '%s' "$_pdr" | sed -n 's/.* side=\([^ ]*\).*/\1/p'); _pdh=$(printf '%s' "$_pdr" | sed -n 's/.* height=\([^ ]*\).*/\1/p')
            ( REFUSE_AS=desktop; layout_pad place "$_pdp" "${_pdw:-$WINPAD_WIDTH}" "${_pds:-$WINPAD_SIDE_WIDTH}" "${_pdh:-$WINPAD_HEIGHT}" ) ;;   # a drag writes the same four keys
        pad-view) case $_arg in titles) pad_show_step names ;; *) pad_show_step "$_arg" ;; esac ;;   # the pad's show (#a5-cascade): icons, names or theme; titles, the old word, is names
        view) bar_show_step "$_arg" ;;   # the bar's show: icons, names or theme (a row's show is the dialog's own action)
        pad-band) ( REFUSE_AS=desktop; layout_pad band "$_arg" ) ;;
        tray) case $_arg in on|off) bar_tray_step "$_arg" ;; *) echo "$(tl 'tray takes on or off')"; return 1 ;; esac ;;
        workspaces) bar_workspaces_step "$_arg" ;;
        *) echo "$(tl '%s is not something bar does' "$_a")"; return 1 ;;
    esac
}
panel_act_home() {   # home's steps (v0.193): the apps' icons and spacing, search by meaning, attach and its types, the model
    case $_a in
        icons) home_icons_step "$_arg" ;;   # before home show (#a5-cascade)
        view) home_show_step "$_arg" ;;   # home's show: icons, names or theme
        size) home_size_step "$_arg" ;;   # Home's own text size (#a5-cascade part b)
        spacing) home_spacing_step "$_arg" ;;
        semantic|attach|model|clipboard|previews) home_switch_step "$_a" "$_arg" ;;
        types) home_types_step "$_arg" ;;
        calc) home_calc_step "$_arg" ;;
        talk) echo "$(tl 'talk is a page of the dialog: spark-shell dialog talk')" ;;
        *) echo "$(tl '%s is not something home does' "$_a")"; return 1 ;;
    esac
}
panel_app_open() {   # panel_app_open NAME -> the app opens here
    wm_up || { echo "$(tl 'opening an app needs the desktop')"; return 1; }
    mv -f "$TMP/apps.gate" "$TMP/apps" 2>/dev/null || panel_apps_read "$TMP/apps"   # the gate's list, if any
    _n=$(sed -n "s/^\($(printf '%s' "$1" | sed 's/[.[\*^$]/\\&/g')\): .*/\1/Ip" "$TMP/apps" | head -1); [ -n "$_n" ] || { echo "$(tl 'no app named %s here' "$1")"; return 1; }
    _l=$(layout_launch "$_n" ''); ! layout_app_term "$_n" || _l=$(term_run "$_l")
    default_app_start "$_n"   # a language chosen while it was open: its prefs now, as it is closed
    _wr=0; win_exec "$_l" || _wr=$?
    [ "$_wr" -ne 2 ] || { echo "$(tl 'could not open %s' "$_n")"; return 1; }
    # maybe a tab in an open app: not refused
    [ "$_wr" -eq 0 ] || { echo "$(tl 'asked %s to open; no new window came' "$_n")"; return 0; }
    : > "$TMP/opened"; echo "$(tl 'opened %s' "$_n")"   # the dialog's mark: it closes
}
win_exec() {   # win_exec COMMAND -> 0 a new window, 1 none in LAYOUT_WAIT seconds, 2 no exec
    _wr=1; [ ! -p "$TMP/win.events" ] || rm -f "$TMP/win.events"
    if ! command -v timeout >/dev/null 2>&1 || ! mkfifo "$TMP/win.events" 2>/dev/null; then
        wm_exec "$1" > /dev/null 2>&1 < /dev/null || _wr=2
        return "$_wr"
    fi
    wm_events_for "$LAYOUT_WAIT" '["tick","window"]' > "$TMP/win.events" < /dev/null & _wx=$!
    {
        IFS= read -r _we || :   # the subscribe tick: no window missed from here
        if wm_exec "$1" > /dev/null 2>&1 < /dev/null; then
            while IFS= read -r _we; do case $_we in '{ "change": "new"'*|'{"change":"new"'*) _wr=0; break ;; esac; done   # -r: one event a line; sway spaces its JSON
        else _wr=2; fi
    } < "$TMP/win.events"
    kill "$_wx" 2>/dev/null || :; wait "$_wx" 2>/dev/null || :; rm -f "$TMP/win.events"
    return "$_wr"
}
win_open() {   # -> APP<tab>TITLE<tab>ID per window
    wm_tree | jq -r --arg me "$PANEL_APP" '.. | objects | select(.pid? != null and (.type? == "con" or .type? == "floating_con")) | select(((.app_id // .window_properties.class // "") != "") and .app_id != $me) | "\(.app_id // .window_properties.class)\t\(.name // "" | gsub("\t"; " "))\t\(.id)"' 2>/dev/null | scrub_text || :   # any program's words: scrubbed
}
win_label() { win_open | awk -F '\t' -v tc="$TERM_CLIENT" -v tn="$TERM_NAME" '{ n = split($1, p, "."); a = tolower(p[n]); if (a == tc) a = tn; l = a; if ($2 != "" && tolower($2) != a) l = l ": " $2; print l "\t" $3 }'; }   # -> LABEL<tab>ID
win_facts() {   # -> JSON: .windows, .here (this workspace), .spaces
    wm_tree | jq -c --arg me "$PANEL_APP" --arg sep "$PANEL_SEP" --arg def "${WINDOWS:-split}" --arg aside "$(win_aside)" --arg tc "$TERM_CLIENT" --arg tn "$TERM_NAME" --arg cur "$(tl current)" '
        def kids: (.nodes // []) + (.floating_nodes // []);
        def leaves: if (kids | length) == 0 then . else kids[] | leaves end;
        def app: (.app_id // .window_properties.class // "") | split(".") | last | ascii_downcase | if . == $tc then $tn else . end;
        def arrangement: if ((.nodes // []) | length) == 1 and .nodes[0].pid == null then .nodes[0] | arrangement else .layout end;   # sway wraps a workspace'"'"'s windows in one container when they go to tabs
        def front: ([.focus[]? as $i | kids[] | select(.id == $i and .app_id != $me)] | first) as $c | if $c == null then . else $c | front end;
        def named: (.name // "") as $n | ((.num // 0) | tostring) as $u | ($n | sub("^[0-9]+"; "")) as $r
            | if ($r | startswith(":")) then ($r[1:] | split(" ")) as $p | {mark: (if $p[0] == $u then "" else ($p[0] // "") end), label: ($p[1:] | join(" "))}
              else {mark: "", label: ($r | ltrimstr(" "))} end;
        [.nodes[]? | select(.type == "output" and .name != "__i3") | .name as $o | .nodes[]? | select(.type == "workspace") | . + {screen: $o}] as $all
        | ($all | map(.screen) | unique | length) as $many
        | ($all | map(select(any(.. | objects; .focused? == true))) | first) as $here
        | (if $here == null then null else ($here | front | .id) end) as $in_front
        | def place: if (.num // 0) < 0 then .name else (.num | tostring) end;   # a name and no number: sway says -1
        def heading: named as $m | "workspace " + place + (if (.num // 0) < 0 then "" else (if $m.mark != "" then " " + $m.mark else "" end)
            + (if $m.label != "" then " \($sep) " + $m.label else "" end) end)
            + (if .id == $here.id then " \($sep) " + $cur else "" end)
            + (if $many > 1 then " \($sep) " + .screen else "" end) | gsub("[|]"; "/");
        def windows: [leaves | select(.pid? != null and (.app_id // .window_properties.class // "") != "" and .app_id != $me)];
        ($all | sort_by([(.num // 0) < 0, .num])) as $sorted
        | {windows: [$sorted[] | heading as $g | .num as $w | place as $p | windows[]
              | app as $a | ((.name // "") | gsub("\t"; " ")) as $t
              | {label: (if $t == "" or ($t | ascii_downcase) == $a then $a else $a + ": " + $t end), id, ws: $w, place: $p, group: $g,
                 placed: (if .fullscreen_mode == 1 or (.id | tostring) == $aside then "full screen" elif .type == "floating_con" then "floating" else "tiled" end), floating: (.type == "floating_con"), front: (.id == $in_front)}],
           here: (if $here == null then null else {ws: $here.num, group: ($here | heading), empty: (($here | windows | length) == 0),
                 arrange: (if ($here | windows | length) == 0 then $def else ($here | arrangement) as $l | if $l == "tabbed" then "tabs" elif $l == "stacked" then "stacked" else "split" end end)} end),
           spaces: [$sorted[] | select((.num // 0) > 0) | named as $m | {num, mark: $m.mark, label: $m.label, apps: ([windows[] | app] | unique)}]}'
}
win_aside() { [ -z "${SPARK_SHELL_ASIDE:-}" ] || cat "$SPARK_SHELL_ASIDE" 2>/dev/null || :; }   # -> the window that stepped aside
win_read() { { if [ -n "${WIN_FACTS_READ:-}" ]; then cat "$TMP/win.facts"; else win_facts; fi; } | jq -r '.windows[]? | [.label, (.id | tostring), .group] | @tsv'; }   # -> LABEL<tab>ID<tab>HEADING per window
win_now() { win_facts | jq -r '.here.arrange // "split"'; }   # -> split, tabs or stacked
win_arrange() {   # win_arrange split|tabs|stacked -- this workspace; true with none
    wm_session || return 0
    case $1 in tabs) _wal=tabbed ;; stacked) _wal=stacking ;; *) _wal=splith ;; esac
    _wao=$(wm_on "workspace=__focused__ tiling" "layout $_wal" 2>&1) && return 0
    case $_wao in *[Nn]o\ matching*) return 0 ;; esac   # nothing tiled: not a failure
    return 1
}
win_move() {   # win_move ID N -- to workspace N, as Super+Shift+N
    _wmn=$(win_name_of "$1"); [ -n "$_wmn" ] || { echo "$(tl 'that window is no longer open')"; return 1; }
    wm_on "con_id=$1" "move container to workspace number $2" >/dev/null 2>&1 || { echo "$(tl '%s did not move: look at its window, then try again' "$_wmn")"; return 1; }
    echo "$(tl '%s moved to workspace %s' "$_wmn" "$2")"
}
win_place() {   # win_place ID tiled|floating|full|left|right|up|down
    _wpn=$(win_name_of "$1"); [ -n "$_wpn" ] || { echo "$(tl 'that window is no longer open')"; return 1; }
    _wpw=$(win_facts | jq -r --argjson i "$1" '.windows[] | select(.id == $i) | .floating')
    case $2 in
        tiled) wm_on "con_id=$1" "fullscreen disable, floating disable" >/dev/null 2>&1 || { echo "$(tl '%s did not move: look at its window, then try again' "$_wpn")"; return 1; }
            echo "$_wpn tiled" ;;
        floating) if [ "$_wpw" = true ]; then wm_on "con_id=$1" "fullscreen disable" >/dev/null 2>&1 || :
            else _wpr=$( REFUSE_AS=window; layout_window float "$1" ) || { echo "${_wpr#spark-shell window: }"; return 1; }; fi
            echo "$_wpn floating" ;;
        full) wm_on "con_id=$1" "focus, fullscreen enable" >/dev/null 2>&1 || { echo "$(tl '%s did not go full screen: look at its window, then try again' "$_wpn")"; return 1; }
            : > "$TMP/opened"; echo "$(tl '%s full screen' "$_wpn")" ;;   # drawn over the dialog: it closes
        left|right|up|down) _wpr=$( REFUSE_AS=window; layout_window "$2" "$1" ) || { echo "${_wpr#spark-shell window: }"; return 1; }
            case $2 in up) _wpw=top ;; down) _wpw=bottom ;; *) _wpw=$2 ;; esac
            echo "$(tl '%s on the %s half' "$_wpn" "$_wpw")" ;;
        min) _wpr=$( REFUSE_AS=window; layout_window min "$1" ) || { echo "${_wpr#spark-shell window: }"; return 1; }
            echo "$(tl '%s on the pad' "$_wpn")" ;;
    esac
    [ "$2" = full ] || [ "$(win_aside)" != "$1" ] || : > "$SPARK_SHELL_ASIDE"   # placed: it stays so
}
win_capture() {   # win_capture WHAT [ID] -> the picture's name
    wm_on "app_id=\"$PANEL_APP\"" "move scratchpad" >/dev/null 2>&1 || :
    _wcb=''
    if [ -n "${2:-}" ]; then
        _wcb=$(wm_workspaces | jq -r '.[] | select(.focused) | if .num > 0 then "number \(.num)" else "\"\(.name)\"" end')
        wm_on "con_id=$2" "focus" >/dev/null 2>&1 || :
    fi
    _wcr=0; _wco=$(layout_capture "$1" --wait 1 2>&1) || _wcr=$?
    [ -z "$_wcb" ] || wm_send "workspace $_wcb" >/dev/null 2>&1 || :
    wm_on "app_id=\"$PANEL_APP\"" "scratchpad show" >/dev/null 2>&1 || :
    [ "$_wcr" -eq 0 ] || { printf '%s\n' "${_wco#spark-shell *: }"; return 1; }
    _wcn=${_wco%%,*}; _wcn=${_wcn##*/}
    case $_wco in *clipboard*) echo "$(tl '%s %s on the clipboard' "$_wcn" "$PANEL_SEP")" ;; *) echo "$_wcn" ;; esac
}
win_labels() { if [ -n "${WIN_LABELS_READ:-}" ]; then cat "$TMP/win.labels"; else win_label; fi; }   # -> win_label's lines, read once
win_named() {   # win_named ID|WORDS -> its ID
    win_labels | awk -F '\t' -v w="$(panel_lower "$1")" '
        $2 == w { exact=$2; ne++ }
        w != "" && index(tolower($1),w) { matchid=$2; nm++ }
        END { if (ne == 1) print exact; else if (w ~ /^[0-9]+$/) exit 1; else if (nm == 1) print matchid; else exit 1 }'
}
win_rows() {   # LABEL<tab>ID lines -> APP<tab>ID<tab>TITLE
    awk -F '\t' 'BEGIN { OFS = "\t" } {
        l = $1; a = l; t = ""
        n = split(": | - | \342\200\224 ", seps, "|")
        best = 0; for (k = 1; k <= n; k++) { p = index(l, seps[k]); if (p > 0 && (best == 0 || p < best)) { best = p; s = seps[k] } }
        if (best > 0) { a = substr(l, 1, best - 1); t = substr(l, best + length(s)) }
        for (k = 1; k <= n; k++) { p = 0; r = t; while ((q = index(r, seps[k])) > 0) { p += q + length(seps[k]) - 1; r = substr(r, q + length(seps[k])) }
            if (p > 0 && index(tolower(r), tolower(a)) > 0) t = substr(t, 1, p - length(seps[k])) }
        gsub(/\|/, "/", t); if (NF > 2) print a, $2, $3, t; else print a, $2, t }'
}
win_name_of() { win_labels | win_rows | awk -F '\t' -v i="$1" '$2 == i { print $1; exit }'; }   # win_name_of ID -> its app's name
win_change() {   # win_change focus|close ID -> one line
    _wc_name=$(win_name_of "$2"); [ -n "$_wc_name" ] || { echo "$(tl 'that window is no longer open')"; return 1; }
    _wc_cmd=focus; [ "$1" != close ] || _wc_cmd='kill'
    wm_on "con_id=$2" "$_wc_cmd" >/dev/null 2>&1 || { echo "$(tl '%s did not %s' "$_wc_name" "$1")"; return 1; }
    # a close is the app's: 50 ms a try, 2 s at most
    _wc_tries=0; _wc_ok=''
    while :; do
        _wc_rc=0; wm_tree | jq -e --argjson id "$2" --arg action "$1" '
            if type != "object" or .type != "root" or (.nodes | type) != "array" then error("no tree")
            else [.. | objects | select(.id? == $id)] | if $action == "close" then length == 0 else any(.[]; .focused == true) end end' >/dev/null 2>&1 || _wc_rc=$?
        [ "$_wc_rc" -ne 0 ] || { _wc_ok=1; break; }
        [ "$_wc_rc" -eq 1 ] && [ "$1" = close ] && [ "$_wc_tries" -lt 40 ] || break   # only a close reads again
        sleep 0.05; _wc_tries=$((_wc_tries + 1))
    done
    [ "$1" != close ] || { rm -f "$(win_closed_file "$2")"; [ -n "$_wc_ok" ] || (umask 077; : > "$(win_closed_file "$2")"); }   # the window a close left: its row offers end
    [ -n "$_wc_ok" ] || { if [ "$1" = close ]; then echo "$(tl '%s did not close: it may be asking something, look at its window' "$_wc_name")"; else echo "$(tl '%s was requested, but the window state did not confirm it; check the window before trying again' "$1")"; fi; return 1; }
    if [ "$1" = close ]; then echo "$_wc_name closed"; else : > "$TMP/opened"; echo "$(tl '%s in front' "$_wc_name")"; fi
    [ -z "${PROVIDE_EFFECT:-}" ] || jq -cn --arg id "$2" --arg title "$_wc_name" --arg operation "$1" \
        '{kind:"window", id:$id, title:$title, operation:$operation}' > "$TMP/action.effect"
}
# a window that did not close: its row offers to end the program behind it, then to force it, System's own end and
# force (src/system.sh) with every refusal of theirs. The program is the window's process as sway names it; a window
# with none, or whose process is one of the desktop's own (the terminal behind every one of its windows, Xwayland for
# an X window that names no process), is refused: nothing says which program it is
win_closed_file() { system_kept "closed.$1"; }   # win_closed_file ID -> the record of a close that left window ID
win_left_map() {   # -> {"ID": "PROGRAM"} of the windows a close left that are open still and whose program end may take; a
    # record of a window that went is taken away
    _wlm='{}'
    for _wlf in "$(system_kept closed.)"*; do
        [ -e "$_wlf" ] || continue
        _wli=${_wlf##*.}
        case $_wli in ''|*[!0-9]*) rm -f "$_wlf"; continue ;; esac
        wm_tree | jq -e --arg id "$_wli" 'any(.. | objects; (.id? | tostring) == $id)' >/dev/null 2>&1 || { rm -f "$_wlf"; continue; }
        win_end_gate end "$_wli" >/dev/null 2>&1 && _wlp=$(win_program "$_wli") || continue
        _wlm=$(printf '%s' "$_wlm" | jq -c --arg i "$_wli" --arg p "$_wlp" '. + {($i): $p}')
    done
    printf '%s\n' "$_wlm"
}
win_program() {   # win_program ID -> the program behind that window; false where it cannot be told
    _wpp=$(wm_tree | jq -r --arg id "$1" '[.. | objects | select((.id? | tostring) == $id) | .pid // 0][0] // 0' 2>/dev/null) || return 1
    case $_wpp in ''|0|*[!0-9]*) return 1 ;; esac
    _wpn=$(python3 -I "$REPO/lib/running.py" name "$BAR_PROC" "$_wpp" 2>/dev/null) && [ -n "$_wpn" ] || return 1
    case " $SYSTEM_KEEP " in *" $_wpn "*) return 1 ;; esac
    printf '%s\n' "$_wpn"
}
win_end_gate() {   # win_end_gate end|force ID -> ID as the step takes it, or why not and 1
    [ -n "$2" ] && [ -e "$(win_closed_file "$2")" ] || { echo "$(tl 'end is for a window that did not close: close it first')"; return 1; }
    _weg=$(win_program "$2") || { echo "$(tl 'which program this window is cannot be told, so it is not ended here: look in System, running')"; return 1; }
    _wer=$(system_gate "$1" "$_weg") || { printf '%s\n' "$_wer"; return 1; }
    printf '%s\n' "$2"
}
win_end() {   # win_end end|force ID -> System's line for the program behind the window
    _wen=$(win_program "$2") || { echo "$(tl 'which program this window is cannot be told, so it is not ended here: look in System, running')"; return 1; }
    system_act "$1" "$_wen" || return 1
    rm -f "$(win_closed_file "$2")"
}
layout_windows_all() { wm_tree | jq '[.. | objects | select(.pid? != null)] | length' 2>/dev/null || echo 0; }   # -> how many windows
panel_layout_save() {   # panel_layout_save NAME -> this workspace, as a layout
    wm_up || { echo "$(tl 'saving what is open needs the desktop')"; return 1; }
    [ -n "$1" ] || { echo "$(tl 'a name for it')"; return 1; }
    wm_tree | jq -r '.. | objects | select(.type? == "workspace" and (.. | objects | select(.focused? == true)) != null) | .. | objects | select(.app_id? != null or .window_properties? != null) | "\(.app_id // .window_properties.class)\t\(.pid // 0)"' > "$TMP/open" 2>/dev/null
    [ -s "$TMP/open" ] || { echo "$(tl 'nothing is open on this workspace')"; return 1; }
    panel_apps_known > "$TMP/known"
    ps -eo pid=,ppid=,comm= > "$TMP/ps" 2>/dev/null || : > "$TMP/ps"
    # a terminal's app: its first child, else shell
    awk -v me="$PANEL_APP" -v tab="$TAB" -v tn="$TERM_NAME" '
        FILENAME == ARGV[1] { c = $0; sub(/^ *[0-9]+ +[0-9]+ +/, "", c); sub(/.*\//, "", c); if (!($2 in kid)) kid[$2] = c; next }
        FILENAME == ARGV[2] { w = tolower($0); if (!(w in known)) known[w] = $0; next }
        { split($0, f, tab); if (f[1] == me) next
          a = f[1]; if (a == tn) { a = (f[2] in kid) ? kid[f[2]] : ""; if (a ~ /^(sh|bash|zsh|dash|fish)?$/) a = "shell" }
          w = tolower(a); if (w in known) a = known[w]
          if (a != "") print a }' "$TMP/ps" "$TMP/known" "$TMP/open" > "$TMP/open.apps"
    [ -s "$TMP/open.apps" ] || { echo "$(tl 'nothing is open on this workspace')"; return 1; }
    _name=$(layout_name_of "$1"); [ -n "$_name" ] || { echo "$(tl 'a name for it, in letters')"; return 1; }
    [ ! -e "$LAYOUTS_DIR/$_name" ] || { echo "$(tl '%s is a layout already: rename it, or delete it first' "$_name")"; return 1; }   # never over a layout: no yes needed
    mkdir -p "$LAYOUTS_DIR" 2>/dev/null || { echo "$(tl 'could not save %s' "$_name")"; return 1; }
    write_whole "$LAYOUTS_DIR/$_name" jq -R -s --arg w "$1" --arg why "$(tl 'saved %s' "$(lang_date '%e %b %Y' | sed 's/^ *//')")" --arg ar "$(win_now)" 'split("\n") | map(select(. != "")) | {words: $w, why: $why, main: {app: .[0]}, side: [.[1:][] | {app: .}]} + (if $ar == "split" then {} else {arrange: $ar} end)' "$TMP/open.apps" \
        || { echo "$(tl 'could not save %s' "$_name")"; return 1; }   # no set -e here: the panel runs its acts under an if
    echo "saved $_name: $(paste -sd, "$TMP/open.apps" | sed 's/,/, /g')"
}
panel_undo() {   # retain uncompleted inverses; failure stops the recovery plan
    panel_dir
    locked "$PANEL_CACHE/undo.lock" undo 5 panel_undo_locked & CALL_WORKER=$!
    _undo_rc=0; wait "$CALL_WORKER" || _undo_rc=$?; CALL_WORKER=''
    return "$_undo_rc"
}
panel_undo_locked() {
    [ -s "$PANEL_CACHE/undo" ] || { echo "$(tl 'nothing to undo')"; return 1; }
    cp "$PANEL_CACHE/undo" "$TMP/undo" || return 1
    : > "$TMP/undo.calls"
    # A journal is persisted data, never authority or executable shell.
    # Validate every inverse before changing anything, including old journals.
    while IFS="$TAB" read -r pg step _; do
        panel_undo_call "$pg" "$step" >> "$TMP/undo.calls" || return 1
    done < "$TMP/undo"
    WANT_JOURNAL=off
    while IFS= read -r step; do
        _un=$(printf '%s' "$step" | jq -r .name); _ua=$(printf '%s' "$step" | jq -c .arguments)
        tool_spec "$_un" || return 1
        if _l=$(want_undo_call "$_ts" "$_un" "$_ua" 2>&1); then _urc=0; else _urc=$?; fi
        if [ "$_urc" -ne 0 ]; then
            printf '%s %s\n' "$PANEL_CROSS" "$_l"
            return "$_urc"
        fi
        printf '%s %s\n' "$PANEL_TICK" "$_l"
        write_whole "$PANEL_CACHE/undo" sed '1d' "$PANEL_CACHE/undo" || { echo "$(tl 'recovery ran, but its journal could not be updated')"; return 1; }
    done < "$TMP/undo.calls"
    rm -f "$PANEL_CACHE/undo" "$TMP/network.undo" "$TMP/sound.undo" "$TMP/screen.undo"
}
panel_undo_call() (   # SECTION STEP -> one validated, unprivileged tool call
    if [ "$1" = @tool ]; then _uc=$2
    elif action_tool "$1" "$2"; then _uc=$(tool_call_json "$_tool" "$_tv") || exit 1
    else echo "$(tl 'the undo journal names an unavailable operation; no recovery was started')" >&2; exit 1; fi
    printf '%s' "$_uc" | jq -e 'type=="object" and (.name|type)=="string" and (.arguments|type)=="object" and (keys- ["name","arguments"] | length)==0' >/dev/null 2>&1 \
        || { echo "$(tl 'the undo journal contains an invalid call; no recovery was started')" >&2; exit 1; }
    _un=$(printf '%s' "$_uc" | jq -r .name)
    { [ "$_un" != undo_all ] && tool_spec "$_un"; } || { echo "$(tl 'the undo journal names an unavailable operation; no recovery was started')" >&2; exit 1; }
    _ua=$(printf '%s' "$_uc" | jq -c .arguments)
    case $_th in *p*) echo "$(tl 'recovery requires local human authorization; use the native action')" >&2; exit 1 ;; esac
    if [ -n "$_tq" ] && printf '%s' "$_ua" | jq -e --arg k "$_tq" 'has($k)' >/dev/null; then
        echo "$(tl 'recovery cannot take credentials from a journal')" >&2; exit 1
    fi
    _ub=$(tool_args_bad "$_ua") || exit 1
    [ -z "$_ub" ] || { echo "$(tl 'the undo journal has invalid arguments; no recovery was started')" >&2; exit 1; }
    printf '%s\n' "$_uc"
)
