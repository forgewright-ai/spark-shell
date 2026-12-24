"""mpv_look.py -- mpv in the theme's colors. Its words stay English: it has almost no interface.

    mpv_look.py on|off|dry|dry-off MPV_DIR [--bg=#RRGGBB --fg=... --accent=... --muted=...]
        -> a line per file changed, or that would change: PATH<TAB>written|removed
    mpv_look.py running -> 0 when an mpv runs now

Two marked blocks, the rest of each file untouched. script-opts/osc.conf: the stock OSC's colors (options mpv 0.39
added; the five families ship 0.40 or later) and its box a little less clear, so its text reads over any frame.
mpv.conf: the OSD's colors and the ground around the video. Subtitles keep mpv's white on black: they sit on the
video, where no palette is sure to read. A block goes first in its file, so a line of yours below it wins, and an option you set anywhere in the file stays out of it.
off takes the blocks away. A file that is a link is yours and stays. mpv reads both when it starts.
"""
import os
import re
import stat
import sys
from pathlib import Path

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
BEGIN = "# >>> rendered by spark-shell from the theme's palette: on writes this block, off removes it"
END = "# <<< spark-shell"
ALIASES = {"osd-border-color": "osd-outline-color", "osd-shadow-color": "osd-back-color"}   # mpv 0.39's old names
BOX_ALPHA = 20   # the OSC's box, 0 opaque to 255 clear: mpv's 80 lets a frame show through enough to sink the
                 # theme's text under 4.5:1 on some palettes; at 20 every bundled one reads over any frame


def rgb(color):
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def luminance(channels):
    """WCAG 2 relative luminance of sRGB channels, 0 to 1."""
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(one, other):
    """WCAG 2 contrast ratio of two #rrggbb colors, 1 to 21."""
    light, dark = sorted((luminance(rgb(one)), luminance(rgb(other))), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def over(color, video, alpha=BOX_ALPHA):
    """color drawn with mpv's alpha (0 opaque, 255 clear) over video, both #rrggbb."""
    part = alpha / 255
    return "#" + "".join("%02x" % round(c * 255 * (1 - part) + v * 255 * part) for c, v in zip(rgb(color), rgb(video)))


def grounds(bg):
    """The OSC box as a person sees it: the theme's ground over a black frame and over a white one."""
    return over(bg, "#000000"), over(bg, "#ffffff")


def readable(bg, *candidates):
    """The first candidate at 4.5:1 on the box over any frame; else black or white, whichever reads better."""
    for color in candidates:
        if all(contrast(color, g) >= 4.5 for g in grounds(bg)):
            return color
    return max(("#000000", "#ffffff"), key=lambda c: min(contrast(c, g) for g in grounds(bg)))


def options(bg, fg, accent, muted):
    """-> {file: [(option, value)]}: the palette as mpv's options. Text on the OSC's box reads at 4.5:1 or more."""
    colors = [bg, fg, accent, muted]
    if not all(isinstance(c, str) and HEX.match(c) for c in colors):
        raise ValueError("color")
    bg, fg, accent, muted = (c.lower() for c in colors)
    text = readable(bg, fg)
    held = readable(bg, accent, muted, text)
    osc = [("boxalpha", str(BOX_ALPHA)), ("background_color", bg), ("timecode_color", text), ("title_color", text),
           ("time_pos_color", text), ("time_pos_outline_color", bg), ("buttons_color", text), ("top_buttons_color", text),
           ("small_buttonsL_color", text), ("small_buttonsR_color", text), ("held_element_color", held)]
    osd_text = fg if contrast(fg, bg) >= 4.5 else max(("#000000", "#ffffff"), key=lambda c: contrast(c, bg))
    conf = [("osd-color", osd_text), ("osd-outline-color", bg), ("osd-back-color", bg), ("background-color", bg)]
    return {"script-opts/osc.conf": osc, "mpv.conf": conf}


def named(line):
    """The option a config line sets, or None: 'name=value', '--name=value', a bare flag; comments and [profiles] not."""
    m = re.match(r"\s*(?:--)?([A-Za-z0-9_-]+)\s*(?:=|$)", line)
    return m.group(1) if m and not line.lstrip().startswith(("#", "[")) else None


def without_block(text):
    """text with spark-shell's block taken out; the person's lines as they were. A block without its end line is
    left whole: a line of the person's may follow the start."""
    lines = text.splitlines(keepends=True)
    bare = [line.rstrip("\r\n") for line in lines]
    if BEGIN not in bare or END not in bare[bare.index(BEGIN):]:
        return text
    start = bare.index(BEGIN)
    end = bare.index(END, start)
    return "".join(lines[:start] + lines[end + 1:])


def merged(text, pairs, quote=""):
    """text with spark-shell's block of pairs first, less each option the person sets; pairs None: the block gone."""
    own = without_block(text)
    theirs = {ALIASES.get(named(line), named(line)) for line in own.splitlines()}
    keep = [(k, v) for k, v in (pairs or []) if k not in theirs]
    if not keep:
        return own
    return "\n".join([BEGIN, *(f"{k}={quote}{v}{quote}" for k, v in keep), END]) + "\n" + own


def apply(action, mpv_dir, pairs_by_file):
    """-> [(path, what)]: on with the blocks of pairs_by_file, off without them; dry and dry-off say what those would
    change. A file left empty goes."""
    removing, acting = action in ("off", "dry-off"), action in ("on", "off")
    said = []
    for rel in ("script-opts/osc.conf", "mpv.conf"):
        path = mpv_dir / rel
        if path.is_symlink() or (path.exists() and not path.is_file()):
            continue
        # bytes as they are: a person's line ends and a file in another encoding come back unchanged
        before = path.read_bytes().decode("utf-8", "surrogateescape") if path.exists() else ""
        # mpv.conf ends a bare value at '#', so a color is quoted there; the OSC's reader takes a value as it stands
        after = merged(before, None if removing else pairs_by_file[rel], '"' if rel == "mpv.conf" else "")
        if after == before:
            continue
        gone = not after.strip()
        if gone and not path.exists():
            continue
        said.append((path, "removed" if gone else "written"))
        if not acting:
            continue
        if gone:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        # the file's own mode kept, 0644 for a new one; the new file is made 0600 and given it before the text goes in
        mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
        new = path.with_name(path.name + ".new")
        new.unlink(missing_ok=True)
        fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), mode)
            out.write(after.encode("utf-8", "surrogateescape"))
        new.replace(path)
    return said


def running(proc=Path("/proc")):
    """Whether an mpv runs now: it reads its colors when it starts, so an open one takes new ones at its next start."""
    for comm in proc.glob("[0-9]*/comm"):
        try:
            if comm.read_text(encoding="utf-8", errors="replace").strip() == "mpv":
                return True
        except OSError:
            continue
    return False


def main(argv):
    if argv == ["running"]:
        return 0 if running() else 1
    if len(argv) < 2 or argv[0] not in ("on", "off", "dry", "dry-off"):
        print(__doc__, file=sys.stderr)
        return 2
    action, mpv_dir = argv[0], Path(argv[1])
    pairs = {}
    if action in ("on", "dry"):
        given = dict(a[2:].split("=", 1) for a in argv[2:] if a.startswith("--") and "=" in a)
        try:
            pairs = options(given.get("bg", ""), given.get("fg", ""), given.get("accent", ""), given.get("muted", ""))
        except ValueError:
            print("mpv_look: the theme has a color that is not #rrggbb", file=sys.stderr)
            return 1
    for path, what in apply(action, mpv_dir, pairs):
        print(f"{path}\t{what}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
