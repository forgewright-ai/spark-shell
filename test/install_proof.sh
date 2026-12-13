#!/bin/sh
# test/install_proof.sh -- spark-shell installed, taken off and upgraded for real, on this family, as a plain user.
#
#   SPARK_SHELL_FENCE=ci FAMILY=NAME sh test/install_proof.sh       as root, in CI's bare family container, python3 and sudo in
#
# What the suite and test/install_test.py hold with stand-ins, here with the family's own package manager and a real
# sudo: (1) a person's clone at this commit, `spark-shell on desktop` at a terminal: the missing packages go in through
# the product's own install path, timed; (2) `spark-shell off`: the home is as it was but for a short list written
# below, the person's own files byte for byte, and nothing of spark-shell's is left under /etc or in the user's
# groups; (3) the upgrade: the release before this commit set up as a person has it, a setting of their own added,
# then this commit's `on --yes` over it, as `spark-shell update` ends: check finds the settings files current and the
# setting is still there.
#
# It gives a plain user of the container sudo with no password, which a person's machine never gets from spark-shell:
# only where SPARK_SHELL_FENCE says ci, as root, and where the first process is no machine's init. No boot, no sign-in
# and no seat: those are a machine's proof.
set -eu
REPO=$(cd "$(dirname "$0")/.." && pwd)
U=grace; H=/home/$U; C=$H/.spark-shell
[ "${SPARK_SHELL_FENCE:-}" = ci ] && [ "$(id -u)" = 0 ] || { echo "install_proof: CI's container alone, as root (it writes a sudoers file and installs packages)" >&2; exit 2; }
case $(cat /proc/1/comm 2>/dev/null) in systemd|runit|init|openrc-init|'') echo "install_proof: this is a machine with an init, not CI's container" >&2; exit 2 ;; esac
command -v sudo >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 && command -v git >/dev/null 2>&1 || { echo "install_proof: sudo, python3 and git first" >&2; exit 2; }

fail=0
ok() { printf '  ok   %s\n' "$1"; }
bad() { fail=$((fail + 1)); printf '  FAIL %s   %s\n' "$1" "${2:-}"; }
as_user() { su "$U" -c "cd '$H' && $1"; }   # as_user COMMAND -- as the plain user, no terminal
at_terminal() {   # at_terminal COMMAND -- as the plain user at a terminal: a pty on its input and output, a question answered when it is asked (pacman drops what was typed before it asks): yes, or Enter where it offers its own choice. Ten minutes at most, then status 124
    python3 -I - su "$U" -c "cd '$H' && $1" <<'PTY'
import os, pty, select, subprocess, sys, time
ours, theirs = pty.openpty()
run = subprocess.Popen(sys.argv[1:], stdin=theirs, stdout=theirs, stderr=theirs)
os.close(theirs)
said = b""
end = time.monotonic() + 600
while True:
    if time.monotonic() > end:   # a question nobody answers: said, with the words it stopped at, never waited out
        run.kill()
        os.write(1, b"\ninstall proof: no end after ten minutes; the last words were above\n")
        sys.exit(124)
    ready, _, _ = select.select([ours], [], [], 1)
    if not ready:
        if run.poll() is not None:
            break
        continue
    try:
        data = os.read(ours, 4096)
    except OSError:   # the terminal's other end closed: the command ended
        break
    if not data:
        break
    os.write(1, data.replace(b"\r\n", b"\n"))
    said = (said + data)[-200:]
    asked = said.rstrip(b" ")
    if asked.endswith((b"[y/N]", b"[Y/n]")):
        os.write(ours, b"y\n")
        said = b""
    elif asked.endswith(b"):") and b"(default" in asked[-40:]:   # pacman's choice among providers: its own first
        os.write(ours, b"\n")
        said = b""
sys.exit(run.wait())
PTY
}
home_now() {   # -> a line a file or link of the home, with its bytes' sum or its target; the clone itself apart
    ( cd "$H" && find . \( -type f -o -type l \) ! -path './.spark-shell/*' | LC_ALL=C sort | while IFS= read -r f; do
        if [ -L "$f" ]; then printf 'link %s -> %s\n' "$f" "$(readlink "$f")"; else printf '%s %s\n' "$(cksum < "$f" | tr ' ' '-')" "$f"; fi
    done )
}
etc_ours() { grep -rIl 'spark-shell' /etc 2>/dev/null | LC_ALL=C sort || :; }   # -> the files under /etc that name spark-shell
quiet='SPARK_SHELL_DIALOG_URL=none SPARK_SHELL_FONT_URL=none SPARK_SHELL_SEMANTIC_URL=none'   # no build, font or model fetched: the packages are what is proven

