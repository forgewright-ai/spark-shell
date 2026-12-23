"""mousepad_look.py -- mousepad, the editor spark-shell installs with the desktop, in the theme and the language.

    mousepad_look.py scheme --bg=#RRGGBB --fg=... --accent=... --muted=... --ansi=#..,#..  (16)  -> the style scheme
    mousepad_look.py entry SYSTEM_ENTRY LANGUAGE dark|light   -> the desktop entry of ours, or nothing when none is needed
    mousepad_look.py settings on|off|dry RECORD LANGUAGE [FONT] -> a line per setting changed, or that would be
    mousepad_look.py running                                  -> 0 when a mousepad runs now

The font is the desktop's own (font_spec), as foot draws it. The scheme is a GtkSourceView 4 style scheme from the palette. mousepad reads it when it starts. The entry starts
mousepad in spark-shell's language (LANGUAGE) and, under a dark theme, GTK's dark variant (GTK_THEME): mousepad has
no setting of its own for either. The settings go through gsettings; RECORD keeps the value each had before, and off
puts that back while the setting still has spark-shell's value. A setting is changed only where you never set it
(Gio's user value), or it has spark-shell's own earlier value: one you chose, before or since, stays.
"""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys

SCHEME_ID = "spark-shell"
PLUGIN = "mousepad-plugin-gspell"
HEX = re.compile(r"#[0-9a-fA-F]{6}")
LANGUAGE = re.compile(r"[a-z]{2}(_[A-Z]{2})?")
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
    if len(ansi) != 16 or not all(isinstance(c, str) and HEX.fullmatch(c) for c in colors):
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
        if not LANGUAGE.fullmatch(language):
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
    family = spec.split(":")[0].strip(" ")
    size = re.search(r":size=([0-9]+(?:\.[0-9]+)?)", spec)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]*", family):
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


FONT_KEYS = ("use-default-monospace-font", "font-name")


class GSettings:
    """gsettings itself; a test gives a dict in its place. A refusal or a timeout is None, or False for a set."""

    def get(self, schema, key):
        try:
            done = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=10)
        except subprocess.SubprocessError:
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    def set(self, schema, key, value):
        try:
            return subprocess.run(["gsettings", "set", schema, key, value], capture_output=True, timeout=10).returncode == 0
        except subprocess.SubprocessError:
            return False

    def chosen(self, schema, key):
        """True when the person set the key, False when it holds mousepad's default unset, None when it cannot be told
        (no python gi: each family's desktop installs it). gsettings get answers the same for both."""
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio
            source = Gio.SettingsSchemaSource.get_default()
            found = source.lookup(schema, True) if source else None
            if found is None or not found.has_key(key):
                return None
            return Gio.Settings.new_full(found, None, None).get_user_value(key) is not None
        except (ImportError, ValueError, AttributeError):
            return None


def keep(record_path, record):
    """The record in its place in one step; none when it holds nothing."""
    if not record:
        record_path.unlink(missing_ok=True)
        return
    record_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = record_path.with_name(record_path.name + ".new")
    tmp.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(record_path)


def settings(action, record_path, language, store, font=""):
    """-> [(schema key, what)]: on sets spark-shell's values where the person never set the key, or it still has
    spark-shell's own earlier value, each prior value kept in the record before its set; off puts back each that
    still has spark-shell's value and keeps in the record what could not go back; dry says what on would do."""
    record = {}
    if record_path.is_file() and not record_path.is_symlink():
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except ValueError:
            record = {}
    if not isinstance(record, dict):
        record = {}
    said, act = [], action != "dry"
    if action == "off":
        for name, kept in list(record.items()):
            schema, _, key = name.partition(" ")
            now = store.get(schema, key)
            if now is None:
                continue   # no answer: kept, for the next off
            if isinstance(kept, dict) and kept.get("added"):
                items = parse_list(now)
                if kept["added"] not in items:
                    del record[name]
                elif store.set(schema, key, show_list([i for i in items if i != kept["added"]])):
                    said.append((name, "back"))
                    del record[name]
            elif isinstance(kept, dict) and "wanted" in kept and now == kept["wanted"]:
                if store.set(schema, key, kept["prior"]):
                    said.append((name, "back"))
                    del record[name]
            else:
                del record[name]   # changed since by the person: theirs
            keep(record_path, record)
        keep(record_path, record)
        return said

    def free(schema, key, now):
        kept = record.get(schema + " " + key)
        if now is None:
            return False
        if isinstance(kept, dict) and now == kept.get("wanted"):
            return True
        return store.chosen(schema, key) is False   # never set by the person; None, not known, leaves it

    keys = wanted(language, font)
    now = {(schema, key): store.get(schema, key) for schema, key, _ in keys}
    fonts_free = all(free(VIEW, k, now[(VIEW, k)]) for k in FONT_KEYS if (VIEW, k) in now)
    for schema, key, value in keys:
        name = schema + " " + key
        current, kept = now[(schema, key)], record.get(name)
        if current is None or current == value:
            continue
        if not free(schema, key, current) or (key in FONT_KEYS and not fonts_free):
            if kept and act:
                del record[name]   # the person's value now: off leaves it
                keep(record_path, record)
            continue
        said.append((name, value))
        if not act:
            continue
        record[name] = {"prior": kept["prior"] if kept else current, "wanted": value}
        keep(record_path, record)   # before the set, and kept after a refusal: one that timed out may have gone through,
        if not store.set(schema, key, value):   # and off puts back only a key that has spark-shell's value
            said.pop()
    name = PLUGINS + " enabled-plugins"
    current = store.get(PLUGINS, "enabled-plugins")
    if current is not None and name not in record and store.chosen(PLUGINS, "enabled-plugins") is False:
        said.append((name, PLUGIN))
        if act:
            record[name] = {"added": PLUGIN}
            keep(record_path, record)
            if not store.set(PLUGINS, "enabled-plugins", show_list(parse_list(current) + [PLUGIN])):
                said.pop()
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
