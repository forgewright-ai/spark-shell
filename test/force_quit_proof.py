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
from desk import Broken, Desktop, NotRun, fenced  # noqa: E402
from journeys import go, open_home  # noqa: E402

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

    def find(words):
        """The search cleared, then WORDS typed, once the page has had time to load its rows: a page still loading
        lights nothing, and words typed on words already there find nothing"""
        time.sleep(3)
        d.key(*(["-k", "BackSpace"] * 40))
        d.key(words)
        time.sleep(1.5)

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
        d.key("-k", "F9")
        shot("window-steps")
        for _ in range(4):
            d.key("-k", "Down")   # put in front, move, placement, capture, close
        d.key("-k", "Return")
        shot("close-question")
        d.key("-k", "Up", "-k", "Return")
        d.until(lambda: asked() >= 2, "the row's close to reach the window", 10, Broken)
        time.sleep(3)
        if stays.poll() is not None:
            raise Broken("the window that stays ended at close")
        # what the window list's gate says of this window, asked by a shell of its own as the provider would after the close
        stays_id = next(w["id"] for w in d.windows() if w.get("app_id") == "spark-test-stays")
        gate = d.sh("sh", "-c", 'REPO=$1; for m in "$1"/src/*.sh; do . "$m"; done; TMP=$(mktemp -d); config_load; echo "$2" > "$TMP/close.failed"; '
                    'echo "program: $(win_program "$2" || echo none)"; win_end_gate end "$2"; echo "gate: $?"', "sh", str(REPO), str(stays_id), seconds=60)
        d.said.append("the window's own: pid %s, %s" % (next(w["pid"] for w in d.windows() if w.get("app_id") == "spark-test-stays"),
                      " | ".join((gate.stdout + gate.stderr).strip().splitlines())[:300]))
        # which providers the dialog runs, and every close record on disk with what it holds
        provs = d.sh("sh", "-c", 'for p in /proc/[0-9]*; do c=$(tr "\\000" " " < "$p/cmdline" 2>/dev/null) || continue; '
                     'case $c in *" provide "*) echo "${p#/proc/}: $c" ;; esac; done', seconds=30)
        recs = d.sh("sh", "-c", 'find /tmp "${TMPDIR:-/tmp}" -maxdepth 3 -name close.failed -user "$(id -u)" 2>/dev/null | while read -r f; do echo "$f: $(cat "$f")"; done', seconds=30)
        d.said.append("providers: " + " | ".join(l[-90:] for l in provs.stdout.strip().splitlines())[:900])
        d.said.append("close records: " + (" | ".join(recs.stdout.strip().splitlines()) or "none"))
        find("spark-test-stays")
        d.key("-k", "F9")
        shot("window-offers-end")
        # the steps the dialog holds may be the ones from before the close: back to the list, its rows read again, a second look
        d.key("-k", "Escape")   # one: the steps page back to the list, never the dialog closed
        time.sleep(4)
        find("spark-test-stays")
        d.key("-k", "F9")
        shot("window-offers-end-read-again")
        for _ in range(5):
            d.key("-k", "Down")
        d.key("-k", "Return")
        shot("end-question")
        d.key("-k", "Up", "-k", "Return")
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
        go(d, "system")
        find("running")
        d.key("-k", "Return")
        find("spark-test-stubborn")
        shot("running-row")
        d.key("-k", "F9", "-k", "Return")
        shot("system-end-question")
        d.key("-k", "Up", "-k", "Return")
        time.sleep(8)   # its five seconds, and the page read again
        shot("still-running-after-end")
        if hard.poll() is not None:
            raise Broken("the program that ignores TERM ended at end")
        find("spark-test-stubborn")
        d.key("-k", "F9")
        shot("force-offered")
        d.key("-k", "Down", "-k", "Return")
        shot("force-question")
        d.key("-k", "Up", "-k", "Return")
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
    print("force quit proof: %s; its pictures are in %s" % (word, out), flush=True)
    return {"G": 0, "R": 1, "N": 3}[word[0]]


if __name__ == "__main__":
    sys.exit(main())
