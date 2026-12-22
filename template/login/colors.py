"""Data only. Run as the desktop or greeter account, never via sudo."""
import os
from pathlib import Path
import pwd
import re
import stat
import sys
import tempfile

ETC = Path(__file__).resolve().parent
ROOT = ETC.parents[2]
STORE = ROOT / "var/lib/spark-shell-colors"
POLICY = ETC / "colors"
CACHE = ROOT / "var/lib/spark-shell-login/colors"


def checked(text):
    if not re.fullmatch(r"[a-fA-F0-9]{6}( [a-fA-F0-9]{6}){8}", text):
        raise ValueError
    # A syntactically valid but invisible card is not a usable fallback.
    def luminance(rgb):
        channels = [n / 255 for n in bytes.fromhex(rgb)]
        linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
        return sum(a * b for a, b in zip(linear, (.2126, .7152, .0722))) + .05

    values = text.split()
    ink = luminance(values[1])
    for index in (0, 6):
        ground = luminance(values[index])
        if max(ink, ground) < 3 * min(ink, ground):
            raise ValueError
    return text


def identity(uid):
    name = pwd.getpwuid(uid).pw_name
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
        raise ValueError
    return f"{uid} {name}"


def read(path, owner, prefix=""):
    # No follow, no FIFO wait, no unbounded reads. Only the final file
    # lives in a writable directory. Its parent entry belongs to root.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != owner or info.st_size != 62 + len(prefix):
            raise ValueError
        text = stream.read(63 + len(prefix)).decode("ascii")
        if not text.startswith(prefix):
            raise ValueError
        return checked(text[len(prefix):])


def put(path, colors, prefix=""):
    checked(colors)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write((prefix + colors).encode("ascii"))
            stream.flush()
            os.fchmod(fd, 0o644)
            os.fsync(fd)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def current(cache=False):
    uid, name, initial = POLICY.read_text("ascii").strip().split(" ", 2)
    checked(initial)
    prefix = f"{uid} {name} "
    if uid == "-":
        return initial
    try:
        if identity(int(uid)) != f"{uid} {name}":
            raise ValueError
        colors = read(STORE / uid / "palette", int(uid))
    except (ValueError, OSError, KeyError, OverflowError):
        if cache:
            try:
                return read(CACHE, os.getuid(), prefix)
            except (OSError, ValueError):
                pass
        return initial
    if cache:
        try:
            put(CACHE, colors, prefix)
        except OSError:
            pass
    return colors


def main(action, *args):
    uid = os.getuid()
    if action == "owner":
        print(identity(uid))
    elif action == "freeze":
        print("- -", current())
    elif action == "publish":
        who = identity(uid)
        if not POLICY.read_text("ascii").startswith(who + " "):
            raise ValueError
        put(STORE / str(uid) / "palette", " ".join(args))
    elif action == "initial":
        colors = checked(" ".join(args))
        put(STORE / str(uid) / "palette", colors)
        print(identity(uid), colors)
    elif action == "ground":
        print(current()[:6])
    elif action == "session":
        colors = current(True)
        # Only the six validated background digits reach Sway. Keep
        # placement and recovery, drop per-output picture overrides.
        runtime = Path(os.environ["XDG_RUNTIME_DIR"])
        screens = (ETC / "screens.conf").read_text().splitlines()
        with tempfile.NamedTemporaryFile("w", dir=runtime, delete=False) as config:
            for line in (ETC / "sway.conf").read_text().splitlines():
                if line.startswith("output * bg "):
                    line = f"output * bg #{colors[:6]} solid_color"
                elif line.startswith("include "):
                    line = "\n".join(s for s in screens if " bg " not in s)
                print(line, file=config)
        os.replace(config.name, runtime / "login-colors.conf")
        print(colors)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (ValueError, KeyError, OSError, OverflowError):
        sys.exit(1)
