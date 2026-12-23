"""Commit one reviewed appearance. Run only the installed copy with python3 -IS."""

import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile


def trusted(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError("unsafe machine file")


def publish(folder, name, data):
    # The directory is private to the administrator. Readers see either version.
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
            os.replace(stream.name, folder / name)
        finally:
            Path(stream.name).unlink(missing_ok=True)


OWN_BYTES = 16777216
# Text on the ground and on the cards: 4.5 to 1 (WCAG AA). The bundled
# palettes' lowest is 5.16 (Solarized Light's text on its cards).
LEGIBLE = 4.5
PICTURES = re.compile(r"[0-9a-f]{64}\.png")


class Unreadable(ValueError):
    pass


def contrast(a, b):
    def luminance(color):
        def channel(value):
            value /= 255
            return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    x, y = sorted((luminance(a), luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def own_picture(picture):
    # An administrator's own theme: a PNG of 16 MiB at most (a photo at
    # 3840 by 2160 measured 5 to 13 MB) and no more pixels than the
    # catalog's pictures, so the greeter decodes it in bounds.
    if len(picture) > OWN_BYTES or picture[:8] != b"\x89PNG\r\n\x1a\n" or picture[12:16] != b"IHDR":
        raise ValueError("unrecognized artwork")
    width, height = int.from_bytes(picture[16:20], "big"), int.from_bytes(picture[20:24], "big")
    if not (0 < width <= 3840 and 0 < height <= 3840 and width * height <= 3840 * 2160):
        raise ValueError("unrecognized artwork")


def commit(folder, choice, expected, picture, own=None):
    trusted(folder, True)
    trusted(folder / "catalog")
    kind, _, key = choice.partition(".")
    if kind == "own":
        # Outside the catalog the administrator's approval vouches for the
        # theme. Root keeps a bounded name, eleven colors and a checked PNG.
        if not re.fullmatch(r"own\.[A-Za-z0-9_-]{1,40}", choice) or own is None \
                or not re.fullmatch(r"[0-9a-f]{6}(?: [0-9a-f]{6}){10}", own):
            raise ValueError("invalid palette")
        roles = own.split()
        if min(contrast(roles[1], roles[0]), contrast(roles[1], roles[7])) < LEGIBLE:
            raise Unreadable("text too close to its ground")
        colors, digest = own, "-"
        if picture:
            own_picture(picture)
            digest = hashlib.sha256(picture).hexdigest()
    else:
        if own is not None:
            raise ValueError("unexpected palette")
        if choice == "none":
            key = "none"
        elif kind not in ("theme", "colors") or key == "none":
            raise ValueError("unknown choice")
        row = next(line for line in (folder / "catalog").read_text("ascii").splitlines()
                   if line.partition(" ")[0] == key)
        if not re.fullmatch(r"[a-z0-9-]{1,40}(?: [0-9a-f]{6}){11} (?:- -|[a-z]+ [0-9a-f]{64})", row):
            raise ValueError("invalid palette")
        _, colors = row.split(" ", 1)
        colors, _, digest = colors.rsplit(" ", 2)
        if kind == "theme":
            if len(picture) > 524288 or hashlib.sha256(picture).hexdigest() != digest:
                raise ValueError("unrecognized artwork")
        elif picture:
            raise ValueError("unexpected artwork")
        else:
            digest = "-"
    # No names from the caller reach the filesystem. A late or competing
    # authorization must not silently overwrite a more recent choice.
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        state = folder / "appearance"
        try:
            trusted(state)
            current = state.read_bytes()
        except FileNotFoundError:
            current = b""
        if hashlib.sha256(current).hexdigest() != expected:
            raise ValueError("appearance changed")
        if picture:
            publish(folder, digest + ".png", picture)
            os.fsync(fd)
        # Single commit point. Previous art remains available to in-flight readers.
        publish(folder, "appearance", f"{choice} {colors} {digest}\n".encode("ascii"))
        os.fsync(fd)
        # Keep the picture in use and the one before it, for a reader
        # already in flight; no other picture stays readable here.
        before = current.split()[-1].decode("ascii", "replace") if current.split() else ""
        for name in os.listdir(fd):
            if PICTURES.fullmatch(name) and name not in (digest + ".png", before + ".png"):
                os.unlink(name, dir_fd=fd)
        os.fsync(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        root = Path("/etc/spark-shell/login")
        for parent in root.parents:
            trusted(parent, True)
        # sudo's own authorization admits only an administrator to this step.
        if os.geteuid() != 0 or len(sys.argv) not in (3, 4):
            raise ValueError("administrator required")
        commit(root, sys.argv[1], sys.argv[2], sys.stdin.buffer.read(OWN_BYTES + 1), *sys.argv[3:])
    except Unreadable:
        sys.exit(4)   # the text would not read on its ground: said in the person's language too
    except (OSError, StopIteration, ValueError):
        sys.exit(3)   # spark-shell says it, in the person's language: root reads no catalog
