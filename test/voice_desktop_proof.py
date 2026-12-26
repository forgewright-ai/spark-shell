#!/usr/bin/env python3
"""Voice on a real sway, headless: a stand-in engine that speaks the ear's contract, its words typed into
the window that has the focus, the mic on every title band in the title's color, and the meter at the band's
right end while it listens, in cells kept for it, so nothing on the band moves and the meter follows the
window. The voice is a window's capability, like its buttons: what the words mean is the window's own affair.
Every band is neutral: the focused window's buttons wear their own colors, the others' the title's muted
color. The pointer on a button or on the mic draws its chip, the glyph and a cell at each side: close's in its
own color, the others' in the lit tone, and nothing on the band moves for it. An urgent window's band is
close's own red: its buttons and the mic wear the title's color there, and every chip the urgent lit tone.

python3 test/voice_desktop_proof.py [EVIDENCE_DIRECTORY]. A throwaway HOME and a sway of its own.
SPARK_SHELL_WINPAD names the pad's build, which draws the mic. Needs sway, swaymsg, foot, grim, wtype, python3."""

import collections
import colorsys
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "test"))
from desk import Pointer, fenced  # noqa: E402  the repo's virtual pointer: motion, button, frame; the fence
LONG = "a window whose name is far longer than any band here holds, with words enough to run off its right end"
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s   %s" % ("ok" if cond else "FAIL", what) + ("" if cond else "   %s" % (detail,)))
    if not cond:
        failed += 1