# --- the plain user, with files of their own, and the container's sudo
id "$U" >/dev/null 2>&1 || useradd -m -s /bin/bash "$U"
printf '%s ALL=(ALL) NOPASSWD: ALL\n' "$U" > /etc/sudoers.d/spark-shell-install-proof; chmod 0440 /etc/sudoers.d/spark-shell-install-proof
etc_before=$(etc_ours | grep -v '/sudoers.d/spark-shell-install-proof$' || :)
as_user "mkdir -p .config/sway && printf '# mine: bashrc\n' > .bashrc && printf '# mine: tmux\n' > .tmux.conf && printf '# mine: sway\n' > .config/sway/config && git config --global --add safe.directory '*'"
chmod -R a+rX "$REPO"
as_user "git clone -q '$REPO' '$C'"
tested=$(as_user "git -C '$C' rev-parse HEAD")   # asked as the user: the checkout is another's, and git answers its owner and those who say they trust it
home_now > /tmp/install_proof.home.before
groups_before=$(id -Gn "$U")

# --- (1) on desktop at a terminal: the family's own package manager, through the product, with a real sudo
# Fedora and Tumbleweed: before nftables goes in, the product verifies its service presets with systemd's own tools and,
# after, asks a running systemd that the service is inactive. A container runs no systemd, so there the product stops
# before any install, as it should. On those two rows nftables goes in first, by the distribution's own command, and
# every other package through the product: said in the row, never passed over in silence
case ${FAMILY:-} in fedora|opensuse)
    : "${INSTALL:?INSTALL names the install command of this family}"
    sh -c "$INSTALL nftables" >/dev/null 2>&1 || sh -c "$INSTALL nftables"
    echo "  note nftables was put in first by the distribution's own command: its guard in the product needs a running systemd, which a container has not" ;;
esac
t0=$(date +%s); rc=0
at_terminal "$quiet '$C/spark-shell' on desktop" > /tmp/install_proof.on.log 2>&1 || rc=$?
took=$(( $(date +%s) - t0 ))
echo "install on ${FAMILY:-this family}: $took s through spark-shell on desktop" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
[ "$rc" = 0 ] && ok "on desktop at a terminal, as a plain user: it ends well ($took s)" || { bad "on desktop" "status $rc"; tail -n 40 /tmp/install_proof.on.log; }
if grep -q '(default=' /tmp/install_proof.on.log; then   # a person meets this question too: its words, as the package manager put them
    echo "  the package manager asked for a choice, answered with Enter:"
    grep -B 8 '(default=' /tmp/install_proof.on.log | cut -c1-200 | sed 's/^/    /'
fi
echo "  its todo rows on this family (a service that cannot be turned on with no init is a todo row, never a failure):"
grep '^todo ' /tmp/install_proof.on.log | cut -c1-200 | sed 's/^/    /' || echo '    none'
dry=$(as_user "$quiet '$C/spark-shell' on desktop --dry-run" 2>&1 || :)
printf '%s\n' "$dry" | grep -qx 'ok     packages     installed' && ok "every package of this family's lists is in, by the package manager's own word" || bad "packages after on" "$(printf '%s\n' "$dry" | grep packages)"
grep -qx 'DESKTOP=sway' "$H/.config/spark-shell/config" 2>/dev/null && ok "the desktop is the person's choice in their config" || bad "config after on" "$(cat "$H/.config/spark-shell/config" 2>&1)"
[ -L "$H/.bashrc" ] && [ "$(cat "$H/.bashrc.bak" 2>/dev/null)" = '# mine: bashrc' ] && [ "$(cat "$H/.config/sway/config.bak" 2>/dev/null)" = '# mine: sway' ] \
    && ok "the person's own files are kept beside what spark-shell put in their place" || bad "own files after on" "$(ls -la "$H" "$H/.config/sway" 2>&1 | head -20)"

