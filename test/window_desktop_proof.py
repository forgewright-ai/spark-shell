#!/usr/bin/env python3
"""Prove the window keys on a separate headless sway with a real foot:
python3 test/window_desktop_proof.py. A throwaway HOME and a sway of its
own. Drives spark-shell desktop window as Super+Ctrl+arrow and Super+minus
do and reads where foot lands: Up fills the area, Down twice minimizes, Right
then Down is the bottom right quarter, and the window minimized last comes
back at its place. A window's box is its rect with the title band above it.
foot rounds a floating window down to whole cells, so a place holds when the
corner is the place's and the size is the place's or up to an eighth less.

The sway it starts takes from spark-shell's own render the gaps, the title
band and its frame, the font and the rule for a new window (#262, #265),
with a bar at the top. Then: the area stands 16 pixels in from the screen's
edges and a window has a frame of 1; two windows the keys placed in the top quarters,
and a third foot opens floating in the bottom half; all four places taken, a
fifth opens at two thirds, centered, on top; a workspace with a tiled window
tiles a new one (#262). Two foot windows on the halves, no tiled window: the
space for windows changes and both move to the halves of the space as it is
now, then back; a window dragged by hand stays where it was dragged (#264).
The space changes by spark-winpad docked at the left as a toolbar when
SPARK_SHELL_WINPAD names a build (the pad runs spark-shell desktop window refit
when its strip changes), else by spark-shell bar size, the bar at the top
taller, then thin again (bar size runs the refit after the bar's new
height). Then the space changes and comes back between two refits (#273):
a strip like the pad's, from a client of the proof's own, shown and gone
with nothing between, and the refit after puts the halves back, their
places kept; with a pad build, its strip shown and gone as fast as the keys
go, ten times, the halves at their places each time. Last the keys
themselves (v0.175), through sway's own bindings from the render on a
virtual keyboard, the pad at the left: the table's steps, a window to the
pad with its entry given the keyboard and back, Esc with a window in sight
and with none, Enter, a click on the window in focus, held keys taking one
step, Super+arrow from a floating half to the tile behind it and back, and
on a second screen of another size two quick taps sending a window there
(floating, over the whole screen, tiled, and from the pad) while one tap
acts on its own screen. Then float or tile (v0.176), the second screen turned to 1200x1920: a foot that
asks for 1100 by 1350 floats at that size there, centered, and fits the 1920x1080 screen moved by a key, by
sway itself (the pad has it fit) and from the pad; tiled again a window goes back to the spot it left and floats
again at the size it had; placing one of two tiles leaves the other where it stood, free; home opened with the
focus in a floating group (Super+v on a floating window) floats alone, centered (v0.176.3). With a pad build and
grim, the tile-or-float button at a title's right end: a click floats the window and its sign says so in the same cells,
and dragged by its title the window takes the button along. Needs sway, swaymsg, foot, wtype and python3."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
from desk import Pointer, fenced  # noqa: E402  the virtual pointer, and the fence a proof starts behind
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + str(detail)))
    failed += 0 if cond else 1


def wait_for(read, description, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        value = read()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("timed out: " + description)


def settle(read, seconds=6):
    """read() until it holds; False when it never does in that time."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            if read():
                return True
        except (TypeError, KeyError):
            pass   # a window is out of the tree for a moment while sway moves it between tiled and floating
        time.sleep(0.1)
    return False


def nodes(node):
    yield node
    for key in ("nodes", "floating_nodes"):
        for child in node.get(key, []):
            yield from nodes(child)


