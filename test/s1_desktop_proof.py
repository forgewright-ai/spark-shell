#!/usr/bin/env python3
"""S1 notifications, for real: on the desktop spark-shell on makes (test/desk.py's Desktop), on a headless sway, a
terminal full screen. Another app's critical card stays under it, out of sight. The memory guard's last word, sent the
way spark-shell sends it (spark-shell desktop memory notice 0), is drawn over it; the terminal keeps the keys, a word
typed reaches it, and a click beside the card reaches it too. Locked, the card is not drawn over the lock.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_BAR=PATH SPARK_SHELL_DIALOG=PATH python3 -I test/s1_desktop_proof.py [EVIDENCE]

The lock is the dialog's own, by the PAM service test/lock_desktop_proof.py --pam writes in CI's container; the proof
never unlocks, so no password is typed. Pictures for the owner: 01 another app's critical card under a full-screen
window (not seen), 02 the S1 card over it, 03 the lock with the S1 card not over it."""

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402

W, H = 1920, 1080
CORNER = (W - 600, 0, 600, 420)   # where a card stands: the screen's top right, under the bar's height
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("%s  %s%s" % ("ok" if cond else "FAIL", what, "" if cond else "  (%s)" % (detail,)), flush=True)
    if not cond:
        failed += 1


def locks():
    found = []
    for p in Path("/proc").glob("[0-9]*"):
        try:
            words = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if len(words) > 1 and words[0].endswith(b"spark-dialog") and words[1] == b"lock":
            found.append(int(p.name))
    return found


def changed(a, b, x0, y0, w):
    """-> the box (x, y, w, h) where two grabs of one area differ, in screen pixels; None when they do not"""
    xs, ys = [], []
    for i in range(0, min(len(a), len(b)), 3):
        if a[i:i + 3] != b[i:i + 3]:
            p = i // 3
            xs.append(p % w)
            ys.append(p // w)
    if not xs:
        return None
    return (x0 + min(xs), y0 + min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def main():
    desk.fenced()
    bar, dialog = os.environ.get("SPARK_SHELL_BAR", ""), os.environ.get("SPARK_SHELL_DIALOG", "")
    if not (os.access(bar, os.X_OK) and os.access(dialog, os.X_OK)):
        raise SystemExit("SPARK_SHELL_BAR and SPARK_SHELL_DIALOG name the bar's and the dialog's builds")
    service = Path("/etc/pam.d/spark-shell-lock")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="s1-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    d = desk.Desktop(REPO, {"bar": bar, "dialog": dialog}, out / "desk", screens=((W, H, "normal"),), config=(("WALLPAPER", "none"),))
    own = d.home / ".local/share/spark-shell/spark-dialog"   # the lock is the installed dialog, as on desktop leaves it
    own.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(dialog, own)
    own.chmod(0o755)
    if service.is_file():
        (d.home / "root/etc/pam.d").mkdir(parents=True, exist_ok=True)
        shutil.copy(service, d.home / "root/etc/pam.d/spark-shell-lock")
    typed = out / "typed"
    state = d.run / "spark-shell-notifications.state"

    def shown():
        try:
            return json.loads(state.read_text()).get("shown", [])
        except (OSError, ValueError):
            return []

    def corner():
        return d.grab(*CORNER)

    def window():
        return next((w for w in d.windows() if w.get("app_id") == "s1-proof"), {})

    def said():
        return typed.read_bytes() if typed.exists() else b""

    try:
        d.start()
        # a terminal full screen whose program hears the keys and the clicks (mouse reports on, raw: each byte as it comes)
        d.sway("exec foot --app-id s1-proof sh -c 'stty raw -echo; printf \"\\033[?1000h\"; cat > %s'" % typed)
        d.until(lambda: window().get("focused"), "the terminal with the keys")
        d.sway('[app_id="s1-proof"] fullscreen enable')
        d.until(lambda: window().get("fullscreen_mode") == 1, "the terminal full screen")
        time.sleep(1)
        ground = corner()

        # another app's critical card: kept, under the full-screen window, out of sight
        d.sh("notify-send", "-a", "another app", "-u", "critical", "Disk is failing", "Back up your files.")
        d.until(lambda: any(n["summary"] == "Disk is failing" for n in shown()), "another app's card kept")
        time.sleep(1.5)
        d.sh("grim", str(out / "01-another-apps-critical-card-under-full-screen.png"))
        other = next(n for n in shown() if n["summary"] == "Disk is failing")
        ok(other.get("s1") is False and changed(ground, corner(), *CORNER[:3]) is None,
           "another app's critical card is not marked S1 and is not seen over a full-screen window", other.get("s1"))

        # the memory guard's last word, as spark-shell sends it: over the full-screen window
        d.shell("desktop", "memory", "notice", "0")
        d.until(lambda: any(n.get("s1") for n in shown()), "the S1 card marked by the server", 15)
        d.until(lambda: changed(ground, corner(), *CORNER[:3]), "the S1 card drawn over the full-screen window", 10)
        time.sleep(1)
        card = changed(ground, corner(), *CORNER[:3])
        d.sh("grim", str(out / "02-s1-card-over-full-screen.png"))
        ok(card is not None, "the S1 card is drawn over the full-screen window", card)
        ok(window().get("focused") and window().get("fullscreen_mode") == 1, "the full-screen window keeps the keys and its screen", window())

        d.key("s1word")
        d.until(lambda: b"s1word" in said(), "a word typed with the card up", 10)
        ok(b"s1word" in said(), "a word typed reaches the full-screen window", said())

        before = said()
        x, y = card[0] - 80, card[1] + card[3] // 2   # beside the card, at its height
        pointer = desk.Pointer(d.env)
        try:
            pointer.click(round(x * 1440 / W), round(y * 1000 / H))
        finally:
            pointer.close()
        d.until(lambda: b"\x1b[M" in said()[len(before):], "the click beside the card reported by the terminal", 10)
        ok(b"\x1b[M" in said()[len(before):], "a click beside the card reaches the full-screen window", said()[len(before):])
        ok(any(n.get("s1") for n in shown()), "the S1 card stays after a click beside it")

        # locked: the card is not over the lock. The same corner with the card dismissed is the lock's own
        d.shell("desktop", "lock")
        d.until(lambda: len(locks()) == 1, "the dialog's lock up")
        time.sleep(2)
        d.sh("grim", str(out / "03-locked-s1-card-not-over-the-lock.png"))
        with_card = corner()
        d.shell("notifications", "dismiss")
        d.until(lambda: not shown(), "the cards dismissed")
        time.sleep(1.5)
        ok(changed(with_card, corner(), *CORNER[:3]) is None, "locked, the S1 card is not drawn over the lock")
    finally:
        d.stop()
    print("S1 proof: %s; the pictures are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, out), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
