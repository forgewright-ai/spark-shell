# shellcheck extended-analysis=false
# --------------------------------------------------------- a quiet login
# sets: ARCH_HOOKS ARCH_KNOWN BOOT_LOUD CMDLINE_DROPIN CRYPT_SEEN GETTY_CONF GRUB_SEEN GRUB_DROPIN GRUB_FAILED_WAIT GRUB_OPEN GRUB_PART_ROOT GRUB_TEXT_BLACK KERNEL_MADE KERNEL_WORDS LOADER_CONF ON_UPDATE PLY_ALT PLY_CONF RC_LOCAL CURSOR_WORD CURSOR_BACK STATUS_OFF FAILED_START_SHOWN ERRS_MARK PANIC_SCRIPT SCREEN_DIR SCREEN_DISKS SCREEN_GRUB SCREEN_LEFT SCREEN_NAME UNAME_OFF
# reads: CURSOR_ON DISTRO LOGIN_MARK MODE OS PM QUIET_MARK QUIET_WORDS REBUILD REPO ROOT SPLASH_MARK STATE_DIR TMP
# A bare `login:`: /etc/motd empty, update-motd.d/10-uname not executable,
# /etc/issue the cursor-on escape alone (a console that lost its cursor
# gets it back). The first copies are FILE.spark-shell-orig and 10-uname's
# mark UNAME_OFF; off acts on those alone, and not at all while spark
# core's own /etc/issue.orig is there.
UNAME_OFF=$STATE_DIR/uname.off
login_quiet() {   # is the login quiet now?
    [ ! -s "$ROOT/etc/motd" ] && [ ! -x "$ROOT/etc/update-motd.d/10-uname" ] && [ "$(cat "$ROOT/etc/issue" 2>/dev/null)" = "$CURSOR_ON" ]
}
login_traces() {   # spark-shell's own records of a quiet login, and no spark core copy beside them
    [ ! -e "$ROOT/etc/issue.orig" ] && { [ -e "$ROOT/etc/motd.spark-shell-orig" ] || [ -e "$ROOT/etc/issue.spark-shell-orig" ] || [ -e "$UNAME_OFF" ]; }
}
login_apply() {
    [ "$OS" != Darwin ] || return 0
    if [ "$QUIET_LOGIN" != yes ]; then login_off; return 0; fi
    if login_quiet; then ok quiet "login: a bare login prompt, no notice, no kernel line"; return 0; fi
    changes=$((changes + 1))
    need quiet "login: empty /etc/motd and /etc/issue (the cursor escape only), 10-uname off (sudo)" || return 0
    root_ready quiet || return 0
    _mo=$ROOT/etc/motd; _is=$ROOT/etc/issue; _un=$ROOT/etc/update-motd.d/10-uname
    if [ -s "$_mo" ] && [ ! -e "$_mo.spark-shell-orig" ]; then root_do cp "$_mo" "$_mo.spark-shell-orig"; fi
    [ ! -s "$_mo" ] || { : > "$TMP/empty"; root_put "$TMP/empty" "$_mo"; }
    if [ -x "$_un" ]; then root_do chmod -x "$_un"; root_wrote "$_un"; mkdir_private "$STATE_DIR"; : > "$UNAME_OFF"; fi
    if [ "$(cat "$_is" 2>/dev/null)" != "$CURSOR_ON" ]; then   # an issue that is the escape already is not taken over
        if [ -e "$_is.spark-shell-orig" ]; then :
        elif [ -e "$_is" ]; then root_do cp "$_is" "$_is.spark-shell-orig"
        else : > "$TMP/empty"; root_put "$TMP/empty" "$_is.spark-shell-orig"; fi
        printf '%s' "$CURSOR_ON" > "$TMP/issue"; root_put "$TMP/issue" "$_is"
    fi
    ok quiet "login: a bare login prompt, no notice, no kernel line (the originals: *.spark-shell-orig)"
}
login_off() {   # motd, issue and 10-uname back by spark-shell's own records; a stale copy of yours only goes
    [ "$OS" != Darwin ] || return 0
    login_traces || return 0
    if [ "$MODE" = dry ]; then row would quiet "login: the notice, the kernel line and the login banner back (sudo)"; return 0; fi
    root_ready quiet || return 0
    _mo=$ROOT/etc/motd; _is=$ROOT/etc/issue; _un=$ROOT/etc/update-motd.d/10-uname
    back=''
    if [ -e "$_mo.spark-shell-orig" ]; then
        if [ ! -s "$_mo" ]; then root_do cp "$_mo.spark-shell-orig" "$_mo"; back="$back motd"; fi
        root_do rm -f "$_mo.spark-shell-orig"
    fi
    if [ -e "$_is.spark-shell-orig" ]; then
        case $(cat "$_is" 2>/dev/null) in ''|"$CURSOR_ON") root_do cp "$_is.spark-shell-orig" "$_is"; back="$back issue" ;; esac
        root_do rm -f "$_is.spark-shell-orig"
    fi
    if [ -e "$UNAME_OFF" ]; then
        if [ -f "$_un" ] && [ ! -x "$_un" ]; then root_do chmod +x "$_un"; back="$back 10-uname"; fi
        rm -f "$UNAME_OFF"
    fi
    if [ -n "$back" ]; then row ok quiet "login: the login screen is as it was ($(printf '%s' "${back# }" | sed 's/ /, /g'))"
    else row ok quiet "login: spark-shell's stale copies are gone, yours stay as they are"; fi
}

