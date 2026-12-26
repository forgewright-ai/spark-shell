#!/usr/bin/env python3
"""The login screen appears in one step: a headless sway runs the login screen's own sway.conf, window and run (from
template/login, filled in as spark-shell on login fills them, with this proof's folder for /etc/spark-shell/login),
the card speaking greetd's protocol to the stand-in of test/login_card_proof.py. The screen is grabbed from sway's
start until the card has stood a while, and each picture must be black or the card: no ground before the card, no
pointer before the card, and nothing black again after it.

    SPARK_SHELL_FENCE=ci SPARK_SHELL_DIALOG=PATH python3 -I test/login_screen_proof.py [EVIDENCE]

A pointer that is there when sway starts is a virtual one here, made as soon as sway's socket is up: sway gives
such a pointer to the seat itself, so the config's seat lines are sent again after it, as sway applies them to a
mouse that is plugged in at its start. The pictures are taken from then on. The swaymsg the window runs is a
stand-in on PATH that grabs the screen before it passes on the line that gives the seat its pointer: that picture
must be the card.

What this does not prove: the console behind sway (no virtual console here) and a real mouse and keyboard (a
virtual pointer is never held back by the seat). The VM film is their proof."""

import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "test"))
import desk   # noqa: E402
import login_card_proof   # noqa: E402

W, H = 640, 400
AT = (320, 200)   # where the pointer is put
failed = 0


