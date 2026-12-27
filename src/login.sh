# shellcheck extended-analysis=false
# the gsettings color-scheme is yours: put back only while spark-shell's
# sets: DEVICE_REFRESH GREETD_CONF GREETD_GREETER_PAM GREETD_PAM LOGIN_ETC LOGIN_FILES LOGIN_FONTS LOGIN_ICONS LOGIN_KEYRING_MARK LOGIN_LANGS LOGIN_LIB LOGIN_LOCALE LOGIN_LOCALE_MARK LOGIN_MARK LOGIN_SCREEN_LINES LOGIN_STATE LOGIN_SUDOERS LOGIN_SV OLD_GREETD_CONF OLD_GREETD_DIRS OLD_GREETD_FILES TEXT_LOGIN_DROPIN TEXT_LOGIN_UNIT
# reads: DIALOG_BIN DISTRO FACES_OTHER FAMILIES_SAID MODE NEON_STYLES NL OS POINTER_DIR POINTER_THEMES QUIET_MARK RENDERED REPO ROOT SCREENS_CONF SOUND_CONF SOUND_SV SPARK_CONFIG_DIR STATE_DIR TERM_LOGIN_CONF THUMB_DIR TMP WM_LOGIN_CONF WM_NAME
# last value still holds; an outside change takes it back
portal_ready() {
    [ "$OS" != Darwin ] && notify_bus && command -v gsettings >/dev/null 2>&1 &&
        gsettings list-keys org.gnome.desktop.interface 2>/dev/null | grep -qx color-scheme
}
portal_look() (
    [ "$MODE" = apply ] && [ "$DESKTOP" = sway ] && portal_ready || exit 0
    wanted="'prefer-light'"; ! theme_is_dark || wanted="'prefer-dark'"
    current=$(gsettings get org.gnome.desktop.interface color-scheme 2>/dev/null) || exit 0
    [ "$current" != "$wanted" ] || exit 0
    saved=$STATE_DIR/portal-color-scheme
    prior=$current
    if [ -f "$saved" ] && [ "$(sed -n 2p "$saved")" = "$current" ]; then prior=$(sed -n 1p "$saved"); fi
    if gsettings set org.gnome.desktop.interface color-scheme "$wanted" 2>/dev/null; then
        mkdir_private "$STATE_DIR"
        (umask 077; printf '%s\n%s\n' "$prior" "$wanted" > "$saved")
    fi
)
portal_off() (
    [ "$MODE" = apply ] && [ -f "$STATE_DIR/portal-color-scheme" ] || exit 0
    portal_ready || exit 0
    saved=$STATE_DIR/portal-color-scheme
    current=$(gsettings get org.gnome.desktop.interface color-scheme 2>/dev/null) || exit 0
    if [ "$current" = "$(sed -n 2p "$saved")" ]; then
        gsettings set org.gnome.desktop.interface color-scheme "$(sed -n 1p "$saved")" 2>/dev/null || exit 0
    fi
    rm -f "$saved"
)
layout_portals() {
    [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ] || refuse "$(tl 'portals need the sway desktop')"
    [ -n "${WAYLAND_DISPLAY:-}" ] && notify_bus || refuse "$(tl 'portals need the running desktop and its session bus')"
    command -v dbus-update-activation-environment >/dev/null 2>&1 || refuse "$(tl 'the desktop bus tools are missing (spark-shell on desktop)')"
    XDG_CURRENT_DESKTOP=$WM_NAME; export XDG_CURRENT_DESKTOP
    dbus-update-activation-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP "$(wm_env_name)" || return 1
    if command -v systemctl >/dev/null 2>&1; then
        systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP "$(wm_env_name)" 2>/dev/null || :
    fi
    theme_load
    portal_look
    lang_session   # the language for what home and the bus start
    mozilla_hand_back >/dev/null 2>&1 || :   # what an app open at on or update kept: it is closed now
    vault_session   # the keyring answers on this session's bus too
    # the network drives saved to connect at login, from the keyring, in a process of their own: the network may come up late
    if ! netdrive_due; then :
    else apart "$REPO/spark-shell" desktop storage --login </dev/null >/dev/null 2>&1 & fi
    echo "$(tl 'the desktop portal environment is ready')"
}
portal_check() {
    missing=''
    for package in xdg-desktop-portal xdg-desktop-portal-wlr xdg-desktop-portal-gtk gsettings-desktop-schemas; do
        pkg_installed "$package" || missing="$missing $package"
    done
    if [ -n "$missing" ]; then chk portals warn "not installed:$missing" "spark-shell on desktop"; return; fi
    if ! command -v dbus-update-activation-environment >/dev/null 2>&1 || ! command -v gsettings >/dev/null 2>&1; then
        chk portals warn "the desktop bus or settings tools are missing" "spark-shell on desktop"
    elif [ -n "${WAYLAND_DISPLAY:-}" ] && ! notify_bus; then
        chk portals warn "the desktop has no session bus" "log out and in again"
    elif [ ! -f "$(wm_portals_conf)" ]; then
        chk portals warn "the desktop portal choices are missing" "spark-shell on desktop"
    else chk portals ok "native settings and file picker via gtk, screen sharing via wlr"; fi
}

notify_check() {   # the notify row of check, on a desktop machine
    if ! notify_here; then chk notify warn "python3 or dbus-send is not installed, so no notification shows" "spark-shell on desktop"
    elif ! command -v notify-send >/dev/null 2>&1; then chk notify warn "notify-send is not installed, so a reminder or a drive plugged in says nothing" "spark-shell on desktop"
    elif [ -z "${WAYLAND_DISPLAY:-}" ]; then chk notify ok "the notifications show on the desktop"
    elif ! notify_bus; then chk notify warn "$(in_english notify_why)" "log out and in again"
    elif ! python3 -I -c 'import dbus, dbus.service, gi' 2>/dev/null; then chk notify warn "python3 has no dbus or gobject module, so no notification shows" "spark-shell on desktop"
    elif [ -n "$(notify_other)" ]; then chk notify warn "$(in_english notify_why)" "end it, and spark-shell's own show at the next one"
    else _nw=''; ! notify_dnd || _nw=', do not disturb on'
        if notify_pid >/dev/null && ! notify_draws; then _nw="$_nw, in home's list alone: no spark-bar draws them here"; fi
        chk notify ok "the notifications show$_nw"; fi
}
storage_check() {   # the storage row of check
    if ! udisks_here; then chk storage warn "udisks2 is not installed, so no drive shows" "spark-shell on desktop"
    elif [ "$(init_shape)" = runit ] && [ ! -s "$STATE_DIR/storage.polkit" ]; then chk storage warn "with no logind, a drive mounts only with the polkit rule" "spark-shell on desktop"
    else chk storage ok "udisks2 mounts and ejects drives for you"; fi
}
power_check() {   # the power row of check
    if [ -z "$(power_tool)" ]; then chk power warn "$(in_english power_why)" "spark-shell on desktop"
    elif power_sleep_here && [ -e "$STATE_DIR/power.sleep" ] && ! power_sleep_written; then chk power warn "the hooks that lock around a suspend are not as spark-shell writes them" "spark-shell on desktop"
    elif power_sleeps; then chk power ok "lock, log out, suspend, restart and shut down from the dialog"
    else chk power ok "lock, log out, restart and shut down from the dialog (this machine cannot suspend)"; fi
}
sound_check() {   # the sound rows of check, on a desktop machine
    if snd_chip_silent; then _scw=$(in_english snd_firmware_why); chk sound warn "${_scw%%"$NL"*}" "${_scw#*"$NL"}"; fi
    if ! command -v pipewire >/dev/null 2>&1; then
        case $(snd_tool) in
            '') chk sound warn "no audio system" "spark-shell on desktop" ;;
            pactl) chk sound warn "PipeWire is not installed: the bar reads PulseAudio" "spark-shell on desktop" ;;
            *) chk sound warn "PipeWire is not installed: the bar reads plain ALSA" "spark-shell on desktop" ;;
        esac
        return 0
    fi
    if [ "$(snd_tool)" = wpctl ]; then chk sound ok "PipeWire runs from $(sound_from): out $(wp_default Sinks | grep . || echo none), mic $(wp_default Sources | grep . || echo none)"
    elif [ "$(init_shape)" = runit ] && sound_svc_up; then chk sound warn "PipeWire runs from boot, and does not answer" "tail $STATE_DIR/log/sound/current"
    elif [ "$(init_shape)" != systemd ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then chk sound ok "PipeWire starts with the desktop"
    else chk sound warn "PipeWire does not answer" "leave the desktop and log in again"; fi
    if [ "$(init_shape)" = runit ] && [ ! -e "$SOUND_SV" ] && [ ! -L "$SOUND_SV" ] && [ -z "$(sound_svc_why)" ]; then
        chk sound warn "PipeWire starts with the desktop, so a console has no sound" "spark-shell on desktop"
    elif sound_svc_ours; then
        sound_svc_render; _f=$(sound_svc_differ)
        [ -z "$_f" ] || chk sound warn "$SOUND_SV is out of date:$_f" "spark-shell on desktop"
    fi
    _miss=$(sound_links_missing)
    [ -z "$_miss" ] || chk sound warn "ALSA programs skip PipeWire: /$SOUND_CONF lacks$_miss" "spark-shell on desktop"
    ! sound_group_needed || in_group audio "$(id -un)" || chk sound warn "$(id -un) is not in the audio group, so the sound devices stay closed" "spark-shell on desktop"
    if _tf=$(al_theirs); then chk sound warn "$(in_english al_theirs_said "$_tf"), so ALSA programs that use it skip PipeWire" "take the default out of it"; fi
    if pgrep -x bluealsa >/dev/null 2>&1 || pgrep -x bluealsad >/dev/null 2>&1; then chk sound warn "bluez-alsa runs beside PipeWire, and only one of them can offer Bluetooth sound" "turn one of them off"; fi
    return 0
}

