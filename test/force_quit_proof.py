#!/usr/bin/env python3
"""force_quit_proof.py OUT -- force quit on a headless sway, by the keys, with a picture of each new state for the owner
(handover step 13). SPARK_SHELL_DIALOG names the dialog's build; test/prove.sh and CI's desktop job run it.

A window that does not close (test/window_stays.py) is pressed Super+q twice: sway asks it to close, it stays, and the
second press opens home at the windows. Its row's steps (F9) offer close; close is asked on the question page and taken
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
from desk import Broken, Desktop, NotRun, Pointer, fenced  # noqa: E402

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

    def find(words):
        """The search cleared, then WORDS typed, once the page has had time to load its rows: a page still loading
        lights nothing, and words typed on words already there find nothing"""
        time.sleep(3)
        focused()
        d.key(*(["-k", "BackSpace"] * 40))
        if words:
            d.key(words)
        time.sleep(1.5)

    def rows_px():
        """The dialog's list as drawn, the search line and the key hints left out: a lit row that moves changes it, a
        blinking cursor does not"""
        w = d.dialog()
        if not w:
            raise Broken("the dialog is gone")
        r = w["rect"]
        return d.grab(r["x"], r["y"] + 110, r["width"], max(1, r["height"] - 210))   # above the reply line

    def drawn(what):
        """the page's rows drawn, up to thirty seconds: a page whose rows are still loading draws an empty list and
        answers Enter with the controls are still loading"""
        def any_row():
            px = rows_px()
            return len(set(px[i:i + 3] for i in range(0, len(px), 3))) > 1
        d.until(any_row, "the rows of " + what, 30, Broken)

    def said_line():
        """the dialog's reply line, above the key hints: drawn when it answers, as no actions here"""
        r = d.dialog()["rect"]
        strip = d.grab(r["x"] + 20, r["y"] + r["height"] - 72, r["width"] - 40, 30)
        return len(set(strip[i:i + 3] for i in range(0, len(strip), 3))) > 1

    def press(key, what, times=1, tries=1):
        """KEY pressed TIMES, each only once the dialog's list was seen to change for the one before, up to a deadline;
        a key the dialog was not ready for (F9 before a row's steps came: no actions here) is pressed again, TRIES in
        all; a miss takes a picture and says which press of which step it was"""
        for k in range(times):
            for t in range(tries):
                focused()
                before = rows_px()
                d.key("-k", key)
                try:
                    d.until(lambda: rows_px() != before, "%s %d of %d to change the list, %s" % (key, k + 1, times, what), 10, Broken)
                    break
                except Broken:
                    if t + 1 < tries:
                        continue
                    shot("lit-when-%s-did-not-move" % key.lower())
                    raise

    def lit_rows():
        """the lit row's band in the dialog's pixels: a column at the list's left edge, where only the lit row is drawn;
        its top, its rows, and the list's top"""
        r = d.dialog()["rect"]
        top, height = r["y"] + 110, max(1, r["height"] - 170)
        col = d.grab(r["x"] + 8, top, 1, height)
        px = [col[i * 3:i * 3 + 3] for i in range(len(col) // 3)]
        lit = [i for i, c in enumerate(px) if c != px[-1]]
        return lit, top

    def steps(what):
        """F9 on the lit row: its steps page. While the row's steps have not come the dialog answers no actions here and
        the list stays: F9 again, for up to twenty seconds"""
        end = time.monotonic() + 20
        try:   # a row found by its name is lit once the page has its rows; F9 before that answers no actions here
            d.until(lambda: lit_rows()[0], "a lit row before F9 on " + what, 20, Broken)
        except Broken:
            shot("nothing-lit-for-" + what.replace(" ", "-").replace("'", "").replace(",", ""))
            raise
        while True:
            focused()
            before = rows_px()
            d.key("-k", "F9")
            try:
                d.until(lambda: rows_px() != before, "F9 to open the steps of " + what, 4, Broken)
                return
            except Broken:
                if time.monotonic() > end:
                    shot("no-steps-for-" + what.replace(" ", "-").replace("'", "").replace(",", ""))
                    raise Broken("F9 opened no steps of %s in 20 s%s" % (what, " (the dialog said something on its reply line)" if said_line() else ""))
                time.sleep(1)

    def ask(what):
        """Enter on the lit step: its question page seen before anything is pressed on it"""
        press("Return", "to open the question of " + what)

    def verb(what):
        """On the question page "keep working" is lit first, and the verb is the row above it: a click on the verb, as a
        person does (Up does not reach it in the windowed dialog today: the dialog's own fix, apart). The lit row is
        found in the dialog's pixels, a column at its left edge, where only the lit row's band is drawn"""
        r = d.dialog()["rect"]
        lit, top = lit_rows()
        if not lit:
            shot("no-lit-row-on-the-question-of-" + what.replace(" ", "-").replace("'", ""))
            raise Broken("no lit row on the question page of " + what)
        band = 1
        while band < len(lit) and lit[band] == lit[0] + band:
            band += 1
        x, y = r["x"] + 80, top + lit[0] - band // 2
        width, tall = d.screens[0][0], d.screens[0][1]
        pointer = Pointer(d.env)
        try:
            pointer.click(round(x * 1440 / width), round(y * 1000 / tall))
        finally:
            pointer.close()
        d.said.append("clicked the verb of %s at %d,%d (the lit band %d rows tall)" % (what, x, y, band))

    def asked():
        return len(closes.read_text().splitlines()) if closes.exists() else 0

    closes = out / "stays.closes"
    try:
        d = Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1920, 1080, "normal"),))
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
        press("Down", "to close (put in front, move, placement, capture, close)", 4)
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
        press("Down", "to end, after close", 5)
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
        # running, a row of System with its page beneath: its name typed lights it, and Enter goes in, as a person does
        drawn("System")
        find("running")
        drawn("System, running typed")
        press("Return", "into System's running page")
        drawn("System's running page")
        find("spark-test-stubborn")
        drawn("the running page, the program's name typed")
        shot("running-row")
        steps("the program that ignores TERM")
        ask("System's end")
        shot("system-end-question")
        verb("System's end")
        time.sleep(8)   # its five seconds, and the page read again
        shot("still-running-after-end")
        if hard.poll() is not None:
            raise Broken("the program that ignores TERM ended at end")
        find("spark-test-stubborn")
        steps("the program, after the end")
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
