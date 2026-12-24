"""micro_hand_back.py -- what spark-shell wrote for micro, handed back: spark-shell sets up no editor now.

    micro_hand_back.py run|dry HOME STATE_DIR

Before v0.236 on set micro up: the colorscheme in settings.json (a file it made, or a key it added), prose defaults
for markdown and text, the sparknotes plugin and the aspell plugin. Each goes only while it is as spark-shell left it;
a change of yours keeps it. The person's own micro files and the micro package stay. One line per piece handed back:
the path, a tab, what happened. dry says the same and touches nothing.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys

SCHEME = "spark-shell"
DEFAULTS = {"softwrap": True, "wordwrap": True, "ruler": False, "savecursor": True,
            "saveundo": True, "diffgutter": False, "colorcolumn": 0}
TYPES = ("ft:markdown", "ft:text", "ft:txt")
SPELL_FILES = {"aspell.lua", "LICENSE", "help", "help/aspell.md", "es.dat", "es_affix.dat",
               "es.multi", "es.rws", "Copyright", "COPYING"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def linked(*paths):
    return any(p.is_symlink() for p in paths)


def write_json(path, obj):
    """obj in path's place in one step, with path's own mode (a settings.json of 0600 stays 0600)."""
    mode = stat.S_IMODE(path.stat().st_mode)
    tmp = path.with_name(path.name + ".spark-shell")
    tmp.write_bytes((json.dumps(obj, ensure_ascii=False, indent=4) + "\n").encode())
    os.chmod(tmp, mode)
    tmp.replace(path)


def without_prose(current, record):
    """settings.json without the prose defaults on added, each only while it still has the value on gave it."""
    current = json.loads(json.dumps(current))
    for kind, info in (record.get("added") or {}).items():
        obj = current.get(kind)
        if kind not in TYPES or not isinstance(obj, dict) or not isinstance(info, dict):
            continue
        for key in info.get("keys") or []:
            if key in DEFAULTS and key in obj and obj[key] == DEFAULTS[key] and type(obj[key]) is type(DEFAULTS[key]):
                del obj[key]
        if info.get("new") and not obj:
            del current[kind]
    return current


def spell_manifest(folder):
    files = {}
    for f in folder.rglob("*"):
        rel = str(f.relative_to(folder))
        if rel not in SPELL_FILES or f.is_symlink() or not (f.is_file() or (rel == "help" and f.is_dir())):
            return None
        files[rel] = digest(f.read_bytes()) if f.is_file() else None
    return files


def hand_back(home, state, act):
    """-> [(path, what)]: each piece handed back, or that would be with act False."""
    said = []
    root = home / ".config" / "micro"
    settings = root / "settings.json"
    notes_record, settings_record, spell_record = state / "micro.notes", state / "micro.settings", state / "micro.aspell"

    # the notes plugin and the prose defaults
    current = None
    if root.is_symlink() or not root.is_dir():
        pass
    elif notes_record.is_file() and not notes_record.is_symlink():
        record = read_json(notes_record) or {}
        plugin = root / "plug" / "sparknotes" / "sparknotes.lua"
        if (not linked(root / "plug", plugin.parent, plugin) and plugin.is_file()
                and digest(plugin.read_bytes()) == record.get("plugin")):
            said.append((plugin.parent, "removed (spark-shell made it)"))
            if act:
                plugin.unlink()
                try:
                    plugin.parent.rmdir()
                except OSError:
                    pass
        if settings.is_file() and not settings.is_symlink():
            before = read_json(settings)
            if isinstance(before, dict):
                current = without_prose(before, record)
                if current != before:
                    said.append((settings, "the prose settings spark-shell added removed, the rest yours"))
                    if act:
                        write_json(settings, current)
    if act and notes_record.is_file():
        notes_record.unlink()

    # the colorscheme: the file on made, or the key it added, while they name spark-shell's scheme
    if settings_record.is_file() and not settings_record.is_symlink():
        made = settings_record.read_text(encoding="utf-8", errors="replace").strip() == "file"
        if settings.is_file() and not settings.is_symlink():
            if current is None:
                current = read_json(settings)
            if isinstance(current, dict) and current.get("colorscheme") == SCHEME:
                if made and current == {"colorscheme": SCHEME}:
                    said.append((settings, "removed (spark-shell made it)"))
                    if act:
                        settings.unlink()
                else:
                    said.append((settings, "its colorscheme line removed, the rest yours"))
                    if act:
                        del current["colorscheme"]
                        write_json(settings, current)
        if act:
            settings_record.unlink()

    # the aspell plugin, while every file is the one on wrote
    spell = root / "plug" / "aspell"
    if spell_record.is_file() and not linked(root, root / "plug", spell, spell_record):
        record = read_json(spell_record)
        if spell.is_dir() and record and spell_manifest(spell) == record:
            said.append((spell, "removed (spark-shell made it)"))
            if act:
                shutil.rmtree(spell)
        if act:
            spell_record.unlink()
    return said


if __name__ == "__main__":
    try:
        for path, what in hand_back(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[1] == "run"):
            print(f"{path}\t{what}")
    except (OSError, ValueError, IndexError):
        sys.exit(1)
