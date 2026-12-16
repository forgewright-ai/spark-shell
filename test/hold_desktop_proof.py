#!/usr/bin/env python3
"""The screen's hold, for real: on the desktop spark-shell on makes (test/desk.py's Desktop), on a headless sway, a
program asks the session's screen saver name to hold the screen, as a browser playing a video does, and the dialog's
own idle watcher (the one that brings the idle screen and the lock) does not fire while the hold stands.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_DIALOG=PATH python3 -I test/hold_desktop_proof.py [EVIDENCE]

sway starts the service at login, by the line spark-shell renders. With nothing held a 3 second timer fires. While a
caller holds, it does not, and spark-shell desktop hold names the caller's own program. When the caller lets go the
timer starts again from zero and fires. A caller that leaves the bus lets go the same way. And the service killed
while a hold stands takes its helper with it: the timer fires, so a hold never outlives what keeps it.

No real lock is started here and no account's password is asked: the timer's command writes a file."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402

TIMER = 3
failed = 0
CALLER = ("import dbus, sys\n"
          "saver = dbus.Interface(dbus.SessionBus().get_object('org.freedesktop.ScreenSaver', '/ScreenSaver'), 'org.freedesktop.ScreenSaver')\n"
          "cookie = saver.Inhibit('a browser', 'Playing video')\n"
          "print(int(cookie), flush=True)\n"
          "for line in sys.stdin:\n"
          "    if line.strip() == 'let go':\n"
          "        saver.UnInhibit(cookie)\n"
          "        print('let go', flush=True)\n")


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + repr(detail)), flush=True)
    if not cond:
        failed += 1


def helper_of(proc, service):
    """PROC is the hold's helper: the dialog in its hold mode, a child of SERVICE"""
    try:
        words = (proc / "cmdline").read_bytes().split(b"\0")
        parent = int((proc / "stat").read_text().rsplit(") ", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        return False
    return parent == service and len(words) > 1 and words[0].endswith(b"spark-dialog") and words[1] == b"hold"


def main():
    desk.fenced()
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="hold-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    d = desk.Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1280, 720, "normal"),), config=(("WALLPAPER", "none"),))
    # the service's helper is the installed dialog, as spark-shell on desktop leaves it
    own = d.home / ".local/share/spark-shell/spark-dialog"
    own.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(dialog, own)
    own.chmod(0o755)
    fired, state, seen = out / "fired", None, out / "idle-1s.log"
    running = []

    def watcher():
        """the dialog's idle watcher with one short timer, as sway's config starts it with the idle screen's and the lock's;
        beside it a 1 s timer whose idle and resume are kept with their times in SEEN: when the compositor counted the
        seat idle, a hold standing or not (#289)"""
        if fired.exists():
            fired.unlink()
        w = subprocess.Popen([dialog, "idle", "--timeout", str(TIMER), "date +%%s.%%N > '%s'" % fired,
                              "--timeout", "1", "echo idled $(date +%%s.%%N) >> '%s'" % seen, "--resume", "echo resumed $(date +%%s.%%N) >> '%s'" % seen],
                             env=d.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        running.append(w)
        return w, time.time()

    def record(since, what):
        """the 1 s timer's lines and the hold's own log from SINCE, each at its time after it: which came first (#289)"""
        lines = []
        try:
            for line in seen.read_text().splitlines():
                word, t = line.split()
                if float(t) >= since - 1:
                    lines.append("%s %+.2f" % (word, float(t) - since))
        except (OSError, ValueError):
            pass
        log = d.run / "spark-shell-hold.log"
        tail = []
        for line in log.read_text().splitlines() if log.exists() else []:
            # a Python warning and the source line it echoes under itself say nothing of the hold
            if not ("Warning: " in line or line.startswith("  ")):
                tail.append(line)
        tail = tail[-6:]
        return "%s; the 1 s timer: %s; the hold's log: %s" % (what, ", ".join(lines) or "nothing", " / ".join(tail) or "none")

    def fired_at():
        """-> when the timer fired, or None: its file with the time in it (the command makes the file, then writes it)"""
        try:
            return float(fired.read_text())
        except (OSError, ValueError):
            return None

    def end(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

    def caller():
        c = subprocess.Popen([sys.executable, "-I", "-c", CALLER], env=d.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        running.append(c)
        cookie = c.stdout.readline().strip()
        if not cookie.isdigit():
            raise desk.NotRun("the caller got no cookie: %s" % c.stderr.read())
        return c

    def said():
        return d.shell("desktop", "hold").stdout.strip()

    try:
        d.start()
        state = d.run / "spark-shell-hold.state"
        try:
            d.until(state.exists, "the hold's service, started by sway at login", 20)
        except desk.NotRun:
            log = d.run / "spark-shell-hold.log"
            print("  the service's own words: %s" % (log.read_text() if log.exists() else "none: it was never started"), flush=True)
            print("  spark-shell desktop hold start says: %r" % (d.sh("sh", str(REPO / "spark-shell"), "desktop", "hold", "start", seconds=30).stderr[-300:],), flush=True)
            raise
        ok(said() == "nothing holds the screen", "sway starts the service at login, and nothing holds the screen", said())

        w, _ = watcher()
        time.sleep(TIMER + 3)
        ok(fired_at() is not None, "with nothing held the idle timer fires (%d s)" % TIMER)
        end(w)

        c = caller()
        d.until(lambda: "held by" in said(), "the hold to be said", 10)
        held_at = time.time()
        program = os.path.basename(os.path.realpath(sys.executable))
        ok(said().startswith("the screen is held by %s since " % program), "a caller's hold: spark-shell desktop hold names the caller's own program, not the name it sent", said())
        w, _ = watcher()
        time.sleep(TIMER + 4)
        ok(not fired.exists(), "while the hold stands the idle timer does not fire (%d s waited on a %d s timer)" % (TIMER + 4, TIMER))

        c.stdin.write("let go\n")
        c.stdin.flush()
        c.stdout.readline()
        let_go = time.time()
        try:
            d.until(lambda: fired_at() is not None, "the timer after the hold went", TIMER + 6)
        except desk.NotRun:
            pass
        after = fired_at() - let_go if fired_at() is not None else None
        ok(after is not None and after >= TIMER - 0.5, "the caller lets go: the timer starts again from zero and fires (%s s after)" % ("%.1f" % after if after is not None else "never"),
           record(let_go, "%s s after the let go, the hold said %.2f s before it" % (after, let_go - held_at)))
        print("  the let go, recorded: %s" % record(let_go, "%s s after it, the hold said %.2f s before it" % (after, let_go - held_at)), flush=True)
        ok(said() == "nothing holds the screen", "and nothing holds the screen", said())
        end(w)
        end(c)

        c = caller()
        d.until(lambda: "held by" in said(), "the second hold", 10)
        w, _ = watcher()
        time.sleep(TIMER + 2)
        ok(not fired.exists(), "a second caller holds the same way")
        c.kill()   # a browser that crashed: it never says UnInhibit
        c.wait()
        gone = time.time()
        try:
            d.until(lambda: fired_at() is not None, "the timer after the caller left the bus", TIMER + 8)
        except desk.NotRun:
            pass
        ok(fired_at() is not None and fired_at() - gone >= TIMER - 0.5, "a caller that leaves the bus without a word lets go: the timer fires")
        end(w)

        # the helper dies while a hold stands: the service starts it again, and desktop hold and check's row say so
        c = caller()
        d.until(lambda: "held by" in said(), "the hold whose helper dies", 10)
        service = int(json.loads(state.read_text())["pid"])
        helpers = [int(p.name) for p in Path("/proc").glob("[0-9]*") if helper_of(p, service)]
        for helper in helpers:
            os.kill(helper, signal.SIGKILL)
        try:
            d.until(lambda: "started again" in said(), "the helper's end to be said", 15)
        except desk.NotRun:
            pass
        # check ends 1 where another row of this desk fails (Void: no power rule in a container); the hold row is what is read
        row = [line for line in d.sh("sh", str(REPO / "spark-shell"), "check", seconds=120).stdout.splitlines() if line.split()[1:2] == ["hold"]]
        ok(len(helpers) == 1 and "its helper ended and was started again, 1 times" in said() and len(row) == 1 and row[0].startswith("warn") and "started again" in row[0],
           "the helper killed while a hold stands: started again, and desktop hold and check's row (a warn) say it ended", (helpers, said(), row))
        w, _ = watcher()
        time.sleep(TIMER + 2)
        ok(not fired.exists(), "and the hold stands again under the new helper: the timer does not fire")
        end(w)
        end(c)
        d.until(lambda: said() == "nothing holds the screen", "that caller's hold to go", 10)

        c = caller()
        d.until(lambda: "held by" in said(), "the third hold", 10)
        w, _ = watcher()
        time.sleep(TIMER + 2)
        held = not fired.exists()
        pid = int(json.loads(state.read_text())["pid"])
        os.kill(pid, signal.SIGKILL)   # the service gone with no time to tidy
        killed = time.time()
        try:
            d.until(lambda: fired_at() is not None, "the timer after the service was killed", TIMER + 8)
        except desk.NotRun:
            pass
        ok(held and fired_at() is not None and fired_at() - killed >= TIMER - 0.5,
           "the service killed while a hold stands: its helper ends with it and the timer fires; a hold never outlives what keeps it", (held, fired_at()))
    finally:
        for process in running:
            end(process)
        d.stop()
    print("hold proof: %s; its files are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, out), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