# the old login screen (greetd with tuigreet, systemd): on and off hand
# tty1 back to getty for the next boot where spark-shell's files for it
# remain, never stopping greetd live (that would end this session)
OLD_GREETD_CONF=etc/greetd/config.toml
OLD_GREETD_FILES="etc/greetd/spark-shell/desktop.desktop etc/greetd/spark-shell/console.desktop etc/systemd/system/greetd.service.d/spark-shell.conf"
OLD_GREETD_DIRS="etc/greetd/spark-shell etc/systemd/system/greetd.service.d"
unit_enabled() { systemctl is-enabled "$1" >/dev/null 2>&1; }
old_greetd_here() { grep -q 'rendered by spark-shell from templates/etc/greetd' "$ROOT/$OLD_GREETD_CONF" 2>/dev/null || [ -e "$ROOT/$OLD_GREETD_CONF.spark-orig" ]; }
old_greetd_off() {
    [ "$OS" != Darwin ] && old_greetd_here || return 0
    need login "the normal console login on tty1 from the next boot: the login screen turned off, its files removed (sudo)" || return 0
    sudo_deferred login "spark-shell on" && return 0
    if ! root_can; then row todo login "the old login screen stays -- spark-shell on at a terminal (sudo once)"; acting=0; return 0; fi
    root_sudo_once "the login screen on tty1" || { row todo login "sudo refused -- spark-shell on at a terminal (sudo once)"; acting=0; return 0; }
    # getty first: tty1 never loses its login
    if root_do systemctl enable getty@tty1.service >/dev/null 2>&1; then root_turned getty@tty1.service on; fi
    if root_do systemctl disable greetd.service >/dev/null 2>&1; then root_turned greetd.service off; fi
    conf=$ROOT/$OLD_GREETD_CONF
    if [ -e "$conf.spark-orig" ]; then root_do mv "$conf.spark-orig" "$conf"
    else root_do rm -f "$conf"; fi
    for rel in $OLD_GREETD_FILES; do [ ! -e "$ROOT/$rel" ] || root_do rm -f "$ROOT/$rel"; done
    for d in $OLD_GREETD_DIRS; do [ -d "$ROOT/$d" ] && root_do rmdir "$ROOT/$d" 2>/dev/null || true; done
    root_do systemctl daemon-reload >/dev/null 2>&1 || true
    root_removed
    ok login "the normal console login is back on tty1 from the next boot: the login screen is off, its packages stay"
}