# ---------------------------------------------------------- a quiet boot
# Past the boot menu, a quiet kernel line, and on Void runit's lines off:
#   grub  (Debian) the drop-in /etc/default/grub.d/zz-spark-shell-quiet.cfg;
#         update-grub
#   void  marked lines at the end of /etc/default/grub, /etc/rc.conf and
#         the tty1 getty's conf; update-grub
#   uki   (Arch) /etc/cmdline.d/zz-spark-shell-quiet.conf, the preset's
#         --splash marked off, loader.conf timeout 0 (its first copy kept);
#         mkinitcpio -P
# The rebuild is marked pending before a file changes and unmarked when it
# held, so a failed rebuild runs again at the next on of yours. On terminal
# --yes, update's on, never writes a boot file or rebuilds: one row says what
# to run (boot_left).
ON_UPDATE=''   # set by boot_hold alone, never read from the environment
boot_hold() { ON_UPDATE=1; }   # on terminal --yes, the way every release's update runs on
GRUB_DROPIN=etc/default/grub.d/zz-spark-shell-quiet.cfg
CMDLINE_DROPIN=etc/cmdline.d/zz-spark-shell-quiet.conf
LOADER_CONF=boot/loader/loader.conf
BOOT_LOUD='"${SPARK_SHELL_BOOT_LOUD:-/run/spark-shell-boot-loud}"'
grub_want() {   # hidden, and two seconds for a key: at 0 GRUB starts at once, and on UEFI it cannot see a Shift held before
    printf '%s\n' 'GRUB_TIMEOUT=2' 'GRUB_TIMEOUT_STYLE=hidden' "GRUB_CMDLINE_LINUX_DEFAULT=\"\$GRUB_CMDLINE_LINUX_DEFAULT $QUIET_WORDS\""
}
rc_want() {
    printf '%s\n' '# spark-shell quiet boot on wrote these lines, spark-shell quiet boot off removes them' \
        'case $0 in */runit/1)' \
        'msg() { :; }' \
        "msg_warn() { { : >$BOOT_LOUD; } 2>/dev/null; printf \"\\033[1m\\033[33mWARNING: \$@\\033[m\\n\"; }" \
        "msg_error() { { : >$BOOT_LOUD; } 2>/dev/null; printf \"\\033[1m\\033[31mERROR: \$@\\033[m\\n\"; }" \
        "fsck() { _ss_out=\$(command fsck \"\$@\" 2>&1); _ss_rc=\$?; [ \"\$_ss_rc\" = 0 ] || { printf '%s\\n' \"\$_ss_out\"; { : >$BOOT_LOUD; } 2>/dev/null; }; return \"\$_ss_rc\"; }" \
        'sysctl() { if [ "$1" = -p ]; then command sysctl "$@" >/dev/null; else command sysctl "$@"; fi; }' \
        'seedrng() { command seedrng "$@" >/dev/null; }' \
        "alias modules-load='modules-load >/dev/null'" \
        'esac'
}
getty_want() {
    printf '%s\n' '# spark-shell quiet boot on wrote these lines, spark-shell quiet boot off removes them' \
        "[ -e $BOOT_LOUD ] || [ -n \"\$(dmesg -l emerg,alert,crit 2>/dev/null)\" ] || GETTY_ARGS=\$(printf '%s' \"\$GETTY_ARGS\" | sed 's/--noclear//')"
}
GETTY_CONF=etc/sv/agetty-tty1/conf
have_update_grub() { command -v update-grub >/dev/null 2>&1 || [ -x "$ROOT/usr/sbin/update-grub" ]; }
uki_here() { grep -qs '^[a-z_]*_uki=' "$ROOT"/etc/mkinitcpio.d/*.preset; }
splash_live() { grep -qs '^[a-z_]*_options=.*--splash' "$ROOT"/etc/mkinitcpio.d/*.preset; }
have_grub2_mkconfig() { command -v grub2-mkconfig >/dev/null 2>&1 || [ -x "$ROOT/usr/sbin/grub2-mkconfig" ]; }   # Fedora's and openSUSE's GRUB 2, whose boot entries are not update-grub's
have_tool() { command -v "$1" >/dev/null 2>&1 || [ -x "$ROOT/usr/sbin/$1" ] || [ -x "$ROOT/usr/bin/$1" ]; }   # have_tool NAME -- on PATH, or where the system keeps it
suse_classic() {   # openSUSE with classic GRUB and its grub.cfg: not systemd-boot, not grub2-bls
    case $(sed -n 's/^LOADER_TYPE=//p' "$ROOT/etc/sysconfig/bootloader" 2>/dev/null | tr -d '"' | head -1) in grub2|grub2-efi) ;; *) return 1 ;; esac
    [ -e "$ROOT/boot/grub2/grub.cfg" ] || [ -d "$ROOT/boot/grub2" ]
}
grub_file_ok() {   # /etc/default/grub is a plain file sh can parse: marked lines go at its end
    [ ! -L "$ROOT/etc/default/grub" ] && [ -f "$ROOT/etc/default/grub" ] && sh -n "$ROOT/etc/default/grub" 2>/dev/null
}
fedora_expands() { grep -qsE '^[[:space:]]*(export[[:space:]]+)?GRUB_CMDLINE_LINUX=.*[$`]' "$ROOT/etc/default/grub"; }   # grubby would write it back expanded
boot_shape() {   # boot_shape [system] -> grub | void | archgrub | suse | fedora | uki, or a refusal word: mac | wsl | arch | grub2 | nogrub | suse-bls | grubfile | fedora-expands
    # (system: the system's own shape whatever /etc/default/grub became since: what a rebuild or off runs)
    if [ "$OS" = Darwin ]; then echo mac
    elif is_wsl; then echo wsl
    elif uki_here; then echo uki
    elif [ "$DISTRO" = arch ]; then
        if [ -f "$ROOT/etc/default/grub" ] && have_tool grub-mkconfig; then if [ "${1:-}" = system ] || grub_file_ok; then echo archgrub; else echo grubfile; fi
        else echo arch; fi
    elif [ -f "$ROOT/etc/default/grub" ] && have_grub2_mkconfig && case $(os_id) in opensuse*|fedora) ;; *) false ;; esac; then
        case $(os_id) in
            opensuse*) if ! suse_classic; then echo suse-bls; elif [ "${1:-}" = system ] || grub_file_ok; then echo suse; else echo grubfile; fi ;;
            fedora)   # grubby writes every boot entry (BLS); a GRUB_CMDLINE_LINUX that expands would be written back expanded
                if ! have_tool grubby || [ ! -d "$ROOT/boot/loader/entries" ]; then echo grub2
                elif [ "${1:-}" != system ] && fedora_expands; then echo fedora-expands
                else echo fedora; fi ;;
        esac
    elif [ -f "$ROOT/etc/default/grub" ] && have_update_grub; then
        if [ "$DISTRO" != void ]; then echo grub; elif [ "${1:-}" = system ] || grub_file_ok; then echo void; else echo grubfile; fi
    elif [ -f "$ROOT/etc/default/grub" ] && have_grub2_mkconfig; then echo grub2
    else echo nogrub; fi
}
boot_refusal() {   # boot_refusal SHAPE -> the one sentence, or nothing when spark-shell may quiet it
    case $1 in
        mac) echo "$(tl 'macOS has no boot menu or kernel line to quiet.')" ;;
        wsl) echo "$(tl 'WSL has no boot of its own: Windows boots it.')" ;;
        arch) echo "$(tl "This Arch has no unified kernel image, so its kernel line is the boot loader's and stays as it is.")" ;;
        grub2) echo "$(tl 'this Linux boots through grub2-mkconfig, whose boot entries spark-shell does not edit, so the boot stays as it is')" ;;
        nogrub) echo "$(tl 'There is no GRUB with update-grub here, so the boot loader stays as it is.')" ;;
        suse-bls) echo "$(tl 'this openSUSE does not boot through classic GRUB, so the boot stays as it is')" ;;
        grubfile) echo "$(tl '/etc/default/grub is a link or a file sh cannot read, so the boot stays as it is')" ;;
        fedora-expands) echo "$(tl 'the GRUB_CMDLINE_LINUX line of /etc/default/grub holds a $ or a backtick, so the boot stays as it is')" ;;
    esac
}
grub_cfg() {   # grub_cfg SHAPE -> the grub.cfg the family's GRUB reads
    case $1 in suse|fedora) echo "$ROOT/boot/grub2/grub.cfg" ;; *) echo "$ROOT/boot/grub/grub.cfg" ;; esac
}
grub_mkconfig() {   # grub_mkconfig SHAPE -> the family's own rebuild of grub.cfg
    case $1 in
        archgrub) echo "grub-mkconfig -o $(grub_cfg "$1")" ;;
        suse) echo "grub2-mkconfig -o $(grub_cfg "$1")" ;;
        fedora) if grub2-mkconfig --help 2>&1 | grep -q -- --no-grubenv-update; then echo "grub2-mkconfig --no-grubenv-update -o $(grub_cfg "$1")"; else echo "grub2-mkconfig -o $(grub_cfg "$1")"; fi ;;
        *) echo update-grub ;;
    esac
}
pending_has() { grep -qx "$1" "$REBUILD" 2>/dev/null; }
pending_add() { pending_has "$1" && return 0; mkdir_private "$STATE_DIR"; printf '%s\n' "$1" >> "$REBUILD"; }
pending_drop() { [ -f "$REBUILD" ] || return 0; grep -vx "$1" "$REBUILD" > "$TMP/pending" || true; if [ -s "$TMP/pending" ]; then cp "$TMP/pending" "$REBUILD"; else rm -f "$REBUILD"; fi; }
boot_rebuild() {   # boot_rebuild grub|uki|image [screen|undo] -- the screen stays pending until the image and menu pass readback
    _defer=${2:-}
    case $1 in
        grub) _bg=$(grub_mkconfig "$(boot_shape system)")
            # shellcheck disable=SC2086   # the family's command and its words
            set -- grub $_bg ;;
        image) [ -e "$ROOT/$SCREEN_DIR" ] || { images_clear "$_defer"; return; }   # the theme gone: every image that still holds it
            _bi=$(screen_image "$(screen_family "$(boot_shape system)")"); [ -n "$_bi" ] || { pending_drop image; return 0; }
            # shellcheck disable=SC2086   # the family's command and its words
            set -- image $_bi ;;
        *) set -- uki mkinitcpio -P ;;
    esac
    _kind=$1; shift
    if root_do "$@" >/dev/null 2>&1; then [ "$_defer" = screen ] || pending_drop "$_kind"; return 0; fi
    [ "$_defer" != screen ] || return 1   # the screen reports its own way back after undo
    row todo quiet "boot: $* failed -- spark-shell on runs it again"; acting=0; return 1
}
boot_quiet() {   # boot_quiet SHAPE -- is every trace of a quiet boot in place?
    case $1 in
        grub) grub_want > "$TMP/want"; cmp -s "$TMP/want" "$ROOT/$GRUB_DROPIN" ;;
        archgrub|suse) [ "$(marked "$ROOT/etc/default/grub" "$QUIET_MARK")" = "$(grub_want)" ] ;;
        fedora) [ -f "$KERNEL_WORDS" ] && fedora_words_in ;;
        void) [ "$(marked "$ROOT/etc/default/grub" "$QUIET_MARK")" = "$(grub_want)" ] \
                && [ "$(marked "$ROOT/etc/rc.conf" "$QUIET_MARK")" = "$(rc_want)" ] \
                && [ "$(marked "$ROOT/$GETTY_CONF" "$QUIET_MARK")" = "$(getty_want)" ] ;;
        uki) [ "$(cat "$ROOT/$CMDLINE_DROPIN" 2>/dev/null)" = "$QUIET_WORDS" ] && ! splash_live ;;
        *) return 1 ;;
    esac
}
boot_on() {   # boot_on SHAPE -- is a quiet boot of spark-shell's there, also one from an older version?
    case $1 in
        grub) [ -e "$ROOT/$GRUB_DROPIN" ] ;;
        void|archgrub|suse) [ -n "$(marked "$ROOT/etc/default/grub" "$QUIET_MARK")" ] ;;
        fedora) [ -f "$KERNEL_WORDS" ] ;;
        uki) [ -e "$ROOT/$CMDLINE_DROPIN" ] ;;
        *) return 1 ;;
    esac
}
boot_kind() { if [ "$1" = uki ]; then echo uki; else echo grub; fi; }
loader_timeout() {   # loader_timeout N -- systemd-boot's menu wait, the file's first copy kept (root reads under /boot)
    _lc=$ROOT/$LOADER_CONF
    [ -d "$ROOT/boot/loader" ] || root_do test -d "$ROOT/boot/loader" 2>/dev/null || return 0
    if ! root_exists "$_lc"; then : > "$TMP/loader"   # none yet: the copy says so, empty
    elif ! root_read "$_lc" > "$TMP/loader"; then
        row todo quiet "boot: root could not read /$LOADER_CONF, so its timeout stays -- spark-shell on again"; acting=0; return 0
    fi
    root_exists "$_lc.spark-shell-orig" || root_put "$TMP/loader" "$_lc.spark-shell-orig"
    font_text "$TMP/loader" "timeout $1" ' ' > "$TMP/loader.new"
    root_put "$TMP/loader.new" "$_lc"
}
boot_tools() {   # the tools the before-and-after comparison needs; a missing one is said, before anything changes
    for _bt in cmp cksum awk sed tr; do
        command -v "$_bt" >/dev/null 2>&1 && continue
        row todo quiet "$(tl 'boot: %s is not here, so the boot stays as it is' "$_bt")"; acting=0; return 1
    done
}
boot_apply() {
    [ "$OS" != Darwin ] || return 0
    if [ "$QUIET_BOOT" != yes ]; then
        if [ "$BOOT_SCREEN" = yes ] && screen_traces; then boot_left off; else boot_off; fi
        return 0
    fi
    shape=$(boot_shape); why=$(boot_refusal "$shape")
    if [ -n "$why" ]; then skip quiet "boot: $why"; return 0; fi
    boot_tools || return 0
    kind=$(boot_kind "$shape")
    if screen_traces; then
        if ! config_chose BOOT_SCREEN; then screen_apply "$shape" shared || :; return 0; fi
        if [ "$BOOT_SCREEN" = yes ]; then screen_apply "$shape" || boot_left off; return 0; fi
        [ -z "$ON_UPDATE" ] || { boot_left on; return 0; }
        need quiet "$(tl 'boot: removes the boot screen: %s, then %s and %s (sudo)' "$(screen_out_list)" "$(screen_image "$(screen_family "$shape")")" "$(grub_mkconfig "$shape")")" || return 0
        root_ready quiet || return 0
        pending_add image; pending_add grub
        screen_back
        boot_rebuild image || return 0
        errs_off
        if boot_quiet "$shape"; then boot_rebuilt grub && ok quiet "$(tl 'boot: quiet after a reboot, no boot screen')"; return 0; fi
    elif [ "$BOOT_SCREEN" = yes ] && screen_apply "$shape"; then return 0   # only a first setup can fall back to plain quiet boot
    fi
    if boot_quiet "$shape" && ! pending_has "$kind" && ! pending_has image; then ok quiet "boot: menu hidden, a quiet kernel line$( [ "$shape" != void ] || printf ", runit's lines off")"; return 0; fi
    ! { ! boot_on "$shape" && { desktop_wanted || login_wanted; } && gpu_held quiet; } || return 0   # its words and the menu are the way back; one that is quiet already gets its two seconds
    [ -z "$ON_UPDATE" ] || { boot_left on; return 0; }
    if boot_quiet "$shape"; then
        need quiet "boot: the last rebuild failed, run it again (sudo)" && root_ready quiet && { ! pending_has image || boot_rebuild image; } && boot_rebuilt "$kind" && ok quiet "boot: quiet after a reboot"
        return 0
    fi
    changes=$((changes + 1))
    case $shape in
        grub) need quiet "boot: GRUB drop-in /$GRUB_DROPIN; update-grub (sudo)" || return 0 ;;
        void) need quiet "boot: lines added at the end of /etc/default/grub, /etc/rc.conf and /$GETTY_CONF; update-grub (sudo)" || return 0 ;;
        uki) need quiet "boot: /$CMDLINE_DROPIN, the preset's --splash turned off, loader.conf timeout 0; mkinitcpio -P (sudo)" || return 0 ;;
        archgrub|suse) need quiet "$(tl 'boot: adds lines at the end of /etc/default/grub, then %s (sudo)' "$(grub_mkconfig "$shape")")" || return 0 ;;
        fedora) need quiet "$(tl 'boot: %s on every boot entry with grubby, then %s (sudo)' "$(if fedora_entries >/dev/null; then fedora_new_words; else tl 'quiet words (the boot entries not read without root)'; fi)" "$(grub_mkconfig "$shape")")" || return 0 ;;
    esac
    root_ready quiet || return 0
    [ "$shape" != fedora ] || fedora_ready || return 0
    pending_add "$kind"   # before a file changes
    case $shape in
        grub|void|archgrub|suse|fedora) plain_keep "$shape"; plain_put "$shape" || { pending_drop "$kind"; row todo quiet "$(tl "boot: the change touched more than spark-shell's words: undone")"; acting=0; return 0; } ;;
        uki)
            printf '%s\n' "$QUIET_WORDS" > "$TMP/dropin"; root_put "$TMP/dropin" "$ROOT/$CMDLINE_DROPIN"
            for p in "$ROOT"/etc/mkinitcpio.d/*.preset; do
                grep -qs '^[a-z_]*_options=.*--splash' "$p" || continue
                LC_ALL=C sed "s/^\([a-z_]*_options=.*--splash\)/$SPLASH_MARK\1/" "$p" > "$TMP/preset"; root_put "$TMP/preset" "$p"
            done
            loader_timeout 0 ;;
    esac
    boot_rebuilt "$kind" || return 0
    if [ "$kind" = uki ]; then ok quiet "boot: quiet after a reboot (hold Space at boot for the menu)"
    elif [ "$shape" = fedora ]; then ok quiet "boot: quiet after a reboot"
    else ok quiet "boot: quiet after a reboot (Esc in its first two seconds opens the menu)"; fi
}
plain_files() {   # plain_files SHAPE -> the files the plain quiet boot writes on GRUB (Fedora: those grubby writes)
    case $1 in
        grub) echo "$ROOT/$GRUB_DROPIN" ;;
        void) printf '%s\n' "$ROOT/etc/default/grub" "$ROOT/etc/rc.conf" "$ROOT/$GETTY_CONF" ;;
        archgrub|suse) echo "$ROOT/etc/default/grub" ;;
        fedora) printf '%s\n' "$ROOT/etc/default/grub" "$ROOT/etc/kernel/cmdline"; fedora_entries || : ;;
    esac
}
GRUB_OPEN=$STATE_DIR/grub.open   # /etc/default/grub had no newline after its last line before our lines: off takes the one ours needed out again
grub_rest() {   # grub_rest FILE -> FILE without our lines, as it was before them (its last line open again where GRUB_OPEN says so)
    marked_text "$1" "$QUIET_MARK" > "$TMP/rest"
    if [ -f "$GRUB_OPEN" ] && [ -s "$TMP/rest" ] && [ -z "$(tail -c1 "$TMP/rest")" ]; then head -c "$(($(wc -c < "$TMP/rest") - 1))" "$TMP/rest"; else cat "$TMP/rest"; fi
}
grub_rest_held() {   # grub_rest_held KEEP -- /etc/default/grub without our lines is byte for byte KEEP without them, its owner and mode as they were
    grub_rest "$1" | cksum > "$TMP/sum.before"; grub_rest "$ROOT/etc/default/grub" | cksum > "$TMP/sum.after"
    cmp -s "$TMP/sum.before" "$TMP/sum.after" && [ "$(ls -ln "$ROOT/etc/default/grub" | awk '{ print $1, $3, $4 }')" = "$(cat "$TMP/grub.owner")" ]
}
plain_put() {   # plain_put SHAPE -- the plain quiet boot's lines, each file written only where it is not as wanted; false, all put back, when the rest of a file changed
    case $1 in
        grub) grub_want > "$TMP/dropin"; cmp -s "$TMP/dropin" "$ROOT/$GRUB_DROPIN" || root_put "$TMP/dropin" "$ROOT/$GRUB_DROPIN" ;;
        archgrub|suse)   # marked lines at the end, the rest checked by its sum before and after
            ls -ln "$ROOT/etc/default/grub" | awk '{ print $1, $3, $4 }' > "$TMP/grub.owner"
            if [ -z "$(marked "$ROOT/etc/default/grub" "$QUIET_MARK")" ]; then   # none of ours yet: is its last line open?
                if [ -s "$ROOT/etc/default/grub" ] && [ -n "$(tail -c1 "$ROOT/etc/default/grub")" ]; then mkdir_private "$STATE_DIR"; : > "$GRUB_OPEN"; else rm -f "$GRUB_OPEN"; fi
            fi
            grub_want > "$TMP/l"; marked_text "$ROOT/etc/default/grub" "$QUIET_MARK" "$TMP/l" > "$TMP/f"; cmp -s "$TMP/f" "$ROOT/etc/default/grub" || root_put "$TMP/f" "$ROOT/etc/default/grub"
            grub_rest_held "$TMP/keep.1" || { plain_restore "$1"; return 1; } ;;
        fedora) fedora_put ;;
        void)
            grub_want > "$TMP/l"; marked_text "$ROOT/etc/default/grub" "$QUIET_MARK" "$TMP/l" > "$TMP/f"; cmp -s "$TMP/f" "$ROOT/etc/default/grub" || root_put "$TMP/f" "$ROOT/etc/default/grub"
            rc_want > "$TMP/l"; marked_text "$ROOT/etc/rc.conf" "$QUIET_MARK" "$TMP/l" > "$TMP/f"; cmp -s "$TMP/f" "$ROOT/etc/rc.conf" || root_put "$TMP/f" "$ROOT/etc/rc.conf"
            getty_want > "$TMP/l"; marked_text "$ROOT/$GETTY_CONF" "$QUIET_MARK" "$TMP/l" > "$TMP/f"; cmp -s "$TMP/f" "$ROOT/$GETTY_CONF" || root_put "$TMP/f" "$ROOT/$GETTY_CONF" ;;
    esac
}
plain_keep() {   # plain_keep SHAPE -- a copy of each file plain_put may write, as it is now, for plain_restore
    _pk=0
    for _pf in $(plain_files "$1"); do
        _pk=$((_pk + 1)); rm -f "$TMP/keep.$_pk" "$TMP/keep.$_pk.none"
        if root_exists "$_pf"; then root_read "$_pf" > "$TMP/keep.$_pk"; else : > "$TMP/keep.$_pk.none"; fi
    done
}
plain_restore() {   # plain_restore SHAPE -- each file plain_put may have written, back as plain_keep found it
    _pk=0
    for _pf in $(plain_files "$1"); do
        _pk=$((_pk + 1))
        if [ -e "$TMP/keep.$_pk.none" ]; then root_do rm -f "$_pf"
        elif [ -e "$TMP/keep.$_pk" ] && ! cmp -s "$TMP/keep.$_pk" "$_pf"; then root_put "$TMP/keep.$_pk" "$_pf"; fi
    done
}
# Fedora: no line of ours in /etc/default/grub (grubby's sed rewrites every GRUB_CMDLINE_LINUX line, a mark included).
# grubby --update-kernel=ALL --args gets only the quiet words whose name no entry, /etc/kernel/cmdline or
# GRUB_CMDLINE_LINUX has yet (it drops a word of the same name first: a person's loglevel=7 would go), never console=;
# the words added are recorded before the change, and off removes those alone. Fedora's own rhgb and quiet stay.
KERNEL_WORDS=$STATE_DIR/kernel-words   # the words grubby added, one line
KERNEL_MADE=$STATE_DIR/kernel-cmdline.made   # the cksum of /etc/kernel/cmdline as grubby made it at on (none there before): off removes only that file
# grubby makes /boot/loader/entries root's alone (0700): root lists and reads it. Without a password (a dry run, check)
# a closed folder is not read, never taken as empty
root_free() {   # root without a password now; with ROOT (tests) the stand-in at SPARK_SHELL_TEST_SUDO's full path answers, never a sudo by name
    if [ -n "$ROOT" ]; then case ${SPARK_SHELL_TEST_SUDO:-} in '') return 0 ;; /*) "$SPARK_SHELL_TEST_SUDO" -n true 2>/dev/null; return ;; *) return 1 ;; esac; fi
    [ "$(id -u)" -eq 0 ] || sudo -n true 2>/dev/null
}
fedora_entries() {   # -> each boot entry; false when none was found or the folder could not be read (root asked only after fedora_ready)
    _fd=$ROOT/boot/loader/entries
    if [ -r "$_fd" ] && [ -x "$_fd" ]; then _fl=$(for _fe in "$_fd"/*.conf; do [ -f "$_fe" ] && echo "$_fe"; done; :)
    elif [ -n "${FEDORA_ROOT:-}" ] || root_free; then
        _fl=$(root_do sh -c 'for f in "$1"/*.conf; do [ -f "$f" ] && echo "$f"; done; :' sh "$_fd" 2>/dev/null) || _fl=''
    else return 1; fi
    [ -n "$_fl" ] || return 1
    printf '%s\n' "$_fl"
}
fedora_ready() {   # after root_ready: root lists the boot entries; none found is a refusal
    FEDORA_ROOT=1
    fedora_entries >/dev/null && return 0
    row todo quiet "$(tl 'boot: root found no entry in /boot/loader/entries')"; acting=0; return 1
}
fedora_has() {   # -> every word of the kernel lines now: each entry's options, /etc/kernel/cmdline, GRUB_CMDLINE_LINUX
    { for _fe in $(fedora_entries); do root_read "$_fe" | sed -n 's/^options[[:space:]]//p'; done
      root_read "$ROOT/etc/kernel/cmdline" 2>/dev/null || :
      sed -n 's/^[[:space:]]*GRUB_CMDLINE_LINUX=//p' "$ROOT/etc/default/grub" 2>/dev/null; } | tr -d "\"'" | tr ' \t' '\n\n' | grep . || :
}
fedora_new_words() {   # -> the quiet words whose name is not on the kernel lines yet, console= never
    fedora_has > "$TMP/khas"
    for _fw in $QUIET_WORDS; do
        case $_fw in console=*) continue ;; esac
        awk -F= -v n="${_fw%%=*}" '$1 == n { f = 1 } END { exit !f }' "$TMP/khas" || printf '%s ' "$_fw"
    done | sed 's/ $//'
}
fedora_state() {   # -> in (every entry carries every recorded word), gone (none carries any), theirs (a person took one off an
    # entry or changed its value: that entry is theirs), unread (no entry could be read)
    _fr=$(cat "$KERNEL_WORDS" 2>/dev/null) || { echo gone; return 0; }
    _fl=$(fedora_entries) || { echo unread; return 0; }
    _fin=0; _fout=0
    for _fe in $_fl; do
        root_read "$_fe" | sed -n 's/^options[[:space:]]//p' | tr ' \t' '\n\n' > "$TMP/kopt"
        for _fw in $_fr; do if grep -qxF -- "$_fw" "$TMP/kopt"; then _fin=1; else _fout=1; fi; done
    done
    if [ "$_fout" = 0 ]; then echo in; elif [ "$_fin" = 0 ]; then echo gone; else echo theirs; fi
}
fedora_words_in() { case $(fedora_state) in in|theirs) return 0 ;; unread) [ -n "$ON_UPDATE" ] ;; *) return 1 ;; esac; }   # unread (the entries root's alone): an update goes by kernel-words, which boot_quiet asked for first   # on is done: every entry carries our words, or the person's own change of them
kwords_out() {   # kwords_out FILE WORDS... -> FILE's words, quotes apart, WORDS taken out: what must match before and after grubby
    _kf=$1; shift
    tr -s ' \t' '  ' < "$_kf" | sed 's/"/ " /g' | awk -v w=" $* " '{ o = ""; for (i = 1; i <= NF; i++) if (index(w, " " $i " ") == 0) o = o " " $i; print o }'
}
fedora_held() {   # fedora_held WORDS -- after grubby: each file plain_keep copied differs from its copy only by WORDS
    _pk=0
    for _pf in $(plain_files fedora); do
        _pk=$((_pk + 1))
        [ -e "$TMP/keep.$_pk" ] || continue   # not there before: grubby's own /etc/kernel/cmdline
        root_read "$_pf" > "$TMP/kafter" 2>/dev/null || : > "$TMP/kafter"
        # shellcheck disable=SC2086   # the words
        [ "$(kwords_out "$TMP/kafter" $1)" = "$(kwords_out "$TMP/keep.$_pk" $1)" ] || return 1
    done
}
fedora_put() {   # the words grubby adds, recorded first; every copy compared after: only our words may differ, else all back and false
    _fn=$(fedora_new_words)
    rm -f "$TMP/kwords.old" "$TMP/kmade.old"; mkdir_private "$STATE_DIR"
    [ ! -f "$KERNEL_WORDS" ] || cp "$KERNEL_WORDS" "$TMP/kwords.old"; [ ! -f "$KERNEL_MADE" ] || cp "$KERNEL_MADE" "$TMP/kmade.old"
    printf '%s\n' "$(cat "$TMP/kwords.old" 2>/dev/null) $_fn" | tr -s ' ' | sed 's/^ //; s/ $//' > "$KERNEL_WORDS"   # recorded before the change, with the words of an earlier on
    [ -n "$_fn" ] || return 0
    root_do grubby --update-kernel=ALL --args="$_fn" </dev/null >/dev/null 2>&1 || { plain_restore fedora; fedora_back; return 1; }
    fedora_held "$_fn" || { plain_restore fedora; fedora_back; return 1; }
    # /etc/kernel/cmdline grubby made now (none before), or made at an earlier on and written again now: its sum, for off
    if { [ -e "$TMP/keep.2.none" ] || [ -f "$TMP/kmade.old" ]; } && root_exists "$ROOT/etc/kernel/cmdline"; then root_read "$ROOT/etc/kernel/cmdline" | cksum > "$KERNEL_MADE"; fi
}
fedora_forget() { rm -f "$KERNEL_WORDS" "$KERNEL_MADE"; }
fedora_back() {   # the records as this run found them, after its grubby change was put back
    if [ -f "$TMP/kwords.old" ]; then cp "$TMP/kwords.old" "$KERNEL_WORDS"; else rm -f "$KERNEL_WORDS"; fi
    if [ -f "$TMP/kmade.old" ]; then cp "$TMP/kmade.old" "$KERNEL_MADE"; else rm -f "$KERNEL_MADE"; fi
}
fedora_off() {   # the recorded words out of every entry, checked as on checks; /etc/kernel/cmdline gone only if still the one grubby made
    [ -f "$KERNEL_WORDS" ] || return 0
    FEDORA_ROOT=1
    if fedora_expands; then row todo quiet "boot: $(boot_refusal fedora-expands)"; acting=0; return 1; fi
    fedora_entries >/dev/null || { row todo quiet "$(tl 'boot: root found no entry in /boot/loader/entries')"; acting=0; return 1; }
    _fr=$(cat "$KERNEL_WORDS"); _fmade=''
    if [ -f "$KERNEL_MADE" ] && root_exists "$ROOT/etc/kernel/cmdline" && [ "$(root_read "$ROOT/etc/kernel/cmdline" | cksum)" = "$(cat "$KERNEL_MADE")" ]; then _fmade=1; fi
    if [ -n "$_fr" ]; then
        plain_keep fedora
        if ! root_do grubby --update-kernel=ALL --remove-args="$_fr" </dev/null >/dev/null 2>&1; then
            row todo quiet "$(tl 'boot: grubby failed -- run spark-shell quiet boot off')"; acting=0; return 1
        fi
        fedora_held "$_fr" || { plain_restore fedora; row todo quiet "$(tl "boot: the change touched more than spark-shell's words: undone")"; acting=0; return 1; }
    fi
    [ -z "$_fmade" ] || root_do rm -f "$ROOT/etc/kernel/cmdline"
    fedora_forget
}
boot_left() {   # boot_left on|off -- the boot left as it is, and the command to change it
    row todo quiet "$(tl 'boot: not updated -- spark-shell quiet boot %s' "$1")"; acting=0
}
boot_rebuilt() {   # boot_rebuilt grub|uki [screen] -- the rebuild, and for GRUB its artifact read back: grub.cfg carries the line (Fedora: every boot entry its words)
    boot_rebuild "$@" || return 1
    [ "$1" = grub ] || return 0
    _rs=$(boot_shape system)
    if [ "$_rs" = fedora ]; then fedora_words_in && return 0
    else root_do grep -q 'loglevel=3' "$(grub_cfg "$_rs")" 2>/dev/null && return 0; fi
    pending_add grub   # the rebuild did not hold
    [ "${2:-}" != screen ] || return 1
    row todo quiet "boot: grub.cfg does not carry the quiet line -- spark-shell on rebuilds it again"; acting=0; return 1
}
boot_off() {   # spark-shell's boot traces out, per shape found, then the rebuild; a failed one stays pending
    [ "$OS" != Darwin ] || return 0
    row_part=quiet   # no need names it here: a write that fails is said under it
    _g=0; _u=0; _m=''
    [ ! -e "$ROOT/$GRUB_DROPIN" ] || _g=1
    for f in "$ROOT/etc/default/grub" "$ROOT/etc/rc.conf" "$ROOT/$GETTY_CONF"; do [ -z "$(marked "$f" "$QUIET_MARK")" ] || _m="$_m $f"; done
    case $_m in *"$ROOT/etc/default/grub"*) _g=1 ;; esac
    { [ -e "$ROOT/$CMDLINE_DROPIN" ] || grep -qs "^$SPLASH_MARK" "$ROOT"/etc/mkinitcpio.d/*.preset; } && _u=1
    _s=0
    if screen_traces; then
        [ "${1:-}" = typed ] || config_chose BOOT_SCREEN || return 0   # off leaves another account's screen and the quiet boot it needs
        _s=1; _g=1
    fi
    [ "$_g$_u" != 00 ] || [ -n "$_m" ] || [ -f "$KERNEL_WORDS" ] || pending_has grub || pending_has uki || pending_has image || return 0
    [ -z "$ON_UPDATE" ] || { boot_left off; return 0; }
    if [ "$MODE" = dry ]; then
        [ "$_s" = 0 ] || row would quiet "$(tl 'boot: removes the boot screen: %s' "$(screen_out_list)")"
        row would quiet "boot: the boot menu and the kernel's messages back, spark-shell's boot lines removed (sudo)"; return 0
    fi
    boot_tools || return 0
    root_ready quiet || return 0
    [ "$_g" = 0 ] || pending_add grub
    [ "$_u" = 0 ] || pending_add uki
    [ "$_s" = 0 ] || { pending_add image; screen_back; }
    [ ! -e "$ROOT/$GRUB_DROPIN" ] || root_do rm -f "$ROOT/$GRUB_DROPIN"
    for f in $_m; do
        if [ "$f" = "$ROOT/etc/default/grub" ]; then grub_rest "$f" > "$TMP/f"; else marked_text "$f" "$QUIET_MARK" > "$TMP/f"; fi
        root_put "$TMP/f" "$f"
    done
    rm -f "$GRUB_OPEN"
    _held=1; fedora_off || _held=0   # Fedora: the words grubby added, and only those
    if [ "$_u" = 1 ]; then
        root_do rm -f "$ROOT/$CMDLINE_DROPIN"
        for p in "$ROOT"/etc/mkinitcpio.d/*.preset; do
            grep -qs "^$SPLASH_MARK" "$p" || continue
            LC_ALL=C sed "s/^$SPLASH_MARK//" "$p" > "$TMP/preset"; root_put "$TMP/preset" "$p"
        done
        _lc=$ROOT/$LOADER_CONF
        if root_exists "$_lc.spark-shell-orig"; then
            : > "$TMP/loader"
            if root_read "$_lc.spark-shell-orig" > "$TMP/loader.orig" && { ! root_exists "$_lc" || root_read "$_lc" > "$TMP/loader"; }; then
                font_restored "$TMP/loader" "$TMP/loader.orig" timeout ' ' > "$TMP/loader.new"
                root_put "$TMP/loader.new" "$_lc" && root_do rm -f "$_lc.spark-shell-orig"
            else
                row todo quiet "boot: root could not read /$LOADER_CONF, so its timeout stays -- spark-shell off again"; acting=0
            fi
        fi
    fi
    if pending_has image; then boot_rebuild image || _held=0; fi
    errs_off   # the way out of a failed start goes last, once no image holds the splash
    if pending_has grub; then boot_rebuild grub || _held=0; fi
    if pending_has uki; then boot_rebuild uki || _held=0; fi
    [ "$_held" = 0 ] || row ok quiet "boot: after a reboot, the boot menu and the kernel's messages are back"
}

# ------------------------------------------------ the boot screen: quiet boot's new form
# BOOT_SCREEN=yes beside QUIET_BOOT=yes (set by quiet boot on, never by a
# plain on): the quiet boot above, and
#   GRUB     two plain lines, /etc/grub.d/42_spark_shell_quiet, only where
#            GRUB's menu is hidden (a failed start keeps the distro's menu)
#   plymouth its built-in two-step style: /usr/share/plymouth/themes/
#            spark-shell-quiet (asset/boot, every file's sha256 pinned in
#            screen_sums), the Theme= line of /etc/plymouth/plymouthd.conf
#            (its first copy kept), the family's files below
#   image    the family's own rebuild of the early boot image, then update-grub
# The words are picked once, at on: the system's language, and from
# /etc/crypttab "disk password:" or "unlock disk:". Left alone with a row:
# no GRUB to write the lines, a serial console, a disk that unlocks by
# itself, an encrypted disk of a shape not proven yet (SCREEN_DISKS).
SCREEN_NAME=spark-shell-quiet
SCREEN_DIR=usr/share/plymouth/themes/$SCREEN_NAME
SCREEN_GRUB=etc/grub.d/99_spark_shell_quiet   # last: it sees a password or colors any file before it sets, and adds no entry
PLY_CONF=etc/plymouth/plymouthd.conf
SCREEN_LEFT=$STATE_DIR/plymouthd.left   # the cksum of plymouthd.conf as on left it: off puts the first copy back only over that
# the encrypted starts whose break cases passed on the VMs with this branch's final code (disk_shape's words); any
# other is left alone. Tested with the prototype, waiting for this code: debian-initramfs, ubuntu-dracut-systemd,
# fedora-dracut-systemd, opensuse-dracut-systemd, arch-sd-encrypt (Arch's systemd and sd-encrypt hooks),
# void-dracut. All: LUKS2, one disk, /boot outside it
SCREEN_DISKS=''
# GRUB's own text black after our last line, so "Loading Linux ..." never shows: the owner's word (2026-12-25), on the
# reviewer's terms: only over GRUB's default light gray and with no password, checked at start time; the menu keeps its color
GRUB_TEXT_BLACK=yes
# after a start that did not finish, Ubuntu (recordfail) and Fedora (menu_hide_ok) open the menu by themselves:
# ours opens it too, without its two lines, and starts the first entry after this many seconds
GRUB_FAILED_WAIT=30
screen_sums() {   # -> the sha256 of every file of the theme as released, and its path under asset/boot
    cat <<'EOF'
717c0b994018a024002e80927d44a19c7ce13925f32533d16a52aad2bd40fb5c spark-shell-quiet.plymouth
d53bc20900ef90098f012d534637405a9d880e5efeefc436ca3a15f05c31acc7 entry.png
f39c4fd71b58db603f8b941fc8568146ae2b0a0660b5f6749fffc9c2c0723755 bullet.png
2e9e0f867789c8d9170ad35d81b15ba5ed260f9bfe0f1bfe9a9a27238f4a0584 throbber-0001.png
f33c5f191f5f048b1fdeee1dae3636d4b3a37bd4a9a514b2df102e2e90fa7cca en/grub.txt
3150ee8971656235600eb8f7389dafdddfd3da59078e0e1edf1998e42d7caee2 en/lock.png
405c2d1a5c9b88ef2659e0dbae3b6fd6c84924be78202c370c0633bc6fbf448f en/lock-unlock.png
21977c92da2e0fdb08c6c3e767b2ad003f15fd4fedca5d837fda10b9f8b2f4c8 pt_BR/grub.txt
2cbdafb350c8ec7aa700d7d7fd5eb9de39e97544303d56edeea5da7dce6ac1a6 pt_BR/lock.png
bc6d46f0379550dfc2ff77782f8e8c3933605c613bd72ae2e4c5e3b3f568e1cb pt_BR/lock-unlock.png
2bc67d8ab02272dbebf0e6c12aa43d262424b37157ab2952041d70dd8802ef39 es/grub.txt
3cbb15f6bed4887ce7c19861024de01129c4c789aa4233a3a59dc5732925ca4f es/lock.png
4413c1ad23e34a9b8af44f0f8ef6fc748a0fd8b26f8ad53be58ef3d79a4a3bf4 es/lock-unlock.png
e6fdf4e2897f8dd10b19c3ca19047362f43bd3c481f92ca889415979b6f89471 en/panic.txt
87c7ed755ebcabbe36fda7223340f791b50a48f1ec9ce57bde56ccf860247012 pt_BR/panic.txt
76c0004f90e79bca057bccc37e739b7cdd3e5dba76377cfbe705bfc4f2dcc18c es/panic.txt
EOF
}
screen_sum() { screen_sums | awk -v p="$1" '$2 == p { print $1 }'; }   # screen_sum PATH -> its pinned sha256
os_id() { sed -n 's/^ID=//p' "${SPARK_OS_RELEASE:-/etc/os-release}" 2>/dev/null | tr -d '"' | head -1; }
screen_family() {   # screen_family SHAPE -> the family the boot screen is built for, or nothing
    case $1 in grub|void) ;; archgrub) echo arch; return 0 ;; suse) echo opensuse; return 0 ;; fedora) echo fedora; return 0 ;; *) return 0 ;; esac
    case $(os_id):$1 in debian:grub) echo debian ;; ubuntu:grub) echo ubuntu ;; void:void) echo void ;; esac
}
screen_image() {   # screen_image FAMILY -> the family's own rebuild of the early boot image
    case $1 in
        debian|ubuntu) echo 'update-initramfs -u' ;;
        void|fedora) _kv=$(uname -r); echo "dracut -f $ROOT/boot/initramfs-$_kv.img $_kv" ;;   # the running kernel's image, by its name
        opensuse) _kv=$(uname -r); echo "dracut -f $ROOT/boot/initrd-$_kv $_kv" ;;
        arch) echo 'mkinitcpio -P' ;;   # every preset: each kernel's image
    esac
}
screen_images() {   # screen_images FAMILY -> VERSION IMAGE, the early boot image of each installed kernel (its modules there), a line each
    case $1 in
        debian|ubuntu) set -- "$ROOT"/boot/initrd.img-* ;;
        void|fedora) set -- "$ROOT"/boot/initramfs-*.img ;;
        opensuse) set -- "$ROOT"/boot/initrd-* ;;
        arch)   # PRESET IMAGE: the images each preset of mkinitcpio writes
            for _ip in "$ROOT"/etc/mkinitcpio.d/*.preset; do
                [ -f "$_ip" ] || continue
                _in=${_ip##*/}; _in=${_in%.preset}
                # Read literal preset names and paths as data. A disabled fallback may still have an image line.
                awk '
                    { sub(/^[[:space:]]+/, ""); sub(/[[:space:]]+#.*/, ""); gsub(/["\047]/, "") }
                    /^PRESETS=\(.*\)/ {
                        sub(/^PRESETS=\(/, ""); sub(/\).*/, ""); listed=1
                        for (i=1; i<=NF; i++) active[$i]=1
                    }
                    /^[a-zA-Z0-9_]+_image=/ {
                        name=$0; sub(/_image=.*/, "", name)
                        sub(/^[^=]*=/, ""); sub(/[[:space:]]+$/, ""); image[name]=$0
                    }
                    END { for (name in image) if (!listed || name in active) print image[name] }
                ' "$_ip" > "$TMP/preset.images" || return 1
                while IFS= read -r _ii; do
                    # A FAT /boot may be closed to the account. Only a rebuild already given root looks inside.
                    if [ ! -f "$ROOT$_ii" ]; then
                        case $_ii in /boot/*) ;; *) return 1 ;; esac
                        [ "$MODE" = apply ] && [ -z "$ON_UPDATE" ] && root_free && root_do test -f "$ROOT$_ii" 2>/dev/null || return 1
                    fi
                    echo "$_in $ROOT$_ii"
                done < "$TMP/preset.images"
            done
            return 0 ;;
        *) return 0 ;;
    esac
    for _ii in "$@"; do
        [ -f "$_ii" ] || continue
        _iv=${_ii##*/}; _iv=${_iv#initrd.img-}; _iv=${_iv#initramfs-}; _iv=${_iv#initrd-}; _iv=${_iv%.img}
        [ -d "$ROOT/lib/modules/$_iv" ] || [ -d "$ROOT/usr/lib/modules/$_iv" ] || continue
        echo "$_iv $_ii"
    done
}
screen_image_of() {   # screen_image_of FAMILY VERSION -> the family's own rebuild of that kernel's image alone
    case $1 in
        debian|ubuntu) echo "update-initramfs -u -k $2" ;;
        void|fedora) echo "dracut -f $ROOT/boot/initramfs-$2.img $2" ;;
        opensuse) echo "dracut -f $ROOT/boot/initrd-$2 $2" ;;
        arch) echo "mkinitcpio -p $2" ;;   # a preset: its kernel's images
    esac
}
screen_built() {   # screen_built FAMILY -> the images on's rebuild writes: the running kernel's on Void, Fedora, openSUSE; the newest on Debian and Ubuntu (update-initramfs -u); every preset's on Arch
    case $1 in
        void|fedora) echo "$ROOT/boot/initramfs-$(uname -r).img" ;;
        opensuse) echo "$ROOT/boot/initrd-$(uname -r)" ;;
        arch) screen_images arch > "$TMP/images" || return 1
            cut -d' ' -f2- "$TMP/images" ;;
        *) screen_images "$1" | sort -V | tail -1 | cut -d' ' -f2- ;;
    esac
}
images_ours() {   # images_ours FAMILY -- every image on's rebuild wrote holds our theme (read back); false when one does not or none is there
    screen_built "$1" > "$TMP/built" && [ -s "$TMP/built" ] || return 1
    while IFS= read -r _ib; do image_holds "$1" "$_ib" || return 1; done < "$TMP/built"
}
image_holds() {   # image_holds FAMILY IMAGE [any] -- 0: the image holds our theme (any: or a file of ours, initramfs-tools' conf.d), 1: it does not, 2: it could not be read
    case $1 in void|fedora|opensuse) _il=lsinitrd ;; arch) _il=lsinitcpio ;; ubuntu) if dracut_here; then _il=lsinitrd; else _il=lsinitramfs; fi ;; *) _il=lsinitramfs ;; esac
    command -v "$_il" >/dev/null 2>&1 || return 2
    root_do "$_il" "$2" </dev/null > "$TMP/imglist" 2>/dev/null || return 2
    if [ "${3:-}" = any ]; then grep -qE "usr/share/plymouth/themes/$SCREEN_NAME/$SCREEN_NAME\.plymouth|(^|/)zz-$SCREEN_NAME(\.conf)?\$" "$TMP/imglist" || return 1
    else grep -q "usr/share/plymouth/themes/$SCREEN_NAME/$SCREEN_NAME.plymouth" "$TMP/imglist" || return 1; fi
}
images_clear() {   # every installed kernel's image that holds our theme, or could not be read, rebuilt one at a time (a kernel
    # update packs the theme in by itself); the first that fails or still holds it stops the rest, the rebuild stays pending, the row names it
    _cf=$(screen_family "$(boot_shape system)"); [ -n "$_cf" ] || { pending_drop image; return 0; }
    if ! screen_images "$_cf" > "$TMP/images" || { [ "$_cf" = arch ] && [ ! -s "$TMP/images" ]; }; then   # a partial list cannot prove the theme is gone
        [ "$1" = undo ] || boot_left off
        return 1
    fi
    while read -r _cv _ci; do
        _ch=0; image_holds "$_cf" "$_ci" any || _ch=$?
        # an image on wrote ($TMP/screen.redo) is rebuilt all the same: its plymouthd.conf may name our theme, which no listing shows
        [ "$_ch" != 1 ] || grep -qxF -- "$_ci" "$TMP/screen.redo" 2>/dev/null || continue
        _cc=$(screen_image_of "$_cf" "$_cv")
        # shellcheck disable=SC2086   # the family's command and its words
        if root_do $_cc </dev/null >/dev/null 2>&1; then
            _ch=0; image_holds "$_cf" "$_ci" any || _ch=$?
            [ "$_ch" != 1 ] || continue
        fi
        row todo quiet "$(tl 'boot: %s failed -- run spark-shell on again' "$_cc")"; acting=0; return 1
    done < "$TMP/images"
    pending_drop image
}
screen_readback() {   # screen_readback FAMILY -> the family's own tool that says the theme plymouth starts with
    case $1 in
        debian|void) echo plymouth-set-default-theme ;;
        ubuntu|arch|opensuse|fedora) ! command -v plymouth-set-default-theme >/dev/null 2>&1 || echo plymouth-set-default-theme ;;   # where its plymouth still has it
    esac
}
screen_extras() {   # screen_extras FAMILY -> the family's own files the boot screen needs, a path a line
    case $1 in
        debian) printf '%s\n' etc/initramfs-tools/conf.d/zz-spark-shell-quiet "$CURSOR_WORD" "$CURSOR_BACK"   # plymouth's framebuffer in the image; no cursor on the black
            [ "$FAILED_START_SHOWN" != yes ] || echo "$PANIC_SCRIPT" ;;
        void|opensuse|fedora) echo etc/dracut.conf.d/zz-spark-shell-quiet.conf ;;   # plymouth in the image
        arch) [ -n "$(arch_hooks_have plymouth)" ] || echo "$ARCH_HOOKS" ;;   # plymouth in HOOKS, where it is not yet
        ubuntu) if ubuntu_dracut; then echo etc/dracut.conf.d/zz-spark-shell-quiet.conf; else echo etc/initramfs-tools/conf.d/zz-spark-shell-quiet; [ "$FAILED_START_SHOWN" != yes ] || echo "$PANIC_SCRIPT"; fi
            printf '%s\n' "$CURSOR_WORD" "$CURSOR_BACK" ;;
        all) printf '%s\n' etc/initramfs-tools/conf.d/zz-spark-shell-quiet etc/dracut.conf.d/zz-spark-shell-quiet.conf "$ARCH_HOOKS" etc/systemd/system/plymouth-quit.service.d/zz-spark-shell-quiet.conf "$CURSOR_WORD" "$CURSOR_BACK" "$STATUS_OFF" "$PANIC_SCRIPT"; return 0 ;;
    esac
    [ "$(init_shape)" != systemd ] || [ -z "$(ply_quit_line)" ] || echo etc/systemd/system/plymouth-quit.service.d/zz-spark-shell-quiet.conf   # only where the distro's unit keeps the splash
    [ "$(init_shape)" != systemd ] || echo "$STATUS_OFF"   # status lines off before plymouth lets go of the screen
}
ply_quit_line() {   # -> the distro's own plymouth-quit.service ExecStart line with --retain-splash taken out, when it has one; nothing when it
    # quits plainly or is not there. A splash kept with nothing graphical after it leaves tty1 black (no login screen, or one that failed)
    for _qu in "$ROOT/usr/lib/systemd/system/plymouth-quit.service" "$ROOT/lib/systemd/system/plymouth-quit.service"; do
        [ -f "$_qu" ] || continue
        grep '^[[:space:]]*ExecStart=.*--retain-splash' "$_qu" | head -1 | sed 's/[[:space:]]*--retain-splash//g'
        return 0
    done
}
# Debian and Ubuntu: no cursor on the black, by a kernel word in a GRUB drop-in of ours; it comes back when plymouth quits at the end of the start
# (before any login), by the kernel's own setting. Not on Void, Arch, openSUSE or Fedora: their kernel line has no drop-in folder
CURSOR_WORD=etc/default/grub.d/zz-spark-shell-quiet-cursor.cfg
CURSOR_BACK=etc/systemd/system/plymouth-quit.service.d/zz-spark-shell-cursor.conf
# plymouthd tells systemd to stop its status lines only after it let go of the screen, so a unit that ends in between
# prints "[ OK ] Started ..." before the card. Sent sooner, on our quiet start alone (the word, and plymouth answering):
# a start with the quiet words taken out keeps every line. /bin/kill by its path: dash's own kill has no RTMIN+21
STATUS_OFF=etc/systemd/system/plymouth-quit.service.d/zz-spark-shell-status.conf
RC_LOCAL=etc/rc.local
# Void: a failed start is black under the splash, as Void's own emergency_shell never quits plymouth. A marked block of ours in /etc/rc.conf
# (inside runit/1) keeps what the start prints in a file of root's in /run and, at a failure, quits plymouth and prints its last lines before
# Void's own shell. With a line of /etc/crypttab nothing is kept (a disk's question would be hidden): plymouth quits there and then.
# FAILED_START_SHOWN: what shows a failed start through the splash, Void's block above and the panic script below; no until a VM run shows
# them (the VM run sets it yes). With no, the boot screen stays off on Void and Debian's and Ubuntu's starts go without the panic script
FAILED_START_SHOWN=yes
# Debian and Ubuntu with initramfs-tools: its panic prints why the start stopped while the splash still holds the screen, then runs
# /scripts/panic, plymouth's own first (it quits the splash). Ours, after it, only prints: the root disk's name when it is not there, and
# how to see the reason. It mounts, starts and opens nothing, and ends well on any error
PANIC_SCRIPT=etc/initramfs-tools/scripts/panic/zz-spark-shell-quiet
panic_text() {   # panic_text LANG -> our panic script, in the language picked at on
    { read -r _pn; read -r _pr; } < "$REPO/asset/boot/$1/panic.txt"
    printf '%s\n' '#!/bin/sh' '# spark-shell quiet boot on wrote this file, spark-shell quiet boot off removes it: it prints what the boot screen hid, nothing more' \
        'PREREQ="plymouth"' 'case ${1:-} in prereqs) echo "$PREREQ"; exit 0 ;; esac' '{' \
        '_r=${ROOT:-}' \
        'case $_r in UUID=*) _d=/dev/disk/by-uuid/${_r#UUID=} ;; PARTUUID=*) _d=/dev/disk/by-partuuid/${_r#PARTUUID=} ;; LABEL=*) _d=/dev/disk/by-label/${_r#LABEL=} ;; *) _d=$_r ;; esac' \
        'echo' \
        "[ -z \"\$_r\" ] || [ -e \"\$_d\" ] || printf '$_pn\\n' \"\$_r\"" \
        "printf '%s\\n' '$_pr'" \
        '} 2>/dev/null || :' 'exit 0'
}
ERRS_MARK=' #spark-shell-errors#'
errs_want() {
    printf '%s\n' '# spark-shell quiet boot on wrote these lines for a failed start, spark-shell quiet boot off removes them' \
        'case $0 in */runit/1)' \
        '_ss_errs=/run/spark-shell-boot-errors' \
        "if grep -qs '^[[:space:]]*[^#[:space:]]' /etc/crypttab; then _ss_errs=''; timeout 5 plymouth quit 2>/dev/null; elif ( umask 077; : > \"\$_ss_errs\" ) 2>/dev/null; then exec 8>&1 9>&2 >\"\$_ss_errs\" 2>&1; else _ss_errs=''; fi" \
        'emergency_shell() { timeout 5 plymouth quit 2>/dev/null; if [ -n "$_ss_errs" ]; then exec 1>&8 2>&9 8>&- 9>&-; tail -n 20 "$_ss_errs"; rm -f "$_ss_errs"; fi; . /etc/runit/functions; emergency_shell; }' \
        'esac'
}
errs_text() {   # -> /etc/rc.conf with our block for a failed start; false when the whole would not pass sh -n
    errs_want > "$TMP/errs"; marked_text "$ROOT/etc/rc.conf" "$ERRS_MARK" "$TMP/errs" > "$TMP/errs.conf"
    sh -n "$TMP/errs.conf" 2>/dev/null || return 1
    cat "$TMP/errs.conf"
}
errs_own() { marked_text "$ROOT/etc/rc.conf" "$ERRS_MARK" | grep -q '^[^#]*emergency_shell[[:space:]]*()'; }   # the person's own emergency_shell in rc.conf
errs_off() {   # our block out of /etc/rc.conf, only once no image holds the splash (the image rebuilt, the theme gone)
    [ -n "$(marked "$ROOT/etc/rc.conf" "$ERRS_MARK")" ] || return 0
    ! pending_has image && [ ! -e "$ROOT/$SCREEN_DIR" ] || return 0
    marked_text "$ROOT/etc/rc.conf" "$ERRS_MARK" > "$TMP/f"; root_put "$TMP/f" "$ROOT/etc/rc.conf"
}
rc_local_want() {   # Void: runit has no unit that ends plymouth, so rc.local does, before the services; a plymouth that does not answer holds it 5 s at most, and never fails the file
    # Decided at each start, after login-boot's line: where spark-shell's login service is going to start (linked in the set runit starts, its
    # run file there and executable, no down file) its run file quits plymouth, before greetd draws; in every other case a plain quit here,
    # tty1 back in text. A start with a warning quits here and shows what it printed
    # the running set by Void's own rule (/etc/runit/2: a kernel word that names a folder there, the last one; else default).
    # /var/service is no help: it points into /run, which stage 2 links only after rc.local. if, not &&: an rc.local with set -e goes on
    printf '%s' '_ss_rl=default; for _ss_a in $(cat /proc/cmdline 2>/dev/null); do if [ -d "/etc/runit/runsvdir/$_ss_a" ]; then _ss_rl=$_ss_a; fi; done; '
    echo "if [ -e $BOOT_LOUD ] || ! { [ -L \"/etc/runit/runsvdir/\$_ss_rl/spark-shell-login\" ] && [ -x /etc/sv/spark-shell-login/run ] && [ ! -e /etc/sv/spark-shell-login/down ]; }; then timeout 5 plymouth quit >/dev/null 2>&1 || :; [ ! -e $BOOT_LOUD ] || cat /run/spark-shell-boot-errors 2>/dev/null || :; fi"
}
rc_local_order() {   # -> true when our line comes after login-boot's, or there is no login-boot line
    LC_ALL=C awk -v q="$QUIET_MARK" -v l="$LOGIN_MARK" 'index($0, l) { lg = NR } index($0, q) { qu = NR } END { exit !(lg == 0 || qu > lg) }' "$ROOT/$RC_LOCAL" 2>/dev/null
}
rc_local_why() {   # -> why /etc/rc.local cannot end plymouth: not run at boot, or an exit before its end; nothing when it can
    [ -x "$ROOT/$RC_LOCAL" ] || { echo "$(tl 'boot screen: left alone, /etc/rc.local is not executable')"; return 0; }
    # an exit other than a last `exit 0`, or an exec, ends the file before a line added at its end (or before that exit 0)
    LC_ALL=C awk -v m="$QUIET_MARK" 'index($0, m) { next } /^[ \t]*$/ { next } { n++; l[n] = $0 }
        END { for (i = 1; i <= n; i++) if (l[i] ~ /(^|[;&| \t])(exit|exec)([ \t;]|$)/ && !(i == n && l[i] ~ /^[ \t]*exit 0[ \t]*$/)) { print "early"; exit } }' "$ROOT/$RC_LOCAL" | grep -q . || return 0
    echo "$(tl 'boot screen: left alone, /etc/rc.local can end early (an exit or an exec)')"
}
dracut_here() { [ -x "$ROOT/usr/bin/dracut" ] || [ -x "$ROOT/usr/sbin/dracut" ]; }   # dracut itself: /usr/lib/dracut also comes with initramfs-tools, by way of dracut-install
ubuntu_dracut() { dracut_here; }   # Ubuntu 25.10 and later build the image with dracut
ubuntu_dracut_text() {   # Ubuntu's dracut packs only the default theme and none of plymouth's units: ours by name, the plugins and the units as installed
    printf '%s\n' 'add_dracutmodules+=" plymouth drm "'
    _ui=''
    for _uf in "$SCREEN_NAME.plymouth" entry.png bullet.png lock.png throbber-0001.png; do _ui="$_ui /$SCREEN_DIR/$_uf"; done
    for _uf in "$ROOT"/usr/lib/*/plymouth/two-step.so "$ROOT"/usr/lib/*/plymouth/label*.so "$ROOT"/usr/lib/*/plymouth/renderers/*.so \
        "$ROOT"/usr/lib/systemd/system/plymouth-start.service "$ROOT"/usr/lib/systemd/system/plymouth-switch-root.service \
        "$ROOT"/usr/lib/systemd/system/*.wants/plymouth-start.service "$ROOT"/usr/lib/systemd/system/*.wants/plymouth-switch-root.service; do
        [ ! -e "$_uf" ] || _ui="$_ui ${_uf#"$ROOT"}"
    done
    printf 'install_items+="%s "\n' "$_ui"
}
ARCH_HOOKS=etc/mkinitcpio.conf.d/zz-spark-shell-quiet.conf   # Arch: HOOKS as /etc/mkinitcpio.conf has it, plymouth added
ARCH_KNOWN=' base udev systemd autodetect microcode modconf kms keyboard keymap sd-vconsole consolefont block encrypt sd-encrypt lvm2 mdadm_udev filesystems fsck resume plymouth '
arch_hooks() {   # -> the words of HOOKS in /etc/mkinitcpio.conf, or nothing when the line is not one spark-shell knows: one plain line,
    # known hooks alone, udev or systemd (one), encrypt or sd-encrypt after it, a plymouth of yours between them; no other file setting HOOKS
    for _ah in "$ROOT"/etc/mkinitcpio.conf.d/*.conf; do
        [ -f "$_ah" ] && [ "$_ah" != "$ROOT/$ARCH_HOOKS" ] && grep -q '^[[:space:]]*HOOKS=' "$_ah" && return 0
    done
    grep '^[[:space:]]*HOOKS=' "$ROOT/etc/mkinitcpio.conf" 2>/dev/null > "$TMP/hooks" || return 0
    [ "$(wc -l < "$TMP/hooks" | tr -d ' ')" = 1 ] || return 0
    _aw=$(sed -n 's/^[[:space:]]*HOOKS=(\([a-z0-9_ -]*\))[[:space:]]*$/\1/p' "$TMP/hooks")
    [ -n "$_aw" ] || return 0
    # shellcheck disable=SC2086   # the words
    printf '%s\n' $_aw | awk -v k="$ARCH_KNOWN" '
        index(k, " " $0 " ") == 0 { bad = 1 } { w[NR] = $0 }
        $0 == "udev" || $0 == "systemd" { if (u) bad = 1; u = NR }
        $0 == "encrypt" || $0 == "sd-encrypt" { e = NR } $0 == "plymouth" { p = NR }
        END { if (bad || !u || (e && e < u) || (p && (p < u || (e && p > e)))) exit 1 }' || return 0
    printf '%s\n' "$_aw"
}
arch_hooks_have() { case " $(arch_hooks) " in *" $1 "*) echo "$1" ;; esac; }   # arch_hooks_have WORD -> WORD when HOOKS has it
arch_hooks_want() {   # -> our mkinitcpio.conf.d file: bash, read after the person's files, plymouth after udev or systemd in HOOKS as it is then
    cat <<'HOOKS_FILE'
case " ${HOOKS[*]} " in
    *" plymouth "*) ;;
    *) _ss=(); for _sh in "${HOOKS[@]}"; do _ss+=("$_sh"); case $_sh in udev|systemd) _ss+=(plymouth) ;; esac; done; HOOKS=("${_ss[@]}"); unset _ss _sh ;;
esac
HOOKS_FILE
}
screen_extra_text() {   # screen_extra_text PATH [LANG] -> its lines
    case $1 in
        "$PANIC_SCRIPT") panic_text "${2:-en}" ;;
        "$CURSOR_WORD") echo 'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT vt.global_cursor_default=0"' ;;
        "$CURSOR_BACK") printf '%s\n' '[Service]' "ExecStartPost=-/bin/sh -c 'echo 1 > /sys/module/vt/parameters/global_cursor_default'" ;;
        "$STATUS_OFF") printf '%s\n' '[Service]' "ExecStartPre=-/bin/sh -c 'grep -qw systemd.show_status=false /proc/cmdline && timeout 2 plymouth --ping && /bin/kill -s RTMIN+21 1'" ;;
        */initramfs-tools/*) echo 'FRAMEBUFFER=y' ;;
        */dracut.conf.d/*) if [ "$(os_id)" = ubuntu ]; then ubuntu_dracut_text; else echo 'add_dracutmodules+=" plymouth "'; fi ;;
        */mkinitcpio.conf.d/*) arch_hooks_want ;;
        */plymouth-quit.service.d/*) printf '%s\n' '[Service]' 'ExecStart=' "$(ply_quit_line)" ;;
    esac
}
# Ubuntu with initramfs-tools: its plymouth hook packs the theme default.plymouth names, not plymouthd.conf's. On registers
# ours there at priority 1, below the distro's themes, and sets it, the choice it found recorded first; off and a failed on put it back
PLY_ALT=$STATE_DIR/plymouth-alternative   # "auto|manual PATH": default.plymouth as on found it
ply_alt_ours() { echo "$ROOT/$SCREEN_DIR/$SCREEN_NAME.plymouth"; }
ply_alt_query() { command -v update-alternatives >/dev/null 2>&1 && update-alternatives --query default.plymouth 2>/dev/null; }   # -> its Link, Status, Value and each Alternative; false when it is not there
ply_alt_field() { sed -n "s/^$1: //p" "$TMP/alt" | head -1; }   # ply_alt_field NAME -> that line of the last query
ply_alt_put() {   # ply_alt_put FAMILY -- ours registered and set where the alternative is there; false when it does not read back as ours
    [ "$1" = ubuntu ] && ! ubuntu_dracut || return 0
    ply_alt_query > "$TMP/alt" || return 0
    _ao=$(ply_alt_ours); _al=$(ply_alt_field Link) || _al=''; _as=$(ply_alt_field Status) || _as=''; _av=$(ply_alt_field Value) || _av=''
    if [ "$_av" != "$_ao" ] || [ ! -f "$PLY_ALT" ]; then   # on again while ours is set: the first record stays
        [ "$_av" != "$_ao" ] || { _as=auto; _av=''; }
        mkdir_private "$STATE_DIR"; printf '%s %s\n' "$_as" "$_av" > "$PLY_ALT"
    fi
    root_do update-alternatives --install "${_al:-/usr/share/plymouth/themes/default.plymouth}" default.plymouth "$_ao" 1 >/dev/null 2>&1 \
        && root_do update-alternatives --set default.plymouth "$_ao" >/dev/null 2>&1 || :
    ply_alt_query > "$TMP/alt" || :
    _av=$(ply_alt_field Value) || _av=''
    [ "$_av" = "$_ao" ] && return 0
    _rb=${_av##*/}; _rb=${_rb%.plymouth}; return 1
}
ply_alt_back() {   # default.plymouth as on found it, while ours is still its choice; then ours out of it (auto comes back by itself).
    # The record is a hint from the person's folder: --set only to a path the system lists itself, never ours, one line, absolute.
    # False when ours is still listed after the remove: our theme's files must then stay, or the choice would point to nothing
    _ao=$(ply_alt_ours)
    if ply_alt_query > "$TMP/alt" && grep -qxF "Alternative: $_ao" "$TMP/alt"; then
        _am=''; _av=''
        if [ -f "$PLY_ALT" ] && [ "$(wc -l < "$PLY_ALT" | tr -d ' ')" = 1 ]; then read -r _am _av < "$PLY_ALT" || :; fi
        case $_av in /*) ;; *) _av='' ;; esac
        [ "$_av" != "$_ao" ] || _av=''
        if [ "$(ply_alt_field Value)" = "$_ao" ]; then
            if [ "$_am" = manual ] && [ -n "$_av" ] && grep -qxF "Alternative: $_av" "$TMP/alt"; then
                root_do update-alternatives --set default.plymouth "$_av" >/dev/null 2>&1 || :
            elif [ ! -f "$PLY_ALT" ]; then
                row ok quiet "$(tl 'boot screen: the system picks the theme again')"
            fi
        fi
        root_do update-alternatives --remove default.plymouth "$_ao" >/dev/null 2>&1 || :
        if ply_alt_query > "$TMP/alt" && grep -qxF "Alternative: $_ao" "$TMP/alt"; then
            row todo quiet "$(tl 'boot screen: plymouth still lists the theme, files kept')"; acting=0; return 1
        fi
    fi
    rm -f "$PLY_ALT"
}
screen_lang() {   # -> en | pt_BR | es: the system's language; any other is English
    _sl=$(sed -n 's/^LANG=//p' "$ROOT/etc/locale.conf" "$ROOT/etc/default/locale" 2>/dev/null | tr -d '"' | head -1)
    case $_sl in pt_BR*) echo pt_BR ;; es|es_*|es.*) echo es ;; *) echo en ;; esac
}
crypt_lines() {   # -> the disks of /etc/crypttab (and Arch's crypttab.initramfs): NAME DEVICE KEY OPTIONS, comments out
    cat "$ROOT/etc/crypttab" "$ROOT/etc/crypttab.initramfs" 2>/dev/null | sed 's/#.*//' | awk 'NF >= 2'
}
crypt_typed() {   # crypt_typed KEY OPTIONS -> true for a disk that asks for a typed password: no key file, no token, no script
    case $1 in ''|none|-) ;; *) return 1 ;; esac
    case ,$2, in *,tpm2-device*|*,fido2-device*|*,pkcs11-uri*|*,keyscript=*|*,tpm2-*|*,fido2-*) return 1 ;; esac
}
crypt_unread() {   # -> true when /etc/crypttab or Arch's crypttab.initramfs is there and you cannot read it (Arch: 0600, root's)
    for _cu in "$ROOT/etc/crypttab" "$ROOT/etc/crypttab.initramfs"; do [ -r "$_cu" ] || seen_absent "$_cu" || return 0; done
    return 1
}
crypt_root_any() {   # -> yes (a line of either file is not blank and not a comment), no, or nothing when root did not answer. Root
    # runs one fixed awk on each file and prints yes or no alone, never a line of it; its exit code is never read (sudo refused ends 1 too)
    _ca=no
    for _cu in "$ROOT/etc/crypttab" "$ROOT/etc/crypttab.initramfs"; do
        if seen_absent "$_cu"; then continue; fi
        _cr=$(root_do awk 'BEGIN { a = "no" } /^[[:space:]]*[^#[:space:]]/ { a = "yes" } END { print a }' "$_cu" 2>/dev/null) || :
        case $_cr in yes) echo yes; return 0 ;; no) ;; *) return 0 ;; esac
    done
    echo "$_ca"
}
CRYPT_SEEN=$STATE_DIR/crypttab-seen   # a hint for check alone, never for on: the files' size and time when root found no disk line
GRUB_SEEN=$STATE_DIR/boot-grub-seen   # the sum of GRUB's part when on ended whole: an update reads it where /etc/grub.d is root's alone (Fedora)
crypt_seen_put() {   # on ended whole: what an update, and check, may go by where root's files cannot be read; never what an on goes by
    mkdir_private "$STATE_DIR"
    if [ -n "$_scr" ] && [ -s "$TMP/cseen" ]; then cp "$TMP/cseen" "$CRYPT_SEEN"; else rm -f "$CRYPT_SEEN"; fi
    grub_screen "$_slang" > "$TMP/gseen" && sha256_of "$TMP/gseen" > "$GRUB_SEEN" || rm -f "$GRUB_SEEN"
}
crypt_stat() { for _cu in "$ROOT/etc/crypttab" "$ROOT/etc/crypttab.initramfs"; do stat -c '%n %s %Y' "$_cu" 2>/dev/null || stat -f '%N %z %m' "$_cu" 2>/dev/null || echo "$_cu none"; done; }   # size and time, also of a 0600 file (GNU, then BSD)
screen_words() {   # -> lock (one disk with a typed password: "disk password:") or unlock (anything else: "unlock disk:"); unknown where it cannot be read
    ! crypt_unread || { echo unknown; return 0; }
    crypt_lines > "$TMP/crypt" 2>/dev/null || :
    if [ "$(wc -l < "$TMP/crypt" | tr -d ' ')" = 1 ] && read -r _cn _cd _ck _co < "$TMP/crypt" && crypt_typed "$_ck" "${_co:-}"; then echo lock; else echo unlock; fi
}
disk_shape() {   # -> none (no encrypted disk named), or the shape of the encrypted start: the system and how its early image unlocks
    if [ -z "$(crypt_lines)" ] && ! grep -qsE '(^| |")(cryptdevice|rd\.luks|luks)[.=]' "$ROOT/proc/cmdline" "$ROOT/etc/default/grub"; then echo none; return 0; fi
    if grep -qsE '^[[:space:]]*GRUB_ENABLE_CRYPTODISK=.?y' "$ROOT/etc/default/grub" "$ROOT"/etc/default/grub.d/*.cfg; then echo "$(os_id)-grub-opens"; return 0; fi   # GRUB asks before plymouth
    case $(os_id) in
        debian) echo debian-initramfs ;;
        ubuntu|fedora|opensuse*) echo "$(os_id | sed 's/^opensuse.*/opensuse/')-dracut-systemd" ;;
        void) echo void-dracut ;;
        arch) if grep -qsE '^[[:space:]]*HOOKS=.*[( ]sd-encrypt[ )]' "$ROOT/etc/mkinitcpio.conf" "$ROOT"/etc/mkinitcpio.conf.d/*.conf; then echo arch-sd-encrypt; else echo arch-encrypt; fi ;;
        *) echo "$(os_id)-encrypted" ;;
    esac
}
serial_named() {   # -> true when a serial console is named: on the kernel line, in GRUB_TERMINAL, or by a login on a serial line
    grep -qsE 'console=(tty[A-Z]|hvc)' "$ROOT/proc/cmdline" "$ROOT/etc/default/grub" "$ROOT"/etc/default/grub.d/*.cfg && return 0
    grep -qsE '^[[:space:]]*GRUB_TERMINAL[A-Z_]*=.*serial' "$ROOT/etc/default/grub" "$ROOT"/etc/default/grub.d/*.cfg && return 0
    for _sn in "$ROOT"/etc/systemd/system/*.wants/serial-getty@* "$ROOT"/etc/systemd/system/*.wants/getty@tty[A-Z]* "$ROOT"/etc/runit/runsvdir/default/agetty-tty[A-Z]* "$ROOT"/var/service/agetty-tty[A-Z]*; do
        [ -e "$_sn" ] || [ -L "$_sn" ] && return 0
    done
    grep -qsE '^[^#]*tty[A-Z]' "$ROOT/etc/inittab"
}
screen_alone() {   # screen_alone SHAPE -> why the boot screen is left alone, read without root; nothing when it may be set up
    [ "$1" != uki ] || { echo "$(tl 'boot screen: not set up with a unified kernel image, the boot stays quiet as before')"; return 0; }
    [ -n "$(screen_family "$1")" ] || { echo "$(tl 'boot screen: not set up on this system yet, the boot stays quiet as before')"; return 0; }
    _si=$(screen_image "$(screen_family "$1")"); command -v "${_si%% *}" >/dev/null 2>&1 || { echo "$(tl 'boot screen: left alone, %s is not here' "${_si%% *}")"; return 0; }
    if [ "$(screen_family "$1")" = arch ] && [ -z "$(arch_hooks)" ]; then echo "$(tl 'boot screen: left alone, the HOOKS line of /etc/mkinitcpio.conf is not one spark-shell knows')"; return 0; fi
    if [ "$(screen_family "$1")" = debian ] && dracut_here; then echo "$(tl 'boot screen: left alone, a boot image built with dracut is not proven with it yet')"; return 0; fi
    if serial_named; then echo "$(tl 'boot screen: left alone, a serial console is named')"; return 0; fi
    if [ "$1" = void ]; then
        [ "$FAILED_START_SHOWN" = yes ] || { echo "$(tl 'boot screen: not set up on this system yet, the boot stays quiet as before')"; return 0; }
        _rw=$(rc_local_why); [ -z "$_rw" ] || { echo "$_rw"; return 0; }
        ! errs_own || { echo "$(tl 'boot screen: left alone, /etc/rc.conf defines emergency_shell')"; return 0; }
        errs_text >/dev/null || { echo "$(tl 'boot screen: left alone, /etc/rc.conf would not parse with the lines for a failed start')"; return 0; }
    fi
    ! crypt_unread || return 0   # asked of root once it is given (screen_apply); never read as "no disk"
    _su=$(crypt_lines | while read -r _cn _cd _ck _co; do crypt_typed "$_ck" "${_co:-}" || { echo "$(tl 'boot screen: left alone, a disk unlocks by itself')"; break; }; done)
    [ -z "$_su" ] || { echo "$_su"; return 0; }
    _ds=$(disk_shape)
    case " none $SCREEN_DISKS " in *" $_ds "*) ;; *) echo "$(tl 'boot screen: left alone, an encrypted disk of this system is not proven with it yet')" ;; esac
}
crypt_device() {   # crypt_device DEVICE -> the device crypttab names, as a path
    case $1 in UUID=*) echo "$ROOT/dev/disk/by-uuid/${1#UUID=}" ;; PARTUUID=*) echo "$ROOT/dev/disk/by-partuuid/${1#PARTUUID=}" ;; LABEL=*) echo "$ROOT/dev/disk/by-label/${1#LABEL=}" ;; *) echo "$ROOT$1" ;; esac
}
screen_header() {   # -> why the boot screen is left alone after one read of each disk's header as root (a token: clevis, TPM, a security key; or no answer); nothing when none
    crypt_lines > "$TMP/crypt" 2>/dev/null || :
    while read -r _cn _cd _ck _co; do
        _hd=$(root_do cryptsetup luksDump "$(crypt_device "$_cd")" </dev/null 2>/dev/null) && printf '%s\n' "$_hd" | grep -q '^Tokens:' \
            && ! printf '%s\n' "$_hd" | sed -n '/^Tokens:/,/^[A-Z]/p' | grep -qE '^[[:space:]]+[0-9]+:' && continue
        echo "$(tl 'boot screen: left alone, a disk unlocks by itself or its header could not be read')"; return 0
    done < "$TMP/crypt"
}
grub_screen() {   # grub_screen LANG -> /etc/grub.d/99_spark_shell_quiet: the two lines for two seconds, an empty line above them and two spaces before each,
    # the dots one then two; then black (plymouth draws nothing). ESC opens the menu and it waits; the pager back before the menu
    { read -r _gl; read -r _ge; } < "$REPO/asset/boot/$1/grub.txt"
    printf '%s\n' '#!/bin/sh' '# spark-shell quiet boot on wrote this file, spark-shell quiet boot off removes it' "cat <<'END'"
    cat <<EOF
insmod sleep
set spark_pager=\$pager
set pager=0
set spark_menu=0
clear
if [ "\$recordfail" = 1 ]; then set spark_menu=2; fi
if [ -n "\$menu_auto_hide" -a "\$menu_hide_ok" = 0 ]; then set spark_menu=2; fi
if [ \$spark_menu = 0 ]; then
echo ""
echo "  $_gl ."
echo "  $_ge"
if sleep --interruptible 1; then
    clear
    echo ""
    echo "  $_gl .."
    echo "  $_ge"
    if sleep --interruptible 1; then true; else set spark_menu=1; fi
else set spark_menu=1; fi
clear
fi
if [ \$spark_menu = 2 ]; then
    set timeout_style=menu
    set timeout=$GRUB_FAILED_WAIT
elif [ \$spark_menu = 1 ]; then
    set timeout_style=menu
    set timeout=-1
else
    set timeout_style=hidden
    set timeout=0
EOF
    grub_text_black
    printf '%s\n' fi 'set pager=$spark_pager'
    echo END
}
grub_text_black() {   # -> GRUB's own "Loading Linux" in black, with GRUB_TEXT_BLACK on Debian, Arch, Void, openSUSE (not Ubuntu or
    # Fedora): at start time, only over GRUB's default light gray and with no password; the menu keeps its color, in a submenu too
    [ "$GRUB_TEXT_BLACK" = yes ] || return 0
    case $(os_id) in debian|arch|void|opensuse*) ;; *) return 0 ;; esac
    cat <<'EOF'
    if [ -z "$superusers" -a "$color_normal" = light-gray/black ]; then
        if [ -z "$menu_color_normal" ]; then set menu_color_normal=light-gray/black; fi
        export menu_color_normal
        set color_normal=black/black
    fi
EOF
}
ply_theme() {   # ply_theme FILE [NAME] -> FILE with the Theme= line of [Daemon] set to NAME (none: taken out), every other line kept
    LC_ALL=C awk -v t="${2:-}" '
        function put() { if (!done && t != "") print "Theme=" t; done = 1 }
        /^\[/ { if (d) put(); d = ($0 == "[Daemon]"); seen = seen || d; print; next }
        d && /^[ \t]*Theme[ \t]*=/ { put(); next }
        { print }
        END { if (!done && t != "") { if (!seen) print "[Daemon]"; else if (!d) print "[Daemon]"; print "Theme=" t } }' "$1"
}
ply_empty_out() {   # ply_empty_out FILE -> FILE without a [Daemon] section that holds no line (blank lines aside)
    LC_ALL=C awk '
        function flush() { if (held != "" && body) printf "%s", held; held = ""; body = 0 }
        /^\[/ { flush(); if ($0 == "[Daemon]") { held = $0 "\n"; next } }
        held != "" { held = held $0 "\n"; if ($0 !~ /^[ \t]*$/) body = 1; next }
        { print }
        END { flush() }' "$1"
}
ply_theme_of() { sed -n '/^\[Daemon\]/,/^\[/s/^[ \t]*Theme[ \t]*=[ \t]*//p' "$1" 2>/dev/null | head -1; }   # ply_theme_of FILE -> the theme it sets
GRUB_PART_ROOT=''
grub_part() {   # -> the text of /etc/grub.d/99_spark_shell_quiet; 1: not there, 2: not read (a folder root's alone, and no root without a password)
    if [ -r "$ROOT/$SCREEN_GRUB" ]; then cat "$ROOT/$SCREEN_GRUB"; return; fi
    ! seen_absent "$ROOT/$SCREEN_GRUB" || return 1
    [ -n "${GRUB_PART_ROOT:-}" ] || root_free || return 2   # on, once root is given; check only where root needs no password
    root_do test -f "$ROOT/$SCREEN_GRUB" 2>/dev/null || return 1
    root_do cat "$ROOT/$SCREEN_GRUB" 2>/dev/null || return 2
}
screen_whole() {   # screen_whole SHAPE [GRUB-SHA] -> LANG WORDS of the boot screen, including Void's startup lines
    [ "$1" != void ] || { [ "$(marked "$ROOT/$RC_LOCAL" "$QUIET_MARK")" = "$(rc_local_want)" ] && rc_local_order; } || return 1
    [ "$1" != void ] || [ "$(marked "$ROOT/etc/rc.conf" "$ERRS_MARK")" = "$(errs_want)" ] || return 1
    screen_files "$@"
}
screen_files() {   # screen_files SHAPE [GRUB-SHA] -- the installed theme and GRUB lines, or the lines to put back
    if [ -n "${2:-}" ]; then _wgs=$2
    else
        _wg=0; grub_part > "$TMP/grubnow" 2>/dev/null || _wg=$?
        if [ "$_wg" = 0 ]; then _wgs=$(sha256_of "$TMP/grubnow") || return 1
        elif [ "$_wg" = 2 ] && [ -n "$ON_UPDATE" ] && [ -s "$GRUB_SEEN" ]; then _wgs=$(cat "$GRUB_SEEN") || return 1   # an update, GRUB's part root's alone: the sum on kept
        else return 1; fi
    fi
    [ "$(ply_theme_of "$ROOT/$PLY_CONF")" = "$SCREEN_NAME" ] || return 1
    for _sf in spark-shell-quiet.plymouth entry.png bullet.png throbber-0001.png; do [ "$(sha256_of "$ROOT/$SCREEN_DIR/$_sf" 2>/dev/null)" = "$(screen_sum "$_sf")" ] || return 1; done
    for _sl in en pt_BR es; do   # the language: the GRUB lines it wrote
        grub_screen "$_sl" > "$TMP/grubs"; [ "$(sha256_of "$TMP/grubs")" = "$_wgs" ] || continue
        for _sx in $(screen_extras "$(screen_family "$1")"); do screen_extra_text "$_sx" "$_sl" > "$TMP/extra"; cmp -s "$TMP/extra" "$ROOT/$_sx" || return 1; done
        case $(sha256_of "$ROOT/$SCREEN_DIR/lock.png") in
            "$(screen_sum "$_sl/lock.png")") echo "$_sl lock" ;;
            "$(screen_sum "$_sl/lock-unlock.png")") echo "$_sl unlock" ;;
            *) return 1 ;;
        esac
        return 0
    done
    return 1
}
screen_out_list() {   # -> what off takes out of the boot screen, root's files by name
    _sxl=''; for _sx in $(screen_extras all); do [ ! -e "$ROOT/$_sx" ] || _sxl="$_sxl/$_sx, "; done
    [ -z "$(marked "$ROOT/etc/rc.conf" "$ERRS_MARK")" ] || _sxl="$_sxl/etc/rc.conf, "
    echo "/$SCREEN_DIR, /$SCREEN_GRUB, $_sxl the Theme line of /$PLY_CONF back"
}
screen_traces() {   # -> true when a file of the boot screen's is there (also one half made)
    [ -e "$ROOT/$SCREEN_DIR" ] || [ -L "$ROOT/$SCREEN_DIR" ] || [ -e "$ROOT/$PLY_CONF.spark-shell-orig" ] || [ -e "$ROOT/$PLY_CONF.spark-shell-none" ] && return 0
    _tg=0; grub_part >/dev/null 2>&1 || _tg=$?; [ "$_tg" != 0 ] || return 0   # GRUB's part, where it can be read (Fedora's folder is root's: the theme's files tell there)
    for _sx in $(screen_extras all); do [ ! -e "$ROOT/$_sx" ] || return 0; done
    [ -z "$(marked "$ROOT/$RC_LOCAL" "$QUIET_MARK")" ] || return 0
    [ -z "$(marked "$ROOT/etc/rc.conf" "$ERRS_MARK")" ] || return 0
    # Ubuntu's saved choice belongs to this account, even after another account removed the screen.
    if [ -f "$PLY_ALT" ] && ply_alt_query | grep -qxF "Alternative: $(ply_alt_ours)"; then return 0; fi
    return 1
}
errs_put() {   # Void: the way out of a failed start first, read back
    if errs_text > "$TMP/rcconf"; then cmp -s "$TMP/rcconf" "$ROOT/etc/rc.conf" || root_put "$TMP/rcconf" "$ROOT/etc/rc.conf"; fi
    [ "$(marked "$ROOT/etc/rc.conf" "$ERRS_MARK")" = "$(errs_want)" ] || { row todo quiet "$(tl 'boot screen: the rebuild failed, all put back')"; acting=0; return 1; }
}
rc_local_put() {   # Void: our one marked line, before a last exit 0
    rc_local_want > "$TMP/l"; marked_text "$ROOT/$RC_LOCAL" "$QUIET_MARK" "$TMP/l" exit > "$TMP/f"; cmp -s "$TMP/f" "$ROOT/$RC_LOCAL" || root_put "$TMP/f" "$ROOT/$RC_LOCAL"   # last: after login-boot's line
}
screen_put() {   # screen_put LANG WORDS FAMILY -- the theme, the GRUB lines, the family's files and the Theme= line, each checked where root alone writes; false, all put back and said, when the theme read back is not ours
    [ "$3" != void ] || errs_put || return 1
    _sd=$ROOT/$SCREEN_DIR
    if [ "${4:-}" != renew ] || ! root_exists "$_sd"; then
        root_do rm -rf "$_sd"   # a folder of ours, or a link someone left there: never followed
        root_do mkdir -p "$_sd" && root_do chmod 0755 "$_sd" 2>/dev/null || :
    fi
    for _sf in spark-shell-quiet.plymouth entry.png bullet.png throbber-0001.png; do
        root_swap "$REPO/asset/boot/$_sf" "$_sd/$_sf" 0644 "$(screen_sum "$_sf")"
    done
    _lk=$1/lock.png; [ "$2" = lock ] || _lk=$1/lock-unlock.png
    root_swap "$REPO/asset/boot/$_lk" "$_sd/lock.png" 0644 "$(screen_sum "$_lk")"
    grub_screen "$1" > "$TMP/grubs"; root_swap "$TMP/grubs" "$ROOT/$SCREEN_GRUB" 0755 "$(sha256_of "$TMP/grubs")"
    for _sx in $(screen_extras "$3"); do
        _sm=0644; [ "$_sx" != "$PANIC_SCRIPT" ] || _sm=0755
        screen_extra_text "$_sx" "$1" > "$TMP/extra"; root_swap "$TMP/extra" "$ROOT/$_sx" "$_sm" "$(sha256_of "$TMP/extra")"
    done
    [ "$3" != void ] || rc_local_put
    _pc=$ROOT/$PLY_CONF
    if root_exists "$_pc.spark-shell-orig" || root_exists "$_pc.spark-shell-none"; then :   # the first copy stays the first
    elif root_exists "$_pc"; then root_do cp -p "$_pc" "$_pc.spark-shell-orig"; root_wrote "$_pc.spark-shell-orig"
    else : > "$TMP/none"; root_put "$TMP/none" "$_pc.spark-shell-none"; fi
    { root_read "$_pc" || :; } > "$TMP/ply"
    ply_theme "$TMP/ply" "$SCREEN_NAME" > "$TMP/ply.new"; root_put "$TMP/ply.new" "$_pc"
    mkdir_private "$STATE_DIR"; cksum < "$TMP/ply.new" > "$SCREEN_LEFT"
    _rb=''
    if ! ply_alt_put "$3"; then
        [ "${4:-}" != renew ] || return 1
        screen_back
        row todo quiet "$(tl 'boot screen: plymouth reads theme %s, all put back' "${_rb:-nothing}")"; acting=0; return 1
    fi
    _rt=$(screen_readback "$3")   # read back by the family's own tool, before any rebuild
    if [ -n "$_rt" ]; then
        _rb=''; ! command -v "$_rt" >/dev/null 2>&1 || _rb=$(root_do "$_rt" 2>/dev/null) || _rb=''
        if [ "$_rb" != "$SCREEN_NAME" ]; then
            [ "${4:-}" != renew ] || return 1
            screen_back
            row todo quiet "$(tl 'boot screen: plymouth reads theme %s, all put back' "${_rb:-nothing}")"; acting=0; return 1
        fi
    fi
}
screen_back() {   # every file of the boot screen out, plymouthd.conf back: the first copy where it is as on left it, else its Theme= line alone
    if ply_alt_back; then root_do rm -rf "$ROOT/$SCREEN_DIR"; fi   # before our theme folder goes; a choice still ours keeps its files
    rm -f "$CRYPT_SEEN" "$GRUB_SEEN"   # on's records go with what they were of
    root_do rm -f "$ROOT/$SCREEN_GRUB"
    for _sx in $(screen_extras all); do root_do rm -f "$ROOT/$_sx"; done
    if [ -n "$(marked "$ROOT/$RC_LOCAL" "$QUIET_MARK")" ]; then marked_text "$ROOT/$RC_LOCAL" "$QUIET_MARK" > "$TMP/f"; root_put "$TMP/f" "$ROOT/$RC_LOCAL"; fi
    _pc=$ROOT/$PLY_CONF
    if root_exists "$_pc.spark-shell-orig" || root_exists "$_pc.spark-shell-none"; then
        { root_read "$_pc" || :; } > "$TMP/ply"
        if [ -f "$SCREEN_LEFT" ] && [ "$(cksum < "$TMP/ply")" = "$(cat "$SCREEN_LEFT")" ]; then
            if root_exists "$_pc.spark-shell-none"; then root_do rm -f "$_pc"; else root_do cp -p "$_pc.spark-shell-orig" "$_pc"; fi
        elif [ "$(ply_theme_of "$TMP/ply")" = "$SCREEN_NAME" ]; then   # changed since, still ours: the theme line alone goes back
            { root_read "$_pc.spark-shell-orig" || :; } > "$TMP/ply.orig"
            ply_theme "$TMP/ply" "$(ply_theme_of "$TMP/ply.orig")" > "$TMP/ply.new"
            if ! grep -q '^\[Daemon\]' "$TMP/ply.orig"; then ply_empty_out "$TMP/ply.new" > "$TMP/ply.out"; cp "$TMP/ply.out" "$TMP/ply.new"; fi   # our [Daemon] goes with our line
            root_put "$TMP/ply.new" "$_pc"
        fi   # a theme picked since is the person's: the file stays as it is
        root_do rm -f "$_pc.spark-shell-orig" "$_pc.spark-shell-none"
    fi
    rm -f "$SCREEN_LEFT"
}
screen_apply() {   # screen_apply SHAPE [shared] -- false on refusal, before any boot change
    _sw=$(screen_alone "$1"); [ -z "$_sw" ] || { row skip quiet "$_sw"; return 1; }
    [ -n "$PM" ] || pm_detect
    _sfam=$(screen_family "$1"); _slang=$(screen_lang); _swords=$(screen_words)
    _scr=''; [ "$_swords" != unknown ] || _scr=root   # Arch: crypttab is root's; root answers once it is given
    # an update alone goes by on's record: crypttab's size and time as on saw them, when root found no disk line
    if [ -n "$_scr" ] && [ -n "$ON_UPDATE" ] && [ -s "$CRYPT_SEEN" ] && [ "$(crypt_stat)" = "$(cat "$CRYPT_SEEN")" ]; then _swords=unlock; fi
    _shave=$(screen_whole "$1") || _shave=''
    if boot_quiet "$1" && [ -n "$_shave" ] && [ "${_shave#* }" = "$_swords" ] && ! pending_has grub && ! pending_has image; then
        ok quiet "$(tl 'boot: the boot screen, menu hidden, a quiet kernel line')"; return 0
    fi
    ! { ! boot_on "$1" && { desktop_wanted || login_wanted; } && gpu_held quiet; } || return 0
    [ -z "$ON_UPDATE" ] || { boot_left on; return 0; }
    changes=$((changes + 1))
    # shellcheck disable=SC2046
    _sfs=$( { plain_files "$1" | sed "s|^$ROOT||"; screen_extras "$_sfam" | sed 's|^|/|'; [ "$_sfam" != void ] || echo "$(tl 'a line of %s' "/$RC_LOCAL")"; } | sed 's/$/, /' | tr -d '\n')
    _sfl="$(printf '%s, ' $PKG_BOOT)"
    for _sf in spark-shell-quiet.plymouth entry.png bullet.png throbber-0001.png lock.png; do _sfl="$_sfl/$SCREEN_DIR/$_sf, "; done
    _sfl="$_sfl/$SCREEN_GRUB, $_sfs/$PLY_CONF"
    if [ ! -e "$ROOT/$PLY_CONF.spark-shell-orig" ] && [ ! -e "$ROOT/$PLY_CONF.spark-shell-none" ]; then
        if [ -e "$ROOT/$PLY_CONF" ]; then _sfl="$_sfl, /$PLY_CONF.spark-shell-orig"
        else _sfl="$_sfl, /$PLY_CONF.spark-shell-none"; fi
    fi
    need quiet "$(tl 'boot: the boot screen: %s, then %s and %s (sudo)' "$_sfl" "$(screen_image "$_sfam")" "$(grub_mkconfig "$1")")$([ -z "$_scr" ] || printf '; %s' "$(tl '/etc/crypttab not read without root')")" || return 0
    root_ready quiet || return 0
    [ "$1" != fedora ] || fedora_ready || return 0
    if [ -n "$_scr" ]; then   # before any package, file or rebuild
        case $(crypt_root_any) in
            no) _swords=unlock; crypt_stat > "$TMP/cseen"   # no line: crypt_lines is empty for the right reason, and the kernel line may still name a disk
                case " none $SCREEN_DISKS " in *" $(disk_shape) "*) ;; *) _sw=$(tl 'boot screen: left alone, an encrypted disk of this system is not proven with it yet'); row skip quiet "$_sw"; changes=$((changes - 1)); return 1 ;; esac ;;
            yes) _sw=$(tl 'boot screen: left alone, an encrypted disk of this system is not proven with it yet'); row skip quiet "$_sw"; changes=$((changes - 1)); return 1 ;;
            *) row skip quiet "$(tl 'boot screen: left alone, /etc/crypttab could not be read')"; changes=$((changes - 1)); return 1 ;;
        esac
    fi
    GRUB_PART_ROOT=1
    # read again with root: a part only root reads (Fedora's /etc/grub.d) as wanted, so nothing changes
    _shave=$(screen_whole "$1") || _shave=''
    # Fedora records what this account added. If the screen is whole and
    # grubby has nothing to add, keep the same empty record as fedora_put.
    if [ "$1" = fedora ] && [ -n "$_shave" ] && [ ! -f "$KERNEL_WORDS" ] && ! config_chose BOOT_SCREEN && [ -z "$(fedora_new_words)" ]; then
        mkdir_private "$STATE_DIR"; echo > "$KERNEL_WORDS"
    fi
    if boot_quiet "$1" && [ -n "$_shave" ] && [ "${_shave#* }" = "$_swords" ] && ! pending_has grub && ! pending_has image; then
        changes=$((changes - 1)); crypt_seen_put; ok quiet "$(tl 'boot: the boot screen, menu hidden, a quiet kernel line')"; return 0
    fi
    _sw=$(screen_header); [ -z "$_sw" ] || { row skip quiet "$_sw"; return 1; }   # before anything is installed: left alone means nothing of it
    # Only an account that never chose holds back. It can still put back a missing
    # GRUB script when the menu and every other file already match.
    if [ "${2:-}" = shared ]; then
        if ! boot_quiet "$1" || pending_has grub || pending_has image; then boot_left on; return 0
        elif seen_absent "$ROOT/$SCREEN_GRUB" && [ "$(sha256_of "$REPO/asset/boot/$_slang/grub.txt" 2>/dev/null)" = "$(screen_sum "$_slang/grub.txt")" ]; then
            grub_screen "$_slang" > "$TMP/part"
            _partsum=$(sha256_of "$TMP/part") || _partsum=''
            if [ -z "$_partsum" ] || [ "$(screen_whole "$1" "$_partsum")" != "$_slang $_swords" ] || ! grub_holds "$(grub_cfg "$1")"; then boot_left on; return 0; fi
            root_swap "$TMP/part" "$ROOT/$SCREEN_GRUB" 0755 "$_partsum"
        else boot_left on; return 0; fi
        crypt_seen_put; ok quiet "$(tl 'boot: the boot screen, menu hidden, a quiet kernel line')"; return 0
    fi
    _renew=''
    if screen_traces; then
        if [ -n "$_shave" ] && [ "${_shave#* }" = "$_swords" ] && ! pending_has image; then
            grub_refresh "$1" || { boot_left on; return 0; }
            crypt_seen_put; ok quiet "$(tl 'boot: the boot screen, menu hidden, a quiet kernel line')"; return 0
        fi
        _renew=1
    fi
    _spk=''; for _sp in $PKG_BOOT; do pkg_installed "$_sp" || _spk="$_spk $_sp"; done
    # shellcheck disable=SC2086
    if [ -n "$_spk" ] && ! pkg_install_on $_spk; then row todo quiet "$(tl 'boot screen: the packages could not be installed (%s)' "${_spk# }")"; acting=0; return 0; fi
    for _sf in spark-shell-quiet.plymouth entry.png bullet.png "$_slang/grub.txt" "$_slang/lock.png" "$_slang/lock-unlock.png" "$_slang/panic.txt" throbber-0001.png; do
        [ "$(sha256_of "$REPO/asset/boot/$_sf" 2>/dev/null)" = "$(screen_sum "$_sf")" ] && continue
        row todo quiet "$(tl 'boot screen: asset/boot/%s is not as released' "$_sf")"; acting=0; return 0
    done
    if [ -n "$_renew" ]; then
        grub_refresh "$1" renew || { boot_left on; return 0; }
        crypt_seen_put; ok quiet "$(tl 'boot: the boot screen after a reboot (Esc in the first 2 seconds opens the menu)')"; return 0
    fi
    _sold=0; ! boot_on "$1" || _sold=1
    pending_add image; pending_add grub   # before a file changes
    plain_keep "$1"
    plain_put "$1" || { screen_undo "$1" "$_sold" kept; errs_off; row todo quiet "$(tl "boot: the change touched more than spark-shell's words: undone")"; acting=0; return 0; }
    screen_put "$_slang" "$_swords" "$_sfam" || { screen_undo "$1" "$_sold" kept; errs_off; return 0; }
    _sbad="$(tl 'boot screen: the rebuild failed, all put back')"
    _sim=0
    if boot_rebuild image screen && _sim=1 && images_ours "$_sfam" && boot_rebuilt grub screen; then   # the image read back: our theme in it
        grub_holds "$(grub_cfg "$1")" && { pending_drop image; pending_drop grub; crypt_seen_put; ok quiet "$(tl 'boot: the boot screen after a reboot (Esc in the first 2 seconds opens the menu)')"; return 0; }
        _sbad="$(tl "boot screen: GRUB's new menu failed its check, all put back")"
    fi
    rm -f "$TMP/screen.redo"; [ "$_sim" = 0 ] || screen_built "$_sfam" > "$TMP/screen.redo" 2>/dev/null || :   # the images on wrote: rebuilt without our files and read back
    pending_add image   # on's own rebuild may have held: the images it wrote hold the theme until undo rebuilds them
    screen_back; screen_undo "$1" "$_sold" || :   # an image rebuild that fails here has its own row: what stays pending
    if [ "$_sfam" = void ] && pending_has image; then   # an image not rebuilt may still hold the splash: the way out stays until one is
        ! errs_text > "$TMP/rcconf" || root_put "$TMP/rcconf" "$ROOT/etc/rc.conf"
    else errs_off; fi
    rm -f "$TMP/screen.redo"
    if [ "$_sfam" = arch ] && pending_has image; then boot_left on
    else
        _retry='spark-shell quiet boot on'
        row todo quiet "$_sbad -- $_retry"; acting=0
    fi
}
boot_owned() {   # root's own, never a link or writable by others; tests run root_do as the fixture's owner
    root_do test ! -L "$1" && root_do test -O "$1" && root_do ls -ldn "$1" | awk 'substr($1,6,1)=="-" && substr($1,9,1)=="-" {ok=1} END {exit !ok}'
}
grub_keep() {   # the prior menu can predate the screen or be absent on an interrupted first setup
    ! root_exists "$_menu" && return 0
    root_do test -f "$_menu" && root_do cp "$_menu" "$_keep/menu.tmp" && root_do mv "$_keep/menu.tmp" "$_keep/grub.cfg"
}
grub_recover() {   # a power cut may leave the last good menu beside the new one
    boot_owned "$_keep" && root_do test -d "$_keep" || return 1
    if root_exists "$_keep/menu.tmp"; then boot_owned "$_keep/menu.tmp" && root_do rm -f "$_keep/menu.tmp" || return 1; fi
    root_do test ! -L "$_keep/grub.cfg" || return 1
    if root_exists "$_keep/grub.cfg"; then
        boot_owned "$_keep/grub.cfg" && root_do test -f "$_keep/grub.cfg" || return 1
        if grub_holds "$_menu"; then root_do rm -f "$_keep/grub.cfg" || return 1
        else root_do mv -f "$_keep/grub.cfg" "$_menu" || return 1; fi
    fi
    _saved_extras=$(screen_extras all) || return 1
    if root_exists "$_copies"; then
        boot_owned "$_copies" && root_do test -d "$_copies" && screen_copies leftover "$_copies" && root_do rmdir "$_copies" || return 1
    fi
    screen_copies leftover "$_keep" && root_do rmdir "$_keep"
}
screen_copies() {   # keep|back|drop|leftover DIR -- save Unix modes on the root disk even when /boot is FAT
    if [ "$1" = keep ]; then
        root_do test ! -L "$ROOT/$SCREEN_DIR" || return 1
        if root_exists "$ROOT/$SCREEN_DIR"; then boot_owned "$ROOT/$SCREEN_DIR" && root_do test -d "$ROOT/$SCREEN_DIR" || return 1; fi
    fi
    _ix=0
    for _item in "$SCREEN_GRUB" "$PLY_CONF" "$SCREEN_DIR"/spark-shell-quiet.plymouth "$SCREEN_DIR"/entry.png "$SCREEN_DIR"/bullet.png "$SCREEN_DIR"/throbber-0001.png "$SCREEN_DIR"/lock.png $_saved_extras; do
        _ix=$((_ix + 1)); _save=$2/screen.$_ix
        case $1 in
            keep)
                root_exists "$ROOT/$_item" || continue
                root_do test -f "$ROOT/$_item" && root_do test ! -L "$ROOT/$_item" && root_do cp -p "$ROOT/$_item" "$_save" || return 1 ;;
            back) ! root_exists "$_save" || root_do mv -f "$_save" "$ROOT/$_item" || root_stop "$ROOT/$_item" ;;
            leftover) ! root_exists "$_save" || { boot_owned "$_save" && root_do rm -f "$_save"; } || return 1 ;;
            drop) set -- "$@" "$_save" ;;
        esac
    done
    if [ "$1" = drop ]; then shift 2; root_do rm -f "$@"; fi
}
screen_renew() {   # after a failed renewal, keep the account's choice and retry the image at the next on
    pending_add image
    screen_put "$_slang" "$_swords" "$_sfam" renew && boot_rebuild image screen && images_ours "$_sfam"
}
grub_refresh() {   # keep the previous menu beside it and check only the new one
    _menu=$(grub_cfg "$1") || return 1
    _keep=$_menu.spark-shell-keep; _copies=$ROOT/etc/.spark-shell-boot-keep
    root_do test ! -L "$_menu" && root_do test ! -L "$_keep" || return 1
    ! root_exists "$_keep" || grub_recover || return 1
    if [ "${2:-}" = renew ]; then _saved_extras=$(screen_extras "$_sfam") || return 1; fi
    root_do mkdir -m 0700 "$_keep" 2>/dev/null || return 1
    if [ "${2:-}" = renew ]; then root_do mkdir -m 0700 "$_copies" 2>/dev/null || { root_do rmdir "$_keep"; return 1; }; fi
    _held=1
    if grub_keep && { [ "${2:-}" != renew ] || screen_copies keep "$_copies"; }; then
        pending_add grub; plain_keep "$1"
        if plain_put "$1" && { [ "${2:-}" != renew ] || screen_renew; } && boot_rebuilt grub screen && grub_holds "$_menu"; then _held=0
        else
            if root_exists "$_keep/grub.cfg"; then root_do mv -f "$_keep/grub.cfg" "$_menu" || root_stop "$_menu"; fi
            if [ "${2:-}" = renew ]; then screen_copies back "$_copies"; pending_add image; fi
            plain_restore "$1"; [ "$1" != fedora ] || fedora_back
        fi
    fi
    if [ "${2:-}" = renew ]; then screen_copies drop "$_copies" && root_do rmdir "$_copies" || return 1; fi
    root_do rm -f "$_keep/menu.tmp" "$_keep/grub.cfg" && root_do rmdir "$_keep" || return 1
    [ "$_held" = 0 ] || return 1
    [ "${2:-}" != renew ] || pending_drop image
    pending_drop grub
}
grub_holds() {   # the new grub.cfg holds our part exactly once and passes GRUB's own script check
    _gc=$1
    [ "$(root_do grep -c "^### BEGIN /$SCREEN_GRUB ###" "$_gc" 2>/dev/null)" = 1 ] || return 1
    for _gk in grub-script-check grub2-script-check; do
        command -v "$_gk" >/dev/null 2>&1 || continue
        root_do "$_gk" "$_gc" >/dev/null 2>&1; return
    done
    return 1
}
screen_undo() {   # screen_undo SHAPE OLD [kept] -- after a boot screen that did not hold: the plain form's files as they were, the keys say off (QUIET_BOOT too where no quiet boot was there before), the boot rebuilt as it was (kept: nothing was rebuilt yet)
    plain_restore "$1"
    [ "$1" != fedora ] || fedora_back
    if config_chose BOOT_SCREEN; then config_set BOOT_SCREEN no; BOOT_SCREEN=no; fi
    [ "$2" = 1 ] || { config_set QUIET_BOOT no; QUIET_BOOT=no; }
    if [ "${3:-}" = kept ]; then pending_drop image; pending_drop grub; return 0; fi
    _uh=0; boot_rebuild image undo || _uh=1; boot_rebuild grub || _uh=1
    return "$_uh"
}

console_apply() {   # after the renders: the palette at boot, the font, a quiet login and boot; macOS: the profile
    if palette_mine; then palette_boot; fi   # another account's palette at boot stays as it is, with no row; theme NAME takes it
    terminal_apply
    font_apply
    if [ "$QUIET_LOGIN" = yes ] || config_chose QUIET_LOGIN; then login_apply; fi   # an account that never chose leaves the computer's as it is, with no row
    if [ "$QUIET_BOOT" = yes ] || config_chose QUIET_BOOT; then boot_apply; fi
}
console_off() {   # off: every one handed back
    palette_off ours
    terminal_off
    font_off
    login_off
    boot_off
}


cmd_quiet() {   # quiet [login|boot [on|off]]
    config_load
    pm_detect
    case ${1:-} in
        '') quiet_show login; quiet_show boot; return ;;
        login|boot) ;;
        *) refuse_in quiet "$1 is not known here (login or boot)" ;;
    esac
    what=$1
    case ${2:-} in
        '') quiet_show "$what"; return ;;
        on|off) [ $# -eq 2 ] || refuse_in quiet "one switch at a time: spark-shell quiet $what on|off" ;;
        *) refuse_in quiet "$2 is not known here (on or off)" ;;
    esac
    [ "$OS" != Darwin ] || refuse_in quiet "macOS has no login notice or boot menu to quiet."
    if [ "$what" = boot ] && [ "$2" = on ]; then
        why=$(boot_refusal "$(boot_shape)"); [ -z "$why" ] || refuse_in quiet "$why"
        boot_warning "$(boot_shape)"
    fi
    if [ "$2" = on ]; then val=yes; else val=no; fi
    if [ "$what" = login ]; then
        [ "$MODE" = dry ] || { [ "$QUIET_LOGIN" = "$val" ] && config_chose QUIET_LOGIN; } || config_set QUIET_LOGIN "$val"   # typed: a choice, also when it was no already (#513)
        QUIET_LOGIN=$val; export QUIET_LOGIN; login_apply
    else
        [ "$MODE" = dry ] || { [ "$QUIET_BOOT" = "$val" ] && config_chose QUIET_BOOT; } || config_set QUIET_BOOT "$val"   # typed: a choice, also when it was no already (#513)
        [ "$MODE" = dry ] || [ "$BOOT_SCREEN" = "$val" ] || config_set BOOT_SCREEN "$val"   # asked by name: the boot screen with it
        QUIET_BOOT=$val; BOOT_SCREEN=$val; export QUIET_BOOT BOOT_SCREEN
        if [ "$val" = no ]; then boot_off typed; else boot_apply; fi
    fi
    case $what$val in
        loginyes) verb_close "The login is quiet: a bare login prompt from the next login." ;;
        loginno) verb_close "The login is as the distro made it from the next login." ;;
        bootyes) verb_close "The boot is quiet from the next boot." ;;
        *) verb_close "The boot is as the distro made it from the next boot." ;;
    esac
}
quiet_show() {   # quiet_show login|boot -- one row
    if [ "$OS" = Darwin ]; then printf '%-6s na: macOS has no login notice or boot menu to quiet\n' "$1"; return 0; fi
    if [ "$1" = login ]; then
        if [ "$QUIET_LOGIN" = yes ]; then echo "$(tl 'login  on: a bare login prompt, no notice, no kernel line')"
        else echo "$(tl "login  off: the distro's notice and the kernel line (spark-shell quiet login on)")"; fi
        return 0
    fi
    why=$(boot_refusal "$(boot_shape)")
    if [ -n "$why" ]; then echo "$(tl 'boot   na: %s' "$why")"
    elif [ "$QUIET_BOOT" = yes ] && [ "$BOOT_SCREEN" = yes ]; then echo "$(tl 'boot   on: the boot screen, no boot menu, no kernel messages')"
    elif [ "$QUIET_BOOT" = yes ]; then echo "$(tl 'boot   on: no boot menu, no kernel messages')"
    else echo "$(tl "boot   off: the boot menu and the kernel's messages (spark-shell quiet boot on)")"; fi
}
check_quiet() {
    if [ "$OS" = Darwin ]; then chk quiet ok "na (macOS)"; return; fi
    st=ok; say=''; wrem=''
    if [ "$QUIET_LOGIN" = yes ]; then
        if login_quiet; then say="login quiet"; else say="login loud"; st=fail; fi
    elif config_chose QUIET_LOGIN; then
        if login_traces; then say=$(in_english tl 'login still quiet (QUIET_LOGIN=no)'); st=fail; else say="login loud"; fi
    elif login_quiet; then say="login quiet"   # an account that never chose: the computer's state, never a FAIL of this account's
    else say="login loud"; fi
    shape=$(boot_shape); kind=$(boot_kind "$shape")
    if [ "$QUIET_BOOT" = yes ]; then
        case $shape in
            wsl) say="$say, boot na (WSL)" ;;
            arch) say="$say, boot na (no unified kernel image)" ;;
            grub2) say="$say, boot na (grub2-mkconfig)" ;;
            nogrub) say="$say, boot na (no GRUB)" ;;
            suse-bls|grubfile|fedora-expands) say="$say, boot na" ;;
            *)
                if [ "$shape" = fedora ] && [ -f "$KERNEL_WORDS" ] && [ "$(fedora_state)" = unread ]; then say="$say, $(in_english tl 'boot entries not read')"; [ "$st" = fail ] || { st=warn; wrem=$(in_english tl 'spark-shell check as root reads it'); }
                elif ! boot_quiet "$shape"; then say="$say, boot loud"; st=fail
                elif pending_has "$kind" || pending_has image; then say="$say, boot quiet but its rebuild failed"; st=fail
                elif [ "$shape" = fedora ] && [ "$(fedora_state)" = theirs ]; then say="$say, $(in_english tl "a boot entry lost a quiet word of spark-shell's and stays as yours")"; [ "$st" = fail ] || { st=warn; wrem=$(in_english tl 'edit it with grubby'); }
                elif [ "$kind" = grub ] && [ "$shape" != fedora ] && [ -r "$(grub_cfg "$shape")" ] && ! grep -q 'loglevel=3' "$(grub_cfg "$shape")"; then say="$say, boot loud (grub.cfg lacks the quiet line)"; st=fail
                elif _cl=loglevel=3 && { [ "$shape" != fedora ] || _cl=$(cut -d' ' -f1 "$KERNEL_WORDS"); } && [ -n "$_cl" ] && [ -r "$ROOT/proc/cmdline" ] && ! grep -q -- "$_cl" "$ROOT/proc/cmdline"; then
                    say="$say, boot quiet after a reboot"; [ "$st" = fail ] || st=warn
                else say="$say, boot quiet"; fi ;;
        esac
    elif config_chose QUIET_BOOT && { config_chose BOOT_SCREEN || ! screen_traces; } && { [ -e "$ROOT/$GRUB_DROPIN" ] || [ -e "$ROOT/$CMDLINE_DROPIN" ] || pending_has grub || pending_has uki \
         || [ -f "$KERNEL_WORDS" ] || [ -n "$(marked "$ROOT/etc/default/grub" "$QUIET_MARK")$(marked "$ROOT/etc/rc.conf" "$QUIET_MARK")" ]; }; then
        say="$say, $(in_english tl 'boot still quiet (QUIET_BOOT=no)')"; st=fail
    elif boot_quiet "$shape"; then   # never chose: the computer's state, never a FAIL of this account's
        if [ "$kind" = grub ] && [ "$shape" != fedora ] && [ -r "$(grub_cfg "$shape")" ] && ! grep -q 'loglevel=3' "$(grub_cfg "$shape")"; then say="$say, boot loud (grub.cfg lacks the quiet line)"
        elif [ -r "$ROOT/proc/cmdline" ] && ! grep -q 'loglevel=3' "$ROOT/proc/cmdline"; then say="$say, boot quiet after a reboot"
        else say="$say, boot quiet"; fi
    else say="$say, boot loud"; fi
    # a line of ours a person edited, so its mark is gone, is theirs: it stays, and the row says so
    if grep -v "$QUIET_MARK\$" "$ROOT/etc/default/grub" 2>/dev/null | grep -qF "\$GRUB_CMDLINE_LINUX_DEFAULT $QUIET_WORDS"; then
        say="$say, $(in_english tl "a quiet line in /etc/default/grub lost spark-shell's mark and stays as yours")"; [ "$st" = fail ] || { st=warn; wrem=$(in_english tl 'edit or remove it in /etc/default/grub'); }
    fi
    rem="spark-shell on (sudo once)"; wrem=${wrem:-"reboot: the next boot is quiet"}
    if [ "$QUIET_BOOT" = yes ] && [ "$BOOT_SCREEN" = yes ] && [ -z "$(boot_refusal "$shape")" ]; then
        _cw=$(in_english screen_alone "$shape"); _ch=$(screen_whole "$shape") || _ch=''
        _cwd=$(screen_words); _cgr=0; grub_part >/dev/null 2>&1 || _cgr=$?
        # Arch: crypttab is root's; the same size and time as when on's root found no disk line is that answer still
        if [ "$_cwd" = unknown ] && [ -s "$CRYPT_SEEN" ] && [ "$(crypt_stat)" = "$(cat "$CRYPT_SEEN")" ]; then _cwd=unlock; fi
        if [ -n "$_cw" ] && screen_traces; then say="$say, $(in_english tl 'the boot screen no longer fits: %s' "${_cw#boot screen: }")"; st=fail; rem=$(in_english tl 'spark-shell quiet boot on again, or off')
        elif [ -n "$_cw" ]; then :   # left alone, as on said
        elif [ -d "$ROOT/$SCREEN_DIR" ] && [ ! -r "$ROOT/$SCREEN_DIR/throbber-0001.png" ]; then say="$say, $(in_english tl 'the boot screen not read')"; [ "$st" = fail ] || { st=warn; wrem=$(in_english tl 'spark-shell check as root reads it'); }
        elif [ "$shape" = void ] && [ -e "$ROOT/$SCREEN_DIR" ] && [ "$(marked "$ROOT/etc/rc.conf" "$ERRS_MARK")" != "$(errs_want)" ]; then
            say="$say, $(in_english tl "the boot screen, and /etc/rc.conf lost spark-shell's lines for a failed start")"; [ "$st" = fail ] || { st=warn; wrem=$(in_english tl 'spark-shell quiet boot on again, or off'); }
        elif [ "$_cgr" = 2 ]; then say="$say, $(in_english tl 'the boot screen not read')"   # Fedora: GRUB's part is root's alone, and no root without a password: ok
        elif [ -z "$_ch" ]; then say="$say, $(in_english tl 'the boot screen not whole')"; st=fail
        elif [ "$_cwd" = unknown ]; then say="$say, $(in_english tl 'the boot screen, /etc/crypttab not read')"; [ "$st" = fail ] || { st=warn; wrem=$(in_english tl 'spark-shell quiet boot on again, or off'); }
        elif [ "$_cwd" != "${_ch#* }" ]; then say="$say, $(in_english tl "the boot screen's disk words no longer fit /etc/crypttab")"; st=fail; rem=$(in_english tl 'spark-shell quiet boot on again, or off')
        else
            say="$say, $(in_english tl 'the boot screen')"
            ! { grub_part 2>/dev/null | grep -q 'black/black'; } || say="$say, $(in_english tl "GRUB's messages hidden (spark-shell quiet boot off brings them back)")"
        fi
    # a FAIL only for an account that chose no; one that never chose gets the computer's state, ok and no remedy (#524)
    elif [ "$BOOT_SCREEN" = yes ] && config_chose QUIET_BOOT && [ "$QUIET_BOOT" = no ] && screen_traces; then
        say="$say, $(in_english tl 'the boot screen')"; st=fail; rem=$(in_english tl 'spark-shell quiet boot on again, or off')
    elif [ "$shape" = archgrub ] && [ "$QUIET_BOOT" = no ] && pending_has image; then
        say="$say, $(in_english tl 'the boot screen not read')"; st=fail; rem='spark-shell quiet boot off'
    elif config_chose BOOT_SCREEN && [ "$BOOT_SCREEN" != yes ] && screen_traces; then say="$say, $(in_english tl 'the boot screen still on (BOOT_SCREEN=no)')"; st=fail
    elif screen_traces; then say="$say, $(in_english tl 'the boot screen')"
    fi
    if [ "$st" = fail ] && [ "$BOOT_SCREEN" = yes ] && screen_traces && serial_named; then rem='spark-shell quiet boot off'; fi
    case $st in
        ok) chk quiet ok "$say" ;;
        warn) chk quiet warn "$say" "$wrem" ;;
        *) chk quiet fail "$say" "$rem" ;;
    esac
}
