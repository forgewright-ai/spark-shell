# shellcheck extended-analysis=false
# ------------------------------------------------------------- the console
# sets: CONSOLE_AGAIN CONSOLE_COLORS CONSOLE_RGB CONSOLE_UNIT CURSOR_ON PALETTE_MARK POINTER_SEEN QUIET_MARK QUIET_WORDS REBUILD SPLASH_MARK TERMINAL_SEEN
# reads: CONFIG_DIR MODE NOTES_DIR OS PALETTE_DIR ROOT STATE_DIR
# Four config keys, each written by its verb and applied by `on`: THEME
# (a palette name, or none), CONSOLE_FONT ("FACE SIZE", empty: the console
# keeps its font), QUIET_LOGIN and QUIET_BOOT (yes|no). `off` hands every
# one back. A root file is found by spark-shell's own marks and names:
#   ~/.config/spark/theme.env     the palette, 20 THEME_* keys (spark reads it too)
#   FILE.spark-shell-orig         a root file as it was before spark-shell
#   lines ending ` #spark-shell-palette#` or ` #spark-shell-quiet#`
#   zz-spark-shell-quiet.*        the GRUB and the kernel image drop-ins
# Every root path is under ROOT (SPARK_SHELL_ROOT in the tests), even the
# ones only read (/run/systemd, /sys, /proc), so a fixture pins the shape.
CONSOLE_COLORS=$CONFIG_DIR/console-colors          # the escapes, sent at a console login
CONSOLE_RGB=$CONFIG_DIR/console-colors.rgb         # setvtrgb's three lines, read by root at boot
mkdir_state() { mkdir_private "$STATE_DIR" && mkdir -p "$@"; }     # mkdir_state DIR... -- under the state, made 0700 first
# a lock is a file made with O_EXCL (set -C), never mkdir's answer: uutils' mkdir before
# 0.11 (Ubuntu 26.04) says yes to a folder that is there
lock_take() { ( set -C; : > "$1" ) 2>/dev/null; }   # lock_take PATH -- true when this call made PATH, false when it was there
lock_take_fresh() { [ -z "$(find "$1" -maxdepth 0 -mmin +1 2>/dev/null)" ] || lock_drop "$1"; lock_take "$1"; }   # lock_take_fresh PATH -- lock_take, a lock left over a minute by a pass that was killed dropped first
lock_drop() { rm -f "$1" 2>/dev/null || rmdir "$1" 2>/dev/null || :; }   # lock_drop PATH -- the lock gone, file or folder
private_dirs() {   # the state, the themes and the notes made 0700; a link is left as it is
    _pd=''
    for _d in "$STATE_DIR" "$PALETTE_DIR" "$NOTES_DIR"; do
        [ -d "$_d" ] && [ ! -L "$_d" ] || continue
        # shellcheck disable=SC2086   # the mode, the links, the owner's number: split on purpose
        _pl=$(ls -ldn "$_d"); set -- $_pl
        [ "$3" = "$(id -u)" ] || continue
        case $1 in ????------*) continue ;; esac   # nothing for the group or the others: private already
        if [ "$MODE" = dry ]; then row would private "${_d#"$HOME"/} yours alone (0700)"; continue; fi
        chmod go-rwx "$_d" 2>/dev/null && _pd="$_pd ${_d#"$HOME"/}"
    done
    [ -z "$_pd" ] || row ok private "yours alone now (0700):$_pd"
}
REBUILD=$STATE_DIR/boot-rebuild                    # a boot rebuild that has not held yet: grub | uki, one a line
TERMINAL_SEEN=$STATE_DIR/terminal.seen             # macOS: the palette and font Terminal.app's profile has
POINTER_SEEN=$STATE_DIR/pointer.seen               # the spark pointer's version a running sway last loaded
CONSOLE_UNIT=etc/systemd/system/spark-shell-console.service
PALETTE_MARK=' #spark-shell-palette#'
QUIET_MARK=' #spark-shell-quiet#'
SPLASH_MARK='#spark-shell-quiet# '
CURSOR_ON=$(printf '\033[?25h')
# the quiet kernel line: quiet and loglevel=3 silence the kernel, splash
# hands Plymouth the boot, systemd.show_status=false keeps the unit lines
# off, udev.log_level=3 quiets the initramfs, fbcon=nodefer stops the flicker
QUIET_WORDS='quiet splash loglevel=3 systemd.show_status=false udev.log_level=3 fbcon=nodefer'