# --- (2) off: the home, /etc and the groups as they were
rc=0; as_user "'$C/spark-shell' off" > /tmp/install_proof.off.log 2>&1 || rc=$?
[ "$rc" = 0 ] && ok "off: it ends well" || { bad "off" "status $rc"; tail -n 30 /tmp/install_proof.off.log; }
home_now > /tmp/install_proof.home.after
# what off may leave in the home: the person's settings (the config, and their screens as they arranged them),
# spark-shell's state and data, and caches. Anything else is a finding, never added here quietly
left=$(diff /tmp/install_proof.home.before /tmp/install_proof.home.after | grep '^[<>]' | grep -v -e ' \./\.config/spark-shell/config$' -e ' \./\.config/spark-shell/screens\.conf$' -e ' \./\.local/state/spark-shell/' -e ' \./\.local/share/spark-shell/' -e ' \./\.cache/' || :)
[ -z "$left" ] && ok "off: the home is as it was, the person's own files byte for byte" || bad "off left the home changed" "$(printf '\n%s' "$left" | head -40)"
etc_after=$(etc_ours | grep -v '/sudoers.d/spark-shell-install-proof$' || :)
[ "$etc_after" = "$etc_before" ] && ok "off: no file under /etc names spark-shell that did not before" || bad "off left files under /etc" "$(printf '\n%s' "$etc_after")"
[ "$(id -Gn "$U")" = "$groups_before" ] && ok "off: the user's groups are as they were" || bad "off left the user in groups" "before: $groups_before | after: $(id -Gn "$U")"

# --- (3) the upgrade: the release before, as a person has it, then this commit's on --yes over it
prior=$(git ls-remote --tags --sort=-v:refname https://github.com/forgewright-ai/spark-shell 'v[0-9]*' 2>/dev/null | sed -n 's,.*refs/tags/\(v[0-9][0-9.]*\)$,\1,p' | sed -n 1p)
if [ -z "$prior" ]; then bad "the upgrade" "no release tag could be read from GitHub: not tried"
else
    rc=0
    as_user "git -C '$C' fetch -q --depth 1 https://github.com/forgewright-ai/spark-shell tag '$prior' && git -C '$C' checkout -q --detach '$prior'" || rc=$?
    [ "$rc" != 0 ] || at_terminal "$quiet '$C/spark-shell' on desktop" > /tmp/install_proof.prior.log 2>&1 || rc=$?
    if [ "$rc" != 0 ]; then bad "the upgrade" "$prior could not be set up (status $rc): not tried"; tail -n 30 /tmp/install_proof.prior.log 2>/dev/null || :
    else
        ok "the release before, $prior, set up as a person has it"
        as_user "printf 'MY_OWN_SETTING=kept\n' >> .config/spark-shell/config && git -C '$C' checkout -q --detach '$tested'"
        rc=0; as_user "$quiet '$C/spark-shell' on --yes" > /tmp/install_proof.upgrade.log 2>&1 || rc=$?
        [ "$rc" = 0 ] && ok "this commit's on --yes over $prior, as update ends: it ends well" || { bad "on --yes over $prior" "status $rc"; tail -n 30 /tmp/install_proof.upgrade.log; }
        grep -qx 'MY_OWN_SETTING=kept' "$H/.config/spark-shell/config" && grep -qx 'DESKTOP=sway' "$H/.config/spark-shell/config" && ok "the person's settings are as they left them: their own line and the desktop" || bad "settings after the upgrade" "$(cat "$H/.config/spark-shell/config" 2>&1)"
        chk=$(as_user "$quiet '$C/spark-shell' check" 2>&1 || :)
        printf '%s\n' "$chk" | grep -q '^ok     look ' && ! printf '%s\n' "$chk" | grep -q 'out of date' && ok "check after the upgrade: the settings files are this commit's, none out of date" || bad "check after the upgrade" "$(printf '\n%s' "$chk" | grep -v '^ok ')"
        echo "  check's rows after the upgrade that are not ok (no session, no seat and no init here; this proof fetches no font, so the desktop row warns of it where nothing graver comes first):"
        printf '%s\n' "$chk" | grep -v '^ok ' | cut -c1-200 | sed 's/^/    /' || echo '    none'
    fi
fi
[ "$fail" = 0 ] && echo "install proof: every step holds on ${FAMILY:-this family}" || echo "install proof: $fail failed on ${FAMILY:-this family}"
[ "$fail" = 0 ]
