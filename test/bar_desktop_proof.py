#!/usr/bin/env python3
"""Prove spark's bar on a headless sway of its own, through spark-shell: python3 test/bar_desktop_proof.py [DIRECTORY].

DIRECTORY takes the screens, and while the proof runs a folder of its work: a throwaway HOME, a runtime folder, a
temporary one, the stand-ins. Nothing of the machine is touched: the sway is a headless one the proof starts and
ends by its pid, the sound tool is a stand-in that keeps its state in files (wpctl's answers; pactl, amixer and
pw-dump are stand-ins too, and so are the tools of the notifications and of bluetooth, the players and spark,
which a verb could reach), the dialog's terminal is recorded and never opened, the machine's wire, wifi, bluetooth
and battery are a fixture, and the palettes are the proof's own, never a theme of the machine's: their tones are
of hues apart, so a pixel read off the screen says which tone drew it.

Three things the home sets so that every family's sway and fonts give the same answers. The pointer is a theme of
the proof's with no image: it hovers and clicks, and no capture has a cursor in it. The home's fontconfig asks for
subpixel rendering, as Ubuntu's does for every home: the bar draws its text gray all the same, so a color read off
the screen is the color it was handed. And the proof reaps what its session orphans, as an init does: a
container's first process reaps none, and a dead process nobody reaped still answers kill -0.

sway's own lines for the bar are read from the template: exec_always spark-shell bar start, the key bound to spark-shell
bar keys, and the resize mode. So the bar under proof is the one spark-shell starts, under its keeper, reading the
real spark-shell bar status. What is measured is what the bar promises: its cells, the colors it was handed, its
own geometry, by its state file and a few pixels a claim; never a font's outline, and never a time: how long a
thing takes, what is drawn while a number flows or before the shell answers, how often the bar wakes are the
unit tests', which hand the clock in (component/bar/src/bar.rs). The five gates of the bar's review, each check
named by its gate:

1 identity       the menu is three bars in the text's color in a 16 px square, the status's icons' size; the
                 workspaces are ten places here (BAR_WORKSPACES=10; five by default, and spark-shell bar workspaces
                 sets the count) of three cells in the glyph family's pair, stone, star and banner,
                 star's one unbroken line; the plate, in its place, says where you are in two digits; a gauge
                 is the same pair; the signs are icons, the bar's own drawings; a family, a palette, a preview and a theme are drawn
                 by the same process
2 behavior       by the pointer and by the keys, through the real status loop and the stand-in sound tool: the
                 sign mutes, a click on the gauge sets the level where it was, the wheel and Up and Down step
                 it, Home and End set its ends, Left and Right move past it; a change that fails comes back; a
                 place shows its workspace; the number and the other modules open their section, the menu
                 home; pin, unpin, hide and show; a button on a window, or the pointer's travel, gives the keys back
3 states         muted, off, the wire down, a microphone that records, a reminder and a window that ask, no
                 sound device, the status shell killed while its jobs hold its pipe and back with none of them
                 left, the bar ended with ABRT and started again by its keeper, stopped on purpose, loading
                 before the first line, a binding mode, its name's end three cells before the status or the
                 dots, and a screen at rest: no bar and no room kept while it shows the rest workspace
4 accessibility  the tones on the screen are the look's, the accent on the plate and the keys' line alone; the
                 text reads at 4.5 to 1 on the ground and on a chip, and the plate's digits are the look's ink;
                 under the pointer each part alone stands on a chip of the lit tone, in its own color, a dim one
                 raised, every sign's chip the same size; the keys go through every target once, left to right,
                 a line at the plate's foot under the one they are on; every control has a name; nothing moves
                 at rest
5 geometry       the spec's numbers at 16 px, by the state file and by the screen: the run of 300 px, the plate
                 of 30 by 28 in its place, the room kept for the pad's windows, gaps of one, two and three
                 cells, a grip before each group; no cell moves with a value, a state or the workspace
                 shown; what a bar short of width gives up, in order; the bottom edge, by the verb and by the
                 bar dragged by its own ground, an accent line across the edge it would land at while it is
                 held there; a placed window at its half of the area after each move; two screens, each with
                 its own plate, one at rest alone

And a part of its own, pad, where SPARK_SHELL_WINPAD names spark-winpad's build (a note says so where it names
none): a window minimized through spark-shell starts the pad, which stands on the bar in the room the bar keeps
for it, on a surface of its own: its grip and a cell a window, a chip under the pointer, no strip kept, no module
named pad on the line while it is in sight there; hidden and shown; dragged by its grip off the bar, back onto
it, shown on the bar while it is held there with the line at the screen's edge over it, and to the bar's edge,
where it docks in a strip of its own, the bar's line saying the module while the pad
is off the bar and not while it is on it, by the same status loop; a click on a cell brings the window back.

Last, live, on a second sway of the proof's: two screens, the second turned, each with a picture of its own, and
sway's lines for the bar are the ones spark-shell renders, so a reload reads what the verbs wrote. The bar hidden,
shown, moved, and the tray switched on and off reload nothing: sway says no reload, the wallpaper's drawer is the same
process, both pictures are pixel for pixel what they were, a window whose rule made it unseen when it opened is as
seen as it was after its title changes; the status loop runs while the bar is hidden; one host of the tray's runs while
the tray is on and the bar shown, and none otherwise, after a real reload too; and the same with sway's own bar where no
spark-bar runs.

BAR_PROOF_FONT names a face for the proof's config and hides the Monaspace faces from the proof's home: this
machine as one of the rows that have DejaVu Sans Mono alone. BAR_PROOF_PARTS names the parts to run, all of them
without it. BAR_PROOF_TIMES says how long each part took.
spark-bar is SPARK_SHELL_BAR, else component/target's release build. Needs sway, swaymsg, foot, grim, wtype,
jq and python3; fc-list where there is one."""
import atexit
import collections
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import os
import select
from pathlib import Path
import re
import resource
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
from desk import Pointer, fenced  # noqa: E402  the repo's virtual pointer: motion, button, axis, frame; the fence

W, H = 1920, 1080
OUT = "HEADLESS-1"


def catalog():
    """The run's language as the shell picks it from the locale the proof passes on (src/lang.sh lang_from: LC_ALL,
    LC_MESSAGES, then LANG; the region's own catalog first), and its words from lang/CODE.po: message -> its
    translation, a plural message -> its forms. English, or a language with no catalog, is an empty one."""
    locale = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    for part in locale.split(":"):
        code = part.split(".")[0].split("@")[0]
        for name in (code, code.split("_")[0]):
            po = REPO / "lang" / (name + ".po")
            if name and name not in ("C", "POSIX", "en") and po.is_file():
                text_po = po.read_text(encoding="utf-8")
                words, key, plural = {}, None, None
                # tl asks for plain messages. A later context (network's "saved") must not replace one.
                context = False
                for line in text_po.splitlines():
                    if line.startswith("msgctxt "):
                        context = True
                    if not line:
                        context = False
                    if context:
                        continue
                    m = re.match(r'(msgid|msgid_plural|msgstr(?:\[(\d)\])?) "(.*)"$', line)
                    if not m:
                        continue
                    text = re.sub(r'\\(.)', lambda e: {"n": "\n", "t": "\t"}.get(e.group(1), e.group(1)), m.group(3))
                    if m.group(1) == "msgid":
                        key, plural = text, None
                    elif m.group(1) == "msgid_plural":
                        plural = []
                    elif plural is not None:
                        plural.append(text)
                        if text:
                            words[key] = plural
                    elif key and text:
                        words[key] = text
                return name, words, "plural=(n > 1)" in text_po   # the header's rule: pt_BR counts 0 as one
    return "en", {}, False


LANG_CODE, WORDS, ZERO_IS_ONE = catalog()


def tl(message, *args):
    """A message as the shell says it in the run's language (src/lang.sh tl): with ARGS, the message is a printf
    format of %s and %%."""
    said = WORDS.get(message, message)
    said = said if isinstance(said, str) else message
    return said % args if args else said


def tln(n, one, many, *args):
    """A counted message as the shell says it (src/lang.sh tln): N its first %s, the form as the language counts N."""
    forms = WORDS.get(one)
    if isinstance(forms, list) and len(forms) == 2:
        said = forms[int(n > 1 if ZERO_IS_ONE else n != 1)]
    else:
        said = one if n == 1 else many
    return said % ((str(n),) + args)
BAR, TEXT, MARK, CELL = 36, 16, 44, 10       # the spec's sizes at 12 points: the bar, its text, the menu's width, a cell
OVERFLOW = "keyboard wifi microphone volume battery"   # the config's order here, not the default one; wired and bluetooth are not named
MODULES = "pad reminder media wired bluetooth wifi brightness microphone volume cpu memory temperature disk keyboard osk battery timer time notifications".split()   # the shipped order, a group's modules together (src/arrange.sh)
GROUPS = dict(pad="now", reminder="now", media="now", wired="network", bluetooth="network", wifi="network", brightness="screen", microphone="sound", volume="sound",
              cpu="vitals", memory="vitals", temperature="vitals", disk="vitals", keyboard="time", battery="time", timer="time", time="time", notifications="time")
LOOK = ("fg", "accent", "muted", "ground", "lit", "attention", "alert", "alpha", "full", "light", "motion", "ink")   # the look's slots, as BAR_FG and the rest
SLOTS = ("BAR_FG", "BAR_ACCENT", "BAR_MUTED", "BAR_GROUND", "BAR_LIT", "BAR_ATTENTION", "BAR_ALERT", "BAR_ALPHA", "BAR_GAUGE_FULL", "BAR_GAUGE_LIGHT", "BAR_MOTION", "BAR_INK")
RESTS = "idle"                               # the rest name spark-shell hands the bar (BAR_REST): the idle screen's workspaces
FACT = {"name", "group", "sign", "icon", "text", "cells", "bold", "state", "set", "pinned", "gauge", "label", "toggle"}   # a module's fields; level where it has one
ICONS = set(re.findall(r'^    "([a-z-]+)",$', (REPO / "component" / "bar" / "src" / "icons.rs").read_text(), re.M))   # the drawings the bar has, by name
KINDS = ("menu", "workspace", "level", "open", "toggle")
STATES = ("ok", "muted", "off", "missing", "wrong", "asks", "records")
FLAGS = {"focused", "hover", "selected", "visible", "urgent", "empty"}
FAMILIES = (("stone", "\u25b0", "\u25b1"), ("star", "\u2501", "\u2500"), ("banner", "\u25ae", "\u25af"))   # each family's gauge pair, full and light
REST = (["menu"] + ["workspace:%d" % n for n in range(1, 11)]
        + ["wired.name", "bluetooth.name", "wifi.name", "microphone.name", "volume.name", "volume.gauge", "volume.pct", "keyboard.name", "keyboard.text", "battery.name", "battery.text", "time.text", "notifications.name"])
# the proof's own palettes, a dark ground and a light one: BG, FG, ACCENT, MUTED and the sixteen slots. The tones the
# bar draws in (the text, the muted, the accent, slot 1 the red, slot 3 the attention) are hues apart on each
PALETTES = {
    "dark": ("1f2430", "e6e9ef", "5fb3ff", "5a9a8a",
             "171b24 ff6b6b 7ee081 ffcc66 5fb3ff c79bff 5fd7d7 c8ccd4 6b7480 ff8a8a 9bea9d ffd98a 8cc8ff d8b8ff 8ae6e6 ffffff"),
    "light": ("f4f1ea", "2b2f38", "1a5fb4", "8f74a6",
              "2b2f38 b3261e 2f6f2f 7a4f00 1a5fb4 7b3fa0 0e6b6b d9d5cc 5c6370 c0392b 3c8a3c 8f6200 2f76d0 8d50b5 168080 f4f1ea"),
}
# the light one with an accent its ground does not read on, 2 to 1: what is written on that accent is another ink
PALETTES["pale"] = PALETTES["light"][:2] + ("5fb3ff",) + PALETTES["light"][3:]
MACHINE = (("class/net/eth0/carrier", "1\n"), ("class/net/wlan0/operstate", "up\n"), ("class/power_supply/BAT0/capacity", "64\n"))   # what a check changes, as it is at rest
WPCTL = r"""#!/bin/sh
# the proof's sound tool: wpctl's answers from files, every change written to one
d=${PROOF_SND:?}
i=0; while [ -e "$d/slow" ] && [ "$i" -lt 1800 ]; do sleep 0.05; i=$((i + 1)); done   # slow: no answer until the proof lets go
[ ! -e "$d/down" ] || { echo 'Could not connect to PipeWire' >&2; exit 1; }
side() { case $1 in *SINK*|50|*" 50 "*) echo out ;; *) echo mic ;; esac; }
case ${1:-} in
    status) printf 'Audio\n |- Sinks:\n |  *   50. Proof Speakers [vol: 0.40]\n |\n |- Sources:\n |  *   52. Proof Microphone [vol: 0.50]\n |\n' ;;
    inspect) printf ' object.serial = "%s"\n' "$2" ;;
    get-volume) k=$(side "$2"); l=$(cat "$d/$k.level" 2>/dev/null || echo 40); m=''; [ ! -e "$d/$k.muted" ] || m=' [MUTED]'
        printf 'Volume: %d.%02d%s\n' "$((l / 100))" "$((l % 100))" "$m" ;;
    set-mute|set-volume) : > "$d/busy.$$"; trap 'rm -f "$d/busy.$$"' EXIT   # busy: a change on its way, until it is made
        echo "$*" >> "$d/log"
        [ ! -e "$d/fail" ] || exit 1
        k=$(side "$*")
        if [ "$1" = set-mute ]; then
            case $3 in 1) : > "$d/$k.muted" ;; 0) rm -f "$d/$k.muted" ;; toggle) if [ -e "$d/$k.muted" ]; then rm -f "$d/$k.muted"; else : > "$d/$k.muted"; fi ;; esac
        else
            l=$(cat "$d/$k.level" 2>/dev/null || echo 40); for v in "$@"; do :; done
            case $v in *%+) l=$((l + ${v%\%+})) ;; *%-) l=$((l - ${v%\%-})) ;; *%) l=${v%\%} ;; esac
            [ "$l" -le 100 ] || l=100; [ "$l" -ge 0 ] || l=0
            echo "$l" > "$d/$k.level.new" && mv "$d/$k.level.new" "$d/$k.level"
        fi ;;
    *) echo "$*" >> "$d/log" ;;
esac
"""
# what records, as pw-dump says it; bluetooth's switch. The notifications nobody looked at are a file, the server's own
# state file in the proof's runtime folder (notes), and do not disturb is the config's word
PWDUMP = "#!/bin/sh\ncat \"${PROOF_SND:?}/pw-dump\" 2>/dev/null || echo '[]'\n"
RECORDING = '[{"info":{"props":{"media.class":"Stream/Input/Audio"},"state":"running"}}]\n'
BLUETOOTHCTL = """#!/bin/sh
d=${PROOF_SND:?}
case "$*" in
    show) if [ -e "$d/bt-off" ]; then echo 'Powered: no'; else echo 'Powered: yes'; fi ;;
    'devices Connected') [ -e "$d/bt-alone" ] || echo 'Device AA:BB:CC:DD:EE:FF Proof Buds' ;;
esac
"""
FOOT = """#!/bin/sh
# the proof's opener: the dialog's terminal is recorded and never opened; any other foot is the real one
case " $* " in *" --app-id spark-dialog "*) printf '%%s\\n' "$*" >> "${PROOF_OPENED:?}"; exit 0 ;; esac
exec %s "$@"
"""
SWAYMSG = """#!/bin/sh
# sway's own tool, but for a layout asked for, which is recorded and not passed on: the proof's lasting keyboard has no
# keymap yet, and a sway asked to switch such a keyboard's layout ends on an assertion of its own (seen on 1.12)
case "$*" in *"spark-shell bar start") [ -z "${PROOF_REFUSE_START:-}" ] || exit 1 ;; esac
case " $* " in *" xkb_switch_layout "*) printf '%%s\\n' "$*" >> "${PROOF_ASKED:?}"; exit 0 ;; esac
exec %s "$@"
"""
# ends the proof's sway, by its pid, should the proof itself be killed before it can
GUARD = """import os, signal, sys, time
proof, sway, born, mark = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4].encode()
while True:
    try:
        os.kill(proof, 0)
    except OSError:
        break
    time.sleep(1)
try:
    if open("/proc/%d/stat" % sway).read().rsplit(")", 1)[1].split()[19] == born:   # the same process, not its pid again
        os.kill(sway, signal.SIGTERM)
except (OSError, IndexError):
    pass
time.sleep(2)
for pid in [int(n) for n in os.listdir("/proc") if n.isdigit() and int(n) != os.getpid()]:   # what did not end with it: the keyboard
    try:
        if mark in open("/proc/%d/environ" % pid, "rb").read().split(b"\\0"):
            os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
"""
# an Xcursor file of one transparent pixel: the proof's pointer has no image, so no capture has one in it
NO_IMAGE = (b"Xcur" + struct.pack("<3I", 16, 0x10000, 1) + struct.pack("<3I", 0xfffd0002, 24, 28)
            + struct.pack("<9I", 36, 0xfffd0002, 24, 1, 1, 1, 0, 0, 0) + struct.pack("<I", 0))
failed = 0
gate = "lifecycle"
tally = collections.OrderedDict()
on_failure = []


# SPARK_SHELL_TOUCH=uinput: sway takes a uinput touchscreen through its libinput backend, on a seat seatd gives
# (LIBSEAT_BACKEND=seatd), and the bar's touch steps run (#a4-touch)
TOUCH = os.environ.get("SPARK_SHELL_TOUCH") == "uinput"

def ok(cond, what, detail=""):
    global failed
    counts = tally.setdefault(gate, [0, 0])
    counts[0 if cond else 1] += 1
    line = "  %s %s: %s%s" % ("ok  " if cond else "FAIL", gate, what, "" if cond else "   " + str(detail))
    print(line.encode("ascii", "backslashreplace").decode(), flush=True)   # a sign in a detail is no ASCII
    if not cond:
        failed += 1
        for hook in on_failure:
            hook()
    return bool(cond)


def note(words):
    print(("  note %s: %s" % (gate, words)).encode("ascii", "backslashreplace").decode(), flush=True)


def enter(name, words):
    global gate
    gate = name
    print("%s -- %s" % (name, words), flush=True)


def wait_for(read, description, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        value = read()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out: " + description)


def settle(read, seconds=8):
    """What `read` says once it says yes, or at the end of the wait: for a check that reports what it saw."""
    end = time.time() + seconds
    value = read()
    while not value and time.time() < end:
        time.sleep(0.05)
        value = read()
    return value


def seen(read, seconds=5):
    """A reading of the screen that holds: read() gives (whether it holds, what it saw), and is asked again
    while it does not, for the bar's frame follows the state file's word by a moment."""
    end = time.time() + seconds
    while True:
        good, saw = read()
        if good or time.time() >= end:
            return bool(good), saw
        time.sleep(0.05)


def ppm(data):
    """A binary PPM (P6) as (width, height, bytes): grim writes one with -t ppm."""
    parts, i = [], 0
    while len(parts) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            while data[i:i + 1] != b"\n":
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        parts.append(data[i:j])
        i = j
    return int(parts[1]), int(parts[2]), data[i + 1:]


def far(a, b):
    return max(abs(p - q) for p, q in zip(a, b))


def near(a, b, tolerance=3):
    return far(a, b) <= tolerance


def rgb(hexa):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def contrast(a, b):
    """WCAG's contrast of two colors, 1 to 21."""
    def luminance(color):
        linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (c / 255.0 for c in color)]
        return sum(p * q for p, q in zip(linear, (.2126, .7152, .0722)))
    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)


def dark(color):
    """Whether a ground is dark, as spark-shell and the bar say it (theme_is_dark)."""
    return (color[0] * 299 + color[1] * 587 + color[2] * 114) // 1000 < 128


def along(c, base, color, slack=4):
    """How far a pixel stands from a base color toward another, 0 to 1, when it lies between the two, as a glyph
    drawn gray in that color over that base does: one measure for the three channels, no colored edge of a
    subpixel face, no other color. None when it lies elsewhere."""
    span = [color[i] - base[i] for i in range(3)]
    wide = max(range(3), key=lambda i: abs(span[i]))
    if abs(span[wide]) < 24:
        return None
    t = (c[wide] - base[wide]) / float(span[wide])
    if -0.04 <= t <= 1.04 and all(abs(base[i] + t * span[i] - c[i]) <= slack for i in range(3)):
        return t
    return None