def ok(cond, what, detail=""):
    global failed
    print("  %s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "   " + repr(detail)), flush=True)
    if not cond:
        failed += 1


def pixels(ppm):
    """-> the RGB bytes of a binary PPM of W x H, or None"""
    if not ppm.startswith(b"P6"):
        return None
    at = 0
    for _ in range(3):
        at = ppm.index(b"\n", at) + 1
    body = ppm[at:]
    return body if len(body) == W * H * 3 else None


def black(px):
    return px.count(0) == len(px)


def sway_old():
    """sway before 1.10 clears an empty screen in gray: the login screen then draws a black ground (login_sway_old)"""
    got = subprocess.run(["sway", "--version"], capture_output=True, text=True).stdout
    m = re.search(r"sway version (\d+)\.(\d+)", got)
    return bool(m) and (int(m.group(1)), int(m.group(2))) < (1, 10)


def sway_gray(px):
    """the empty screen of a sway before 1.10, before any client draws: one gray"""
    return px.count(px[:1]) == len(px) and 0x38 <= px[0] <= 0x44


OLD_SWAY = bool(shutil.which("sway")) and sway_old()
GRAY_END = 0.15   # seconds after sway starts: the one gray frame the owner accepted on Ubuntu 24.04's sway 1.9


def alike(a, b):
    """-> the share of pixels the same in A and B (every 7th pixel)"""
    n = same = 0
    for i in range(0, W * H * 3, 21):
        n += 1
        same += a[i:i + 3] == b[i:i + 3]
    return same / n


def pointer_seen(px, card):
    """-> the pixels around the pointer's place that differ from the card without it"""
    x0, y0 = AT
    return sum(1 for y in range(y0, y0 + 24) for x in range(x0, x0 + 16)
               if px[(y * W + x) * 3:(y * W + x) * 3 + 3] != card[(y * W + x) * 3:(y * W + x) * 3 + 3])


def render(out, dialog):
    """The login screen's files in OUT/etc, as login_render writes them, with OUT's paths for the system's"""
    etc, lib = out / "etc", out / "lib"
    etc.mkdir(parents=True)
    lib.mkdir()
    (lib / "spark-dialog").symlink_to(dialog)
    power = shutil.which("true") or "/bin/true"
    words = {"@LOGIN_ETC@": str(etc).lstrip("/"), "@LOGIN_LIB@": str(lib).lstrip("/"), "@POINTER_NAME@": "spark-white",
             "@POINTER_SIZE@": "24", "@BAR_FONT@": "DejaVu Sans Mono 12", "@LOGIN_DESKTOP@": "on",
             "@LOGIN_ARGS@": ' --last %s --restart "%s" --shutdown "%s"' % (out / "last", power, power)}
    for name in ("sway.conf", "window", "run", "recover.jq", "device"):
        text = (REPO / "template/login" / name).read_text()
        if OLD_SWAY:   # as login_render: the black ground's lines kept on a sway before 1.10, dropped on a newer one
            text = re.sub(r" #@OLD_SWAY@$", "", text, flags=re.M).replace("@LOGIN_BLACK@", "000000")
        else:
            text = "".join(l for l in text.splitlines(True) if not l.rstrip("\n").endswith(" #@OLD_SWAY@"))
        for key, value in words.items():
            text = text.replace(key, value)
        left = re.search(r"@[A-Z_0-9]+@", text)
        if left:
            raise SystemExit("login screen proof: template/login/%s: a word this proof does not fill: %s" % (name, left.group()))
        (etc / name).write_text(text)
        (etc / name).chmod(0o755)
    (etc / "screens.conf").write_text("output HEADLESS-1 mode %dx%d\n" % (W, H))
    return etc


def main():
    desk.fenced()
    if os.environ.get("GREETD_SOCK"):
        raise SystemExit("login screen proof: GREETD_SOCK is set here: this is a real greeter's place, and the proof speaks to no real greetd")
    dialog = os.environ.get("SPARK_SHELL_DIALOG", "")
    if not os.access(dialog, os.X_OK):
        raise SystemExit("SPARK_SHELL_DIALOG names no dialog")
    for tool in ("sway", "swaymsg", "swaybg", "grim"):
        if not shutil.which(tool):
            raise SystemExit("login screen proof: no %s here" % tool)
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="login-screen-evidence."))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    run, home, stand = out / "run", out / "home", out / "bin"
    for d in (run, home, stand):
        d.mkdir()
    run.chmod(0o700)
    etc = render(out, dialog)
    greetd = login_card_proof.Greetd(out / "greetd.sock")
    greetd.start()
    swaymsg = shutil.which("swaymsg")
    (stand / "swaymsg").write_text('#!/bin/sh\ncase "$*" in *"fallback true"*) echo "$*" >> "%s"; [ -e "%s" ] || grim -c -t ppm "%s" ;; esac\nexec "%s" "$@"\n'
                                   % (out / "fallback.log", out / "at-pointer.ppm", out / "at-pointer.ppm", swaymsg))
    (stand / "swaymsg").chmod(0o755)
    env = {"HOME": str(home), "PATH": "%s:%s" % (stand, os.environ.get("PATH", "/usr/bin:/bin")), "LANG": "C.UTF-8",
           "XDG_RUNTIME_DIR": str(run), "WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman", "WLR_LIBINPUT_NO_DEVICES": "1",
           "WLR_HEADLESS_OUTPUTS": "1", "LIBGL_ALWAYS_SOFTWARE": "1", "GREETD_SOCK": str(out / "greetd.sock")}
    frames = []   # (seconds from sway's start, pixels)
    with open(str(out / "sway.log"), "w") as log:
        started = time.monotonic()
        sway = subprocess.Popen(["sway", "-c", str(etc / "sway.conf")], env=env, cwd=str(home), stdout=log, stderr=log)
    try:
        def up(read, what):
            end = time.monotonic() + 20
            while time.monotonic() < end:
                got = read()
                if got:
                    return got
                time.sleep(0.002)
            raise SystemExit("login screen proof: no %s" % what)
        env["WAYLAND_DISPLAY"] = up(lambda: next((p.name for p in run.glob("wayland-*") if p.is_socket()), None), "Wayland socket")
        env["SWAYSOCK"] = str(up(lambda: next(run.glob("sway-ipc.*.sock"), None), "sway socket"))
        pointer = desk.Pointer(env)
        pointer.send(5, 1, 1, AT[0], AT[1], W, H)   # motion_absolute to AT
        pointer.send(5, 4)
        pointer.sync()
        for line in (etc / "sway.conf").read_text().splitlines():
            if line.startswith("seat "):
                subprocess.run([swaymsg, line], env=env, capture_output=True, timeout=10)
        ready = time.monotonic() - started
        end = time.monotonic() + 3
        while time.monotonic() < end:
            got = subprocess.run(["grim", "-c", "-t", "ppm", "-"], env=env, capture_output=True, timeout=10)
            px = pixels(got.stdout) if got.returncode == 0 else None
            if px is not None:
                frames.append((time.monotonic() - started, px))
        print("  %d pictures from %.3f s to %.3f s after sway started" % (len(frames), ready, frames[-1][0] if frames else 0), flush=True)
        windows = json.loads(subprocess.run([swaymsg, "-r", "-t", "get_tree"], env=env, capture_output=True, text=True, timeout=10).stdout or "{}")
    finally:
        sway.send_signal(signal.SIGTERM)
        try:
            sway.wait(10)
        except subprocess.TimeoutExpired:
            sway.kill()
        greetd.listening.close()

    def apps(node):
        return [node.get("app_id")] + [a for n in node.get("nodes", []) + node.get("floating_nodes", []) for a in apps(n)]
    ok("spark-login" in apps(windows) and frames, "the card's window opened in the login screen's own sway", (apps(windows), len(frames)))
    if not frames:
        return 1
    settled = frames[-1][1]
    at = out / "at-pointer.ppm"
    card = pixels(at.read_bytes()) if at.exists() else None
    if OLD_SWAY:   # sway's own gray before its first client draws: one stretch from the first picture, over by 0.15 s, then black
        lead = next((i for i, (_, px) in enumerate(frames) if not sway_gray(px)), len(frames))
        last = frames[lead - 1][0] if lead else 0
        print("  %d pictures of the old sway's own gray skipped, the last at %.3f s" % (lead, last), flush=True)
        ok(not lead or (last <= GRAY_END and lead < len(frames) and black(frames[lead][1])),
           "a sway before 1.10: its own gray only from the first picture, over within %.2f s, and black after it" % GRAY_END, (lead, "%.3f s" % last))
        frames = frames[lead:] if lead < len(frames) else frames
    first = next((i for i, (_, px) in enumerate(frames) if not black(px)), None)
    odd = ["%.3f s: %s" % (t, "the ground alone" if px.count(px[:3]) * 3 >= len(px) * 0.99 else "%.0f%% of the card" % (100 * alike(px, settled)))
           for t, px in frames if not black(px) and alike(px, settled) < 0.95]
    at_card = next((t for t, px in frames if alike(px, settled) >= 0.95), None)
    ok(first is not None and not odd, "every picture is black or the card with its ground: no ground and no pointer before the card (%d black, the card at %s)"
       % (first or 0, "%.3f s" % at_card if at_card is not None else "never"), odd[:5])
    late = ["%.3f" % t for t, px in frames[first:] if black(px)] if first is not None else []
    ok(first is not None and not late, "after the card no picture is black again", late)
    ok(card is not None and not black(card) and alike(card, settled) > 0.95,
       "the pointer and keys come once the card is on the screen: the window sends the seat's line then (the screen at that moment is the card)",
       "never sent" if card is None else alike(card, settled))
    if card is not None and first is not None:
        shown = [t for t, px in frames[first:] if pointer_seen(px, card) > 20]
        ok(bool(shown), "the pointer shows over the card once it is given (%s)" % ("%.3f s" % shown[0] if shown else "never"))
    for i, (t, px) in enumerate(frames[:first + 2] if first is not None else frames[:2]):
        (out / ("%02d-%.3f.ppm" % (i, t))).write_bytes(b"P6\n%d %d\n255\n" % (W, H) + px)
    left = leftovers(run)
    ok(not left, "nothing the login screen started is left", left)
    never_shown(out, etc, env, stand)
    print("login screen proof: %s; the pictures are in %s" % ("every step holds" if failed == 0 else "%d failed" % failed, out), flush=True)
    return 1 if failed else 0


