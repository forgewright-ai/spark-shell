#!/usr/bin/env python3
"""The dialog by touch (#a4-touch): on the desktop spark-shell on makes (test/desk.py's Desktop), with a uinput
touchscreen that sway takes through its libinput backend, a tap on a task row of Help opens its page, and a tap on
the key bar's back chip comes back, as a click and Esc do. The dialog binds touch itself (A2); this is the real tap
the Help item owes. The bar's and the pad's taps are their own proofs' (SPARK_SHELL_TOUCH=uinput).

    SPARK_SHELL_FENCE=ci SPARK_SHELL_TOUCH=uinput LIBSEAT_BACKEND=seatd SPARK_SHELL_DIALOG=PATH \\
        python3 -I test/touch_desktop_proof.py [EVIDENCE]

Needs /dev/uinput writable and a seat seatd gives: CI's runner, never the reference machine."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk          # noqa: E402
import touchscreen   # noqa: E402

W, H = 1920, 1080
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + str(detail)), flush=True)
    if not cond:
        failed += 1


def main():
    desk.fenced()
    if os.environ.get("SPARK_SHELL_TOUCH") != "uinput" or not touchscreen.available():
        raise SystemExit("touch proof: needs SPARK_SHELL_TOUCH=uinput and /dev/uinput writable")
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="touch-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    finger = touchscreen.Touchscreen(W, H)
    d = desk.Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((W, H, "normal"),))
    d.env["WLR_BACKENDS"] = "headless,libinput"
    d.env.pop("WLR_LIBINPUT_NO_DEVICES", None)
    (d.home / ".config/sway/config.d/touch.conf").write_text("input type:touch map_to_output HEADLESS-1\n")
    try:
        d.start()
        print("touch: sway %s" % subprocess.run(["sway", "--version"], capture_output=True, text=True).stdout.strip(), flush=True)
        inputs = d.msg("-t", "get_inputs")
        ok(any(i.get("type") == "touch" for i in inputs), "sway takes the uinput touchscreen as a touch device", [i.get("type") for i in inputs])

        def title():
            w = d.dialog()
            return (w or {}).get("name") or ""

        d.shell("desktop", "home")   # home's window, as Super+Space opens it (journeys.py's open_home)
        d.until(lambda: d.dialog() and d.dialog().get("focused"), "home open, with the keys")
        d.key("-k", "F1")
        d.until(lambda: "keys" in title(), "help / keys open by F1")
        d.key("-k", "Escape")   # help's own page (group six)
        d.until(lambda: "help" in title(), "Help by Esc from its keys")
        time.sleep(1.5)
        r = d.dialog()["rect"]
        d.sh("grim", str(out / "help.png"))
        # Help's first part, "apps and windows", under the filter, the crumb and the heading common tasks: at the
        # default size the row's middle stands 157 px under the window's top (the dialog's metrics)
        finger.tap(r["x"] + r["width"] // 2, r["y"] + 157)
        try:
            d.until(lambda: "apps and windows" in title(), "a tap on Help's first part to open it", 10)
        except desk.NotRun:
            pass
        d.sh("grim", str(out / "tapped.png"))
        ok("apps and windows" in title(), "a tap on a row of Help opens it, as a click does", title())
        # the key bar's back chip, at the window's bottom left: a tap there is Esc, back to Help's row
        r = d.dialog()["rect"]
        finger.tap(r["x"] + 50, r["y"] + r["height"] - 21)
        try:
            d.until(lambda: "help" in title(), "a tap on the back chip to come back to Help", 10)
        except desk.NotRun:
            pass
        d.sh("grim", str(out / "back.png"))
        ok("help" in title(), "a tap on the key bar's back chip comes back to Help, as Esc does", title())
    finally:
        d.stop()
        finger.close()
    print("touch proof: %s; the screens are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, out), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
