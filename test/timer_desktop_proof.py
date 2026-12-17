#!/usr/bin/env python3
"""The timer, for real (#a5-timer): on the desktop spark-shell on makes (test/desk.py's Desktop), on a headless sway,
with spark's bar and the dialog. Typed over the calendar, "timer 10m tea" and "timer 5m eggs" start two; Enter on a
timer's row pauses it; the stopwatch runs and takes new laps by F7; the bar shows the time left beside the clock; a third
timer rings within one second of its end, a notification with its words; no process runs that did not run before.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_BAR=PATH SPARK_SHELL_DIALOG=PATH python3 -I test/timer_desktop_proof.py [EVIDENCE]

Pictures: 01 the calendar with two timers, one paused, beside the reminders, and the stopwatch with its laps; 02 the
bar with a timer's time left beside the clock; 03 the ended notification."""

import json
import os
from pathlib import Path
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402
from journeys import open_home, go   # noqa: E402

W, H = 1920, 1080
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("%s  %s%s" % ("ok" if cond else "FAIL", what, "" if cond else "  (%s)" % (detail,)), flush=True)
    if not cond:
        failed += 1


def main():
    desk.fenced()
    bar, dialog = os.environ.get("SPARK_SHELL_BAR", ""), os.environ.get("SPARK_SHELL_DIALOG", "")
    if not (os.access(bar, os.X_OK) and os.access(dialog, os.X_OK)):
        raise SystemExit("SPARK_SHELL_BAR and SPARK_SHELL_DIALOG name the bar's and the dialog's builds")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="timer-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    d = desk.Desktop(REPO, {"bar": bar, "dialog": dialog}, out / "desk", screens=((W, H, "normal"),), config=(("WALLPAPER", "none"),))
    d.env["SPARK_SHELL_NO_CHIME"] = "1"   # the card is measured; no sound leaves a machine the proof runs on
    state = d.home / ".local/state/spark-shell"
    timers, stopwatch = state / "timers", state / "stopwatch"
    cards = d.run / "spark-shell-notifications.state"

    def files():
        return sorted(timers.glob("t-*")) if timers.is_dir() else []

    def value(f, key):
        return next((line.split("=", 1)[1] for line in f.read_text().splitlines() if line.startswith(key + "=")), "")

    def by_words(words):
        return next((f for f in files() if value(f, "WORDS") == words), None)

    def shown():
        try:
            return json.loads(cards.read_text()).get("shown", [])
        except (OSError, ValueError):
            return []

    def started(words, name):
        """WORDS typed over the calendar and Enter, until the timer NAME's file is there: Enter before the clock's rows
        are read is the new reminder's, which refuses the words, so a slow machine types them again."""
        for _ in range(4):
            d.key(words)
            d.key("-k", "Return")
            if _wait(lambda: by_words(name), 6):
                return by_words(name)
        raise desk.NotRun("%s typed over the calendar started no timer" % words)

    def calendar():
        """The calendar from anywhere, its rows read: the words typed over it go to its rows."""
        d.shell("desktop", "home", "clock")
        time.sleep(3)

    def closed():
        for _ in range(3):
            if not d.dialog():
                return True
            d.key("-k", "Escape")
            time.sleep(1)
        return not d.dialog()

    def step(cond, what):
        if not cond:
            d.sh("grim", str(out / ("failed-%s.png" % what.split()[0].lower())))
        ok(cond, what)

    def laps():
        return stopwatch.read_text().count("LAP=") if stopwatch.exists() else 0

    def on_row(words, key, done):
        """KEY on the row that holds WORDS: typed over the calendar, the words leave that row and the new reminder, and
        Down twice lights it. A slow machine that lit another row tries again; true once DONE holds."""
        for _ in range(3):
            d.key("-k", "Escape")   # words left from a key's step, or a question, go; with none, home: the calendar again
            time.sleep(1)
            calendar()
            d.key(words)
            time.sleep(1)
            d.key("-k", "Down")
            d.key("-k", "Down")
            time.sleep(0.5)
            d.key("-k", key)
            if _wait(done, 5):
                return True
        return False

    try:
        d.start()
        open_home(d, "1")
        go(d, "clock")
        time.sleep(3)
        programs = {name for name, found in d.census().items() if found}

        tea = started("timer 10m tea", "tea")
        eggs = started("timer 5m eggs", "eggs")
        ok(value(eggs, "LENGTH") == "300" and value(tea, "LENGTH") == "600", "timer 10m and timer 5m typed over the calendar start two")

        step(on_row("tea", "Return", lambda: value(tea, "LEFT")), "Enter on a timer's row pauses it")
        step(on_row("stopwatch", "Return", lambda: stopwatch.exists() and value(stopwatch, "START")), "Enter on the stopwatch's row starts it")
        time.sleep(1)
        step(on_row("stopwatch", "F7", lambda: laps() == 1) and on_row("stopwatch", "F7", lambda: laps() == 2), "F7 takes a new lap, twice")
        closed()   # home again from closed: the calendar with no words typed over it
        calendar()
        for _ in range(9):   # down to the list's end: the timers, the stopwatch and its laps in sight
            d.key("-k", "Down")
        time.sleep(1)
        d.sh("grim", str(out / "01-calendar-two-timers-one-paused-and-the-stopwatch.png"))

        ok(closed(), "home closed")
        time.sleep(2)
        d.sh("grim", str(out / "02-bar-timer-beside-the-clock.png"))

        # a third timer, three seconds: it rings within one second of its end
        calendar()
        ring = started("timer 3s ring", "ring")
        end = int(value(ring, "END"))
        rang = d.until(lambda: next((time.time() for n in shown() if n.get("summary") == "ring"), None), "the ring's card", 15)
        late = rang - end
        ok(late <= 1.0, "the timer rings within one second of its end, with the bar running", "%.2f s late" % late)
        print("     rang %.2f s after its end; RUNG %s for END %s" % (late, value(ring, "RUNG"), end), flush=True)
        time.sleep(1)
        d.sh("grim", str(out / "03-the-ended-notification.png"))
        now = {name for name, found in d.census().items() if found}
        ok(now <= programs, "no process runs that did not run before", sorted(now - programs))
    finally:
        (out / "said.txt").write_text("\n".join(d.said) + "\n")
        d.stop()
    print("timer proof: %s" % ("ok" if not failed else "%d failed" % failed))
    sys.exit(1 if failed else 0)


def _wait(read, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if read():
            return True
        time.sleep(0.2)
    return False


if __name__ == "__main__":
    main()
