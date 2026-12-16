#!/usr/bin/env python3
"""An app opened from home, for real: on the desktop spark-shell on makes (test/desk.py's Desktop), on a headless sway,
home opens on its apps, the app's name is typed and Enter opens it. The app's window takes the screen and home steps
aside (the owner, v0.221: Enter left home on the screen). Twice: foot, whose window comes at once, and an app whose
window comes seconds later, after the launch's answer, so home's focus leaves it after the answer. Each case leaves a
picture before Enter and after, in EVIDENCE.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_DIALOG=PATH python3 -I test/launch_desktop_proof.py [EVIDENCE]

Which comes first at the dialog, sway's focus loss or the launch's answer, is the compositor's to say: the unit tests
(component/dialog/tests/apps.rs) hold both orders; this proof holds what a person sees."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402

failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + repr(detail)), flush=True)
    if not cond:
        failed += 1


def picture(d, path):
    """The whole screen, as grim takes it; a picture that cannot be taken is said, not failed."""
    got = subprocess.run(["grim", str(path)], env=d.env, capture_output=True, timeout=30)
    if got.returncode:
        print("  (no picture: %s)" % got.stderr.decode(errors="replace").strip()[:80], flush=True)


def app_shown(d, app_id):
    return next((w for w in d.windows() if w.get("app_id") == app_id and w.get("visible") and w.get("focused")), None)


def home_aside(d):
    w = d.dialog()
    return w is None or not w.get("visible")


def case(d, out, name, words, app_id, seconds):
    d.shell("desktop", "home", "apps")
    d.home_seen()
    d.key(*(["-k", "BackSpace"] * 24))   # home keeps the words of its last visit: the line cleared first
    d.key(words)
    time.sleep(1.5)
    picture(d, out / ("%s-1-typed.png" % name))
    d.key("-k", "Return")
    try:
        d.until(lambda: app_shown(d, app_id), "%s's window to have the focus" % app_id, seconds)
        d.until(lambda: home_aside(d), "home to step aside", 10)
        shown = True
    except desk.NotRun as e:
        shown = False
        print("  (%s)" % e, flush=True)
    picture(d, out / ("%s-2-after-enter.png" % name))
    ok(shown and home_aside(d), "%s opened with Enter from home's apps: its window has the focus and home is out of the way" % name,
       {"home": d.dialog(), "app": app_shown(d, app_id)})
    for w in d.windows():   # the app closed: the next case starts with the screen clear
        if w.get("app_id") == app_id:
            d.sway("[con_id=%d] kill" % w["id"])
    d.until(lambda: not any(w.get("app_id") == app_id for w in d.windows()), "%s gone" % app_id, 10)


def main():
    desk.fenced()
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not dialog or not os.access(dialog, os.X_OK):
        print("launch proof: SPARK_SHELL_DIALOG names no dialog build", flush=True)
        return 2
    if not shutil.which("foot"):
        print("launch proof: no foot here; skipped", flush=True)
        return 0
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="launch-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    d = desk.Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1280, 720, "normal"),), config=(("WALLPAPER", "none"),))
    apps = d.home / ".local/share/applications"
    apps.mkdir(parents=True, exist_ok=True)
    # a slow app: its window maps three seconds after it starts, so the launch's answer comes before home loses the focus
    (apps / "slowpoke.desktop").write_text("[Desktop Entry]\nType=Application\nName=Slowpoke\n"
                                           "Exec=sh -c 'sleep 3; exec foot --app-id slowpoke'\nTerminal=false\n")
    try:
        d.start()
        case(d, out, "foot", "foot", "foot", 15)
        case(d, out, "slowpoke", "slowpoke", "slowpoke", 20)
    except desk.NotRun as e:
        print("launch proof: not run: %s" % e, flush=True)
        failed_run = True
    else:
        failed_run = False
    finally:
        d.stop()
    print("launch proof: %s" % ("not run" if failed_run else "%d failed" % failed), flush=True)
    return 1 if failed or failed_run else 0


if __name__ == "__main__":
    sys.exit(main())