is_wsl() {   # WSL, read once: WSL_DISTRO_NAME is set, or the kernel says microsoft
    if [ -z "${_WSL:-}" ]; then if [ "$OS" != Darwin ] && { [ -n "${WSL_DISTRO_NAME:-}" ] || grep -qis microsoft "$ROOT/proc/version"; }; then _WSL=yes; else _WSL=no; fi; fi
    [ "$_WSL" = yes ]
}
init_shape() {   # -> systemd | runit | none: what boots this Linux
    if [ -d "$ROOT/run/systemd/system" ]; then echo systemd
    elif [ -d "$ROOT/etc/runit" ]; then echo runit
    else echo none; fi
}
CONSOLE_AGAIN='spark-shell on (sudo once)'   # a check's remedy where root writes
console_linux() { [ "$OS" != Darwin ] && ! is_wsl; }   # a Linux with a console of its own
root_ready() {   # root_ready ROW -- a root to write with, asked once; else a todo row and false
    sudo_deferred "$1" "spark-shell on terminal" && return 1
    if ! root_can; then row todo "$1" "root is needed -- spark-shell on at a terminal (sudo once)"; acting=0; return 1; fi
    root_sudo_once "the console" || { row todo "$1" "sudo refused -- spark-shell on at a terminal (sudo once)"; acting=0; return 1; }
}
# under /boot (a vfat ESP, dmask 0077) a user cannot see a file: root tests
# and reads there, and a failed chmod is no error (vfat has no modes)
root_exists() { [ -e "$1" ] || root_do test -e "$1" 2>/dev/null; }   # root_exists PATH
# polkit's rules folder is closed to every account but polkitd's on many systems (Void, Arch: 0700 or 0750). A rule
# there shows nothing to a test of yours: read that way, spark-shell wrote its rule again at every on, over one the
# admin had changed, and off dropped its record and left the rule. Root looks instead, where root answers without a
# password or once you gave one (ask).
seen_absent() {   # seen_absent PATH -> true when you can tell PATH is not there: the nearest folder above it that exists lets you look inside
    _sa=$1
    while [ ! -e "$_sa" ] && [ ! -L "$_sa" ]; do
        _sp=$(dirname "$_sa")
        if [ -d "$_sp" ]; then [ -x "$_sp" ]; return; fi
        [ "$_sp" != "$_sa" ] || return 1
        _sa=$_sp
    done
    return 1
}
root_rule_state() {   # root_rule_state PATH [ask] -> none, link, its cksum, or hidden: closed to you, and no root looked (none to look without asking, or the one asked gave no answer)
    if [ -L "$1" ]; then echo link; return 0; fi
    if [ -f "$1" ] && [ -r "$1" ]; then cksum < "$1"; return 0; fi
    if seen_absent "$1"; then echo none; return 0; fi
    [ -n "${2:-}" ] || [ -n "$ROOT" ] || sudo -n true 2>/dev/null || { echo hidden; return 0; }
    # one look, as root. No answer (sudo refused, or its time ran out) is not "none there": that read as a rule to
    # write again, and at off as nothing to take back
    _rr=$(root_do sh -c 'if [ -L "$1" ]; then echo link; elif [ -e "$1" ]; then cksum < "$1"; else echo none; fi' sh "$1" 2>/dev/null) || _rr=''
    echo "${_rr:-hidden}"
}
rule_calls() {   # rule_calls STATE RECORDED NEW -> what a rule this code writes calls for, in STATE (root_rule_state's word): write (none there, or ours and of another release), keep (as NEW, and recorded so), adopt (as NEW, with no record of it: ours all the same), preserved (a link, or neither as NEW nor as RECORDED), look (hidden and not known to be as NEW)
    case $1 in
        none) echo write ;;
        link) echo preserved ;;
        hidden) if [ -n "$2" ] && [ "$2" = "$3" ]; then echo keep; else echo look; fi ;;
        "$3") if [ "$2" = "$3" ]; then echo keep; else echo adopt; fi ;;   # byte for byte what this code writes
        *) if [ -n "$2" ] && [ "$1" = "$2" ]; then echo write; else echo preserved; fi ;;
    esac
}
rule_standing() { rule_calls "$(root_rule_state "$1" "${4:-}")" "$2" "$3"; }   # rule_standing PATH RECORDED NEW [ask] -> rule_calls' word for the rule at PATH, looked at once
rule_take() {   # rule_take PATH RECORDED -> gone (as RECORDED: removed), none (not there), changed (a link, or not as RECORDED: left), or nothing where root gave no answer. One root step: what is removed is what was looked at
    root_do sh -c 'if [ -L "$1" ]; then echo changed; elif [ ! -e "$1" ]; then echo none; elif [ "$(cksum < "$1")" = "$2" ]; then rm -f "$1" && echo gone; else echo changed; fi' sh "$1" "$2" 2>/dev/null || :
}
root_bytes() { root_do tee "$2" < "$1" 2>&1 >/dev/null; }   # root_bytes SRC DST -> the system's words when DST could not be written. SRC is opened as you, never as root: a link of yours to a file you cannot read is refused here, and is not copied for everyone to read
root_try() {   # root_try SRC DST [MODE] -- a root file written from SRC; a new one takes MODE (0644). False when it could not be written, root_why the system's words: for a step that has its own row for that
    _new=0; root_exists "$2" || _new=1
    root_why=$(root_do mkdir -p "$(dirname "$2")" 2>&1) && root_why=$(root_bytes "$1" "$2" 2>&1) || { root_why=$(root_said "$root_why"); return 1; }
    root_why=''
    [ "$_new" = 0 ] || root_do chmod "${3:-0644}" "$2" 2>/dev/null || true
    root_wrote "$2"
}
root_sudoers() {   # root_sudoers SRC DST -- a sudoers file: written beside DST under a name sudo does not read, checked there, where root alone can change it, then moved onto DST
    root_try "$1" "$2.spark-shell-new" 0440 && root_do visudo -cf "$2.spark-shell-new" >/dev/null 2>&1 && root_do mv -f "$2.spark-shell-new" "$2" && { root_wrote "$2"; return 0; }
    root_do rm -f "$2.spark-shell-new" 2>/dev/null || :
    return 1
}
# a write that failed was once said to have worked: this returned the chmod's status, and where a step asked (root_put
# A B && rm the copy kept of B) the copy went after a restore that had not happened. It ends the run now, with a row
root_put() { root_try "$@" || root_stop "$2"; }   # root_put SRC DST [MODE] -- root_try, and the run ends where it fails (root_stop)
root_sha256() {   # root_sha256 FILE -> its sha256, 64 hex letters, or nothing; root sums it only where you cannot read it (Fedora's /etc/grub.d is root's alone)
    if [ -r "$1" ]; then _rh=$(sha256_of "$1"); else _rh=$(root_do sha256sum "$1" 2>/dev/null) || _rh=''; _rh=${_rh%% *}; fi
    case $_rh in *[!0-9a-f]*|'') return 0 ;; esac
    [ "${#_rh}" != 64 ] || printf '%s\n' "$_rh"
}
root_swap() {   # root_swap SRC DST MODE [SHA256] -- a root program put in place by a rename: Linux refuses a write to a running binary. With SHA256, the bytes are checked where root alone can change them. A step that fails ends the run, and no half-made file stays beside the program
    root_why=$(root_do mkdir -p "$(dirname "$2")" 2>&1) && root_why=$(root_bytes "$1" "$2.spark-shell-new" 2>&1) && root_why=$(root_do chmod "$3" "$2.spark-shell-new" 2>&1) \
        && { [ -z "${4:-}" ] || [ "$(root_sha256 "$2.spark-shell-new")" = "$4" ] || { root_why='its sha256 is not the pinned one'; false; }; } \
        && root_why=$(root_do mv -f "$2.spark-shell-new" "$2" 2>&1) && { root_why=''; root_wrote "$2"; return 0; }
    root_why=$(root_said "$root_why")
    root_do rm -f "$2.spark-shell-new" 2>/dev/null || :
    root_stop "$2"
}
root_read() {   # root_read FILE -> its bytes (root when a user cannot read it); false when absent or unreadable
    if [ -r "$1" ]; then cat "$1"; else root_do cat "$1" 2>/dev/null; fi
}
# a marked line ends with the mark; off deletes exactly those (LC_ALL=C:
# the bytes pass through untouched, a last line with no newline stays so)
marked() {   # marked FILE MARK -> the lines carrying MARK, the mark off
    [ -f "$1" ] || return 0
    LC_ALL=C awk -v m="$2" 'length($0) >= length(m) && substr($0, length($0) - length(m) + 1) == m { print substr($0, 1, length($0) - length(m)) }' "$1"
}
marked_text() {   # marked_text FILE MARK [LINESFILE [exit]] -> FILE without MARK's lines, then LINESFILE's lines marked
    # (with exit: before a last `exit 0`, where rc.local still runs them)
    [ -f "$1" ] || { [ -z "${3:-}" ] || LC_ALL=C sed "s/\$/$2/" "$3"; return 0; }
    _open=0; [ -z "$(tail -c1 "$1")" ] || _open=1   # the last line has no newline
    LC_ALL=C awk -v m="$2" -v open="$_open" -v add="${3:-}" -v ex="${4:-}" '
        function add_lines(   l) { while ((getline l < add) > 0) print l m }
        { k = !(length($0) >= length(m) && substr($0, length($0) - length(m) + 1) == m); if (k) line[++n] = $0 }
        END {
            if (!k) open = 0
            last = n; while (last > 0 && line[last] ~ /^[ \t]*$/) last--
            at = n + 1; if (add != "" && ex != "" && last > 0 && line[last] ~ /^[ \t]*exit 0[ \t]*$/) at = last
            for (i = 1; i <= n; i++) {
                if (i == at) add_lines()
                printf "%s%s", line[i], (i == n && open && !(add != "" && at > n)) ? "" : "\n"
            }
            if (add != "" && at > n) add_lines()
        }' "$1"
}


status_console() {   # the font and quiet rows of status
    if [ "$OS" = Darwin ]; then printf '  font  %-16s %s\n' "$(term_font)" "Terminal.app's profile (spark-shell font FACE SIZE)"
    elif is_wsl; then printf '  font  %-16s %s\n' na "WSL has no console"
    elif [ -z "$CONSOLE_FONT" ]; then printf '  font  %-16s %s\n' unset "the console keeps its font (spark-shell font list)"
    else printf '  font  %-16s %s\n' "$CONSOLE_FONT" "$(font_file "$(console_shape)")"; fi
    if [ "$OS" = Darwin ]; then printf '  quiet %-16s %s\n' na "macOS has no login notice or boot menu"; return 0; fi
    l=off; [ "$QUIET_LOGIN" != yes ] || l=on
    b=off; [ "$QUIET_BOOT" != yes ] || b=on
    [ -z "$(boot_refusal "$(boot_shape)")" ] || b=na
    printf '  quiet %-16s %s\n' "login $l" "boot $b (spark-shell quiet login|boot on|off)"
}
