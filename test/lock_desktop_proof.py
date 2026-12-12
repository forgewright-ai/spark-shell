#!/usr/bin/env python3
"""The lock, for real: on the desktop spark-shell on makes (test/desk.py's Desktop), on a headless sway, the dialog's
own lock takes the compositor's session lock. While it is up no key reaches the session; a lock that is killed leaves
the session locked, and the next lock takes it; the card's password, through PAM, unlocks, and the keys reach the
session again.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_DIALOG=PATH python3 -I test/lock_desktop_proof.py [EVIDENCE]
    python3 -I test/lock_desktop_proof.py --pam > /etc/pam.d/spark-shell-lock      (CI's container, as root, first)

The password goes through this machine's PAM, by the lock's own service. The proof types one only where that service
is the one --pam prints, which lets anyone in: CI's container. Anywhere else the service is a person's real one, and
the proof stops before it starts a desktop: it never types into a real account's lock."""

import os
from pathlib import Path
import shutil
import signal
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402

SERVICE = Path("/etc/pam.d/spark-shell-lock")
LETS_IN = "# test/lock_desktop_proof.py: a container's lock, which lets anyone in\nauth required pam_permit.so\naccount required pam_permit.so\n"
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + str(detail)), flush=True)
    if not cond:
        failed += 1


def locks():
    """The pids of the dialog in its lock mode."""
    found = []
    for p in Path("/proc").glob("[0-9]*"):
        try:
            words = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if len(words) > 1 and words[0].endswith(b"spark-dialog") and words[1] == b"lock":
            found.append(int(p.name))
    return found


def main():
    if sys.argv[1:] == ["--pam"]:
        sys.stdout.write(LETS_IN)
        return 0
    desk.fenced()
    if not SERVICE.is_file() or SERVICE.read_text() != LETS_IN:
        raise SystemExit("lock proof: %s is not the service --pam prints: no password is typed into a real one" % SERVICE)
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="lock-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    d = desk.Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1920, 1080, "normal"),), config=(("WALLPAPER", "none"),))
    # the lock is the installed dialog, where its PAM service is written: both as spark-shell on desktop leaves them
    own = d.home / ".local/share/spark-shell/spark-dialog"
    own.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(dialog, own)
    own.chmod(0o755)
    (d.home / "root/etc/pam.d").mkdir(parents=True, exist_ok=True)
    shutil.copy(SERVICE, d.home / "root/etc/pam.d/spark-shell-lock")
    typed = out / "typed"

    def said():
        return typed.read_text() if typed.exists() else ""

    def type_line(word):
        d.key(word)
        d.key("-k", "Return")

    try:
        d.start()
        d.sway("exec foot --app-id desk-lock sh -c 'cat >> %s'" % typed)
        d.until(lambda: any(w.get("app_id") == "desk-lock" and w.get("focused") for w in d.windows()), "a terminal with the keys")
        time.sleep(1)
        type_line("before")
        d.until(lambda: said() == "before\n", "a line typed into the session before the lock")

        d.shell("desktop", "lock")
        ok(len(locks()) == 1, "desktop lock: it answers 0 with the dialog's lock up", locks())
        d.sh("grim", str(out / "locked.png"))
        d.key("during")
        time.sleep(1)
        ok(said() == "before\n", "locked: a word typed reaches no window of the session", said())

        for pid in locks():
            os.kill(pid, signal.SIGKILL)
        d.until(lambda: not locks(), "the killed lock gone")
        type_line("killed")
        time.sleep(1)
        ok(said() == "before\n", "a lock that is killed leaves the session locked: a line typed still reaches no window", said())
        d.shell("desktop", "lock")
        ok(len(locks()) == 1, "desktop lock again: a new lock takes the session the killed one left locked", locks())

        type_line("anything")   # the card's password: this container's service lets anyone in
        try:
            d.until(lambda: not locks(), "the lock to end at its password", 20)
        except desk.NotRun:
            pass
        ok(not locks(), "the password through PAM unlocks: the lock ends", locks())
        time.sleep(1)
        type_line("after")
        try:
            d.until(lambda: said() == "before\nafter\n", "a line typed into the session after the unlock", 10)
        except desk.NotRun:
            pass
        d.sh("grim", str(out / "unlocked.png"))
        ok(said() == "before\nafter\n", "unlocked: the keys reach the session's window again, and nothing typed while locked did", said())
    finally:
        d.stop()
    print("lock proof: %s; the screens are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, out), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
