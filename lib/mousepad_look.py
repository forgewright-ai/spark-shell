"""mousepad_look.py -- mousepad, the editor spark-shell installs with the desktop, in the theme and the language.

    mousepad_look.py scheme --bg=#RRGGBB --fg=... --accent=... --muted=... --ansi=#..,#..  (16)  -> the style scheme
    mousepad_look.py entry SYSTEM_ENTRY LANGUAGE dark|light   -> the desktop entry of ours, or nothing when none is needed
    mousepad_look.py settings on|off|dry RECORD LANGUAGE [FONT] -> a line per setting changed, or that would be
    mousepad_look.py running                                  -> 0 when a mousepad runs now

The font is the desktop's own (font_spec), as foot draws it. The scheme is a GtkSourceView 4 style scheme from the palette. mousepad reads it when it starts. The entry starts
mousepad in spark-shell's language (LANGUAGE) and, under a dark theme, GTK's dark variant (GTK_THEME): mousepad has
no setting of its own for either. The settings go through gsettings; RECORD keeps the value each had before, and off
puts that back while the setting still has spark-shell's value. One you changed since is yours and stays.
"""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys

SCHEME_ID = "spark-shell"
PLUGIN = "mousepad-plugin-gspell"
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
LANGUAGE = re.compile(r"^[a-z]{2}(_[A-Z]{2})?$")
SPELL = {"en": "en_US", "es": "es_ES", "pt_BR": "pt_BR"}   # the dictionaries the families install (distro/*.env)
VIEW = "org.xfce.mousepad.preferences.view"
PLUGINS = "org.xfce.mousepad.state.application"
GSPELL = "org.xfce.mousepad.plugins.gspell.preferences"


def mix(a, b, part):
    """a moved part of the way to b, both #rrggbb."""
    x, y = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join("%02x" % round(p + (q - p) * part) for p, q in zip(x, y))


def scheme(bg, fg, accent, muted, ansi):
    """The palette as a GtkSourceView 4 style scheme: the text on the theme's ground, the code in the terminal's
    sixteen colors as foot shows them, and nothing named that the palette does not give."""
    colors = [bg, fg, accent, muted, *ansi]
    if len(ansi) != 16 or not all(isinstance(c, str) and HEX.match(c) for c in colors):
        raise ValueError("color")
    line = mix(bg, fg, 0.06)
    styles = [
        ("text", {"foreground": fg, "background": bg}),
        ("selection", {"foreground": bg, "background": accent}),
        ("selection-unfocused", {"foreground": fg, "background": mix(bg, fg, 0.2)}),
        ("cursor", {"foreground": accent}),
        ("current-line", {"background": line}),
        ("line-numbers", {"foreground": muted, "background": bg}),
        ("current-line-number", {"foreground": fg, "background": line}),
        ("bracket-match", {"foreground": accent, "bold": "true"}),
        ("bracket-mismatch", {"foreground": ansi[9], "underline": "error"}),
        ("search-match", {"foreground": bg, "background": ansi[3]}),
        ("draw-spaces", {"foreground": muted}),
        ("right-margin", {"foreground": muted, "background": line}),
        ("def:comment", {"foreground": ansi[8], "italic": "true"}),
        ("def:constant", {"foreground": ansi[3]}),
        ("def:string", {"foreground": ansi[2]}),
        ("def:special-char", {"foreground": ansi[4]}),
        ("def:identifier", {"foreground": ansi[6]}),
        ("def:statement", {"foreground": ansi[4]}),
        ("def:type", {"foreground": ansi[12]}),
        ("def:preprocessor", {"foreground": ansi[5]}),
        ("def:error", {"foreground": ansi[9], "bold": "true"}),
        ("def:warning", {"foreground": ansi[11]}),
        ("def:note", {"foreground": accent, "bold": "true"}),
        ("def:heading", {"foreground": accent, "bold": "true"}),
        ("def:emphasis", {"italic": "true"}),
        ("def:strong-emphasis", {"bold": "true"}),
        ("def:link-text", {"foreground": accent}),
        ("def:link-destination", {"foreground": ansi[6], "underline": "single"}),
    ]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           "<!-- rendered by spark-shell from the theme's palette; on renders it again at a theme change, off removes it -->",
           f'<style-scheme id="{SCHEME_ID}" name="{SCHEME_ID}" version="1.0">',
           "  <author>spark-shell</author>",
           "  <description>the colors of your spark-shell theme</description>"]
    for name, attrs in styles:
        out.append(f'  <style name="{name}" ' + " ".join(f'{k}="{v.lower()}"' for k, v in attrs.items()) + "/>")
    out.append("</style-scheme>")
    return "\n".join(out) + "\n"


def entry(system, language, dark):
    """The system's desktop entry with each Exec started in spark-shell's language and, dark, GTK's dark variant;
    None when neither is asked, so the system's own entry stands."""
    words = []
    if language:
        if not LANGUAGE.match(language):
            raise ValueError("language")
        words.append("LANGUAGE=" + language)
    if dark:
        words.append("GTK_THEME=Adwaita:dark")
    if not words:
        return None
    out = ["# rendered by spark-shell: mousepad in your language and your theme's light or dark; off removes it"]
    for line in system.splitlines():
        if line.startswith("# rendered by spark-shell"):
            continue
        if line.startswith("DBusActivatable="):
            continue   # activated by the bus, a launcher would skip the Exec line and its words
        if line.startswith("Exec="):
            command, theirs = line[5:], []
            if command.startswith("env "):   # the system's own words kept; ours from before replaced
                parts = command[4:].split(" ")
                while len(parts) > 1 and "=" in parts[0]:
                    word = parts.pop(0)
                    if not word.startswith(("LANGUAGE=", "GTK_THEME=")):
                        theirs.append(word)
                command = " ".join(parts)
            line = "Exec=env " + " ".join(theirs + words) + " " + command
        out.append(line)
    return "\n".join(out) + "\n"


