#!/usr/bin/env python3
"""force_quit_proof.py OUT -- force quit on a headless sway, by the keys, with a picture of each new state for the owner
(handover step 13). SPARK_SHELL_DIALOG names the dialog's build; test/prove.sh and CI's desktop job run it.

A window that does not close (test/window_stays.py) is pressed Super+q twice: sway asks it to close, it stays, and the
second press opens home at the windows. Its row's steps (F9's panel) offer close; close is asked on the question page and taken
by Up then Enter; the window stays, and its row then offers to end its program; that ends it. On System's running page a
program that ignores TERM is ended the same way, is still running after five seconds, and its row then offers force,
which ends it. Each step is a picture in OUT; said.txt says what was pressed and seen. Nothing outside the desk is asked.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desk import Broken, Desktop, NotRun, fenced  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
STUBBORN = "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(600)\n"


def main():
    fenced()
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="quit-evidence."))
    shutil.rmtree(str(out), ignore_errors=True)
    out.mkdir(parents=True)
    d, word, n = None, "NOT-RUN", [0]

    def shot(name):
        n[0] += 1
        time.sleep(1.5)
        d.sh("grim", str(out / ("%02d-%s.png" % (n[0], name))), seconds=30)
        d.said.append("picture %02d-%s" % (n[0], name))

    def title():
        return (d.dialog() or {}).get("name")

    def focused():
        """the dialog has the keys: wtype types to the focused window, and a window the proof made may hold it"""
        d.sway('[app_id="spark-dialog"] focus')
        d.until(lambda: (d.dialog() or {}).get("focused"), "the dialog to have the keys", 10, Broken)

    def state():
        """the dialog's own word on its page (#287's test state, SPARK_SHELL_TEST_STATE): view, depth, rows, lit, state,
        mode and focus, never a row's text; {} before it writes one"""
        try:
            return dict(line.split("=", 1) for line in (d.run / "spark-dialog.test-state").read_text().splitlines() if "=" in line)
        except OSError:
            return {}

    def seen(what):
        d.said.append("%s: %s" % (what, " ".join("%s=%s" % kv for kv in state().items())))

    def until(test, what, seconds=15):
        """TEST of the dialog's state, true within SECONDS; a miss is said with the state as it stood"""
        try:
            d.until(lambda: test(state()), what, seconds, Broken)
        except Broken:
            seen("the dialog at the miss")
            shot("miss-" + what.split(",")[0].replace(" ", "-").replace("'", ""))
            raise

    def ready(s):
        return s.get("state") == "ready"

    def find(words, clear=True, typed=False):
        """the page ready, the search cleared, then WORDS typed: a row lit once the dialog has them. clear=False on a
        page entered from another, whose line starts empty: BackSpace on an empty line goes back a page. typed: the
        words are on the line already, and the page read again"""
        focused()
        t0 = time.monotonic()
        until(ready, "the page ready before %s is typed" % (words or "nothing"), 45)
        d.said.append("the page ready in %.1f s" % (time.monotonic() - t0))
        if clear:
            d.key(*(["-k", "BackSpace"] * 40))
        if words and not typed:
            d.key(words)
        if words:
            until(lambda s: ready(s) and s.get("lit", "none") != "none", "a row lit for " + words)
        seen("found " + (words or "nothing"))

    def press(key, what, times=1):
        """KEY pressed TIMES, each once the dialog's state was seen to change for the one before"""
        for k in range(times):
            focused()
            before = state()
            d.key("-k", key)
            until(lambda s: s != before and ready(s), "%s %d of %d to change the page, %s" % (key, k + 1, times, what))
        seen(what)

    def steps(what):
        """F9 on the lit row: its steps in the actions panel (the test state's view=panel). While the row's steps have not
        come the dialog answers no actions here and stays: F9 again, for up to twenty seconds"""
        until(lambda s: ready(s) and s.get("lit", "none") != "none", "a lit row before F9 on " + what)
        before = state()
        end = time.monotonic() + 20
        while True:
            focused()
            d.key("-k", "F9")
            try:
                d.until(lambda: state().get("view") != before.get("view") and ready(state()), "F9 to open the steps of " + what, 4, Broken)
                break
            except Broken:
                if time.monotonic() > end:
                    seen("the dialog at the miss")
                    shot("no-steps-for-" + what.replace(" ", "-").replace("'", "").replace(",", ""))
                    raise Broken("F9 opened no steps of %s in 20 s" % what)
        seen("the steps of " + what)

    def steps_once(rows, words, what, seconds=60):
        """The steps page of the row found by WORDS once it holds ROWS steps: opened, and while it holds fewer, back to
        the list and opened again, for up to SECONDS. A step that comes with time (force, after an end's five seconds)
        is waited for, never slept for; one that never comes is a fault of the page, and said so (orange's card)"""
        t0 = time.monotonic()
        while True:
            steps(what)
            if int(state().get("rows", 0)) >= rows:
                d.said.append("%s: %d steps after %.1f s" % (what, rows, time.monotonic() - t0))
                return
            if time.monotonic() - t0 > seconds:
                shot("too-few-steps-for-" + what.replace(" ", "-").replace(",", ""))
                raise Broken("%s holds %s steps after %d s, not %d" % (what, state().get("rows"), seconds, rows))
            focused()
            d.key("-k", "Escape")   # one: the steps page back to the list
            until(lambda s: s.get("view") not in ("steps", "panel") and ready(s), "back to the list from the steps of " + what)
            time.sleep(1)
            if state().get("rows") != "1":   # never F9 on another program's row: the words find the one
                d.key(words)
            until(lambda s: ready(s) and s.get("rows") == "1" and s.get("lit") == "0", "the one row found by " + words)

    def ask(what):
        """Enter on the lit step: its question page"""
        focused()
        d.key("-k", "Return")
        until(lambda s: s.get("mode") == "question", "the question of " + what)
        seen("the question of " + what)

    def verb(what):
        """On the question page "keep working" is lit first, and the verb is the row above it: Up lights it, as the page's
        keys promise, and Enter says yes"""
        before = state()
        focused()
        d.key("-k", "Up")
        until(lambda s: s.get("lit") != before.get("lit"), "Up to the verb of " + what)
        seen("the verb of %s lit" % what)
        shot("verb-lit-" + what.replace(" ", "-").replace("'", ""))
        focused()
        d.key("-k", "Return")
        until(lambda s: s.get("mode") != "question", "the question of %s answered" % what)
        d.said.append("Up then Enter on the verb of %s" % what)

    def asked():
        return len(closes.read_text().splitlines()) if closes.exists() else 0

    closes = out / "stays.closes"
    try:
        d = Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1920, 1080, "normal"),))
        d.env["SPARK_SHELL_TEST_STATE"] = "1"   # the dialog says its page in the runtime folder (#287)
        d.start()
        # the window that stays, and Super+q twice on it: the second press opens home at the windows
        stays = subprocess.Popen([sys.executable, "-I", str(REPO / "test/window_stays.py"), str(closes)], env=d.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        d.procs.append(stays)
        d.until(lambda: any(w.get("app_id") == "spark-test-stays" for w in d.windows()), "the window that stays", 15)
        d.sway('[app_id="spark-test-stays"] focus')
        shot("window-that-stays")
        d.key("-M", "logo", "q", "-m", "logo")
        d.until(lambda: asked() >= 1, "sway to ask the window to close", 10, Broken)
        time.sleep(1)
        if not any(w.get("app_id") == "spark-test-stays" for w in d.windows()):
            raise Broken("the window that stays closed at Super+q")
        d.key("-M", "logo", "q", "-m", "logo")
        d.until(d.dialog, "home, opened by the second Super+q", 15, Broken)
        d.said.append("the second Super+q opened home: %s" % title())
        shot("second-super-q-opens-home")
        # its row: the steps, close asked on the question page, then end its program
        find("spark-test-stays")
        steps("the window")
        shot("window-steps")
        press("Down", "to close (put in front, view, capture, close: move and placement are on its page, group five)", 3)
        shot("close-lit")
        before = asked()   # Super+q asked twice already: the row's close must add one
        ask("the window's close")
        shot("close-question")
        if not d.dialog():
            raise Broken("Enter on the close step left the dialog: another step ran")
        verb("the window's close")
        d.until(lambda: asked() > before, "the row's close to reach the window", 10, Broken)
        time.sleep(3)
        if stays.poll() is not None:
            raise Broken("the window that stays ended at close")
        # the record the row's close left, where the rows read it: the session's runtime folder, by the window id
        stays_id = next(w["id"] for w in d.windows() if w.get("app_id") == "spark-test-stays")
        rec = d.run / ("spark-shell-closed.%s" % stays_id)
        d.said.append("the close's record %s: %s" % (rec.name, "there" if rec.exists() else "none"))
        find("spark-test-stays")
        steps("the window, after the close")
        shot("window-offers-end")
        # the steps the dialog holds may be the ones from before the close: back to the list, its rows read again, a second look
        d.key("-k", "Escape")   # one: the steps page back to the list, never the dialog closed
        time.sleep(4)
        find("spark-test-stays")
        steps("the window, read again")
        shot("window-offers-end-read-again")
        press("Down", "to end, after close", 4)
        shot("end-lit")
        ask("the window's end")
        shot("end-question")
        verb("the window's end")
        try:
            stays.wait(timeout=10)
        except subprocess.TimeoutExpired:
            raise Broken("end from the window's row did not end its program")
        shot("window-ended")
        # System, running: a program that ignores TERM, ended, then forced
        stubborn = d.home / "spark-test-stubborn"
        stubborn.write_text(STUBBORN)
        hard = subprocess.Popen([sys.executable, "-I", str(stubborn)], env=d.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        d.procs.append(hard)
        time.sleep(1)
        # System from a home opened fresh: the one the window's part left is closed first (the desk's own sway), and the
        # page is seen to be System's before a word is typed
        was = title()
        d.sway('[app_id="spark-dialog"] kill')
        d.until(lambda: d.dialog() is None, "home to close", 10)
        dpid = (d.dialog() or {}).get("pid")
        d.shell("desktop", "home", "system")
        try:   # whose runtime folder: the dialog's own, beside the desk's the verb ran with (the backlog builder's question)
            env = dict(e.split(b"=", 1) for e in open("/proc/%d/environ" % d.dialog()["pid"], "rb").read().split(b"\0") if b"=" in e)
            d.said.append("runtime folders: the dialog's %s, the desk's %s" % (env.get(b"XDG_RUNTIME_DIR", b"?").decode(), d.env.get("XDG_RUNTIME_DIR")))
        except (OSError, TypeError, KeyError):
            d.said.append("runtime folders: the dialog's could not be read (pid %s)" % dpid)
        d.until(lambda: title() not in (None, was), "home to open at System", 15, Broken)
        d.said.append("home opened at %s" % title())
        # processes (the running page), a row of System with its page beneath: its name typed lights it, and Enter goes in
        find("processes")
        focused()
        d.key("-k", "Return")
        until(lambda s: s.get("view") == "folder:system:running" and ready(s), "System's running page, read")
        find("spark-test-stubborn", clear=False)
        shot("running-row")
        steps("the program that ignores TERM")
        ask("System's end")
        shot("system-end-question")
        verb("System's end")
        shot("after-end")
        find("spark-test-stubborn", clear=False, typed=True)   # the page read again, its line as it was
        steps_once(2, "spark-test-stubborn", "the program, after the end")   # end, and force once the five seconds are over
        if hard.poll() is not None:
            raise Broken("the program that ignores TERM ended at end")
        shot("force-offered")
        press("Down", "to force, after end")
        ask("force")
        shot("force-question")
        verb("force")
        try:
            hard.wait(timeout=10)
        except subprocess.TimeoutExpired:
            raise Broken("force did not end the program that ignores TERM")
        shot("forced")
        word = "GREEN"
    except Broken as why:
        word = "RED %s" % why
    except NotRun as why:
        word = "NOT-RUN %s" % why
    except Exception as why:   # the harness itself
        word = "NOT-RUN %s: %s" % (type(why).__name__, why)
    finally:
        if d:
            (out / "said.txt").write_text("\n".join(d.said + [word]) + "\n")
            d.sh("grim", str(out / "last.png"), seconds=20)
            d.stop()
    if d and not word.startswith("GREEN"):   # the run itself says what was pressed and seen, not only its artifact
        print("\n".join("  " + line for line in d.said), flush=True)
    print("force quit proof: %s; its pictures are in %s" % (word, out), flush=True)
    return {"G": 0, "R": 1, "N": 3}[word[0]]


if __name__ == "__main__":
    sys.exit(main())
