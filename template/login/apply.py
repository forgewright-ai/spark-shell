"""Commit the sign-in look: none, an approved palette or the administrator's theme. Run only the installed copy with python3 -IS."""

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
# The built-in ground, and the approved palettes colors.KEY may name:
# KEY and the eleven roles, each panel_load's output for that palette.
NONE = "20242b e8eaed aac8ee 7a8390 f08080 a1cdac efcc86 32353c 44474d 505968 a0a7b0"
PALETTES = """
catppuccin-mocha 1e1e2e cdd6f4 cba6f7 6c7086 f38ba8 a6e3a1 f9e2af 2d2e3f 3d3f51 544c6d 9298b2
everforest-dark 2d353b d3c6aa a7c080 859289 e67e80 a7c080 dbbc7f 3b4244 4a4f4e 566153 afae9b
gruvbox-dark 282828 ebdbb2 fe8019 928374 cc241d 98971a d79921 393834 4b4840 6a4a2e b1a189
rose-pine 191724 e0def4 c4a7e7 6e6a86 eb6f92 31748f f6c177 2a2836 3c3a49 504762 9592ac
selenized-dark 103c48 b3c1c1 4695f7 72898f fa5750 75b938 dbb32d 1e4752 2d535d 285a7b a2b3b4
tokyonight-night 1a1b26 c0caf5 7aa2f7 565f89 f7768e 9ece6a e0af68 282a38 373a4b 3c4867 8b94bf
dracula 282a36 f8f8f2 bd93f9 6272a4 ff5555 50fa7b f1fa8c 3a3c46 4d4f57 5a5172 9ea7c3
nord 2e3440 d8dee9 88c0d0 4c566a bf616a a3be8c ebcb8b 3d434f 4c525e 4f626f aeb5c2
catppuccin-latte eff1f5 4c4f69 8839ef 9ca0b0 d20f39 40a02b df8e1d e1e3e9 d2d4dc cbb9ea 60647b
everforest-light fdf6e3 55626a 7c8d01 939f91 f85552 8da101 dfa000 eee9d9 dfdcce d2d2a3 5c696e
gruvbox-light fbf1c7 3c3836 af3a03 928374 cc241d 98971a d79921 eae1ba d9d0ad dcb88d 6c6259
rose-pine-dawn faf4ed 575279 907aa9 9893a5 b4637a 286983 ea9d34 ece6e3 ddd7d9 d5cbd5 686384
selenized-light fbf3db 4e6167 0072d4 909995 d2212d 489100 ad8900 ece6d1 dcd9c7 b1c9d1 586a6e
tokyonight-day e1e2e7 2e4f9e 2074e8 848cb5 f52a65 587539 8c6c3e d1d5e1 c1c8da a5bde2 3b59a2
one-light fafafa 383a42 4078f2 a0a1a7 e45649 50a14f c18401 e9e9ea d8d8d9 bfcdec 676970
solarized-light fdf6e3 52636a 268bd2 93a1a1 dc322f 859900 b58900 eee9d9 dfdcce bcd2d8 596a70
"""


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
    # 3840 by 2160 pixels, so the greeter decodes it in bounds.
    if len(picture) > OWN_BYTES or picture[:8] != b"\x89PNG\r\n\x1a\n" or picture[12:16] != b"IHDR":
        raise ValueError("unrecognized artwork")
    width, height = int.from_bytes(picture[16:20], "big"), int.from_bytes(picture[20:24], "big")
    if not (0 < width <= 3840 and 0 < height <= 3840 and width * height <= 3840 * 2160):
        raise ValueError("unrecognized artwork")


def commit(folder, choice, expected, picture, own=None):
    trusted(folder, True)
    kind, _, key = choice.partition(".")
    if kind == "own":
        # The administrator's approval vouches for the theme. Root keeps a
        # bounded name, eleven colors and a checked PNG.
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
        # none, or an approved palette by its name; no picture
        if own is not None:
            raise ValueError("unexpected palette")
        if picture:
            raise ValueError("unexpected artwork")
        if choice == "none":
            colors = NONE
        elif kind == "colors" and re.fullmatch(r"[a-z0-9-]{1,40}", key):
            colors = next(line.split(" ", 1)[1] for line in PALETTES.splitlines() if line.partition(" ")[0] == key)
        else:
            raise ValueError("unknown choice")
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
        sys.exit(3)   # spark-shell says it, in the person's language: root reads no words