def parse_list(text):
    text = text.strip()
    if text.startswith("@as "):
        text = text[4:]
    value = ast.literal_eval(text)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError("list")
    return value


def show_list(items):
    return "[" + ", ".join("'%s'" % i for i in items) + "]" if items else "@as []"


def pango_font(spec):
    """foot's font spec (Monaspace Neon:size=11) as a Pango name (Monaspace Neon 11); None for one it cannot say."""
    family = spec.split(":")[0].strip()
    size = re.search(r":size=([0-9]+(?:\.[0-9]+)?)", spec)
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9 _-]*$", family):
        return None
    return "%s %s" % (family, size.group(1) if size else "11")


def wanted(language, font=""):
    """(schema, key, value) spark-shell sets: its scheme, prose wrapped, spelling in the language, the desktop's font."""
    keys = [(VIEW, "color-scheme", "'%s'" % SCHEME_ID),
            (VIEW, "word-wrap", "true"),
            (GSPELL, "default-language", "'%s'" % SPELL.get(language, "en_US"))]
    name = pango_font(font) if font else None
    if name:
        keys += [(VIEW, "use-default-monospace-font", "false"), (VIEW, "font-name", "'%s'" % name)]
    return keys


class GSettings:
    """gsettings itself; a test gives a dict in its place."""

    def get(self, schema, key):
        done = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=10)
        return done.stdout.strip() if done.returncode == 0 else None

    def set(self, schema, key, value):
        return subprocess.run(["gsettings", "set", schema, key, value], capture_output=True, timeout=10).returncode == 0


def settings(action, record_path, language, store, font=""):
    """-> [(schema key, what)]: on sets spark-shell's values and keeps each prior one; off puts those back while the
    setting still has spark-shell's value; dry says what on would do. A key the person changed since is theirs."""
    record = {}
    if record_path.is_file() and not record_path.is_symlink():
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except ValueError:
            record = {}
    said, act = [], action != "dry"
    if action == "off":
        for name, kept in list(record.items()):
            schema, _, key = name.partition(" ")
            now = store.get(schema, key)
            if now is None:
                continue
            if kept.get("added"):
                items = parse_list(now)
                if kept["added"] in items:
                    items.remove(kept["added"])
                    if store.set(schema, key, show_list(items)):
                        said.append((name, "back"))
            elif "wanted" in kept and now == kept["wanted"] and store.set(schema, key, kept["prior"]):
                said.append((name, "back"))
        if record_path.exists():
            record_path.unlink()
        return said
    changed = False
    for schema, key, value in wanted(language, font):
        name = schema + " " + key
        now = store.get(schema, key)
        kept = record.get(name)
        if now is None or now == value or (kept and kept.get("yours")):
            continue
        if kept and now != kept["wanted"]:
            record[name] = {"yours": True}   # changed by the person since: theirs from now on
            changed = True
            continue
        said.append((name, value))
        if act and store.set(schema, key, value):
            record[name] = {"prior": kept["prior"] if kept else now, "wanted": value}
            changed = True
    name = PLUGINS + " enabled-plugins"
    now = store.get(PLUGINS, "enabled-plugins")
    if now is not None and name not in record:
        items = parse_list(now)
        if PLUGIN not in items:
            said.append((name, PLUGIN))
            if act and store.set(PLUGINS, "enabled-plugins", show_list(items + [PLUGIN])):
                record[name] = {"added": PLUGIN}
                changed = True
    if act and changed:
        record_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = record_path.with_name(record_path.name + ".new")
        tmp.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(record_path)
    return said


def running(proc=Path("/proc")):
    for comm in proc.glob("[0-9]*/comm"):
        try:
            if comm.read_text(encoding="utf-8", errors="replace").strip() == "mousepad":
                return True
        except OSError:
            continue
    return False


def main(argv):
    if argv[:1] == ["scheme"]:
        opts = dict(a[2:].split("=", 1) for a in argv[1:] if a.startswith("--") and "=" in a)
        sys.stdout.write(scheme(opts["bg"], opts["fg"], opts["accent"], opts["muted"], opts["ansi"].rstrip(",").split(",")))
        return 0
    if argv[:1] == ["entry"]:
        text = entry(Path(argv[1]).read_text(encoding="utf-8"), argv[2], argv[3] == "dark")
        sys.stdout.write(text or "")
        return 0
    if argv[:1] == ["settings"] and argv[1] in ("on", "off", "dry"):
        for name, what in settings(argv[1], Path(argv[2]), argv[3], GSettings(), argv[4] if len(argv) > 4 else ""):
            print(f"{name}\t{what}")
        return 0
    if argv[:1] == ["running"]:
        return 0 if running() else 1
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError, IndexError, SyntaxError, subprocess.SubprocessError):
        sys.exit(1)
