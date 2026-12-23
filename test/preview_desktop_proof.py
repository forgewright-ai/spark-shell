#!/usr/bin/env python3
"""A theme's picture preview where no thumbnailer is, for real: on the desktop spark-shell on makes (test/desk.py's
Desktop), on a headless sway, the theme is Mars Conquest, whose wallpaper is a photo (WALLPAPER=picture), and pictures
are drawn small through rsvg-convert alone (SPARK_SHELL_NO_THUMB, as on the owner's tablet, which has no
gdk-pixbuf-thumbnailer). A 960 square preview, as the fallback once drew a wide photo, is planted in the theme
previews first, under a name of the old kind. Home's theme page waits for F3: the preview it makes and shows is 960 wide
in the photo's own shape, never the square (the owner, v0.221: the Cinematic Worlds previews stood small in empty
bands). A picture of the page goes to EVIDENCE.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_DIALOG=PATH python3 -I test/preview_desktop_proof.py [EVIDENCE]"""

import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import zlib

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402

failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + repr(detail)), flush=True)
    if not cond:
        failed += 1


def png_size(path):
    data = Path(path).read_bytes()[:24]
    return struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" else None


def square_png(path, side):
    """A plain grey PNG, SIDE square: the shape the old fallback drew a wide photo in."""
    row = b"\x00" + b"\x40" * (side * 3)
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(row * side)) + chunk(b"IEND", b""))


def shapes():
    """The functions alone, before any desktop. No suite row of CI has rsvg-convert, so they are held here (red on #299)."""
    with tempfile.TemporaryDirectory(prefix="preview-shapes.") as scratch:
        env = dict(os.environ, HOME=scratch, SPARK_SHELL_NO_THUMB="1",
                   XDG_STATE_HOME=scratch + "/state", XDG_CONFIG_HOME=scratch + "/config", XDG_CACHE_HOME=scratch + "/cache")

        def run(body):
            got = subprocess.run(["sh", "-c", 'REPO=$1; for m in "$1"/src/*.sh; do . "$m"; done; TMP=$2; art=$1/gallery/core/atlas-awakening/atlas-awakening\n' + body,
                                  "sh", str(REPO), scratch], env=env, capture_output=True, text=True, timeout=120)
            return got.stdout.split("\n")[:-1], got.stderr[-300:]
        said, why = run('for f in landscape-1 portrait; do pic_png "$art-$f.jpg" "$2/$f.png" 960 && png_size "$2/$f.png"; done')
        ok(said == ["960 540", "540 960"], "a picture drawn small without the thumbnailer: 3840x2160 gives 960x540, a tall one 540x960, no square", (said, why))
        said, why = run('THUMB_DIR=$2/thumbs; mkdir -p "$THUMB_DIR"\n'
                        'for f in old after; do pic_drawn "$art-landscape-1.jpg" 960x960 meet "$THUMB_DIR/$f-960.png" && png_size "$THUMB_DIR/$f-960.png"\n'
                        'wall_thumbs >/dev/null 2>&1 || :; [ -e "$THUMB_DIR/$f-960.png" ] && echo kept || echo gone; done')
        ok(said == ["960 960", "gone", "960 960", "kept"], "the 960 squares of before are drawn again once; a square picture drawn after is kept", (said, why))


def main():
    desk.fenced()
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not dialog or not os.access(dialog, os.X_OK):
        print("preview proof: SPARK_SHELL_DIALOG names no dialog build", flush=True)
        return 2
    if subprocess.run(["sh", "-c", "command -v rsvg-convert"], capture_output=True).returncode:
        ci = os.environ.get("SPARK_SHELL_FENCE") == "ci"   # every desktop row has it: without it CI would prove nothing and say so to no one
        print("preview proof: no rsvg-convert here; %s" % ("failed" if ci else "skipped"), flush=True)
        return 1 if ci else 0
    shapes()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="preview-evidence."))
    out.mkdir(parents=True, exist_ok=True)
    d = desk.Desktop(REPO, {"dialog": dialog}, out / "desk", screens=((1280, 720, "normal"),), config=(("THEME", "nord"),))
    d.env["SPARK_SHELL_NO_THUMB"] = "1"
    d.env["SPARK_SHELL_TEST_STATE"] = "1"
    thumbs = d.home / ".local/state/spark-shell/thumbs"
    (thumbs / "themes").mkdir(parents=True, exist_ok=True)
    planted = thumbs / "themes" / "mars-conquest-1-960.png"   # a preview of the old stamp: its name is no new one's
    square_png(planted, 960)
    run_failed = False
    try:
        d.start()
        d.shell("theme", "mars-conquest", seconds=180)   # as a person picks it: the look and its photo as the wallpaper
        d.shell("desktop", "home", "theme")
        d.home_seen()
        made = lambda: [p for p in (thumbs / "themes").glob("mars-conquest-*.png") if p != planted]

        def page():
            try:
                return dict(line.split("=", 1) for line in (d.run / "spark-dialog.test-state").read_text().splitlines())
            except OSError:
                return {}

        def ready():
            state = page()
            if state.get("view") == "section:theme" and state.get("state") == "ready" and int(state.get("rows", 0)):
                return state["lit"], state["focus"]
            return None

        before = d.until(ready, "the current theme to be selected", 60)
        ok(not made(), "Home waits for an explicit preview", made())
        d.key("-k", "F3")
        d.until(lambda: page().get("view") == "preview", "F3 to open the preview")
        d.until(made, "Mars Conquest's preview to be made", 60)
        time.sleep(3)   # the page draws the preview once it is read
        subprocess.run(["grim", str(out / "theme-page.png")], env=d.env, capture_output=True, timeout=30)
        d.key("-k", "Escape")
        d.until(lambda: ready() == before, "Esc to return to the same row")
        sizes = {str(p.relative_to(thumbs)): png_size(p) for p in thumbs.rglob("*.png")}
        print("  thumbs: %s" % sizes, flush=True)
        mine = [png_size(p) for p in made()]
        ok(mine and all(s[0] == 960 and s[1] < 960 for s in mine), "Mars Conquest's preview, made where the square stood, is 960 wide in the photo's own shape", mine)
        ok(all(s and s[0] != s[1] for k, s in sizes.items() if k != "themes/" + planted.name), "every picture drawn small keeps its shape: no new square", sizes)
    except desk.NotRun as e:
        print("preview proof: not run: %s" % e, flush=True)
        run_failed = True
    finally:
        d.stop()
    print("preview proof: %s" % ("not run" if run_failed else "%d failed" % failed), flush=True)
    return 1 if failed or run_failed else 0


if __name__ == "__main__":
    sys.exit(main())