def wait_for(read, what, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        value = read()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("waited %ds for %s" % (seconds, what))


def glyphs(env, box):
    """The ink of a box of the screen, in clusters a blank column apart: (x, width, pixels, average) each.

    The ink is every pixel away from the box's own background, so it reads the same on any palette, over a
    focused band or an unfocused one."""
    x, y, w, h = box
    raw = subprocess.run(["grim", "-t", "ppm", "-g", "%d,%d %dx%d" % box, "-"], env=env, capture_output=True, check=True).stdout
    data = raw.split(b"\n", 3)[3]
    pixel = lambda cx, cy: tuple(data[3 * (cy * w + cx):3 * (cy * w + cx) + 3])   # noqa: E731
    ground = collections.Counter(pixel(cx, cy) for cy in range(h) for cx in range(w)).most_common(1)[0][0]
    far = lambda p: sum(abs(a - b) for a, b in zip(p, ground)) > 90   # noqa: E731
    columns = [[pixel(cx, cy) for cy in range(h) if far(pixel(cx, cy))] for cx in range(w)]
    out, run, blanks, at = [], [], 0, 0
    for cx, ink in enumerate(columns + [[]] * 4):
        if ink:
            if not run:
                at = cx
            run.append(ink)
            blanks = 0
        else:
            blanks += 1
            if run and blanks >= 4:
                flat = [p for col in run for p in col]
                out.append((at, len(run), len(flat), tuple(sum(c[i] for c in flat) // len(flat) for i in range(3))))
                run = []
    return out


def chip(env, box, color, ink=None):
    """The chip of one color in a box of the screen: its left, its width, its top and its height in the box,
    whether each of its rows is as wide (a clean rectangle), and how many of its pixels are a glyph's in
    `ink`, two fifths of the way from the chip's color to it or more. None where the color fills no row."""
    w, h = box[2], box[3]
    raw = subprocess.run(["grim", "-t", "ppm", "-g", "%d,%d %dx%d" % box, "-"], env=env, capture_output=True, check=True).stdout
    data = raw.split(b"\n", 3)[3]
    pixel = lambda cx, cy: tuple(data[3 * (cy * w + cx):3 * (cy * w + cx) + 3])   # noqa: E731
    rows = {}
    for cy in range(h):
        xs = [cx for cx in range(w) if max(abs(a - b) for a, b in zip(pixel(cx, cy), color)) <= 3]
        if len(xs) >= 4:
            rows[cy] = (xs[0], xs[-1] + 1)
    if not rows:
        return None
    left, right, top, bottom = min(a for a, _ in rows.values()), max(b for _, b in rows.values()), min(rows), max(rows) + 1
    clean = len(rows) == bottom - top and set(rows.values()) == {(left, right)}
    inked = 0
    if ink:
        span = [b - a for a, b in zip(color, ink)]
        size = sum(d * d for d in span) or 1
        for cy in range(top, bottom):
            for cx in range(left, right):
                off = [q - a for q, a in zip(pixel(cx, cy), color)]
                along = sum(o * d for o, d in zip(off, span)) / size
                if along >= 0.4 and max(abs(o - along * d) for o, d in zip(off, span)) <= 30:
                    inked += 1
    return left, right - left, top, bottom - top, clean, inked


def settle(read, seconds=5):
    """What `read` says once it says yes, or at the end of the wait: for a check that reports what it saw."""
    end = time.time() + seconds
    value = read()
    while not value and time.time() < end:
        time.sleep(0.1)
        value = read()
    return value


def rgb(hexa):
    return tuple(int(hexa.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))


def apart(p, q):
    return sum(abs(a - b) for a, b in zip(p, q))


def hue_apart(p, q):
    """How far two colors' hues stand, in degrees: a thin glyph's pixels blend with its band, so its color is darker
    than the theme's but its hue is the same (v0.190: minimize's yellow measured olive, nearer fill's green)."""
    hue = [colorsys.rgb_to_hsv(*(v / 255 for v in c))[0] * 360 for c in (p, q)]
    d = abs(hue[0] - hue[1]) % 360
    return min(d, 360 - d)


def gray(c):
    """A glyph with no color of its own: its channels within a few steps of each other, as a neutral title is."""
    return max(c) - min(c) < 32


def band_glyphs(all_ink):
    """A band's parts: the single characters (the buttons and the mic) and what follows them (the bars, the title, and
    tile-or-float at the right end, v0.176.2). The single characters end where the title begins: a letter of it the box
    cuts at its end is the title's."""
    first = next((i for i, c in enumerate(all_ink) if c[1] > 14), len(all_ink))
    return all_ink[:first], all_ink[first:]


STUB = """#!/bin/sh
# the ear's contract, by a stand-in: a level ten times a second, the words in pieces, then the leash's end
say() { echo "$1"; sleep 0.1; }
exec 9<&0   # the leash kept on a fd of its own: a backgrounded subshell is handed /dev/null for stdin
( cat <&9 > /dev/null; kill -TERM $$ ) &   # its end ends the engine, as the ear's contract says
say 'level 3'; say 'type echo'; say 'level 5'; say 'type  voice'; say 'level 6'; say 'type  work'; say 'erase 4'; say 'type works > %s'
while :; do say 'level 6'; say 'level 2'; done
"""


def main():
    fenced()
    pad = os.environ.get("SPARK_SHELL_WINPAD", "")
    if not (pad and os.access(pad, os.X_OK)):
        raise SystemExit("SPARK_SHELL_WINPAD names no pad build")
    for tool in ("sway", "swaymsg", "foot", "grim", "wtype"):
        if not shutil.which(tool):
            raise SystemExit("missing native tool: " + tool)
    evidence = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="voice-evidence."))
    evidence.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="voice-proof."))
    runtime = root / "run"
    runtime.mkdir(mode=0o700)
    said = root / "said.txt"
    stub = root / "ear-stub"
    stub.write_text(STUB % said)
    stub.chmod(0o755)
    # a root of its own too: with none, on writes this machine's own system files where sudo asks no password
    env = {**os.environ, "HOME": str(root), "SPARK_SHELL_ROOT": str(root / "sysroot"), "XDG_CONFIG_HOME": str(root / ".config"), "XDG_STATE_HOME": str(root / ".local/state"),
           "XDG_DATA_HOME": str(root / ".local/share"), "XDG_RUNTIME_DIR": str(runtime), "WLR_BACKENDS": "headless",
           "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1", "SPARK_SHELL_DIALOG_URL": "none", "SPARK_SHELL_FONT_URL": "none",
           "SPARK_SHELL_SEMANTIC_URL": "none", "SPARK_SHELL_WINPAD": pad}
    for name in ("SWAYSOCK", "I3SOCK", "WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
        env.pop(name, None)
    settings = root / ".config/spark-shell"
    settings.mkdir(parents=True)
    (settings / "config").write_text("DESKTOP=sway\nDISPLAY_IDLE=0\nDISPLAY_LOCK=0\nVOICE_ENGINE=%s\n" % stub)
    fonts = Path.home() / ".local/share/fonts"
    if fonts.is_dir():
        (root / ".local/share").mkdir(parents=True, exist_ok=True)
        os.symlink(fonts, root / ".local/share/fonts")

    def spark(*args):
        done = subprocess.run(["sh", str(REPO / "spark-shell"), *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        return (done.stdout + done.stderr).strip()

    spark("on", "terminal", "--yes")
    render = (root / ".config/sway/config").read_text()
    titles = [line for line in render.splitlines() if "title_format" in line]
    ok(len(titles) == 2 and all(0 <= line.find("&#x25A1;") < line.find("&#x25CB;") for line in titles),
       "the render: every title starts with the three buttons and the mic, a ring", titles)
    ok(titles and not any("foreground=" in line for line in titles),
       "the render: the ring wears the title's color from the first, as the buttons do", titles)
    ok("bindsym --no-repeat Mod4+space exec %s/spark-shell desktop voice press" % REPO in render
       and "bindsym --release Mod4+space exec %s/spark-shell desktop voice release" % REPO in render,
       "the render: Super+Space pressed and released are the voice's", [line for line in render.splitlines() if "voice" in line])
    children = [subprocess.Popen(["sway", "-c", str(root / ".config/sway/config")], env=env, cwd=root, stdout=subprocess.DEVNULL, stderr=open(root / "sway.log", "w"))]
    pointer = None
    try:
        sock = wait_for(lambda: next(iter(runtime.glob("sway-ipc.*.sock")), None), "sway's socket")
        display = wait_for(lambda: next((p.name for p in runtime.glob("wayland-*") if not p.name.endswith(".lock")), None), "the display")
        env["SWAYSOCK"], env["WAYLAND_DISPLAY"] = str(sock), display

        def sway(*words):
            return subprocess.run(["swaymsg", *words], env=env, capture_output=True, text=True, timeout=10).stdout

        def windows(node, out):
            if node.get("app_id") == "foot":
                out.append(node)
            for k in node.get("nodes", []) + node.get("floating_nodes", []):
                windows(k, out)
            return out

        def terminal(name):
            return next(w for w in windows(json.loads(sway("-t", "get_tree")), []) if w["name"] == name)

        def band(name, side="left"):   # a title band's left end, where the buttons and the mic are, or the cells kept for the meter at its right end
            w = terminal(name)
            r, d = w["rect"], w["deco_rect"]
            y, h = r["y"] - d["height"] + 2, d["height"] - 4
            if side == "left":
                return r["x"] + 10, y, min(260, r["width"] - 20), h
            # the pad's METER cells: the last of the whole cells before tile-or-float, which ends at sway's titlebar
            # padding 2 px short, with a part of a cell between (v0.176.2), as winpad's buttons::title lays them
            room = int((r["width"] - 24 - 3 * cell) // cell)
            return round(r["x"] + 12 + (room - 8) * cell), y, round(8 * cell), h

        def state():
            path = runtime / "spark-shell-voice.state"
            return path.read_text() if path.exists() else ""

        def shot(name):
            subprocess.run(["grim", str(evidence / (name + ".png"))], env=env, check=False)

        def why():
            log = runtime / "spark-shell-voice/log"
            return (log.read_text().replace("\n", " | ")[-300:] if log.exists() else "(no log)")

        def handed():   # what spark-shell handed the pad, read from the pad itself
            pid = (runtime / "spark-shell-winpad.pid").read_text().split()[0]
            items = Path("/proc/%s/environ" % pid).read_bytes().decode(errors="replace").split("\0")
            return dict(item.split("=", 1) for item in items if item.startswith("WINPAD_") and "=" in item)

        def move(x, y):
            pointer.send(5, 1, int(time.monotonic() * 1000) & 0xffffffff, int(x), int(y), 1920, 1080)   # motion_absolute, in the screen's own pixels
            pointer.send(5, 4)
            pointer.sync()

        def chip_on(name, mark, color, ink=None):
            """A button's chip in a color, a cell wide or more, read in the button's own three cells; none without."""
            x, y, w, h = band(name)
            found = chip(env, (round(x + mark[0] + mark[1] / 2 - 1.5 * cell), y, round(3 * cell), h), color, ink)
            return found if found and found[1] >= cell else None

        def hover(name, mark, color, ink=None, off=0):
            """The pointer on a button of a band, `off` cells from its glyph's middle, and the button's chip once it
            wears the color; none if it never does."""
            x, y, w, h = band(name)
            move(x + mark[0] + mark[1] / 2 + off * cell, y + h // 2)
            return settle(lambda: chip_on(name, mark, color, ink))

        def band_text(kind):   # the color sway writes a band's title in: the text of its client line in the render
            words = next((line.split() for line in render.splitlines() if line.split()[:1] == ["client." + kind]), [])
            return rgb(words[3]) if len(words) > 3 else rgb(look["WINPAD_GROUND"])

        def three_cells(width):   # half a cell either way: a glyph from another face has a width of its own
            return 2.5 * cell <= width <= 3.5 * cell

        def others(name, mark, all_ink):   # where the ink of a band starts, a button's own three cells left out
            # and two pixels more: where a cell is not whole pixels the chip's edge falls just outside them
            lo, hi = mark[0] + mark[1] / 2 - 1.5 * cell - 2, mark[0] + mark[1] / 2 + 1.5 * cell + 2
            return sorted(c[0] for c in all_ink if not lo <= c[0] <= hi)

        sway("output", "*", "resolution", "1920x1080")
        time.sleep(1.5)
        sway("exec", "foot --app-id foot --title '%s' -e sleep 1000" % LONG)
        time.sleep(1)
        sway("[app_id=spark-dialog]", "kill")
        sway("exec", "foot --app-id foot --title shell bash --norc --noprofile")
        wait_for(lambda: len(windows(json.loads(sway("-t", "get_tree")), [])) >= 2, "two terminals")
        time.sleep(2)
        wait_for(lambda: (runtime / "spark-shell-winpad.pid").exists(), "the pad")
        time.sleep(1.5)
        shot("1-at-rest")
        look = handed()
        close, title, behind = rgb(look["WINPAD_CLOSE"]), band_text("focused"), band_text("unfocused")
        own = [rgb(look[k]) for k in ("WINPAD_CLOSE", "WINPAD_MIN", "WINPAD_FILL")]
        close_ink = rgb(look.get("WINPAD_CLOSE_INK") or look["WINPAD_GROUND"])   # the glyph on close's chip
        marks, after = band_glyphs(glyphs(env, band("shell")))
        ok(len(marks) == 4, "the focused terminal's band: the three buttons and the mic, four single glyphs", [(c[0], c[1]) for c in marks])
        if len(marks) == 4:
            mic_end = marks[3][0] + marks[3][1]
            gap = min((c[0] - mic_end for c in after), default=999)
            ok(gap < 40, "the title follows the mic, with no room left empty between them", (mic_end, gap))
            buttons = [c[3] for c in marks[:3]]
            mic = marks[3][3]
            ok(all(not gray(buttons[i]) and hue_apart(buttons[i], own[i]) == min(hue_apart(buttons[i], o) for o in own) for i in range(3))
               and gray(mic), "with the focus the three buttons wear their own colors and the mic the title's, not close's red",
               (buttons, mic, own, title))
            cell = (marks[1][0] - marks[0][0]) / 3.0   # one character of a title, from the glyphs the pad places three cells apart
        rest_end = glyphs(env, band("shell", "right"))
        ok(not rest_end, "at rest the band's right end is empty: the meter's cells are kept for it, not drawn",
           [(c[0], c[1]) for c in rest_end])
        # the busy terminal's band carries the mic too: the voice is every window's
        busy, busy_after = band_glyphs(glyphs(env, band(LONG)))
        ok(all(abs(a[0] - b[0]) <= 2 for a, b in zip(busy[:4], marks[:4])) and len(busy) >= 4,
           "a window running something of its own carries the mic as well: the capability is the window's",
           ([(c[0], c[1]) for c in busy[:4]], [(c[0], c[1]) for c in marks[:4]]))
        if len(marks) == 4 and len(busy) >= 4 and busy_after:
            ok(all(gray(c[3]) for c in busy[:4]),
               "without the focus the three buttons and the mic wear that band's muted title color, as macOS and GNOME gray a window in the back",
               ([c[3] for c in busy[:4]], behind, own))
            # the pointer on a button: its chip, the glyph and a cell at each side, and nothing on the band moves. A chip
            # of half cells is not a clean rectangle on every family's pango, so the room stays whole cells
            ok(look.get("WINPAD_LIT") and not look.get("WINPAD_HALF"),
               "spark-shell hands the pad the lit tone, the chip's on every band but an urgent one",
               {k: look.get(k) for k in ("WINPAD_HALF", "WINPAD_LIT", "WINPAD_FONT")})
            lit_tone = rgb(look["WINPAD_LIT"])
            at_rest = marks + after
            tall = band("shell")[3] - 4   # the title's line: the band less sway's padding over and under it
            pointer = Pointer(env)
            for i, what, tone in ((0, "close", close), (1, "minimize", lit_tone), (2, "fill", lit_tone), (3, "the mic", lit_tone)):
                ink = (close_ink, own[1], own[2], title)[i]
                # half a cell left of the glyph's middle, still on the button: a headless sway draws the pointer into
                # the screen, and Debian's hand reached the chip's last column from the middle (v0.190)
                found = hover("shell", marks[i], tone, ink, off=-0.5)
                ok(found and found[5] >= 4, "the pointer on %s, with the focus: a chip in %s"
                   % (what, "close's color, the glyph in close's ink" if i == 0 else "the lit tone, the glyph as it was"), (found, tone, ink))
                if not found:
                    continue
                ok(three_cells(found[1]) and abs(found[0] + found[1] / 2 - 1.5 * cell) <= cell / 3,
                   "its chip is the glyph and a cell at each side, the button's three cells", (found, cell))
                ok(found[4] and found[3] >= tall - 1, "a clean rectangle as tall as the title's line", (found, tall))
                now = others("shell", marks[i], glyphs(env, band("shell")))
                ok(now == others("shell", marks[i], at_rest), "and nothing else on the band moves", (now, others("shell", marks[i], at_rest)))
            red = chip_on("shell", marks[3], close)
            ok(not red, "the mic's chip is never close's red", red)
            shot("1-the-mic-under-the-pointer")
            beside = hover("shell", marks[2], lit_tone, off=1.2) and not chip_on("shell", marks[3], lit_tone)
            ok(beside and hover("shell", marks[3], lit_tone, off=-1.2) and not chip_on("shell", marks[2], lit_tone),
               "a button takes the pointer across its three cells: beside fill's chip it is fill's, a cell on the mic's", beside)
            for i, what, ink in ((1, "minimize", behind), (0, "close", close_ink), (3, "the mic", None)):
                found = hover(LONG, busy[i], close if i == 0 else lit_tone, ink)
                ok(found and (ink is None or found[5] >= 4) and three_cells(found[1]),
                   "the pointer on %s, without the focus: a chip in %s, %s"
                   % (what, "close's color" if i == 0 else "the lit tone", "the glyph in close's ink" if i == 0 else "the glyph as it was"), (found, ink, cell))
            ok(terminal("shell")["focused"], "the pointer on another window's buttons leaves the focus where it was")
            r = terminal("shell")["rect"]
            move(r["x"] + r["width"] // 2, r["y"] + r["height"] // 2)
            ok(settle(lambda: not chip_on(LONG, busy[3], lit_tone) and sorted(c[0] for c in glyphs(env, band("shell"))) == sorted(c[0] for c in at_rest)),
               "the pointer gone, the chips go and the band stands as it stood", (sorted(c[0] for c in glyphs(env, band("shell"))), sorted(c[0] for c in at_rest)))
            shot("1-pointer-gone")
            # an urgent window's band is close's own red, where close's color could not be seen: the three buttons
            # and the mic wear the title's color there, as on a band without the focus, and under the pointer every
            # chip, close's too, is the urgent lit tone with the glyph as it was
            ok(look.get("WINPAD_URGENT_LIT") and look.get("WINPAD_CLOSE_INK"),
               "spark-shell hands the pad the lit tone of an urgent band and the ink on close's chip",
               {k: look.get(k) for k in ("WINPAD_URGENT_LIT", "WINPAD_CLOSE_INK", "WINPAD_LIT", "WINPAD_GROUND")})
            urgent_tone, urgent_title = rgb(look.get("WINPAD_URGENT_LIT") or look["WINPAD_LIT"]), band_text("urgent")
            waiting = terminal(LONG)["id"]

            def in_title_color(c, i):   # nearer the title's color than the button's own; close's own is the band's, unseen there
                return i in (0, 3) or apart(c[3], urgent_title) < apart(c[3], own[i])

            def urgent_band():   # the urgent band's buttons and mic, once all four are seen where they stood, in the title's color
                found = band_glyphs(glyphs(env, band(LONG)))[0][:4]
                stood = len(found) == 4 and all(abs(a[0] - b[0]) <= 2 for a, b in zip(found, busy))
                return found if stood and all(in_title_color(c, i) for i, c in enumerate(found)) else None

            sway("[con_id=%d]" % waiting, "urgent", "enable")
            wait_for(lambda: terminal(LONG)["urgent"], "sway marks the window urgent")
            urgent = settle(urgent_band)
            shot("1-urgent")
            ok(urgent, "an urgent window's band: close, minimize, fill and the mic all seen, in the title's color, where they stood",
               ([(c[0], c[3]) for c in band_glyphs(glyphs(env, band(LONG)))[0][:4]], [c[0] for c in busy[:4]], urgent_title, own))
            if urgent:
                urgent_rest = glyphs(env, band(LONG))
                ok(not any(chip_on(LONG, mark, urgent_tone) for mark in urgent),
                   "at rest the urgent band has no chip: its lit tone is not the band's own color", (urgent_tone, close))
                for i, what in enumerate(("close", "minimize", "fill", "the mic")):
                    found = hover(LONG, urgent[i], urgent_tone, urgent_title)
                    ok(found and found[5] >= 4 and three_cells(found[1]),
                       "the pointer on %s, on the urgent band: a chip in the urgent lit tone, the glyph in the title's color" % what,
                       (found, urgent_tone, urgent_title, cell))
                    now = others(LONG, urgent[i], glyphs(env, band(LONG)))
                    ok(now == others(LONG, urgent[i], urgent_rest), "and nothing else on the band moves", (now, others(LONG, urgent[i], urgent_rest)))
                    if i == 0:
                        shot("1-urgent-close-under-the-pointer")
            ok(terminal("shell")["focused"] and terminal(LONG)["urgent"], "the pointer on its buttons leaves the focus and the urgency where they were")
            # the focus ends the urgency, as on any sway; the focus back on the shell, the band stands as it stood
            move(r["x"] + r["width"] // 2, r["y"] + r["height"] // 2)
            sway("[con_id=%d]" % waiting, "focus")
            wait_for(lambda: not terminal(LONG)["urgent"], "the focus ends the urgency")
            sway("[title=shell]", "focus")
            wait_for(lambda: terminal("shell")["focused"], "the focus back on the shell")

            def calm_band():   # the band as it stood before: all four where they stood, in the muted title color
                found = band_glyphs(glyphs(env, band(LONG)))[0][:4]
                stood = len(found) == 4 and all(abs(a[0] - b[0]) <= 2 for a, b in zip(found, busy))
                return stood and all(gray(c[3]) for c in found)

            ok(settle(calm_band), "the urgency over, the buttons wear the muted title color again",
               [(c[0], c[3]) for c in band_glyphs(glyphs(env, band(LONG)))[0][:4]])
        spill = glyphs(env, band(LONG, "right"))
        ok(sum(c[1] for c in spill) <= 4,
           "a name longer than its band is cut: it stops at the meter's cells and is not drawn under them",
           [(c[0], c[1]) for c in spill])
        # the shell: the words come as they are said, and Enter runs the line
        sway("[title=shell]", "focus")
        time.sleep(0.5)
        answer = spark("desktop", "voice", "toggle")
        ok(answer == "voice: listening", "the mic clicked on the shell: listening", answer)
        try:
            wait_for(lambda: "listening 1" in state(), "the state says listening")
        except AssertionError:
            log = runtime / "spark-shell-voice/log"
            raise AssertionError("the session never listened: state %r, log %r, windows %r"
                                 % (state(), log.read_text()[-400:] if log.exists() else "(none)",
                                    [(w["name"], w.get("pid"), w.get("focused")) for w in windows(json.loads(sway("-t", "get_tree")), [])]))
        time.sleep(1.2)
        shot("2-listening")
        lit, lit_after = band_glyphs(glyphs(env, band("shell")))
        ok(len(lit) == 4 and [c[0] for c in lit_after] == [c[0] for c in after],
           "while it listens the buttons, the mic and the title stand where they stood: nothing on the band moves",
           ([(c[0], c[1]) for c in lit], [c[0] for c in lit_after], [c[0] for c in after], why()))
        box = band("shell", "right")
        meter = glyphs(env, box)
        # two characters of slack: where the desktop's own font is not installed the blocks come from
        # another face, narrower than the cells kept for them, and the line ends that much short
        # and a pixel more, as the cell is a ninth of what three signs of that face measure
        ok(meter and meter[-1][0] + meter[-1][1] >= box[2] - 2 * cell - 1 and meter[-1][0] + meter[-1][1] - meter[0][0] >= box[2] / 2,
           "the meter runs in the cells kept for it at the band's right end, where nothing was drawn at rest",
           ([(c[0], c[1]) for c in meter], box[2], cell, [(c[0], c[1]) for c in rest_end], why()))
        if meter and len(lit) == 4:
            text = [c[3] for c in lit_after] or [c[3] for c in lit[:3]]
            bars, red = chip(env, box, title), chip(env, box, close)
            ok(bars and not red and min(apart(lit[3][3], c) for c in text) < apart(lit[3][3], close),
               "the meter and the mic's dot wear the band's own text color, not close's red", (bars, red, lit[3][3], text, close))
        # the band is the window's own frame: a narrower screen carries the meter to the band's new right end
        sway("output", "*", "resolution", "1440x900")
        time.sleep(2)
        narrow = band("shell", "right")
        moved = glyphs(env, narrow)
        ends = [c[-1][0] + c[-1][1] for c in (meter, moved) if c]
        ok(narrow[0] != box[0] and len(ends) == 2 and abs(ends[0] - ends[1]) <= 12,
           "a narrower screen: the meter kept the band's right end, within the character it is placed by",
           (box[0], narrow[0], ends, why()))
        shot("2-narrow")
        sway("output", "*", "resolution", "1920x1080")
        time.sleep(2)
        answer = spark("desktop", "voice", "toggle")
        ok(answer == "voice: off", "clicked again: off", (answer, why()))
        wait_for(lambda: "listening 0" in state(), "the state at rest")
        time.sleep(0.7)
        quiet, quiet_after = band_glyphs(glyphs(env, band("shell")))
        ok(len(quiet) == 4 and [c[0] for c in quiet_after] == [c[0] for c in after] and not glyphs(env, band("shell", "right")),
           "off again: the meter is gone from the right end and the title stands where it stood",
           ([(c[0], c[1]) for c in quiet], [c[0] for c in quiet_after]))
        shot("3-typed")
        subprocess.run(["wtype", "-s", "20", "-k", "Return"], env=env, check=False)
        wait_for(said.exists, "the line run by Enter", 5)
        ok(said.read_text().strip() == "voice works",
           "the words were typed into the shell's line as they came, an erase and all; Enter ran them", said.read_text() if said.exists() else "")
        shot("3-after")

        # A fresh window gets a fresh text buffer. An open one used to keep its first height: shrink the
        # font and the letters cross the band's top, grow it and their feet disappear inside the band.
        def title_rows():
            w = next((w for w in windows(json.loads(sway("-t", "get_tree")), []) if w["focused"] and w["name"] == "Height"), None)
            if not w or not w["deco_rect"]["height"]:
                return None
            r, h = w["rect"], w["deco_rect"]["height"]
            box = (r["x"], r["y"] - h, r["width"], h)
            raw = subprocess.check_output(["grim", "-t", "ppm", "-g", "%d,%d %dx%d" % box, "-"], env=env)
            pixels = raw.split(b"\n", 3)[3]
            blank = pixels[:3] * r["width"]
            rows = [i for i in range(h) if pixels[i * len(blank):(i + 1) * len(blank)] != blank]
            return (h, rows[0], rows[-1]) if rows else None

        def open_title(workspace):
            sway("workspace", str(workspace))
            sway("exec", "foot --title Height -e sleep 1000")
            return wait_for(title_rows, "the window titled Height")

        spark("theme", "text", "24")
        previous, _, _ = open_title(7)
        for size, workspace in ((14, 8), (40, 9)):
            spark("theme", "text", str(size))
            existing = wait_for(title_rows, "the open window's title")
            shot("title-%d" % size)
            h, top, bottom = open_title(workspace)
            ok(h != previous and 0 < top <= bottom < h - 1 and existing == (h, top, bottom),
               "text size %d: the open window's title fits its band on the same rows as a fresh title" % size, (existing, h, top, bottom))
            previous = h
    except AssertionError as e:
        ok(False, str(e))
    finally:
        if pointer:
            pointer.close()
        for c in children:
            c.terminate()
        time.sleep(1)
        for c in children:
            c.kill()
        shutil.rmtree(root, ignore_errors=True)
    print("voice proof: %s; the screens are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, evidence))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