def fills(got, want):
    """Does the window fill its place? A client that rounds its size down to its own grid leaves up to
    LAYOUT_PLACE_ROUND over, and the desktop splits that between the two sides, so the window sits
    anywhere from the place's corner to the corner plus what it left over."""
    gx, gy, gw, gh = got
    wx, wy, ww, wh = want
    ox, oy = max(0, min(16, ww - gw)), max(0, min(16, wh - gh))
    return (wx - 2 <= gx <= wx + ox + 2 and wy - 2 <= gy <= wy + oy + 2
            and ww - ww // 8 <= gw <= ww + 2 and wh - wh // 8 <= gh <= wh + 2)


def places(area):
    x, y, w, h = area["x"], area["y"], area["width"], area["height"]
    return {"top half": (x, y, w, h // 2), "maximized": (x, y, w, h),
            "bottom half": (x, y + h // 2, w, h - h // 2), "left half": (x, y, w // 2, h),
            "right half": (x + w // 2, y, w - w // 2, h),
            "top left quarter": (x, y, w // 2, h // 2), "top right quarter": (x + w // 2, y, w - w // 2, h // 2),
            "bottom left quarter": (x, y + h // 2, w // 2, h - h // 2),
            "bottom right quarter": (x + w // 2, y + h // 2, w - w // 2, h - h // 2)}


def rect(node):
    """The window's box: its rect and the title band above it."""
    r, d = node["rect"], node.get("deco_rect") or {}
    band = d.get("height", 0)
    return (r["x"], r["y"] - band, r["width"], r["height"] + band)


class Strip:
    """A strip like the pad's, kept at the left edge by a client of its own: a layer surface on the
    background with an exclusive zone, one transparent pixel so sway maps it and holds its zone. It runs
    no refit, so the area changes and comes back with nothing between. Speaks the Wayland wire protocol
    itself (registry, sync, wl_compositor, wl_shm, zwlr_layer_shell_v1)."""

    def __init__(self, env):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect(str(Path(env["XDG_RUNTIME_DIR"]) / env["WAYLAND_DISPLAY"]))
        self.next, self.buf, self.globals, self.serial = 2, b"", {}, None
        self.req(1, 1, struct.pack("I", self.new()))   # wl_display.get_registry: object 2
        self.sync()
        self.compositor, self.shm, self.shell = (self.bind(name, version) for name, version in
                                                 (("wl_compositor", 4), ("wl_shm", 1), ("zwlr_layer_shell_v1", 1)))
        fd = os.memfd_create("strip")
        os.ftruncate(fd, 4)
        self.pool = self.new()
        message = struct.pack("II", self.shm, (16 << 16) | 0) + struct.pack("Ii", self.pool, 4)   # wl_shm.create_pool, the fd beside
        self.sock.sendmsg([message], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", fd))])
        os.close(fd)
        self.buffer = self.new()
        self.req(self.pool, 0, struct.pack("IiiiiI", self.buffer, 0, 1, 1, 4, 0))   # create_buffer: 1x1, argb8888
        self.sync()

    def new(self):
        self.next += 1
        return self.next - 1

    def req(self, obj, op, args=b""):
        self.sock.sendall(struct.pack("II", obj, ((8 + len(args)) << 16) | op) + args)

    def bind(self, name, version):
        nid = self.new()
        text = name.encode() + b"\0"
        self.req(2, 0, struct.pack("II", self.globals[name], len(text)) + text + b"\0" * (-len(text) % 4)
                 + struct.pack("II", version, nid))
        return nid

    def sync(self):
        done = self.new()
        self.req(1, 0, struct.pack("I", done))
        while True:
            while len(self.buf) < 8 or len(self.buf) < struct.unpack("II", self.buf[:8])[1] >> 16:
                part = self.sock.recv(65536)
                if not part:
                    raise RuntimeError("the compositor closed the strip's connection")
                self.buf += part
            obj, head = struct.unpack("II", self.buf[:8])
            size, op = head >> 16, head & 0xffff
            data, self.buf = self.buf[8:size], self.buf[size:]
            if obj == 1 and op == 0:
                raise RuntimeError("Wayland error: %r" % data)
            if obj == 2 and op == 0:   # wl_registry.global
                n = struct.unpack("I", data[4:8])[0]
                self.globals[data[8:8 + n - 1].decode()] = struct.unpack("I", data[:4])[0]
            if obj == getattr(self, "layer", None) and op == 0:   # zwlr_layer_surface_v1.configure
                self.serial = struct.unpack("I", data[:4])[0]
            if obj == done:
                return

    def show(self, thick):
        self.surface, self.layer = self.new(), None
        self.req(self.compositor, 0, struct.pack("I", self.surface))   # create_surface
        self.layer = self.new()
        name = b"strip\0\0\0"
        self.req(self.shell, 0, struct.pack("IIII", self.layer, self.surface, 0, 0) + struct.pack("I", 6) + name)   # background, sway's output
        self.req(self.layer, 1, struct.pack("I", 1 | 2 | 4))   # anchor: top, bottom, left
        self.req(self.layer, 0, struct.pack("II", thick, 0))
        self.req(self.layer, 2, struct.pack("i", thick))   # the exclusive zone
        self.req(self.surface, 6)   # commit: sway configures it
        self.sync()
        self.req(self.layer, 6, struct.pack("I", self.serial))   # ack_configure
        self.req(self.surface, 1, struct.pack("Iii", self.buffer, 0, 0))   # attach the pixel
        self.req(self.surface, 6)   # mapped: its zone is the area's
        self.sync()

    def hide(self):
        self.req(self.layer, 2, struct.pack("i", 0))   # the zone given back, as the pad's strip goes
        self.req(self.surface, 6)
        self.req(self.layer, 7)   # destroy
        self.req(self.surface, 0)
        self.sync()


def main():
    fenced()
    root = Path(tempfile.mkdtemp(prefix="window-proof."))
    runtime = root / "run"
    runtime.mkdir(mode=0o700)
    env = {**os.environ, "HOME": str(root), "SPARK_SHELL_ROOT": str(root / "sysroot"), "XDG_CONFIG_HOME": str(root / ".config"),
           "XDG_STATE_HOME": str(root / ".local/state"), "XDG_DATA_HOME": str(root / ".local/share"),
           "XDG_RUNTIME_DIR": str(runtime), "WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman",
           "WLR_LIBINPUT_NO_DEVICES": "1", "SPARK_SHELL_NO_APPLY": "1", "SPARK_SHELL_PTS_DIR": str(root / "pts"),
           "SPARK_SHELL_DIALOG_URL": "none", "SPARK_SHELL_FONT_URL": "none", "SPARK_SHELL_SEMANTIC_URL": "none"}
    for name in ("SWAYSOCK", "I3SOCK", "WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "SPARK_SHELL_WINPAD"):
        env.pop(name, None)   # never the desktop this runs on, nor its session bus
    pad = os.environ.get("SPARK_SHELL_WINPAD", "")
    # a bar where the family has swaybar (openSUSE has none on PATH); PROOF_NO_BAR proves that case here
    bar_here = shutil.which("swaybar") is not None and not os.environ.get("PROOF_NO_BAR")
    pad = pad if pad and os.access(pad, os.X_OK) else ""
    settings = root / ".config/spark-shell"
    settings.mkdir(parents=True)
    # the pad at the left edge with or without a pad to show: the place keys read that edge (v0.175)
    (settings / "config").write_text("DESKTOP=sway\nDISPLAY_IDLE=0\nDISPLAY_LOCK=0\nBAR_TEXT=10\nWINPAD_PLACE=left center\n")

    def spark(*args):
        done = subprocess.run(["sh", str(REPO / "spark-shell"), *args], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)
        return (done.stdout + done.stderr).strip()

    # spark-shell's own render, no sway running yet: its gaps, its edge, the bar's font and the rule for a new window
    spark("bar", "size", "10")
    render = (root / ".config/sway/config").read_text()
    picked = [line for line in render.splitlines()
              if re.match(r"(gaps (inner|outer) |default_border |default_floating_border |for_window \[tiling\] |for_window \[app_id=\"spark-dialog\" tiling\] |font pango:|titlebar_|title_align )", line)]
    font = next((line.strip() for line in render.splitlines() if line.strip().startswith("font pango:")), "font pango:monospace 10")
    ok(len(picked) == 10 and "gaps outer 8" in picked and "gaps inner 8" in picked and "default_border normal 1" in picked
       and "titlebar_border_thickness 1" in picked and any(line.endswith("spark-shell desktop window new") for line in picked)
       and any(line.startswith('for_window [app_id="spark-dialog" tiling] ') for line in picked),
       "spark-shell's render: gaps of 8, a title band with a frame of 1, the rule for a new window (#262, #265) and home's", picked)
    # the window keys as the render binds them: Super+arrow, Super+Ctrl+arrow (a tap, two to the next screen), Super+Shift+arrow, Super+m, Super+minus
    binds = [line.strip() for line in render.splitlines()
             if re.match(r"\s*(set \$mod |bindsym (--no-repeat )?(\$mod|Mod4)\+((Ctrl|Shift)\+)?(Left|Right|Up|Down) |bindsym (\$mod|Mod4)\+(m|minus) )", line)]
    ok(len(binds) == 15 and any(re.match(r"bindsym --no-repeat (\$mod|Mod4)\+Ctrl\+Up .*desktop window tap up$", line) for line in binds)
       and any(re.match(r"bindsym (\$mod|Mod4)\+Left .*desktop window focus left$", line) for line in binds),
       "spark-shell's render binds Super+arrow to the focus in sight, Super+Ctrl+arrow to a tap, held keys not repeated (v0.175)", binds)
    config = root / "sway.conf"
    bar = ("bar {\n    position top\n    %s\n    status_command while :; do echo proof; sleep 60; done\n}\n" % font) if bar_here else ""
    config.write_text("output HEADLESS-1 mode 1920x1080\nxwayland disable\n%s\n%s\n%s" % ("\n".join(picked), "\n".join(binds), bar))
    children = [subprocess.Popen(["sway", "-c", str(config)], env=env, cwd=root,
                                 stdout=subprocess.DEVNULL, stderr=open(root / "sway.log", "w"))]
    try:
        sock = wait_for(lambda: next(iter(runtime.glob("sway-ipc.*.sock")), None), "sway's socket")
        display = wait_for(lambda: next((p.name for p in runtime.glob("wayland-*")
                                         if not p.name.endswith(".lock")), None), "the display")
        env.update({"SWAYSOCK": str(sock), "WAYLAND_DISPLAY": display})
        if pad:
            env["SPARK_SHELL_WINPAD"] = pad
        # a keyboard on the seat for the whole run, as the pad's proof keeps one: a headless sway has none, and the pad
        # takes the keyboard it is given only while one is there
        children.append(subprocess.Popen(["wtype", "-s", "900000"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

        def tree():
            out = subprocess.run(["swaymsg", "-t", "get_tree"], env=env, capture_output=True, text=True).stdout
            return json.loads(out or "null") or {}

        def msg(command):
            subprocess.run(["swaymsg", "--", command], env=env, capture_output=True, text=True)

        def node(ident):
            return next((n for n in nodes(tree()) if n.get("id") == ident), None)

        def foot():
            return next((n for n in nodes(tree()) if n.get("app_id") == "foot"), None)

        def workspace_of(ident):
            return next(w for w in nodes(tree()) if w.get("type") == "workspace"
                        and any(n.get("id") == ident for n in nodes(w)))

        def workspace(name):
            return next(w for w in nodes(tree()) if w.get("type") == "workspace" and w.get("name") == name)

        def footed():
            return {n["id"] for n in nodes(tree()) if n.get("app_id") == "foot"}

        def open_foot():
            before = footed()
            with tempfile.TemporaryFile() as errors:
                child = subprocess.Popen(["foot"], env=env, cwd=root,
                                         stdout=subprocess.DEVNULL, stderr=errors)
                children.append(child)

                def mapped():
                    ident = next(iter(footed() - before), None)
                    if ident is None and child.poll() is not None:
                        raise AssertionError("foot exited before mapping a window")
                    return ident

                try:
                    ident = wait_for(mapped, "a new foot window", 30)   # a busy runner: Ubuntu 26.04 took over 10 s once
                except AssertionError as exc:
                    errors.seek(0)
                    details = errors.read().decode("utf-8", "replace")[-4096:]
                    raise AssertionError("%s; foot status=%s; stderr=%s" % (exc, child.poll(), details)) from exc
            time.sleep(1.2)   # the rule's spark-shell decides, and foot answers the size it is given
            return ident

        children.append(subprocess.Popen(["foot"], env=env, cwd=root,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait_for(foot, "foot's window")
        time.sleep(0.5)   # the bar's height is in the area before it is read
        area = workspace_of(foot()["id"])["rect"]
        place = places(area)

        def key(word, ident=None):
            done = subprocess.run(["sh", str(REPO / "spark-shell"), "desktop", "window", word] + ([str(ident)] if ident else []),
                                  env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            time.sleep(0.6)   # foot answers the new size with its own, a frame later
            return (done.stdout + done.stderr).strip()

        # the table of 2026-11-28 with the pad at the left (v0.175): the tile to the top half, down to the whole area, the
        # bottom half, its left quarter, the pad; back; along the bottom, up the right, across to the whole area, the left
        # half, the pad, back
        steps = [("up", "top half"), ("down", "maximized"), ("down", "bottom half"), ("left", "bottom left quarter"),
                 ("left", "minimized"), ("restore", "bottom left quarter"), ("right", "bottom half"),
                 ("right", "bottom right quarter"), ("up", "right half"), ("left", "maximized"), ("left", "left half"),
                 ("left", "minimized"), ("restore", "left half"), ("up", "top left quarter")]
        def settled(limit=5):
            """-> foot's node and its rect once two reads 0.3 s apart agree, or the last at the limit: a restore from the pad
            moves the window over time, and once one read caught it on its way (Void, x 57 on its way to 16, 2026-12-17)"""
            end, last = time.monotonic() + limit, None
            while True:
                n = foot()
                got = rect(n) if n else None
                if got is not None and got == last or time.monotonic() > end:
                    return n, got
                last = got
                time.sleep(0.3)

        for word, where in steps:
            said = key(word)
            n, got = settled()
            ws = workspace_of(n["id"])["name"]
            if where == "minimized":
                ok(ws == "__i3_scratch" and "on the pad" in said, "%s: foot is minimized, on the pad" % word, (ws, said))
            else:
                ok(ws != "__i3_scratch" and fills(got, place[where]) and where in said,
                   "%s: foot is %s, %s" % (word, "maximized" if where == "maximized" else "on the " + where, got),
                   "want %s, said %r" % (place[where], said))

        # the air (#265): the area 16 pixels in from the screen where no bar is (outer 8 and inner 8), a window's frame 1 pixel
        # and its title band above its rect
        n = foot()
        ok(area["x"] == 16 and area["x"] + area["width"] == 1920 - 16 and area["y"] + area["height"] == 1080 - 16
           and (area["y"] > 16 if bar_here else area["y"] == 16),
           "the area stands 16 pixels in from the screen's edges%s (#265)" % (", below the bar" if bar_here else ", no bar here"), area)
        ok(n["current_border_width"] == 1 and n["window_rect"]["x"] == 1 and n["rect"]["x"] + n["window_rect"]["x"] == 17
           and n["deco_rect"]["height"] > 0 and n["rect"]["y"] == area["y"] + n["deco_rect"]["y"] + n["deco_rect"]["height"],
           "a window at the left edge: a frame of 1, its text 17 pixels from the screen's edge, its title band above it (v0.140)",
           (n["current_border_width"], n["rect"], n["window_rect"], n["deco_rect"]))

        # a new window (#262): on workspace 2, two windows the keys placed in the top quarters, then a third, a fourth, a fifth
        msg("workspace 2")
        a = open_foot()
        key("up")   # the whole area
        key("left")
        key("up")   # the top left quarter
        b = open_foot()   # the left half is under a, the right half free: b floats there by itself
        ok(node(b)["type"] == "floating_con" and fills(rect(node(b)), place["right half"]),
           "a foot opened beside a window the keys placed floats in the right half, the first place free (#262)", rect(node(b)))
        key("up")
        ok(fills(rect(node(a)), place["top left quarter"]) and fills(rect(node(b)), place["top right quarter"]),
           "two windows the keys placed in the top quarters", (rect(node(a)), rect(node(b))))
        c = open_foot()
        ok(node(c)["type"] == "floating_con" and fills(rect(node(c)), place["bottom half"]),
           "a third foot opens floating in the free bottom half, not under the two (#262)", rect(node(c)))
        key("left")
        d = open_foot()
        ok(node(d)["type"] == "floating_con" and fills(rect(node(d)), place["bottom right quarter"]),
           "no half free: a fourth opens in the bottom right quarter, the one place left (#262)", rect(node(d)))
        e = open_foot()
        er = rect(node(e))
        cw, ch = area["width"] * 2 // 3, area["height"] * 2 // 3
        centered = (abs(er[0] - (area["x"] + (area["width"] - cw) // 2)) <= 2
                    and abs(er[1] - (area["y"] + (area["height"] - ch) // 2)) <= 2)   # sway centers the size it gave; foot rounds it down from the corner
        ok(node(e)["type"] == "floating_con" and cw - cw // 8 <= er[2] <= cw + 2 and ch - ch // 8 <= er[3] <= ch + 2 and centered
           and workspace("2")["floating_nodes"][-1]["id"] == e,
           "every place taken: a fifth opens at two thirds, centered, on top (#262)", (er, area))
        msg("workspace 3")
        f = open_foot()
        g = open_foot()
        ok(node(f)["type"] == "con" and node(g)["type"] == "con",
           "a workspace with a tiled window tiles the new one (#262)", (node(f)["type"], node(g)["type"]))
        apart = node(g)["rect"]["x"] - (node(f)["rect"]["x"] + node(f)["rect"]["width"])
        ok(apart == 8, "two tiled windows side by side sit 8 pixels apart (#265)", (apart, node(f)["rect"], node(g)["rect"]))

        # Both resize-mode arrows describe the shared edge, even when the right tile owns focus.
        for focused in (f, g):
            msg(f"[con_id={focused}] focus")
            for arrow, step in (("left", -10), ("right", 10)):
                before = node(g)["rect"]["x"]
                spark("desktop", "window", "resize", arrow)
                wait_for(lambda: node(g)["rect"]["x"] == before + step, f"divider {arrow} from tile {focused}")
                ok(node(focused)["focused"], "moving the divider keeps keyboard focus", (focused, arrow))

        # the space for windows changes (#264): on workspace 4, two halves the keys placed and no tiled window
        if pad or bar_here:   # the space changes by the pad, else by the bar's text size; with neither, nothing here changes it
            msg("workspace 4")
            h = open_foot()
            key("left")
            i = open_foot()
            # A mapped client may still be committing its requested size.
            # Refit must start from two completed placements, as below on 5.
            ready = settle(lambda: fills(rect(node(h)), place["left half"])
                           and fills(rect(node(i)), place["right half"]))
            ok(ready,
               "two foot windows on the left and right halves, no tiled window", (rect(node(h)), rect(node(i))))
            assert ready, "the toolbar refit needs two fully placed windows"
            first = workspace("4")["rect"]
            j = None
            if pad:   # a third window on the pad shows it, docked at the left as a toolbar, and it keeps its strip
                j = open_foot()
                key("min", j)
                how = "spark-winpad docked at the left as a toolbar"
            else:
                spark("bar", "size", "30")
                how = "the bar at the top taller (spark-shell bar size 30)"
            changed = settle(lambda: workspace("4")["rect"] != first, 8)
            now = places(workspace("4")["rect"])
            moved = settle(lambda: fills(rect(node(h)), now["left half"]) and fills(rect(node(i)), now["right half"]), 8)
            ok(changed and moved, "%s: both windows move to the halves of the space as it is now (#264)" % how,
               (first, workspace("4")["rect"], rect(node(h)), rect(node(i))))
            # one of them dragged by hand, as Super+left-drag does; then the space comes back
            time.sleep(1.5)   # the second refit, a second after the first
            msg("[con_id=%d] move absolute position 700 400" % i)
            time.sleep(0.6)
            dragged = rect(node(i))
            second = workspace("4")["rect"]
            if pad:
                key("restore", j)   # the pad's last window back: the pad goes, and its strip with it
                how = "the pad gone"
            else:
                spark("bar", "size", "10")
                how = "the bar thin again (spark-shell bar size 10)"
            back = settle(lambda: workspace("4")["rect"] != second, 10)
            again = places(workspace("4")["rect"])
            home = settle(lambda: fills(rect(node(h)), again["left half"]), 8)
            time.sleep(2)   # the second refit, a second after the first
            ok(back and home and workspace("4")["rect"] == first,
               "%s: the window at its place takes the space back (#264)" % how, (workspace("4")["rect"], rect(node(h))))
            stays = rect(node(i))
            # sway itself moves a floating window a little when the corner of the space moves; the refit never moves it to its place
            ok(abs(stays[0] - dragged[0]) <= 48 and abs(stays[1] - dragged[1]) <= 48 and stays[2:] == dragged[2:]
               and not fills(stays, again["right half"])
               and not any(m.startswith("_spark-shell.place.") for m in node(i).get("marks", [])),
               "a window dragged by hand stays where it was dragged, and no longer holds a place (#264)",
               (dragged, stays, node(i).get("marks")))
            said = spark("desktop", "window", "refit")
            ok(said == "the windows the keys placed are at their places",
               "desktop window refit by hand: every placed window is at its place, nothing moves", said)
        else:
            print("  skip no pad and no swaybar here: the refit is proven on the families that have one", flush=True)

        # the space changes and comes back between two refits (#273): sway moves each floating window a little by
        # itself every time the area changes, so a strip shown and gone with no refit between leaves the placed
        # windows a few pixels off on the very area they were placed on; the refit after puts them at their places
        msg("workspace 5")
        west = open_foot()
        key("left")
        east = open_foot()
        full = workspace("5")["rect"]
        halves = places(full)

        def at_halves():
            return fills(rect(node(west)), halves["left half"]) and fills(rect(node(east)), halves["right half"])

        def placed(ident):
            return any(m.startswith("_spark-shell.place.") for m in node(ident).get("marks", []))

        # Placement is asynchronous: the compositor can report the new x
        # before foot has committed its new width. Start the refit scenario
        # only after its two halves exist, using the proof's normal deadline.
        ready = settle(at_halves)
        ok(ready, "two foot windows on the halves of workspace 5", (rect(node(west)), rect(node(east))))
        assert ready, "the refit scenario needs two fully placed windows"
        strip = Strip(env)
        strip.show(40)
        shown = settle(lambda: workspace("5")["rect"] != full, 4)
        strip.hide()
        gone = settle(lambda: workspace("5")["rect"] == full, 4)
        nudged = (rect(node(west)), rect(node(east)))
        said = spark("desktop", "window", "refit")
        settle(at_halves, 2)
        ok(shown and gone and at_halves() and placed(west) and placed(east),
           "a strip shown and gone with no refit between: the refit puts both halves back, and neither loses its place (#273)",
           (shown, gone, nudged, said, rect(node(west)), rect(node(east))))

        # the pad's own strip as fast as the keys go (#273): a third window on the pad and back, ten times, the second
        # key as soon as the strip holds the area, while the pad's refit for it runs; the halves at their places
        if pad:
            def bare(word, ident):   # the key alone, no wait for foot after it
                subprocess.run(["sh", str(REPO / "spark-shell"), "desktop", "window", word, str(ident)], env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)

            def area_now():   # workspace 5's area, read as fast as swaymsg answers
                out = subprocess.run(["swaymsg", "-t", "get_workspaces"], env=env, capture_output=True, text=True).stdout
                return next((w["rect"] for w in json.loads(out or "[]") if w.get("name") == "5"), full)

            key("left", west)   # placed anew, whatever the step before left
            key("right", east)
            third = open_foot()
            off = []
            for round_ in range(10):
                bare("min", third)
                end = time.time() + 2
                while time.time() < end and area_now() == full:   # no pause: back the moment the strip holds the area
                    pass
                bare("restore", third)
                if not settle(lambda: workspace("5")["rect"] == full and at_halves() and placed(west) and placed(east), 4):
                    off.append((round_, rect(node(west)), rect(node(east)), placed(west), placed(east)))
                    key("left", west)   # placed again for the next round
                    key("right", east)
            time.sleep(1)   # a refit that ran late moves nothing after the last round
            ok(not off and at_halves() and placed(west) and placed(east),
               "the pad's strip shown and gone as fast as the keys go, ten times: both halves at their places each time (#273)",
               (off, rect(node(west)), rect(node(east))))

        # the keys themselves (v0.175): sway's own bindings from spark-shell's render, pressed on a virtual keyboard, the
        # pad at the left edge. Super+Ctrl+arrow walks the table of 2026-11-28 and parks a window on the pad, whose entry then
        # has the keyboard; away from the pad it comes back with the keyboard; Esc leaves it there and gives the keyboard to
        # the window in sight, or keeps it with none; a click on a window takes it back, the one sway had in focus too
        def press(*keys, hold=0, twice=False):
            *mods, last = keys
            argv = ["wtype"]
            for m in mods:
                argv += ["-M", m]
            if hold:
                argv += ["-P", last, "-s", str(hold), "-p", last]
            else:
                argv += ["-k", last] + (["-s", "120", "-k", last] if twice else [])
            for m in reversed(mods):
                argv += ["-m", m]
            subprocess.run(argv, env=env, capture_output=True, timeout=10)

        def pad_keys(ready=False):   # intent and native acknowledgement from the same atomic snapshot
            state = runtime / "spark-shell-winpad.state"
            lines = state.read_text().splitlines() if state.exists() else []
            if ready and "keyboard 1" not in lines:
                return None
            words = next((line.split() for line in lines if line.startswith("keys ")), [])
            return (words[1], int(words[2])) if len(words) == 4 else None

        def focused():
            return next((n["id"] for n in nodes(tree()) if n.get("focused") and n.get("type") in ("con", "floating_con")), None)

        def keyboard():   # a failed key's record (#358): the window with the keyboard and a tap still waiting, if any
            tap = runtime / "spark-shell-window.tap"
            return "focus %s, waiting tap %r" % (focused(), tap.read_text().strip() if tap.exists() else None)

        def parked(ident):
            return workspace_of(ident).get("name") == "__i3_scratch"

        def screen_of(ident):
            return next(o["name"] for o in tree()["nodes"] if any(n.get("id") == ident for n in nodes(o)))

        def at(ident, where, ws):
            return fills(rect(node(ident)), places(workspace(ws)["rect"])[where])

        pointer = Pointer(env)

        def span():   # the box around every screen: motion_absolute places the pointer by its share of it
            rects = [o["rect"] for o in json.loads(subprocess.run(["swaymsg", "-t", "get_outputs"], env=env, capture_output=True,
                                                                  text=True).stdout or "[]") if o.get("active")]
            x0, y0 = min(r["x"] for r in rects), min(r["y"] for r in rects)
            return x0, y0, max(r["x"] + r["width"] for r in rects) - x0, max(r["y"] + r["height"] for r in rects) - y0

        def click(x, y):
            def stamp():
                return int(time.monotonic() * 1000) & 0xffffffff
            x0, y0, w, h = span()
            pointer.send(5, 1, stamp(), int(x - x0), int(y - y0), w, h)   # motion_absolute
            pointer.send(5, 4)
            pointer.sync()
            time.sleep(0.1)
            for state in (1, 0):
                pointer.send(5, 2, stamp(), 272, state)   # BTN_LEFT
                pointer.send(5, 4)
                pointer.sync()
                time.sleep(0.1)

        msg("workspace 6")
        a = open_foot()
        b = open_foot()
        key("left", a)
        key("right", b)
        msg("[con_id=%d] focus" % a)
        time.sleep(0.4)
        press("logo", "ctrl", "Up")
        ok(settle(lambda: at(a, "top left quarter", "6")), "Super+Ctrl+Up through sway's binding: the left half to its top left quarter (v0.175)", rect(node(a)))
        if pad:
            press("logo", "ctrl", "Left")
            ok(settle(lambda: parked(a) and pad_keys(ready=True) == ("HEADLESS-1", a) and focused() is None),
               "Super+Ctrl+Left, the pad at the left: the quarter goes to the pad in one press, its entry has the keyboard and no window does (v0.175)",
               (workspace_of(a).get("name"), pad_keys(), focused()))
            press("logo", "ctrl", "Right")
            ok(settle(lambda: not parked(a) and focused() == a and pad_keys() is None and at(a, "top left quarter", "6")),
               "Super+Ctrl+Right, away from the pad: the window back at its quarter with the keyboard (v0.175)", (pad_keys(), focused(), rect(node(a))))
            press("logo", "ctrl", "Left")
            wait_for(lambda: parked(a) and pad_keys(ready=True) == ("HEADLESS-1", a), "the pad's native keyboard before Escape")
            press("Escape")
            ok(settle(lambda: parked(a) and pad_keys() is None and focused() == b),
               "Esc on the pad: the keyboard to the window in sight, the minimized one stays on the pad (v0.175)", (pad_keys(), focused()))
        press("logo", "shift", "Left")
        ok(settle(lambda: at(b, "left half", "6")), "Super+Shift+Left: the right half a place over, to the left half, as before", rect(node(b)))
        press("logo", "ctrl", "Down")
        ok(settle(lambda: at(b, "bottom left quarter", "6") and focused() == b), "Super+Ctrl+Down: the left half to its bottom left quarter (v0.175)", rect(node(b)))
        if pad:
            press("logo", "ctrl", "Left")
            wait_for(lambda: parked(b) and pad_keys(ready=True) == ("HEADLESS-1", b), "the native keyboard with every window minimized")
            press("Escape")
            time.sleep(1)
            ok(parked(a) and parked(b) and pad_keys(ready=True) == ("HEADLESS-1", b),
               "every window on the pad: Esc leaves the keyboard on it, the newest picked (v0.175)", (pad_keys(), focused()))
            press("Return")
            ok(settle(lambda: not parked(b) and parked(a) and focused() == b and at(b, "bottom left quarter", "6")),
               "Enter on the picked entry: that window back at its place with the keyboard, the older one stays (v0.175)", (pad_keys(), focused(), rect(node(b))))
            press("logo", "minus")
            if not settle(lambda: pad_keys(ready=True) == ("HEADLESS-1", a) and focused() is None):
                raise AssertionError("the pad did not take the native keyboard: %r" % ((pad_keys(), focused()),))
            r = node(b)["rect"]
            click(r["x"] + r["width"] // 2, r["y"] + r["height"] // 2)
            ok(settle(lambda: pad_keys() is None and focused() == b),
               "a click on the window sway had in focus, while the pad has the keyboard, takes it back (v0.175)", (pad_keys(), focused()))
            press("logo", "ctrl", "Up")
            ok(settle(lambda: at(b, "left half", "6") and parked(a)),
               "Super+Ctrl+Up after that click places the clicked window, and brings back nothing from the pad (v0.175)", (rect(node(b)), parked(a)))
            press("logo", "ctrl", "Down")
            settle(lambda: at(b, "bottom left quarter", "6"))
            press("logo", "ctrl", "Up", hold=1200)
            time.sleep(0.8)
            ok(at(b, "left half", "6") and parked(a), "Super+Ctrl+Up held a second: one step, the quarter to its half, no repeat (v0.175)", rect(node(b)))
            press("logo", "ctrl", "Left", hold=1200)
            time.sleep(0.8)   # past a repeat's time: a second step would have come
            # the pad's native keyboard answers on its own time, and every other check of it waits for that (#358: the
            # one read here, at 0.8 s, failed on 2026-12-18 while the pad's intent was already this window)
            ok(settle(lambda: parked(b) and parked(a) and pad_keys(ready=True) == ("HEADLESS-1", b)),
               "Super+Ctrl+Left held across the pad taking the keyboard: one step, the half to the pad, nothing brought back (v0.175)",
               (parked(b), parked(a), pad_keys(), pad_keys(ready=True), keyboard()))
            press("Return")
            settle(lambda: not parked(b))

        # Super+arrow across the layers (v0.175): a tile over the whole area behind a floating right half
        msg("workspace 7")
        c1 = open_foot()
        c2 = open_foot()
        key("right", c2)
        msg("[con_id=%d] focus" % c2)
        time.sleep(0.4)
        press("logo", "Left")
        ok(settle(lambda: focused() == c1), "Super+Left from a floating right half reaches the tile behind it, in sight at the left (v0.175)", focused())
        press("logo", "Right")
        ok(settle(lambda: focused() == c2), "Super+Right comes back to the floating window over it (v0.175)", focused())
        press("logo", "Up")
        time.sleep(0.8)
        ok(focused() == c2, "Super+Up with no window in sight that way: the focus stays (v0.175)", focused())

        # two screens of two sizes (v0.175): two quick taps of Super+Ctrl+arrow send the window there, its place facing back;
        # one tap waits for a second and then places on its own screen; the pad's entry comes back on the screen that way
        msg("create_output")
        second = wait_for(lambda: next((o["name"] for o in json.loads(subprocess.run(["swaymsg", "-t", "get_outputs"], env=env, capture_output=True, text=True).stdout or "[]")
                                        if o["name"] != "HEADLESS-1"), None), "a second screen")
        msg("output HEADLESS-1 position 0 0")   # placed by hand too, or the layout puts a screen with no place after one that has it
        msg("output %s mode 1280x720 position 1920 0" % second)
        time.sleep(1)
        msg("focus output HEADLESS-1")
        msg("workspace keys")   # a name: the second screen took the next number
        d = open_foot()
        key("left", d)
        msg("[con_id=%d] focus" % d)
        time.sleep(0.4)

        def there():   # the workspace d is on, by name: an empty one a screen no longer shows is gone
            return workspace_of(d).get("name")

        press("logo", "ctrl", "Right", twice=True)
        ok(settle(lambda: screen_of(d) == second and focused() == d and at(d, "left half", there())),
           "Super+Ctrl+Right twice quickly: the left half to the screen at the right, on its left half, with the keyboard (v0.175)", (screen_of(d), rect(node(d)), keyboard()))
        press("logo", "ctrl", "Left", twice=True)
        ok(settle(lambda: screen_of(d) == "HEADLESS-1" and focused() == d and at(d, "right half", there())),
           "Super+Ctrl+Left twice quickly: back, on the near side of the first screen, its right half (v0.175)", (screen_of(d), rect(node(d)), keyboard()))
        press("logo", "ctrl", "Left")
        ok(settle(lambda: screen_of(d) == "HEADLESS-1" and at(d, "maximized", there())),
           "Super+Ctrl+Left once, with no screen at the left: at once, the right half to the whole area (v0.175)", (screen_of(d), rect(node(d)), keyboard()))
        press("logo", "ctrl", "Right")
        ok(settle(lambda: screen_of(d) == "HEADLESS-1" and at(d, "right half", there())),
           "Super+Ctrl+Right once, a screen at the right: when the second tap does not come, the table's own step on this screen (v0.175)", (screen_of(d), rect(node(d)), keyboard()))
        msg("[con_id=%d] fullscreen enable" % d)
        time.sleep(0.4)
        press("logo", "ctrl", "Right", twice=True)
        ok(settle(lambda: screen_of(d) == second and node(d).get("fullscreen_mode") == 1 and focused() == d),
           "a window over the whole screen, twice quickly: over the whole of the screen at the right, still (v0.175)", (screen_of(d), node(d).get("fullscreen_mode"), keyboard()))
        press("logo", "ctrl", "Left", twice=True)
        settle(lambda: screen_of(d) == "HEADLESS-1")
        msg("[con_id=%d] fullscreen disable" % d)
        e = open_foot()
        if node(e)["type"] == "floating_con":
            key("float", e)   # tiled by the float key
        press("logo", "ctrl", "Right", twice=True)
        ok(settle(lambda: screen_of(e) == second and node(e)["type"] == "con" and focused() == e),
           "a tiled window, twice quickly: tiled on the screen at the right, with the keyboard (v0.175)", (screen_of(e), node(e)["type"], keyboard()))
        msg("[con_id=%d] focus" % d)
        time.sleep(0.3)
        key("right", d)   # the right half again, for what follows
        if pad:
            press("logo", "ctrl", "Left")
            settle(lambda: at(d, "maximized", there()))
            press("logo", "ctrl", "Left")
            settle(lambda: at(d, "left half", there()))
            press("logo", "ctrl", "Left")
            wait_for(lambda: parked(d) and pad_keys(ready=True) == ("HEADLESS-1", d), "the pad's native keyboard before the double arrow")
            press("logo", "ctrl", "Right", twice=True)
            ok(settle(lambda: not parked(d) and screen_of(d) == second and focused() == d and pad_keys() is None and at(d, "left half", there())),
               "the pad's entry and Super+Ctrl+Right twice quickly: the window back on the screen at the right, at its place, with the keyboard (v0.175)",
               (workspace_of(d).get("name"), pad_keys(), focused()))
        # float or tile (v0.176), the screen at the right turned to 1200x1920: a window floats at its app's own size where
        # that fits its screen's area, else as large as fits, centered there; it fits the 1920x1080 screen moved by a key,
        # by sway itself and from the pad
        msg("output %s mode 1200x1920 position 1920 0" % second)
        time.sleep(1)
        msg("focus output %s" % second)
        msg("workspace tall")

        def open_sized(w, h):   # a foot that asks for a size of its own, as an app that remembers the one it had
            before = footed()
            children.append(subprocess.Popen(["foot", "-w", "%dx%d" % (w, h)], env=env, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            ident = wait_for(lambda: next(iter(footed() - before), None), "a new foot window", 30)   # a busy runner: Ubuntu 26.04 took over 10 s once
            time.sleep(1.2)
            return ident

        def centered_in(box, area, want=None):   # no larger than the area, in its middle; at want's size where given, a foot a cell short of it
            x, y, w, h = box
            ax, ay, aw, ah = area["x"], area["y"], area["width"], area["height"]
            sized = want is None or (want[0] - want[0] // 8 <= w <= want[0] + 2 and want[1] - want[1] // 8 <= h <= want[1] + 2)
            return sized and w <= aw + 2 and h <= ah + 2 and abs(x + w / 2 - (ax + aw / 2)) <= 24 and abs(y + h / 2 - (ay + ah / 2)) <= 24

        tall = open_sized(1100, 1350)
        n = node(tall)
        own = (n["geometry"]["width"] + n["rect"]["width"] - n["window_rect"]["width"],
               n["geometry"]["height"] + n["rect"]["height"] - n["window_rect"]["height"] + n["deco_rect"]["height"])
        key("float", tall)
        ok(node(tall)["type"] == "floating_con" and own[1] > 1080 and centered_in(rect(node(tall)), workspace_of(tall)["rect"], own),
           "on the turned screen a foot that asked for 1100 by 1350 floats at its own size, centered (v0.176)", (own, rect(node(tall)), workspace_of(tall)["rect"]))
        msg("[con_id=%d] focus" % tall)
        time.sleep(0.3)
        spark("desktop", "window", "move", "left")
        ok(settle(lambda: screen_of(tall) == "HEADLESS-1" and centered_in(rect(node(tall)), workspace_of(tall)["rect"])),
           "Super+Shift+Left to the 1920x1080 screen: no taller than its area, centered (v0.176)", (rect(node(tall)), workspace_of(tall)["rect"]))
        if pad:   # sway moves it itself: the pad has it fit
            msg("[con_id=%d] move container to output %s" % (tall, second))
            settle(lambda: screen_of(tall) == second)
            msg("[con_id=%d] resize set width 1100 px height 1600 px" % tall)
            time.sleep(0.6)
            msg("[con_id=%d] move container to output HEADLESS-1" % tall)
            ok(settle(lambda: screen_of(tall) == "HEADLESS-1" and centered_in(rect(node(tall)), workspace_of(tall)["rect"]), 8),
               "1600 tall, moved by sway itself to the 1920x1080 screen: the pad has it fit there, centered (v0.176)", (rect(node(tall)), workspace_of(tall)["rect"]))
        msg("[con_id=%d] move container to output %s" % (tall, second))
        settle(lambda: screen_of(tall) == second)
        msg("[con_id=%d] resize set width 1100 px height 1600 px" % tall)
        time.sleep(0.6)
        key("min", tall)
        msg("focus output HEADLESS-1")
        key("restore", tall)
        ok(settle(lambda: not parked(tall) and screen_of(tall) == "HEADLESS-1" and centered_in(rect(node(tall)), workspace_of(tall)["rect"])),
           "minimized on the turned screen at 1600 tall and brought back on the other: as large as fits, centered (v0.176)", (rect(node(tall)), workspace_of(tall)["rect"]))
        key("min", tall)

        # tiled again it goes back to the spot it left, and it floats again at the size it had (v0.176)
        msg("workspace spots")
        sa, sb, sc = open_foot(), open_foot(), open_foot()

        def order():
            return [k["id"] for k in workspace("spots")["nodes"]]

        ok(order() == [sa, sb, sc], "three tiles side by side", order())
        key("float", sb)
        ok(node(sb)["type"] == "floating_con" and order() == [sa, sc], "the middle one floats", (node(sb)["type"], order()))
        msg("[con_id=%d] resize set width 700 px height 450 px" % sb)
        time.sleep(0.6)
        kept = rect(node(sb))
        msg("[con_id=%d] focus" % sc)   # the focus elsewhere: sway alone would tile it beside this one
        time.sleep(0.3)
        key("float", sb)
        ok(settle(lambda: node(sb)["type"] == "con" and order() == [sa, sb, sc]), "tiled again it goes back to the spot it left, between the two (v0.176)", order())
        key("float", sb)
        ok(node(sb)["type"] == "floating_con" and centered_in(rect(node(sb)), workspace("spots")["rect"], kept[2:]),
           "floated again: the size it had the last time it floated, centered (v0.176)", (kept, rect(node(sb))))

        # placing one of two tiles leaves the other where it stood, free, its prompt in sight (v0.176)
        msg("workspace free")
        fx, fy = open_foot(), open_foot()
        was = rect(node(fy))
        msg("[con_id=%d] focus" % fx)
        time.sleep(0.3)
        key("up")
        ok(settle(lambda: node(fy)["type"] == "floating_con" and all(abs(a - b) <= 2 for a, b in zip(rect(node(fy)), was))
                  and fills(rect(node(fx)), places(workspace("free")["rect"])["top left quarter"])
                  and not any(m.startswith("_spark-shell.place.") for m in node(fy).get("marks", []))),
           "Super+Ctrl+Up on the left of two tiles: it floats at its top left quarter and the other stays where it stood, free, not under it (v0.176)",
           (was, rect(node(fy)), node(fy)["type"], rect(node(fx))))
        # home opened with the focus in a floating group: Super+v on a floating window wraps it, and sway maps the next
        # window inside that group, under it; the dialog's rule takes home out, so it floats alone, centered (v0.176.3)
        msg("workspace group")
        grouped = open_foot()
        key("float", grouped)
        msg("[con_id=%d] focus, splitv" % grouped)
        children.append(subprocess.Popen(["foot", "--app-id", "spark-dialog"], env=env, cwd=root,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        home = wait_for(lambda: next((n["id"] for n in nodes(tree()) if n.get("app_id") == "spark-dialog"), None), "home's window", 30)
        ok(settle(lambda: any(n.get("id") == home for n in workspace_of(home).get("floating_nodes", []))
                  and centered_in(rect(node(home)), workspace_of(home)["rect"]) and node(grouped)["type"] == "con"),
           "home opened with the focus in a floating group (Super+v on a floating window): it floats alone, centered, the group as it was (v0.176.3)",
           (node(home)["type"], rect(node(home)), node(grouped)["type"]))
        msg("[con_id=%d] kill" % home)

        # the second screen stays to the end: on wlroots 0.19.0 to 0.19.2 (Ubuntu 26.04) a headless screen's old buffers
        # are freed with sway's damage tracking still hooked to them when its mode changes, and its unplug then writes
        # into that freed memory; sway aborted or segfaulted a few steps later in a run in four (fixed in 0.19.3, 4279ee50)
        if pad and shutil.which("grim"):
            # the tile-or-float button (v0.176.2), at the right end of every title, as far from the border as close is
            # from the left: a click floats the window and its sign says so in the same cells; dragged by its title the
            # window takes the button along, and a click there tiles it again
            from voice_desktop_proof import glyphs   # noqa: E402  the ink of a box of the screen, a blank column apart
            msg("focus output HEADLESS-1")
            msg("workspace button")
            w = open_foot()
            time.sleep(1)

            def band_marks(ident):   # the band's two ends as the screen shows them: close, minimize and fill; tile-or-float
                r, d = node(ident)["rect"], node(ident)["deco_rect"]
                y, h = r["y"] - d["height"] + 2, d["height"] - 4
                left, right = (r["x"] + 8, y, 100, h), (r["x"] + r["width"] - 68, y, 60, h)
                return left, [c for c in glyphs(env, left) if c[1] <= 14][:3], right, [c for c in glyphs(env, right) if c[1] <= 14][-1:]

            def drag(x, y, dx, dy):   # a press on the title, the pointer moved with the button held, let go
                def stamp():
                    return int(time.monotonic() * 1000) & 0xffffffff
                x0, y0, w, h = span()
                x, y = x - x0, y - y0
                pointer.send(5, 1, stamp(), int(x), int(y), w, h)
                pointer.send(5, 4)
                pointer.sync()
                pointer.send(5, 2, stamp(), 272, 1)
                pointer.send(5, 4)
                pointer.sync()
                for i in range(1, 21):
                    time.sleep(0.03)
                    pointer.send(5, 1, stamp(), int(x + dx * i / 20), int(y + dy * i / 20), w, h)
                    pointer.send(5, 4)
                    pointer.sync()
                pointer.send(5, 2, stamp(), 272, 0)
                pointer.send(5, 4)
                pointer.sync()
                time.sleep(0.5)

            def crop(box, mark):   # a glyph's pixels, a pixel more at each side
                g = "%d,%d %dx%d" % (box[0] + mark[0] - 2, box[1], mark[1] + 4, box[3])
                return subprocess.run(["grim", "-t", "ppm", "-g", g, "-"], env=env, capture_output=True).stdout

            settle(lambda: len(band_marks(w)[1]) == 3 and len(band_marks(w)[3]) == 1)   # the pad gives the window its buttons
            lbox, left, cbox, corner = band_marks(w)
            ok(len(left) == 3 and len(corner) == 1,
               "a tiled window's band: close, minimize and fill at the left end, tile-or-float at the right end (v0.176.2)", (left, corner))
            if len(left) == 3 and len(corner) == 1:
                r = node(w)["rect"]
                gap_left, gap_right = lbox[0] + left[0][0] - r["x"], r["x"] + r["width"] - (cbox[0] + corner[0][0] + corner[0][1])
                ok(abs(gap_left - gap_right) <= 3, "tile-or-float stands as far from the right border as close from the left (v0.176.2)",
                   (gap_left, gap_right))
                sign = crop(cbox, corner[0])
                click(cbox[0] + corner[0][0] + corner[0][1] / 2, cbox[1] + cbox[3] / 2)
                ok(settle(lambda: node(w)["type"] == "floating_con"), "a click on tile-or-float floats the window (v0.176)", node(w)["type"])
                time.sleep(0.6)
                # read once, no wait: the floated window takes no lit button along from under the pointer, which stood still
                lbox2, left2, cbox2, corner2 = band_marks(w)
                ok(len(left2) == 3 and all(abs(a[0] - b[0]) <= 1 for a, b in zip(left2, left)) and len(corner2) == 1
                   and crop(cbox2, corner2[0]) != sign,
                   "its sign says it floats now, at the right end: close, minimize and fill as they were (v0.176.2)", (left2, corner2))
                rr, d = node(w)["rect"], node(w)["deco_rect"]
                before = rect(node(w))
                drag(rr["x"] + rr["width"] // 2, rr["y"] - d["height"] // 2, -260, 140)
                after = rect(node(w))
                ok(abs(after[0] - before[0] + 260) <= 8 and abs(after[1] - before[1] - 140) <= 8, "dragged by its title, the window moves", (before, after))
                lbox3, left3, cbox3, corner3 = band_marks(w)
                ok(len(left3) == 3 and len(corner3) == 1, "and its buttons with it", (left3, corner3))
                if len(corner3) == 1:
                    click(cbox3[0] + corner3[0][0] + corner3[0][1] / 2, cbox3[1] + cbox3[3] / 2)
                    ok(settle(lambda: node(w)["type"] == "con"), "a click on tile-or-float where it was dragged tiles it again (v0.176)", node(w)["type"])

        # the pad on top (#a4-pad-up, #44): the key toward its edge leads to it, Up from the top half parks the window;
        # Down at the bottom goes no further. The walk is the one v0.175 gave every edge, read again here
        said = spark("desktop", "pad", "place", "top center", "0", "36")
        ok("top" in said, "the pad moved to the top edge", said)
        msg("workspace 7")
        k = open_foot()
        time.sleep(0.5)
        top = places(workspace_of(k)["rect"])
        key("max")   # a new window may float in a free half (#262): the walk starts from the whole area, as the spec has it
        for word, where in [("up", "top half"), ("up", "minimized"), ("restore", "top half"), ("down", "maximized"),
                            ("down", "bottom half"), ("down", "bottom half")]:
            said = key(word)
            n = node(k)
            ws = workspace_of(k)["name"]
            if where == "minimized":
                ok(ws == "__i3_scratch" and "on the pad" in said, "pad on top, %s: foot is on the pad" % word, (ws, said))
            else:
                ok(ws != "__i3_scratch" and fills(rect(n), top[where]),
                   "pad on top, %s: foot is %s, never the pad past the bottom" % (word, where), (rect(n), said))
    except Exception:
        # Keep the compositor's own failure visible in CI when a client can
        # only report that its Wayland connection disappeared.
        print("sway status: %s" % children[0].poll(), file=sys.stderr)
        print((root / "sway.log").read_text(errors="replace")[-12000:], file=sys.stderr)
        raise
    finally:
        for child in reversed(children):
            child.terminate()
    print("window proof: %s" % ("every key holds" if failed == 0 else "%d failed" % failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
