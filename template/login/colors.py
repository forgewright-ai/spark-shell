"""Data only. Run as the desktop or greeter account, never via sudo."""
import os
import pwd
import stat
import sys

# The greeter starts this before Sway. Keep its imports to built-ins and
# frozen modules and read only installed files or a bounded palette.
ETC = os.path.dirname(os.path.realpath(__file__))
STATE = os.path.normpath(ETC + "/../../../var/lib")
STORE = STATE + "/spark-shell-colors"
CACHE = STATE + "/spark-shell-login/colors"


def installed(name):
    with open(ETC + "/" + name, encoding="utf-8") as stream:
        return stream.read()


def checked(text):
    values = text.split(" ")
    if len(values) != 9 or any(len(v) != 6 or v.strip("0123456789abcdefABCDEF") for v in values):
        raise ValueError

    # A syntactically valid but invisible card is not a usable fallback.
    def luminance(rgb):
        channels = [n / 255 for n in bytes.fromhex(rgb)]
        linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
        return sum(a * b for a, b in zip(linear, (.2126, .7152, .0722))) + .05

    ink = luminance(values[1])
    for index in (0, 6):
        ground = luminance(values[index])
        if max(ink, ground) < 3 * min(ink, ground):
            raise ValueError
    return text


def identity(uid):
    name = pwd.getpwuid(uid).pw_name
    if not 1 <= len(name) <= 64 or not name.isascii() or any(not c.isalnum() and c not in "_.-" for c in name):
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


def replace(path, text, mode=0o600):
    tmp = path + "." + os.urandom(12).hex()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fchmod(fd, mode)
            os.fsync(fd)
        os.replace(tmp, path)
    except Exception:
        os.unlink(tmp)
        raise


def current(cache=False):
    uid, name, initial = installed("colors").strip().split(" ", 2)
    checked(initial)
    prefix = f"{uid} {name} "
    if uid == "-":
        return initial
    try:
        if identity(int(uid)) != f"{uid} {name}":
            raise ValueError
        colors = read(f"{STORE}/{uid}/palette", int(uid))
    except (ValueError, OSError, KeyError, OverflowError):
        if cache:
            try:
                return read(CACHE, os.getuid(), prefix)
            except (OSError, ValueError):
                pass
        return initial
    if cache:
        try:
            replace(CACHE, prefix + colors)
        except OSError:
            pass
    return colors


def desktop_ground(colors):
    # The kernel exposes the VT before Sway returns to the wrapper.
    # Refresh slot zero under graphics, never on a text console. If
    # tty1 belongs to someone else the wrapper handles its own fd.
    if (ETC != "/etc/spark-shell/login" or not os.getuid()
            or os.environ.get("SPARK_LOGIN_VT") != "1" or not os.environ.get("SWAYSOCK")):
        return
    try:
        import fcntl
        fd = os.open("/dev/tty1", os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if info.st_uid != os.getuid() or not stat.S_ISCHR(info.st_mode) or info.st_rdev != os.makedev(4, 1):
                return
            mode = fcntl.ioctl(fd, 0x4B3B, bytes(4))  # KDGETMODE
            if int.from_bytes(mode, sys.byteorder) == 1:  # KD_GRAPHICS
                os.write(fd, b"\033]P0" + colors[:6].encode("ascii") + b"\033[2J\033[H\033[?25l")
        finally:
            os.close(fd)
    except (OSError, ImportError):
        pass


def main(action, *args):
    uid = os.getuid()
    if action == "owner":
        print(identity(uid))
    elif action == "freeze":
        print("- -", current())
    elif action == "publish":
        who = identity(uid)
        if not installed("colors").startswith(who + " "):
            raise ValueError
        colors = checked(" ".join(args))
        replace(f"{STORE}/{uid}/palette", colors, 0o644)
        desktop_ground(colors)
    elif action == "initial":
        colors = checked(" ".join(args))
        replace(f"{STORE}/{uid}/palette", colors, 0o644)
        print(identity(uid), colors)
    elif action == "ground":
        print(current()[:6])
    elif action == "session":
        colors = current(True)
        # Only the six validated background digits reach Sway. Keep
        # placement and recovery, drop per-output picture overrides.
        config = []
        for line in installed("sway.conf").splitlines():
            if line.startswith("output * bg "):
                line = f"output * bg #{colors[:6]} solid_color"
            elif line.startswith("for_window ") and " bg " in line:
                continue
            elif line.startswith("include "):
                line = "\n".join(s for s in installed("screens.conf").splitlines() if " bg " not in s)
            config.append(line)
        replace(os.environ["XDG_RUNTIME_DIR"] + "/login-colors.conf", "\n".join(config) + "\n")
        print(colors)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (ValueError, KeyError, OSError, OverflowError):
        sys.exit(1)
