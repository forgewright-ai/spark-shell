# shellcheck extended-analysis=false
# --- core: the paths, the rows, the flags, the temp folder and the traps
# sets: CONFIG CONFIG_DIR LAYOUT_NOT_APPS LAYOUT_ON LAYOUT_SHELLS MODE NL OS PULSE ROOT ROWS_QUIET SPARK_CONFIG_DIR STATE_DIR TAB THEME_ENV TMP VERBOSE YES
# reads: LANG_DIR LANG_FN LANG_NOW LETTERS_AWK REPO
OS=$(uname -s)
CONFIG_DIR=${XDG_CONFIG_HOME:-$HOME/.config}/spark-shell
CONFIG=$CONFIG_DIR/config
SPARK_CONFIG_DIR=${XDG_CONFIG_HOME:-$HOME/.config}/spark
THEME_ENV=$SPARK_CONFIG_DIR/theme.env
STATE_DIR=${XDG_STATE_HOME:-$HOME/.local/state}/spark-shell
in_time() {   # in_time SECONDS CMD... -> CMD's status, or 124 when it had not ended by then (TERM, and KILL 2 s on); macOS has no timeout(1).
    # The watcher's own status says whether it fired, as a TERM'd CMD can be waited for before the watcher has ended
    _itc=$1; shift
    "$@" & _itp=$!
    ( _itf=0; trap 'kill "$_its" 2>/dev/null; exit "$_itf"' TERM; _its=''; sleep "$_itc" & _its=$!; wait "$_its"
      _itf=124; kill -TERM "$_itp" 2>/dev/null || exit 124
      sleep 2 & _its=$!; wait "$_its"; kill -KILL "$_itp" 2>/dev/null; exit 124 ) & _itw=$!   # one deaf to TERM: KILL 2 s on
    _itr=0; wait "$_itp" 2>/dev/null || _itr=$?
    kill -TERM "$_itw" 2>/dev/null || :
    _itx=0; wait "$_itw" 2>/dev/null || _itx=$?
    [ "$_itx" -ne 124 ] || return 124
    return "$_itr"
}
mkdir_private() { [ -d "$1" ] || (umask 077 && mkdir -p "$1"); }   # mkdir_private DIR -- 0700, when absent
# What a call starts and leaves running holds nothing of its starter's: no descriptor past 2, and none of the names a
# dialog's host gives its provider for them (its consent and agent endpoints at 9 and 8, its lifetime pipe past 9,
# where a dash redirection cannot name it). A bar, a pad or a browser started from a page would else keep the page's
# endpoints for as long as it runs, and hand them to all it starts.
#   apart CMD... </dev/null >/dev/null 2>&1 &     CMD in a session of its own; $! is CMD's own pid
# The caller says where 0, 1 and 2 go and adds the &: apart never returns, so it is only ever a background job's or
# a subshell's last word. CMD is a program, not a function of this script. With nothing held past 9 and no name
# said, or without python3, it closes 3 to 9 and leaves the session to setsid, or to a deaf ear for HUP.
#   apart --here CMD...     the same, in its starter's session: for what its starter ends by pid or by group
apart() {
    _aph=apart; if [ "${1:-}" = --here ]; then _aph=here; shift; fi
    # the whole close needs python3, and only where sh cannot do it: a pipe or a socket past 9 is held, or a host's name is said
    _apw=${SPARK_SHELL_AUTH_FD:-}${SPARK_SHELL_AUTH_AGENT_FD:-}${SPARK_SHELL_LIFETIME_FD:-}
    for _apf in /dev/fd/*; do
        case ${_apf##*/} in ?) ;; *) if [ -p "$_apf" ] || [ -S "$_apf" ]; then _apw=held; fi ;; esac
    done
    if [ -n "$_apw" ] && [ -r "${REPO:-}/lib/apart.py" ] && command -v python3 >/dev/null 2>&1; then   # no file to run: the sh close, never a launch that starts nothing
        exec python3 -I "$REPO/lib/apart.py" "$_aph" "$@"
    fi
    exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&-
    unset SPARK_SHELL_AUTH_FD SPARK_SHELL_AUTH_AGENT_FD SPARK_SHELL_LIFETIME_FD
    [ "$_aph" = apart ] || exec "$@"
    if command -v setsid >/dev/null 2>&1; then exec setsid "$@"; fi
    trap '' HUP; exec "$@"
}
TAB=$(printf '\t')
NL='
'
# rows: ok | would | skip | todo; apply says what changed, --dry-run says all
MODE=apply
VERBOSE=0
YES=0       # --yes: on, on desktop and quiet boot on go ahead without asking
LAYOUT_ON=''   # where a layout opens: desktop | terminal, forced by --desktop | --terminal; else where you ask from
todo=0
would=0   # the would rows printed: a dry run's last line counts them
acting=0
todos=0   # the todo rows printed: a verb's closing line says when one is left
failed=0    # the writes that failed, and what the first of them says: no receipt is said over one
failed_said=''
row_part=''   # the part the step under way names in its rows: a write as root that fails is said under it
run_verb=''   # an on or an off under way, as it was asked ("on desktop"): when it stops at a failure its last lines say the ways on
root_why=''   # the system's last words on a write as root that failed
text_width() {   # text_width TEXT -> _tw, the characters it shows (a cell each), not its bytes: ${#TEXT} counts bytes in dash; plain ASCII costs no process; the printable characters by name, as title_plain does (a range follows the locale in macOS's sh)
    case $1 in *[!ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789\ \!\"\#\$\%\&\'\(\)\*+,./:\;\<=\>\?@\[\\\]^_\`\{\|\}~-]*) _tw=$(printf '%s' "$1" | LC_ALL=C tr -d '\200-\277' | wc -c); _tw=$((_tw)) ;; *) _tw=${#1} ;; esac
}
wrap_text() {   # wrap_text WIDTH -> stdin's lines broken at spaces, WIDTH characters at most (not bytes); one longer word breaks at the width, never inside a character
    LC_ALL=C awk -v w="$1" '
        function cw(s,   t) { t = s; gsub(/[\200-\277]/, "", t); return length(t) }
        { n = split($0, a, " "); out = ""; ow = 0
          if (n == 0) { print ""; next }
          for (k = 1; k <= n; k++) {
              x = a[k]; xw = cw(x)
              while (xw > w) {
                  if (out != "") { print out; out = ""; ow = 0 }
                  c = 0; p = 0
                  for (j = 1; j <= length(x); j++) { b = substr(x, j, 1); if (b !~ /[\200-\277]/) { if (c == w) break; c++ } p = j }
                  print substr(x, 1, p); x = substr(x, p + 1); xw = cw(x)
              }
              if (out == "") { out = x; ow = xw } else if (ow + 1 + xw <= w) { out = out " " x; ow += 1 + xw } else { print out; out = x; ow = xw }
          }
          print out }'
}
row_pad() { _rp=$1; text_width "$1"; while [ "$_tw" -lt "$2" ]; do _rp="$_rp "; _tw=$((_tw + 1)); done; }   # row_pad TEXT WIDTH -> _rp, TEXT and spaces to WIDTH letters: printf's %-12s pads bytes in dash
row_widths() {   # -> _rswk and _rswl, the language's columns: its longest status word and label (contexts status and part), 16 letters at most (a longer label keeps one space before its words), read once from its catalog
    _rsw=$LANG_NOW
    # shellcheck disable=SC2046   # two numbers
    set -- $(LC_ALL=C awk "$LETTERS_AWK"'
        /^msgctxt "(part|status)"$/ { c = $2; next }
        c != "" && /^msgstr "/ { n = clen(substr($0, 9, length($0) - 9))
            if (c == "\"status\"") { if (n > k) k = n } else if (n > l) l = n
            c = "" }
        END { print k, (l > 16 ? 16 : l) }' "$LANG_DIR/$LANG_NOW.po" 2>/dev/null)
    _rswk=${1:-6}; _rswl=${2:-12}
}
row_said() {   # row_said KIND LABEL -> _rsk and _rsl, the status word and the label in the person's language (contexts status and part), padded to the language's columns (#514)
    [ "${_rsw:-}" = "$LANG_NOW" ] || row_widths
    _lgt="status|$1"; _tr "$_lgt" || _lgt=$1; row_pad "$_lgt" "$_rswk"; _rsk=$_rp
    _lgt="part|$2"; _tr "$_lgt" || _lgt=$2; row_pad "$_lgt" "$_rswl"; _rsl=$_rp
}
ROWS_QUIET=''   # set by an on that acts, with no -v: the rows of the steps that acted (ok, render, link) go unsaid, and root_list names what was written as root (#514)
row() {   # row KIND LABEL [WORDS] -- one row of on, off and the verbs: in English as it always was, else its status word and label from the catalog
    case ${ROWS_QUIET:-}:$1 in
        1:ok|1:render|1:link) ;;
        *) if [ -z "${LANG_FN:-}" ]; then printf '%-6s %-12s %s\n' "$1" "$2" "${3:-}"; else row_said "$1" "$2"; printf '%s %s %s\n' "$_rsk" "$_rsl" "${3:-}"; fi ;;
    esac
    [ "$1" != would ] || would=$((would + 1))
    [ "$1" != todo ] || { todos=$((todos + 1)); [ -z "${TMP:-}" ] || printf '%s\n' "$2" 2>/dev/null >> "$TMP/todo.parts" || :; }   # the parts left to the person: on's ending names only the rest (plan_part_in)
}
size_mb() { echo "$(( ($1 + 500000) / 1000000 )) MB"; }   # size_mb BYTES -> "310 MB": decimal megabytes, as a download says them
fetching() {   # fetching PART WHAT [BYTES] -- the row a fetch prints as it starts, so no step is silent for minutes; none in a dry run, whose would row says it
    [ "$MODE" != dry ] || return 0
    row fetch "$1" "$2${3:+, $(size_mb "$3")}"
}
fetch_to() {   # fetch_to URL FILE -- a download over https alone: a stall under 1 KiB/s for a minute ends a try, two more follow; false with no FILE left
    curl -fsSL --proto '=https,file' --proto-redir '=https' --connect-timeout 30 --speed-limit 1024 --speed-time 60 --retry 2 -o "$2" "$1" 2>/dev/null || { rm -f "$2"; return 1; }
}
notice_put() {   # notice_put SOURCE TARGET -- alongside the files installed from an upstream archive
    cmp -s "$1" "$2" && return 0
    [ "$MODE" != dry ] || return 0
    [ ! -d "$2" ] || return 1
    _notmp=$(mktemp "$2.XXXXXX") || return 1
    cp "$1" "$_notmp" && mv -f "$_notmp" "$2" && return 0
    rm -f "$_notmp"
    return 1
}
write_failed() { row todo "$1" "$2"; [ "$failed" -gt 0 ] || failed_said=$2; failed=$((failed + 1)); }   # write_failed PART WORDS
dry_close() { if [ "$would" -eq 0 ]; then echo "$(tl 'Nothing to do')"; else echo "$(tl '%s to do' "$would")"; fi; }
loud() { [ "$MODE" = dry ] || [ "$VERBOSE" = 1 ]; }
ok() { if loud || [ "$acting" = 1 ]; then row ok "$1" "${2:-}"; fi; acting=0; }
skip() { if loud; then row skip "$1" "${2:-}"; fi; acting=0; }
need() {
    row_part=$1
    todo=$((todo + 1))
    if [ "$MODE" = dry ]; then row would "$1" "${2:-}"; return 1; fi
    acting=1
    return 0
}
LAYOUT_SHELLS="sh bash zsh dash fish ksh sudo doas su pkexec"     # a shell or a way to root: in no layout
# what runs, writes, sends or ends what its arguments name, and is often a need's own word (watch, find, time): never the
# model's to open; a desktop entry that starts with one opens as the entry says
LAYOUT_NOT_APPS="$LAYOUT_SHELLS ash csh tcsh mksh yash rbash nu pwsh busybox run0 runuser sg newgrp chroot unshare nsenter bwrap setpriv \
flatpak-spawn distrobox-enter toolbox watch watchexec entr env xargs parallel nohup timeout time setsid nice ionice chrt taskset stdbuf \
unbuffer script expect flock strace ltrace gdb screen dtach abduco at batch crontab systemd-run systemctl loginctl busctl gdbus gio dex \
gtk-launch dbus-run-session dbus-launch dbus-send start-stop-daemon sv find fd rm rmdir unlink shred mv cp dd ln tee truncate install \
mkdir touch mkfifo mknod chmod chown chgrp split csplit tar unzip curl wget aria2c ssh sshpass scp sftp rsync nc ncat netcat socat telnet \
ftp openssl python python2 python3 pypy perl ruby node deno bun php lua luajit awk gawk mawk nawk sed tclsh wish guile java R Rscript julia ghci make \
cmake ninja cargo rustc go gcc cc clang git npm npx pnpm yarn pip pipx uv uvx kill pkill killall reboot poweroff halt shutdown zzz"
# Only update can continue after a refused password. Never prompt again in
# that run, even if a cached permission expires while downloading files.
update_sudo=''
as_root() { case ${update_sudo:-} in denied) return 1 ;; cached) sudo -n "$@" ;; *) if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi ;; esac; }
sudo_needed() { printf '%s (sudo)' "$(tl 'needs an administrator')"; }
sudo_deferred() {   # sudo_deferred ROW COMMAND [WHAT] -- true if this step must wait
    [ "$update_sudo" = denied ] || return 1
    row todo "$1" "${3:+$3 -- }$(sudo_needed) -- $2"
    acting=0
}
sudo_upfront() {
    [ "$MODE" = apply ] || return 0
    [ "$(id -u)" -ne 0 ] || return 0
    [ "$OS" = Darwin ] && return 0              # brew never needs root
    case ${SPARK_SHELL_MOVED:-} in v*) update_sudo=denied ;; esac
    [ -z "${_onu:-}" ] || update_sudo=denied
    command -v sudo >/dev/null 2>&1 || return 0
    if sudo -n true 2>/dev/null; then
        [ -z "$update_sudo" ] || update_sudo=cached
        return 0
    fi
    [ -t 0 ] || [ "${SPARK_SHELL_TEST_TTY:-}" = sudo ] || return 0
    # what for, a list in the person's language: whole names from the catalog, a comma between them (#499)
    what=$(tl 'the packages')
    if desktop_wanted; then pm_detect; ! seat_needed || what="$what, $(tl 'seatd for the desktop')"; fi
    if login_wanted; then what="$what, $(tl 'the login screen')"; fi
    if [ -n "$THEME$CONSOLE_FONT" ] || [ "$QUIET_LOGIN$QUIET_BOOT" != nono ]; then what="$what, $(tl 'the console')"; fi
    printf '%s\n' "$(tl 'spark-shell needs sudo once, now: %s.' "$what")"
    _refused=''
    trap '_refused=1' INT
    sudo -v || _refused=1
    trap 'exit 130' INT
    if [ -n "$_refused" ]; then
        [ "$update_sudo" != denied ] || return 0
        echo "spark-shell: $(sudo_needed)" >&2; exit 1
    fi
    [ -z "$update_sudo" ] || update_sudo=cached
}
# ROOT is empty on a machine; SPARK_SHELL_ROOT=DIR (tests) prefixes every
# root path and makes root_do a plain call: no sudo, systemctl from PATH
ROOT=${SPARK_SHELL_ROOT:-}
# Debian keeps the administrator's tools (nft, wpa_cli, iw, rfkill) in sbin, off a person's PATH: without them the
# firewall's helper was never installed there and Wi-Fi found no tool. They go last, so a tool of yours still answers first.
[ "$OS" != Linux ] || case :$PATH: in *:"$ROOT/usr/sbin":*) ;; *) PATH=$PATH:$ROOT/usr/sbin:$ROOT/sbin; export PATH ;; esac
# SPARK_SHELL_TEST_SUDO (tests, with ROOT alone): the full path of the suite's stand-in sudo, never a sudo found by name
root_do() {
    [ "${update_sudo:-}" != denied ] || return 1
    [ -n "$ROOT" ] || { as_root "$@"; return; }
    case ${SPARK_SHELL_TEST_SUDO:-} in '') "$@" ;; /*) "$SPARK_SHELL_TEST_SUDO" "$@" ;; *) return 1 ;; esac
}
root_said() { printf '%s\n' "$1" | tail -1 | sed 's/.*: //'; }   # root_said TEXT -> what a program said last, without its own name and the path before it
# what an on wrote as root, from where it was written (root_try, root_sudoers, root_swap, the links, usermod), never from the
# plan: its rows are unsaid without -v, so its last lines name each file and each group joined (the security reviewer, #514)
root_wrote() {   # root_wrote PATH -- a root file this run wrote; one inside a folder of spark-shell's own is named by that folder
    [ "$MODE" = apply ] && [ -n "${TMP:-}" ] || return 0
    _rwp=/${1#"$ROOT"}
    case $_rwp in */plymouthd.conf.spark-shell-orig) ;; *.spark-shell-new|*.spark-shell-orig) return 0 ;; esac
    _rwp=$(printf '%s\n' "$_rwp" | sed 's://*:/:g; s:^\(.*/spark-shell\)/.*:\1/:')
    grep -qxF "f $_rwp" "$TMP/root.done" 2>/dev/null || printf 'f %s\n' "$_rwp" >> "$TMP/root.done"
}
root_joined() {   # root_joined GROUP ACCOUNT -- an account this run added to a group
    [ "$MODE" = apply ] && [ -n "${TMP:-}" ] || return 0
    grep -qxF "g $1 $2" "$TMP/root.done" 2>/dev/null || printf 'g %s %s\n' "$1" "$2" >> "$TMP/root.done"
}
root_turned() {   # root_turned UNIT on|off -- a service, or the default target, this run turned on or off as root; the last word counts
    [ "$MODE" = apply ] && [ -n "${TMP:-}" ] || return 0
    printf 's %s %s\n' "$1" "$2" >> "$TMP/root.done"
}
root_removed() {   # the login screen this run removed
    [ "$MODE" = apply ] && [ -n "${TMP:-}" ] || return 0
    grep -qx 'r login' "$TMP/root.done" 2>/dev/null || printf 'r login\n' >> "$TMP/root.done"
}
row_always() { ROWS_QUIET='' row "$@"; }
rows_quiet() { [ "$MODE" = dry ] || [ "$VERBOSE" = 1 ] || ROWS_QUIET=1; }   # an on that acts: the rows of its steps go unsaid; -v says them, a dry run says each
root_list() {   # an on's closing list: the root files it wrote, the groups it added an account to, the services it turned on or off and a login screen it removed, once each; nothing when it changed none, or with -v (each row said it)
    [ -n "${ROWS_QUIET:-}" ] && [ -s "${TMP:-}/root.done" ] || return 0
    printf '\n%s\n' "$(tl 'changed as root:')"
    sed -n 's/^f /  /p' "$TMP/root.done"
    awk '$1 == "g" { if (!($2 in a)) { o[++n] = $2; a[$2] = $3 } else a[$2] = a[$2] ", " $3 }
         END { for (i = 1; i <= n; i++) printf "  %s: %s\n", o[i], a[o[i]] }' "$TMP/root.done"
    _rlon=$(tl on); _rloff=$(tl off)   # a unit's name is never translated, its state is
    awk -v on="$_rlon" -v off="$_rloff" '$1 == "s" { if (!($2 in s)) o[++n] = $2; s[$2] = $3 }
         END { for (i = 1; i <= n; i++) printf "  %s: %s\n", o[i], (s[o[i]] == "on" ? on : off) }' "$TMP/root.done"
    ! grep -qx 'r login' "$TMP/root.done" || printf '  %s\n' "$(tl 'login screen: removed')"
    : > "$TMP/root.done"
}
root_stop() {   # root_stop PATH -- a write as root failed, root_why its reason: one row says it and the run ends there. Nothing is undone and nothing more is tried: what is half done is the person's to see, with the ways on
    row todo "${row_part:-root}" "$1 could not be written${root_why:+: $root_why}"
    run_closing
    run_verb=''
    exit 1
}
run_closing() {   # the last lines of an on or an off that stopped at a step that failed: what stays, and the ways on from there. Proposed, never done for the person: on was asked for, not off
    case $run_verb in
        on*) root_list   # what it wrote before it stopped
             printf '%s\n' "spark-shell $run_verb: stopped there. What it did before stays done" \
                 "  spark-shell $run_verb again goes on from there, once that is fixed" \
                 "  spark-shell off puts back what spark-shell changed (spark-shell off --dry-run shows it first)" ;;   # the whole off, whatever was asked: off desktop and off login put back a part, and this on did more than that part
        off*) printf '%s\n' "spark-shell $run_verb: stopped there. What it has not put back yet is still kept" \
                  "  spark-shell $run_verb again goes on from there, once that is fixed" ;;
    esac
}
root_can() {   # is there a root to write with (now, or at a tty)? SPARK_SHELL_ROOT_NONE (tests) answers no
    [ -z "${SPARK_SHELL_ROOT_NONE:-}" ] && [ "${update_sudo:-}" != denied ] || return 1
    [ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || sudo -n true 2>/dev/null || { command -v sudo >/dev/null 2>&1 && [ -t 0 ]; }
}
root_sudo_once() {   # root_sudo_once [WHAT] -- the password, once, said why (a no-op after sudo_upfront)
    [ -z "$ROOT" ] || return 0
    [ "$(id -u)" -ne 0 ] || return 0
    sudo -n true 2>/dev/null && return 0
    [ -z "$update_sudo" ] || return 1
    printf '%s\n' "$(tl 'spark-shell needs sudo once, now: %s.' "${1:-the console}")"
    sudo -v
}
spark_bin() {   # -> spark's path, or nothing: PATH, then ~/.local/bin (a non-login ssh shell lacks it)
    if command -v spark >/dev/null 2>&1; then command -v spark
    elif [ -x "$HOME/.local/bin/spark" ]; then printf '%s\n' "$HOME/.local/bin/spark"; fi
}
TMP=$(mktemp -d)
PULSE=''
core_stop_call() {   # command-owned workers and observers never outlive the CLI
    [ -z "${CALL_WORKER:-}" ] || { provide_stop_worker "$CALL_WORKER"; wait "$CALL_WORKER" 2>/dev/null || :; }
    ! command -v wifi_session_stop >/dev/null 2>&1 || wifi_session_stop
    ! command -v vpn_session_stop >/dev/null 2>&1 || vpn_session_stop
}
# an on or an off that ends badly, however it does (a step this program has no row for, a signal), says the ways on too
trap '_xs=$?; core_stop_call; [ -z "${CURSOR_AWAY:-}" ] || printf "\033[?25h" 2>/dev/null || :; [ -z "$run_verb" ] || [ "$_xs" = 0 ] || run_closing; rm -rf "$TMP"; [ -z "$PULSE" ] || kill "$PULSE" 2>/dev/null' EXIT
trap 'exit 141' PIPE   # dash otherwise skips EXIT when a caller closes stdout
trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM   # a signal ends it through the EXIT trap: TMP never stays behind