# the login screen (LOGIN=yes): greetd on tty1 runs sway as its own
# account with one window, `spark-dialog login`. Its files are root's
# (LOGIN_ETC, LOGIN_LIB, greetd's config.toml, the package's own kept as
# .spark-shell-orig). tty1 changes hands at the next boot, never under a
# running login: systemd enables greetd, Void runs login-boot from
# /etc/rc.local with a sudoers file for reboot and poweroff only
LOGIN_ETC=etc/spark-shell/login
LOGIN_LIB=usr/local/lib/spark-shell
LOGIN_ICONS=usr/share/icons   # the spark pointer for the login screen's account, a copy of the two themes
LOGIN_FONTS=usr/share/fonts/spark-shell   # Monaspace Neon for the login screen's account, a copy of the four faces spark-shell installed
GREETD_CONF=etc/greetd/config.toml
# a login screen that fails for good leaves a text login on tty1, never a black screen: on systemd a unit of ours that greetd's
# OnFailure= starts (a drop-in of ours: 5 starts in 120 s, then failed); on Void a service folder of ours that login-boot links
# in place of the package's greetd, whose run starts greetd and after 5 short ends agetty. Never getty@tty1 (a person's drop-in
# there may log in without a password), never the distro's greetd.service or /etc/sv/greetd
TEXT_LOGIN_UNIT=etc/systemd/system/spark-shell-text-login.service
TEXT_LOGIN_DROPIN=etc/systemd/system/greetd.service.d/spark-shell-text-login.conf
LOGIN_SV=etc/sv/spark-shell-login
LOGIN_SUDOERS=etc/sudoers.d/spark-shell-login
LOGIN_MARK=' #spark-shell-login#'
LOGIN_LANGS=''   # the catalogs, beside the screen's files: it speaks the system's language (device_lang)
for _llp in "${REPO:-.}"/lang/*.po; do [ ! -f "$_llp" ] || LOGIN_LANGS="$LOGIN_LANGS ${_llp##*/}"; done
LOGIN_FILES="session window run device keyboard layout apply.py $WM_LOGIN_CONF $TERM_LOGIN_CONF screens.conf recover.jq lost owner$LOGIN_LANGS"
LOGIN_STATE=var/lib/spark-shell-login   # the login screen's own folder, its account's alone (a folder of its own: /var/lib/spark-shell is root's): the account that signed in last
login_wanted() { [ -z "$(login_na)" ] && [ "$LOGIN" = yes ]; }
# the login screen follows the account that set it up (#513): its name is the one line of owner, beside the files. Read as
# data: anything but one account name reads as no record, and the next on of an account with LOGIN=yes writes its own
login_owner() {   # -> the account the owner record names, or nothing
    _low=$(head -c 64 "$ROOT/$LOGIN_ETC/owner" 2>/dev/null) || _low=''
    case $_low in ''|-*|*[!A-Za-z0-9._-]*) return 0 ;; esac
    [ "${#_low}" -le 32 ] || return 0
    id -u "$_low" >/dev/null 2>&1 || return 0   # an account no longer here owns nothing: the next one to set it up does
    printf '%s' "$_low"
}
login_mine() { _lom=$(login_owner); [ -z "$_lom" ] || [ "$_lom" = "$(id -un)" ]; }   # the font, text size and screens of the login screen are this account's to write
# the login screen's layout record, layout: us where the screen was installed before it read the system's layout (its folder
# there, no record), so no update changes what keys type at its password box; system on a new install. Root's, read as data
login_layout() {   # -> us or system
    _lly=$(head -c 16 "$ROOT/$LOGIN_ETC/layout" 2>/dev/null) || _lly=''
    case $_lly in us|system) printf '%s\n' "$_lly"; return 0 ;; esac
    if [ -d "$ROOT/$LOGIN_ETC" ]; then echo us; else echo system; fi
}
login_layout_said() {   # -> the layout a new screen's card will type, as the card names it: keyboard br
    _lls=us
    if keyboard_system "$ROOT$(kb_file)" "${SPARK_SHELL_XKB_LST:-/usr/share/X11/xkb/rules/evdev.lst}"; then
        _lls=${KB_SYS_LAYOUT%%,*}; _llv=${KB_SYS_VARIANT%%,*}; [ -z "$_llv" ] || _lls="$_lls+$_llv"
    fi
    printf '%s %s\n' "$(tl 'keyboard')" "$_lls"
}
login_rec() { [ -e "$ROOT/$LOGIN_ETC/$1" ]; }                       # login_rec NAME -- a record of a change spark-shell made
login_record() { root_do touch "$ROOT/$LOGIN_ETC/$1"; }
login_unrecord() { root_do rm -f "$ROOT/$LOGIN_ETC/$1"; }
login_line() { printf '[ -x /%s/login-boot ] && /%s/login-boot' "$LOGIN_LIB" "$LOGIN_LIB"; }   # the rc.local line (runit)
login_down() {   # -> the down file of the service login-boot would link (ours, or an older install's greetd), when there: runit starts neither, and login-boot gives tty1 its getty back
    _ldf=etc/sv/greetd/down; [ ! -x "$ROOT/etc/sv/spark-shell-login/run" ] || _ldf=etc/sv/spark-shell-login/down
    [ ! -e "$ROOT/$_ldf" ] || echo "$_ldf"
}
greetd_here() { [ -e "$ROOT/usr/bin/greetd" ] || [ -e "$ROOT/usr/sbin/greetd" ]; }
greetd_live() { pgrep -x greetd >/dev/null 2>&1; }
greetd_ours() { grep -q 'rendered by spark-shell from templates/login/config.toml' "$ROOT/$GREETD_CONF" 2>/dev/null; }
login_account_here() { awk -F: -v u="$LOGIN_ACCOUNT" '$1 == u { f = 1 } END { exit !f }' "$ROOT/etc/passwd" 2>/dev/null; }
login_screen_traces() { [ -d "$ROOT/$LOGIN_ETC" ] || greetd_ours || [ -e "$ROOT/$GREETD_CONF.spark-shell-orig" ] || [ -n "$(marked "$ROOT/etc/rc.local" "$LOGIN_MARK")" ]; }
login_switched() {   # does the login screen take tty1 at boot?
    if [ "$(init_shape)" = systemd ]; then unit_enabled greetd.service && ! unit_enabled getty@tty1.service
    else [ "$(cat "$ROOT/$LOGIN_ETC/boot" 2>/dev/null)" = on ] && [ "$(marked "$ROOT/etc/rc.local" "$LOGIN_MARK")" = "$(login_line)" ]; fi
}
login_port() {   # -> spark's port for the screen's spark row, or nothing without spark
    [ -n "$(spark_bin)" ] || return 0
    _p=$(sed -n 's/^SPARK_PORT=//p' "$SPARK_CONFIG_DIR/spark.env" 2>/dev/null | tail -1 | tr -d "\"'")
    case $_p in ''|*[!0-9]*) _p=8080 ;; esac
    printf '%s' "$_p"
}
login_render() {   # -> the screen's files in $TMP/login, from template/login in the palette
    mkdir -p "$TMP/login"
    if [ "$(init_shape)" = systemd ]; then _pw=' --restart "/usr/bin/systemctl reboot" --shutdown "/usr/bin/systemctl poweroff"'
    else _pw=' --restart "/usr/bin/sudo -n /usr/bin/reboot" --shutdown "/usr/bin/sudo -n /usr/bin/poweroff"'; fi
    _p=$(login_port); [ -z "$_p" ] || _pw="$_pw --spark-port $_p"
    _pw=" --last /$LOGIN_STATE/last$_pw"   # the card is for the account that signed in last; Tab types another
    _d=off; ! desktop_wanted || _d=on
    # what root runs or reads takes these two alone: no line of the look's script is run over it
    _lrs="s|@LOGIN_ETC@|$LOGIN_ETC|g${NL}s|@LOGIN_ACCOUNT@|$(esc "$LOGIN_ACCOUNT")|g"
    _le="$EXPR${NL}$_lrs${NL}s|@LOGIN_LIB@|$LOGIN_LIB|g"
    _le="$_le${NL}s|@LOGIN_DESKTOP@|$_d|g${NL}s|@LOGIN_ARGS@|$(esc "$_pw")|g${NL}s|@PANEL_MUTED@|$PANEL_MUTED|g${NL}s|@KEYBOARD_FILE@|$(kb_file)|g"
    # sway before 1.10 clears an empty screen in gray: the window's lines marked for it stay there alone (a black ground until the card)
    if login_sway_old; then _le="$_le${NL}s| #@OLD_SWAY@\$||${NL}s|@LOGIN_BLACK@|000000|g"; else _le="$_le${NL}/ #@OLD_SWAY@\$/d"; fi   # black: the boot's, no palette slot
    for f in $LOGIN_FILES config.toml sudoers login-boot text-login.service text-login.conf sv-run sv-finish; do
        if [ "$f" = screens.conf ]; then login_screens > "$TMP/login/$f"; continue; fi   # no template: the lines of your screens.conf
        if [ "$f" = lost ]; then login_lost > "$TMP/login/$f"; continue; fi   # nor here: words, in your language
        if [ "$f" = layout ]; then login_layout > "$TMP/login/$f"; continue; fi
        if [ "$f" = owner ]; then _lro=$(login_owner); printf '%s\n' "${_lro:-$(id -un)}" > "$TMP/login/$f"; continue; fi
        case $f in device|keyboard|apply.py) cp "$REPO/template/login/$f" "$TMP/login/$f"; continue ;; *.po) cp "$REPO/lang/$f" "$TMP/login/$f"; continue ;; config.toml|sudoers|login-boot|text-login.*|sv-*) _lsc=$_lrs ;; *) _lsc=$_le ;; esac
        render_sed "$_lsc" "$REPO/template/login/$f" > "$TMP/login/$f"
        if grep -q '@[A-Z_0-9]*@' "$TMP/login/$f"; then
            printf 'spark-shell: template/login/%s: unrendered placeholder: %s\n' "$f" "$(grep -o '@[A-Z_0-9]*@' "$TMP/login/$f" | head -1)" >&2
            exit 1
        fi
    done
    login_mine || login_keep
}
login_sway_old() {   # -> true when this sway is older than 1.10: it clears an empty screen in gray (#404040), newer ones in black
    _lsv=$("$ROOT/usr/bin/sway" --version 2>/dev/null) || return 1   # the login screen's sway: /usr/bin's on every system
    _lsv=$(printf '%s\n' "$_lsv" | sed -n 's/^sway version \([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p' | head -1)
    [ -n "$_lsv" ] || return 1   # not read: no line
    [ "${_lsv% *}" -lt 1 ] || { [ "${_lsv% *}" -eq 1 ] && [ "${_lsv#* }" -lt 10 ]; }
}
login_keep() {   # another account set the login screen up: its font, text size and screens stay as the files have them
    _lkf=$(grep -m1 '^font=' "$ROOT/$LOGIN_ETC/$TERM_LOGIN_CONF" 2>/dev/null) || _lkf=''
    if [ -n "$_lkf" ]; then
        LKF=$_lkf awk '/^font=/ && !d { print ENVIRON["LKF"]; d = 1; next } { print }' "$TMP/login/$TERM_LOGIN_CONF" > "$TMP/login/kept" && mv "$TMP/login/kept" "$TMP/login/$TERM_LOGIN_CONF"
    fi
    [ ! -f "$ROOT/$LOGIN_ETC/screens.conf" ] || cp "$ROOT/$LOGIN_ETC/screens.conf" "$TMP/login/screens.conf"
}
# the screens' lines, word for word as spark-shell writes them in your screens.conf: the login account's sway takes no
# other line of that file, so nothing written there by hand or by a monitor's name reaches it
LOGIN_SCREEN_LINES='^(output "[A-Za-z0-9 ._:()+/,-]{1,120}" (scale [0-9]+([.][0-9]+)?|mode [0-9]{2,5}x[0-9]{2,5}(@[0-9.]{1,9}Hz)?|position -?[0-9]{1,5} -?[0-9]{1,5}|transform (normal|90|180|270)|enable|disable)|workspace 1 output "[A-Za-z0-9 ._:()+/,-]{1,120}"|input "[A-Za-z0-9._:()+/,-]{1,120}" map_to_output "[A-Za-z0-9 ._:()+/,-]{1,120}")$'
login_screens() {   # -> the login screen's screens.conf: the screens sit and turn as the desktop's do, the main one too (its form goes there)
    echo '# rendered by spark-shell from your screens.conf -- the screens as the desktop has them; spark-shell off login removes it'
    [ ! -f "$SCREENS_CONF" ] || grep -E "$LOGIN_SCREEN_LINES" "$SCREENS_CONF" || :
}
login_screens_meant() {   # < a login screens.conf -> the lines its sway acts on: no comment, and no lone screen's place at 0 0, where sway puts one screen itself
    grep -v '^#' | awk '{ l[NR] = $0 } END { if (NR == 1 && l[1] ~ /^output "[^"]*" position 0 0$/) exit; for (i = 1; i <= NR; i++) print l[i] }'
}
login_screens_same() {   # the login screen's copy means what $TMP/login/screens.conf means: the first session's place for its one screen asks no sudo (#491)
    login_screens_meant < "$TMP/login/screens.conf" > "$TMP/login/screens.meant" && login_screens_meant < "$ROOT/$LOGIN_ETC/screens.conf" > "$TMP/login/screens.has" \
        && cmp -s "$TMP/login/screens.meant" "$TMP/login/screens.has"
}
login_screens_follow() {   # only display geometry, never an account's artwork
    login_wanted && [ -f "$ROOT/$LOGIN_ETC/sway.conf" ] && login_mine || return 0   # another account's login screen keeps its screens, and says nothing
    row_part=login
    mkdir -p "$TMP/login"; login_screens > "$TMP/login/screens.conf"
    ! login_screens_same 2>/dev/null || return 0
    if [ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || sudo -n true 2>/dev/null; then root_put "$TMP/login/screens.conf" "$ROOT/$LOGIN_ETC/screens.conf"
    else echo "$(tl 'the login screen takes the screens at spark-shell on login (sudo)')"; fi
}
login_mode() { case $1 in session|window|run|login-boot) echo 0755 ;; sudoers) echo 0440 ;; *) echo 0644 ;; esac; }
login_pointer_put() {   # the two spark themes copied under /usr/share/icons, where the login screen's account finds them
    for _t in $POINTER_THEMES; do
        [ -d "$POINTER_DIR/$_t" ] || continue
        root_do rm -rf "$ROOT/$LOGIN_ICONS/$_t"
        root_do mkdir -p "$ROOT/$LOGIN_ICONS"
        root_do cp -R "$POINTER_DIR/$_t" "$ROOT/$LOGIN_ICONS/$_t"
        [ ! -L "$ROOT/$LOGIN_ICONS/$_t" ] || { root_do rm -f "$ROOT/$LOGIN_ICONS/$_t"; continue; }   # a link copied as a link: the modes below would be given to what it points at
        root_do chmod -R u=rwX,go=rX "$ROOT/$LOGIN_ICONS/$_t"
        root_wrote "$ROOT/$LOGIN_ICONS/$_t"
    done
}
login_fonts_differ() {   # the four faces in your fonts are not the login screen's copy, nor are the curated faces beside them
    neon_ours || return 1
    cmp -s "$REPO/LICENSES/Monaspace.txt" "$ROOT/$LOGIN_FONTS/Monaspace.txt" || return 0
    for _s in $NEON_STYLES; do cmp -s "$NEON_DIR/MonaspaceNeon-$_s.otf" "$ROOT/$LOGIN_FONTS/MonaspaceNeon-$_s.otf" || return 0; done
    for _fo in $FACES_OTHER; do face_ours "$_fo" || continue; for _s in $NEON_STYLES; do _ff=$(face_file "$_fo" "$_s"); cmp -s "$(face_dir "$_fo")/$_ff" "$ROOT/$LOGIN_FONTS/$_ff" || return 0; done; done
    return 1
}
login_fonts_put() {   # the copy under /usr/share/fonts, where the login screen's account finds it: your fonts are yours alone; the curated faces installed beside Neon too
    neon_ours || return 0
    root_put "$REPO/LICENSES/Monaspace.txt" "$ROOT/$LOGIN_FONTS/Monaspace.txt"
    for _s in $NEON_STYLES; do root_put "$NEON_DIR/MonaspaceNeon-$_s.otf" "$ROOT/$LOGIN_FONTS/MonaspaceNeon-$_s.otf"; done
    for _fo in $FACES_OTHER; do face_ours "$_fo" || continue; for _s in $NEON_STYLES; do _ff=$(face_file "$_fo" "$_s"); root_put "$(face_dir "$_fo")/$_ff" "$ROOT/$LOGIN_FONTS/$_ff"; done; done
    ! command -v fc-cache >/dev/null 2>&1 || root_do fc-cache -f "$ROOT/$LOGIN_FONTS" >/dev/null 2>&1 || :
}
login_files_differ() {   # -> the screen's files that differ from what spark-shell would write, by name
    for f in $LOGIN_FILES; do
        if [ "$f" = screens.conf ]; then login_screens_same 2>/dev/null || printf ' %s' "$f"; continue; fi
        cmp -s "$TMP/login/$f" "$ROOT/$LOGIN_ETC/$f" || printf ' %s' "$f"
    done
    cmp -s "$DIALOG_BIN" "$ROOT/$LOGIN_LIB/spark-dialog" || printf ' spark-dialog'
    [ ! -e "$ROOT/$LOGIN_ETC/catalog" ] || printf ' catalog'   # an older version's list, taken away by any on login
    cmp -s "$TMP/login/config.toml" "$ROOT/$GREETD_CONF" || printf ' config.toml'
    for _t in $POINTER_THEMES; do   # the pointer's copy, when the themes are drawn: the same version
        [ ! -d "$POINTER_DIR/$_t" ] || [ "$(cat "$ROOT/$LOGIN_ICONS/$_t/version" 2>/dev/null)" = "$(cat "$POINTER_DIR/$_t/version")" ] || printf ' %s' "$_t"
    done
    ! login_fonts_differ || printf ' fonts'   # Monaspace Neon's copy, when spark-shell installed it in your fonts
    if [ "$(init_shape)" = systemd ]; then
        cmp -s "$TMP/login/text-login.service" "$ROOT/$TEXT_LOGIN_UNIT" || printf ' %s' "/$TEXT_LOGIN_UNIT"
        cmp -s "$TMP/login/text-login.conf" "$ROOT/$TEXT_LOGIN_DROPIN" || printf ' %s' "/$TEXT_LOGIN_DROPIN"
    fi
    if [ "$DISTRO" = void ]; then
        cmp -s "$TMP/login/sv-run" "$ROOT/$LOGIN_SV/run" || printf ' %s' "/$LOGIN_SV/run"
        cmp -s "$TMP/login/sv-finish" "$ROOT/$LOGIN_SV/finish" || printf ' %s' "/$LOGIN_SV/finish"
        rm -f "$TMP/login/sudoers.unread"; _sud=0; sudoers_same || _sud=$?
        [ "$_sud" = 0 ] || printf ' sudoers'; [ "$_sud" != 2 ] || : > "$TMP/login/sudoers.unread"   # not read: on login writes it, check says so
        cmp -s "$TMP/login/login-boot" "$ROOT/$LOGIN_LIB/login-boot" || printf ' login-boot'
    fi
}
login_files_put() {
    for f in $LOGIN_FILES; do
        _m=$(login_mode "$f")
        case $_m:$f in
            0755:*|*:apply.py|*:device|*:keyboard|*:*.po) root_swap "$TMP/login/$f" "$ROOT/$LOGIN_ETC/$f" "$_m" ;;
            *) root_put "$TMP/login/$f" "$ROOT/$LOGIN_ETC/$f" "$_m" ;;
        esac
    done
    root_swap "$DIALOG_BIN" "$ROOT/$LOGIN_LIB/spark-dialog" 0755 "$(dialog_want_sha)"
    [ ! -e "$ROOT/$LOGIN_ETC/catalog" ] || root_do rm -f "$ROOT/$LOGIN_ETC/catalog"   # an older version's list of reviewed artwork: nothing reads it now
    for f in "$ROOT/$LOGIN_ETC"/wallpaper "$ROOT/$LOGIN_ETC"/wallpaper.*; do [ ! -f "$f" ] || root_do rm -f "$f"; done
    login_pointer_put
    login_fonts_put
    login_text_put
}
login_text_names() {   # -> the text login's files on this system, for the dry run and the closing row: ", with" and their paths
    if [ "$(init_shape)" = systemd ]; then printf ', with /%s and /%s' "$TEXT_LOGIN_UNIT" "$TEXT_LOGIN_DROPIN"
    elif [ "$DISTRO" = void ]; then printf ', with /%s' "$LOGIN_SV"; fi
}
login_text_put() {   # the text login a failed login screen leaves: systemd's unit and greetd's drop-in, or Void's service folder
    if [ "$(init_shape)" = systemd ]; then
        root_put "$TMP/login/text-login.service" "$ROOT/$TEXT_LOGIN_UNIT"
        root_put "$TMP/login/text-login.conf" "$ROOT/$TEXT_LOGIN_DROPIN"
        root_turned spark-shell-text-login.service on
        root_do systemctl daemon-reload >/dev/null 2>&1 || :
    elif [ "$DISTRO" = void ]; then
        root_swap "$TMP/login/sv-run" "$ROOT/$LOGIN_SV/run" 0755
        root_swap "$TMP/login/sv-finish" "$ROOT/$LOGIN_SV/finish" 0755
        if [ ! -L "$ROOT/$LOGIN_SV/supervise" ]; then
            root_do ln -sfn /run/runit/supervise.spark-shell-login "$ROOT/$LOGIN_SV/supervise"
            root_wrote "$ROOT/$LOGIN_SV/supervise"
        fi
    fi
}
login_text_off() {   # our text login's files, each by name; Void's folder only once login-boot has unlinked it (the caller waits for that)
    for f in "$TEXT_LOGIN_UNIT" "$TEXT_LOGIN_DROPIN" "$LOGIN_SV/run" "$LOGIN_SV/finish" "$LOGIN_SV/supervise"; do
        if [ -e "$ROOT/$f" ] || [ -L "$ROOT/$f" ]; then
            root_do rm -f "$ROOT/$f"
            [ "$f" != "$TEXT_LOGIN_DROPIN" ] || root_turned spark-shell-text-login.service off
        fi
    done
    for d in "$LOGIN_SV" etc/systemd/system/greetd.service.d; do [ ! -d "$ROOT/$d" ] || root_do rmdir "$ROOT/$d" 2>/dev/null || :; done   # a folder with a file of someone else's stays
    [ "$(init_shape)" != systemd ] || root_do systemctl daemon-reload >/dev/null 2>&1 || :
}
# shellcheck source=../template/login/device
[ -z "${REPO:-}" ] || [ ! -r "$REPO/template/login/device" ] || . "$REPO/template/login/device"
device_revision() {
    if [ -f "$ROOT/$LOGIN_ETC/appearance" ]; then sha256sum < "$ROOT/$LOGIN_ETC/appearance"; else sha256sum < /dev/null; fi | cut -d' ' -f1
}
# device_palettes -> the approved palettes, KEY and the eleven roles a line: the root step's own list (apply.py PALETTES)
device_palettes() { awk '/^PALETTES = """$/ { p = 1; next } p && /^"""$/ { exit } p && NF == 12' "$REPO/template/login/apply.py"; }
device_stage() {   # set the same palette for a preview and the authorization check: none, colors.KEY or own.NAME
    case $1 in own.*) device_stage_own "${1#own.}"; return ;; esac
    case $1 in
        none) device_read /dev/null; return 0 ;;   # no record: the built-in ground
        colors.*) _key=${1#colors.} ;;
        *) return 1 ;;
    esac
    case $_key in ''|*[!a-z0-9-]*) return 1 ;; esac
    _row=$(device_palettes | awk -v k="$_key" '$1 == k')
    [ -n "$_row" ] || return 1
    read -r _key HEX_BG HEX_FG HEX_ACCENT HEX_MUTED HEX_ANSI_1 HEX_ANSI_2 HEX_ANSI_3 PANEL_BG PANEL_HI PANEL_BAND PANEL_MUTED <<EOF
