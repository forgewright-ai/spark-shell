"""Add missing prose defaults. Remember only what we supplied, never a user's settings."""
import hashlib
import json
import os
from pathlib import Path
import sys
import re
import tempfile


DEFAULTS = {"softwrap": True, "wordwrap": True, "ruler": False, "savecursor": True,
            "saveundo": True, "diffgutter": False, "colorcolumn": 0}
TYPES = ("ft:markdown", "ft:text", "ft:txt")


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=4) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def defaults(settings, kind):
    # Micro merges matching globs in unspecified order. Never compete with one.
    blocked = set(settings)
    for selector, options in settings.items():
        if not isinstance(options, dict):
            continue
        if selector.startswith("ft:"):
            if selector != kind:
                continue
        elif re.search(r"\.[a-zA-Z0-9]+$", selector):
            endings = (".md", ".markdown", ".mkd", ".mkdn", ".livemd") if kind == "ft:markdown" else (".txt",)
            if not selector.lower().endswith(endings):
                continue
        blocked.update(options)
    return {key: value for key, value in DEFAULTS.items() if key not in blocked}


def apply(action, settings, record):
    root = settings.parent
    plugin = root / "plug" / "sparknotes" / "sparknotes.lua"
    blocked = any(p.is_symlink() for p in (root / "plug", plugin.parent, plugin))
    if root.is_symlink() or record.is_symlink():
        return
    if action != "on":
        if not record.is_file():
            return
        state = json.loads(record.read_bytes())
        owns = not blocked and plugin.is_file() and digest(plugin.read_bytes()) == state.get("plugin")
        if action == "owns":
            return print("yes" if owns else "no")
        if action == "off" and owns:
            plugin.unlink()
            try:
                plugin.parent.rmdir()
            except OSError:
                pass
    if settings.is_symlink() or not settings.is_file():
        if action == "off":
            record.unlink()
        return
    if action == "on" and not (root / "buffers").exists():
        (root / "buffers").mkdir(mode=0o700)
    try:
        current = json.loads(settings.read_bytes())
    except ValueError:
        current = None
    if not isinstance(current, dict):
        if action == "off":
            record.unlink()
        return
    if action == "on":
        if record.exists():
            return  # including deliberate edits and removals since setup
        added = {}
        for kind in TYPES:
            if not isinstance(current.get(kind, {}), dict):
                continue
            opts = defaults(current, kind)
            if opts:
                added[kind] = {"new": kind not in current, "keys": list(opts)}
                current.setdefault(kind, {}).update(opts)
        state = {"added": added}
        if not blocked and not plugin.parent.exists() and current.get("sparknotes", True) is True:
            # Only constants from DEFAULTS enter Lua, never input from settings.json.
            lines = []
            for key, value in defaults(current, "ft:unknown").items():
                lines.append('        b:SetOption("%s", "%s")' % (key, json.dumps(value)))
            timer = "autosave" not in current
            code = Path(__file__).with_suffix(".lua").read_text(encoding="utf-8")
            data = code.replace("-- TEXT_DEFAULTS", "\n".join(lines)).replace("SAVE_SECONDS", "4" if timer else "0").encode()
            write(plugin, data)
            state["plugin"] = digest(data)
        write(record, encode(state))
        if added:
            write(settings, encode(current))
        return
    changed = False
    for kind, info in state["added"].items():
        obj = current.get(kind)
        if kind not in TYPES or not isinstance(obj, dict):
            continue
        for key in info["keys"]:
            if key in DEFAULTS and key in obj and encode(obj[key]) == encode(DEFAULTS[key]):
                del obj[key]
                changed = True
        if info["new"] and not obj:
            del current[kind]
    if action == "preview":
        print(json.dumps(current))
        return
    if changed:
        write(settings, encode(current))
    record.unlink()


def blank_note(folder):
    """Reserve the draft inside the editor session. Keep any file the writer touched."""
    import subprocess
    import time
    directory = folder.resolve(strict=True)
    directory.relative_to((Path.home() / "notes").resolve(strict=True))
    stamp = time.strftime("%Y-%m-%d %H%M")
    for number in range(1, 1001):
        name = stamp + ("" if number == 1 else f" {number}") + ".md"
        path = directory / name
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            continue
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from spark_lang import tr
        sys.exit(tr("No free draft name"))
    before = os.fstat(fd)
    try:
        return subprocess.call(["micro", str(path)], env=dict(os.environ, SPARK_NOTES_FILE=str(path)))
    finally:
        try:
            after = path.lstat()
            if os.path.samestat(before, after) and not after.st_size and before.st_ctime_ns == after.st_ctime_ns:
                path.unlink()
        except FileNotFoundError:
            pass
        finally:
            os.close(fd)


if __name__ == "__main__" and sys.argv[1:2] == ["blank"]:
    sys.exit(blank_note(Path(sys.argv[2])))


if __name__ == "__main__":
    try:
        apply(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
    except (OSError, ValueError, KeyError, TypeError):
        sys.exit(1)