def never_shown(out, etc, env, stand):
    """A dialog that never shows the card (it only waits): sway.conf's own line still gives the seat its keys and
    pointer after about 10 s, and nothing is left after sway ends"""
    run = out / "run-never"
    run.mkdir(mode=0o700)
    lib = Path(str(out / "lib"))
    (lib / "spark-dialog").unlink()
    (lib / "spark-dialog").write_text("#!/bin/sh\nwhile swaymsg -t get_version >/dev/null 2>&1; do sleep 1; done\n")   # hangs, shows nothing, ends with the display
    (lib / "spark-dialog").chmod(0o755)
    log = out / "fallback.log"
    if log.exists():
        log.unlink()
    env = dict(env, XDG_RUNTIME_DIR=str(run))
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("SWAYSOCK", None)
    started = time.monotonic()
    with open(str(out / "sway-never.log"), "w") as slog:
        sway = subprocess.Popen(["sway", "-c", str(etc / "sway.conf")], env=env, cwd=str(out / "home"), stdout=slog, stderr=slog)
    sent = None
    try:
        end = time.monotonic() + 25
        while time.monotonic() < end and sent is None:
            if log.exists() and "seat seat0 fallback true" in log.read_text():
                sent = time.monotonic() - started
            time.sleep(0.1)
    finally:
        sway.send_signal(signal.SIGTERM)
        try:
            sway.wait(10)
        except subprocess.TimeoutExpired:
            sway.kill()
    ok(sent is not None and sent >= 9, "a dialog that never shows the card: sway.conf's own line gives the seat its keys and pointer after 10 s (%s)"
       % ("%.1f s" % sent if sent is not None else "never"))
    left = leftovers(run)
    ok(not left, "a dialog that never shows the card: nothing left after sway ends", left)


def leftovers(run):
    """-> the processes still running in the login screen's runtime dir RUN (its environment says so), stopped"""
    end, mark = time.monotonic() + 10, b"XDG_RUNTIME_DIR=" + str(run).encode() + b"\0"
    while True:
        found = []
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                if mark in (proc / "environ").read_bytes():
                    found.append((int(proc.name), (proc / "cmdline").read_bytes().replace(b"\0", b" ")[:80]))
            except OSError:
                continue
        if not found or time.monotonic() > end:
            for pid, _ in found:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            return found
        time.sleep(0.2)


if __name__ == "__main__":
    sys.exit(main())