$_row
EOF
    DEVICE_ART=''
    export DEVICE_ART HEX_BG HEX_FG HEX_ACCENT HEX_MUTED HEX_ANSI_1 HEX_ANSI_2 HEX_ANSI_3 PANEL_BG PANEL_HI PANEL_BAND PANEL_MUTED
}
device_stage_own() {   # device_stage_own NAME [colors] -- the theme NAME: its colors, and its picture as the root step takes it (colors: the colors alone)
    case $1 in ''|*[!A-Za-z0-9_-]*) return 1 ;; esac
    [ "${#1}" -le 40 ] && theme_at "$1" && [ -n "$_tap" ] || return 1
    _dso=$_tad
    for _dsk in BG FG ACCENT MUTED ANSI_1 ANSI_2 ANSI_3; do
        _dsv=$(palette_get "$_tap" "THEME_$_dsk" | tr -d '#' | tr 'ABCDEF' 'abcdef')
        case $_dsv in [0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) eval "HEX_$_dsk=\$_dsv" ;; *) return 1 ;; esac
    done
    panel_load
    DEVICE_ART=''; _dsp=''
    if [ -n "$_dso" ] && [ "${2:-}" != colors ]; then
        _dsp=$(look_get "$_dso" PICTURE)
        case $_dsp in ''|.*|*/*) _dsp=$(look_get "$_dso" WALLPAPER); case $_dsp in ''|*[!a-z0-9-]*) _dsp='' ;; *) _dsp=$REPO/gallery/wallpaper/$_dsp.png ;; esac ;;
            *) _dsp=$_dso/$_dsp ;; esac
    fi
    [ -z "$_dsp" ] || ! _dsp=$(device_own_png "$_dsp") || ! device_picture "$_dsp" "$TMP/device-own.png" || DEVICE_ART=$TMP/device-own.png
    export DEVICE_ART HEX_BG HEX_FG HEX_ACCENT HEX_MUTED HEX_ANSI_1 HEX_ANSI_2 HEX_ANSI_3 PANEL_BG PANEL_HI PANEL_BAND PANEL_MUTED
}
# device_own_png PICTURE -> a PNG of it the root step takes: the picture itself, else drawn by rsvg-convert (pic_drawn)
# to fit 3840 by 2160, or 2160 by 3840 when it stands, and kept with the thumbnails by its path, size and time; never
# through a link. A JPEG of a cinematic work is 4 MB; its PNG at 3840 by 2160 is 5 to 13 MB
device_own_png() {
    [ -f "$1" ] && [ ! -L "$1" ] || return 1
    ! device_picture "$1" "$TMP/device-own.check" || { printf '%s' "$1"; return 0; }
    _dok=$(python3 -I -c 'import os, sys; s = os.stat(sys.argv[1]); print(sys.argv[1], s.st_size, s.st_mtime_ns)' "$1") || return 1
    _dop=$THUMB_DIR/device-$(printf '%s' "$_dok" | cksum | cut -d' ' -f1).png   # its path, size and time: a picture put back with an older date is drawn again
    if [ ! -f "$_dop" ]; then
        _dob=$(python3 -I "$REPO/lib/look.py" picture "$1" 2>/dev/null | awk 'NR == 1 && $2 > 0 && $3 > 0 {
            bw = $2 >= $3 ? 3840 : 2160; bh = $2 >= $3 ? 2160 : 3840; s = bw / $2; if (bh / $3 < s) s = bh / $3; if (s > 1) s = 1
            w = int($2 * s); h = int($3 * s); if (w > 0 && h > 0) printf "%dx%d", w, h }')
        [ -n "$_dob" ] && mkdir_state "$THUMB_DIR" && pic_drawn "$1" "$_dob" meet "$_dop" || return 1
    fi
    printf '%s' "$_dop"
}
# device_picture FILE COPY -- COPY of FILE when the root step would take it: a PNG of 16 MiB at most, no side over
# 3840 pixels and no more pixels than 3840 by 2160, opened without following a link; the root step checks the bytes again
device_picture() {
    python3 -I -c 'import os, sys
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
with os.fdopen(fd, "rb") as f:
    if not __import__("stat").S_ISREG(os.fstat(f.fileno()).st_mode): sys.exit(1)
    b = f.read(16777217)
w, h = int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
if len(b) > 16777216 or b[:8] != b"\x89PNG\r\n\x1a\n" or b[12:16] != b"IHDR" or not (0 < w <= 3840 and 0 < h <= 3840 and w * h <= 3840 * 2160): sys.exit(1)
open(sys.argv[2] + ".new", "wb").write(b); os.replace(sys.argv[2] + ".new", sys.argv[2])' "$1" "$2" 2>/dev/null
}
device_admin() {   # root, or a member of wheel, sudo or admin: the plain refusal before sudo, which still decides. One process for an administrator: theme's page reads it on every read
    case " $(id -nG 2>/dev/null) " in *" wheel "*|*" sudo "*|*" admin "*) return 0 ;; esac
    [ "$(id -u)" = 0 ]
}
# DEVICE_REFRESH, root's script under that one sudo: ETC "NAMES" APPLY DEVICE COMMAND... -- each of NAMES (apply.py and
# device alone) written into ETC from its bytes, given as an argument (standard input is the picture's): both .new files
# first, 0644, and only then both renamed; a write that fails removes them and nothing runs (exit 3). Then COMMAND runs.
# A machine set up before own themes gets them with no second password and no spark-shell on login
# shellcheck disable=SC2016   # root's sh expands them
DEVICE_REFRESH='for f in $1; do case $f in apply.py) c=$2 ;; device) c=$3 ;; *) exit 3 ;; esac
printf "%s" "$c" > "$0/.$f.new" && chmod 0644 "$0/.$f.new" || { rm -f "$0/.apply.py.new" "$0/.device.new" || :; exit 3; }; done
for f in $1; do mv -f "$0/.$f.new" "$0/$f" || exit 3; done; shift 3; exec "$@"'
# device_source FILE -> its bytes, read as you: a regular file, never through a link, 64 KiB at most and no NUL, so
# they pass as an argument unchanged
device_source() {
    python3 -I -c 'import os, stat, sys
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
with os.fdopen(fd, "rb") as f:
    b = f.read(65537)
    if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or len(b) > 65536 or b"\0" in b: sys.exit(1)
sys.stdout.buffer.write(b)' "$1" 2>/dev/null
}
device_apply() (
    [ -z "$ROOT" ] && [ "$MODE" = apply ] && greetd_ours && [ -f "/$LOGIN_ETC/apply.py" ] || { echo "$(tl 'run spark-shell on login before changing system appearance')"; exit 1; }
    _stale=''   # every choice needs this version's root step and reader: put in by the same sudo, before the step runs
    for _lf in apply.py device; do cmp -s "$REPO/template/login/$_lf" "/$LOGIN_ETC/$_lf" || _stale="$_stale $_lf"; done
    device_admin || { echo "$(tl 'only an administrator can change the login screen')"; exit 1; }
    device_stage "$1" && [ "$2" = "$(device_revision)" ] || exit 1
    _sa=''; _sd=''
    for _lf in $_stale; do   # $(...) drops a last newline: an x after the bytes keeps it
        _lc=$(device_source "$REPO/template/login/$_lf" && printf x) || { echo "$(tl 'could not save system appearance.')"; exit 1; }
        case $_lf in apply.py) _sa=${_lc%x} ;; device) _sd=${_lc%x} ;; esac
    done
    echo "$(tl 'login screen for everyone on this device')"
    # sudo takes a password only from the controlling terminal. The helper
    # receives bounded data on standard input and no path from this account.
    set -- "$1" "$2"
    case $1 in own.*) set -- "$@" "$HEX_BG $HEX_FG $HEX_ACCENT $HEX_MUTED $HEX_ANSI_1 $HEX_ANSI_2 $HEX_ANSI_3 $PANEL_BG $PANEL_HI $PANEL_BAND $PANEL_MUTED" ;; esac
    /usr/bin/sudo -- /bin/sh -ec "$DEVICE_REFRESH" "/$LOGIN_ETC" "$_stale" "$_sa" "$_sd" /usr/bin/python3 -IS /etc/spark-shell/login/apply.py "$@" < "${DEVICE_ART:-/dev/null}" || {
        case $? in
            3) echo "$(tl 'could not save system appearance.')" ;;
            4) echo "$(tl "the theme's text is too close to its background for the login screen")" ;;
        esac
        exit 1; }
    device_read "/$LOGIN_ETC"
    [ "$DEVICE_CHOICE" = "$1" ]
)
login_console_ground() {   # the tty behind sway, only on a managed graphical login
    [ "$LOGIN" = yes ] && [ "$(tty 2>/dev/null)" = /dev/tty1 ] && greetd_ours || return 1
    # The VT can appear before the old compositor returns. Keep its slot
    # independent of an appearance changed while that VT was covered.
    printf '\033]P020242b'
}
# /etc/sudoers.d is root's alone (0750): read as root, never asking (a
# password asked for is the write's, after the would row). 0 the same, 1 it
# differs or is missing, 2 it could not be read: sudo wants a password (#494).
# on login writes on 1 or 2; check says 2 as not read, never as out of date
sudoers_same() {
    _suf=$ROOT/$LOGIN_SUDOERS; _suh=$TMP/login/sudoers.has; _sur=0
    if [ -n "$ROOT" ] || [ -r "$_suf" ]; then
        [ -e "$_suf" ] || return 1
        cmp -s "$TMP/login/sudoers" "$_suf" || _sur=$?
        [ "$_sur" -le 1 ] || _sur=2; return "$_sur"
    fi
    rm -f "$_suh"
    if ! ( umask 077; sudo -n cat "$_suf" > "$_suh" ) 2>/dev/null; then   # sudo refused, or root found no file to read
        rm -f "$_suh"; sudo -n true 2>/dev/null && return 1; return 2
    fi
    cmp -s "$TMP/login/sudoers" "$_suh" || _sur=$?
    rm -f "$_suh"; [ "$_sur" -le 1 ] || _sur=2; return "$_sur"
}
status_login() {   # the login row of status
    if _s=$(login_na) && [ -n "$_s" ]; then _w=na
    elif [ "$LOGIN" != yes ]; then _w=console; _s="the console login on tty1 (spark-shell on login shows the login screen)"
    elif ! greetd_here; then _w=screen; _s="greetd is not installed (spark-shell on login)"
    elif ! login_switched; then _w=screen; _s="not set up yet (spark-shell on login)"
    elif greetd_live; then _w=screen; _s="the login screen on tty1, the console login on tty2"
    else _w=screen; _s="the login screen on tty1 from the next boot, the console login on tty2"; fi
    printf '  login %-16s %s\n' "$_w" "$_s"
}
login_root() {   # login_root VERB -- a root to write with, asked once; else a todo row and false
    sudo_deferred login "spark-shell $1 login" && return 1
    if ! root_can; then row todo login "root is needed for the login screen -- spark-shell $1 login at a terminal (sudo once)"; acting=0; return 1; fi
    root_sudo_once "the login screen on tty1" || { row todo login "sudo refused -- spark-shell $1 login at a terminal (sudo once)"; acting=0; return 1; }
}
login_screen_apply() {   # the login rows of `on` with LOGIN=yes
    login_wanted || return 0
    [ -n "$LOGIN_ACCOUNT" ] || { row todo login "the login screen knows $FAMILIES_SAID"; acting=0; return 0; }   # the family's file names greetd's account; without one, no screen
    console_linux || { skip login "$(login_na)"; return 0; }   # the system it skips, by name: macOS or WSL
    [ "$(init_shape)" != none ] || { skip login "no systemd or runit here: nothing starts a login screen"; return 0; }
    if ! greetd_here; then
        need login "the login screen on tty1, once greetd is installed (the packages)" || return 0
        row todo login "greetd is not installed -- spark-shell on login (the packages)"; acting=0; return 0
    fi
    login_account_here || { row todo login "greetd's account $LOGIN_ACCOUNT is missing -- install greetd again, then spark-shell on login"; acting=0; return 0; }
    desktop_wanted || dialog_install
    if ! dialog_ok; then
        need login "the login screen on tty1, once spark-dialog is in place" || return 0
        row todo login "the login screen needs spark-dialog -- the dialog row says why"; acting=0; return 0
    fi
    ! { ! login_switched && gpu_held login; } || return 0   # one that has tty1 already keeps it: check says it
    login_render
    _f=$(login_files_differ)
    if [ -n "$_f" ] && [ "$MODE" = dry ]; then
        if [ "$(init_shape)" = systemd ]; then _lfiles="$TEXT_LOGIN_UNIT $TEXT_LOGIN_DROPIN"
        elif [ "$DISTRO" = void ]; then
            _lfiles="$LOGIN_SV/run $LOGIN_SV/finish"
            [ -L "$ROOT/$LOGIN_SV/supervise" ] || _lfiles="$_lfiles $LOGIN_SV/supervise"
        else _lfiles=''; fi
        for _lf in $_lfiles; do case " $_f " in *" /$_lf "*) ;; *) _f="$_f /$_lf" ;; esac; done
    fi
    if [ -z "$_f" ]; then ok login "the login screen's files are in place (/$LOGIN_ETC)"
    elif need login "write the login screen's files:$_f (sudo)" && login_root on; then
        if [ "$DISTRO" = void ] && ! root_do visudo -cf "$TMP/login/sudoers" >/dev/null 2>&1; then
            row todo login "visudo refused the sudoers file -- nothing written, spark-shell on login again"; acting=0; return 0
        fi
        _lnew=''; [ -d "$ROOT/$LOGIN_ETC" ] || _lnew=1   # a new screen: its card types the system's layout, said below
        root_do mkdir -p "$ROOT/$LOGIN_ETC" "$ROOT/$LOGIN_LIB"
        login_files_put
        if [ -e "$ROOT/$GREETD_CONF" ] && ! greetd_ours && [ ! -e "$ROOT/$GREETD_CONF.spark-shell-orig" ]; then
            root_do cp "$ROOT/$GREETD_CONF" "$ROOT/$GREETD_CONF.spark-shell-orig"
        fi
        root_put "$TMP/login/config.toml" "$ROOT/$GREETD_CONF"
        if [ "$DISTRO" = void ]; then
            sudoers_same || root_sudoers "$TMP/login/sudoers" "$ROOT/$LOGIN_SUDOERS" || root_stop "$ROOT/$LOGIN_SUDOERS"   # written once; a pass for another file leaves it
            root_swap "$TMP/login/login-boot" "$ROOT/$LOGIN_LIB/login-boot" 0755
        fi
        ok login "the login screen's files are written (/$LOGIN_ETC)"
        [ -z "$_lnew" ] || row_always ok login "$(login_layout_said)"
    else [ "$MODE" = dry ] || return 0   # a dry run goes on: the rows after it name the root changes the run makes once the files are in (#514)
    fi
    login_keyring_apply
    login_locale_apply
    login_greeter_pam_apply
    login_state_apply
    # Void: the account takes the screen through seatd, as you do
    if [ "$DISTRO" = void ] && ! in_group _seatd "$LOGIN_ACCOUNT"; then
        if need login "add $LOGIN_ACCOUNT to the _seatd group, so the login screen can draw (sudo)" && login_root on; then
            if root_do usermod -aG _seatd "$LOGIN_ACCOUNT"; then root_joined _seatd "$LOGIN_ACCOUNT"; login_record seatd.group; ok login "$LOGIN_ACCOUNT is in the _seatd group"
            else row todo login "usermod could not add $LOGIN_ACCOUNT to _seatd -- spark-shell on login again"; acting=0; fi
        fi
    fi
    # the default target only once greetd has tty1: where its enable fails (another display manager), the boot stays as it was
    if login_switched; then ok login "the login screen takes tty1 at boot (tty2 keeps the console login)"; login_target_apply; return 0; fi
    need login "the login screen on tty1 from the next boot, tty2 keeps the console login (sudo)" || { login_target_apply; return 0; }   # a dry run says both
    login_root on || return 0
    if [ "$(init_shape)" = systemd ]; then
        # greetd first: tty1 never loses its login
        if ! unit_enabled greetd.service; then
            root_do systemctl enable greetd.service >/dev/null 2>&1 || { row todo login "systemctl could not enable greetd -- another display manager may hold tty1"; acting=0; return 0; }
            login_record greetd.on; root_turned greetd.service on
        fi
        if unit_enabled getty@tty1.service && root_do systemctl disable getty@tty1.service >/dev/null 2>&1; then login_record getty.off; root_turned getty@tty1.service off; fi
    else
        printf 'on\n' > "$TMP/login/boot"
        root_put "$TMP/login/boot" "$ROOT/$LOGIN_ETC/boot"
        login_line > "$TMP/line"; echo >> "$TMP/line"
        { [ -f "$ROOT/etc/rc.local" ] || printf '#!/bin/sh\n'; marked_text "$ROOT/etc/rc.local" "$LOGIN_MARK" "$TMP/line" exit; } > "$TMP/rc.local"
        if [ -n "$(marked "$ROOT/etc/rc.local" "$QUIET_MARK")" ]; then   # quiet boot's line stays after ours: it reads what login-boot linked
            marked "$ROOT/etc/rc.local" "$QUIET_MARK" > "$TMP/quiet.line"; marked_text "$TMP/rc.local" "$QUIET_MARK" "$TMP/quiet.line" exit > "$TMP/rc.local.q" && mv "$TMP/rc.local.q" "$TMP/rc.local"
        fi
        root_put "$TMP/rc.local" "$ROOT/etc/rc.local" 0755
        [ "$DISTRO" != void ] || [ -n "$(login_down)" ] || root_turned spark-shell-login on
    fi
    ok login "the login screen takes tty1 from the next boot (tty2 keeps the console login)"
    login_target_apply
}
# systemd starts a display manager (Fedora's greetd.service is display-manager.service) from graphical.target alone: a
# system that boots to multi-user.target never shows the login screen. on login makes graphical.target the default, the
# one before kept in the record target; off login puts it back where the default is still graphical.target
login_target() { [ "$(init_shape)" = systemd ] || return 0; systemctl get-default 2>/dev/null || :; }   # -> the default target; nothing on another init
login_target_apply() {
    _lt=$(login_target)
    case $_lt in ''|graphical.target) return 0 ;; esac
    need login "$(tl 'graphical.target as the default target, which starts the login screen (now %s, sudo)' "$_lt")" && login_root on || return 0
    # the record first, the first one kept: a run stopped between the two leaves a record of a change not made, which off
    # login reads as nothing to put back (the default is not graphical.target)
    _ltn=0; login_rec target || { printf '%s\n' "$_lt" > "$TMP/target"; root_put "$TMP/target" "$ROOT/$LOGIN_ETC/target"; _ltn=1; }
    if root_do systemctl set-default graphical.target >/dev/null 2>&1; then
        root_turned graphical.target on
        ok login "$(tl 'the default target is graphical.target from the next boot (it was %s)' "$_lt")"
    else
        [ "$_ltn" = 0 ] || login_unrecord target
        row todo login "$(tl 'the default target was not set -- spark-shell on login')"; acting=0
    fi
}
login_target_off() {   # by the record, on systemd
    login_rec target || return 0
    _lto=$(cat "$ROOT/$LOGIN_ETC/target"); case $_lto in *[!A-Za-z0-9@._-]*) _lto='' ;; esac
    [ "$(login_target)" = graphical.target ] && [ -n "$_lto" ] || { login_unrecord target; return 0; }   # changed since: the administrator's
    if root_do systemctl set-default "$_lto" >/dev/null 2>&1; then login_unrecord target; root_turned "$_lto" on; ok login "$(tl 'the default target is %s again from the next boot' "$_lto")"
    else row todo login "$(tl 'the default target is not back -- spark-shell off login')"; acting=0; fi
}
# The vault opens with the login password: greetd's PAM file takes gnome-keyring's module where its stack does not
# already (Void's greetd does; Debian's, Arch's and others' do not), in two lines spark-shell marks and off login takes away
GREETD_PAM=etc/pam.d/greetd
# PAM reads /etc/pam.d's file of a name, else the one the package ships in /usr/lib/pam.d (Fedora's and openSUSE's
# greetd since 2026-09): every read here does the same. A write goes to /etc alone, an administrator's own copy, which
# off login takes away while it is the package's file as it was copied (pam.made holds its cksum)
pam_file() {   # pam_file NAME -> the PAM file of NAME under ROOT, without the first slash; nothing where neither is
    for _pfd in etc/pam.d usr/lib/pam.d; do
        if [ -f "$ROOT/$_pfd/$1" ]; then printf '%s' "$_pfd/$1"; return 0; fi
    done
}
LOGIN_KEYRING_MARK='# spark-shell: the login password opens the keyring (spark-shell off login removes these lines)'
login_keyring_in() {   # -> 0 when greetd's PAM stack names gnome-keyring's module: its file, or a file it includes
    _lkf=$(pam_file greetd); [ -n "$_lkf" ] || return 1
    grep -q 'pam_gnome_keyring\.so' "$ROOT/$_lkf" 2>/dev/null && return 0
    for _lki in $(awk '($1 == "@include") { print $2 } ($2 == "include" || $2 == "substack") { print $3 }' "$ROOT/$_lkf" 2>/dev/null); do
        case $_lki in */*|'') continue ;; esac
        _lkg=$(pam_file "$_lki"); [ -n "$_lkg" ] || continue
        grep -q 'pam_gnome_keyring\.so' "$ROOT/$_lkg" 2>/dev/null && return 0
    done
    return 1
}
login_pam_lines() {   # -> greetd's PAM file (/etc's, else the package's), its last line ended, for spark-shell's own lines to follow
    _lpf=$(pam_file greetd)
    cat "$ROOT/$_lpf"; [ -z "$(tail -c1 "$ROOT/$_lpf")" ] || echo
}
login_pam_put() {   # login_pam_put RECORD -- $TMP/greetd.pam onto /etc/pam.d/greetd, RECORD kept; false when it could not be written. Where
    # only the package's file was there, the one in /etc is spark-shell's: pam.made holds the cksum of that file
    # the record before the copy: a run stopped between the two leaves no copy, which off login reads as nothing to take away
    _lpp=$(pam_file greetd); _lpn=0
    if [ "$_lpp" != "$GREETD_PAM" ] && [ -n "$_lpp" ]; then cksum < "$ROOT/$_lpp" > "$TMP/pam.made"; root_put "$TMP/pam.made" "$ROOT/$LOGIN_ETC/pam.made"; _lpn=1; fi
    root_try "$TMP/greetd.pam" "$ROOT/$GREETD_PAM" || { [ "$_lpn" = 0 ] || login_unrecord pam.made; return 1; }
    login_record "$1"
}
login_pam_missing() {   # one line where greetd has no PAM file: nothing to add lines to, and the run goes on
    row todo login "$(tl 'greetd has no PAM file -- install greetd again')"; acting=0
}
login_keyring_apply() {   # on login's keyring row: greetd's PAM opens the vault with the login password
    command -v gnome-keyring-daemon >/dev/null 2>&1 || return 0   # no keyring installed: nothing to open
    login_keyring_in && { ok login "the login password opens the keyring (/$GREETD_PAM)"; return 0; }
    [ -n "$(pam_file greetd)" ] || { login_pam_missing; return 0; }
    need login "the login password opens the keyring: two lines in /$GREETD_PAM (sudo)" && login_root on || return 0
    { login_pam_lines; printf '%s\n-auth optional pam_gnome_keyring.so\n-session optional pam_gnome_keyring.so auto_start\n' "$LOGIN_KEYRING_MARK"; } > "$TMP/greetd.pam"
    if login_pam_put keyring.pam; then ok login "the login password opens the keyring (/$GREETD_PAM)"
    else row todo login "greetd's PAM file could not be written${root_why:+: $root_why} -- spark-shell on login again"; acting=0; fi
}
# The system's language: Debian keeps it in /etc/default/locale, and PAM alone reads it for a session. Its greetd includes
# the login stack, which does; a greetd file that does not (one kept from before, or another package's) starts the desktop
# with no LANG, in C. There one line, marked and recorded as the keyring's two. The other families set the language in
# /etc/profile.d, which greetd reads itself: theirs is left alone
LOGIN_LOCALE=etc/default/locale
LOGIN_LOCALE_MARK='# spark-shell: the desktop has the language of the system (spark-shell off login removes these lines)'
login_locale_in() {   # login_locale_in [FILE DEPTH] -> 0 when a session line of greetd's PAM stack reads the system's language: its file, or one it includes, three deep
    _llf=${1:-$(pam_file greetd)}
    [ -n "$_llf" ] && [ -f "$ROOT/$_llf" ] && [ "${2:-0}" -le 3 ] || return 1
    awk '$1 ~ /^-?session$/ && /pam_env\.so/ && /envfile=\/etc\/(default\/locale|locale\.conf)([ \t]|$)/ { f = 1 } END { exit !f }' "$ROOT/$_llf" 2>/dev/null && return 0
    for _lli in $(awk '($1 == "@include") { print $2 } ($1 ~ /^-?session$/ && ($2 == "include" || $2 == "substack")) { print $3 }' "$ROOT/$_llf" 2>/dev/null); do
        case $_lli in */*|'') continue ;; esac
        _llg=$(pam_file "$_lli"); [ -n "$_llg" ] || continue
        if (login_locale_in "$_llg" $((${2:-0} + 1))); then return 0; fi   # its own shell: the names of this turn stay
    done
    return 1
}
login_locale_lost() {   # -> 0 when the system names a language that a desktop started by greetd would not have
    [ "$DISTRO" = debian ] && [ -n "$(pam_file greetd)" ] && grep -Eq '^[[:space:]]*(export[[:space:]]+)?(LANG|LC_[A-Z]+)=.' "$ROOT/$LOGIN_LOCALE" 2>/dev/null && ! login_locale_in
}
login_locale_apply() {   # on login's language row: greetd's PAM reads the system's language, where nothing in its stack does
    login_locale_lost || return 0
    need login "the desktop has the language of the system: one line in /$GREETD_PAM (sudo)" && login_root on || return 0
    { login_pam_lines; printf '%s\nsession optional pam_env.so readenv=1 envfile=/%s\n' "$LOGIN_LOCALE_MARK" "$LOGIN_LOCALE"; } > "$TMP/greetd.pam"
    if login_pam_put locale.pam; then ok login "the desktop has the language of the system (/$GREETD_PAM reads /$LOGIN_LOCALE)"
    else row todo login "greetd's PAM file could not be written${root_why:+: $root_why} -- spark-shell on login again"; acting=0; fi
}
# The login screen's own session goes through greetd-greeter, where a family ships one (Debian's includes login; Fedora's
# is in /usr/lib/pam.d). Where
# none is shipped (Void) greetd takes its own file for it, and with gnome-keyring installed that started a keyring for
# the login screen's account at each start: spark-shell writes greetd-greeter there, the system's login stack alone
GREETD_GREETER_PAM=etc/pam.d/greetd-greeter
login_greeter_pam_apply() {
    [ -z "$(pam_file greetd-greeter)" ] || return 0
    # no keyring in greetd's stack: the login screen starts none. A dry run whose keyring row would add it says this one too (#514)
    login_keyring_in || { [ "$MODE" = dry ] && command -v gnome-keyring-daemon >/dev/null 2>&1 && [ -n "$(pam_file greetd)" ]; } || return 0
    [ -n "$(pam_file login)" ] || return 0
    need login "the login screen's own session with its own PAM stack, no keyring for its account: /$GREETD_GREETER_PAM (sudo)" && login_root on || return 0
    printf '#%%PAM-1.0\n# written by spark-shell -- spark-shell off login removes it\n# the login screen'"'"'s own session: the system'"'"'s login stack, and no keyring for its account\nauth     include login\naccount  include login\npassword include login\nsession  include login\n' > "$TMP/greetd-greeter.pam"
    if root_try "$TMP/greetd-greeter.pam" "$ROOT/$GREETD_GREETER_PAM"; then login_record greeter.pam; ok login "the login screen's own session has its own PAM stack, with no keyring (/$GREETD_GREETER_PAM)"
    else row todo login "greetd-greeter could not be written${root_why:+: $root_why} -- spark-shell on login again"; acting=0; fi
}
login_state_owned() { [ "$(stat -c %U "$ROOT/$LOGIN_STATE" 2>/dev/null || stat -f %Su "$ROOT/$LOGIN_STATE" 2>/dev/null)" = "$LOGIN_ACCOUNT" ]; }   # the folder is the login screen's account's
login_state_apply() {   # the login screen's folder, its account's: the card is for the account that signed in last
    # made already: done where it is the account's (a test's root makes no account's folder); a chown that failed is run again
    if [ -d "$ROOT/$LOGIN_STATE" ]; then [ -z "$ROOT" ] && ! login_state_owned || return 0; fi
    need login "the login screen's own folder, for the account that logged in last: /$LOGIN_STATE (sudo)" && login_root on || return 0
    # a test's root is no root: its chown to the login screen's account is no one's to do
    if root_do mkdir -p -m 0700 "$ROOT/$LOGIN_STATE" && { root_do chown "$LOGIN_ACCOUNT" "$ROOT/$LOGIN_STATE" 2>/dev/null || [ -n "$ROOT" ]; }; then
        root_wrote "$ROOT/$LOGIN_STATE"
        ok login "the login screen keeps the account that logged in last (/$LOGIN_STATE)"
    else row todo login "/$LOGIN_STATE could not be made -- spark-shell on login again"; acting=0; fi
}
login_greeter_pam_off() {   # by the record
    [ -e "$ROOT/$LOGIN_ETC/greeter.pam" ] || return 0
    root_do rm -f "$ROOT/$GREETD_GREETER_PAM" "$ROOT/$LOGIN_ETC/greeter.pam"
}
login_keyring_off() {   # by the record: the marked lines out of greetd's PAM file, the rest of it as it is
    [ -e "$ROOT/$LOGIN_ETC/keyring.pam" ] && [ -f "$ROOT/$GREETD_PAM" ] || return 0
    awk -v m="$LOGIN_KEYRING_MARK" '$0 == m { skip = 2; next } skip > 0 && /pam_gnome_keyring\.so/ { skip--; next } { skip = 0; print }' "$ROOT/$GREETD_PAM" > "$TMP/greetd.pam"
    if root_try "$TMP/greetd.pam" "$ROOT/$GREETD_PAM"; then root_do rm -f "$ROOT/$LOGIN_ETC/keyring.pam"; ok login "greetd's PAM file is as it was"
    else row todo login "greetd's PAM file keeps spark-shell's keyring lines -- spark-shell off login again"; fi
}
login_locale_off() {   # by the record: the marked line out of greetd's PAM file, the rest of it as it is
    [ -e "$ROOT/$LOGIN_ETC/locale.pam" ] && [ -f "$ROOT/$GREETD_PAM" ] || return 0
    awk -v m="$LOGIN_LOCALE_MARK" '$0 == m { skip = 1; next } skip && /pam_env\.so/ { skip = 0; next } { skip = 0; print }' "$ROOT/$GREETD_PAM" > "$TMP/greetd.pam"
    if root_try "$TMP/greetd.pam" "$ROOT/$GREETD_PAM"; then root_do rm -f "$ROOT/$LOGIN_ETC/locale.pam"; ok login "greetd's PAM file has no line of the language from spark-shell"
    else row todo login "greetd's PAM file keeps spark-shell's language line -- spark-shell off login again"; fi
}
login_pam_made_off() {   # by the record: the /etc/pam.d/greetd spark-shell made goes once its lines are out, where it is the copy as made
    login_rec pam.made || return 0
    ! login_rec keyring.pam && ! login_rec locale.pam || return 0   # lines of ours still in it: it stays, and its record
    if [ -f "$ROOT/$GREETD_PAM" ] && [ "$(cksum < "$ROOT/$GREETD_PAM")" = "$(cat "$ROOT/$LOGIN_ETC/pam.made")" ]; then root_do rm -f "$ROOT/$GREETD_PAM"; fi   # changed since: the administrator's, kept
    login_unrecord pam.made
}
login_screen_off() {   # by the records alone: the boot back to getty, the screen's files gone once greetd stopped
    [ "$OS" != Darwin ] && login_screen_traces || return 0
    row_part=login
    if [ "$MODE" = dry ]; then
        row would login "the console login on tty1 from the next boot, the login screen's files removed (sudo)$(login_text_names)"
        # greetd's PAM file is written again without spark-shell's lines (login_keyring_off, login_locale_off) (#514)
        if { login_rec keyring.pam || login_rec locale.pam; } && [ -f "$ROOT/$GREETD_PAM" ]; then row would login "$(tl "greetd's PAM file without spark-shell's lines: %s (sudo)" "/$GREETD_PAM")"; fi
        return 0
    fi
    login_root off || return 0
    if [ "$(init_shape)" = systemd ]; then
        # getty first: tty1 never loses its login
        if login_rec getty.off && root_do systemctl enable getty@tty1.service >/dev/null 2>&1; then login_unrecord getty.off; root_turned getty@tty1.service on; fi
        if login_rec greetd.on && root_do systemctl disable greetd.service >/dev/null 2>&1; then login_unrecord greetd.on; root_turned greetd.service off; fi
        login_target_off
        _pending=0
    else
        if [ -d "$ROOT/$LOGIN_ETC" ]; then
            printf 'off\n' > "$TMP/boot"; root_put "$TMP/boot" "$ROOT/$LOGIN_ETC/boot"
            [ ! -x "$ROOT/$LOGIN_SV/run" ] || root_turned spark-shell-login off
        fi
        _pending=0; if login_rec getty.off || login_rec greetd.on; then _pending=1; fi
    fi
    if login_rec seatd.group; then
        if ! in_group _seatd "$LOGIN_ACCOUNT" || root_do gpasswd -d "$LOGIN_ACCOUNT" _seatd >/dev/null 2>&1; then login_unrecord seatd.group; fi
    fi
    root_do rm -f "$ROOT/$LOGIN_SUDOERS"
    login_keyring_off
    login_locale_off
    login_pam_made_off
    login_greeter_pam_off
    if greetd_live || [ "$_pending" = 1 ]; then
        row todo login "the login screen runs until the next boot, then tty1 has the console login -- spark-shell off login again after it removes the rest"; acting=0
        return 0
    fi
    if [ -e "$ROOT/$GREETD_CONF.spark-shell-orig" ]; then root_do mv "$ROOT/$GREETD_CONF.spark-shell-orig" "$ROOT/$GREETD_CONF"
    elif greetd_ours; then root_do rm -f "$ROOT/$GREETD_CONF"; fi
    _line=$(marked "$ROOT/etc/rc.local" "$LOGIN_MARK")
    if [ -n "$_line" ]; then
        marked_text "$ROOT/etc/rc.local" "$LOGIN_MARK" > "$TMP/rc.local"
        if [ "$(cat "$TMP/rc.local")" = '#!/bin/sh' ]; then root_do rm -f "$ROOT/etc/rc.local"   # the one spark-shell made
        else root_put "$TMP/rc.local" "$ROOT/etc/rc.local"; fi
    fi
    for f in $LOGIN_FILES catalog appearance wallpaper boot; do root_do rm -f "$ROOT/$LOGIN_ETC/$f"; done   # catalog: an older version's
    for f in "$ROOT/$LOGIN_ETC"/*.po; do [ ! -e "$f" ] || root_do rm -f "$f"; done   # a catalog an older version installed, dropped or renamed since
    for f in "$ROOT/$LOGIN_ETC"/wallpaper.* "$ROOT/$LOGIN_ETC"/*.png; do case "${f##*/}" in wallpaper.*) ;; *) printf '%s\n' "${f##*/}" | grep -Eq '^[0-9a-f]{64}\.png$' || continue ;; esac; [ ! -e "$f" ] || root_do rm -f "$f"; done
    for _t in $POINTER_THEMES; do root_do rm -rf "$ROOT/$LOGIN_ICONS/$_t"; done
    root_do rm -rf "$ROOT/$LOGIN_FONTS"
    root_do rm -f "$ROOT/$LOGIN_LIB/spark-dialog" "$ROOT/$LOGIN_LIB/login-boot" "$ROOT/$LOGIN_STATE/last" "$ROOT/$LOGIN_STATE/last.new"
    for d in "$LOGIN_ETC" etc/spark-shell "$LOGIN_LIB" "$LOGIN_STATE"; do [ ! -d "$ROOT/$d" ] || root_do rmdir "$ROOT/$d" 2>/dev/null || true; done
    login_text_off
    root_removed
    row ok login "the console login is back on tty1 from the next boot, the login screen's files are gone (its package stays)$(login_text_names)"
}