class Img:
    """A piece of the screen."""

    def __init__(self, w, h, data):
        self.w, self.h, self.data = w, h, data

    def px(self, x, y):
        o = (y * self.w + x) * 3
        return tuple(self.data[o:o + 3])

    def pixels(self):
        d = self.data
        return zip(d[0::3], d[1::3], d[2::3])

    def colors(self):
        return set(self.pixels())

    def part(self, x, y, w, h):
        """A piece of its own: w by h from x, y."""
        return Img(w, h, b"".join(self.data[((y + r) * self.w + x) * 3:((y + r) * self.w + x + w) * 3] for r in range(h)))

    def ink(self, base, least=48):
        """The pixels that far or farther from a base color, as (x, y): what is drawn there."""
        strong = {c for c in self.colors() if far(c, base) >= least}
        return {(i % self.w, i // self.w) for i, c in enumerate(self.pixels()) if c in strong} if strong else set()

    def reach(self, base, color):
        """Against a color it should be drawn in over a base: (whether every pixel lies between the two, how far
        the strongest goes, 1 the color itself)."""
        most = 0.0
        for c in self.colors():
            t = along(c, base, color)
            if t is None:
                return False, most
            most = max(most, t)
        return True, most

    def tone(self, base, tones, least=0.35):
        """The tones it can be drawn in over a base, by name: each one whose color every pixel lies toward, the
        strongest a good part of the way. One name for a piece in one tone; none for an empty or a mixed one."""
        found = []
        for name, color in tones.items():
            lies, most = self.reach(base, color)
            if lies and most >= least:
                found.append(name)
        return sorted(found)

    def cover(self, base, color):
        """How much of the color each pixel has over the base, 0 to 1: a glyph's shape, whatever it is drawn in."""
        return [along(c, base, color) or 0.0 for c in self.pixels()]

    def run(self, x, y, color):
        """The run of a color along row y through x: (its first column, its width)."""
        if not near(self.px(x, y), color):
            return x, 0
        x0, x1 = x, x + 1
        while x0 > 0 and near(self.px(x0 - 1, y), color):
            x0 -= 1
        while x1 < self.w and near(self.px(x1, y), color):
            x1 += 1
        return x0, x1 - x0

    def fall(self, x, y, color):
        """The run of a color down column x through y: (its first row, its height)."""
        if not near(self.px(x, y), color):
            return y, 0
        y0, y1 = y, y + 1
        while y0 > 0 and near(self.px(x, y0 - 1), color):
            y0 -= 1
        while y1 < self.h and near(self.px(x, y1), color):
            y1 += 1
        return y0, y1 - y0

    def box(self, x, y, color):
        """A box filled with a color, measured from a point on its first row: its run along that row, and down its
        first column the first row and the last one in the color, whatever is drawn on it between. -> (x, y, w, h)"""
        x0, w = self.run(x, y, color)
        rows = [r for r in range(self.h) if near(self.px(x0, r), color)] if w else []
        return (x0, rows[0], w, rows[-1] - rows[0] + 1) if rows else (x0, y, w, 0)

    def runs(self, y, ground):
        """What stands on row y: (first column, width, color) for each run of one color that is not the ground."""
        out, x = [], 0
        while x < self.w:
            c = self.px(x, y)
            if near(c, ground):
                x += 1
                continue
            x0 = x
            while x < self.w and near(self.px(x, y), c):
                x += 1
            out.append((x0, x - x0, c))
        return out


def alike(a, b, slack=0.08):
    """Whether two shapes (Img.cover) are the same glyph: every pixel as much covered."""
    return len(a) == len(b) and all(abs(p - q) <= slack for p, q in zip(a, b))


def census(img, ground, tones):
    """A piece of the screen by tone: for each tone the pixels that can be drawn in it alone, strong enough to
    tell (a faint edge lies toward every tone), and the pixels that lie toward none. -> ({tone: [(x, y)]}, [(x, y)])"""
    kinds = {}
    for c in img.colors():
        if far(c, ground) < 40:
            continue
        on = [name for name, color in tones.items() if along(c, ground, color) is not None]
        kinds[c] = on[0] if len(on) == 1 else "" if not on else None
    only, stray = collections.defaultdict(list), []
    if kinds:
        for i, c in enumerate(img.pixels()):
            k = kinds.get(c)
            if k:
                only[k].append((i % img.w, i // img.w))
            elif k == "":
                stray.append((i % img.w, i // img.w))
    return only, stray


def inside(points, rects):
    """The points that are in none of the rectangles (x, y, w, h)."""
    return [(x, y) for x, y in points if not any(r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3] for r in rects)]


def write_png(path, side, color):
    """A square RGB PNG whose pixel at (x, y) is color(x, y)."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = b"".join(b"\0" + b"".join(bytes(color(x, y)) for x in range(side)) for y in range(side))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def glyphs(text):
    """A text's glyphs, a cell each, as the bar counts them: a character with the marks that join it."""
    out = []
    for c in text:
        n = ord(c)
        if out and (0x300 <= n <= 0x36f or n == 0x200d or 0x20d0 <= n <= 0x20ff or 0xfe00 <= n <= 0xfe0f):
            out[-1] += c
        else:
            out.append(c)
    return out


def full_cells(level):
    """The cells a gauge of five draws full: level x 5 / 100 rounded, at least one above zero (the spec)."""
    return 0 if level <= 0 else max(1, (min(level, 100) * 5 + 50) // 100)


def level_at(into, width):
    """The level a click `into` pixels into a gauge of that width sets: the place clicked, rounded to 5 (the spec;
    src/bar.sh's bar_click and the bar agree on it)."""
    return max(0, min(100, (into * 100 // width + 2) // 5 * 5))


def plan(line, levels, width, run_end, overflow, cell):
    """The status as the spec lays it on a bar of that width, from the facts of a line and the levels drawn: from
    the right edge leftward with one cell of room, one cell between a module's parts, two between the modules of
    a group, three between groups, each group's grip in the middle of the three cells before it; a sign a cell a
    glyph, or two where it is an icon the bar draws; a pinned level's number in two cells and its unit's, the digits
    from the left (100 takes the unit's cell), and before it a gauge of five where the fact says gauge; with no device
    the gauge's and the number's cells kept empty; a text as wide as it is drawn in the cells kept
    for it. Short of width, with three cells kept after the workspaces: every gauge goes, then every number, then
    whole modules, the ones the overflow order does not name first, from the left, then in its order; of the time's
    group only the ones it names, and never the clock or the notifications; three dots stand for them at the left
    end. -> (the targets as (id, x, w), what was left out in the order it went, each grip's line x)"""
    pieces = []

    def size(p):
        parts = [p["sign"], 5 if p["gauge"] else 0, 2 + p["unit"] if p["number"] else 0, p["m"].get("cells", 0)]
        return sum(parts) + max(sum(1 for n in parts if n > 0) - 1, 0)

    def gap(a, b):
        return 2 if a["m"]["group"] == b["m"]["group"] else 3

    def cells():
        n = sum(size(p) for p in pieces) + sum(gap(a, b) for a, b in zip(pieces, pieces[1:]))
        return n + ((1 + (3 if pieces else 0)) if more else 0)

    def fits():
        return cells() == 0 or run_end + (3 + cells()) * cell <= width - cell
    for m in line:
        if m.get("name") in ("look", "menu"):
            continue
        level = levels.get(m["name"], m.get("level"))
        p = {"m": m, "sign": 2 if m.get("icon") in ICONS else len(glyphs(m.get("sign", ""))), "level": level or 0,
             "unit": len(glyphs(m.get("unit") or "%"))}
        p["number"] = bool(m.get("pinned")) and level is not None
        p["gauge"] = p["number"] and bool(m.get("gauge", m.get("pinned")))
        if size(p) > 0:
            pieces.append(p)
    gone, more = [], False
    for part in ("gauge", "number"):
        if not fits():
            for p in pieces:
                if p[part]:
                    p[part] = False
                    gone.append(p["m"]["name"] + (".pct" if part == "number" else ".gauge"))
    may = [p["m"]["name"] for p in pieces if p["m"]["name"] not in ("time", "notifications") and (p["m"]["group"] != "time" or p["m"]["name"] in overflow)]
    for name in [n for n in may if n not in overflow] + sorted((n for n in may if n in overflow), key=overflow.index):
        if fits():
            break
        pieces = [p for p in pieces if p["m"]["name"] != name]
        gone.append(name)
        more = True
    if not fits():
        pieces, more = [], False
    x, out, grips, before = width - cell - cells() * cell, [], [], None
    wide = max((cell + 5) // 10, 1)
    for p in pieces:
        m = p["m"]
        if before:
            x += gap(before, p) * cell
        if more and m["group"] == "time":
            out.append(("more", x, cell))
            x += 4 * cell
            more = False
        if before is None or before["m"]["group"] != m["group"]:
            grips.append(x - 3 * cell + (3 * cell - wide + 1) // 2)
        before, end, state = p, x + size(p) * cell, m.get("state", "ok")
        if p["sign"]:
            out.append((m["name"] + ".name", x, p["sign"] * cell))
            x += (p["sign"] + 1) * cell
        if p["gauge"]:
            if state != "missing":
                out.append((m["name"] + ".gauge", x, 5 * cell))
            x += 6 * cell
        if p["number"]:
            room = 2 + p["unit"]
            if state not in ("muted", "missing"):
                digits = len(str(max(0, min(p["level"], 999))))
                out.append((m["name"] + ".pct", x, (digits + (p["unit"] if digits + p["unit"] <= room else 0)) * cell))
            x += (room + 1) * cell
        text = glyphs(m.get("text", ""))[:max(m.get("cells", 0), 0)]
        if text and m.get("text", "").strip():
            out.append((m["name"] + ".text", x, len(text) * cell))
        x = end
    return out, gone, grips


class Target:
    def __init__(self, f):
        self.id, self.kind, self.state, self.name = f[2], f[7], f[8], f[10]
        self.x, self.y, self.w, self.h = (int(n) for n in f[3:7])
        self.flags = set() if f[9] == "-" else set(f[9].split(","))

    @property
    def rect(self):
        return self.x, self.y, self.w, self.h

    @property
    def mid(self):
        return self.x + self.w // 2

    @property
    def module(self):
        return self.id.split(".")[0]


class Strip:
    """One output's bar in the state file."""

    def __init__(self, f):
        self.name, self.width, self.height, self.edge, self.scale = f[1], int(f[2]), int(f[3]), f[4], int(f[5])
        self.targets, self.dropped, self.apps = [], [], None   # apps: the room kept for the pad's windows, (its left, its width)


class State:
    """The bar's state file, read: the status, the binding mode, the levels as they are drawn, then each output's
    bar, the room it keeps for the pad's windows, its targets and what it left out."""

    def __init__(self, text):
        self.text, self.status, self.mode, self.levels, self.outputs, self.odd = text, "", "", collections.OrderedDict(), collections.OrderedDict(), []
        self.keyboard = None   # held, on a bar surface, keymaps, keys: the bar's keyboard line (#a4-touch)
        self.resting = []   # the outputs at rest: no bar on them
        for line in text.splitlines():
            f = line.split("\t")
            try:
                if f == ["bar", "1"]:
                    continue
                if f[0] == "status" and len(f) == 2:
                    self.status = f[1]
                elif f[0] == "mode" and len(f) == 2:
                    self.mode = f[1]
                elif f[0] == "level" and len(f) == 3:
                    self.levels[f[1]] = int(f[2])
                elif f[0] == "keyboard" and len(f) == 8:
                    # held, on a bar surface, keymaps, keys, the last key's keysym, the keys on when it came, and the
                    # last keys' wait for sway's keyboard, in ms
                    self.keyboard = tuple(int(n, 0) for n in f[1:])
                elif f[0] == "rest" and len(f) == 2:
                    self.resting.append(f[1])
                elif f[0] == "output" and len(f) == 6:
                    self.outputs[f[1]] = Strip(f)
                elif f[0] == "apps" and len(f) == 4:
                    self.outputs[f[1]].apps = (int(f[2]), int(f[3]))
                elif f[0] == "target" and len(f) == 11:
                    self.outputs[f[1]].targets.append(Target(f))
                elif f[0] == "dropped" and len(f) == 3:
                    self.outputs[f[1]].dropped.append(f[2])
                else:
                    self.odd.append(line)
            except (KeyError, ValueError):
                self.odd.append(line)

    def bar(self, output=OUT):
        return self.outputs.get(output)

    def apps(self, output=OUT):
        """The room an output's bar keeps for the pad's windows: (its left, its width), or None."""
        strip = self.outputs.get(output)
        return strip.apps if strip else None

    def targets(self, output=OUT):
        strip = self.outputs.get(output)
        return strip.targets if strip else []

    def find(self, ident, output=OUT):
        return next((t for t in self.targets(output) if t.id == ident), None)

    def named(self, ident, output=OUT):
        t = self.find(ident, output)
        return t.name if t else None

    def ids(self, output=OUT):
        return [t.id for t in self.targets(output)]

    def spaces(self, output=OUT):
        return [t for t in self.targets(output) if t.kind == "workspace"]

    def parts(self, output=OUT):
        """The status's targets: all but the menu and the workspaces."""
        return [t for t in self.targets(output) if t.kind not in ("menu", "workspace")]

    def plate(self, output=OUT):
        return next((t for t in self.targets(output) if "visible" in t.flags), None)

    def rects(self, output=OUT):
        return collections.OrderedDict((t.id, t.rect) for t in self.targets(output))

    def focused(self, output=OUT):
        return next((t.id for t in self.targets(output) if "focused" in t.flags), None)

    def hovered(self, output=OUT):
        return next((t.id for t in self.targets(output) if "hover" in t.flags), None)

    def brief(self):
        bars = ["%s %dx%d %s: %s%s" % (b.name, b.width, b.height, b.edge,
                                         " ".join(t.id + ("[%s %s]" % (t.state, ",".join(sorted(t.flags))) if t.flags - {"empty"} or t.state != "ok" else "") for t in b.targets),
                                         (" left out: " + " ".join(b.dropped)) if b.dropped else "") for b in self.outputs.values()]
        return "status %s%s%s, levels %s; %s" % (self.status, (", mode " + self.mode) if self.mode else "", (", at rest " + " ".join(self.resting)) if self.resting else "",
                                                 " ".join("%s %d" % kv for kv in self.levels.items()), "; ".join(bars))


def moved(a, b):
    """Where two sets of rectangles differ, for a check's words."""
    return {k: (a.get(k), b.get(k)) for k in list(a) + [k for k in b if k not in a] if a.get(k) != b.get(k)}


def stays(base, now, but=()):
    """What moved of the targets that two states both have: nothing, when no cell moves with a value or a state.
    A number is as wide as its digits and a text as wide as it says, both from the left, so their left edges stay."""
    out = {}
    for k, r in now.items():
        if k in base and k not in but:
            was = base[k]
            same = (was[0], was[1], was[3]) == (r[0], r[1], r[3]) if k.endswith((".pct", ".text")) else was == r
            if not same:
                out[k] = (was, r)
    return out


def proc(pid, name):
    return Path("/proc/%d/%s" % (pid, name)).read_bytes()


def cmdline(pid):
    try:
        return [w.decode("utf-8", "replace") for w in proc(pid, "cmdline").split(b"\0")[:-1]]
    except OSError:
        return []


def environ_of(pid):
    try:
        return dict(e.decode("utf-8", "replace").split("=", 1) for e in proc(pid, "environ").split(b"\0") if b"=" in e)
    except OSError:
        return {}


def stat_of(pid, fields=(0, 1)):
    """A process's state letter and its parent's pid, or other fields of its stat after its name: 2 its process
    group, 19 its start time; None each when it is gone."""
    try:
        after = proc(pid, "stat").decode("utf-8", "replace").rsplit(")", 1)[1].split()
        return tuple(after[i] if i in (0, 19) else int(after[i]) for i in fields)
    except (OSError, IndexError, ValueError):
        return (None,) * len(fields)


def alive(pid):
    return bool(pid) and stat_of(pid)[0] not in (None, "Z")


def group_of(pid):
    return stat_of(pid, (2,))[0]


def members(group):
    """The processes of a process group that still run."""
    return [int(e.name) for e in Path("/proc").iterdir() if e.name.isdigit() and group_of(int(e.name)) == group and alive(int(e.name))]


def bar_binary():
    named = os.environ.get("SPARK_SHELL_BAR")
    if named:
        if not os.access(named, os.X_OK):
            raise SystemExit("SPARK_SHELL_BAR names no spark-bar build: " + named)
        return Path(named).resolve()
    for candidate in (REPO / "component/target/release/spark-bar", REPO / "component/target/x86_64-unknown-linux-gnu/release/spark-bar"):
        if candidate.is_file():
            return candidate
    raise SystemExit("no spark-bar: build component/bar/ (cargo build --release) or name it in SPARK_SHELL_BAR")


class KeyTaker:
    """A client of its own that takes sway's keyboard for good: one transparent pixel on the overlay layer that asks
    for the keyboard alone, above the bar's keyer. Nothing sent to sway does that: a focus or a workspace change
    under an exclusive layer leaves and enters again within a few ms (sway 1.12, measured). Speaks the Wayland wire
    protocol itself (registry, sync, wl_compositor, wl_shm, zwlr_layer_shell_v1), as the window proof's strip does."""

    def __init__(self, env):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect(str(Path(env["XDG_RUNTIME_DIR"]) / env["WAYLAND_DISPLAY"]))
        self.next, self.buf, self.globals, self.serial, self.layer = 2, b"", {}, None, None
        self.req(1, 1, struct.pack("I", self.new()))   # wl_display.get_registry: object 2
        self.sync()
        self.compositor, self.shm, self.shell = (self.bind(name, version) for name, version in
                                                 (("wl_compositor", 4), ("wl_shm", 1), ("zwlr_layer_shell_v1", 1)))
        fd = os.memfd_create("taker")
        os.ftruncate(fd, 4)
        pool = self.new()
        message = struct.pack("II", self.shm, (16 << 16) | 0) + struct.pack("Ii", pool, 4)   # wl_shm.create_pool, the fd beside
        self.sock.sendmsg([message], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", fd))])
        os.close(fd)
        self.buffer = self.new()
        self.req(pool, 0, struct.pack("IiiiiI", self.buffer, 0, 1, 1, 4, 0))   # create_buffer: 1x1, argb8888
        self.sync()

    def new(self):
        self.next += 1
        return self.next - 1

    def req(self, obj, op, args=b""):
        self.sock.sendall(struct.pack("II", obj, ((8 + len(args)) << 16) | op) + args)

    def bind(self, name, version):
        nid = self.new()
        text = name.encode() + b"\0"
        self.req(2, 0, struct.pack("II", self.globals[name], len(text)) + text + b"\0" * (-len(text) % 4) + struct.pack("II", version, nid))
        return nid

    def sync(self):
        done = self.new()
        self.req(1, 0, struct.pack("I", done))
        while True:
            while len(self.buf) < 8 or len(self.buf) < struct.unpack("II", self.buf[:8])[1] >> 16:
                part = self.sock.recv(65536)
                if not part:
                    raise RuntimeError("the compositor closed the taker's connection")
                self.buf += part
            obj, head = struct.unpack("II", self.buf[:8])
            size, op = head >> 16, head & 0xffff
            data, self.buf = self.buf[8:size], self.buf[size:]
            if obj == 1 and op == 0:
                raise RuntimeError("Wayland error: %r" % data)
            if obj == 2 and op == 0:   # wl_registry.global
                n = struct.unpack("I", data[4:8])[0]
                self.globals[data[8:8 + n - 1].decode()] = struct.unpack("I", data[:4])[0]
            if obj == self.layer and op == 0:   # zwlr_layer_surface_v1.configure
                self.serial = struct.unpack("I", data[:4])[0]
            if obj == done:
                return

    def take(self):
        self.surface = self.new()
        self.req(self.compositor, 0, struct.pack("I", self.surface))   # create_surface
        self.layer = self.new()
        self.req(self.shell, 0, struct.pack("IIII", self.layer, self.surface, 0, 3) + struct.pack("I", 6) + b"taker\0\0\0")   # the overlay, sway's output
        self.req(self.layer, 1, struct.pack("I", 1 | 4))   # anchor: top, left
        self.req(self.layer, 0, struct.pack("II", 1, 1))
        self.req(self.layer, 4, struct.pack("I", 1))   # the keyboard, this surface alone
        self.req(self.surface, 6)   # commit: sway configures it
        self.sync()
        self.req(self.layer, 6, struct.pack("I", self.serial))   # ack_configure
        self.req(self.surface, 1, struct.pack("Iii", self.buffer, 0, 0))   # attach the pixel
        self.req(self.surface, 6)   # mapped: the keyboard is its
        self.sync()

    def let_go(self):
        self.req(self.layer, 7)   # destroy
        self.req(self.surface, 0)
        self.sync()
        self.sock.close()


class Desk:
    """The proof's desktop: its folders, its stand-ins, its sway, and what it reads and sends there."""

    def __init__(self, evidence, binary):
        self.evidence, self.binary = evidence, binary
        self.work = Path(tempfile.mkdtemp(prefix="work.", dir=str(evidence)))
        self.home, self.run, self.snd = self.work / "home", self.work / "run", self.work / "snd"
        if len(str(self.run)) > 70:   # a socket's path holds 107 bytes: sway's and the display's are under it
            shutil.rmtree(str(self.work), ignore_errors=True)
            raise SystemExit("%s is too long a path for the sockets of a sway under it: name a shorter directory" % evidence)
        self.settings, self.theme = self.home / ".config/spark-shell/config", self.home / ".config/spark/theme.env"
        self.state_file, self.lock, self.log_file = (self.run / ("spark-shell-bar." + kind) for kind in ("state", "pid", "log"))
        self.loop_file = self.home / ".local/state/spark-shell/bar.pid"
        self.opened_file, self.asked_file = self.work / "opened", self.work / "asked"
        self.shell_path = str(REPO / "spark-shell")
        self.children, self.pointer, self.guard, self.stopped, self.left, self.reaps = [], None, None, False, None, False
        self.finger = None
        self.seen, self.signs, self.shots, self.kept, self.space, self.windows = set(), set("\u2026\u26a0"), 0, 0, (W, H), []
        self.kb_seen, self.left_key = [], None   # the bar's keyboard line each time it changed, as read; a key typed with no keyboard on the bar
        self.cell, self.high = CELL, BAR
        # the pad's build, where SPARK_SHELL_WINPAD names one: the session is handed it, as a machine that has the pad
        named = os.environ.get("SPARK_SHELL_WINPAD", "")
        self.pad, self.padded, self.held = (Path(named).resolve() if named and Path(named).is_file() else None), False, False
        self.stage()

    def stage(self):
        fake, sys_, proc_ = self.work / "bin", self.work / "sys", self.work / "proc"
        for folder in (self.settings.parent, self.theme.parent, self.work / "tmp", fake, self.snd, self.work / "pts", self.work / "dev", self.work / "root",
                       sys_ / "class/net/eth0", sys_ / "class/net/wlan0/wireless", sys_ / "class/power_supply/BAT0", sys_ / "class/bluetooth/hci0", proc_ / "net"):
            folder.mkdir(parents=True)
        self.run.mkdir(mode=0o700)
        self.real_foot = shutil.which("foot")
        tools = {"wpctl": WPCTL, "foot": FOOT % self.real_foot, "swaymsg": SWAYMSG % shutil.which("swaymsg"), "pw-dump": PWDUMP,
                 "bluetoothctl": BLUETOOTHCTL, "ip": "#!/bin/sh\nexit 0\n"}
        # no other sound system, the kernel's own link quality, no light to set, and nothing of the machine's that a verb
        # could reach: its spark, its players; and no sound and no notification of the proof's reach the machine's
        tools.update((name, "#!/bin/sh\nexit 1\n") for name in ("pactl", "amixer", "iw", "spark", "brightnessctl", "ddcutil", "playerctl"))
        # the bus's word that bluetoothd runs, which spark-shell asks before it asks bluetoothctl; nothing else is answered
        tools["dbus-send"] = '#!/bin/sh\ncase "$*" in *NameHasOwner*org.bluez*) echo "   boolean true" ;; *) exit 1 ;; esac\n'
        tools.update((name, "#!/bin/sh\nexit 0\n") for name in ("notify-send", "pw-play", "aplay"))
        for name, text in tools.items():
            (fake / name).write_text(text)
            (fake / name).chmod(0o755)
        # the machine: a wire up, bluetooth on, wifi at 70, a battery at 64, so the line has modules enough to leave some out
        for name, text in (("class/net/eth0/device", ""), ("class/net/eth0/type", "1\n"), ("class/net/eth0/operstate", "up\n"),
                           ("class/net/wlan0/device", ""), ("class/net/wlan0/type", "1\n"),
                           ("class/power_supply/BAT0/type", "Battery\n"), ("class/power_supply/BAT0/status", "Discharging\n")) + MACHINE:
            (sys_ / name).write_text(text)
        (proc_ / "net/wireless").write_text("Inter-| sta-|   Quality        |\n face | tus | link level noise |\n"
                                            " wlan0: 0000   49.  -61.  -256        0      0      0      0      0        0\n")
        # the pointer: a theme of the proof's with no image (the pointer stays where it is put, and a target under it
        # is still lit), named in the config so a look applied by spark-shell keeps it
        cursors = self.home / ".local/share/icons/proof-blank/cursors"
        cursors.mkdir(parents=True)
        (cursors.parent / "index.theme").write_text("[Icon Theme]\nName=proof-blank\n")
        for name in ("default", "left_ptr", "text", "xterm", "pointer", "hand2", "grab", "grabbing", "move", "fleur", "all-scroll",
                     "n-resize", "s-resize", "e-resize", "w-resize", "ne-resize", "nw-resize", "se-resize", "sw-resize"):
            (cursors / name).write_bytes(NO_IMAGE)   # every shape the bar and the pad ask for: a hand on a target has no image either
        # 12 points is the spec's size; ALPHA 1 so the bar's ground is the palette's own color on the screen; two layouts,
        # so the keyboard's module is on the line
        face = self.face = os.environ.get("BAR_PROOF_FONT", "").strip()
        self.config_text = ("DESKTOP=sway\nALPHA=1\nBAR_TEXT=12\nBAR_WORKSPACES=10\nWALLPAPER=none\nPOINTER=proof-blank 24\nBAR_OVERFLOW=%s\nKEYBOARD=us de\n" % OVERFLOW
                            + ("FONT=%s:size=12\n" % face if face else ""))
        self.configure()
        # the home asks fontconfig for subpixel rendering, with Ubuntu's three settings (slight hinting, rgb, the default
        # lcd filter), as that system asks it for every home: the bar's text stays gray
        (self.home / ".config/fontconfig").mkdir()
        (self.home / ".config/fontconfig/fonts.conf").write_text(
            '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n <match target="font">\n'
            + "".join('  <edit name="%s" mode="assign"><%s>%s</%s></edit>\n' % (name, kind, value, kind) for name, kind, value in
                      (("antialias", "bool", "true"), ("hinting", "bool", "true"), ("hintstyle", "const", "hintslight"), ("rgba", "const", "rgb"), ("lcdfilter", "const", "lcddefault")))
            + ' </match>\n'
            # a face named for the proof: the curated faces are hidden from this home too, as on a machine that has none of them
            + (' <selectfont><rejectfont><glob>*onaspace*</glob></rejectfont></selectfont>\n' if face else "")
            + '</fontconfig>\n')
        self.palette("dark")
        self.sound(40, False, 50, False)
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "USER", "LOGNAME", "SHELL", "LANG", "TZ") or k.startswith("LC_")}
        env.update({"PATH": str(fake) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.home),
                    "XDG_CONFIG_HOME": str(self.home / ".config"), "XDG_STATE_HOME": str(self.home / ".local/state"),
                    "XDG_DATA_HOME": str(self.home / ".local/share"), "XDG_CACHE_HOME": str(self.home / ".cache"),
                    "XDG_RUNTIME_DIR": str(self.run), "TMPDIR": str(self.work / "tmp"),
                    "WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1",
                    "XCURSOR_PATH": str(self.home / ".local/share/icons"), "XCURSOR_THEME": "proof-blank", "XCURSOR_SIZE": "24",
                    "SPARK_SHELL_BAR": str(self.binary), "SPARK_SHELL_PTS_DIR": str(self.work / "pts"), "SPARK_SHELL_ROOT": str(self.work / "root"),
                    "SPARK_SHELL_SYS": str(sys_), "SPARK_SHELL_PROC": str(proc_), "SPARK_SHELL_DEV": str(self.work / "dev"),
                    "SPARK_SHELL_SEMANTIC_URL": "none", "SPARK_SHELL_DIALOG_URL": "none", "SPARK_SHELL_FONT_URL": "none", "SPARK_SHELL_NO_APPLY": "1",
                    "SPARK_SHELL_NO_CHIME": "1", "PROOF_SND": str(self.snd), "PROOF_OPENED": str(self.opened_file), "PROOF_ASKED": str(self.asked_file),
                    # a session bus named, so the notifications' module stands, and nothing on it: the list is the state file's
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + str(self.work / "no-bus")})
        if self.pad:
            env["SPARK_SHELL_WINPAD"] = str(self.pad)
        if TOUCH:
            env["SPARK_SHELL_FENCE"] = "prove"
        self.env = env
        # sway's lines for the bar, as the template has them: its start, its key, and the resize mode
        template = (REPO / "template/.config/sway/config").read_text().splitlines()
        self.own = [line[len("@BAR_OWN@"):].replace("@REPO@", str(REPO)) for line in template if line.startswith("@BAR_OWN@")]
        self.keys_line = [line.replace("@REPO@", str(REPO)) for line in template if line.startswith("bindsym") and line.endswith("spark-shell bar keys")]
        self.keys_key = (re.findall(r"^bindsym \$mod\+(\w+) exec ", " ".join(self.keys_line)) or [""])[0]
        at = template.index('mode "resize" {') if 'mode "resize" {' in template else None
        self.mode_lines = [] if at is None else template[at:template.index("}", at) + 1] + [line for line in template if line == 'bindsym $mod+r mode "resize"']
        # the key's binding stamps its start in a file before the shell runs, so keys_gap can time Super and the key
        # to the keyboard on the bar (#188); sway's exec already runs the line in sh -c
        self.keys_stamp = self.work / "keys.stamp"
        stamped = [line.replace(" exec ", " exec echo >%s && " % self.keys_stamp, 1) for line in self.keys_line]
        self.config = self.work / "sway.conf"
        self.config.write_text("set $mod Mod4\noutput %s mode %dx%d\nxwayland disable\ndefault_border pixel 2\nfocus_follows_mouse no\nmouse_warping none\n"
                               "seat * xcursor_theme proof-blank 24\n%s\n" % (OUT, W, H, "\n".join(stamped + self.mode_lines + self.own)))

    def put(self, path, text):
        """A file written whole beside itself and moved into place: a line of the status that reads it meanwhile
        reads the old one or the new one, never half of one."""
        new = path.with_name(path.name + ".new")
        new.write_text(text)
        os.replace(str(new), str(path))

    def configure(self, more=""):
        """The proof's config as it first was, and what a check adds to it."""
        self.put(self.settings, self.config_text + more)

    def palette(self, name):
        """One of the proof's palettes written as the theme in use, and the tones the bar draws in under it."""
        bg, fg, accent, muted, slots = PALETTES[name]
        self.pal = {"name": name, "BG": bg, "FG": fg, "ACCENT": accent, "MUTED": muted, "ANSI": slots.split()}
        self.put(self.theme, "".join("THEME_%s=#%s\n" % (k, self.pal[k]) for k in ("BG", "FG", "ACCENT", "MUTED"))
                 + "".join("THEME_ANSI_%d=#%s\n" % (i, c) for i, c in enumerate(self.pal["ANSI"])))
        self.ground = rgb(bg)
        self.tones = collections.OrderedDict((("text", rgb(fg)), ("dim", rgb(muted)), ("accent", rgb(accent)),
                                              ("alert", rgb(self.pal["ANSI"][1])), ("attention", rgb(self.pal["ANSI"][3]))))

    def start(self):
        # what the session orphans comes to the proof, which reaps it as an init does: a container's first process
        # reaps none, and a dead process nobody reaped still answers kill -0 (the status' watcher asks that)
        try:
            self.reaps = ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0   # PR_SET_CHILD_SUBREAPER
        except (OSError, AttributeError):
            self.reaps = False
        if TOUCH:
            # sway's libinput with no device at its start: the touchscreen is plugged in for the touch steps alone,
            # as a touchscreen there brings the on-screen keyboard's sign to the bar, which the other steps do not
            # expect (touch_on)
            self.env["WLR_BACKENDS"] = "headless,libinput"
            with self.config.open("a") as f:
                f.write("input type:touch map_to_output %s\n" % OUT)
        log = open(str(self.work / "sway.log"), "w")
        sway = subprocess.Popen(["sway", "-c", str(self.config)], env=self.env, cwd=str(self.work), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log)
        self.children.append(sway)
        self.guard = subprocess.Popen([sys.executable, "-I", "-c", GUARD, str(os.getpid()), str(sway.pid), str(stat_of(sway.pid, (19,))[0]),
                                       "XDG_RUNTIME_DIR=" + str(self.run)], env=self.env,
                                      start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        sock = wait_for(lambda: next(iter(self.run.glob("sway-ipc.*.sock")), None), "sway's socket")
        display = wait_for(lambda: next((p.name for p in self.run.glob("wayland-*") if not p.name.endswith(".lock")), None), "the display")
        self.env.update({"SWAYSOCK": str(sock), "WAYLAND_DISPLAY": display})
        self.pointer = Pointer(self.env)
        # a keyboard on the seat for the whole proof, as the pad's proof keeps one: a headless sway has none
        self.keyboard = self.lasting()

    def lasting(self, *types):
        """A keyboard on the seat until it is ended: a wtype that sleeps. With nothing to type after its sleep it has
        no keymap; with a key to type it has one, of one layout."""
        child = subprocess.Popen(["wtype", "-s", "600000", *types], env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.children.append(child)
        return child

    def keyboards(self):
        """The seat's keyboards as sway lists them: (identifier, how many layouts) each."""
        return [(i.get("identifier"), len(i.get("xkb_layout_names") or [])) for i in self.ask("get_inputs") if i.get("type") == "keyboard"]

    def reap(self):
        """The dead the session left to the proof, reaped; never a child the proof started itself."""
        own = {child.pid for child in self.children + ([self.guard] if self.guard else [])}
        for entry in Path("/proc").iterdir():
            if entry.name.isdigit() and int(entry.name) not in own and stat_of(int(entry.name)) == ("Z", os.getpid()):
                try:
                    os.waitpid(int(entry.name), os.WNOHANG)
                except OSError:
                    pass

    def ours(self):
        """The processes that carry this proof's runtime folder: its sway's, and what they started."""
        mark, found = ("XDG_RUNTIME_DIR=" + str(self.run)).encode(), []
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit() or int(entry.name) == os.getpid():
                continue
            try:
                if mark in (entry / "environ").read_bytes().split(b"\0") and stat_of(int(entry.name))[0] not in (None, "Z"):
                    found.append(int(entry.name))
            except OSError:
                continue
        return found

    def stop(self):
        """The end, on every way out: the proof's sway ended by its pid, what it started gone with it, the work removed."""
        if self.stopped:
            return
        self.stopped = True
        if self.pointer:
            self.pointer.close()
        if self.finger:
            self.finger.close()
        if self.guard:
            self.guard.terminate()
        for child in reversed(self.children):
            child.terminate()
        for child in self.children + ([self.guard] if self.guard else []):
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
        # None left takes two scans in a row: one scan of /proc is not atomic. On openSUSE, with no swaybar, the live
        # session ends 0.3 s after its start, while sway's exec still hands the bar's keeper on (apart); a scan missed
        # it, the wait ended at once, and the next scan caught the keeper as it ended by itself, three times (#363, #365)
        at = time.time()
        settle(lambda: self.reap() or not (self.ours() or self.ours()), 15)
        self.waited = round(time.time() - at, 2)
        self.left = [(pid, " ".join(cmdline(pid))[:120]) for pid in self.ours()]   # what did not end with the sway by itself
        if self.left:
            # The lifecycle assertion runs after stop. Preserve evidence now,
            # before killing survivors and removing their sockets and logs.
            try:
                processes = []
                mark = ("XDG_RUNTIME_DIR=" + str(self.run)).encode()

                def described(pid, depth):
                    # a leftover's own files, then each child's, two levels down: a keeper found waiting on a child
                    # the run's list did not hold said nothing of what it waited on (openSUSE, 2026-12-19, #363)
                    path = Path('/proc') / str(pid)
                    details = {'pid': pid, 'command': cmdline(pid)}
                    for name in ('stat', 'status', 'wchan', 'task/' + str(pid) + '/children'):
                        try:
                            details[name] = (path / name).read_text()
                        except OSError:
                            details[name] = 'unavailable'
                    try:
                        details['this run'] = mark in (path / 'environ').read_bytes().split(b"\0")
                    except OSError:
                        details['this run'] = 'unavailable'
                    if depth < 2:
                        kids = details['task/' + str(pid) + '/children'].split()
                        details['children'] = [described(int(k), depth + 1) for k in kids if k.isdigit()]
                    return details
                for pid, _ in self.left:
                    processes.append(described(pid, 0))
                socket = self.run / self.env.get('WAYLAND_DISPLAY', 'unavailable')
                try:
                    info = socket.stat()
                    socket_state = {'path': str(socket), 'device': info.st_dev, 'inode': info.st_ino, 'mode': info.st_mode}
                except OSError:
                    socket_state = {'path': str(socket), 'unavailable': True}
                # waited: 15 is a process that outlived the wait; less is a scan that found none, then one (#365)
                (self.evidence / 'failure-lifecycle.json').write_text(json.dumps({'waited': self.waited, 'processes': processes, 'socket': socket_state}, indent=2))
                self.keep_log()
                try:
                    shutil.copyfile(str(self.work / 'sway.log'), str(self.evidence / 'failure-sway.log'))
                except OSError:
                    pass
            except OSError:
                pass
        for sig in (signal.SIGTERM, signal.SIGKILL):
            pids = self.ours()
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except OSError:
                    pass
            if pids:
                settle(lambda: not self.ours(), 2)
        if failed:
            self.keep_log()
        for _ in range(3):
            shutil.rmtree(str(self.work), ignore_errors=True)
            if not self.work.exists():
                break
            time.sleep(0.5)

    def keep_log(self):
        try:
            shutil.copyfile(str(self.log_file), str(self.evidence / "failure-bar.log"))
        except OSError:
            pass

    def keep_failure(self):
        """A failed check leaves the state file, the bar's log, what the sound tool heard, the processes and the
        screen in the directory; the first few."""
        if self.stopped or self.kept >= 6:
            return
        self.kept += 1
        self.keep_log()
        for kept, name in ((self.state_file, "bar.state"), (self.snd / "log", "sound.log")):
            try:
                shutil.copyfile(str(kept), str(self.evidence / ("failure-%02d-%s" % (self.kept, name))))
            except OSError:
                pass
        try:   # a click that never lands: is the status loop there, is its reader, is one of its jobs still at work
            listed = subprocess.run(["ps", "-eo", "pid,ppid,pgid,stat,etimes,args"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
            (self.evidence / ("failure-%02d-processes.txt" % self.kept)).write_text(listed)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            subprocess.run(["grim", str(self.evidence / ("failure-%02d.png" % self.kept))], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass

    # --- what it reads
    def state(self):
        try:
            text = self.state_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        if not text:
            return None
        self.seen.add(text)
        s = State(text)
        # the keyboard's coming and going as this proof read it: when it held the keys, was on a bar surface, and its
        # counts, newest last (a read is every 20 ms in a wait, so a time here is when it was seen, not when it was)
        if s.keyboard and (not self.kb_seen or self.kb_seen[-1][1][:2] != s.keyboard[:2]):
            self.kb_seen = self.kb_seen[-11:] + [(time.time(), s.keyboard)]
        return s

    def until(self, test, what, seconds=20, said=None):
        """The state file once it says `test`; a timeout says what was waited for and what the file said."""
        end, s = time.time() + seconds, None
        while True:
            s = self.state()
            try:
                if s is not None and test(s):
                    return s
            except (AttributeError, TypeError, KeyError):   # a target the test names is not there yet
                pass
            if time.time() >= end:
                break
            time.sleep(0.02)
        # the last key typed while the bar had the keys, if it came and a wait after it is over: said in the failure
        # itself, so a wait a step catches on purpose (told's slices) says nothing (#a4-touch)
        last, keyed = getattr(self, "last_key", None), ""
        left = self.left_key
        if left and time.time() - left[1] < seconds + 30:
            # and whether the keyboard came back in this wait, and how soon: the bar keeps the keys on through a leave
            # (sway's configure leaves and enters at once), so a leave with no enter after it is the case to tell apart
            t0 = self.kb_seen[0][0] if self.kb_seen else time.time()
            keyed = ("; keys: %s was typed while the bar showed the keys and its keyboard was on no bar surface (said above), %.2f s"
                     " before this wait's end; the keyboard's line as read to the end, newest last (s, held, on the bar, keys) %s"
                     % (left[0], time.time() - left[1], [("%.2f" % (t - t0), k[0], k[1], k[3]) for t, k in self.kb_seen]))
        elif last and last[2] and time.time() - last[3] < seconds + 30:
            label, before, after, _ = last
            keyed = "; keys: %s counted, not acted on (keys %d to %d; keymaps %d to %d; on the bar %d; its keysym 0x%x, the keys on %d)" % (
                label, before[3], after[3], before[2], after[2], after[1], after[4], after[5])
        raise AssertionError("waited %ds for %s; the state file says: %s%s" % (said or seconds, what, s.brief() if s else "nothing, there is none", keyed))

    def bar_pid(self):
        try:
            pid = int(self.lock.read_text().split()[0])
        except (OSError, ValueError, IndexError):
            return None
        return pid if alive(pid) else None

    def loop_pid(self):
        """The status loop the bar runs: spark-shell bar status writes its pid here, for a redraw."""
        try:
            pid = int(self.loop_file.read_text().split()[0])
        except (OSError, ValueError, IndexError):
            return None
        return pid if alive(pid) else None

    def bar_env(self):
        pid = self.bar_pid()
        return environ_of(pid) if pid else {}

    def space_names(self, n):
        """A workspace's name as a bar says it: "workspace N" where the proof started the bar, the run's own word
        where spark-shell did and handed it over (BAR_WORKSPACE_WORD, #240)."""
        return ("workspace %s" % n, "%s %s" % (tl("workspace"), n))

    def pad_pid(self):
        """The pad that runs: spark-winpad holds its lock, its pid inside."""
        try:
            pid = int((self.run / "spark-shell-winpad.pid").read_text().split()[0])
        except (OSError, ValueError, IndexError):
            return None
        return pid if alive(pid) and cmdline(pid)[:1] == [str(self.pad)] else None

    def pad_says(self):
        """What the pad says of itself in its state file: (whether it is hidden, how many windows wait on it), or None."""
        said = dict(line.split(None, 1) for line in self.lines_of(self.run / "spark-shell-winpad.state") if " " in line)
        try:
            return said["hidden"] == "1", int(said["count"])
        except (KeyError, ValueError):
            return None

    def sway(self, *words):
        return subprocess.run(["swaymsg", *words], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=10).stdout

    def ask(self, kind):
        return json.loads(self.sway("-r", "-t", kind) or "null") or []

    def sway_focus(self):
        """What sway's tree says has the keys: a window's id, app and name, or none (a layer's surface is not in it)."""
        def walk(n):
            yield n
            for key in ("nodes", "floating_nodes"):
                for child in n.get(key, []):
                    yield from walk(child)
        tree = self.ask("get_tree")
        return next(((n.get("id"), n.get("type"), n.get("app_id"), (n.get("name") or "")[:40]) for n in (walk(tree) if tree else ()) if n.get("focused")), None)

    def focused_space(self):
        return next((w["num"] for w in self.ask("get_workspaces") if w.get("focused")), None)

    def node(self, pid):
        def walk(n):
            yield n
            for key in ("nodes", "floating_nodes"):
                for child in n.get(key, []):
                    yield from walk(child)
        return next((n for n in walk(self.ask("get_tree") or {}) if n.get("pid") == pid), None)

    def space_of(self, pid):
        """The name of the workspace a window is on, __i3_scratch for one that waits in the scratchpad; None for no window."""
        def has(n):
            return n.get("pid") == pid or any(has(child) for key in ("nodes", "floating_nodes") for child in n.get(key, []))
        spaces = [w for o in (self.ask("get_tree") or {}).get("nodes", []) for w in o.get("nodes", []) if w.get("type") == "workspace"]
        return next((w.get("name") for w in spaces if has(w)), None)

    def area(self, key=1):
        """The windows' area on a workspace, by its name or its number: its rectangle (x, y, w, h), or None."""
        return next(((w["rect"]["x"], w["rect"]["y"], w["rect"]["width"], w["rect"]["height"]) for w in self.ask("get_workspaces") if key in (w["name"], w["num"])), None)

    def shell(self, *words, **more):
        env = dict(self.env)
        env.update(more)
        done = subprocess.run(["sh", self.shell_path, *words], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=90)
        done.said = (done.stdout + done.stderr).strip()
        return done

    def line(self, **more):
        """The status line as spark's bar is handed it now: the objects of spark-shell bar status --once, the look
        first. The glyphs the bar draws from a font are kept, for the fonts to be asked for each: the look's pair, and a
        sign that has no icon."""
        try:
            line = json.loads(self.shell("bar", "status", "--once", SPARK_BAR="1", **more).stdout or "[]")
        except ValueError:
            return []
        for block in line:
            keys = ("full", "light") if block.get("icon") in ICONS else ("sign", "full", "light")
            self.signs |= {c for k in keys for c in block.get(k, "") if ord(c) > 126}
        return line

    def grab(self, x, y, w, h):
        # grim ended by a signal is the capture's fall, not the bar's (a container's small shared memory can run
        # out for a moment while a wallpaper is drawn): it is asked again, three times at most
        for left in (2, 1, 0):
            got = subprocess.run(["grim", "-t", "ppm", "-g", "%d,%d %dx%d" % (x, y, w, h), "-"], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
            if got.returncode == 0:
                return Img(*ppm(got.stdout))
            if got.returncode > 0 or not left:
                got.check_returncode()
            time.sleep(0.5)

    def strip(self, at=(0, 0), width=None):
        """A bar as the screen has it, whole: the one at the top of the screen at `at`."""
        return self.grab(at[0], at[1], width or self.space[0], self.high)

    def shot(self, name, output=OUT):
        self.shots += 1
        subprocess.run(["grim", "-o", output, str(self.evidence / ("%02d-%s.png" % (self.shots, name)))], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)

    def lines_of(self, path):
        try:
            return path.read_text().splitlines()
        except OSError:
            return []

    def opened(self):
        return self.lines_of(self.opened_file)

    def asked(self):
        return self.lines_of(self.asked_file)

    def log(self):
        return self.lines_of(self.snd / "log")

    def level(self, side):
        try:
            return int((self.snd / (side + ".level")).read_text())
        except (OSError, ValueError):
            return None

    def muted(self, side):
        return (self.snd / (side + ".muted")).exists()

    def conf(self, key):
        """A key of the proof's config as spark-shell last wrote it, or None."""
        return ([line[len(key) + 1:] for line in self.settings.read_text().splitlines() if line.startswith(key + "=")] or [None])[-1]

    # --- what it sends
    def sound(self, out, muted, mic, mic_muted):
        """The sound tool's state, set from outside the bar, as another program's change is: once no change of the
        bar's own is on its way, for one that lands after this would undo it, and once the bar has read its own back
        (it holds sound.lock until then): a level changed in between reads as a change that failed (#449)."""
        lock = self.home / ".local/state/spark-shell/sound.lock"
        settle(lambda: not list(self.snd.glob("busy.*")) and not lock.exists(), 10)
        for side, level, off in (("out", out, muted), ("mic", mic, mic_muted)):
            (self.snd / (side + ".level")).write_text("%d\n" % level)
            if off:
                (self.snd / (side + ".muted")).write_text("")
            elif (self.snd / (side + ".muted")).exists():
                (self.snd / (side + ".muted")).unlink()

    def flag(self, name, on, text=""):
        if on:
            (self.snd / name).write_text(text)
        elif (self.snd / name).exists():
            (self.snd / name).unlink()

    def machine(self, name, text):
        """A file of the fixture machine: its wire, its wifi, its battery."""
        (self.work / "sys" / name).write_text(text)

    def remind(self, on):
        """A reminder due five minutes ago in the home's calendar, or none."""
        ics = self.home / "calendar/proof.ics"
        if on:
            ics.parent.mkdir(exist_ok=True)
            ics.write_text("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:proof-1\nDTSTART:%s\nSUMMARY:the proof's reminder\nEND:VEVENT\nEND:VCALENDAR\n"
                           % time.strftime("%Y%m%dT%H%M00", time.localtime(time.time() - 300)))
        elif ics.exists():
            ics.unlink()

    def notes(self, n):
        """So many notifications nobody looked at, as the server's state file says them: this proof's own pid for a
        server that runs. None, and no file."""
        file = self.run / "spark-shell-notifications.state"
        if n:
            shown = [{"id": i, "app": "proof", "summary": "note %d" % i} for i in range(1, n + 1)]
            born = Path("/proc/self/stat").read_text().rsplit(") ", 1)[1].split()[19]   # when this process started: a server is its pid and that
            file.write_text(json.dumps({"pid": os.getpid(), "born": born, "last": n, "drawer": True, "dnd": False, "paused": False, "unseen": n, "shown": shown, "history": []}) + "\n")
        elif file.exists():
            file.unlink()

    def nudge(self):
        """A line now, as spark-shell asks its loop for one after any change (bar_redraw): SIGUSR1 to the loop."""
        pid = self.loop_pid()
        if pid:
            try:
                os.kill(pid, signal.SIGUSR1)
            except OSError:
                pass

    def told(self, test, what, seconds=20):
        """The state file once a line of the status says `test`: a line is asked for, and asked for again each
        second and a half, for a line that comes while the hand's steps are not all answered may be taken for an
        answer to one of them."""
        end = time.time() + seconds
        while True:
            self.nudge()
            left = end - time.time()
            try:
                return self.until(test, what, max(0.1, min(1.5, left)), seconds)
            except AssertionError:
                if left <= 1.5:
                    raise

    def says(self, out, muted=False, mic=50, mic_muted=False, seconds=20):
        """The sound set from outside, a line asked for, and the state file once the bar shows it."""
        self.sound(out, muted, mic, mic_muted)
        want = (tl("output muted") if muted else tl("output %s%%", str(out)), tl("microphone muted") if mic_muted else tl("microphone %s%%", str(mic)))
        return self.told(lambda s: s.status == "ok" and (s.named("volume.name"), s.named("microphone.name")) == want and (s.levels.get("volume"), s.levels.get("microphone")) == (out, mic),
                         "the bar to show %s and %s" % want, seconds)

    def layout(self):
        outs = [o for o in self.ask("get_outputs") if o.get("active")]
        self.space = (max(o["rect"]["x"] + o["rect"]["width"] for o in outs), max(o["rect"]["y"] + o["rect"]["height"] for o in outs))
        return outs

    def stamp(self):
        return int(time.monotonic() * 1000) & 0xffffffff

    def move(self, x, y):
        self.pointer.send(5, 1, self.stamp(), int(x), int(y), self.space[0], self.space[1])   # motion_absolute, over every screen
        self.pointer.send(5, 4)
        self.pointer.sync()

    def away(self):
        """The pointer off every bar, and the state file saying so."""
        self.move(self.space[0] // 4, H // 2)
        return self.until(lambda s: not any(s.hovered(o) for o in s.outputs), "the pointer off the bar", 5)

    def over(self, t, at=(0, 0)):
        """The pointer on a target, and the state file saying so."""
        self.move(at[0] + t.mid, at[1] + self.high // 2)
        return self.until(lambda s: any(s.hovered(o) == t.id for o in s.outputs), "the pointer on " + t.id, 5)

    def touch_on(self):
        """A uinput touchscreen plugged in, mapped to the first screen; the bar once it shows the on-screen keyboard's
        sign, which a touchscreen brings. The bar asks sway for touchscreens twice a minute at most (bar_here_osk), so
        on its own the sign comes, and goes, up to two status lines late; the proof asks for a line with the list
        forgotten (ask_touch_line), and the sign follows in a second or two. It moves every target left of it: a tap
        aimed before it lands one target over (v0.212's car, 2026-12-10), so each tap reads its target where it
        stands then (now)."""
        sys.path.insert(0, str(REPO / "test"))
        import touchscreen
        self.finger = touchscreen.Touchscreen(W, H)
        return self.sign_follows(True)

    def ask_touch_line(self):
        """The bar's touchscreen list forgotten and a status line asked for, as bar_redraw asks one: SIGUSR1 to the
        status loop, from its pid file, when that pid is the loop."""
        (self.home / ".local/state/spark-shell/panel/touch.list").unlink(missing_ok=True)
        try:
            pid = int((self.home / ".local/state/spark-shell/bar.pid").read_text().split()[0])
            if b" bar status" in Path("/proc/%d/cmdline" % pid).read_bytes().replace(b"\0", b" "):
                os.kill(pid, signal.SIGUSR1)
        except (OSError, ValueError, IndexError):
            pass

    def sign_follows(self, plugged):
        """The on-screen keyboard's sign there (plugged) or gone: asked for, then waited for, its seconds said."""
        t0 = time.monotonic()
        self.ask_touch_line()
        what = "the on-screen keyboard's sign %s" % ("with a touchscreen plugged in" if plugged else "gone with the touchscreen")
        got = settle(lambda: self.state() and (any(t.module == "osk" for t in self.state().parts()) == plugged), 15)
        took = time.monotonic() - t0
        ok(bool(got), "touch: %s, in %.1f s after a line is asked" % (what, took), (self.state() or State("")).brief() if not got else "")
        return self.until(lambda s: any(t.module == "osk" for t in s.parts()) == plugged, what, 5)

    def now(self, ident):
        """A target where it stands now, the bar at rest: what a tap aims at."""
        return self.until(lambda s: s.find(ident), "%s on the bar" % ident).find(ident)

    def touch_off(self):
        """The touchscreen unplugged, and the bar back without the on-screen keyboard's sign."""
        if self.finger:
            self.finger.close()
            self.finger = None
        # sway takes the device's removal and sets its seat again: the keys that follow wait for that, as a key sent
        # meanwhile can go unseen (v0.212's car, the step after the touch steps)
        settle(lambda: not any(i.get("type") == "touch" for i in self.ask("get_inputs")), 10)
        self.sign_follows(False)

    def button(self, down):
        self.held = bool(down)
        self.pointer.send(5, 2, self.stamp(), 272, 1 if down else 0)   # BTN_LEFT
        self.pointer.send(5, 4)
        self.pointer.sync()

    def click(self, x, y=None):
        self.move(x, self.high // 2 if y is None else y)
        time.sleep(0.08)
        self.button(True)
        time.sleep(0.04)
        self.button(False)

    def wheel(self, notches):
        """The wheel turned: 15 px of scroll a notch, down when positive, as a mouse's wheel says it."""
        self.pointer.send(5, 3, self.stamp(), 0, (notches * 15 * 256) & 0xffffffff)   # axis, vertical, a fixed-point value
        self.pointer.send(5, 4)
        self.pointer.sync()

    def key(self, name, shift=False, times=1):
        words = (["-M", "shift"] if shift else []) + ["-k", name] + ["-s", "25", "-k", name] * (times - 1) + (["-m", "shift"] if shift else [])
        self.typed(name, ["wtype", "-s", "80", *words, "-s", "40"], 20)

    @staticmethod
    def chord_argv(modifier, name):
        return ["wtype", "-s", "80", "-M", modifier, "-k", name, "-m", modifier, "-s", "40"]

    def chord(self, modifier, name):
        self.typed("%s+%s" % (modifier, name), self.chord_argv(modifier, name), 10)

    def keys_gap(self, seconds):
        """Super and the bar's key typed while the state file is read again and again with no wait: the bar's keyboard
        line in the first state that marks a target, and the ms from the binding's start (its stamp) to that state's
        write (#188). Both are file times on one kernel clock, a tick apart at worst. (None, None) when nothing is
        marked in time."""
        typing = subprocess.Popen(self.chord_argv("logo", self.keys_key), env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        first, gap = None, None
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                with self.state_file.open("rb") as f:   # the bar renames each state into place: this file's time is its write
                    written = os.fstat(f.fileno()).st_mtime_ns
                    text = f.read().decode("utf-8", "replace")
            except OSError:
                continue
            s = State(text) if text else None
            if s is not None and any(s.focused(o) for o in s.outputs):
                first = s.keyboard
                try:
                    gap = (written - self.keys_stamp.stat().st_mtime_ns) / 1e6
                except OSError:
                    pass
                break
        typing.wait(10)
        return first, gap

    def kb_line(self):
        """The bar's keyboard line: held, on a bar surface, keymaps, keys; None where the bar writes none."""
        s = self.state()
        return s.keyboard if s else None

    def typed(self, label, argv, timeout):
        """A key typed with wtype, while the bar has the keys: the bar's keyboard line read before and after (#a4-touch,
        every row): a key the bar never counts is said at once (not counted), and the key is kept, so a step that
        then waits in vain says it was counted and not acted on (until)."""
        held = self.state() if not label.startswith("logo+") else None   # Super chords are sway's bindings
        before = self.kb_line() if held and held.focused() else None   # the bar has the keys: a key is the bar's to count
        if before and not before[1]:
            # the bar shows the keys (a target is marked) and its keyboard is on none of its surfaces: it came, since
            # the bar marks a target only then, and went. The key below then goes elsewhere and no step said why
            # (v0.217's car, ubuntu-26.04: Tab from the menu, waited 5 s, not a word of the keys). Said, not waited
            # out and not typed again.
            self.left_key = (label, time.time())
            t0 = self.kb_seen[0][0] if self.kb_seen else time.time()
            print("keys: %s typed while the bar shows the keys on %s and its keyboard is on no bar surface; the bar's keyboard"
                  " (held, on the bar, keymaps, keys, keysym, keys on, wait ms) %s; its line as read, newest last (s, held, on the bar,"
                  " keys) %s; sway's seats (name, focus) %s; sway's focused node %s"
                  % (label, held.focused(), before, [("%.2f" % (t - t0), k[0], k[1], k[3]) for t, k in self.kb_seen],
                     [(x.get("name"), x.get("focus")) for x in self.ask("get_seats")], self.sway_focus()), flush=True)
        subprocess.run(argv, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        if not before or not before[1]:
            return   # no keys on the bar (sway's own binding, Super and the bar's key; a key for a window): it counts none
        after = settle(lambda: (self.kb_line() or before)[3] > before[3] and self.kb_line(), 2)
        if not after:
            now = self.kb_line() or before
            print("keys: %s not counted by the bar (keys %d to %d; keymaps %d to %d; on the bar %d to %d; last keysym 0x%x)"
                  % (label, before[3], now[3], before[2], now[2], before[1], now[1], now[4]), flush=True)
        self.last_key = (label, before, after, time.time())

    def keys_on(self):
        """Super and the key sway's template binds to spark-shell bar keys."""
        self.chord("logo", self.keys_key)

    def focus(self, ident):
        """The keys moved to a target: Tab or Shift+Tab, whichever is the shorter way round."""
        s = self.until(lambda s: s.focused(), "the keys on the bar", 5)
        ids = s.ids()
        ahead = (ids.index(ident) - ids.index(s.focused())) % len(ids)
        if ahead:
            back = len(ids) - ahead
            self.key("Tab", shift=back < ahead, times=min(ahead, back))
        try:
            return self.until(lambda s: s.focused() == ident, "the keys on " + ident, 4)
        except AssertionError:   # a key that was lost on the way: one at a time from where they are
            for _ in range(len(ids) + 1):
                s = self.state()
                if s.focused() == ident:
                    return s
                was = s.focused()
                self.key("Tab")
                self.until(lambda s: s.focused() not in (None, was), "Tab to move the keys on from %s" % was, 5)
            raise AssertionError("Tab never reached %s; the state file says: %s" % (ident, self.state().brief()))

    def terminal(self, title, app=None):
        """A terminal that sleeps, by its title; under an app id of its own when one is named."""
        child = subprocess.Popen([self.real_foot, *(["--app-id", app] if app else []), "--title", title, "sleep", "900"], env=self.env, cwd=str(self.work),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.children.append(child)
        wait_for(lambda: self.node(child.pid), "the terminal " + title)
        return child

    def end_bar(self):
        """The bar stopped on purpose: SIGTERM, which it leaves on with 0, so its keeper lets it."""
        pid = self.bar_pid()
        if pid:
            os.kill(pid, signal.SIGTERM)
            settle(lambda: not alive(pid), 5)
        if self.state_file.exists():   # the next bar writes its own: a reader waits for that one
            self.state_file.unlink()
        return pid

    def at_rest(self, s):
        b = s.bar()
        return bool(s.status == "ok" and not s.mode and not s.resting and len(s.outputs) == 1 and b and b.width == W and b.edge == "top" and not b.dropped
                    and s.ids() == REST and all(t.state == "ok" for t in b.targets) and dict(s.levels) == {"wifi": 70, "volume": 40, "microphone": 50}
                    and (s.named("volume.name"), s.named("microphone.name")) == (tl("output %s%%", "40"), tl("microphone %s%%", "50"))
                    and s.find("workspace:1").flags == {"selected", "visible"} and ("empty" in s.find("workspace:2").flags) == (not self.windows)
                    and not any(t.flags & {"focused", "hover", "urgent"} for t in b.targets))

    def rest(self, seconds=30):
        """The bar as a gate finds it: running as the config first had it, in the dark palette, one screen 1920
        wide, at the top, the first workspace shown, the machine as it first was, the sound at 40 and 50, the
        pointer and the keys off it."""
        for name in ("down", "fail", "slow", "bt-off", "bt-alone", "pw-dump"):
            self.flag(name, False)
        self.notes(0)
        for name, text in MACHINE:
            if (self.work / "sys" / name).read_text() != text:
                self.machine(name, text)
        self.remind(False)
        s = self.state()
        for name in list(s.outputs if s else []):
            if name != OUT:
                self.sway("output", name, "unplug")
        if not s or not s.bar() or s.bar().width != W or len(s.outputs) != 1:
            self.sway("output", OUT, "mode", "%dx%d" % (W, H))
        self.layout()
        self.move(W // 4, H // 2)
        if s and s.mode:
            self.sway("mode", "default")
        if s and any(s.focused(o) for o in s.outputs):
            self.key("Escape")
        if self.focused_space() != 1:
            self.sway("workspace", "number", "1")
        self.sound(40, False, 50, False)
        if self.settings.read_text() != self.config_text:   # a gate left the config changed: as it was, said by the next line
            self.configure()
        if self.pal["name"] != "dark":
            self.palette("dark")
        if s and s.bar() and s.bar().edge != "top":
            self.shell("bar", "top")
        if self.bar_pid() and not settle(self.loop_pid, 3):   # a bar whose status never came back: started again
            self.end_bar()
        if not self.bar_pid():
            self.shell("bar", "start")
        return self.told(self.at_rest, "the bar at rest: the whole line, out at 40 and the mic at 50, workspace 1 shown, no key and no pointer on it", seconds)


def menu_bars():
    """The menu's three bars, from its room's left and the bar's top, as the bar places them (menu_bars in bar.rs): the
    icon set's drawing (12 by 2 at 1, 7 and 13 of 16) in a 24 px square in the middle of the room, on whole pixels,
    the two gaps equal: a bar's thickness takes the side's parity, so the middle one is centered: 18 by 4 at 8, 16
    and 24. -> (left, width, first rows, thickness)"""
    side = 24
    sx, sy = (MARK - side) // 2, (BAR - side) // 2
    unit = side / 16
    inset, edge, bar = int(2 * unit + .5), int(unit + .5), max(1, int(2 * unit + .5))
    if (side - bar) % 2:
        bar += -1 if 2 * unit < bar and bar > 1 else 1
    return sx + inset, side - 2 * inset, (sy + edge, sy + (side - bar) // 2, sy + side - edge - bar), bar


def menu_reads(d, x, top, ground, ink):
    """How the screen reads at the menu (its left, the bar's top), a row at a time down the plate's box: its three bars
    in the text's color (menu_bars) and the ground all round them. Whether it is so, and the colors of each row."""
    inset = BAR // 9
    h = BAR - 2 * inset
    img = d.grab(x, top + inset, MARK, h)
    left, width, firsts, bar = menu_bars()
    rows = {y - inset for b in firsts for y in range(b, b + bar)}
    good = all(far(img.px(c, y), ink if y in rows and left <= c < left + width else ground) <= 12 for y in range(h) for c in range(int(top > 0 and top != H - BAR), MARK))
    return good, [sorted(img.part(0, y, MARK, 1).colors())[:2] for y in range(h)]


def menu_seen(d, x, top, there=True, ground=None, ink=None):
    """Whether the menu stands at x on the bar whose top is at top (or, with there False, does not), and how it read."""
    ground, ink = ground or d.ground, ink or d.tones["text"]

    def read():
        good, rows = menu_reads(d, x, top, ground, ink)
        return good == there, rows
    return seen(read)


def place(strip, t):
    """A target's own cells on a bar's capture, the bar's whole height."""
    return strip.part(t.x, 0, t.w, strip.h)


def first_cell(d, strip, t):
    """The first of a target's cells on a bar's capture, the bar's whole height."""
    return strip.part(t.x, 0, d.cell, strip.h)


def pair_of(d, strip, s):
    """The family's pair as the workspaces wear it now: a cell of a place with a workspace, a cell of a place with none."""
    full = next(t for t in s.spaces() if not t.flags & {"visible", "empty", "urgent", "hover"})
    light = next(t for t in s.spaces() if t.flags == {"empty"})
    return first_cell(d, strip, full), first_cell(d, strip, light)


def run_reads(d, strip, s, output=OUT):
    """The workspaces' run on a capture against the state file: a place with a workspace in the text's tone, one
    with none in the dim one, one that asks in the attention's, its three cells the same pixels; the full ones the
    same pixels, the light ones the same pixels, and the two apart. -> (whether it is so, what was off)"""
    off, fulls, lights = [], set(), set()
    for t in s.spaces(output):
        if t.flags & {"visible", "hover"}:
            continue
        img = place(strip, t)
        want = "attention" if "urgent" in t.flags else "dim" if "empty" in t.flags else "text"
        if img.tone(d.ground, d.tones) != [want]:
            off.append((t.id, want, img.tone(d.ground, d.tones)))
        elif t.w != 3 * d.cell or len({img.part(i * d.cell, 0, d.cell, img.h).data for i in range(3)}) != 1:
            off.append((t.id, "three cells, the same pixels each", t.w))
        elif want != "attention":
            (lights if want == "dim" else fulls).add(img.data)
    if len(lights) > 1 or len(fulls) > 1 or fulls & lights:
        off.append("%d kinds of full place, %d of light, %d shared" % (len(fulls), len(lights), len(fulls & lights)))
    return not off, off


def plate_reads(d, strip, t, ink=None):
    """The plate on a capture: its box as the accent fills it, measured (x, y, w, h); whether all in it lies
    between the accent and the ink its label is written in, the ground's color unless another is named; and the
    columns of its label's ink, counted from its left."""
    accent, ink = d.tones["accent"], d.ground if ink is None else ink
    inset = round(strip.h / 9.0)
    box = strip.box(t.x + 1, inset, accent)
    inner = strip.part(t.x, inset, t.w, strip.h - 2 * inset)
    lies, most = inner.reach(accent, ink)
    cols = sorted({i % inner.w for i, c in enumerate(inner.pixels()) if (along(c, accent, ink) or 0) >= 0.5})
    return box, lies and most >= 0.9, cols


def no_bar(d, at=(0, 0), width=W):
    """Whether no bar is drawn at the top of the screen at `at`, with no window there: the rows a bar would have and
    twelve under them are one flat color, so nothing stands in them and nothing ends where a bar would."""
    def read():
        colors = d.grab(at[0], at[1], width, d.high + 12).colors()
        return len(colors) == 1, sorted(colors)[:4]
    return seen(read)


def label_stands(cols, cell):
    """Whether a plate's label is two characters in its two cells: ink in each, none in the half cells of padding's
    outer part."""
    half = cell // 2
    return bool(cols) and any(half <= c < half + cell for c in cols) and any(half + cell <= c < half + 2 * cell for c in cols) and cols[0] >= 2 and cols[-1] < 3 * cell - 2


def gauge_reads(strip, t, full, light):
    """A gauge's five cells on a capture: F where a cell is the same pixels as a place with a workspace (the pair's
    full glyph in the text's tone), L where it is those of a place with none (the light glyph, dim), ? otherwise."""
    cell = t.w // 5
    return "".join("F" if c == full.data else "L" if c == light.data else "?" for c in (strip.part(t.x + i * cell, 0, cell, strip.h).data for i in range(5)))


def gauge_of(level):
    return "F" * full_cells(level) + "L" * (5 - full_cells(level))


def chip_reads(d, strip, t, lit, color):
    """A part under the pointer on a capture: its chip measured (x, y, w, h), in the lit tone, and whether all
    that stands on it in the part's cells is drawn in a color: the part's own."""
    inset = round(strip.h / 9.0)
    box = strip.box(t.x + 1, inset, lit)
    lies, most = strip.part(t.x, inset, t.w, strip.h - 2 * inset).reach(lit, color)
    return box, lies and most >= 0.5


def raised(d):
    """The dim tone on a chip: halfway to the text's color, a channel at a time."""
    return tuple((a + b) / 2.0 for a, b in zip(d.tones["dim"], d.tones["text"]))


def line_reads(d, strip, t, plate):
    """The keys' line on a capture, a fifth of a cell thick. Under a part: whether the accent fills the last rows of
    the plate's box, the part's width and half a cell at each side (a place's own three cells), and nothing of it
    stands above those rows, under them or past its ends (the plate itself aside). On the plate, where the accent
    could not be seen: whether the ground's color fills the plate's width one thickness above its foot, a strip of
    the accent left under it."""
    accent, ground, inset, half, thick = d.tones["accent"], d.ground, round(strip.h / 9.0), d.cell // 2, max((d.cell + 2) // 5, 1)
    foot = strip.h - inset
    if plate is not None and t.id == plate.id:
        across = range(t.x, t.x + t.w)
        line = all(near(strip.px(x, y), ground) for x in across for y in range(foot - 2 * thick, foot - thick))
        strip_ = all(near(strip.px(x, y), accent) for x in across for y in range(foot - thick, foot))
        above = all(near(strip.px(x, foot - 2 * thick - 1), accent) for x in (t.x, t.x + 1, t.x + t.w - 2, t.x + t.w - 1))
        beside = all(near(strip.px(x, y), ground) for x in (t.x - 1, t.x + t.w) for y in range(foot - 2 * thick, foot + 1))
        return line and strip_ and above and beside, ("on the plate", line, strip_, above, beside)
    pad = 0 if t.kind in ("workspace","menu") else half
    x0, x1 = t.x - pad, t.x + t.w + pad
    on_plate = lambda x: plate is not None and plate.x <= x < plate.x + plate.w   # noqa: E731
    filled = all(near(strip.px(x, y), accent) for x in range(x0, x1) for y in range(foot - thick, foot))
    above = [x for x in range(x0, x1) if not on_plate(x) and near(strip.px(x, foot - thick - 1), accent)]
    under = [x for x in range(x0, x1) if near(strip.px(x, foot), accent)]
    past = [x for x in (x0 - 1, x1) if 0 <= x < strip.w and not on_plate(x) and near(strip.px(x, foot - 1), accent)]
    return filled and not above and not under and not past, (filled, above[:3], under[:3], past)


def lifecycle(d):
    enter("lifecycle", "spark-shell starts the bar, as sway's config does at login")
    ok(d.own == ["exec_always %s bar start" % d.shell_path] and len(d.keys_line) == 1 and d.keys_key and d.mode_lines[-1:] == ['bindsym $mod+r mode "resize"'],
       "sway's template has one line that starts the bar, exec_always spark-shell bar start, binds Super+%s to spark-shell bar keys, and has the resize mode on Super+r: the proof's sway reads them from it" % d.keys_key,
       (d.own, d.keys_line, d.mode_lines[-1:]))
    s = d.until(lambda s: s.status == "ok" and s.find("volume.gauge") and s.find("time.text"), "the bar's first line", 30)
    d.cell, d.high = s.find("workspace:1").w // 3, s.bar().height
    pid = d.bar_pid()
    ok(pid and cmdline(pid)[:1] == [str(d.binary)] and s.text.startswith("bar\t1\nstatus\tok\n") and "\noutput\t%s\t%d\t" % (OUT, W) in s.text and not s.odd,
       "sway's exec line started spark-bar, the build SPARK_SHELL_BAR names; it holds its lock and writes its state file", (pid, cmdline(pid or 0), s.text[:80], s.odd))
    loop = wait_for(d.loop_pid, "the status loop's pid")
    ok(stat_of(loop)[1] == pid and environ_of(loop).get("SPARK_BAR") == "1" and cmdline(loop)[-3:] == [d.shell_path, "bar", "status"],
       "the bar runs spark-shell bar status itself, with SPARK_BAR=1: every value it shows is the real loop's", (stat_of(loop), cmdline(loop)))
    env, pal = d.bar_env(), d.pal
    want = {"SPARK_SHELL": d.shell_path, "BAR_POSITION": "top", "BAR_FG": pal["FG"], "BAR_ACCENT": pal["ACCENT"], "BAR_MUTED": pal["MUTED"], "BAR_GROUND": pal["BG"],
            "BAR_ATTENTION": pal["ANSI"][3], "BAR_ALERT": pal["ANSI"][1], "BAR_INK": pal["BG"], "BAR_ALPHA": "1", "BAR_GAUGE_FULL": FAMILIES[0][1], "BAR_GAUGE_LIGHT": FAMILIES[0][2],
            "BAR_MOTION": "yes", "BAR_OVERFLOW": OVERFLOW, "BAR_REST": RESTS, "BAR_TRAY_WIDTH": "0", "BAR_WORKSPACES": "10", "BAR_LOCK": str(d.lock), "BAR_STATE": str(d.state_file)}
    ok(all(env.get(k) == v for k, v in want.items()) and env.get("BAR_FONT", "").endswith(" 12") and (not d.face or env.get("BAR_FONT") == d.face + " 12")
       and re.fullmatch("[0-9a-f]{6}", env.get("BAR_LIT", "")) and "BAR_PINS" not in env and "BAR_HIDE" not in env,
       "spark-shell starts it with the look of its first line: the proof's own palette, its muted and its red as they are, the ground as the ink, for it reads on this accent, stone's gauge pair, motion, 12 point text; the config's overflow order, the rest name %s, its two files, and no pins: those are each line's to say" % RESTS,
       {k: env.get(k) for k in list(want) + ["BAR_FONT", "BAR_LIT", "BAR_PINS", "BAR_HIDE"] if env.get(k) != want.get(k)})
    line = d.line()
    look, mods = (line[0] if line and line[0].get("name") == "look" else {}), line[1:]
    ok(look and set(look) == set(LOOK) | {"name"} and all(look[k] == env.get(v) for k, v in zip(LOOK, SLOTS)) and all(isinstance(v, str) for v in look.values())
       and not any(t.module == "look" for t in s.targets()),
       "the line carries the look for spark's bar: its first object, named look, the seven colors, the alpha, the gauge pair, the motion and the ink, each a string, as the bar was started with; it is no module and no target", (look, line[:1]))
    order = [m.get("name") for m in mods]
    ok(order == [n for n in MODULES if n in order] and len(order) >= 9
       and all(set(m) - {"level"} == FACT and m["state"] in STATES and m["group"] == GROUPS.get(m["name"]) and "<" not in m["sign"] + m["text"] and m["icon"] in ICONS | {""} and isinstance(m["cells"], int) for m in mods)
       and [m["name"] for m in mods if m["bold"]] == ["time"] and [m["name"] for m in mods if m["pinned"]] == ["volume"] and [m["name"] for m in mods if m["toggle"]] == ["volume", "keyboard"]
       and {m["name"]: (m["level"], m["set"]) for m in mods if "level" in m} == {"wifi": (70, False), "volume": (40, True), "microphone": (50, True)},
       "then the modules in the bar's order, each a fact and no markup: its group, its sign, its text and the cells kept for it, its state, its label; the time alone bold, the volume alone pinned, the volume and the keyboard switched in place, three levels of which the wifi's cannot be set",
       [m for m in mods if set(m) - {"level"} != FACT] or mods)
    sways = d.shell("bar", "status", "--once")
    ok('"full_text"' in sways.stdout and '"markup":"pango"' in sways.stdout and '"look"' not in sways.stdout,
       "without SPARK_BAR the line is the one sway's own bar draws: blocks of marked-up text, and no look", sways.stdout[:160])
    again = d.shell("bar", "start")
    bars = lambda: [p for p in d.ours() if cmdline(p)[:1] == [str(d.binary)]]   # noqa: E731
    more = settle(lambda: bars() != [pid] and bars(), 1.5)   # a second one would come at once
    ok(again.returncode == 0 and not more and d.bar_pid() == pid, "spark-shell bar start again starts no second bar", (again.returncode, again.said, pid, more))
    # the pointer on the bar, where nothing is: no image of it, in a capture that asks for the pointer too
    at = (max(t.x + t.w for t in s.spaces()) + min(t.x for t in s.parts())) // 2
    d.move(at, d.high // 2)

    def bare():
        raw = subprocess.run(["grim", "-c", "-t", "ppm", "-g", "%d,0 48x%d" % (at - 24, d.high), "-"], env=d.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20).stdout
        img = Img(*ppm(raw)) if raw else None
        return bool(img) and img.colors() == {d.ground}, img and sorted(img.colors())[:4]
    good, saw = seen(bare)
    ok(good, "the proof's pointer has no image: with it on the bar, a capture that takes the pointer too shows the ground alone, so no capture measures a cursor", saw)
    d.away()
    # two terminals, a workspace each: the second workspace stays, and the first one's is the tiled window the bar keeps off
    d.windows = [d.terminal("ONE")]
    d.sway("workspace", "number", "2")
    d.windows.append(d.terminal("TWO"))
    d.sway("workspace", "number", "1")
    d.until(lambda s: "empty" not in s.find("workspace:2").flags and "selected" in s.find("workspace:1").flags, "a window on the second workspace, the first shown")


def identity(d):
    enter("identity", "the menu, the workspaces in the three families and their count, the plate, the gauge, real glyphs")
    s = d.rest()
    pid, cell, high, ground, tones = d.bar_pid(), d.cell, d.high, d.ground, d.tones
    menu, gauge, one = s.find("menu"), s.find("volume.gauge"), s.find("workspace:1")
    good, rows = menu_seen(d, menu.x, 0)
    ok(menu.w == MARK and menu.name == "Home" and good,
       "the menu, named home, is three bars in the text's color (#%s), %d by %d in a %d px square in the middle of its %d px, the status's icons' size, the ground all round them"
       % (d.pal["FG"], menu_bars()[1], menu_bars()[3], round(BAR * 4 / 9), MARK), rows)
    d.shot("identity-menu")
    spaces = s.spaces()
    ok([t.id for t in spaces] == ["workspace:%d" % n for n in range(1, 11)] and [t.w for t in spaces] == [3 * cell] * 10
       and [t.id for t in spaces if "empty" not in t.flags] == ["workspace:1", "workspace:2"],
       "the workspaces are ten places, always, at BAR_WORKSPACES=10: the two that exist and eight with none, three cells each, the one this screen shows too", s.brief())
    refs, last = {}, None
    for name, full_glyph, light_glyph in FAMILIES:
        if name != "stone":
            said = d.shell("theme", "family", name)
            ok(said.returncode == 0 and said.said == tl("icon set %s", name), "spark-shell theme family %s" % name, (said.returncode, said.said))
        got = {}

        def family():
            strip = d.strip()
            full, light = pair_of(d, strip, s)
            good, off = run_reads(d, strip, s)
            got.update(full=full, light=light, gauge=gauge_reads(strip, gauge, full, light),
                       line=len({x for x, _ in strip.part(spaces[1].x, 0, 27 * cell, high).ink(ground, 40)}),
                       level=len({x for x, _ in place(strip, gauge).ink(ground, 40)}))
            return good and light.data != last, off
        good, saw = seen(family, 10)
        look = d.line()[0]
        ok(good and d.bar_pid() == pid and (look.get("full"), look.get("light")) == (full_glyph, light_glyph),
           "%s: the line's look says its pair (U+%04X, U+%04X), and the run is drawn in it: three cells of the full glyph in the text's color where a workspace is, of the light one in the dim color where none is, each kind the same pixels in every cell; by the same process"
           % (name, ord(full_glyph), ord(light_glyph)), (saw, look, pid, d.bar_pid()))
        ok(got.get("gauge") == gauge_of(40),
           "%s: out's gauge at 40 is the same pair, two cells the pixels of a cell of a place with a workspace and three those of one with none" % name, got.get("gauge"))
        if name == "star":
            ok(got.get("line") == 27 * cell and got.get("level") == 5 * cell,
               "star: the nine places after the plate are one unbroken line, ink in each of their %d columns, and the gauge's five cells another" % (27 * cell), (got.get("line"), got.get("level")))
        refs[name], last = (got["full"].data, got["light"].data), got["light"].data
        d.shot("identity-" + name)
    ok(len({pair for pair in refs.values()}) == 3 and len({p[0] for p in refs.values()}) == 3 and len({p[1] for p in refs.values()}) == 3,
       "the three families draw three pairs: no full glyph and no light one is the pixels of another family's")
    back = d.shell("theme", "family", "stone")
    good, saw = seen(lambda: (pair_of(d, d.strip(), s)[1].data == refs["stone"][1], None), 10)
    ok(back.returncode == 0 and good and d.bar_pid() == pid, "back to stone, the default family, the same pixels as before", (back.said, pid, d.bar_pid()))
    # the signs are icons: each drawn the text's size, in the middle of its two cells
    signs = [t for t in s.targets() if t.id.endswith(".name")]

    def icons():
        strip, off, left, top = d.strip(), [], (2 * cell - TEXT) // 2, (high - TEXT) // 2
        for t in signs:
            ink = place(strip, t).ink(ground, 40)
            xs, ys = sorted(x for x, _ in ink), sorted(y for _, y in ink)
            if t.w != 2 * cell or not ink or xs[0] < left - 1 or xs[-1] > left + TEXT or ys[0] < top - 1 or ys[-1] > top + TEXT or xs[-1] - xs[0] < cell:
                off.append((t.id, t.w, (xs[0], xs[-1], ys[0], ys[-1]) if ink else None))
        return not off, off
    good, saw = seen(icons)
    ok(good and len(signs) >= 7 and all(m["icon"] in ICONS for m in d.line()[1:] if m["name"] + ".name" in s.ids()),
       "the signs are icons, the bar's own drawings: each of the %d is drawn in a square of the text's %d px in the middle of its two cells, wider than a cell, and the line names a drawing the bar has for each" % (len(signs), TEXT), saw)
    # the plate
    first = {}

    def plate(t, into):
        def read():
            strip = d.strip()
            box, lies, cols = plate_reads(d, strip, t)
            into.update(box=box, cols=cols, data=strip.part(t.x, 0, t.w, high).data)
            return box == (t.x, d.high // 9, 3 * cell, high - 2 * (high // 9)) and lies and label_stands(cols, cell), (box, lies, cols[:1], cols[-1:])
        return seen(read)
    good, saw = plate(one, first)
    ok(good and one.name in d.space_names(1) and one.flags == {"selected", "visible"},
       "the plate: the workspace this screen shows is a box of the accent over its place, three cells by the bar less a ninth at each end, its label of two characters in the ground's color, in the middle two cells", saw)
    d.sway("workspace", "number", "10")
    s10 = d.until(lambda s: "visible" in s.find("workspace:10").flags, "workspace 10 shown")
    ten, tenth = s10.find("workspace:10"), {}
    good, saw = plate(ten, tenth)
    ok(good and ten.name in d.space_names(10) and tenth.get("data") != first.get("data") and [t.rect for t in s10.spaces()] == [t.rect for t in spaces]
       and "empty" not in s10.find("workspace:1").flags,
       "the plate on workspace 10: the same box over the run's last place, two digits again and other ones; no place has moved", (saw, s10.brief()))
    d.shot("identity-plate-10")
    d.sway("workspace", "number", "1")
    d.until(lambda s: "visible" in s.find("workspace:1").flags and "empty" in s.find("workspace:10").flags, "workspace 1 shown again, and no workspace 10")
    # the count is the owner's, five by default: the verb keeps it in the config and starts the bar again with it
    said = d.shell("bar", "workspaces", "5")
    five = ["workspace:%d" % n for n in range(1, 6)]
    s5 = d.until(lambda s: d.bar_pid() not in (None, pid) and [t.id for t in s.spaces()] == five, "five places after spark-shell bar workspaces 5", 30)
    ok(said.returncode == 0 and said.said == tl("bar workspaces %s", "5") and d.conf("BAR_WORKSPACES") == "5" and d.bar_env().get("BAR_WORKSPACES") == "5"
       and [t.rect for t in s5.spaces()] == [t.rect for t in spaces[:5]],
       "spark-shell bar workspaces 5: BAR_WORKSPACES=5 in the config, the bar started again with it, and the run is five places where the first five stood", (said.said, s5.brief()))
    d.sway("workspace", "number", "7")
    s7 = d.until(lambda s: [t.id for t in s.spaces()] == five + ["workspace:7"] and "visible" in s.find("workspace:7").flags, "workspace 7 past the five")
    ok(s7.find("workspace:7").x == spaces[5].x, "a workspace past the five has a place while it is there, right after them", s7.brief())
    d.sway("workspace", "number", "1")
    said = d.shell("bar", "workspaces", "10")
    d.until(lambda s: [t.id for t in s.spaces()] == ["workspace:%d" % n for n in range(1, 11)], "ten places again after spark-shell bar workspaces 10", 30)
    ok(said.returncode == 0 and d.conf("BAR_WORKSPACES") == "10", "spark-shell bar workspaces 10 puts the ten back", said.said)
    workspace_restart(d)


def workspace_restart(d):
    """A count saved during a slow or failed restart. Only the proof's private bar is paused."""
    failed_restart = tl("saved") + " \u00b7 " + tl("could not restart: %s", tl("bar"))

    def showing(count):
        names = ["workspace:%d" % i for i in range(1, int(count) + 1)]
        return d.until(lambda s: d.bar_env().get("BAR_WORKSPACES") == count and [p.id for p in s.spaces()] == names,
                       "%s places after restart" % count, 30)

    def retry(route, count):
        old = d.bar_pid()
        said = d.shell(*route, "bar", "workspaces", count)
        showing(count)
        ok(said.returncode == 0 and said.said == tl("bar workspaces %s", count) and d.conf("BAR_WORKSPACES") == count and d.bar_pid() != old,
           "retry starts the bar with the saved count of %s" % count, said.said)

    for route, count in (((), "5"), (("panel",), "6")):
        old = d.bar_pid()
        said = d.shell(*route, "bar", "workspaces", count, SPARK_SHELL_BAR=str(d.work / "none"))
        ok(said.returncode == 1 and said.said == failed_restart and d.conf("BAR_WORKSPACES") == count and old and d.bar_pid() == old,
           "%s saves %s and keeps the running bar when the executable is missing" % ("panel" if route else "bar", count), said.said)
        retry(route, count)

    said = d.shell("bar", "workspaces", "8", PROOF_REFUSE_START="1")
    ok(said.returncode == 1 and said.said == failed_restart and d.conf("BAR_WORKSPACES") == "8" and not d.bar_pid(),
       "a refused restart reports the saved choice and the failure", said.said)
    retry((), "8")

    # Count the real 100 ms waits in the first command alone. Release the bar once the
    # twenty stop polls are spent and the start wait begins, or if both commands finish early.
    old = d.bar_pid()
    if old not in d.ours() or cmdline(old)[:1] != [str(d.binary)]:
        raise AssertionError("expected the proof's bar before the delayed restart")
    watch = d.work / "polls"
    watch.mkdir()
    pause = watch / "sleep"
    pause.write_text('#!/bin/sh\n[ "$1" != 0.1 ] || printf . >> "$PROOF_POLLS"\nexec %s "$@"\n' % shutil.which("sleep"))
    pause.chmod(0o755)
    polls = watch / "count"
    with ThreadPoolExecutor(2) as pool:
        os.kill(old, signal.SIGSTOP)
        try:
            first = pool.submit(d.shell, "bar", "workspaces", "5", PATH=str(watch) + os.pathsep + d.env["PATH"], PROOF_POLLS=str(polls))
            wait_for(lambda: polls.exists() and d.conf("BAR_WORKSPACES") == "5", "first request waiting for the bar")
            last = pool.submit(d.shell, "panel", "bar", "workspaces", "7")
            wait_for(lambda: d.conf("BAR_WORKSPACES") == "7" and (polls.stat().st_size > 20 or (first.done() and last.done())), "second save during the stop")
        finally:
            os.kill(old, signal.SIGCONT)
        earlier, later = first.result(), last.result()
    ok(earlier.returncode == 1 and earlier.said == tl("changed") + " \u00b7 " + tl("bar workspaces %s", "7"),
       "the superseded request reports the newer choice of seven", earlier.said)
    ok(later.returncode == 0 and later.said == tl("bar workspaces %s", "7") and d.conf("BAR_WORKSPACES") == "7"
       and d.bar_pid() not in (None, old) and d.bar_env().get("BAR_WORKSPACES") == "7" and showing("7"),
       "the bar restarts with seven after the old owner outlasts the stop wait", later.said)
    retry((), "10")


def keys_left(d):
    """A keyboard that really leaves (#207): another surface takes it while the bar has the keys, and it does not
    come back. The bar gives the keys back after a second, as Escape does, nothing acted on; a key typed after
    that is the window's."""
    heard = d.work / "heard"
    window = subprocess.Popen([d.real_foot, "--title", "proof-heard", "sh", "-c", 'IFS= read -r l; printf %s "$l" > "$1"; sleep 900', "sh", str(heard)],
                              env=d.env, cwd=str(d.work), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d.children.append(window)
    wait_for(lambda: d.node(window.pid), "a terminal that keeps the line typed into it")
    n, changes = len(d.opened()), len(d.log())
    d.keys_on()
    d.until(lambda s: s.focused() == "menu" and s.keyboard and s.keyboard[1], "Super+%s, the keyboard on the bar" % d.keys_key)
    taker = KeyTaker(d.env)
    try:
        taker.take()
        at = time.monotonic()
        d.until(lambda s: s.keyboard and not s.keyboard[1], "the keyboard off the bar once another surface took it", 3)
        still = (d.state() or State("")).focused()   # the mark stays through the first moment: sway's own leave and enter is as short
        gone = settle(lambda: (lambda s: s is not None and not s.focused())(d.state()), 4)
        took = time.monotonic() - at
    finally:
        taker.let_go()
    ok(still == "menu" and gone and 0.7 <= took <= 2.5 and len(d.opened()) == n and len(d.log()) == changes,
       "keys: another surface takes the keyboard for good: the keys stay for the first moment, go back within the second after, and nothing was opened or changed",
       (still, bool(gone), "%.2f s" % took, d.opened()[n:], (d.state() or State("")).brief()))
    # the keyboard let go, a key is the window's: nothing of the bar holds it
    wait_for(lambda: (d.sway_focus() or (None,) * 4)[3] == "proof-heard", "sway's keyboard on the terminal again")
    d.key("k")
    d.key("Return")
    got = settle(lambda: heard.exists() and heard.read_text(), 5)
    ok(got == "k" and not (d.state() or State("")).focused(), "keys: a key typed after that reaches the window, and the bar marks nothing", (got, (d.state() or State("")).brief()))
    window.terminate()
    settle(lambda: not d.node(window.pid), 5)


def behavior(d):
    enter("behavior", "the pointer and the keys, through the real status loop and the stand-in sound tool")
    s = d.rest()
    pid, cell, ground = d.bar_pid(), d.cell, d.ground
    sign, gauge, mic = s.find("volume.name"), s.find("volume.gauge"), s.find("microphone.name")
    base = s.rects()
    want = {"menu": "menu", "workspace:1": "workspace", "workspace:7": "workspace", "wired.name": "open", "bluetooth.name": "open", "wifi.name": "open", "volume.name": "toggle", "volume.gauge": "level",
            "volume.pct": "open", "microphone.name": "open", "keyboard.name": "toggle", "keyboard.text": "toggle", "battery.text": "open", "time.text": "open", "notifications.name": "open"}
    kinds = {t.id: t.kind for t in s.targets()}
    ok(all(kinds.get(k) == v for k, v in want.items()),
       "the state file: out's sign is a toggle, its gauge a level, its number an opener; the keyboard's sign and layout toggles; a place a workspace; every other part an opener",
       {k: kinds.get(k) for k, v in want.items() if kinds.get(k) != v})
    strip = d.strip()
    full, light = pair_of(d, strip, s)
    # the pointer: the sign mutes
    d.click(sign.mid)
    quiet = d.until(lambda s: s.find("volume.name").state == "muted" and s.named("volume.name") == tl("output muted"), "out muted by a click on its sign")
    ok(d.muted("out") and d.log()[-1:] == ["set-mute 50 1"] and not d.opened() and quiet.levels.get("volume") == 40,
       "pointer: a click on out's sign mutes: the sound tool's switch is thrown, the level stays, and nothing is opened", (d.muted("out"), d.log()[-2:], d.opened(), quiet.brief()))
    d.click(sign.mid)
    d.until(lambda s: s.find("volume.name").state == "ok" and s.named("volume.name") == tl("output %s%%", "40"), "out unmuted by a second click")
    ok(not d.muted("out"), "pointer: a second click unmutes")
    # the gauge sets the level where the click was
    into = gauge.w * 8 // 10
    want = level_at(into, gauge.w)
    n = len(d.log())
    d.click(gauge.x + into)
    d.away()
    d.told(lambda s: s.named("volume.name") == tl("output %s%%", str(want)) and s.levels.get("volume") == want, "the click on the gauge to set %d" % want)
    good, saw = seen(lambda: (lambda g: (g == gauge_of(want), g))(gauge_reads(d.strip(), gauge, full, light)))
    ok(good and d.level("out") == want == 80 and d.log()[n:] == ["set-volume -l 1.0 50 %d%%" % want],
       "pointer: a click %d px into the gauge's %d sets the level where the click was, to 5: the sound tool was told %d%%, and on the screen the gauge has four full cells" % (into, gauge.w, want),
       (saw, d.level("out"), d.log()[n:]))
    d.shot("behavior-gauge")
    # the wheel, on each of out's parts: a notch at a time, each one answered before the next
    n, level, went = len(d.log()), want, []
    for ident, notch in (("volume.name", -1), ("volume.gauge", -1), ("volume.pct", -1), ("volume.gauge", 1)):
        d.over(s.find(ident))
        d.wheel(notch)
        level -= 5 * notch
        try:
            d.told(lambda s, level=level: s.named("volume.name") == tl("output %s%%", str(level)) and s.levels.get("volume") == level, "the wheel on %s to make it %d" % (ident, level))
        except AssertionError as late:   # what the sound tool heard says whether the notch was lost before the shell or after it
            raise AssertionError("%s; the sound tool heard %s and is at %s" % (late, d.log()[n:], d.level("out"))) from None
        went.append(d.level("out"))
    ok(went == [want + 5, want + 10, want + 15, want + 10] and d.log()[n:] == ["set-volume -l 1.0 50 %d%%" % value for value in went],
       "pointer: the wheel on the sign, on the gauge and on the number takes 5 a notch, up and down: the sound tool was told each notch in turn, and is where the bar is, at %d" % level,
       (went, d.log()[n:]))
    # a change that fails comes back: the sound tool refuses it, and the next line says a level the hand did not set
    d.flag("fail", True)
    d.wheel(-1)
    d.away()
    wrong = d.told(lambda s: s.find("volume.name").state == "wrong" and s.levels.get("volume") == level and not s.hovered(), "out to say wrong, its level back at %d" % level)
    seen_red = seen(lambda: (lambda t: (t == ["alert"], t))(place(d.strip(), sign).tone(ground, d.tones)))
    ok(wrong.named("volume.name") == tl("output could not be changed") and d.level("out") == level
       and d.log()[-1:] == ["set-volume -l 1.0 50 %d%%" % (level + 5)] and not stays(base, wrong.rects()) and seen_red[0] and all(t.state == "ok" for t in wrong.targets() if t.module != "volume"),
       "a change that fails: the sound tool refused the notch, and the line is the truth: the level is back at %d, out says wrong, could not be changed, its sign red on the screen, in the same cells; nothing else is touched" % level,
       (wrong.brief(), d.level("out"), d.log()[-1:], stays(base, wrong.rects()), seen_red))
    d.shot("behavior-failed")
    d.flag("fail", False)
    d.over(gauge)
    d.wheel(-1)
    level += 5
    d.told(lambda s: s.find("volume.name").state == "ok" and s.named("volume.name") == tl("output %s%%", str(level)) and s.levels.get("volume") == level, "the next change, one that works, to clear it")
    ok(d.level("out") == level, "the next change that works clears it: out is at %d, and says so" % level, d.level("out"))
    # motion is the look's to say: the config's BAR_MOTION=no travels in the next line, to the same process
    d.configure("BAR_MOTION=no\nBAR_HIDE=wired\n")   # the wire off the bar too: the line that hides it is the config's new one, and moves nothing else
    d.told(lambda s: not s.find("wired.name"), "the line of the config with no motion")
    look = d.line()[0]
    d.over(gauge)
    d.wheel(1)
    level -= 5
    d.told(lambda s: s.named("volume.name") == tl("output %s%%", str(level)) and s.levels.get("volume") == level, "a notch with no motion")
    ok(look.get("motion") == "no" and d.level("out") == level and d.bar_pid() == pid,
       "with BAR_MOTION=no in the config the next line's look says motion no, to the same process, and a notch still sets the level", (look, d.level("out"), pid, d.bar_pid()))
    d.configure()
    d.told(lambda s: s.find("wired.name"), "the line of the config as it was")
    d.says(40)
    # the microphone, not pinned: its sign takes the wheel
    n = len(d.log())
    d.over(mic)
    d.wheel(-1)
    shown = d.told(lambda s: s.named("microphone.name") == tl("microphone %s%%", "55") and s.levels.get("microphone") == 55, "the wheel on the mic's sign to make it 55")
    ok(d.level("mic") == 55 and d.level("out") == 40 and d.log()[n:] == ["set-volume -l 1.0 52 55%"] and not shown.find("microphone.gauge"),
       "pointer: the wheel on the mic's sign, which has no gauge on the bar, sets the mic's level, 55, and out's stays", (d.level("mic"), d.level("out"), d.log()[n:]))
    d.says(40)
    # a place shows its workspace, an empty one too
    d.click(s.find("workspace:2").mid)
    two = d.until(lambda s: "selected" in s.find("workspace:2").flags, "workspace 2 shown by a click on its place")
    ok(d.focused_space() == 2 and two.find("workspace:1").flags <= {"hover"} and {"selected", "visible"} <= two.find("workspace:2").flags
       and [t.rect for t in two.spaces()] == [t.rect for t in s.spaces()],
       "pointer: a click on a place shows its workspace: sway has the focus on 2, the plate is there, and no place has moved", (d.focused_space(), two.brief()))
    d.click(two.find("workspace:5").mid)
    five = d.until(lambda s: "selected" in s.find("workspace:5").flags, "workspace 5 shown by a click on its empty place")
    ok(d.focused_space() == 5 and "empty" in two.find("workspace:5").flags and "empty" not in five.find("workspace:5").flags and five.find("workspace:5").name in d.space_names(5),
       "pointer: a click on a place with no workspace goes there all the same, as Super+5 does: the plate is on 5", (d.focused_space(), five.brief()))
    d.click(five.find("workspace:1").mid)
    one = d.until(lambda s: "selected" in s.find("workspace:1").flags and "empty" in s.find("workspace:5").flags, "workspace 1 shown again, and 5 gone")
    ok(d.focused_space() == 1 and "empty" not in one.find("workspace:2").flags, "pointer: and a click on the first place brings it back; the place left behind has no workspace again", (d.focused_space(), one.brief()))
    d.away()
    # what opens
    dialog = "--config %s/.config/foot/dialog.ini --app-id spark-dialog -e %s dialog" % (d.home, d.shell_path)
    changes, got = len(d.log()), []
    doors = (("volume.pct", "output"), ("microphone.name", "microphone"), ("wired.name", "wired"), ("bluetooth.name", "bluetooth"), ("wifi.name", "wifi"), ("battery.text", "power"), ("time.text", "clock"),
             ("notifications.name", "notifications"), ("menu", ""))
    for ident, section in doors:
        n = len(d.opened())
        d.click(s.find(ident).mid)
        got.append((ident, (settle(lambda: d.opened()[n:], 8) or ["nothing opened"])[-1], dialog + (" " + section if section else "")))
    d.away()
    ok(all(found == wanted for _, found, wanted in got) and len(d.opened()) == len(doors) and len(d.log()) == changes,
       "pointer: out's number opens the dialog's output section, the mic's sign microphone, and the wire, bluetooth, wifi, the time and the notifications each their own, the battery power, where it is a group; the menu opens home, with no section; no sound is changed",
       [g for g in got if g[1] != g[2]] or (d.opened(), d.log()[changes:]))
    # the keyboard's layout, switched in place. The shell switches a layout only where every keyboard under an identifier has
    # one, for a sway asked to switch a keyboard with no keymap ends; the proof's lasting keyboard has none, and all
    # virtual keyboards share one identifier. So for this click a keyboard with a layout takes its place
    typing = d.lasting("-k", "Shift_L")
    wait_for(lambda: any(n for _, n in d.keyboards()), "a keyboard with a layout on the seat")
    d.keyboard.terminate()
    d.keyboard.wait(timeout=5)
    seat = wait_for(lambda: (lambda k: k and all(n for _, n in k) and k)(d.keyboards()), "no keyboard without a layout on the seat")
    n, asked = len(d.opened()), len(d.asked())
    d.click(s.find("keyboard.text").mid)
    next_ = settle(lambda: d.asked()[asked:], 8) or []
    named = re.fullmatch(r'-- input "([^"]+)" xkb_switch_layout next', next_[0]) if len(next_) == 1 else None
    ok(named and named.group(1) in [i for i, _ in seat] and "type:" not in next_[0] and len(d.opened()) == n and len(d.log()) == changes,
       "pointer: a click on the keyboard's layout asks sway for the next one, on the keyboard that has layouts, by its identifier, never on every keyboard; nothing is opened", (next_, seat, d.opened()[n:]))
    d.keyboard = d.lasting()
    wait_for(lambda: any(not n for _, n in d.keyboards()), "the proof's own keyboard on the seat again")
    typing.terminate()
    typing.wait(timeout=5)
    d.away()
    # pins and what is hidden: the config's, said by the next line to the same bar
    left = ("wired.name", "bluetooth.name", "wifi.name", "microphone.name")
    said = d.shell("bar", "module", "microphone", "gauge")
    both = d.until(lambda s: s.find("microphone.gauge") and s.find("microphone.pct"), "the mic's gauge and number on the bar")
    ok(said.returncode == 0 and said.said == tl("%s gauge", "microphone") and d.conf("BAR_PINS") == "microphone volume" and d.bar_pid() == pid
       and all(both.rects()[k][0] == base[k][0] - 10 * cell for k in left) and not stays(base, both.rects(), left)
       and (both.find("microphone.gauge").x, both.find("microphone.gauge").w, both.find("microphone.pct").x, both.find("microphone.pct").w) == (base["microphone.name"][0] - 7 * cell, 5 * cell, base["microphone.name"][0] - cell, 3 * cell),
       "spark-shell bar module microphone gauge: its gauge and its number come beside its sign, ten cells, the number's two digits and its percent sign in its three; its sign and what stands left of it move that far, and what stands right stays; the same process",
       (said.said, d.conf("BAR_PINS"), pid, d.bar_pid(), both.brief()))
    said = d.shell("bar", "module", "volume", "shown")
    bare = d.until(lambda s: not s.find("volume.gauge") and not s.find("volume.pct") and s.find("microphone.gauge"), "out's gauge and number off the bar")
    ok(said.returncode == 0 and said.said == "volume shown" and d.conf("BAR_PINS") == "microphone" and d.bar_pid() == pid and bare.find("volume.name").x == sign.x + 10 * cell and bare.levels.get("volume") == 40,
       "spark-shell bar module volume shown: its gauge and its number go, ten cells its sign closes up toward the time; its level stays and the device is not touched; the same process", (said.said, d.conf("BAR_PINS"), bare.brief()))
    said = d.shell("bar", "module", "microphone", "shown")
    none = d.until(lambda s: not s.find("microphone.gauge") and not s.find("volume.gauge"), "no gauge on the bar")
    ok(said.returncode == 0 and said.said == "microphone shown" and d.conf("BAR_PINS") == "none" and not [t for t in none.targets() if t.kind == "level"] and d.bar_pid() == pid,
       "spark-shell bar module microphone shown: no level is pinned, the config says none, and the bar has no gauge", (said.said, d.conf("BAR_PINS"), none.brief()))
    said = d.shell("bar", "module", "volume", "gauge")
    again = d.until(lambda s: s.rects() == base, "out's gauge and number back, every target where it was")
    ok(said.returncode == 0 and said.said == tl("%s gauge", "volume") and d.conf("BAR_PINS") == "volume" and d.bar_pid() == pid, "spark-shell bar module volume gauge: it is back, and every target is where it first was", (said.said, again.brief()))
    said = d.shell("bar", "module", "battery", "hidden")
    gone = d.until(lambda s: not s.find("battery.text"), "the battery off the bar")
    ok(said.returncode == 0 and said.said == "battery hidden" and d.conf("BAR_HIDE") == "cpu memory temperature disk battery" and d.bar_pid() == pid
       and gone.find("keyboard.text").x - base["keyboard.text"][0] == 9 * cell and not stays(base, gone.rects(), [k for k in base if base[k][0] < base["battery.text"][0]]),
       "spark-shell bar module battery hidden: the battery, beside the keyboard in the time's group, is off the bar and what stood left of it closes up toward the time, nine cells; the same process", (said.said, d.conf("BAR_HIDE"), gone.brief()))
    said = d.shell("bar", "module", "battery", "shown")
    again = d.until(lambda s: s.rects() == base, "the battery back, every target where it was")
    ok(said.returncode == 0 and said.said == "battery shown" and d.conf("BAR_HIDE") == "cpu memory temperature disk" and d.bar_pid() == pid and len(d.log()) == changes,
       "spark-shell bar module battery shown: it is back where it was; through the six steps the bar was never started again (pid %s) and no sound was changed" % pid, (said.said, again.brief(), pid, d.bar_pid()))
    # the gauge is a setting of its own (v0.171): number, the volume keeps its number alone, and its sign and what stands left of
    # it close up the gauge's five cells and the one beside them; gauge, every target is where it first was
    said = d.shell("bar", "module", "volume", "number")
    plain = d.until(lambda s: not s.find("volume.gauge") and s.find("volume.pct") and s.find("volume.name").x == base["volume.name"][0] + 6 * cell, "the volume with its number alone")
    ok(said.returncode == 0 and said.said == "volume number" and (d.conf("BAR_PINS"), d.conf("BAR_GAUGES")) == ("volume", "none") and d.bar_pid() == pid
       and plain.find("wired.name").x == base["wired.name"][0] + 6 * cell and not stays(base, plain.rects(), ("wired.name", "bluetooth.name", "wifi.name", "microphone.name", "volume.name")),
       "spark-shell bar module volume number: the volume keeps its number alone, the config says no gauge, its sign and what stands left of it close up six cells and what stands right stays; the same process",
       (said.said, d.conf("BAR_PINS"), d.conf("BAR_GAUGES"), plain.brief()))
    said = d.shell("bar", "module", "volume", "gauge")
    again = d.until(lambda s: s.rects() == base, "out's gauge back, every target where it was")
    ok(said.returncode == 0 and said.said == tl("%s gauge", "volume") and d.conf("BAR_GAUGES") == "volume", "spark-shell bar module volume gauge: the gauge is back, and every target is where it first was", (said.said, again.brief()))

    # a module dragged by its sign (v0.171). A press that goes six pixels is a drag, and the release where it went
    # down is the click, as every click above was. Inside its group the module takes the place where it is let go;
    # while it is held, a line in the accent stands in the room where it would land. Nothing is clicked by a drag
    def pull(t, to, held=None):
        """The left button down on a target's middle, or on a column, the pointer moved 8 px and on to column `to`,
        let go there. What `held` reads of the screen first, the button still down, is given back."""
        at = t if isinstance(t, int) else t.mid
        d.move(at, d.high // 2)
        time.sleep(0.08)
        d.button(True)
        try:
            d.move(at + (8 if to > at else -8), d.high // 2)
            d.move(to, d.high // 2)
            return held and held()
        finally:
            d.button(False)

    def lined(x):
        """Whether the bar comes to show the accent about column `x`, at its middle rows: the line of a landing."""
        return seen(lambda: (any(near(c, d.tones["accent"]) for c in d.grab(x - 2, d.high // 2 - 2, 5, 4).colors()), None), 3)[0]

    def order(s):
        """The status's modules as a state has them, left to right."""
        return [m for i, m in enumerate(t.module for t in s.parts()) if m not in [t.module for t in s.parts()][:i]]

    shipped = "pad reminder media wired bluetooth wifi brightness microphone volume cpu memory temperature disk"
    n, changes, line_x = len(d.opened()), len(d.log()), base["microphone.name"][0] - cell
    def cancel_move():
        d.until(lambda st: st.keyboard and st.keyboard[1], "the drag can receive Escape")
        d.key("Escape")
        d.until(lambda st: st.keyboard and not st.keyboard[1], "Escape gives the keyboard back")

    saved = d.settings.read_bytes()
    pull(again.find("volume.name").x - cell, base["microphone.name"][0] + cell // 2, cancel_move)
    d.away()
    ok(saved == d.settings.read_bytes() and d.state().rects() == base, "Escape cancels the grip drag without saving")
    was = lined(line_x)
    showed = pull(again.find("volume.name").x - cell, base["microphone.name"][0] + cell // 2, lambda: lined(line_x))
    swapped = d.until(lambda s: s.find("volume.name").x < s.find("microphone.name").x and d.conf("BAR_ORDER") != shipped, "the volume before the microphone, by a drag")
    ok(showed and not was and d.conf("BAR_ORDER") == "pad reminder media wired bluetooth wifi brightness volume microphone cpu memory temperature disk" and swapped.find("volume.name").x == base["microphone.name"][0]
       and swapped.find("microphone.name").x == base["microphone.name"][0] + 14 * cell and not stays(base, swapped.rects(), ("microphone.name", "volume.name", "volume.gauge", "volume.pct"))
       and d.bar_pid() == pid and len(d.opened()) == n and len(d.log()) == changes,
       "pointer: the volume pressed on its grip, dragged left of the microphone and let go there stands before it: a line in the accent showed where it would land, the config keeps the order, "
       "the two have changed places and nothing else moved; no section opened, no sound changed, the same process",
       (showed, was, d.conf("BAR_ORDER"), swapped.brief(), d.opened()[n:], d.log()[changes:]))
    d.shot("behavior-dragged")
    # a group held by its grip, the pad's line in the middle of the three cells before it, goes among the groups: the
    # sound's, let go left of the network, takes the whole group there
    grip = swapped.find("volume.name").x - 3 * cell // 2
    pull(grip, swapped.find("wired.name").x - 2 * cell)
    grouped = d.until(lambda s: s.find("microphone.name").x < s.find("wired.name").x and d.conf("BAR_ORDER") == "pad reminder media volume microphone wired bluetooth wifi brightness cpu memory temperature disk",
                      "the sound before the network, held by its grip, on the bar and in the config")
    ok(order(grouped) == ["volume", "microphone", "wired", "bluetooth", "wifi", "keyboard", "battery", "time", "notifications"]
       and grouped.find("wired.name").x - (grouped.find("microphone.name").x + 2 * cell) == 3 * cell and len(d.opened()) == n and d.bar_pid() == pid,
       "pointer: the sound held by its grip and let go left of the network takes its whole group there: the config's order has the volume and the microphone before the network, "
       "and on the bar the network stands three cells after the microphone; nothing opened", (d.conf("BAR_ORDER"), grouped.brief(), d.opened()[n:]))
    # the same moves by the keys: Ctrl+Right steps the module the keys are on, and from its group's end the group
    # passes the next one; the keys stay on it. F9 there is the right button: home's bar section
    d.keys_on()
    d.until(lambda s: s.focused() == "menu", "Super+%s to put the keys on the bar" % d.keys_key)
    d.focus("volume.name")
    d.chord("ctrl", "Right")
    stepped = d.until(lambda s: s.find("volume.name").x > s.find("microphone.name").x and d.conf("BAR_ORDER") == "pad reminder media microphone volume wired bluetooth wifi brightness cpu memory temperature disk",
                      "Ctrl+Right to step the volume past the microphone, on the bar and in the config")
    ok(stepped.focused() == "volume.name" and len(d.opened()) == n,
       "keys: Ctrl+Right on the volume's sign steps it past the microphone, inside its group: the config has the order, and the keys are still on the sign", (d.conf("BAR_ORDER"), stepped.focused(), stepped.brief()))
    d.chord("ctrl", "Right")
    back = d.until(lambda s: s.find("microphone.name").x > s.find("wifi.name").x and d.conf("BAR_ORDER") == "pad reminder media wired bluetooth wifi microphone volume brightness cpu memory temperature disk",
                   "Ctrl+Right again to step the sound past the network, on the bar and in the config")
    ok(back.focused() == "volume.name" and not stays(base, back.rects()),
       "keys: Ctrl+Right on the volume, now the last of its group, takes the group past the network: every target where it first was, the keys on the volume", (d.conf("BAR_ORDER"), back.brief()))
    # the same by touch (#a4-touch), with the uinput touchscreen: a tap on the volume's sign mutes it as a click does,
    # and a finger on the sign, moved left of the microphone and lifted there, takes the volume there as the mouse did
    if TOUCH:
        print("touch: sway %s" % subprocess.run(["sway", "--version"], capture_output=True, text=True).stdout.strip(), flush=True)
        d.away()
        back = d.touch_on()
        changes = len(d.log())
        d.finger.tap(d.now("volume.name").mid, d.high // 2)
        d.until(lambda s: s.find("volume.name").state == "muted", "out muted by a tap on its sign")
        ok(d.muted("out") and d.log()[changes:] == ["set-mute 50 1"] and len(d.opened()) == n,
           "touch: a tap on out's sign mutes, as a click does; nothing opened", (d.log()[changes:], d.opened()[n:]))
        d.finger.tap(d.now("volume.name").mid, d.high // 2)
        d.until(lambda s: s.find("volume.name").state == "ok", "out unmuted by a second tap")
        ok(not d.muted("out"), "touch: a second tap unmutes")
        at, to = d.now("volume.name").x - cell, d.now("microphone.name").x + cell // 2
        d.finger.down(at, d.high // 2)
        time.sleep(0.1)
        d.finger.move(at - 8, d.high // 2)
        time.sleep(0.05)
        for x in range(at - 8, to - 1, -4):
            d.finger.move(x, d.high // 2)
            time.sleep(0.02)
        d.finger.move(to, d.high // 2)
        time.sleep(0.2)
        d.finger.up()
        fingered = d.until(lambda s: s.find("volume.name").x < s.find("microphone.name").x and d.conf("BAR_ORDER") == "pad reminder media wired bluetooth wifi volume microphone brightness cpu memory temperature disk",
                           "the volume before the microphone, by a finger, on the bar and in the config")
        ok(d.conf("BAR_ORDER") == "pad reminder media wired bluetooth wifi volume microphone brightness cpu memory temperature disk" and len(d.opened()) == n and d.bar_pid() == pid,
           "touch: a finger arranges a bar module as the mouse does: the volume, dragged left of the microphone, stands before it, in the config too; nothing opened",
           (d.conf("BAR_ORDER"), fingered.brief(), d.opened()[n:]))
        d.shot("touch-arranged")
        d.touch_off()
        # back as the keys left it, for what follows
        d.keys_on()
        d.until(lambda s: s.focused() == "menu", "the keys back on the bar")
        d.focus("volume.name")
        d.chord("ctrl", "Right")
        d.until(lambda s: d.conf("BAR_ORDER") == "pad reminder media wired bluetooth wifi microphone volume brightness cpu memory temperature disk", "the volume back after the microphone")
    d.key("F9")
    ok((settle(lambda: d.opened()[n:], 8) or [""])[-1] == dialog + " bar",
       "keys: F9 on a module is the right button on it: home opens at the bar's section, where its row is, and the keyboard goes back", d.opened()[n:])
    d.until(lambda s: not s.focused(), "the keyboard given back after F9", 5)
    reset = d.shell("bar", "move", "default")
    said = d.shell("bar", "move", "volume", "first")
    d.until(lambda s: s.find("volume.name").x < s.find("microphone.name").x, "the volume first in its group, by the verb")
    undone = d.shell("bar", "panel", "undo", "all")
    restored = d.until(lambda s: s.rects() == base, "the arrangement put back by the undo")
    ok(reset.returncode == 0 and said.returncode == 0 and said.said == tl("%s moved %s in %s", "volume", "first", "sound") and undone.returncode == 0 and tl("the bar is as it was") in undone.said and d.conf("BAR_ORDER") == shipped,
       "spark-shell bar move default, then move volume first, and the undo home keeps for it: the volume stood first in its group, and the undo put the shipped order back, every target where it was",
       (reset.said, said.said, undone.said, d.conf("BAR_ORDER"), restored.brief()))
    d.away()

    # the keys
    d.keys_on()
    s = d.until(lambda s: s.focused() == "menu", "Super+%s to put the keys on the bar" % d.keys_key)
    good, saw = seen(lambda: line_reads(d, d.strip(), s.find("menu"), s.plate()))
    ok(good, "keys: Super+%s, sway's binding of spark-shell bar keys, picks the menu: a 2 px line in the accent at the plate's foot under it" % d.keys_key, saw)
    d.shot("behavior-keys")
    d.key("Right")
    d.until(lambda s: s.focused() == "workspace:1", "Right to move the keys to the first place")
    d.key("Left")
    d.until(lambda s: s.focused() == "menu", "Left to move them back to the menu")
    ok(True, "keys: Right and Left move along the bar")
    # the keyboards configured again while the bar has the keys, as a layout changed or a keyboard plugged in does: an
    # older sway takes the keyboard off the surface and gives it back, and each key here is a keyboard of its own
    d.sway("input", "type:keyboard", "repeat_delay", "450")
    d.key("Right")
    d.until(lambda s: s.focused() == "workspace:1", "Right to move the keys after the keyboards were configured again")
    d.key("Left")
    d.until(lambda s: s.focused() == "menu", "Left to move them back")
    ok(True, "keys: the keyboards configured again while the bar has them: the bar keeps the keys")
    d.focus("volume.name")
    d.key("Return")
    s = d.until(lambda s: s.named("volume.name") == tl("output muted"), "Enter on out's sign to mute")
    ok(d.muted("out") and s.focused() == "volume.name", "keys: Enter on out's sign mutes, and the keys stay on it: a toggle", (d.muted("out"), s.focused()))
    d.key("space")
    s = d.until(lambda s: s.named("volume.name") == tl("output %s%%", "40"), "Space to unmute")
    ok(not d.muted("out") and s.focused() == "volume.name", "keys: Space unmutes, the keys still there", (d.muted("out"), s.focused()))
    d.key("Tab")
    d.until(lambda s: s.focused() == "volume.gauge", "Tab to the gauge")
    n, levels = len(d.log()), []
    for name, level in (("End", 100), ("Home", 0), ("Up", 5), ("Up", 10), ("Down", 5)):
        d.key(name)
        s = d.told(lambda s, level=level: s.named("volume.name") == tl("output %s%%", str(level)) and s.levels.get("volume") == level, "%s on the gauge to make it %d%%" % (name, level))
        levels.append(d.level("out"))
    tail = ["set-volume -l 1.0 50 " + v for v in ("100%", "0%", "5%", "10%", "5%")]
    ok(levels == [100, 0, 5, 10, 5] and d.log()[n:] == tail and s.focused() == "volume.gauge",
       "keys: on the gauge End sets 100 and Home 0, Up and Down take 5, and the keys stay on it", (levels, d.log()[n:], s.focused()))
    # Left and Right move past the gauge as past any part; Up on the sign is the wheel there too, and nothing where no level is
    n, way = len(d.log()), []
    for name, ident in (("Right", "volume.pct"), ("Left", "volume.gauge"), ("Left", "volume.name")):
        d.key(name)
        way.append(d.until(lambda s, ident=ident: s.focused() == ident, "%s to move the keys to %s" % (name, ident), 5).levels.get("volume"))
    moved_none = d.log()[n:]
    d.key("Up")
    s = d.told(lambda s: s.named("volume.name") == tl("output %s%%", "10") and s.levels.get("volume") == 10, "Up on out's sign to make it 10%")
    on_sign = (d.level("out"), s.focused(), d.log()[n:])
    d.focus("wired.name")
    d.key("Up")
    d.key("Down")
    d.key("Right")
    s = d.until(lambda s: s.focused() == "bluetooth.name", "Right to move the keys on from the wire's sign, after Up and Down there", 5)
    ok(way == [5, 5, 5] and not moved_none and on_sign == (10, "volume.name", ["set-volume -l 1.0 50 10%"]) and d.log()[n:] == on_sign[2] and d.level("out") == 10,
       "keys: Left and Right move past the gauge as past any part, and set no level; Up on out's sign is the wheel there too, and the keys stay; on the wire's sign, which has no level, Up and Down do nothing",
       (way, moved_none, on_sign, d.log()[n:], s.focused()))
    d.focus("volume.gauge")
    d.key("Tab")
    d.until(lambda s: s.focused() == "volume.pct", "Tab to the number")
    n = len(d.opened())
    d.key("Return")
    s = d.until(lambda s: not s.focused(), "Enter on the number to give the keyboard back")
    ok((settle(lambda: d.opened()[n:], 8) or [""])[-1] == dialog + " output", "keys: Enter on the number opens the output section and gives the keyboard back: an opener", d.opened()[n:])
    said = d.shell("bar", "keys")
    d.until(lambda s: s.focused() == "menu", "spark-shell bar keys to put the keys on the bar")
    d.focus("keyboard.text")
    n, asked = len(d.opened()), len(d.asked())
    # what the shell may ask of sway here: a switch for each identifier under which every keyboard has a layout,
    # as sway lists them now. The proof's own keyboard has none on sway 1.12, so nothing; sway 1.9 gives it one
    seat = d.keyboards()
    switch = ['-- input "%s" xkb_switch_layout next' % i for i in sorted({i for i, _ in seat if all(k for j, k in seat if j == i)})]
    d.key("Return")
    d.key("Tab", shift=True)
    kept = d.until(lambda s: s.focused() == "keyboard.name", "the keys still on the bar after Enter on the keyboard's layout: Shift+Tab moves them to its sign", 5)
    d.focus("menu")
    d.key("Return")
    d.until(lambda s: not s.focused(), "Enter on the menu to give the keyboard back")
    home = settle(lambda: d.opened()[n:], 8) or []
    ok(kept and home == [dialog] and d.asked()[asked:] == switch and not [a for a in d.asked() if "type:" in a],
       "keys: Enter on the keyboard's layout, a toggle, keeps the keys on the bar and opens nothing; the shell asks sway to switch only where every keyboard under an identifier has a layout (%d here), never every keyboard at once" % len(switch),
       (home, d.asked(), seat))
    ok(said.said == tl("the bar has the keys: the arrows move, Enter acts, Esc leaves") and home[-1:] == [dialog],
       "keys: spark-shell bar keys says so, and Enter on the menu opens home", (said.said, home))
    # the mark and the keyboard in one read (#203): the first state that marks a target says the keyboard is on a bar
    # surface. A new layout while sway's keyboard was still waited for marked the menu by itself (the mode's line
    # comes with every asking by the binding), a millisecond early most times and now and then far longer, and a
    # key typed then was lost: read with no wait between two reads, so that millisecond is seen
    early, gaps = [], []
    for _ in range(6):
        first, gap = d.keys_gap(6)
        if not first or not first[1]:
            early.append(first)
        elif gap is not None:
            gaps.append((gap, first[6]))
        d.until(lambda s: s.focused() == "menu", "Super+%s, the keyboard on the bar" % d.keys_key)
        d.key("Escape")
        d.until(lambda s: not s.focused(), "Escape to give the keyboard back")
    ok(not early, "keys: the first state that marks a target says the keyboard is on the bar, six askings by Super+%s read with no wait: nothing is marked while sway's keyboard is still waited for" % d.keys_key,
       early)
    # the gap a key typed after Super+= can fall into (#188): the binding's start to the keyboard on the bar, and its
    # two parts, the shell's (start to its signal) and the bar's (signal to sway's keyboard, its own count)
    def spread(ms):
        ms = sorted(ms)
        return "median %d ms, worst %d ms" % (round(ms[len(ms) // 2] if len(ms) % 2 else (ms[len(ms) // 2 - 1] + ms[len(ms) // 2]) / 2), round(ms[-1])) if ms else "not measured"
    print("keys gap: Super+%s to the keyboard on the bar, %d presses: %s; the shell, its start to the signal: %s; the bar, the signal to the keyboard: %s; each (all, bar) %s"
          % (d.keys_key, len(gaps), spread([g for g, _ in gaps]), spread([g - b for g, b in gaps]), spread([b for _, b in gaps]),
             [(round(g), b) for g, b in gaps]), flush=True)
    # the shell signals the bar before its own checks (#188): over a full-screen window the bar's own check refuses
    full = d.terminal("proof-full")
    d.sway("[pid=%d]" % full.pid, "fullscreen", "enable")
    wait_for(lambda: (d.node(full.pid) or {}).get("fullscreen_mode") == 1, "a full-screen window")
    stamped = d.keys_stamp.stat().st_mtime_ns
    d.keys_on()
    ran = settle(lambda: d.keys_stamp.stat().st_mtime_ns != stamped, 5)
    marked = settle(lambda: (d.state() or State("")).focused(), 1)
    ok(ran and not marked, "keys: over a full-screen window Super+%s gives the bar no keys: the bar refuses the shell's early signal itself" % d.keys_key,
       (ran, (d.state() or State("")).brief()))
    full.terminate()
    wait_for(lambda: not d.node(full.pid), "the full-screen window gone")
    d.keys_on()
    d.until(lambda s: s.focused() == "menu", "Super+%s again" % d.keys_key)
    # the bar shows the keys only once sway's keyboard has entered it (bar::KeysEntry): a key typed straight after
    # they show, as a person would, with no wait and no second try, reaches the bar (#a4-touch, v0.212's car)
    d.key("Right")
    quick = settle(lambda: (lambda s: s is not None and s.focused() == "workspace:1")(d.state()), 5)
    ok(bool(quick), "keys: a key typed straight after the bar shows the keys, with no wait and no second try, moves them: the bar shows them only once sway's keyboard has come to it",
       (d.state() or State("")).brief() if not quick else "")
    waited = (d.state() or State("")).keyboard
    print("keys wait: sway's keyboard came to the bar %s ms after Super+%s (the bar gives up at 5000)" % (waited[6] if waited else "?", d.keys_key), flush=True)
    d.key("Right")
    d.until(lambda s: s.focused() == "workspace:2", "Right twice to the second place")
    d.key("Return")
    s = d.until(lambda s: "selected" in s.find("workspace:2").flags and not s.focused(), "Enter on the second place to show its workspace")
    ok(d.focused_space() == 2, "keys: Enter on a place shows its workspace and gives the keyboard back", d.focused_space())
    d.keys_on()
    d.until(lambda s: s.focused() == "menu", "Super+%s once more" % d.keys_key)
    n = len(d.opened())
    d.key("Escape")
    s = d.until(lambda s: not s.focused(), "Escape to give the keyboard back")
    ok(d.focused_space() == 2 and len(d.opened()) == n, "keys: Escape gives the keyboard back and does nothing else", (d.focused_space(), d.opened()[n:]))
    keys_left(d)
    # the pointer gives the keys back too: a button on a window
    d.away()
    x, y = d.space[0] // 4, H // 2
    win = d.node(d.windows[1].pid)["rect"]
    on_window = win["x"] <= x < win["x"] + win["width"] - 8 * cell and win["y"] <= y < win["y"] + win["height"]
    d.keys_on()
    d.until(lambda s: s.focused() == "menu", "Super+%s, the pointer on a window" % d.keys_key)
    n, changes = len(d.opened()), len(d.log())
    d.button(True)
    d.button(False)
    if not settle(lambda: not d.state().focused(), 3):
        # a sway that hands the pointer to a surface only once it moves: one cell, travel that keeps the keys
        note("this sway gave a button pressed with no move before it to the window: the bar is handed the pointer off itself at its first move")
        x += cell
        d.move(x, y)
        d.button(True)
        d.button(False)
    s = d.until(lambda s: not s.focused(), "a button on a window to give the keyboard back", 5)
    ok(on_window and d.focused_space() == 2 and len(d.opened()) == n and len(d.log()) == changes,
       "pointer: while the bar has the keys a button pressed on a window gives the keyboard back, as Escape does, and does nothing else", (on_window, win, d.focused_space(), d.opened()[n:]))
    # and its travel: a cell keeps the keys, more than three cells gives them back
    d.keys_on()
    d.until(lambda s: s.focused() == "menu", "Super+%s again, the pointer on a window" % d.keys_key)
    d.move(x + cell, y)
    d.key("Right")
    if TOUCH and not settle(lambda: d.state().focused() == "workspace:1", 2):
        # the touch run alone (v0.212's car): Right once more, said, so a key that went unseen after the touchscreen
        # went is measured rather than waited out; this one step, never a retry anywhere else
        missed = d.state()
        seats = [(s.get("name"), s.get("focus")) for s in d.ask("get_seats")]
        print("keys: at the miss, the bar's keyboard (held, on the bar, keymaps, keys) %s; sway's seats (name, focus) %s"
              % (missed.keyboard if missed else None, seats), flush=True)
        print("keys: Right resent after the touchscreen went (first unseen)", flush=True)
        d.key("Right")
    kept = d.until(lambda s: s.focused() == "workspace:1", "Right to move the keys, after the pointer moved a cell", 5)
    d.move(x + 7 * cell, y)
    s = d.until(lambda s: not s.focused(), "the pointer's travel to give the keyboard back", 5)
    ok(kept and d.focused_space() == 2, "pointer: the pointer moved a cell off the bar, the keys stay, and Right still moves them; moved %d px more, past three cells, it gives the keyboard back" % (6 * cell), s.brief())
    # a click on the bar itself still reaches the bar, and a toggle keeps the keys
    d.keys_on()
    d.until(lambda s: s.focused() == "menu", "Super+%s once again" % d.keys_key)
    d.click(sign.mid)
    s = d.until(lambda s: s.named("volume.name") == tl("output muted"), "a click on out's sign, the bar having the keys")
    ok(d.muted("out") and s.focused() == "menu", "pointer: while the bar has the keys a click on the bar still reaches it: out's sign mutes, and the keys stay where they were", (d.muted("out"), s.focused()))
    d.click(sign.mid)
    d.until(lambda s: s.named("volume.name") == tl("output %s%%", "10"), "out unmuted")
    d.key("Escape")
    d.until(lambda s: not s.focused(), "Escape to give the keyboard back")
    d.away()


def states(d):
    enter("states", "muted, off, down, recording, asking, no device, the status gone, a crash, a stop, loading, a binding mode")
    s = d.rest()
    base, high, cell, ground, tones = s.rects(), d.high, d.cell, d.ground, d.tones
    frame = collections.OrderedDict((k, v) for k, v in base.items() if k == "menu" or k.startswith("workspace:"))
    run_end = frame["workspace:10"][0] + frame["workspace:10"][2]
    gauge, pct, plate = s.find("volume.gauge"), s.find("volume.pct"), s.plate()
    box = (plate.x, high // 9, plate.w, high - 2 * (high // 9))
    strip = d.strip()
    full, light = pair_of(d, strip, s)
    calm = {i: place(strip, s.find(i)) for i in ("volume.name", "bluetooth.name", "microphone.name", "notifications.name")}
    said = glyphs(tl("resize") + " \u00b7 Esc")   # the mode's name and the key that leaves it, from sway's config
    status, letters = min(t.x for t in s.parts()), len(said)   # where the status begins at rest; the cells of the mode's words
    inked = [i for i, g in enumerate(said) if g.strip()]   # the cells that draw: not the two blanks

    def mode(there, before):
        """The binding mode's name on the screen: its cells end three cells before `before`, where the status or its
        note begins, and nothing else stands between the workspaces and there, but the first group's grip in the middle
        of those three; or, with there False, no name does."""
        end = before - 3 * cell

        def read():
            strip = d.strip()
            name = strip.part(end - letters * cell, 0, letters * cell, high)
            cols = sorted({x // cell for x, _ in name.ink(ground, 40)})
            room = strip.part(run_end, 0, end - letters * cell - run_end, high).colors() == {ground} and all(strip.part(end + dx, 0, cell, high).colors() == {ground} for dx in (0, 2 * cell))
            return (name.tone(ground, tones) == ["attention"] and cols == inked and room) if there else (name.colors() == {ground} and room), (name.tone(ground, tones), cols, room)
        return seen(read)
    # what is not well, all at once: out muted, the wire down, bluetooth and wifi off, the battery low, the mic
    # recording, two notifications nobody looked at, and a window waiting on a pad that is hidden
    waits = d.terminal("PAD")
    d.sway("[pid=%d] mark --add _spark-shell.min.proof, move scratchpad" % waits.pid)
    d.sound(40, True, 50, False)
    d.machine("class/net/eth0/carrier", "0\n")
    d.machine("class/net/wlan0/operstate", "down\n")
    d.machine("class/power_supply/BAT0/capacity", "9\n")
    d.flag("bt-off", True)
    d.flag("pw-dump", True, RECORDING)
    d.notes(2)
    want = {"pad.name": "off", "pad.text": "off", "wired.name": "wrong", "bluetooth.name": "off", "wifi.name": "off", "volume.name": "muted", "volume.gauge": "muted", "microphone.name": "records",
            "keyboard.name": "ok", "keyboard.text": "ok", "battery.name": "wrong", "battery.text": "wrong", "time.text": "ok", "notifications.name": "ok", "notifications.text": "ok"}
    hard = d.told(lambda s: {t.id: t.state for t in s.parts()} == want, "the bar to say what is not well")
    words = {i: hard.named(i) for i in ("pad.name", "wired.name", "bluetooth.name", "wifi.name", "volume.name", "microphone.name", "battery.text", "notifications.name")}
    ok(words == {"pad.name": tln(1, "%s minimized window, hidden", "%s minimized windows, hidden"), "wired.name": tl("lan not connected"), "bluetooth.name": tl("bluetooth off"),
                 "wifi.name": tl("wifi not connected"), "volume.name": tl("output muted"), "microphone.name": tl("microphone %s%%", "50") + tl(", recording"),
                 "battery.text": tl("battery %s%% low", "9"), "notifications.name": tl("notifications, %s not seen", "2")}
       and dict(hard.levels) == {"volume": 40, "microphone": 50} and not stays(base, hard.rects()) and hard.find("pad.name").kind == "toggle",
       "the state file: out muted with its level and no number, the wire and the low battery wrong, bluetooth, wifi and the pad off, the mic records, the notifications counted; each says so in words, and no target that was there has moved",
       (words, hard.brief(), stays(base, hard.rects())))
    d.line()   # its signs, the hollow ones too, for the fonts to be asked for
    x0 = MARK   # past the menu, read on its own

    def hard_look():
        strip = d.strip()
        got = {i: place(strip, hard.find(i)).tone(ground, tones) for i in want if i != "volume.gauge"}
        cells = [strip.part(gauge.x + i * cell, 0, cell, high) for i in range(5)]
        dims = [c.tone(ground, tones) for c in cells[:2]]
        shape = [alike(c.cover(ground, tones["dim"]), full.cover(ground, tones["text"])) for c in cells[:2]]
        rest_ = [c.data == light.data for c in cells[2:]]
        blank = strip.part(gauge.x + gauge.w + cell, 0, 3 * cell, high).colors() == {ground}
        solid = [i for i in ("volume.name", "bluetooth.name", "microphone.name") if place(strip, hard.find(i)).data == calm[i].data]
        only, stray = census(strip.part(x0, 0, strip.w - x0, high), ground, tones)
        red = inside(only["alert"], [(hard.find(i).x - cell // 2 - x0, 0, hard.find(i).w + cell, high) for i in ("wired.name", "microphone.name", "battery.name")])
        blue = inside(only["accent"], [(box[0] - x0, box[1], box[2], box[3])])
        saw = {"tones": got, "gauge": (dims, shape, rest_), "number": blank, "not hollow": solid, "red": red[:4], "accent": blue[:4], "attention": only["attention"][:4], "stray": stray[:4]}
        tones_ok = got == dict({i: ["text"] for i in got}, **{"pad.name": ["dim"], "pad.text": ["dim"], "bluetooth.name": ["dim"], "wifi.name": ["dim"], "volume.name": ["dim"],
                                                               "wired.name": ["alert"], "microphone.name": ["alert"], "battery.name": ["alert"]})
        return tones_ok and dims == [["dim"]] * 2 and all(shape) and all(rest_) and blank and not solid and not red and not blue and not only["attention"] and not stray, saw
    _, saw = seen(hard_look)
    ok(saw["tones"]["volume.name"] == ["dim"] and "volume.name" not in saw["not hollow"] and saw["gauge"] == ([["dim"]] * 2, [True] * 2, [True] * 3) and saw["number"],
       "muted, on the screen: the icon is the hollow one, dim as its gauge is; the gauge keeps its level with every cell dim, two the full glyph's shape and three the light one, and the number's cells are empty", saw)
    ok(all(saw["tones"][i] == ["dim"] for i in ("bluetooth.name", "wifi.name", "pad.name", "pad.text")) and "bluetooth.name" not in saw["not hollow"],
       "off, on the screen: bluetooth's icon, another than with a device, wifi's, and the hidden pad's and its count are dim", saw)
    ok(all(saw["tones"][i] == ["alert"] for i in ("wired.name", "microphone.name", "battery.name")) and "microphone.name" not in saw["not hollow"] and not saw["red"] and not saw["attention"] and not saw["accent"]
       and not saw["stray"] and all(saw["tones"][i] == ["text"] for i in ("keyboard.name", "keyboard.text", "battery.text", "time.text", "notifications.name", "notifications.text")),
       "wrong and recording, on the screen: the wire's icon, the mic's and the low battery's are red, and the battery's number stays the text's color beside it; red is nowhere else on the bar; no attention color; the accent on the plate alone; the count and the rest in the text's color",
       saw)
    d.shot("states-not-well")
    waits.terminate()
    # the wi-fi radio (#502): on with no network, no band lit; blocked, the fan as a hollow outline; wi-fi and bluetooth
    # both blocked, the plane in the wi-fi cell. Each a drawing the bar has, said in its words, read from the stand-in /sys
    rf = d.work / "sys" / "class/rfkill"

    def radios(wlan, bt):
        for n, (kind, soft) in enumerate((("wlan", wlan), ("bluetooth", bt))):
            (rf / ("rfkill%d" % n)).mkdir(parents=True, exist_ok=True)
            d.machine("class/rfkill/rfkill%d/type" % n, kind + "\n")
            d.machine("class/rfkill/rfkill%d/soft" % n, "1\n" if soft else "0\n")
            d.machine("class/rfkill/rfkill%d/hard" % n, "0\n")
    radio_said = {}
    for state, blocked, word in (("wifi-none", (False, False), tl("wifi not connected")), ("wifi-off", (True, False), tl("wi-fi off")), ("plane", (True, True), tl("wi-fi off"))):
        radios(*blocked)
        icon = next((m.get("icon") for m in d.line()[1:] if m.get("name") == "wifi"), None)
        drawn = d.told(lambda s, w=word: s.named("wifi.name") == w, "the bar to say %s" % word)
        radio_said[state] = (icon, icon in ICONS, drawn.find("wifi.name").state)
        d.shot("wifi-" + state)
    shutil.rmtree(rf)
    d.told(lambda s: s.named("wifi.name") == tl("wifi not connected"), "the bar to say wifi not connected again")
    ok(radio_said == {k: (k, True, "off") for k in ("wifi-none", "wifi-off", "plane")},
       "the wi-fi radio: on with no network the bands none lit, blocked the hollow fan, every radio blocked the plane in the wi-fi cell; each a drawing the bar has, in state off, said in its words", radio_said)
    # what asks: a reminder that is due, and a window that wants attention; and bluetooth on with nothing connected, and
    # the notifications held back
    d.rest()
    d.remind(True)
    d.flag("bt-alone", True)
    d.configure("DO_NOT_DISTURB=yes\n")
    d.sway("[pid=%d]" % d.windows[1].pid, "urgent", "enable")
    asks = d.told(lambda s: s.find("reminder.name").state == "asks" and "urgent" in s.find("workspace:2").flags and s.find("bluetooth.name").state == "missing" and s.named("notifications.name") == tl("do not disturb"),
                  "a reminder due, workspace 2 asking, bluetooth alone, do not disturb")
    due, two, alone, quiet = asks.find("reminder.name"), asks.find("workspace:2"), asks.find("bluetooth.name"), asks.find("notifications.name")
    d.line()

    def asking():
        strip = d.strip()
        got = place(strip, due).tone(ground, tones), place(strip, two).tone(ground, tones), place(strip, alone).tone(ground, tones), place(strip, quiet).tone(ground, tones)
        shape = (alike(first_cell(d, strip, two).cover(ground, tones["attention"]), full.cover(ground, tones["text"])),
                 place(strip, alone).data != calm["bluetooth.name"].data,
                 place(strip, quiet).data != calm["notifications.name"].data)
        only, stray = census(strip.part(x0, 0, strip.w - x0, high), ground, tones)
        there = inside(only["attention"], [(due.x - cell // 2 - x0, 0, due.w + cell, high), (two.x - x0, 0, two.w, high)])   # a face with no such sign draws its number, wider than a cell
        return got == (["attention"], ["attention"], ["dim"], ["text"]) and all(shape) and not there and not only["alert"] and not stray, (got, shape, there[:4], only["alert"][:4], stray[:4])
    _, saw = seen(asking)
    ok(saw[0][:2] == (["attention"], ["attention"]) and saw[1][0] and not saw[2] and not saw[3] and not saw[4] and due.name.startswith(tl("reminder due: %s", "the proof")) and due.kind == "open"
       and asks.named("workspace:2") in d.space_names(2),
       "what asks: a reminder due is its sign alone in the attention color, and a workspace with a window that asks is its three cells of the full glyph in that color; the attention color is nowhere else, and no red", (saw, asks.brief()))
    ok(alone.name == tl("bluetooth on") and saw[0][2] == ["dim"] and saw[1][1],
       "bluetooth on with nothing connected says missing: its icon is not the one with a device, and dim", (saw, asks.brief()))
    ok(quiet.state == "ok" and quiet.rect == (base["notifications.name"][0], 0, 2 * cell, high) and saw[0][3] == ["text"] and saw[1][2],
       "do not disturb: the notifications' icon is another one, in the text's color, in the flag's cells", (saw, asks.brief()))
    ok(asks.find("wired.name").x == due.x + 2 * cell + 3 * cell and [t.id for t in asks.parts()][0] == "reminder.name" and not stays(base, asks.rects()),
       "the reminder stands first in the status, in the group of what happens now (v0.171), three cells before the network: it came, and nothing that stood on the bar moved", asks.brief())
    d.shot("states-asking")
    d.sway("[pid=%d]" % d.windows[1].pid, "urgent", "disable")
    # no sound device
    d.rest()
    d.flag("down", True)
    lost = d.told(lambda s: s.find("volume.name").state == "missing" and s.find("microphone.name").state == "missing", "out and the mic to say missing")
    d.line()
    ok(lost.status == "ok" and lost.find("volume.gauge") is None and lost.find("volume.pct") is None
       and not stays(base, lost.rects())
       and lost.named("volume.name") == tl("output not available: %s", tl("no audio system")) and lost.named("microphone.name") == tl("microphone not available: %s", tl("no audio system"))
       and lost.find("volume.name").kind == "toggle" and all(t.state == "ok" for t in lost.targets() if t.module not in ("volume", "microphone")),
       "no sound device: out and the mic say missing and why; out's gauge and number are gone and their cells stay empty, and every other target is where it was and as it was",
       (stays(base, lost.rects()), lost.brief()))

    def hollow():
        strip = d.strip()
        got = [place(strip, lost.find(i)).tone(ground, tones) for i in ("volume.name", "microphone.name")]
        empty = [strip.part(gauge.x + i * cell, 0, cell, high).tone(ground, tones) for i in range(5)]
        number = [strip.part(gauge.x + (6 + i) * cell, 0, cell, high).tone(ground, tones) for i in range(3)]
        same = [i for i in ("volume.name", "microphone.name") if place(strip, lost.find(i)).data == calm[i].data]
        return got == [["dim"], ["dim"]] and empty == [[]] * 5 and number == [[]] * 3 and not same, (got, empty, number, same)
    good, saw = seen(hollow)
    ok(good, "on the screen the two icons are the hollow ones, dim; out's gauge and number cells are empty", saw)
    d.shot("states-missing")
    d.flag("down", False)
    d.told(lambda s: s.rects() == base and all(t.state == "ok" for t in s.targets()), "out and the mic back")
    # the status child ends, its background jobs (the clicks' reader, the workspaces' watcher) still holding its pipe
    bar, loop = d.bar_pid(), d.loop_pid()
    crew = members(group_of(loop))
    ok(group_of(loop) == loop and group_of(bar) != loop and len(crew) >= 3 and loop in crew,
       "the status runs in a process group of its own: the loop and its background jobs, %d processes" % len(crew), (loop, group_of(loop), group_of(bar), crew))
    os.kill(loop, signal.SIGKILL)
    s = d.until(lambda s: s.status == "error", "the status marked broken", 6)

    def notice(tone="dim"):
        def read():
            strip = d.strip()
            at = strip.part(W - 3 * cell, 0, 2 * cell, high).tone(ground, tones)
            rest_ = strip.part(run_end, 0, W - 3 * cell - run_end, high).colors() == {ground}
            return at == [tone] and rest_ and strip.part(W - cell, 0, cell, high).colors() == {ground}, (at, rest_)
        return seen(read)
    good, saw = notice()
    ok(s.rects() == frame and d.bar_pid() == bar and good,
       "the status shell killed while its jobs hold the pipe: the bar hears its end, the state file says error, the frame stays, the menu and the ten places where they were, and a dim sign stands where the status ended, including the edge",
       (s.brief(), d.bar_pid(), bar, saw))
    d.shot("states-status-ended")
    s = d.until(lambda s: s.status == "ok" and s.find("time.text"), "the status started again", 15)
    ok(d.loop_pid() not in (None, loop) and d.bar_pid() == bar and s.rects() == base and not [p for p in crew if alive(p)],
       "it is started again: another spark-shell bar status, the same bar, every cell where it was; of the old one no process is left",
       (loop, d.loop_pid(), bar, d.bar_pid(), moved(base, s.rects()), [(p, " ".join(cmdline(p))[:60]) for p in crew if alive(p)]))
    # the bar itself ends: ABRT, a crash
    old = wait_for(d.loop_pid, "the status loop's pid")
    crew = members(group_of(old))
    d.state_file.unlink()
    os.kill(bar, signal.SIGABRT)
    now = settle(lambda: d.bar_pid() not in (None, bar) and d.bar_pid(), 12)
    s = d.until(lambda s: s.status == "ok" and s.find("time.text"), "the bar started again by its keeper", 15)
    said = d.log_file.read_text(encoding="utf-8", errors="replace") if d.log_file.exists() else ""
    ok(now and now != bar and "spark-bar ended (134): started again" in said and s.rects() == base,
       "the bar killed with SIGABRT: its keeper says so and starts it again, another pid (%s, then %s), the whole line back" % (bar, now), (bar, now, said[-200:], moved(base, s.rects())))
    # the crashed bar ended no group: its status finds its pipe closed at its next line, asked for now; the workspaces'
    # watcher sees that at a workspace event and its subscriber at the one after, so the workspace is changed a few times
    try:
        os.kill(old, signal.SIGUSR1)
    except OSError:
        pass
    settle(lambda: d.reap() or not alive(old), 20)
    until, turn = time.time() + 20, 0
    while [p for p in crew if alive(p)] and time.time() < until:
        d.reap()   # the dead loop reaped, as an init does: its watcher asks whether it still answers
        turn += 1
        d.sway("workspace", "number", "2" if turn % 2 else "1")
        time.sleep(0.4)
    d.sway("workspace", "number", "1")
    ok(len(crew) >= 3 and not [p for p in crew if alive(p)], "after the crash nothing of the old status is left either: its loop and its jobs end by themselves",
       ([(p, " ".join(cmdline(p))[-60:]) for p in crew if alive(p)], "the proof reaps its session's orphans" if d.reaps else "the proof could not take its session's orphans to reap"))
    # stopped on purpose
    crew = members(group_of(wait_for(d.loop_pid, "the new bar's status loop")))
    keepers = lambda: [p for p in d.ours() if "spark-bar ended" in " ".join(cmdline(p))]   # noqa: E731  the keeper's own words are its command
    kept = keepers()
    d.end_bar()
    settle(lambda: not keepers() and not [p for p in crew if alive(p)], 20)   # a keeper that is gone starts no bar again
    ok(len(kept) == 1 and not keepers() and d.bar_pid() is None and not any(cmdline(p)[:1] == [str(d.binary)] for p in d.ours()) and crew and not [p for p in crew if alive(p)],
       "stopped on purpose (SIGTERM): it left with 0, so its keeper ended too and starts none again, and its status went with it, the whole group",
       (kept, keepers(), d.bar_pid(), [(p, " ".join(cmdline(p))[:60]) for p in crew if alive(p)]))
    # loading: the bar up before its first line; the sound tool gives no answer until the proof has looked
    d.move(W // 4, H // 2)
    d.flag("slow", True)
    started = d.shell("bar", "start")
    s = d.until(lambda s: s.status == "loading" and s.find("menu") and s.find("workspace:10"), "the bar up before its first line", 10)
    good, saw = notice()
    ok(started.returncode == 0 and s.rects() == frame and not s.levels and good,
       "loading: spark-shell bar start, and before the first line the frame is there, the menu and the ten places where they stay, and three dim dots where the status will end; nothing else", (started.said, s.brief(), saw))
    d.shot("states-loading")
    # a binding mode before the first line: its name ends three cells before the dots
    d.sway("mode", "resize")
    s = d.until(lambda s: s.mode == "resize" and s.status == "loading", "the binding mode in the state file, the status loading", 10)
    good, saw = mode(True, W - 3 * cell)
    ok(good and s.rects() == frame and s.apps() == (run_end + cell, W - 3 * cell - (3 + letters + 1) * cell - run_end - cell),
       "a binding mode while the status loads: its name ends three cells before the dots, and the pad's room one cell before the name", (s.brief(), s.apps(), saw))
    d.sway("mode", "default")
    d.until(lambda s: not s.mode, "the default mode again, the status loading", 10)
    d.flag("slow", False)
    s = d.until(lambda s: s.status == "ok" and s.find("time.text"), "the first line", 40)
    ok(s.rects() == base, "the first line fills the cells kept for it", moved(base, s.rects()))
    # a binding mode other than default: the template's resize, on Super+r
    s = d.rest()
    d.chord("logo", "r")
    s = d.until(lambda s: s.mode == "resize", "the binding mode in the state file")
    good, saw = mode(True, status)
    ok(good and s.rects() == base and not any(t.module == "mode" for t in s.targets()) and s.apps() == (run_end + cell, status - (3 + letters + 1) * cell - run_end - cell),
       "a binding mode (Super+r, the template's resize): the state file says mode resize and its name and Esc, the key that leaves it, stand in the room the status leaves, its end three cells before the status, a glyph a cell, in the attention color, as plain text; it is no target, every target is where it was, and the room kept for the pad's windows ends one cell before the name",
       (s.brief(), s.apps(), saw))
    d.shot("states-mode")
    d.key("Escape")
    s = d.until(lambda s: not s.mode, "the default mode again")
    good, saw = mode(False, status)
    ok(good and s.rects() == base and s.apps() == (run_end + cell, status - 3 * cell - run_end - cell),
       "back in the default mode the name is gone, and the pad's room runs up to three cells before the status again", (s.brief(), s.apps(), saw))
    # a screen at rest: the workspace it shows has the rest name, as the idle screen's has; a name that only begins
    # with it is a workspace as any other
    pid, inset, near_ = d.bar_pid(), high // 9, RESTS + "r"
    area = lambda key: next(((w["rect"]["x"], w["rect"]["y"], w["rect"]["width"], w["rect"]["height"]) for w in d.ask("get_workspaces") if key in (w["name"], w["num"])), None)   # noqa: E731  a workspace's rectangle, by its name or its number
    drawn_at = lambda t: seen(lambda: (lambda b: (b == (t.x, inset, t.w, high - 2 * inset), b))(plate_reads(d, d.strip(), t)[0]))   # noqa: E731  the plate, on the screen
    d.sway("workspace", near_)
    on_it = d.until(lambda s: not s.resting and "visible" in s.find("workspace:" + near_).flags, "the workspace named %s shown, the bar there" % near_)
    good, saw = drawn_at(on_it.find("workspace:" + near_))
    under = settle(lambda: area(near_) == (0, high, W, H - high), 5)
    ok(good and under and not stays(base, on_it.rects()) and d.bar_pid() == pid,
       "a workspace named %s is not the rest one: the bar stays, its plate on that workspace's place, and the windows' area begins under it" % near_, (saw, area(near_), on_it.brief()))
    d.shell("bar", "keys")
    d.until(lambda s: s.focused() == "menu", "the keys on the bar")
    d.sway("workspace", RESTS)
    gone = d.until(lambda s: s.resting == [OUT] and not s.outputs, "the screen at rest in the state file")
    whole = settle(lambda: area(RESTS) == (0, 0, W, H), 5)
    good, saw = no_bar(d)
    ok(whole and good and gone.status == "ok" and d.bar_pid() == pid,
       "a screen at rest (the workspace named %s, the bar's BAR_REST): the state file names the screen at rest and no bar on it, the workspace's rectangle is the whole screen, no room kept, and nothing is drawn where the bar was; the same process" % RESTS,
       (area(RESTS), saw, gone.brief(), pid, d.bar_pid()))
    d.shot("states-rest")
    d.sway("workspace", "number", "1")
    back = d.until(d.at_rest, "the bar back on workspace 1 as it was, no key on it")
    good, saw = drawn_at(back.plate())
    under = settle(lambda: area(1) == (0, high, W, H - high), 5)
    ok(back.rects() == base and good and under and d.bar_pid() == pid,
       "workspace 1 shown again: the bar is back as it was, every target in its rectangle, the plate drawn in its place, the windows' area under it; the keys it had went back when it left, and no target has them",
       (moved(base, back.rects()), saw, area(1), back.brief()))
    # a bar started while its screen rests, as its keeper starts one: none there either, until another workspace is shown
    d.sway("workspace", RESTS)
    d.until(lambda s: s.resting == [OUT] and not s.outputs, "the screen at rest again")
    d.end_bar()
    started = d.shell("bar", "start")
    again = d.until(lambda s: s.status == "ok" and s.resting == [OUT] and not s.outputs, "a bar started on the screen at rest, its first line read", 30)
    good, saw = no_bar(d)
    now = d.bar_pid()
    ok(started.returncode == 0 and now not in (None, pid) and good and area(RESTS) == (0, 0, W, H),
       "a bar started while its screen rests draws none there: another process, its status read, and the state file names the screen at rest, no room is kept, nothing is drawn",
       (started.said, pid, now, saw, area(RESTS), again.brief()))
    d.sway("workspace", "number", "1")
    back = d.until(d.at_rest, "the new bar on workspace 1")
    good, saw = drawn_at(back.plate())
    ok(back.rects() == base and good and d.bar_pid() == now, "and its bar comes with workspace 1: every target in its rectangle, the plate drawn; the same process", (moved(base, back.rects()), saw, now, d.bar_pid()))


def tones_at_rest(d, s):
    """The bar at rest, as the screen has it: every pixel past the menu lies between the ground and the text's
    color or the dim one, or, in the plate's box, the accent; and the text itself reads as the palette has it."""
    cell, high, ground, tones = d.cell, d.high, d.ground, d.tones
    plate, x0 = s.plate(), MARK
    box = (plate.x - x0, high // 9, plate.w, high - 2 * (high // 9))

    def read():
        strip = d.strip()
        only, stray = census(strip.part(x0, 0, strip.w - x0, high), ground, tones)
        accent = inside(only["accent"], [box])
        clock = place(strip, s.find("time.text")).reach(ground, tones["text"])
        dim = place(strip, s.find("workspace:3")).reach(ground, tones["dim"])
        saw = {"accent off the plate": accent[:4], "red": only["alert"][:4], "attention": only["attention"][:4], "of no tone": stray[:4],
               "text": len(only["text"]), "dim": len(only["dim"]), "accent": len(only["accent"]), "the time": clock, "an empty place": dim}
        return (not accent and not only["alert"] and not only["attention"] and not stray and only["text"] and only["dim"] and only["accent"]
                and clock[0] and clock[1] >= 0.97 and dim[0] and dim[1] >= 0.5), saw
    good, saw = seen(read)
    ok(good, "the %s palette on the screen, the bar at rest: every pixel past the menu is the text's color, the dim one or, on the plate alone, the accent, each thinned by the ground; no red, no attention color, no other color"
       % d.pal["name"], saw)
    ratio = contrast(tones["text"], ground)
    ok(saw["the time"][0] and saw["the time"][1] >= 0.97 and ratio >= 4.5, "on the screen the time's strongest ink is the text's color itself, #%02x%02x%02x on #%02x%02x%02x: %.1f to 1" % (tones["text"] + ground + (ratio,)), saw)


def contrasts(d):
    """The proof's palette in use: the text on the ground and on a chip, the label on the plate, the tones that
    are signs and lines, and a dim part on a chip, raised."""
    pal, ground, tones = d.pal, d.ground, d.tones
    lit = rgb(d.line()[0].get("lit", "000000"))
    text = collections.OrderedDict((("the text on the ground", (tones["text"], ground)), ("the text on a chip, the lit tone", (tones["text"], lit)),
                                    ("the plate's label, the ground's color on the accent", (ground, tones["accent"]))))
    marks = collections.OrderedDict((("the dim tone", (tones["dim"], ground)), ("the accent's line", (tones["accent"], ground)),
                                     ("the red", (tones["alert"], ground)), ("the attention color", (tones["attention"], ground))))
    ratios = collections.OrderedDict((k, round(contrast(*v), 2)) for k, v in list(text.items()) + list(marks.items()))
    ok(all(ratios[k] >= 4.5 for k in text) and all(ratios[k] >= 3 for k in marks),
       "the %s palette is the proof's own, never a theme of the machine's: its text reads at 4.5 to 1 or more on the ground, on a chip and on the plate (%s), and its signs' and lines' tones at 3 or more on the ground (%s)"
       % (pal["name"], ", ".join("%.1f" % ratios[k] for k in text), ", ".join("%.1f" % ratios[k] for k in marks)), ratios)
    at_rest, on_chip = contrast(tones["dim"], ground), contrast(raised(d), lit)
    ok(on_chip >= at_rest, "a dim part on a chip is raised halfway to the text's color: it reads at %.1f to 1 on the lit tone, no worse than the dim tone on the ground, %.1f" % (on_chip, at_rest),
       (on_chip, at_rest, lit))


def accessibility(d):
    enter("accessibility", "the tones, contrast, the pointer's chip, the keys' line and order, names, no motion")
    s = d.rest()
    cell, high, ground, tones = d.cell, d.high, d.ground, d.tones
    inset, half, plate, mark = high // 9, cell // 2, s.plate(), s.find("menu")
    contrasts(d)
    tones_at_rest(d, s)
    rest_strip = d.strip()
    plate_run = (plate.x, plate.w, tones["accent"])
    ok(rest_strip.runs(inset, ground) == [plate_run] and rest_strip.runs(high - inset - 1, ground) == [plate_run],
       "at rest nothing is lit: on the first and the last row of the plate's box the plate alone stands", (rest_strip.runs(inset, ground), rest_strip.runs(high - inset - 1, ground)))
    # under the pointer
    lit = rgb(d.line()[0].get("lit", "000000"))
    signs = [t for t in s.targets() if t.id.endswith(".name")]
    others = [s.find(i) for i in ("volume.gauge", "volume.pct", "keyboard.text", "battery.text", "time.text", "workspace:2", "workspace:3")]
    sizes, off = {}, []
    for t in signs + others:
        own = raised(d) if "empty" in t.flags else tones["text"]   # at rest every part is well; a place with no workspace is dim
        pad = 0 if t.kind in ("workspace","menu") else half
        d.over(t)

        def chip(t=t, own=own, pad=pad):
            strip = d.strip()
            box, inked = chip_reads(d, strip, t, lit, own)
            alone = sorted(strip.runs(inset, ground)) == sorted([plate_run, (t.x - pad, t.w + 2 * pad, lit)])
            if t.id == "volume.gauge":   # its cells keep their tones on the chip: the full ones the text's, the light ones dim
                full_, dim = strip.part(t.x, inset, 2 * cell, high - 2 * inset).reach(lit, tones["text"]), strip.part(t.x + 2 * cell, inset, 3 * cell, high - 2 * inset).reach(lit, tones["dim"])
                inked = full_[0] and full_[1] >= 0.5 and dim[0] and dim[1] >= 0.5
            return box == (t.x - pad, inset, t.w + 2 * pad, high - 2 * inset) and inked and alone, (box, inked, alone)
        good, saw = seen(chip)
        sizes[t.id] = saw[0][2:]
        if not good:
            off.append((t.id, saw))
    ok(not [o for o in off if o[0].endswith(".name")] and {sizes[t.id] for t in signs} == {(3 * cell, high - 2 * inset)} and len(signs) >= 7,
       "under the pointer every sign stands on a chip of the same size, %d by %d: its icon's two cells and half a cell at each side, the plate's height, filled with the look's lit tone, the icon on it still in its own color"
       % (3 * cell, high - 2 * inset), (off, {t.id: sizes[t.id] for t in signs}))
    ok(not [o for o in off if not o[0].endswith(".name")] and sizes["volume.gauge"] == (6 * cell, high - 2 * inset) and sizes["volume.pct"] == (4 * cell, high - 2 * inset) and sizes["time.text"] == (6 * cell, high - 2 * inset)
       and sizes["workspace:2"] == sizes["workspace:3"] == (3 * cell, high - 2 * inset),
       "a gauge, a number and a text too, each as wide as it is drawn and half a cell at each side, in its own color, a gauge's light cells still dim; a place's chip is its own three cells and no wider, an empty place's glyphs raised halfway to the text's color; and each part lights alone: with the pointer on one, only its chip and the plate stand on the box's first row",
       (off, sizes))
    d.shot("accessibility-chip")
    d.over(plate)
    left = s.parts()[0].x   # the menu and the run: the status has the time, which changes by itself
    good, saw = seen(lambda: (lambda strip: (strip.part(0, 0, left, high).data == rest_strip.part(0, 0, left, high).data and strip.runs(inset, ground) == [plate_run], strip.runs(inset, ground)))(d.strip()))
    ok(good, "the plate does not change under the pointer: the menu and the run are the pixels they are at rest, and nothing is lit", saw)
    d.over(mark)
    good, saw = seen(lambda: (lambda strip: (strip.box(mark.x + 1, inset, lit) == (mark.x, inset, mark.w, high - 2 * inset), strip.box(mark.x + 1, inset, lit)))(d.strip()))
    ok(good, "the menu stands on a chip of the lit tone too, its full hit width above the hamburger strokes", saw)
    d.away()
    # the keys' order, and their line
    d.shell("bar", "keys")
    s = d.until(lambda s: s.focused() == "menu", "the keys on the bar")
    order, visual, went, lines = s.ids(), [t.id for t in sorted(s.targets(), key=lambda t: t.x)], [], {}
    for _ in order:
        was = s.focused()
        d.key("Tab")
        s = d.until(lambda s: s.focused() not in (None, was), "Tab to move the keys on from %s" % was, 5)
        went.append(s.focused())
        if s.focused() in ("workspace:1", "workspace:2", "volume.name", "volume.gauge", "time.text", "menu"):
            lines[s.focused()] = seen(lambda t=s.find(s.focused()): line_reads(d, d.strip(), t, plate), 3)
        if s.focused() == "volume.gauge":
            d.shot("accessibility-keys")
    ok(order == visual and went == visual[1:] + visual[:1] and len(set(went)) == len(visual),
       "the keys: Tab goes through all %d targets, each once, left to right as they stand, and comes round to the menu" % len(visual), (went, visual))
    ok(len(lines) == 6 and all(good for good, _ in lines.values()),
       "the keys' line: under the part that has the keys, 2 px of the accent in the last rows of the plate's box, the part's width and half a cell at each side, a place's own three cells; on the plate, 2 px of the ground's color across it, 2 px above its foot; read under the menu, a place, a sign, a gauge and the time, and on the plate",
       {k: v for k, v in lines.items() if not v[0]} or lines)
    only, _ = census(d.strip(), ground, tones)
    thick = max((cell + 2) // 5, 1)
    foot = inside(only["accent"], [(plate.x, inset, plate.w, high - 2 * inset), (mark.x, high - inset - thick, mark.w, thick)])
    ok(not foot, "with the keys on the bar the accent is the plate and the keys' line, and nowhere else", foot[:6])
    d.key("Tab", shift=True)
    s = d.until(lambda s: s.focused() == visual[-1], "Shift+Tab to go back, from the menu round to the last target", 5)
    d.key("Escape")
    d.until(lambda s: not s.focused(), "Escape to give the keyboard back")
    ok(True, "the keys: Shift+Tab goes back, round to the last one")
    # no motion
    d.away()

    def still():
        if time.localtime().tm_sec > 55:   # the clock's own change of minute is not motion
            time.sleep(61 - time.localtime().tm_sec)
        one = d.strip().data
        time.sleep(1)
        return one == d.strip().data, None
    good, _ = seen(still, 8)
    ok(good, "no motion at rest: two captures of the bar a second apart, with nothing touched, are the same pixels")


def names(d):
    """Every control in every state the proof saw: a name, an id, a kind and a state of the bar's own; a sign its icon's two cells."""
    global gate
    gate = "accessibility"
    lines, bad, wide, signs = 0, [], [], 0
    for text in d.seen:
        s = State(text)
        bad += s.odd[:1]
        for strip in s.outputs.values():
            for t in strip.targets:
                lines += 1
                if not (t.name.strip() and t.id and t.kind in KINDS and t.state in STATES and t.flags <= FLAGS and (t.y, t.h) == (0, strip.height)
                        and re.fullmatch(r"menu|more|workspace:.+|(%s)\.(name|gauge|pct|text)" % "|".join(MODULES), t.id)):
                    bad.append((t.id, t.kind, t.state, sorted(t.flags), t.name))
                if t.id.endswith(".name"):
                    signs += 1
                    if t.w != 2 * d.cell:
                        wide.append((t.id, t.state, t.w))
    ok(lines and not bad, "names: in the %d states the bar wrote here, each of its %d target lines has an id, a name that is not empty, a kind, a state and flags of the bar's own, and the bar's whole height"
       % (len(d.seen), lines), bad[:6])
    gate = "geometry"
    ok(signs and not wide, "in each of those states a sign is an icon in two cells, whatever its module's state: %d sign lines" % signs, wide[:6])
    gate = "identity"
    if shutil.which("fc-list"):
        fonts = lambda *ask: subprocess.run(["fc-list", *ask, "family"], env=d.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20).stdout.strip()   # noqa: E731
        lacking = ["U+%04X" % ord(c) for c in sorted(d.signs) if not fonts(":charset=%x" % ord(c))]
        ok(not lacking and len(d.signs) >= 8,
           "real glyphs: a font here holds every glyph the bar drew, the three families' pairs, the dots and the warning (%d of them), so none is a missing-glyph box; the signs are icons, and need no font" % len(d.signs), lacking)
    else:
        print("  skip identity: no fc-list here: which font holds each sign is not asked", flush=True)


def geometry(d):
    enter("geometry", "the spec's numbers, no shift, a bar short of width, the bottom, two screens")
    s = d.rest()
    base, strip_, env = s.rects(), s.bar(), d.bar_env()
    cell, high, ground, tones = d.cell, d.high, d.ground, d.tones
    inset = high // 9
    mark, plate, spaces, parts = s.find("menu"), s.plate(), s.spaces(), s.parts()
    run_end = spaces[-1].x + spaces[-1].w
    ok((strip_.height, strip_.scale, strip_.edge, mark.rect, cell, inset) == (BAR, 1, "top", (0, 0, MARK, BAR), CELL, 4) and env.get("BAR_FONT", "").endswith(" 12")
       and round(TEXT * 2.25) == BAR and round(TEXT * 1.5) + 2 * CELL == MARK,
       "the state file, at 16 px text (12 points): the bar is %d px high, a cell, the font's 0, is %d px, the menu %d px wide including the edge" % (BAR, CELL, MARK),
       (strip_.height, mark.rect, env.get("BAR_FONT"), cell))
    ok(spaces[0].x == mark.x + mark.w == 44 and [t.rect for t in spaces] == [(44 + 30 * i, 0, 30, BAR) for i in range(10)] and plate.rect == (44, 0, 30, BAR) and run_end == 344
       and run_end - (mark.x + mark.w) == 300,
       "the run: from 44 px, ten places of 30 px with none between, the plate one of them, 300 px in all", [t.rect for t in spaces])
    room = (run_end + cell, parts[0].x - 3 * cell - run_end - cell)
    ok(s.apps() == room and "\noutput\t%s\t%d\t%d\ttop\t1\napps\t%s\t%d\t%d\ntarget\t" % ((OUT, W, BAR, OUT) + room) in s.text,
       "the room for the pad's windows: the apps line, the one after the output's, names it from one cell after the run, %d px, up to three cells before the status, %d px wide" % room,
       (s.apps(), room, s.text[:160]))
    area = next(w["rect"] for w in d.ask("get_workspaces") if w["num"] == 1)
    win = d.node(d.windows[0].pid)["rect"]

    def rows():
        shot = d.grab(0, 0, W, BAR + 12)
        column = shot.fall((run_end + parts[0].x) // 2, 0, ground)
        box, _, cols = plate_reads(d, shot.part(0, 0, W, BAR), plate)
        room = shot.part(plate.x - cell, 0, cell, BAR).colors() == {ground}
        return column == (0, BAR) and box == (44, 4, 30, 28) and room, (column, box, room)
    good, saw = seen(rows)
    ok(good and (area["x"], area["y"], area["width"], area["height"]) == (0, BAR, W, H - BAR) and win["y"] == BAR,
       "the screen: the bar's ground is %d rows at the top, and the windows' area begins under it; the plate is 30 by 28 px, 4 px from the bar's top and bottom, over its place's three cells, a cell of bare ground before the run" % BAR, (saw, area, win))
    line = d.line()
    want, gone, grips = plan(line, s.levels, W, run_end, OVERFLOW.split(), cell)
    ok([(t.id, t.x, t.w) for t in parts] == want and not gone and not strip_.dropped,
       "the status stands as the spec lays it from the line's facts: every part in its cells, counted from the right edge", (moved(dict((i, (x, w)) for i, x, w in want), dict((t.id, (t.x, t.w)) for t in parts)), gone))
    at = {t.id: t for t in parts}
    icon = 2 * cell   # a sign is an icon, in two cells
    gaps = {"out's sign to its gauge": at["volume.gauge"].x - at["volume.name"].x - icon, "its gauge to its number": at["volume.pct"].x - at["volume.gauge"].x - 5 * cell,
            "the keyboard's sign to its layout": at["keyboard.text"].x - at["keyboard.name"].x - icon, "the battery's sign to its number": at["battery.text"].x - at["battery.name"].x - icon,
            "the wire to bluetooth": at["bluetooth.name"].x - at["wired.name"].x - icon,
            "bluetooth to wifi": at["wifi.name"].x - at["bluetooth.name"].x - icon, "the mic to out": at["volume.name"].x - at["microphone.name"].x - icon,
            "the keyboard to the battery": at["battery.name"].x - at["keyboard.text"].x - 2 * cell, "wifi to the mic": at["microphone.name"].x - at["wifi.name"].x - icon,
            "out's number to the keyboard": at["keyboard.name"].x - at["volume.pct"].x - 3 * cell, "the battery to the time": at["time.text"].x - at["battery.text"].x - 4 * cell,
            "the time to the flag": at["notifications.name"].x - at["time.text"].x - 5 * cell, "the flag's cells to the edge": W - at["notifications.name"].x - icon - cell - 2 * cell}
    ok(gaps == {"out's sign to its gauge": cell, "its gauge to its number": cell, "the keyboard's sign to its layout": cell, "the battery's sign to its number": cell,
                "the wire to bluetooth": 2 * cell, "bluetooth to wifi": 2 * cell, "the mic to out": 2 * cell, "the keyboard to the battery": 2 * cell,
                "wifi to the mic": 3 * cell, "out's number to the keyboard": 3 * cell, "the battery to the time": 2 * cell,
                "the time to the flag": 2 * cell, "the flag's cells to the edge": cell}
       and at["volume.gauge"].w == 5 * cell and at["volume.pct"].w == 3 * cell and at["time.text"].w == 5 * cell and {at[i].w for i in at if i.endswith(".name")} == {icon},
       "the gaps: one cell between a module's parts, two between the modules of a group, the keyboard, the battery, the time and the flag of the time's; three between groups; one cell of room at the edge; "
       "a sign's icon two cells, a gauge five, a number its two digits and the percent sign, from the left of its three cells",
       gaps)
    xs = [at[i].x - 3 * cell // 2 for i in ("wired.name", "microphone.name", "keyboard.name")]   # each group's first module: the network, the sound, the time

    def grip_lines():
        shot = d.strip()
        got = [shot.part(x, 0, 1, high).colors() for x in xs]
        return all(colors == {ground} for colors in got), got
    good, saw = seen(grip_lines)
    ok(good and grips == xs, "no persistent group dividers", (saw, grips, xs))
    # no shift
    kept, shots = collections.OrderedDict(), {}
    slot = (at["volume.gauge"].x + 6 * cell, 0, 3 * cell, high)
    for label, level, off, cells in (("40%", 40, False, 3), ("5%", 5, False, 2), ("100%", 100, False, 3), ("muted", 100, True, 0)):
        now = d.says(level, off)
        kept[label] = now.rects()
        got = {}

        def number():
            # read twice, 200 ms apart: a number that changes flows for 120 ms, its sign with its digits
            first = d.grab(*slot)
            time.sleep(0.2)
            got["img"] = d.grab(*slot)
            inked = [bool(got["img"].part(i * cell, 0, cell, high).ink(ground, 40)) for i in range(3)]
            return first.data == got["img"].data and inked == [True] * cells + [False] * (3 - cells) and (now.find("volume.pct").w if cells else 0) == cells * cell, inked
        good, saw = seen(number)
        shots[label] = got["img"] if good else None
    d.flag("down", True)
    kept["no device"] = d.told(lambda s: s.find("volume.name").state == "missing", "out to say missing").rects()
    d.flag("down", False)
    d.machine("class/net/eth0/carrier", "0\n")
    kept["the wire down"] = d.told(lambda s: s.find("wired.name").state == "wrong" and s.find("volume.name").state == "muted", "the wire to say wrong").rects()
    s = d.rest()
    moves = {k: stays(base, r) for k, r in kept.items()}
    ok(not any(moves.values()) and len(kept) == 6,
       "no shift: every target that stays is in the same rectangle at 40%, 5%, 100%, muted, with no sound device and with the wire down; a number's left edge stays",
       {k: v for k, v in moves.items() if v})
    same = all(shots.values()) and {"the sign after one digit and after two": shots["5%"].part(cell, 0, cell, high).data == shots["40%"].part(2 * cell, 0, cell, high).data,
                                    "100's last two digits": shots["100%"].part(2 * cell, 0, cell, high).data == shots["100%"].part(cell, 0, cell, high).data,
                                    "no sign at 100": shots["100%"].part(2 * cell, 0, cell, high).data != shots["40%"].part(2 * cell, 0, cell, high).data}
    ok(same and all(same.values()),
       "no shift on the screen: the digits from the left of the three cells, the percent sign right after them, at 5% in the second cell and at 40% in the third; at 100 the third cell is a 0 and the sign gives way; muted, the three cells are empty",
       ({k: bool(v) for k, v in shots.items()}, same))
    # a workspace outside 1 to 10
    d.sway("workspace", "number", "23")
    far_ = d.until(lambda s: s.find("workspace:23") and "visible" in s.find("workspace:23").flags, "workspace 23 shown")
    extra = far_.find("workspace:23")
    good, saw = seen(lambda: (lambda r: (r[0] == (extra.x, inset, 3 * cell, high - 2 * inset) and r[1] and label_stands(r[2], cell), r[:2]))(plate_reads(d, d.strip(), extra)))
    ok(good and [t.id for t in far_.spaces()] == [t.id for t in spaces] + ["workspace:23"] and extra.rect == (run_end, 0, 3 * cell, high) and extra.name in d.space_names(23)
       and not stays(base, far_.rects()),
       "a workspace outside 1 to 10 gets a place after the tenth: 23 is the eleventh, three cells, the plate while it is shown; no place has moved, and the status has not", (saw, far_.brief()))
    d.sway("workspace", "number", "1")
    d.until(lambda s: not s.find("workspace:23") and "visible" in s.find("workspace:1").flags, "workspace 1 shown again, and no place for 23")
    # a bar short of width: the config pins three levels, so there are numbers and gauges to give up
    pid = d.bar_pid()
    d.configure("BAR_PINS=volume microphone wifi\n")
    pinned = d.told(lambda s: s.find("microphone.gauge") and s.find("wifi.pct") and s.find("volume.pct"), "three levels pinned by the config")
    line = d.line()
    want, gone, _ = plan(line, pinned.levels, W, run_end, OVERFLOW.split(), cell)
    ok([(t.id, t.x, t.w) for t in pinned.parts()] == want and not gone and pinned.find("wifi.gauge").kind == "open" and pinned.find("microphone.gauge").kind == "level" and d.bar_pid() == pid,
       "pins honoured: BAR_PINS=volume microphone wifi in the config, and the next line puts a gauge and a number beside each of the three; the wifi's, a reading, opens its section; the same process", pinned.brief())
    plans = collections.OrderedDict((w, plan(line, pinned.levels, w, run_end, OVERFLOW.split(), cell)) for w in range(W, 20 * cell, -cell))
    def first(test):
        return next((w for w, p in plans.items() if test(p[1])), None)
    steps = (("the gauges go first, all of them, and nothing else", first(lambda g: g and all(i.endswith(".gauge") for i in g))),
             ("then the numbers, all of them, and still no module", first(lambda g: any(i.endswith(".pct") for i in g) and all("." in i for i in g))),
             ("then whole modules, the ones the config's order does not name first, from the left, and three dots stand for them", first(lambda g: len([i for i in g if "." not in i]) == 3)),
             ("at the narrowest every module that may leave has left: the workspaces and the time's group stay, with the dots", first(lambda g: len([i for i in g if "." not in i]) == 7)))
    orders = []
    for words, width in steps:
        want, gone, hair = plans.get(width, ([], [], None))
        d.sway("output", OUT, "mode", "%dx%d" % (width or W, H))
        d.layout()
        now = settle(lambda: (lambda s: s and s.bar() and s.bar().width == width and s.bar().dropped == gone and s)(d.state()), 8) or d.state()
        orders.append(gone)
        ok(width and now.bar().width == width and now.bar().dropped == gone and [(t.id, t.x, t.w) for t in now.parts()] == want and now.rects().get("menu") == base["menu"]
           and [t.rect for t in now.spaces()] == [t.rect for t in spaces] and (not want or min(x for _, x, _ in want) >= run_end + 3 * cell),
           "a bar %s px wide: %s (%s)" % (width, words, " ".join(gone)), (gone, now.brief()))
    ok(all(steps[i][1] and steps[i][1] > steps[i + 1][1] for i in range(3)) and orders[0] == ["wifi.gauge", "microphone.gauge", "volume.gauge"] and orders[1] == orders[0] + ["wifi.pct", "microphone.pct", "volume.pct"]
       and orders[2] == orders[1] + ["wired", "bluetooth", "keyboard"] and orders[3] == orders[1] + ["wired", "bluetooth", "keyboard", "wifi", "microphone", "volume", "battery"],
       "the order is the spec's and the config's (BAR_OVERFLOW=%s): gauges, numbers, then wired and bluetooth, which it does not name, then keyboard, wifi, microphone, volume and battery" % OVERFLOW, (steps, orders))
    more, clock = now.find("more"), now.find("time.text")
    n = len(d.opened())

    def dots():
        shot = d.strip(width=now.bar().width)
        return bool(more) and place(shot, more).tone(ground, tones) == ["text"], None
    good, _ = seen(dots)
    if more:
        d.click(more.mid)
        d.until(lambda s: s.focused() == "more", "More takes the keys")
        d.shot("geometry-narrow")
        d.key("Escape")
        d.until(lambda s: s.focused() == "more", "More keeps focus on Escape")
        d.key("Escape")
    ok(more and (more.kind, more.name, more.w, more.state) == ("open", "More", cell, "ok") and clock.x - more.x == 4 * cell and good and not d.opened()[n:],
       "More precedes Time and opens in place", (more and more.rect, d.opened()[n:]))
    d.sway("output", OUT, "mode", "%dx%d" % (W, H))
    d.layout()
    d.configure()
    s = d.told(lambda s: s.bar().width == W and not s.bar().dropped and s.rects() == base, "the bar %d px wide again, out alone pinned" % W)
    ok(d.bar_pid() == pid, "the screen wide again and the pins as they were: the whole line is back, every target where it was; the same process through it all", (pid, d.bar_pid()))
    # a window the keys placed, at the left half: after each move of the bar it stands at that half of the area the bar
    # leaves, whole (v0.150: before, no refit followed a move but the one the pad's strip of a moment asked for)
    kept = d.terminal("HALF")
    d.shell("desktop", "window", "left", str(d.node(kept.pid)["id"]))

    def half(seconds=8):
        """Whether the placed window stands at the left half of the first workspace's area: its box, its band with it,
        inside that half and less than a cell smaller each way (a terminal keeps whole cells: the shell's
        LAYOUT_PLACE_ROUND, 16 px). With what was read."""
        def read():
            n, a = d.node(kept.pid), next(w["rect"] for w in d.ask("get_workspaces") if w["num"] == 1)
            r, band = n["rect"], n.get("deco_rect", {}).get("height", 0)
            (x, y, w, h), (px, py, pw, ph) = (r["x"], r["y"] - band, r["width"], r["height"] + band), (a["x"], a["y"], a["width"] // 2, a["height"])
            good = px <= x and py <= y and x + w <= px + pw and y + h <= py + ph and pw - w < 16 and ph - h < 16
            return good, ((x, y, w, h), (px, py, pw, ph))
        return settle(lambda: (lambda b: b[0] and b)(read()), seconds) or read()
    good, saw = half()
    ok(good, "a window placed at the left half stands there, the area's whole height but a terminal's rounding to its cells", saw)
    # the bottom edge, by the verb
    said = d.shell("bar", "bottom")
    s = d.until(lambda s: s.bar().edge == "bottom" and s.status == "ok" and s.find("time.text"), "the bar at the bottom", 30)
    area = settle(lambda: next((w["rect"] for w in d.ask("get_workspaces") if w["num"] == 1 and H - (w["rect"]["y"] + w["rect"]["height"]) - w["rect"]["x"] == BAR), None), 5) \
        or next(w["rect"] for w in d.ask("get_workspaces") if w["num"] == 1)
    win = d.node(d.windows[0].pid)["rect"]
    ok(said.returncode == 0 and s.rects() == base and H - (area["y"] + area["height"]) - area["x"] == BAR and area["y"] == area["x"] and win["y"] + win["height"] <= H - BAR
       and d.bar_pid() != pid,
       "spark-shell bar bottom: the bar is started again there, through sway; the state file says bottom, every target at the same place along it; the windows' area ends %d px over the screen's edge and a tiled window's rect with it, clear of the bar" % BAR,
       (said.said[-200:], s.bar().edge, moved(base, s.rects()), area, win))
    low, saw = menu_seen(d, mark.x, H - BAR)
    up, _ = menu_seen(d, mark.x, 0, False)
    good, box = seen(lambda: (lambda b: (b == (plate.x, inset, plate.w, high - 2 * inset), b))(plate_reads(d, d.strip((0, H - BAR)), plate)[0]))
    ok(low and up and good, "on the screen the menu stands in the bottom %d rows, and no longer at the top; the plate is in its box there too" % BAR, (saw, box))
    d.shot("geometry-bottom")
    good, saw = half()
    ok(good, "the bar at the bottom: the placed window stands at the left half of the area the bar leaves it, whole", saw)
    said = d.shell("bar", "top")
    s = d.until(lambda s: s.bar().edge == "top" and s.status == "ok" and s.find("time.text"), "the bar at the top again", 30)
    area = settle(lambda: next((w["rect"] for w in d.ask("get_workspaces") if w["num"] == 1 and w["rect"]["y"] - w["rect"]["x"] == BAR), None), 5) \
        or next(w["rect"] for w in d.ask("get_workspaces") if w["num"] == 1)
    ok(said.returncode == 0 and s.rects() == base and area["y"] - area["x"] == BAR and H - (area["y"] + area["height"]) == area["x"],
       "spark-shell bar top: back at the top, the windows' area %d px under the screen's edge again" % BAR, (said.said[-200:], moved(base, s.rects()), area))
    good, saw = half()
    ok(good, "and the placed window is at its half of that area again, whole", saw)
    kept.terminate()
    wait_for(lambda: not d.node(kept.pid), "the placed window gone")
    # the bar dragged by its own ground, where no target is: let go in the screen's other half, it stands at that edge;
    # while it is held with the pointer in that half, a line at that edge says so
    bare = (run_end + parts[0].x) // 2   # the middle of the room between the workspaces and the status
    sign = s.find("volume.name")

    def drag(start, end, held=None):
        """A press of the left button at row `start` of the bare column, the pointer moved 8 px and on to row `end`, let go
        there. What `held` reads of the screen first, the button still down, is given back."""
        d.move(bare, start)
        d.button(True)
        try:
            d.move(bare, start + (8 if end > start else -8))
            d.move(bare, end)
            return held and held()
        finally:
            d.button(False)
    def guide(edge):
        """The line that says where a dragged bar would land, as the screen has it at an edge: (whether the three outermost
        rows are the accent from side to side and the row beside them has none of it, whether none of the four has any)."""
        rows = d.grab(0, 0 if edge == "top" else H - 4, W, 4)
        line, beside = (rows.part(0, 0, W, 3), rows.part(0, 3, W, 1)) if edge == "top" else (rows.part(0, 1, W, 3), rows.part(0, 0, W, 1))
        lit = [{near(c, tones["accent"]) for c in piece.colors()} for piece in (line, beside)]
        return lit == [{True}, {False}], lit == [{False}, {False}]
    def lined(edge, there=True, seconds=5):
        """Whether the screen comes to show the line at an edge, or with `there` false none of it: the line follows the pointer by a moment."""
        return seen(lambda: (guide(edge)[not there], None), seconds)[0]
    def moves():
        """The spark-shell runs that move the bar, by their words: a drop's, or a helper one left."""
        return [" ".join(cmdline(p)[-2:]) for p in d.ours() if cmdline(p)[-2:] in (["bar", "top"], ["bar", "bottom"])]
    # the two moves above each leave a helper under the move's own words for two seconds (the refits a moved bar asks
    # for): gone before the drag, so a run found after it is one the drop asked for
    settle(lambda: not moves(), 10)
    pid, was = d.bar_pid(), d.conf("BAR_POSITION")
    # held a second before it is let go, the accent looked for at the other edge all the while; and the bar's copy
    # under the pointer, its top as far above it as the press was into the bar (v0.151)
    held_at = H // 2 - 2 * high
    copy_y = held_at - high // 2

    def held_in_its_half():
        copied = menu_seen(d, mark.x, copy_y)
        d.shot("geometry-dragged-copy")
        return copied, seen(lambda: (not guide("bottom")[1], None), 1)[0]
    (copied, copy_saw), lit = drag(high // 2, held_at, held_in_its_half)
    # two clicks after it, each answered: the shell has read by now whatever the drop sent
    d.click(sign.mid)
    d.until(lambda s: s.named("volume.name") == tl("output muted"), "out muted by a click after the drop")
    d.click(sign.mid)
    s = d.until(lambda s: s.named("volume.name") == tl("output %s%%", "40"), "out unmuted")
    moving = moves()
    ok(not any(t.x <= bare < t.x + t.w for t in s.targets()) and d.bar_pid() == pid and s.bar().edge == "top" and d.conf("BAR_POSITION") == was and not moving
       and s.rects() == base,
       "the bar pressed on its own ground, where no target is, dragged down and let go in the screen's upper half stays: the same process at the top, the config's BAR_POSITION as it was, and spark-shell was asked nothing",
       (pid, d.bar_pid(), s.bar().edge, was, d.conf("BAR_POSITION"), moving))
    ok(not lit, "held there for a second before it was let go, the pointer in the bar's own half of the screen, no line showed: none of the screen's last four rows had the accent in it")
    gone, gone_saw = menu_seen(d, mark.x, copy_y, False)
    ok(copied and gone,
       "while it was held there a copy of the bar followed the pointer, as a dragged pad does: its top stood %d rows down, the menu on it, the copy's top as far over the pointer as the press was into the bar; let go, the copy is gone" % copy_y,
       (copy_saw, gone_saw))
    d.away()

    def there_and_back():
        """Held in the lower half, back in the upper one, and down again: whether the line showed, went, and showed again."""
        down = lined("bottom")
        d.shot("geometry-guide")
        d.move(bare, H // 2 - 2 * high)
        gone = lined("bottom", False)
        d.move(bare, H * 3 // 4)
        return down, gone, lined("bottom")
    lines = drag(high // 2, H * 3 // 4, there_and_back)
    ok(lines == (True, True, True),
       "dragged the same way and held with the pointer in the screen's lower half, a line says where the bar would land: the screen's last three rows are the accent from side to side, and the row over them has none of it; "
       "the pointer back in the upper half, the button still down, the line goes; down again, it is back", lines)
    s = d.until(lambda s: s.bar().edge == "bottom" and s.status == "ok" and s.find("time.text"), "the bar at the bottom, dragged there", 30)
    low, saw = menu_seen(d, mark.x, H - BAR)
    lower = d.bar_pid()
    ok(d.conf("BAR_POSITION") == "bottom" and lower not in (None, pid) and d.bar_env().get("BAR_POSITION") == "bottom" and s.rects() == base and low,
       "dragged the same way and let go in the screen's lower half, the bar stands at the bottom: its click named bar reached spark-shell, which keeps BAR_POSITION=bottom in the config and started the bar again there; the state file says bottom, and the menu is drawn in the bottom %d rows" % BAR,
       (d.conf("BAR_POSITION"), pid, lower, s.bar().edge, moved(base, s.rects()), saw))
    left = lined("bottom", False, 1), lined("top", False, 1)
    ok(all(left), "let go there, the line is gone: none of the screen's last four rows, the bar's now, has the accent in it, and none of the first four, where no bar is", left)
    d.shot("geometry-dragged")
    above = drag(H - high // 2, H // 4, lambda: lined("top"))
    s = d.until(lambda s: s.bar().edge == "top" and s.status == "ok" and s.find("time.text"), "the bar at the top again, dragged there", 30)
    up, saw = menu_seen(d, mark.x, 0)
    ok(d.conf("BAR_POSITION") == "top" and d.bar_pid() not in (None, lower) and s.rects() == base and up,
       "and from the bottom, dragged up and let go in the upper half, it stands at the top again: BAR_POSITION=top, another process, the menu in the top rows", (d.conf("BAR_POSITION"), lower, d.bar_pid(), moved(base, s.rects()), saw))
    left = lined("top", False, 1), lined("bottom", False, 1)
    ok(above and all(left), "while it was held there the line was at the top: the screen's first three rows the accent from side to side, the row under them with none of it; let go, no line is left at either edge", (above, left))
    d.away()
    # two screens
    d.sway("create_output")
    s = d.until(lambda s: len(s.outputs) == 2 and all(b.targets and b.targets[-1].id == "notifications.name" for b in s.outputs.values()), "a bar on each of two screens", 15)
    outs = {o["name"]: o for o in d.layout()}
    other = next(name for name in s.outputs if name != OUT)
    theirs = next(w["num"] for w in d.ask("get_workspaces") if w["output"] == other)
    there, here, at_ = s.plate(other), s.plate(), outs[other]["rect"]
    ok(set(outs) == set(s.outputs) and all(s.bar(n).width == outs[n]["rect"]["width"] and s.bar(n).height == BAR and s.bar(n).edge == "top" for n in outs)
       and [t.id for t in s.spaces(other)] == [t.id for t in s.spaces()] == REST[1:11] and [t.id for t in s.parts(other)] == [t.id for t in s.parts()] == REST[11:]
       and s.rects() == base and here.id == "workspace:1" and here.flags == {"selected", "visible"} and there.id == "workspace:%d" % theirs and there.flags == {"visible"}
       and "empty" not in s.find(there.id).flags and [t.rect for t in s.spaces(other)] == [t.rect for t in s.spaces()] and [t.id for t in s.spaces(other) if "empty" not in t.flags] == [t.id for t in s.spaces() if "empty" not in t.flags],
       "two screens (swaymsg create_output): a bar on each, %d px, the menu, the ten places in the same cells and the same status on both; each has its own plate, on the workspace it shows, and the other screen's workspace is a full place; the first screen's bar has not moved" % BAR,
       s.brief())

    def second():
        shot = d.strip((at_["x"], at_["y"]), at_["width"])
        box, lies, cols = plate_reads(d, shot, there)
        good, off = run_reads(d, shot, s, other)
        mine = plate_reads(d, d.strip(width=W), here)[0]
        return box == (there.x, inset, 3 * cell, high - 2 * inset) and lies and label_stands(cols, cell) and good and mine == (here.x, inset, 3 * cell, high - 2 * inset), (box, lies, off, mine)
    good, saw = seen(second)
    logo, r = menu_seen(d, at_["x"] + mark.x, at_["y"])
    ok(good and logo, "on the second screen the menu is drawn too, the same pixels, its plate stands on its own workspace, %d, and the run around it is the pair; the first screen's plate is where it was" % theirs, (saw, r))
    d.sway("mode", "resize")
    s = d.until(lambda s: s.mode == "resize", "the binding mode in the state file")
    letters = len(glyphs(tl(s.mode) + " \u00b7 Esc"))
    good, saw = seen(lambda: (lambda found: (found == [["attention"]] * 2, found))(
        [d.grab(outs[n]["rect"]["x"] + min(t.x for t in s.parts(n)) - (4 + letters) * cell, outs[n]["rect"]["y"], letters * cell, high).tone(ground, tones) for n in (OUT, other)]))
    ok(good, "a binding mode stands on both screens' bars, its name's end three cells before the status", saw)
    d.shot("geometry-second-screen", other)
    d.sway("mode", "default")
    d.until(lambda s: not s.mode, "the default mode again")
    d.sway("focus", "output", other)
    d.shell("bar", "keys")
    s = d.until(lambda s: s.focused(other) == "menu", "the keys on the second screen's bar")
    sign = s.find("volume.name", other)
    d.key("Escape")
    d.until(lambda s: not s.focused(other), "Escape to give the keyboard back")
    d.click(at_["x"] + sign.mid, at_["y"] + high // 2)
    both_say = d.until(lambda s: s.named("volume.name", other) == tl("output muted") and s.named("volume.name") == tl("output muted"), "out muted by a click on the second screen's bar")
    ok(not s.focused(OUT) and d.muted("out"), "the keys go to the bar of the screen that has the focus, and a click on the second screen's bar acts: out is muted, and both bars say so", both_say.brief())
    d.click(at_["x"] + sign.mid, at_["y"] + high // 2)
    s = d.until(lambda s: s.named("volume.name") == tl("output %s%%", "40"), "out unmuted")
    # the second screen at rest, by its own rest workspace, as the idle screen names it; the first is not
    idle, second = "%s %s" % (RESTS, other), s.rects(other)
    area = lambda key: next((w["rect"] for w in d.ask("get_workspaces") if key in (w["name"], w["num"])), None)   # noqa: E731  a workspace's rectangle, by its name or its number
    mine = lambda: seen(lambda: (lambda b: (b == (here.x, inset, 3 * cell, high - 2 * inset), b))(plate_reads(d, d.strip(width=W), here)[0]))   # noqa: E731  the first screen's plate, on the screen
    d.sway("workspace", idle)
    alone = d.until(lambda s: s.resting == [other] and list(s.outputs) == [OUT], "the second screen at rest, the first not")
    whole = settle(lambda: area(idle) == at_, 5)
    bare, saw = no_bar(d, (at_["x"], at_["y"]), at_["width"])
    good, box = mine()
    ok(whole and bare and good and alone.rects() == base and alone.plate().id == here.id,
       "two screens, the second at rest (its workspace named %s): it alone has no bar, its workspace's rectangle the whole screen and nothing drawn where its bar was; the first screen's bar stands as it stood, its plate drawn" % idle,
       (area(idle), saw, box, alone.brief()))
    ok(not alone.find("workspace:" + idle) and [t.id for t in alone.spaces()] == REST[1:11],
       "the rest workspace has no place on the first screen's bar: its run is the ten places, as with one screen", alone.brief())
    # no surface of the bar's is left on the screen at rest, to take the pointer for the keys: the first bar has
    # the keys, the pointer travels on the second screen, and the keys stay
    d.sway("focus", "output", OUT)
    d.shell("bar", "keys")
    d.until(lambda s: s.focused() == "menu", "the keys on the first screen's bar")
    for step in (0, 7 * cell):
        d.move(at_["x"] + at_["width"] // 4 + step, at_["y"] + at_["height"] // 2)
    on = lambda ident: (lambda s: bool(s) and s.focused() == ident)(d.state())   # noqa: E731  the keys on that target now
    d.key("Right")
    if not settle(lambda: on("workspace:1"), 3) and on("menu"):
        d.key("Right")   # a key lost on the way, as focus() allows for: the keys are still on the bar, on the menu
    held = d.until(lambda s: s.focused() == "workspace:1", "Right to move the keys, after the pointer travelled on the screen at rest", 5)
    d.key("Escape")
    d.until(lambda s: not s.focused(), "Escape to give the keyboard back")
    ok(held.resting == [other], "while the first screen's bar has the keys the pointer moved %d px on the screen at rest gives no key back: nothing of the bar is there to hear it, and Right still moves the keys" % (7 * cell), held.brief())
    d.sway("focus", "output", other)
    d.sway("workspace", "number", str(theirs))
    both = d.until(lambda s: not s.resting and s.rects(other) == second and s.plate(other).id == there.id, "the second screen's bar back")
    under = settle(lambda: area(theirs) == dict(at_, y=at_["y"] + high, height=at_["height"] - high), 5)
    back, saw = seen(lambda: (lambda b: (b == (there.x, inset, 3 * cell, high - 2 * inset), b))(plate_reads(d, d.strip((at_["x"], at_["y"]), at_["width"]), there)[0]))
    ok(under and back and both.rects() == base, "its own workspace shown again, the second screen's bar is back as it was: every target in its rectangle, its plate drawn, the windows' area under it", (area(theirs), saw, both.brief()))
    d.sway("focus", "output", OUT)
    d.sway("output", other, "unplug")
    s = settle(lambda: (lambda s: s and len(s.outputs) == 1 and s)(d.state()), 8)
    if s:
        d.layout()
        ok(s.rects() == base, "the second screen unplugged: its bar is gone with it, and the first screen's stands as it stood", s.brief())
    else:
        note("this sway unplugs no screen: the second one stays for the rest of the proof")


def amid(colors, base, color, slack=4):
    """A piece of the screen against a color drawn over a base, whatever smooths its edges, gray or subpixel:
    (whether every pixel lies between the two a channel at a time, whether one at least is the color itself)."""
    low, top = [min(p, q) - slack for p, q in zip(base, color)], [max(p, q) + slack for p, q in zip(base, color)]
    return all(low[i] <= c[i] <= top[i] for c in colors for i in range(3)), any(near(c, color, 6) for c in colors)


def pad_reads(d, strip, x, cells, lit, sizes, on=None):
    """The pad on a bar's capture, from x: its grip, a line 1 px wide in the dim tone, half the bar's height, in the
    middle of its room and nothing else there; then a cell a window, each a square of the lit tone in its middle
    with a letter in the text's color (an app with no icon) and a count at its top right; the cell `on`, on a
    chip of the lit tone instead, the cell's width and the plate's height. -> (whether it is so, what was read)"""
    lead, tool, icon = sizes
    high, ground, dim, text = strip.h, d.ground, d.tones["dim"], d.tones["text"]
    inset, at, length = round(high / 9.0), x + lead // 2, high // 2
    grip = strip.fall(at, high // 2, dim), strip.run(at, high // 2, dim)
    room = all(strip.part(c, 0, 1, high).colors() == {ground} for c in range(x, x + lead) if c != at)
    good, saw = grip == (((high - length) // 2, length), (at, 1)) and room, collections.OrderedDict((("grip", grip), ("its room", room)))
    for i in range(cells):
        cx = x + lead + i * tool
        cell = strip.part(cx, 0, tool, high)
        # The count crosses the top of the square and chip. Measure their width at the bottom
        # and check the letter and its ground outside the corner occupied by the count.
        sx, sy = (tool - icon) // 2, (high - icon) // 2
        rect = (0, inset, tool, high - 2 * inset) if i == on else (sx, sy, icon, icon)
        left, top, width, height = rect
        box = strip.box(cx + left + 1, top + height - 1, lit)
        corner = (tool // 2, 0, tool - tool // 2, high // 2)
        badge = sum(near(c, d.tones["accent"], 24) for c in cell.part(*corner).pixels())
        paper = cell.part(*rect)
        # The count's backing disc reaches two pixels past the middle on Fedora. Read the
        # letter to its left and below it. The count and any ink outside the square are checked separately.
        below = corner[3] + 2 - top
        ink = paper.part(0, 0, corner[0] - 2 - left, below).colors() | paper.part(0, below, width, height - below).colors()
        lies, letter = amid(ink, lit, text)
        stray = sorted(inside(cell.ink(ground, 4), [rect, corner]))
        good = good and box == (cx + left, top, width, height) and lies and letter and not stray and badge >= 20
        saw[i] = (box, lies, letter, stray[:3], badge)
    return good, saw


def pad(d):
    """The pad on the bar: a window minimized through spark-shell starts spark-winpad, whose place is the bar by
    default: it stands in the room the bar's apps line names, on a surface of its own over the bar. Its lengths
    follow the text's size, as the pad counts them (component/winpad/src/pad.rs, Metrics): at 16 px a grip's room of
    20, a cell of 36, an icon of 24 and, off the bar, hide's room of 24."""
    enter("pad", "the pad's windows on the bar: its place, the chip, hidden and shown, dragged off the bar and back, a click")
    if not d.pad:
        note("the pad's checks did not run: SPARK_SHELL_WINPAD names no spark-winpad build")
        return
    s = d.rest()
    base, high, ground, tones, pal = s.rects(), d.high, d.ground, d.tones, d.pal
    lead, tool, icon, hide = (int(n * TEXT / 16.0 + 0.5) for n in (20, 36, 24, 24))
    sizes, row = (lead, tool, icon), lead + tool + 1 + hide   # row: the pad off the bar with one window, hide after a hairline
    x0, wide = s.apps()
    look = d.line()[0]
    lit, accent = rgb(look.get("lit", "000000")), tones["accent"]
    free = d.area()   # the windows' area with no pad
    gx, mid, cell0 = x0 + lead // 2, high // 2, x0 + lead + tool // 2   # the grip's line, the bar's middle row, the first cell's middle
    running = (d.bar_pid(), d.loop_pid())   # the bar and its status loop: the same ones say the pad's module as its place changes

    def shown(on=None):
        """The pad on the bar as the screen has it: its grip and one cell, the pointer on the cell or off it."""
        return seen(lambda: pad_reads(d, d.strip(), x0, 1, lit, sizes, on), 10)

    def bare():
        """Nothing of the pad on the bar: its grip's room and its first cell are the bar's ground."""
        return seen(lambda: (lambda colors: (colors == {ground}, sorted(colors)[:4]))(d.strip().part(x0, 0, lead + tool, high).colors()), 10)

    def hold(x, y, there):
        """The pointer moved to x, y with the button held, and a pixel aside and back until the screen says `there`: the
        surface a drag is drawn on comes a moment after the drag begins, and the pad follows the moves it hears then."""
        def read():
            d.move(x + 1, y)
            d.move(x, y)
            return there()
        return seen(read, 10)

    def lands(w):
        """A dragged pad that would dock at the bar's edge of the windows' area: the accent's line there, 3 px, from
        the room's start and w wide: the row it is docked."""
        def read():
            run = d.grab(0, high, W, 3).run(x0 + 1, 1, accent)
            return run == (x0, w), run
        return read

    def below():
        """The screen just under the bar, where a pad the bar held was once shown: around the room's start, a docked
        row wide and a cell high."""
        return d.grab(x0 - 2, high, row + 4, tool + 4)

    def held(before=None):
        """A dragged pad the bar holds, the pointer on the bar: it is shown on the bar itself, where it lands. On the
        screen's first 3 rows the accent's line, from the room's start and as wide as the pad, and no row more; under
        the line the pad as it stands there, its grip and its cell and nothing else (read with the line's rows the
        bar's ground); and under the bar the screen as `before` had it, to the pixel: nothing of the pad. With no
        `before`, a pad dragged from the strip it keeps under the bar: that strip is one color, empty."""
        def read():
            strip, under = d.strip(), below()
            line = [strip.run(x0 + 1, r, accent) for r in range(4)]
            data = bytearray(strip.data)
            for r in range(3):
                data[(r * strip.w + x0) * 3:(r * strip.w + x0 + lead + tool) * 3] = bytes(ground) * (lead + tool)
            good, saw = pad_reads(d, Img(strip.w, strip.h, bytes(data)), x0, 1, lit, sizes)
            if before is None:
                differ = len(under.colors()) - 1
            else:
                differ = sum(1 for p, q in zip(under.pixels(), before.pixels()) if p != q)
            return line == [(x0, lead + tool)] * 3 + [(x0 + 1, 0)] and good and not differ, (line, saw, "under the bar %d differ" % differ)
        return read

    def saved():
        """The pad's own save of its place after a drop is over: none of its spark-shell desktop pad place runs."""
        return settle(lambda: not any("desktop pad place" in " ".join(cmdline(p)) for p in d.ours()), 10)

    def floats(x, y):
        """The pad off the bar with its corner at x, y of the screen: a row with a fine edge of the lit tone, its
        grip's line in its room and the window's square after it."""
        def read():
            img = d.grab(x - 2, y - 2, row + 4, tool + 4)
            box, grip = img.box(3, 2, lit), img.fall(2 + lead // 2, 2 + tool // 2, tones["dim"])
            sx, sy = 2 + lead + (tool - icon) // 2, 2 + (tool - icon) // 2
            square = img.run(sx + 1, sy + icon - 1, lit), img.fall(sx, sy + 1, lit)
            return box == (2, 2, row, tool) and grip[1] == 2 and square == ((sx, icon), (sy, icon)), (box, grip, square)
        return read

    def press(x, y):
        """The button pressed at x, y, the pointer brought there by a move the surface under it hears."""
        d.move(x + 1, y)
        d.move(x, y)
        d.button(True)

    def follows(test):
        """The bar's state file once it says `test`, or as it is at the end of the wait: the bar follows by itself, through
        its running status; the proof asks it for no line."""
        return settle(lambda: (lambda s: s if s is not None and test(s) else None)(d.state()), 30) or d.state()

    def module_on(s):
        """Whether a state has the pad's module, in sight: ok, one window."""
        return s.named("pad.name") == tln(1, "%s minimized window", "%s minimized windows") and s.find("pad.name").state == "ok"

    def placed(test):
        """The config's WINPAD_PLACE once it says `test`, as spark-shell desktop pad place writes it."""
        return settle(lambda: (lambda p: p if p and test(p) else None)(d.conf("WINPAD_PLACE")), 10)
    waits = d.terminal("WAITS", app="proofpad")   # an app no icon is found for: the pad draws its letter
    try:
        said = d.shell("desktop", "window", "min", str(d.node(waits.pid)["id"]))
        pid = wait_for(d.pad_pid, "spark-winpad, started for the window minimized")
        d.padded = True
        good, saw = shown()
        env, node = environ_of(pid), d.node(waits.pid) or {}
        ok(said.returncode == 0 and said.said == tl("the window is %s", tl("minimized: a click or Super+minus restores it")) and d.space_of(waits.pid) == "__i3_scratch"
           and any(mark.startswith("_spark-shell.min.") for mark in node.get("marks", [])) and env.get("WINPAD_PLACE") == "bar" and env.get("WINPAD_BAR_STATE") == str(d.state_file),
           "spark-shell desktop window min: the window waits in the scratchpad under spark-shell's mark, and spark-winpad is started for it, the build SPARK_SHELL_WINPAD names, its place the bar, the default, with the bar's state file named to it",
           (said.said, node.get("marks"), cmdline(pid), env.get("WINPAD_PLACE"), env.get("WINPAD_BAR_STATE")))
        want = {"WINPAD_GROUND": pal["BG"], "WINPAD_FG": pal["FG"], "WINPAD_ACCENT": pal["ACCENT"], "WINPAD_LIT": look.get("lit"), "WINPAD_DIM": pal["MUTED"]}
        ok(all(env.get(key) == value for key, value in want.items()),
           "the pad is handed the bar's palette: the ground, the text's color, the accent and the lit tone, and the bar's dim tone for its grip", {key: (env.get(key), value) for key, value in want.items()})
        top = (high - high // 2) // 2
        ok(good, "the pad stands on the bar, in the room the apps line names, from %d px: its grip's room of %d px, a line of 1 px in the bar's dim tone in its middle, half the bar's height, from row %d to row %d; then a cell of %d px, the window with no icon a square of %d px in the lit tone in its middle, its letter in the text's color and a count in the accent"
           % (x0, lead, top, top + high // 2, tool, icon), saw)
        d.shot("pad-on-the-bar")
        # two lines of the status, each asked for after the one before was read: the second was made with the pad in sight
        d.says(45)
        s = d.says(40)
        names_ = [module.get("name") for module in d.line()[1:]]
        ok("pad" not in names_ and not s.find("pad.name") and s.rects() == base and s.apps() == (x0, wide) and not any(t.x + t.w > x0 and t.x < x0 + wide for t in s.targets()),
           "while the pad is in sight on the bar the bar's line has no module named pad, and the bar itself draws nothing in that room: every target where it was, the same room kept; the cells are the pad's own, on its surface over the bar",
           (names_, s.brief(), s.apps()))
        ok(d.area() == free and d.pad_says() == (False, 1), "it keeps no strip: the windows' area is the same with the pad on the bar as with no pad", (d.area(), free, d.pad_says()))
        # under the pointer
        d.move(cell0, mid)
        good, saw = shown(on=0)
        ok(good, "under the pointer the cell stands on a chip of the lit tone, the cell's %d px wide and as high as the plate's box, a ninth of the bar in from its top and from its bottom; the letter on it stays the text's color" % tool, saw)
        d.shot("pad-chip")
        d.away()
        good, saw = shown()
        ok(good, "the pointer gone, the chip is gone: the cell is as it was", saw)
        # hidden, and shown again
        said = d.shell("desktop", "pad", "toggle")
        off = d.told(lambda s: s.find("pad.name").state == "off", "the pad's module on the bar, off, the pad hidden")
        good, saw = bare()
        module = next((module for module in d.line()[1:] if module.get("name") == "pad"), {})
        ok(said.said == tl("minimized windows are %s", "hidden") and d.pad_says() == (True, 1) and good and off.named("pad.name") == tln(1, "%s minimized window, hidden", "%s minimized windows, hidden") and module.get("state") == "off" and d.pad_pid() == pid,
           "hidden (spark-shell desktop pad toggle): the pad's cells are gone from the bar, and the module named pad is back on the line, off: pad hidden, 1 windows; the same pad runs", (said.said, d.pad_says(), saw, off.brief(), module))
        said = d.shell("desktop", "pad", "toggle")
        back = d.told(lambda s: not s.find("pad.name") and s.rects() == base, "no module of the pad on the bar, the pad in sight again")
        good, saw = shown()
        names_ = [module.get("name") for module in d.line()[1:]]
        ok(said.said == tl("minimized windows are %s", "back in sight") and d.pad_says() == (False, 1) and good and "pad" not in names_ and d.pad_pid() == pid,
           "a second toggle shows it again: the cells are back in their room, and the module is gone from the line", (said.said, d.pad_says(), saw, names_, back.brief()))
        # dragged by its grip, the pointer still on the bar: the pad is shown on the bar, where it lands
        before = below()
        press(gx, mid)
        began, saw = hold(gx, mid + 8, held(before))
        ok(began, "dragged by its grip, a press there and the pointer moved 8 px down, still on the bar: the pad is shown on the bar itself, where it lands, its grip and its cell in their room as they stand; a line of the accent, 3 px, at the screen's edge over it, from %d px and %d px wide, marks the place; and under the bar, where it was once shown, the screen is as it was: nothing of the pad"
           % (x0, lead + tool), saw)
        d.shot("pad-held-on-the-bar")
        # moved on, off the bar: let go in the windows' area, far from every edge, it stays there
        px, py = gx + 120, high + 240
        at = (px - lead // 2, py - tool // 2)   # its corner there: the grip's middle under the pointer
        there, saw2 = hold(px, py, floats(*at))
        left, saw5 = bare()
        ok(there and left, "moved on into the windows' area, the button still held, the pad follows the pointer again, its grip under it, and it has left the bar: its room there is the bar's ground, the line gone from the screen's edge", (there, saw2, left, saw5))
        d.button(False)
        kept = placed(lambda p: p.startswith("free ")) or ""
        still, saw3 = seen(floats(*at))
        gone, saw4 = bare()
        ok(began and there and kept == "free %d %d" % (at[0], at[1] - high) and min(px, W - px, py - high, H - py) > 96 and still and gone and d.pad_pid() == pid,
           "dragged by its grip: a press there and the pointer moved down, the pad would land where it stood, on the bar, a line of the accent at the screen's edge over it; moved on into the windows' area and let go more than 96 px from every edge, the pad is left there, its grip under the pointer, and off the bar: spark-shell desktop pad place wrote WINPAD_PLACE=%s" % kept,
           (began, saw, there, saw2, kept, still, saw3, gone, saw4))
        line = follows(module_on)
        ok(module_on(line) and line.find("pad.name").kind == "toggle" and not stays(base, line.rects()) and (d.bar_pid(), d.loop_pid()) == running,
           "off the bar the pad is on the bar's line again: the bar itself, through the status loop that was running, shows the module named pad, ok: pad, 1 windows; no other target has moved",
           (line.brief(), stays(base, line.rects()), running, d.bar_pid(), d.loop_pid()))
        d.shot("pad-free")
        # pressed on its grip again, at the left of the floating pad, and let go with the pointer on the bar: it lands there
        before = below()
        press(at[0] + lead // 2, at[1] + tool // 2)
        over, saw = hold(gx, mid, held(before))
        d.button(False)
        kept = placed(lambda p: p == "bar")
        d.away()
        good, saw2 = shown()
        ok(over and kept == "bar" and good and d.area() == free and d.pad_pid() == pid,
           "pressed on its grip again and moved up until the pointer is on the bar, the pad is shown on the bar, where it lands, the line of the accent at the screen's edge over it and nothing of it under the bar; let go there, the pad is on the bar again: WINPAD_PLACE=bar, its grip and its cell back in their room, no strip kept",
           (over, saw, kept, saw2, d.area()))
        line = follows(lambda s: not s.find("pad.name") and s.rects() == base)
        ok(not line.find("pad.name") and line.rects() == base and (d.bar_pid(), d.loop_pid()) == running,
           "on the bar again the pad says itself there: its module is gone from the bar's line, by the same status loop, and every target is where it was", (line.brief(), running, d.bar_pid(), d.loop_pid()))
        # let go near the bar edge but off the bar: it overlays the inside of that edge
        before = below()
        press(gx, mid)
        began, saw = hold(gx, mid + 8, held(before))
        near_, saw2 = hold(gx, high + 30, lands(row))   # 30 px under the bar: within the 48 that take an edge, and not on the bar
        d.button(False)
        kept = placed(lambda p: p.startswith("top ")) or ""
        strip_ = free
        under = settle(lambda: d.area() == strip_, 10)
        docked, saw3 = seen(floats(x0, high))
        gone, saw4 = bare()
        ok(began and near_ and re.fullmatch(r"top (start|center|end|\d+)", kept) and under and docked and gone and d.pad_pid() == pid,
           "dragged from the bar and let go %d px under it, near its edge and off the bar, the pad docks at that edge, not on the bar: WINPAD_PLACE=%s, the pad a row under the bar with the same windows' area, and nothing of it on the bar"
           % (30, kept), (began, saw, near_, saw2, kept, d.area(), strip_, docked, saw3, gone, saw4))
        line = follows(module_on)
        ok(module_on(line) and not stays(base, line.rects()) and (d.bar_pid(), d.loop_pid()) == running,
           "docked at the edge, off the bar, it is on the bar's line again: the module named pad, ok: pad, 1 windows, by the same status loop", (line.brief(), stays(base, line.rects()), running, d.bar_pid(), d.loop_pid()))
        d.shot("pad-docked")
        # from its strip under the bar, held on the bar: the strip stays through the drag, and the pad is shown on the bar
        # all the same; moved back under the bar and let go, it is docked where it was
        press(x0 + lead // 2, high + tool // 2)
        up, saw = hold(gx, mid, held(before))
        down, saw2 = hold(gx, high + 30, lands(row))
        d.button(False)
        redocked, saw3 = seen(floats(x0, high))
        done = saved()   # the pad's save of the same place: over before the verb below writes another
        ok(up and down and redocked and done and d.conf("WINPAD_PLACE") == kept and d.area() == strip_ and d.pad_pid() == pid,
           "pressed on the docked pad's grip and moved up until the pointer is on the bar, the pad is shown on the bar, where it would land, the line of the accent at the screen's edge over it, and the workspace remains the same size; moved back %d px under the bar and let go, it is docked where it was: WINPAD_PLACE=%s, without another reservation"
           % (30, kept), (up, saw, down, saw2, redocked, saw3, done, d.conf("WINPAD_PLACE"), d.area(), strip_))
        # back on the bar by the verb, which starts the pad again there; its widths and its height as the config has them by default
        said = d.shell("desktop", "pad", "place", "bar", "0", "36", "0")
        again = settle(lambda: (lambda p: p if p not in (None, pid) else None)(d.pad_pid()), 10)
        good, saw = shown()
        ok(said.returncode == 0 and said.said == tl("minimized windows stand %s", tl("on the bar, after the workspaces")) and d.conf("WINPAD_PLACE") == "bar" and again and good and settle(lambda: d.area() == free, 10),
           "spark-shell desktop pad place bar: the pad is started again on the bar, its cell in its room, and the strip is given back", (said.said, d.conf("WINPAD_PLACE"), pid, again, saw, d.area()))
        # two lines again, each asked for after the one before was read: the second was made with the new pad in sight on the bar
        d.says(45)
        line = d.says(40)
        ok(not line.find("pad.name") and line.rects() == base and (d.bar_pid(), d.loop_pid()) == running,
           "and back on the bar by the verb its module is gone from the bar's line again, by the same status loop", (line.brief(), running, d.bar_pid(), d.loop_pid()))
        # a click on the cell
        d.click(cell0)
        home = settle(lambda: d.space_of(waits.pid) not in (None, "__i3_scratch") and d.space_of(waits.pid), 10)
        empty = settle(lambda: d.pad_says() == (False, 0), 10)
        good, saw = bare()
        s = d.told(lambda s: not s.find("pad.name") and s.rects() == base, "the bar as it was, no window on the pad")
        ok(home == d.space_of(d.windows[0].pid) and empty and good and d.pad_pid() == again and d.area() == free,
           "a click on the cell brings the window back, on the workspace shown, and the pad leaves the bar: no window waits on it, and its room is the bar's ground again", (home, d.pad_says(), saw, s.brief()))
    finally:
        # as the next gate finds it: no window on the pad, and the pad's place the bar
        waits.terminate()
        settle(lambda: not d.node(waits.pid), 5)
        if d.pad_pid() and d.conf("WINPAD_PLACE") not in (None, "bar"):
            d.shell("desktop", "pad", "place", "bar", "0", "36", "0")
        if d.held:
            d.button(False)


def pad_order(d):
    """The pad and the windows over it (the designer's rules of 2026-12-25): a pad on the bar is on the bar's level, so
    home or any floating window moved into the bar's row covers its icons and its grip line and takes the click there;
    the pad comes above every window only when asked (moved, the keys on it); a label shows over every window and takes
    no click; a new bar leaves the pad in sight; a pad docked on the bar's edge and a free one stand above the windows,
    the free one under while home meets it. On sway before 1.10 a pad on the bar stands as a free one: under while
    home meets it."""
    enter("pad-order", "the pad under a window moved into the bar's row, above when asked, its label over every window")
    if not d.pad:
        note("the pad's checks did not run: SPARK_SHELL_WINPAD names no spark-winpad build")
        return
    s = d.rest()
    high, ground = d.high, d.ground
    v = d.ask("get_version") or {}
    old = (v.get("major", 1), v.get("minor", 10)) < (1, 10)
    lead, tool, icon = (int(n * TEXT / 16.0 + 0.5) for n in (20, 36, 24))
    x0, _ = s.apps()
    look = d.line()[0]
    lit, dim = rgb(look.get("lit", "000000")), d.tones["dim"]
    gx, mid, cell0, cell1 = x0 + lead // 2, high // 2, x0 + lead + tool // 2, x0 + lead + tool + tool // 2
    title_pad = 12   # winpad buttons.rs TITLE_PAD: the close glyph's cell begins that far into a title band
    label_base = [0]
    waits = [d.terminal("WAITS%d" % i, app="proofpad%d" % i) for i in (1, 2)]   # two apps with no icon: two cells, each a letter
    opened = []

    def release():
        token = str(time.monotonic_ns())
        d.sway("-t", "send_tick", "spark-winpad.release." + token)
        wait_for(lambda: {"done " + token, "keys -", "keyboard 0"} <= set(d.lines_of(d.run / "spark-shell-winpad.state")),
                 "the pad to release the keyboard")

    def window(title, x, y, w=900, h=400, app=None):
        """A floating terminal with a title band, its box's corner at x, y: its band, (x, y, w, h), once sway has it there."""
        child = d.terminal(title, app=app)
        opened.append(child)
        d.sway("[pid=%d] floating enable, border normal 2, resize set %d %d, move absolute position %d %d, focus" % (child.pid, w, h, x, y))
        return child, band_of(child, x, y)

    def band_of(child, x=None, y=None):
        def read():
            n = d.node(child.pid)
            if not n:
                return None
            r, b = n["rect"], n["deco_rect"]
            band = (r["x"], r["y"] - b["height"], r["width"], b["height"])
            return band if band[3] > 0 and (x is None or (band[0], band[1]) == (x, y)) else None
        return settle(read, 5)

    def gone(child):
        d.sway("[pid=%d] kill" % child.pid)
        settle(lambda: not d.node(child.pid), 5)

    def toggle():
        d.shell("desktop", "pad", "toggle")
        time.sleep(0.6)

    def crop(box):
        return d.grab(*box).data

    def steady(box):
        """`box` once it holds still: the window's title is drawn again when the pad hands sway its buttons."""
        last = crop(box)
        for _ in range(10):
            time.sleep(0.3)
            now = crop(box)
            if now == last:
                return now
            last = now
        return last

    def grip():
        """The pad's grip line on the bar: in sight, where nothing covers it."""
        return d.strip().fall(gx, mid, dim)[1] > 0

    def label_px():
        """The pixels of the label's ground under the bar by the pad's first cell, over whatever stands there."""
        return sum(1 for c in d.grab(x0, high, 360, 40).pixels() if far(c, surface) <= 12)

    def label_seen():
        """The lit cell's label shows: 1500 pixels or more of its ground there than with no label."""
        return label_px() - label_base[0] >= 1500

    def lit_run(y, x=0, w=W):
        """The longest run of the lit tone on row y, from x and w wide: a pad's edge."""
        img = d.grab(x, y, w, 1)
        best, i = 0, 0
        while i < img.w:
            if near(img.px(i, 0), lit):
                j = i
                while j < img.w and near(img.px(j, 0), lit):
                    j += 1
                best, i = max(best, j - i), j
            else:
                i += 1
        return best

    def row_png(name):
        """The bar's row and the band under it, as the screen has it, kept with the evidence."""
        subprocess.run(["grim", "-g", "0,0 %dx%d" % (min(W, x0 + 700), high + 60), str(d.evidence / ("pad-order-%s.png" % name))],
                       env=d.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)

    try:
        for child in waits:
            d.shell("desktop", "window", "min", str(d.node(child.pid)["id"]))
        pid = wait_for(d.pad_pid, "spark-winpad, started for the windows minimized")
        d.padded = True
        settle(lambda: d.pad_says() == (False, 2), 10)
        release()
        surface = rgb(environ_of(pid).get("WINPAD_SURFACE", "000000"))
        good, saw = seen(lambda: pad_reads(d, d.strip(), x0, 2, lit, (lead, tool, icon)), 10)
        ok(good and d.pad_says() == (False, 2), "two windows wait on the pad on the bar, a cell each", saw)
        row_png("bar")
        d.away()

        def covered(child, box, what):
            """`box` of the bar's row under a window's band: the same pixels with the pad hidden and shown, the grip in sight
            beside the window (on sway before 1.10, under the bar with the rest)."""
            toggle()
            hidden = steady(box)
            toggle()
            settle(lambda: d.pad_says() == (False, 2), 5)
            good, saw = seen(lambda: (crop(box) == hidden and (old or grip()), ("the same" if crop(box) == hidden else "the pad over it", "grip" if grip() else "no grip")), 3)
            time.sleep(0.6)   # and it stays so
            good = good and crop(box) == hidden
            return ok(good, what, saw)

        # 1. home's title in the bar's row, its close glyph's cell over the pad's first cell: nothing of the pad over its
        # title, and a click on the close glyph closes home; the same with a plain floating foot
        windows = [("HOME", "spark-dialog")]
        if not old:
            windows.append(("PLAIN", None))
        for title, app in windows:
            hx = x0 + lead + 2
            child, band = window(title, hx, 0, app=app)
            box = (band[0], 0, x0 + lead + 2 * tool - band[0], min(band[3], high))
            name = "home" if app else "a plain floating foot"
            what = ("on sway before 1.10 home covers the icons with its title in the bar's row" if old else
                    "%s covers the icons with its title in the bar's row, the grip stays in sight beside it" % name)
            covered(child, box, what)
            if app:
                row_png("home-over")
                d.shot("pad-order-home-over-the-pad")
            d.click(band[0] + title_pad + 6, band[1] + band[3] // 2)
            closed = settle(lambda: not d.node(child.pid), 5)
            ok(closed and d.pad_says() == (False, 2) and all(d.space_of(w.pid) == "__i3_scratch" for w in waits),
               "a click over the icon closes %s and leaves both windows minimized" % name,
               (closed, d.pad_says(), [d.space_of(w.pid) for w in waits]))
        if old:
            returned, saw = seen(lambda: pad_reads(d, d.strip(), x0, 2, lit, (lead, tool, icon)), 5)
            ok(returned, "on sway before 1.10 the icons return when home closes", saw)
            return

        # 2. home over the second icon, the pointer on the first: its label shows, and no icon over home
        child, band = window("HOME", x0 + lead + tool, 0, app="spark-dialog")
        box = (band[0], 0, tool, min(band[3], high))
        d.away()
        label_base[0] = label_px()
        toggle()
        hidden = steady(box)
        toggle()
        settle(lambda: d.pad_says() == (False, 2), 5)
        d.move(cell0 + 1, mid)
        d.move(cell0, mid)
        good, saw = seen(lambda: (label_seen() and crop(box) == hidden, (label_seen(), crop(box) == hidden)), 4)
        ok(good, "home over half the icons, the pointer on one in sight: its label shows under the bar, and no icon shows over home", saw)
        d.shot("pad-order-label-beside-home")
        d.away()
        gone(child)

        # 3. the pointer on an icon over a tiled window: its label shows over that window
        tiled = d.terminal("TILED")
        opened.append(tiled)
        d.away()
        time.sleep(0.6)
        label_base[0] = label_px()
        d.move(cell0 + 1, mid)
        d.move(cell0, mid)
        good, saw = seen(lambda: (label_seen(), "label" if label_seen() else "no label"), 4)
        ok(good, "the pointer on an icon, a tiled window under the bar: the label shows over that window", saw)
        d.away()

        # 4. moved, and 5. the keys on it: above every window; let go, and Esc, under again
        child, band = window("HOME", x0 + lead + 2, 0, app="spark-dialog")
        box = (band[0], 0, x0 + lead + 2 * tool - band[0], min(band[3], high))
        toggle()
        hidden = steady(box)
        toggle()
        under = settle(lambda: d.pad_says() == (False, 2) and grip() and crop(box) == hidden, 5)
        d.move(gx + 1, mid)
        d.move(gx, mid)
        d.button(True)

        def drawn():
            d.move(gx + 1, mid + 8)
            d.move(gx, mid + 8)
            return crop(box) != hidden, "the pad drawn" if crop(box) != hidden else "nothing of it"
        up, saw = seen(drawn, 5)
        d.button(False)
        settle(lambda: d.conf("WINPAD_PLACE") == "bar", 10)
        d.away()
        down, saw2 = seen(lambda: (crop(box) == hidden, "under" if crop(box) == hidden else "over"), 5)
        ok(under and up and down, "the pad moved by its grip while home covers its cells: shown above every window while it is held, under home again once let go on the bar", (under, saw, saw2))
        d.shell("desktop", "pad", "keys")
        keyed, saw = seen(lambda: (crop(box) != hidden, "the icons shown" if crop(box) != hidden else "under"), 5)
        d.shot("pad-order-keys-over-home")
        d.key("Escape")
        back, saw2 = seen(lambda: (crop(box) == hidden, "under" if crop(box) == hidden else "over"), 5)
        ok(keyed and back, "Super+minus with home over the pad: the icons show over home; Esc puts them under again", (saw, saw2))
        gone(child)

        # 6. the bar started again: the pad in sight on it, and a click on a cell reaches it
        d.end_bar()
        d.shell("bar", "start")
        d.until(lambda s: s.status == "ok" and s.apps() == (x0, s.apps()[1]), "the bar again, the pad's room where it was", 40)
        good, saw = seen(lambda: pad_reads(d, d.strip(), x0, 2, lit, (lead, tool, icon)), 10)
        d.click(cell0)
        back = settle(lambda: d.space_of(waits[0].pid) not in (None, "__i3_scratch"), 10)
        ok(good and back, "the bar started again: the pad's icons are in sight on the new bar, and a click on one brings its window back", (saw, back))
        d.shell("desktop", "window", "min", str(d.node(waits[0].pid)["id"]))
        settle(lambda: d.pad_says() == (False, 2), 10)
        release()

        # 7. docked on the bar's own edge (no strip): above the tiled window under it
        d.shell("desktop", "pad", "place", "top center", "0", "36", "0")
        settle(lambda: d.conf("WINPAD_PLACE") == "top center", 10)
        settle(lambda: d.pad_pid() not in (None, pid), 10)
        settle(lambda: d.pad_says() == (False, 2), 10)
        top = settle(lambda: max(lit_run(y) for y in range(high, high + 4)) >= 2 * tool and max(lit_run(y) for y in range(high, high + 4)), 10)
        ok(top, "docked on the bar's edge, which keeps no strip: the pad stands above the tiled window under the bar, its edge in sight", top)
        d.shot("pad-order-docked-on-the-bar-edge")

        # the grips of a pad docked with a strip of its own, on the bar's level: the band beyond the strip they reach is
        # sway's outer gap, 8 px on the desktop (look.sh GAPS_OUTER), where no window stands
        d.shell("desktop", "pad", "place", "bottom center", "0", "36", "0")
        settle(lambda: d.conf("WINPAD_PLACE") == "bottom center", 10)
        settle(lambda: d.pad_says() == (False, 2), 10)
        d.sway("gaps outer all set 8")
        time.sleep(1.0)

        def pad_top():
            img = d.grab(0, H - 160, W, 160)
            rows = [y for y in range(img.h) if any(img.run(x, y, lit)[1] >= 2 * tool for x in range(W // 2 - 200, W // 2 + 200, 20))]
            return H - 160 + rows[0] if rows else None
        ptop = settle(pad_top, 10)
        n = d.node(tiled.pid) or {}
        r = n.get("rect", {})
        wbottom = r.get("y", 0) + r.get("height", 0)
        ok(ptop is not None and ptop - wbottom >= 8, "docked with a strip of its own, the desktop's outer gap of 8: the tiled window ends %s px above the pad, so the 8 px of grips beyond it stay in reach" % (ptop - wbottom if ptop else "?"), (ptop, wbottom))
        d.sway("gaps outer all set 0")
        time.sleep(0.6)
        note("with no outer gap the tiled window ends %s px above that pad: its grips there are under the window" % ((settle(pad_top, 5) or 0) - ((d.node(tiled.pid) or {}).get("rect", {}).get("y", 0) + (d.node(tiled.pid) or {}).get("rect", {}).get("height", 0))))

        # 8. free, home dragged onto it slowly: under during the drag; home closed, back
        fx, fy = 700, 300
        d.shell("desktop", "pad", "place", "free %d %d" % (fx, fy), "0", "36", "0")
        settle(lambda: d.conf("WINPAD_PLACE") == "free %d %d" % (fx, fy), 10)
        settle(lambda: d.pad_says() == (False, 2), 10)
        py = high + fy
        there = settle(lambda: lit_run(py, fx - 4, 200) >= 2 * tool and lit_run(py, fx - 4, 200), 10)
        child, band = window("HOME", 100, 560, 500, 300, app="spark-dialog")
        grab_at = (band[0] + 250, band[1] + band[3] // 2)
        d.move(grab_at[0] + 1, grab_at[1])
        d.move(*grab_at)
        time.sleep(0.2)
        d.button(True)
        dx, dy = (fx - 40) - band[0], (py - 20) - band[1]
        steps = max(abs(dx), abs(dy)) // 4
        for i in range(1, steps + 1):
            d.move(grab_at[0] + dx * i // steps, grab_at[1] + dy * i // steps)
            time.sleep(0.02)
        under, saw = seen(lambda: (lit_run(py, fx - 4, 200) < 2 * tool, lit_run(py, fx - 4, 200)), 3)
        d.shot("pad-order-home-dragged-onto-a-free-pad")
        d.button(False)
        gone(child)
        again = settle(lambda: lit_run(py, fx - 4, 200) >= 2 * tool and lit_run(py, fx - 4, 200), 5)
        ok(there and under and again, "a free pad, home dragged slowly onto it: the pad is under while the drag still holds home over it; home closed, the pad is back", (there, saw, again))
    finally:
        for child in opened + waits:
            child.terminate()
            settle(lambda: not d.node(child.pid), 5)
        if d.held:
            d.button(False)
        if d.pad_pid() and d.conf("WINPAD_PLACE") not in (None, "bar"):
            d.shell("desktop", "pad", "place", "bar", "0", "36", "0")
        d.sway("gaps outer all set 0")


def relook(d):
    """The look travels in the line: another palette while the bar runs, written as a theme's change writes it,
    then previewed and applied through spark-shell; the menu and the tones again on the light ground."""
    enter("identity", "the look travels in the line: another palette, the bar running")
    s = d.rest()
    bar, high, clock = d.bar_pid(), d.high, s.find("time.text")
    gap = (max(t.x + t.w for t in s.spaces()) + min(t.x for t in s.parts())) // 2

    def wears(bg, fg):
        """Whether the bar's ground and its text are those colors on the screen, and what they are."""
        def read():
            ground, text = d.grab(gap, high // 2, 1, 1).px(0, 0), d.grab(*clock.rect)
            lies, most = text.reach(bg, fg)
            return near(ground, bg) and lies and most >= 0.97, (ground, lies, round(most, 2))
        return read

    def gallery(name):
        text = (REPO / "gallery/theme" / (name + ".env")).read_text()
        return [rgb(re.search(r"^THEME_%s=#([0-9a-fA-F]{6})$" % key, text, re.M).group(1)) for key in ("BG", "FG")]
    d.palette("light")
    d.nudge()
    pal = d.pal
    mine = rgb(pal["BG"]), rgb(pal["FG"])
    good, saw = seen(wears(*mine), 20)
    look = d.line()[0]
    ok(good and d.bar_pid() == bar and [look.get(k) for k in ("ground", "fg", "accent", "muted", "alert", "attention")] == [pal["BG"], pal["FG"], pal["ACCENT"], pal["MUTED"], pal["ANSI"][1], pal["ANSI"][3]],
       "another palette written while the bar runs: the next line carries its look, and the bar's ground and text are its colors on the screen, the same process (pid %s)" % bar,
       (saw, look, bar, d.bar_pid()))
    menu = s.find("menu")
    good, r = menu_seen(d, menu.x, 0, ground=mine[0], ink=mine[1])
    ok(good, "on the light ground the menu is the light palette's text color (#%s) on its ground (#%s)" % (pal["FG"], pal["BG"]), r)
    d.shot("look-light")
    enter("accessibility", "the light palette")
    contrasts(d)
    tones_at_rest(d, s)
    # what is written on the accent: a palette whose ground does not read on its accent, so the look says another ink
    d.palette("pale")
    d.nudge()
    plate, inset, accent, look = s.plate(), high // 9, d.tones["accent"], d.line()[0]
    ink = rgb(look.get("ink") or d.pal["BG"])

    def written():
        strip = d.strip()
        box, lies, cols = plate_reads(d, strip, plate, ink)
        grounded = plate_reads(d, strip, plate)[1]
        return box == (plate.x, inset, plate.w, high - 2 * inset) and lies and label_stands(cols, d.cell) and not grounded, (box, lies, grounded, cols[:1], cols[-1:])
    good, saw = seen(written, 20)
    ok(look.get("accent") == d.pal["ACCENT"] and far(ink, d.ground) >= 48 and contrast(d.ground, accent) < 4.5 <= contrast(ink, accent) and good and d.bar_pid() == bar,
       "the ink: on this palette's accent its ground reads at %.1f to 1, and the line's look says another ink, #%s, %.1f to 1; on the screen the plate's digits are that ink, and not the ground's color; the same process"
       % (contrast(d.ground, accent), look.get("ink"), contrast(ink, accent)), (look, saw, bar, d.bar_pid()))
    d.shot("look-ink")
    # and before the first line: a bar started under this palette is handed the ink with the rest of its look
    d.end_bar()
    d.flag("slow", True)
    started = d.shell("bar", "start")
    d.until(lambda s: s.status == "loading" and s.plate().rect == plate.rect, "the bar up before its first line", 10)
    env = d.bar_env()
    good, saw = seen(written)
    d.flag("slow", False)
    d.until(lambda s: s.status == "ok" and s.find("time.text"), "the first line", 40)
    ok(started.returncode == 0 and env.get("BAR_INK") == look.get("ink") and good,
       "a bar started under this palette has the ink in its environment (BAR_INK), and before its first line the plate's digits are that ink too", (started.said, env.get("BAR_INK"), saw))
    bar = d.bar_pid()
    enter("identity", "a theme previewed and applied through spark-shell, the bar running")
    said = d.shell("bar", "panel", "theme", "preview", "tokyonight-night")   # the dialog's own step, by its verb
    good, saw = seen(wears(*gallery("tokyonight-night")), 20)
    ok(said.returncode == 0 and good and d.bar_pid() == bar, "a palette looked at (spark-shell bar panel theme preview tokyonight-night): the bar wears it, the same process",
       (said.said[-160:], saw, bar, d.bar_pid()))
    said = d.shell("bar", "panel", "theme", "preview", "off")
    good, saw = seen(wears(*mine), 20)
    ok(said.returncode == 0 and good and d.bar_pid() == bar, "the preview off: the bar wears the palette in use again", (said.said[-160:], saw, bar, d.bar_pid()))
    said = d.shell("theme", "nord")
    good, saw = seen(wears(*gallery("nord")), 30)
    ok(said.returncode == 0 and good and d.bar_pid() == bar, "spark-shell theme nord: the theme applied, the bar wears it with no restart, the same process", (said.said[-160:], saw, bar, d.bar_pid()))
    d.shot("look-applied")


TURNED = "HEADLESS-2"
PICTURES = {OUT: ((40, 90, 150), (90, 40, 110)), TURNED: ((30, 120, 80), (150, 110, 40))}   # each screen's own, two tones a quarter each, so a picture turned or swapped is another
RULED = (192, 64, 32)                        # the ground of the window with a rule


class Live(Desk):
    """The second desktop, for the verbs that change the bar while it runs."""

    def stage(self):
        super().stage()
        self.env["WLR_HEADLESS_OUTPUTS"] = "2"
        self.lines, self.events, self.title = self.work / "bar.conf", self.work / "events", self.work / "title"
        self.lines.write_text("\n".join(self.own) + "\n")
        backgrounds = []
        for name, tones in PICTURES.items():
            write_png(self.work / (name + ".png"), 32, lambda x, y, tones=tones: tones[(x < 16) != (y < 16)])
            backgrounds.append("output %s bg %s fill\n" % (name, self.work / (name + ".png")))
        self.config.write_text("set $mod Mod4\noutput %s mode %dx%d position 0 0\noutput %s mode %dx%d position %d 0 transform 270\n%sxwayland disable\ndefault_border none\n"
                               "focus_follows_mouse no\nmouse_warping none\nseat * xcursor_theme proof-blank 24\n"
                               'for_window [app_id="proof-ruled"] floating enable, border none, opacity 0\ninclude %s\n'
                               % (OUT, W, H, TURNED, W, H, W, "".join(backgrounds), self.lines))

    def start(self):
        super().start()
        with open(str(self.events), "w") as out:
            self.children.append(subprocess.Popen(["swaymsg", "-r", "-m", "-t", "subscribe", '["workspace"]'], env=self.env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL))

    def take(self):
        """The bar's lines of the config spark-shell rendered, as a login or a reload of the person's sway reads them."""
        taken, block = [], False
        for line in (self.home / ".config/sway/config").read_text().splitlines():
            block = block or line == "bar {"
            if block or re.match(r"exec(_always)? .* bar (start|tray --place)$", line):
                taken.append(line)
            block = block and line != "}"
        self.put(self.lines, "\n".join(taken) + "\n")
        return taken

    def reloads(self):
        """How many reloads sway said."""
        return sum('"change": "reload"' in line or '"change":"reload"' in line for line in self.lines_of(self.events))

    def programs(self, name):
        """The processes of this sway's of that name, as (pid, when it started)."""
        found = []
        for pid in self.ours():
            try:
                if proc(pid, "comm").strip().decode() == name:
                    found.append((pid, stat_of(pid, (19,))[0]))
            except OSError:
                continue
        return sorted(found)

    def under(self, pid, name):
        """Whether a process of that name is above this one: what started it, or what started that."""
        for _ in range(4):
            pid = stat_of(pid)[1]
            if pid in dict(self.programs(name)):
                return True
        return False

    def bars(self, tray):
        """The ids of sway's own bars whose programs run: the tray's hosts, or the others."""
        ids = []
        for pid, _ in self.programs("swaybar"):
            words = cmdline(pid)
            if "-b" in words:
                ids.append(words[words.index("-b") + 1])
        return sorted(i for i in ids if i.startswith("spark-tray") == tray)

    def pictures(self):
        """Both screens' pictures as they are drawn, between where a bar stands at the top and where one stands at the
        bottom, right of the ruled window: sway moves a floating window with the corner of its area."""
        return [self.grab(o["rect"]["x"] + left, o["rect"]["y"] + BAR, o["rect"]["width"] - left, o["rect"]["height"] - 2 * BAR).data
                for o in sorted(self.ask("get_outputs"), key=lambda o: o["name"]) for left in ((W // 2 + 2 * BAR,) if o["name"] == OUT else (0,))]

    def room(self):
        """The rows the bars leave clear, as (over the windows' area, under it) a screen."""
        rects = {o["name"]: o["rect"] for o in self.ask("get_outputs")}
        return {w["output"]: (w["rect"]["y"] - rects[w["output"]]["y"], rects[w["output"]]["height"] - w["rect"]["height"] - (w["rect"]["y"] - rects[w["output"]]["y"])) for w in self.ask("get_workspaces")}

    def both(self, over, under):
        return {OUT: (over, under), TURNED: (over, under)}

    def retitle(self):
        """The ruled window's title changed, as sway lists it: sway runs a window's rules at a title it has not seen them run for."""
        n = self.titles = getattr(self, "titles", 0) + 1
        self.put(self.title, "RULED %d" % n)
        return wait_for(lambda: self.node(self.ruled.pid)["name"] == "RULED %d" % n, "the ruled window's title %d" % n)


def tray_bus(d):
    """A session bus at the address this sway was started with, so the tray's host reaches it. Its data folders are
    empty: it finds no service file, so nothing on it is started by a name, and no notifications server comes up
    while the tray's items run."""
    none = d.work / "no-services"
    none.mkdir(exist_ok=True)
    bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--address=" + d.env["DBUS_SESSION_BUS_ADDRESS"]],
                           env=dict(d.env, XDG_DATA_HOME=str(none), XDG_DATA_DIRS=str(none)),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d.children.append(bus)
    wait_for(lambda: (d.work / "no-bus").exists(), "the tray's session bus")
    return bus


def live(d):
    """The bar hidden, shown, moved, and the tray switched, with no reload."""
    enter("live", "two screens, each with its own picture: the bar hidden, shown, moved and the tray switched reload nothing")
    if not (shutil.which("swaybar") and shutil.which("swaybg")):
        note("the live checks did not run: this sway has no swaybar or no swaybg")
        return
    d.layout()
    d.until(lambda s: s.status == "ok" and set(s.outputs) == {OUT, TURNED} and s.find("time.text"), "the bar on both screens", 30)
    turned = next(o for o in d.ask("get_outputs") if o["name"] == TURNED)
    # a window whose rule makes it unseen as it opens, shown by what opened it, as the dialog is
    d.put(d.title, "RULED 0")
    d.ruled = subprocess.Popen([d.real_foot, "--app-id", "proof-ruled", "sh", "-c",
                                "printf '\\033]11;#%02x%02x%02x\\033\\\\'; was=; while :; do now=$(cat \"$1\"); [ \"$now\" = \"$was\" ] || { printf '\\033]2;%%s\\033\\\\' \"$now\"; was=$now; }; sleep 0.1; done" % RULED, "sh", str(d.title)],
                               env=d.env, cwd=str(d.work), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d.children.append(d.ruled)
    wait_for(lambda: d.node(d.ruled.pid) and d.node(d.ruled.pid)["name"] == "RULED 0", "the ruled window")
    unseen = not near(d.grab(600, 400, 1, 1).px(0, 0), RULED)
    d.sway("[app_id=proof-ruled] opacity 1, resize set width 600 px height 400 px, move absolute position 300 px 300 px")
    seen_there = lambda: near(d.grab(600, 450, 1, 1).px(0, 0), RULED)   # noqa: E731  the ruled window's ground on the screen
    worn = lambda: [any(near(d.grab(x, y, 1, 1).px(0, 0), tone) for tone in PICTURES[name]) for name, x, y in ((OUT, W * 3 // 4, H // 4), (TURNED, W + H // 4, W // 4), (TURNED, W + H * 3 // 4, W // 4))]   # noqa: E731  whether each screen wears its own picture
    ok(unseen and settle(seen_there) and settle(lambda: all(worn())) and (turned["rect"]["width"], turned["rect"]["height"]) == (H, W) and turned["transform"] == "270",
       "two screens, the second turned, each in its own picture; a window whose rule makes it unseen as it opens is shown by what opened it",
       (unseen, d.grab(600, 450, 1, 1).px(0, 0), worn(), turned["rect"], turned["transform"]))
    if d.pad:   # a pad that runs is started again beside the bar; none waits on it, so nothing of it is on the screen
        d.sway("exec", "%s desktop pad start" % d.shell_path)
        wait_for(d.pad_pid, "the pad")
    was = {}

    def settled():
        """What no verb may touch, as it is now: after a reload sway may start the wallpapers' drawer anew a moment later, so one that stays."""
        def stays():
            before = d.programs("swaybg")
            time.sleep(1)
            return len(before) == 1 and d.programs("swaybg") == before
        wait_for(stays, "one drawer of the wallpapers that stays")
        was.update(drawer=d.programs("swaybg"), pictures=d.pictures(), reloads=d.reloads())

    def untouched(what, detail=""):
        """That a verb touched none of it: no reload, the same wallpaper drawer, both pictures, the window as seen as it was."""
        d.retitle()
        same = settle(lambda: d.pictures() == was["pictures"], 10)
        ok(d.programs("swaybg") == was["drawer"] and d.reloads() == was["reloads"] and same and seen_there() and (not d.pad or settle(d.pad_pid, 10)),
           what + ": sway says no reload, the wallpapers' drawer is the same process, both screens' pictures are pixel for pixel what they were, and the window is as seen as it was once its title changed"
           + (", and a pad runs" if d.pad else ""),
           (detail, d.programs("swaybg"), was["drawer"], d.reloads(), same, d.grab(600, 450, 1, 1).px(0, 0), d.pad and d.pad_pid()))

    def verb(*words, **more):
        return d.shell("bar", *words, **more)

    def stands(edge, hosts):
        """The bar on both screens at that edge, its room kept, sway's own bars none but `hosts` of the tray's."""
        room = d.both(BAR, 0) if edge == "top" else d.both(0, BAR)
        s = d.until(lambda s: s.status == "ok" and set(s.outputs) == {OUT, TURNED} and s.bar().edge == s.bar(TURNED).edge == edge and s.find("time.text"), "the bar at the %s of both screens" % edge, 30)
        kept = settle(lambda: d.room() == room and len(d.bars(True)) == hosts and not d.bars(False), 10)
        return bool(s and kept), (d.room(), d.bars(True), d.bars(False))

    def hidden():
        """No bar of spark's, the windows' area the whole of both screens, and one bar of sway's, unseen, that runs the status loop."""
        gone = settle(lambda: not d.bar_pid() and d.room() == d.both(0, 0) and len(d.bars(False)) == 1 and not d.bars(True), 10)
        loop = settle(d.loop_pid, 10)
        runs = loop and stat_of(loop)[0] not in ("T", "t") and d.under(loop, "swaybar")
        return bool(gone and runs), (d.bar_pid(), d.room(), d.bars(False), d.bars(True), loop, loop and stat_of(loop), loop and d.under(loop, "swaybar"))

    def reread():
        """A real reload, of the lines spark-shell rendered: sway says it, and what it draws is drawn again."""
        d.take()
        n = d.reloads()
        d.sway("reload")
        wait_for(lambda: d.reloads() == n + 1, "sway to say its reload")
        # sway runs the rule of a window again after a reload, at its next title: shown again, as what opened it does
        d.retitle()
        d.sway("[app_id=proof-ruled] opacity 1")
        settle(lambda: len(d.programs("swaybg")) == 1 and d.programs("swaybg") != was["drawer"] and d.pictures() == was["pictures"] and seen_there(), 15)
        settled()


    def tray_items():
        """The tray with what an app puts in it (#a4-tray): a stand-in item, a hostile one, then a real app's icon across a
        right click, a reload and a restart."""
        first = next(o for o in d.ask("get_outputs") if o.get("active"))
        x0, y0 = first["rect"]["x"] + first["rect"]["width"] - 4 * BAR, first["rect"]["y"]
        strip = lambda: d.grab(x0, y0, 4 * BAR, BAR)   # noqa: E731  the strip the bar leaves to the tray
        under = lambda: d.grab(x0 + 4 * BAR - 480, y0 + BAR, 480, 360)   # noqa: E731  where a menu opens
        below = lambda: under().data   # noqa: E731
        empty, ground = strip(), below()
        host = d.programs("swaybar")

        def marks(img):
            """The columns of the strip that are not as the empty strip has them."""
            return [x for x in range(img.w) if any(img.px(x, y) != empty.px(x, y) for y in range(0, img.h, 2))]

        def shown(seconds):
            """-> the seconds until an icon is in the strip and stays there (the host redraws the strip for a moment as an
            item comes), or None."""
            t0 = time.time()
            while time.time() - t0 < seconds:
                if marks(strip()):
                    at = time.time() - t0
                    time.sleep(0.5)
                    if marks(strip()):
                        return at
                time.sleep(0.1)
            return None

        def gone():
            return settle(lambda: not marks(strip()), 10)

        orange = lambda img: sum(near(img.px(x, y), (0xe0, 0x40, 0x20), 12) for x in range(img.w) for y in range(img.h))   # noqa: E731  the stand-in's icon

        def standin(side):
            item = subprocess.Popen([sys.executable, "-I", str(REPO / "test" / "tray_standin.py"), str(side)], env=d.env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            d.children.append(item)
            return item

        item = standin(32)
        drawn = settle(lambda: orange(strip()) > 100, 10)
        d.shot("tray-item", first["name"])
        ok(drawn, "an item's icon (a 32 px stand-in) drawn by the tray's host in the strip the bar leaves clear", orange(strip()))
        item.terminate()
        item.wait(10)
        ok(gone(), "the item ended: its icon leaves the strip")
        item = standin(4096)
        time.sleep(3)   # its 64 MB icon asked for, and answered or refused
        s = d.until(lambda s: s.status == "ok" and s.find("time.text") and s.find("volume.name"), "the bar's modules beside the oversized item", 15)
        d.shot("tray-oversized", first["name"])
        refused = item.poll() is not None
        ok(d.programs("swaybar") == host and d.room() == d.both(BAR, 0) and bool(s) and not orange(under()),
           "the tray with a hostile item (a 4096 px icon, a 10,000-character title): the host the same process, the bar's height kept on both screens, the bar's other modules drawn, nothing spilled under the strip",
           (d.programs("swaybar"), host, d.room(), refused))
        note("the hostile item's 64 MB icon %s" % ("is more than the session bus carries in one message: the bus ended its connection, and the host went on" if refused
                                                   else "was taken: %d of its pixels in the strip" % orange(strip())))
        if not refused:
            item.terminate()
            item.wait(10)
        ok(gone(), "the hostile item gone: nothing of it left in the strip")
        # the largest icon the bus lets through: the host meets an oversized one for real
        item = standin(2048)
        drawn = settle(lambda: orange(strip()) > 100, 30)   # 16 MB asked for, and drawn
        s = d.until(lambda s: s.status == "ok" and s.find("time.text") and s.find("volume.name"), "the bar's modules beside the 2048 px item", 15)
        d.shot("tray-2048", first["name"])
        ok(drawn and item.poll() is None and d.programs("swaybar") == host and d.room() == d.both(BAR, 0) and bool(s) and not orange(under()),
           "an item with a 2048 px icon (16 MB, which a session bus carries): drawn in the strip at the strip's size, the host the same process, the bar's height kept, its modules drawn, nothing under the strip",
           (drawn, item.poll(), d.programs("swaybar"), host, d.room()))
        note("the session bus carried the 2048 px icon (16 MB) and refused the 4096 px one (64 MB): its limit lies between")
        item.terminate()
        item.wait(10)
        ok(gone(), "the 2048 px item ended: its icon leaves the strip")

        app = shutil.which("keepassxc")
        if not app:
            if os.environ.get("SPARK_SHELL_FENCE") == "ci":
                ok(False, "keepassxc, the tray's real app, installed on this family", "the desktop job installs it")
            else:
                note("the real app's checks did not run: no keepassxc here (CI installs it on every family)")
            return
        ini = d.home / ".config/keepassxc/keepassxc.ini"
        ini.parent.mkdir(parents=True, exist_ok=True)
        ini.write_text("[General]\nConfigVersion=2\n\n[GUI]\nShowTrayIcon=true\nMinimizeToTray=true\nMinimizeOnStartup=true\n"
                       "TrayIconAppearance=monochrome-light\n")
        run = dict(d.env, QT_QPA_PLATFORM="wayland")

        def start():
            one = subprocess.Popen([app], env=run, cwd=str(d.home), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            d.children.append(one)
            return one

        said = subprocess.run(["sway", "--version"], env=d.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
        named = re.search(r"\d+\.\d+(\.\d+)?", said)
        version = named.group(0) if named else "?"

        def right_click():
            """A right click on the icon: swaybar sends the item ContextMenu and draws no menu of its own (its tray has no
            DBusMenu, swaybar/tray/item.c: "TODO menu"). -> whether anything opened under the strip after it."""
            cols = marks(strip())
            if cols:
                d.move(x0 + (cols[0] + cols[-1]) // 2, y0 + BAR // 2)
                time.sleep(0.08)
                for down in (1, 0):
                    d.pointer.send(5, 2, d.stamp(), 273, down)   # BTN_RIGHT
                    d.pointer.send(5, 4)
                    d.pointer.sync()
                    time.sleep(0.04)
            d.move(first["rect"]["x"] + W // 4, H // 2)
            return settle(lambda: below() != ground, 3)

        app_ = start()
        took = shown(10)
        one = marks(strip())
        d.shot("tray-app", first["name"])
        ok(took is not None and took <= 5, "a real app (KeePassXC) shows its icon in the strip within 5 s of its start", (took, version))
        opened = right_click()
        d.shot("tray-menu", first["name"])
        ok(len(d.bars(True)) == 1 and marks(strip()) == one, "a right click on the app's icon: the host and the icon stay", (d.bars(True), marks(strip()), one))
        note("sway %s: a right click on the app's icon %s; swaybar draws no app's menu on any version (no DBusMenu in its tray)"
             % (version, "opened something under the strip, drawn by the app itself" if opened else "opened no menu"))
        note("touch on the tray: not measured, a headless sway has no touch source (#a4-touch); no key reaches the tray: swaybar takes no keyboard")
        if opened:
            d.click(first["rect"]["x"] + W // 4, H // 2)   # what the app opened, closed by a click elsewhere
        reread()
        ok(settle(lambda: len(d.bars(True)) == 1 and marks(strip()) == one and below() == ground, 15),
           "a reload with the app's icon in the tray: one host, one icon, and nothing left open", (d.bars(True), marks(strip()), one))
        app_.terminate()
        app_.wait(10)
        ok(gone(), "the app ended: its icon leaves the strip")
        app_ = start()
        back = shown(10) is not None and settle(lambda: marks(strip()) == one, 5)
        ok(back, "the app started again: one icon, where it was", (marks(strip()), one))
        app_.terminate()
        app_.wait(10)
        gone()

    settled()
    said = verb("off", "--desktop")
    good, saw = hidden()
    ok(said.returncode == 0 and good and any(line == "    mode invisible" for line in d.take()) and said.said.endswith("bar: hidden (spark-shell bar on --desktop shows it)"),
       "spark-shell bar off --desktop: spark's bar ends on both screens and its room goes to the windows; the config has sway's own bar, unseen, and the running sway has made it: it runs the status loop, which is not stopped", (said.said[-200:], saw))
    untouched("the bar hidden")
    said = verb("on", "--desktop")
    good, saw = stands("top", 0)
    ok(said.returncode == 0 and good and d.take() == d.own, "spark-shell bar on --desktop: the bar is back at the top of both screens, started through sway, and the bar that ran the line is gone", (said.said[-200:], saw))
    untouched("the bar shown")
    said = verb("bottom")
    good, saw = stands("bottom", 0)
    ok(said.returncode == 0 and good, "spark-shell bar bottom: the bar at the bottom of both screens", (said.said[-200:], saw))
    untouched("the bar at the bottom")
    said = verb("tray", "on")
    good, saw = stands("bottom", 1)
    host = settle(lambda: d.bars(True), 5)
    conf = json.loads(d.sway("-r", "-t", "get_bar_config", host[0])) if host else {}
    first = next(o for o in d.ask("get_outputs") if o.get("active"))
    ok(said.returncode == 0 and good and d.bar_env().get("BAR_TRAY_WIDTH") == str(4 * BAR) and d.bar_env().get("BAR_TRAY_OUTPUT") == first["name"]
       and (conf.get("mode"), conf.get("position"), conf.get("outputs"), conf.get("bar_height"), conf.get("gaps", {}).get("left")) == ("hide", "bottom", [first["name"]], BAR, first["rect"]["width"] - 4 * BAR),
       "spark-shell bar tray on: one host of the tray's, a bar of sway's on the first screen over the strip spark's bar leaves clear there, at the bar's edge and of its height", (said.said[-200:], saw, conf, d.bar_env().get("BAR_TRAY_WIDTH")))
    untouched("the tray on")
    reread()
    before = d.programs("swaybar")
    ok(stands("bottom", 1)[0] and len(before) == 1, "a real reload with the tray on: one host, made again by the config's line", (d.bars(True), d.bars(False), d.lines.read_text()))
    said = verb("top")
    good, saw = stands("top", 1)
    ok(said.returncode == 0 and good and d.programs("swaybar") != before, "spark-shell bar top with the tray on: the host comes with the bar, and it is one", (said.said[-200:], saw))
    untouched("the bar at the top, the tray on")
    said = verb("off", "--desktop")
    good, saw = hidden()
    ok(said.returncode == 0 and good, "spark-shell bar off --desktop with the tray on: no host, the line's bar alone", (said.said[-200:], saw))
    untouched("the bar hidden, the tray on")
    reread()
    good, saw = hidden()
    ok(good and d.bars(False) == ["spark-line"], "a real reload with the bar hidden: the config's own bar runs the line, alone", (saw, d.lines.read_text()))
    bus = tray_bus(d)   # before the host starts: it reaches the bus sway was started with
    said = verb("on", "--desktop")
    good, saw = stands("top", 1)
    ok(said.returncode == 0 and good, "spark-shell bar on --desktop after it: the bar and one host, and the config's bar that ran the line has ended", (said.said[-200:], saw))
    untouched("the bar shown after a reload, the tray on")
    tray_items()
    said = verb("right")
    host = settle(lambda: d.bars(True), 5) or []
    conf = json.loads(d.sway("-r", "-t", "get_bar_config", host[0])) if host else {}
    ok(said.returncode == 0 and len(host) == 1 and conf.get("mode") == "dock" and conf.get("position") == "top"
       and conf.get("outputs") == [first["name"]] and not conf.get("gaps", {}).get("left"),
       "the native companion uses the row Sway leaves beside the rail, with no inline gap to clip the app icons", (said.said[-200:], conf))
    verb("top")
    said = verb("tray", "off")
    good, saw = stands("top", 0)
    ok(said.returncode == 0 and good and d.bar_env().get("BAR_TRAY_WIDTH") == "0", "spark-shell bar tray off: no host, and no strip of the bar's kept clear", (said.said[-200:], saw))
    untouched("the tray off")
    bus.terminate()
    bus.wait(10)
    reread()
    good, saw = stands("top", 0)
    ok(good and d.take() == d.own, "a real reload with the tray off: no bar of sway's", saw)
    said = verb("bottom"), verb("top")
    good, saw = stands("top", 0)
    ok(all(one.returncode == 0 for one in said) and good, "the bar moved and moved back, the second verb while the first one's bar is new: it stands at the top", saw)
    untouched("the bar moved and moved back")
    d.shot("live")
    # where no spark-bar runs sway's own bar draws the line: the same verbs make it anew, and reload nothing
    verb("off", "--desktop")
    hidden()
    none = {"SPARK_SHELL_BAR": str(d.work / "none")}

    def swaybar(edge):
        kept = settle(lambda: len(d.bars(False)) == 1 and not d.bars(True) and all(bool(over) == (edge == "top") and bool(under) == (edge == "bottom") for over, under in d.room().values()), 10)
        return bool(kept), (d.room(), d.bars(False), d.bars(True))
    for words, edge in ((("on", "--desktop"), "top"), (("bottom",), "bottom"), (("tray", "on"), "bottom"), (("top",), "top"), (("tray", "off"), "top")):
        said = verb(*words, **none)
        good, saw = swaybar(edge)
        ok(said.returncode == 0 and good, "with no spark-bar here, spark-shell bar %s: sway's own bar, one of them, at the %s of both screens" % (" ".join(words), edge), (said.said[-200:], saw))
        untouched("sway's own bar, " + " ".join(words))
    said = verb("off", "--desktop", **none)
    good, saw = hidden()
    ok(said.returncode == 0 and good, "with no spark-bar here, spark-shell bar off --desktop: sway's own bar unseen, and its loop runs", (said.said[-200:], saw))
    untouched("sway's own bar hidden")


def heat(d):
    """The heat as measured (#a4-temperature): a processor's sensor at 47, 105 and -5 degrees, the heat shown and
    pinned. Its number and its gauge are drawn at each, its label says the degrees as measured, every module that
    was drawn still is, and nothing moves: at three characters the degree sign gives way."""
    enter("heat", "the heat as measured on spark-bar: 105 and -5 degrees, every module drawn and nothing moved")
    (d.work / "sys/class/hwmon/hwmon0").mkdir(parents=True, exist_ok=True)
    d.machine("class/hwmon/hwmon0/name", "k10temp\n")
    d.machine("class/hwmon/hwmon0/temp1_input", "47000\n")
    for words in (("module", "temperature", "shown"), ("module", "temperature", "gauge")):
        said = d.shell("bar", *words)
        ok(said.returncode == 0, "spark-shell bar %s: the heat on the bar" % " ".join(words), said.said[-200:])
    mild = d.until(lambda s: s.find("temperature.pct") and s.named("temperature.name") == tl("temperature %s", "47\u00b0C"), "the heat at 47 degrees, pinned", 20)
    for text, said in (("105000", "105"), ("-5000", "-5")):
        d.machine("class/hwmon/hwmon0/temp1_input", text + "\n")
        now = d.until(lambda s, said=said: s.named("temperature.name") == tl("temperature %s", "%s\u00b0C" % said), "the heat at %s degrees" % said, 20)
        d.shot("heat-" + said)
        moved = stays(mild.rects(), now.rects())
        ok(now.find("temperature.pct") and now.find("temperature.gauge") and not moved and set(now.rects()) == set(mild.rects()),
           "the heat at %s degrees: its number and its gauge drawn, every module that was drawn still is, and nothing moved" % said, (now.brief(), moved))
    d.machine("class/hwmon/hwmon0/temp1_input", "47000\n")
    d.shell("bar", "module", "temperature", "hidden")


def touch_tray(d):
    """Wait for the application's callback on each path, including the compact list."""
    marker = d.run / "spark-shell-bar.probe"
    receipt = d.run / "tray-actions"
    receipt.write_text("")
    marker.touch()
    clients = []
    try:
        d.shell("bar", "right")
        d.shell("bar", "tray", "on")
        d.until(lambda s: s.status == "ok" and s.bar().edge == "right" and s.bar().height == H, "integrated rail")
        for count, target, callback in ((1, "tray-1", "/StatusNotifierItem"), (25, "tray", "/Proof/0")):
            client = subprocess.Popen([sys.executable, "-I", str(REPO / "test" / "tray_standin.py"), "32", str(receipt), str(count)],
                                      env=d.env, stdout=subprocess.PIPE)
            d.children.append(client)
            clients.append(client)
            wait_for(lambda: select.select([client.stdout], [], [], 0)[0], "tray registration")
            assert client.stdout.readline().strip() == b"registered"
            s = d.until(lambda st: st.find(target), "integrated " + target)
            x = W - s.bar().width
            t = s.find(target)
            d.finger.tap(x + t.mid, t.y + t.h // 2)
            if count > 1:
                # Tap the second app. The last row is a hint, the list fills all whole rows.
                top = min(max(0, t.y - (H // 44 * 44) // 2), H % 44)
                wait_for(lambda: (224, 64, 32) in d.grab(x - 360, top + 44, 44, 44).colors(), "compact icons")
                d.finger.tap(x - 100, top + 66)
            ok(settle(lambda: receipt.read_text().splitlines() == [callback]),
               "touch: integrated %s activation reaches the intended app" % ("inline" if count == 1 else "compact"), receipt.read_text())
            receipt.write_text("")
    finally:
        marker.unlink(missing_ok=True)
        for client in clients:
            client.terminate()
            client.wait(10)
        d.shell("bar", "tray", "off")
        d.shell("bar", "top")


def rails(d):
    enter("rails", "four edges through spark-shell, one reservation, no rotation writes")
    d.until(lambda s: s.status == "ok", "the initial bar")
    terminal = d.terminal("rail-proof")
    if TOUCH:
        # The native companion and Home meet at the top corners. Keep the touchscreen's original
        # mapped size for these taps, before the orientation checks change it.
        bus = tray_bus(d)
        d.touch_on()
        d.shell("bar", "tray", "on")
        for edge in ("right", "left"):
            d.shell("bar", edge)
            s = d.until(lambda st: st.status == "ok" and st.bar().edge == edge, "the rail beside the native tray")
            width = s.bar().width
            area = (width if edge == "left" else 0, BAR, W - width, H - BAR)
            ok(settle(lambda: d.area() == area), "touch: the companion leaves the %s rail clear" % edge, (d.area(), area))
            # Sway 1.9 assigns the corner to the newer dock, 1.10 to the older one.
            # Tap Home inside its actual surface, including any row above it.
            d.shot("corner-" + edge)
            s = d.until(lambda st: st.bar() and st.bar().edge == edge and st.find("menu"), "Home beside the tray")
            home = s.find("menu")
            top = H - s.bar().height
            ok(top in (0, BAR) and home.y == 0 and home.h >= 44,
               "touch: Home starts at row %d on the %s rail" % (top, edge), (home.rect, top))
            before = len(d.opened())
            d.finger.tap((0 if edge == "left" else W - width) + home.mid, top + home.y + home.h // 2)
            ok(settle(lambda: any(line.endswith("spark-shell dialog") for line in d.opened()[before:]), 10),
               "touch: Home opens at the %s corner beside the tray" % edge, d.opened()[before:])
        d.shell("bar", "top")
        d.shell("bar", "tray", "off")
        touch_tray(d)
        d.touch_off()
        bus.terminate()
        bus.wait(10)
    for edge in ("right", "left"):
        result = d.shell("bar", edge)
        ok(result.returncode == 0, "spark-shell bar " + edge, result.said)
        saved = d.settings.read_bytes()
        for width, height in ((760, 1200), (1200, 760), (760, 1200)):
            d.sway("output", OUT, "mode", "%dx%d" % (width, height))
            d.space = width, height
            s = d.until(lambda st: st.status == "ok" and st.bar().edge == edge and st.bar().height == height, "upright rail")
            thick = s.bar().width
            area = (thick if edge == "left" else 0, 0, width - thick, height)
            ok(settle(lambda: d.area() == area and d.node(terminal.pid)["rect"]["width"] == area[2]),
               "%s reserves only its width at %dx%d" % (edge, width, height), (d.area(), area))
            targets = s.targets()
            ok(targets[0].id == "menu" and all(t.w == thick and t.h >= 44 and t.y >= 0 and t.y + t.h <= height for t in targets)
               and all(a.y + a.h <= b.y for a, b in zip(targets, targets[1:])),
               "upright targets fit in one column", s.rects())
            ok(saved == d.settings.read_bytes(), "orientation changes leave the profile intact")
        d.shot("rail-" + edge)
    # Try the very same side drag below and above the minimum. A rejected
    # side must not fall through to Bottom, even below the horizontal midpoint.
    d.shell("bar", "top")
    for height, valid in ((234, False), (600, True)):
        d.sway("output", OUT, "mode", "1100x%d" % height)
        d.space = 1100, height
        s = d.until(lambda st: st.status == "ok" and st.bar().edge == "top" and st.bar().width == 1100 and st.parts(), "Top for drag")
        wait_for(lambda: d.area() == (0, BAR, 1100, height - BAR), "the resized workspace")
        # Sway 1.9 clears pointer focus on any output configuration,
        # including the wallpaper command a resize schedules asynchronously.
        # Finish that work before starting either grab.
        d.shell("desktop", "--screens")
        wait_for(lambda: not any("--screens" in cmdline(pid) for pid in d.ours()), "the resize helpers to finish", 30)
        saved = d.settings.read_bytes()
        # Sway can commit the workspace size before the pointer has entered
        # the resized surface. Prove the grab in both cases: no guide alone
        # could also mean that the press missed the bar.
        s = d.over(s.find("menu"))
        end = s.spaces()[-1]
        bare = (end.x + end.w + s.parts()[0].x) // 2
        d.move(bare, BAR // 2)
        d.until(lambda st: not st.hovered(), "pointer over the bar's ground")
        d.button(True)
        try:
            d.move(bare, BAR // 2 + 8)
            d.move(bare, 90)
            copied, detail = menu_seen(d, s.find("menu").x, 90 - BAR // 2)
            ok(copied, "the bar follows the pointer before the %d px drop" % height, detail)
            y = height * 2 // 3
            d.move(1098, y)
            def guide():
                # The moving copy crosses the guide. Sway versions stack
                # the two differently, so check both uninterrupted lengths.
                strip = d.grab(1097, 0, 3, height)
                start = y + BAR // 2
                pieces = strip.part(0, 0, 3, y - BAR // 2), strip.part(0, start, 3, height - start)
                lit = (near(c, d.tones["accent"]) for piece in pieces for c in piece.colors())
                return all(lit) if valid else any(lit)
            ok(settle(guide, 5 if valid else 1) == valid, "right guide matches available height %d" % height)
            d.shot("right-preview-%d" % height)
        finally:
            d.button(False)
        if valid:
            d.until(lambda st: st.bar() and st.bar().edge == "right", "the previewed rail commits")
        else:
            time.sleep(1)
            ok(d.state().bar().edge == "top" and saved == d.settings.read_bytes(), "invalid side drag stays on Top")
        d.shot("right-drop-%d" % height)
    d.shell("bar", "bottom")
    d.sway("output", OUT, "mode", "760x234")
    d.space = 760, 234
    saved = d.settings.read_bytes()
    result = d.shell("bar", "right")
    ok(result.returncode != 0 and saved == d.settings.read_bytes() and d.conf("BAR_POSITION") == "bottom",
       "a rejected placement preserves the previous edge and profile", result.said)


def docks(d):
    """The on-screen keyboard docks at once (#a5-touch-home): turned on with no event sent after it, the windows' area
    is shorter by its strip within a second, and whole again once it is off. It waited for a first event before."""
    enter("docks", "the on-screen keyboard docked within a second of spark-shell keyboard osk on, with no event sent")
    space = d.focused_space()
    at = time.time()   # the bar's own strip docked first: the area without the keyboard is the one under the bar
    while time.time() - at < 20 and (d.area(space) or (0, 0, 0, 0))[1] == 0:
        time.sleep(0.05)
    before = d.area(space)
    ok(before is not None and before[1] > 0, "the bar docked before the keyboard: the windows' area %s" % (before,), before)
    # Only synthetic input, in the proof's own seat. Read raw bytes so the function key is observable.
    heard = d.work / "keyboard-keys"
    terminal = subprocess.Popen([d.real_foot, "--app-id", "proof-input", "sh", "-c", 'stty raw -echo && exec cat > "$1"', "sh", str(heard)],
                                env=d.env, cwd=str(d.work), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d.children.append(terminal)
    target = wait_for(lambda: heard.exists() and (d.node(terminal.pid) or {}).get("focused") and d.sway_focus(), "the proof input window")
    said = d.shell("desktop", "keyboard", "osk", "on")
    if said.returncode != 0:   # the keyboard's own words from sway's log, beside the verb's
        try:
            said.said += " | sway's log: " + " / ".join(l.strip() for l in (d.work / "sway.log").read_text(errors="replace").splitlines() if "keyboard" in l)[-600:]
        except OSError:
            pass
    ok(said.returncode == 0, "spark-shell desktop keyboard osk on", said.said[-800:])
    at = time.time()
    while time.time() - at < 5 and (d.area(space) or before)[3] > before[3] - 100:   # the strip: hundreds of pixels
        time.sleep(0.05)
    took, after = time.time() - at, d.area(space)
    d.shot("docked")
    # what the keyboard said, where it says it: started by sway's exec, its errors go to sway's log (red on #236:
    # the record that tells a sway it cannot bind from a slow start)
    try:
        said_kb = [l.strip() for l in (d.work / "sway.log").read_text(errors="replace").splitlines() if "keyboard" in l][-8:]
    except OSError:
        said_kb = ["no sway log"]
    ok(after is not None and after[3] <= before[3] - 100 and took <= 1.0,
       "the keyboard docked in %.2f s (at most 1): the windows' area %s, %s before" % (took, after, before), (took, after, before, said_kb))
    if after and before:
        # A headless 1920 x 1080 output has no EDID. The 65% layout has 16 units of 72 px.
        height = before[3] - after[3]
        # The layer is anchored to the output. The workspace rect can have outer gaps.
        top = H - height
        ok(0 < height * 100 <= H * 33, "the entire keyboard including the controls fits within 33 percent", height)
        mid = before[1] + (top - before[1]) // 2
        # Start the pointer part only once the keyboard has docked without any input.
        d.pointer.close()
        d.pointer = Pointer(d.env)
        d.layout()
        time.sleep(0.3)
        d.shot("keyboard-ready")
        strip = 54
        d.click(1320, top + strip // 2)
        floated = settle(lambda: d.area(space) == before)
        ok(floated and d.sway_focus() == target, "float leaves the terminal focused and restores the workspace", d.sway_focus())
        if floated:
            time.sleep(0.3)
            # Hold the title well beyond the grip. Only its band moves the keyboard here.
            d.move(820, mid + strip // 2)
            d.button(True)
            d.move(12, mid + height // 2)
            time.sleep(0.3)
            d.shot("keyboard-preview")
            d.button(False)
            place = d.run / "spark-shell-bar.keyboard.place"
            snapped = settle(lambda: place.exists() and place.read_text().startswith("left "))
            ok(snapped and d.sway_focus() == target, "dragging the band snaps left without taking focus", d.sway_focus())
            if snapped:
                time.sleep(0.3)
                d.shot("keyboard-snapped")
                # The grab is at the top. Releasing it at the middle puts the snapped top near that point.
                bounds = d.run / "spark-shell-bar.keyboard.bounds"
                y = before[1] + int(bounds.read_text().split()[1])
                d.click(981, y + strip // 2)
                ok(settle(lambda: d.area(space) == after) and d.sway_focus() == target, "one tap redocks with focus intact", d.sway_focus())
        if d.area(space) == after:
            time.sleep(0.3)
            row = (height - strip - 5) // 5
            d.click(1143, top + strip + 4 * row + row // 2)
            d.shot("keyboard-fn")
            for _ in range(2):
                d.click(1286, top + strip + row // 2)
            ok(settle(lambda: heard.read_bytes() == b"\x1b[24~="), "fn then = sends f12 once, then = to the same terminal", heard.stat().st_size)
            d.move(546, top + strip + 2 * row + row // 2)
            d.button(True)
            repeated = settle(lambda: heard.read_bytes().endswith(b"aaa"), 4)
            d.button(False)
            time.sleep(0.3)
            size = heard.stat().st_size
            time.sleep(0.3)
            ok(repeated and heard.stat().st_size == size, "a held letter repeats and stops on release", size)
            d.click(1460, top + strip // 2)
            ok(settle(lambda: d.area(space) == before) and d.sway_focus() == target, "hide restores the workspace without taking focus", d.sway_focus())
    said = d.shell("desktop", "keyboard", "osk", "off")
    at = time.time()
    while time.time() - at < 10 and d.area(space) != before:
        time.sleep(0.05)
    ok(said.returncode == 0 and d.area(space) == before, "spark-shell desktop keyboard osk off: the windows' area whole again", (said.said[-200:], d.area(space)))


def more_docked(d):
    """The compositor's workspace excludes the dock. Check actual pixels, including the focus stripe."""
    enter("more-docked", "More stays between the bar and the docked keyboard")
    d.until(lambda s: s.status == "ok", "the initial bar")
    d.terminal("more-proof")
    for edge in ("top", "bottom", "left", "right"):
        side = edge in ("left", "right")
        width, height = (850, 520) if side else (496, 460)
        d.shell("bar", edge)
        d.sway("output", OUT, "mode", "%dx%d" % (width, height))
        d.space = width, height
        d.until(lambda s: s.status == "ok" and s.bar().edge == edge and s.find("more"), "More on " + edge)
        d.shell("desktop", "keyboard", "osk", "on")
        area = wait_for(lambda: d.area() if d.area() and d.area()[3] < height - 100 else None, "docked keyboard")
        x, y, w, h = area
        dock = height - h - (0 if side else BAR)
        # The keyboard reserves space before the next status line can add
        # its control. That control may move More and resize the open list.
        d.ask_touch_line()
        ready = d.until(lambda s: s.status == "ok" and s.find("more") and (s.find("osk.name") or "osk" in s.bar().dropped),
                        "the keyboard control in the strip or in More")
        t = ready.find("more")
        if side:
            d.move(t.mid if edge == "left" else w + t.mid, t.y + t.h // 2)
        else:
            d.move(t.mid, BAR // 2 if edge == "top" else h + BAR // 2)
        time.sleep(0.3)
        keys = d.grab(x, height - dock, w, dock).data
        d.button(True)
        d.button(False)
        d.until(lambda s: s.focused() == "more", "More takes focus")

        def stripe():
            img = d.grab(x, y, w, h)
            # Find a complete vertical focus stripe in the work area, even on font variants.
            for col in range(w):
                rows = [j for j in range(h) if near(img.px(col, j), d.tones["accent"])]
                if len(rows) == 44 and rows[-1] - rows[0] == 43:
                    return x + col + 20, y + rows[0] + 22
            return []

        first = wait_for(stripe, "a complete first focused row on " + edge)
        d.shot("more-" + edge)
        d.key("Up")
        ok(settle(lambda: stripe() not in ([], first)), edge + " More scrolls to a complete last row")
        d.shot("more-last-" + edge)
        if edge in ("top", "bottom"):
            # A finger and the left button take this same path. Drag down from
            # the first visible row to reveal earlier rows without opening one.
            before = len(d.opened())
            d.move(*first)
            d.button(True)
            d.move(first[0], first[1] + 88)
            d.button(False)
            ok(settle(lambda: stripe() == first) and not d.opened()[before:], edge + " More scrolls without activating the pressed row")
            d.shot("more-swipe-" + edge)
        ok(d.grab(x, height - dock, w, dock).data == keys, edge + " More leaves the keyboard clear")
        d.key("Escape")
        d.until(lambda s: s.focused() == "more", "focus back on More")
        wait_for(lambda: not stripe(), "the menu closed")
        d.key("Return")
        first = wait_for(stripe, "reopened More")
        d.key("Up")
        last = wait_for(lambda: (at := stripe()) and at != first and at, "Bar settings in view")
        before = len(d.opened())
        if edge in ("top", "left"):
            d.click(*last)
        else:
            d.key("Return")
        ok(settle(lambda: any(cmd.endswith("spark-shell dialog bar") for cmd in d.opened()[before:])),
           edge + " More opens Home's Bar settings", d.opened()[before:])
        d.shell("desktop", "keyboard", "osk", "off")
        d.sway("output", OUT, "mode", "%dx%d" % (W, H))
        d.space = W, H
        wait_for(lambda: d.area() and d.area()[3] == (H if side else H - BAR), "keyboard gone")


def session(d, parts):
    """One desktop of the proof's: started, its parts run, ended."""
    global gate
    atexit.register(d.stop)
    on_failure[:] = [d.keep_failure]
    try:
        d.start()
        for part in parts:
            at = time.time()
            try:
                part(d)
            except AssertionError as e:
                ok(False, str(e))
            except Exception as e:   # a part that could not go on fails, and the next one starts from rest
                traceback.print_exc()
                ok(False, "the checks could not go on: %s: %s" % (type(e).__name__, e))
            if os.environ.get("BAR_PROOF_TIMES"):
                print("  time %s: %.1f s" % (part.__name__, time.time() - at), flush=True)
    except AssertionError as e:
        ok(False, str(e))
    finally:
        d.stop()
    gate = "lifecycle"
    ok(d.left == [], "the session over: the bar, its keeper and its status%s ended with their sway, by themselves" % (", the pad and its keeper" if d.padded else ""), (d.left, "waited %s s" % getattr(d, "waited", None)))


def main():
    fenced()
    print("bar proof: words in %s, %d from %s" % (LANG_CODE, len(WORDS), "lang/%s.po" % LANG_CODE if WORDS else "no catalog"), flush=True)   # a LANG that stops reaching the proof shows here
    for tool in ("sway", "swaymsg", "foot", "grim", "wtype", "jq"):
        if not shutil.which(tool):
            raise SystemExit("missing native tool: " + tool)
    binary = bar_binary()
    evidence = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="bar-proof.", dir="/var/tmp"))
    evidence.mkdir(parents=True, exist_ok=True)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))   # the bar is ended with ABRT here: no core file of it
    began = time.time()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda number, _: sys.exit(128 + number))
    only = os.environ.get("BAR_PROOF_PARTS", "").split()   # the parts by name, for a run of some of them
    # Give keyboard input its own seat and output. The other checks change the devices,
    # reload sway and add and remove outputs in their session.
    for desk, parts in ((Desk, (lifecycle, identity, behavior, states, accessibility, geometry, pad, pad_order, relook, names, heat)),
                        (Desk, (docks,)), (Desk, (more_docked,)), (Desk, (rails,)), (Live, (live,))):
        parts = [part for part in parts if not only or part.__name__ in only]
        if parts:
            session(desk(evidence.resolve(), binary), parts)
    took = time.time() - began
    counted = ", ".join("%s %d" % (name, good + bad) for name, (good, bad) in tally.items())
    print("bar proof: %s (%s) in %d s; the screens are in %s" % ("every gate holds" if failed == 0 else "%d failed" % failed, counted, took, evidence))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