render_all() {
    theme_load
    EXPR=$(render_expr)
    for rel in $RENDERED; do
        render_one "$REPO/template/$rel" "$HOME/$rel"
    done
    micro_hand_back scheme
    mozilla_hand_back
    prompt_render
    if desktop_wanted; then desktop_apply; fi
}

hand_back() {   # hand_back REL... -- each render of ours under HOME (marker or.bak) restored. on keeps a file of yours before it writes over it (render_one); off does the same before it removes one
    for rel in "$@"; do
        p=$HOME/$rel
        if [ -f "$p" ] && [ ! -L "$p" ]; then
            if grep -q 'rendered by spark-shell' "$p" 2>/dev/null || [ -e "$p.bak" ]; then
                ! yours_since "$p" || kept_aside "$p"
                restore_one "$p"
            fi
        fi
    done
}
yours_since() {   # yours_since PATH -> true when the file there is not the render spark-shell wrote: one with no marker, or a render changed by hand since. What render_one keeps before it renders
    ! grep -q 'rendered by spark-shell' "$1" 2>/dev/null || render_by_hand "$1"
}
kept_aside() {   # kept_aside PATH -- the file moved beside itself by its time, as a later backup is named: off removes nothing of yours
    _ka=$1.bak.$(date +%Y%m%d%H%M%S); _kb=$_ka; _kn=1
    while [ -e "$_kb" ] || [ -L "$_kb" ]; do _kb=$_ka.$_kn; _kn=$((_kn + 1)); done
    mv "$1" "$_kb"
    row ok restore "$1 -- yours since: kept as ${_kb##*/}"
}
restore_one() {   # restore_one PATH --.bak back, or gone; never a husk. The.bak is moved onto the file in one step, so the file is there until the one from before is
    if [ -e "$1.bak" ] || [ -L "$1.bak" ]; then
        mv -f "$1.bak" "$1"
        row ok restore "$1 -- back from ${1##*/}.bak"
    elif [ -e "$1" ] || [ -L "$1" ]; then
        rm -f "$1"
        row ok restore "$1 -- removed (no ${1##*/}.bak: there was no file before)"
    fi
}
