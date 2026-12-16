#!/usr/bin/env python3
"""Home's compositor adapter: named bindings and serialized open-or-focus.

No shell evaluation. The compositor owns windows; the existing process owns
its draft, conversation, providers and navigation state.
"""
import fcntl
import glob
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
import compositor  # noqa: E402
from spark_lang import tr  # noqa: E402


def config_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "spark-shell"


def chord(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_+]+", value):
        raise ValueError("desktop keys use modifiers and a keysym, separated by +")
    parts = value.split("+")
    aliases = {"super": "Mod4", "alt": "Mod1", "ctrl": "Ctrl", "shift": "Shift", "mod4": "Mod4", "mod1": "Mod1"}
    mods = [aliases.get(p.lower()) for p in parts[:-1]]
    if None in mods or len(mods) != len(set(mods)) or not parts[-1]:
        raise ValueError("unknown or repeated desktop modifier")
    key = {"enter": "Return", "esc": "Escape", "space": "space"}.get(parts[-1].lower(), parts[-1])
    return "+".join(sorted(mods, key=["Mod4", "Ctrl", "Mod1", "Shift"].index) + [key])


def bindings(source, overrides):
    if not isinstance(overrides, dict):
        raise ValueError("desktop-keys.json must be an object of action: key")
    lines = source.splitlines()
    known, binds = set(), []
    action, scope, last = None, "default", None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("mode ") and stripped.endswith("{"):
            scope = stripped
        elif stripped == "}":
            scope = "default"
        elif stripped.startswith("# action: "):
            action = stripped[len("# action: "):]
        elif stripped.startswith("bindsym "):
            rest = stripped[len("bindsym "):].split(None, 1)
            flags = ""
            while rest[0].startswith("--"):   # a --release binding belongs to the press binding before it
                flags += rest[0] + " "
                rest = rest[1].split(None, 1)
            default, command = rest
            if "--release" in flags:   # the other half of the binding before it, under the same name
                if last is None:
                    raise ValueError(tr("a release binding with no binding before it: %s") % stripped)
                action = last
            else:
                if action is None:
                    raise ValueError(tr("binding has no named action: %s") % stripped)
                if action in known:
                    raise ValueError(tr("duplicate desktop action: %s") % action)
                known.add(action)
            key = chord(overrides.get(action, default.replace("$mod", "Super")))
            identity = (scope, "--release" in flags, key.lower())   # a press and its release share a key; two presses do not
            binds.append((i, line[:len(line) - len(line.lstrip())], flags, key, command, action, identity))
            if "--release" not in flags:
                last = action
            action = None
    unknown = set(overrides) - known
    if unknown:
        raise ValueError(tr("unknown desktop action: %s") % ", ".join(sorted(unknown)))
    # a key you chose wins: a default action on it yields, both its halves unbound, and is in no list of the keys
    yours = {identity: action for _, _, _, _, _, action, identity in binds if action in overrides}
    yields = {action: yours[identity] for _, _, _, _, _, action, identity in binds if action not in overrides and identity in yours}
    seen, result = {}, []
    for i, indent, flags, key, command, action, identity in binds:
        if action in yields:
            lines[i] = indent + "# unbound: desktop-keys.json gives " + key + " to " + yields[action]
            continue
        if identity in seen:
            raise ValueError(tr("desktop key conflict: %s and %s") % (seen[identity], action))
        seen[identity] = action
        lines[i] = indent + "bindsym " + flags + key + " " + command
        if "--release" not in flags:
            result.append((action, key.replace("Mod4", "Super").replace("Mod1", "Alt")))
    return "\n".join(lines) + "\n", result


# sway's modifier names, any case, and the order help says them in; a key's name where people write another
MODIFIERS = {"shift": "Shift", "lock": "Lock", "ctrl": "Ctrl", "control": "Ctrl", "mod1": "Alt", "alt": "Alt",
             "mod2": "Mod2", "mod3": "Mod3", "mod4": "Super", "super": "Super", "mod5": "Mod5"}
HELD = ["Super", "Ctrl", "Alt", "Shift", "Mod2", "Mod3", "Mod5", "Lock"]
SAID = {"prior": "PageUp", "page_up": "PageUp", "next": "PageDown", "page_down": "PageDown", "space": "Space"}
CHIP = 24   # the longest key the dialog shows on a row of help (component/dialog/src/model.rs)
APART = ("--release", "--locked", "--inhibited", "--border", "--whole-window", "--exclude-titlebar", "--input-device=")   # a flag that makes another binding of the same key


def combo(key):
    """A bindsym's key -> (what makes two of them one binding to sway, its name as people write it: Super+Ctrl+Left)."""
    parts = key.split("+")
    held = sorted({MODIFIERS.get(p.lower(), p) for p in parts[:-1]}, key=lambda m: HELD.index(m) if m in HELD else len(HELD))
    name = SAID.get(parts[-1].lower(), parts[-1])
    return (tuple(m.lower() for m in held), name.lower()), "+".join(held + [name])


def expand(line, names):
    """sway's $variables in a line, the longest name first where two start alike, as sway replaces them."""
    if "$" not in line or not names:
        return line
    longest = sorted(names, key=len, reverse=True)
    out, i = [], 0
    while i < len(line):
        name = next((n for n in longest if line[i] == "$" and line.startswith(n, i)), None)
        out.append(names[name] if name else line[i])
        i += len(name) if name else 1
    return "".join(out)


def config_lines(text):
    """A config's lines as sway reads them: one that ends in a backslash goes on in the next; blank ones gone."""
    held = ""
    for raw in text.splitlines():
        line = (held + " " + raw.strip()).strip() if held else raw.strip()
        held = ""
        if line.endswith("\\") and not line.startswith("#"):
            held = line[:-1].rstrip()
        elif line:
            yield line
    if held:
        yield held


def bound(text, path):
    """Each action's key as the config at path binds it now, its includes read where they stand, as sway reads them: a
    later bindsym of the same key takes it, an unbindsym frees it, and a binding without a name whose command is an
    action's is that action's (your config.d). -> {action: key}; an action bound to nothing is not in it."""
    names, binds, commands, seen = {}, {}, {}, {os.path.realpath(path)}

    def walk(text, here):
        blocks, action = [], None
        for line in config_lines(text):
            if line.startswith("#"):
                action = line[len("# action: "):].strip() if line.startswith("# action: ") else action
                continue
            if line == "}" or line.endswith("{"):   # a block's lines are its opening words and their own: mode "resize" bindsym ...
                blocks = blocks[:-1] if line == "}" else blocks + [line[:-1].strip()]
                action = None
                continue
            word, _, rest = " ".join(blocks + [line]).partition(" ")
            if word == "set":
                name, _, value = rest.strip().partition(" ")
                names[name] = expand(value.strip(), names)
            elif word == "include":
                pattern = os.path.expanduser(os.path.expandvars(expand(rest.strip(), names).strip("\"'")))
                for file in sorted(glob.glob(os.path.join(here, pattern))):
                    real = os.path.realpath(file)
                    if real in seen or not os.path.isfile(real):
                        continue
                    seen.add(real)
                    try:
                        walk(Path(real).read_text(errors="replace"), os.path.dirname(real))
                    except OSError:
                        continue   # sway reads no file it cannot open either
            elif word in ("bindsym", "unbindsym"):
                words, flags = expand(rest, names).split(), []
                while words and words[0].startswith("--"):
                    flags.append(words.pop(0))
                if words:
                    same, said = combo(words[0])
                    identity = (tuple(sorted(f for f in flags if f.startswith(APART))), same)
                    binds.pop(identity, None)   # the newest stands last
                    if word == "bindsym":
                        command = " ".join(words[1:])
                        mine = None if "--release" in flags else action
                        binds[identity] = (said, command, mine, "--release" in flags)
                        if mine:
                            commands.setdefault(mine, command)
            action = None

    walk(text, os.path.dirname(os.path.abspath(path)))
    keys = {}
    for said, _, action, _ in binds.values():
        if action:
            keys.setdefault(action, said)
    for said, command, action, release in binds.values():
        for name, own in commands.items():
            if not action and not release and name not in keys and own == command:
                keys[name] = said
    return keys


def chips(keys):
    """Several actions' keys, the modifiers they share said once: Super+arrow, Super+1..0, Super+PageUp PageDown; a
    chip for each run of keys that share them, and one for each key of a run longer than a chip the dialog shows."""
    runs = []
    for key in keys:
        held, _, name = key.rpartition("+")
        if runs and runs[-1][0] == held:
            runs[-1][1].append(name)
        else:
            runs.append((held, [name]))
    out = []
    for held, names in runs:
        if sorted(names) == ["Down", "Left", "Right", "Up"]:
            names = ["arrow"]
        elif names == ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]:
            names = ["1..0"]
        chip = (held + "+" if held else "") + " ".join(names)
        out += [chip] if len(chip) <= CHIP or len(names) == 1 else [(held + "+" if held else "") + n for n in names]
    return out


def template_text(template):
    return re.sub(r"(?m)^@[A-Z_]+@.*$", "", Path(template).read_text())   # a line a render keeps or drops (the bar's) is none of the keys


def configured(template, config):
    """The keys bound now: by the config the compositor loaded, else the config file, else the template with your
    desktop-keys.json."""
    loaded = compositor.config_loaded()
    if loaded is not None:
        return bound(loaded, config)
    try:
        if Path(config).is_file():
            return bound(Path(config).read_text(errors="replace"), config)
    except OSError:
        pass   # a config it cannot read: the template's keys, as below
    text = template_text(template)
    try:
        text = bindings(text, read_overrides())[0]
    except (ValueError, OSError):
        pass   # desktop-keys.json the render refuses too, or one it cannot read: the template's own keys
    return bound(text, template)


def help_said(template, config, rows):
    """help's desktop rows by the keys bound now; where those say none, or cannot be read, the template's own keys,
    never no keys at all."""
    try:
        said = list(help_rows(rows, configured(template, config)))
    except (ValueError, OSError, subprocess.SubprocessError):
        said = []
    if not any(row.split("\t")[2] for row in said):
        said = list(help_rows(rows, bound(template_text(template), template)))
    return said


def help_rows(rows, keys):
    """help's desktop rows, SUBJECT<tab>WHAT<tab>ACTIONS[<tab>WORDS] -> SUBJECT<tab>WHAT<tab>KEY: the keys those
    actions have now, then the words (twice); a row whose actions have none says so with an empty key, and help
    shows it as not bound (#a4-help)."""
    for row in rows:
        subject, what, actions, *then = row.split("\t")
        found = list(chips([keys[a] for a in actions.split() if a in keys]))
        for chip in found or [""]:
            yield "\t".join([subject, what, " ".join([chip] + then) if chip else ""])


def read_overrides():
    file = config_dir() / "desktop-keys.json"
    return json.loads(file.read_text()) if file.exists() else {}


def wm(*args):
    return compositor.msg(*args)


def ours(node):
    """Whether the window is home's own by its program: a terminal's program, or a host it is on, can take any app id
    (foot's OSC 176). One whose words cannot be read is taken at its app id."""
    try:
        words = Path("/proc/%d/cmdline" % node["pid"]).read_bytes()
    except (KeyError, TypeError, OSError):
        return True
    return not words or b"spark-dialog" in words or b"--spark-shell" in words


def home_id(tree):
    if tree.get("app_id") == "spark-dialog" and isinstance(tree.get("id"), int) and ours(tree):
        return tree["id"]
    for child in tree.get("nodes", []) + tree.get("floating_nodes", []):
        found = home_id(child)
        if found is not None:
            return found
    return None


def placed(tree, ident, workspace=None):
    """The window with this id and the workspace it stands on, or (None, None)."""
    if tree.get("type") == "workspace":
        workspace = tree
    if tree.get("id") == ident:
        return tree, workspace
    for child in tree.get("nodes", []) + tree.get("floating_nodes", []):
        found = placed(child, ident, workspace)
        if found[0] is not None:
            return found
    return None, None


def fit(tree, ident):
    """The window inside the space the bar leaves (#234). Sway holds a floating window to the screen, not to the
    workspace's area, so on a short screen home would run under the bar and past the bottom edge. The command
    that brings it inside, or None when it fits."""
    window, workspace = placed(tree, ident)
    if window is None or workspace is None:
        return None
    rect, area = window.get("rect") or {}, workspace.get("rect") or {}
    try:
        width, height = int(rect["width"]), int(rect["height"])
        room_w, room_h = int(area["width"]), int(area["height"])
        x, y, ax, ay = int(rect["x"]), int(rect["y"]), int(area["x"]), int(area["y"])
        # the band the window wears stands over its rect: it takes room of the area too
        band = int((window.get("deco_rect") or {}).get("height") or 0)
    except (KeyError, TypeError, ValueError):
        return None
    room_h -= band
    if min(room_w, room_h) <= 0:
        return None
    w, h = min(width, room_w), min(height, room_h)
    if (w, h) == (width, height) and ax <= x and ay + band <= y and x + w <= ax + room_w and y + h <= ay + band + room_h:
        return None
    return "[con_id=%d] resize set width %d px height %d px, move position center" % (ident, w, h + band)   # sway's height has the band in it


def focus_existing():
    tree = wm("-t", "get_tree")
    ident = home_id(tree)
    if ident is None:
        return False
    window, _ = placed(tree, ident)
    # home back from the pad: its mark goes, or the pad would list it the next time home is put away
    leave = "".join("unmark %s, " % mark for mark in (window or {}).get("marks", []) if mark.startswith("_spark-shell.min."))
    result = wm("[con_id=%d] %sfocus" % (ident, leave))
    if not result or not all(item.get("success") for item in result):
        raise ValueError("the compositor could not focus home")
    command = fit(tree, ident)
    if command:
        wm(command)   # best effort: home works the same at the size sway gave it
    return True


def ask_section(runtime, section):
    """A section for the open home to go to (a bar block's click), or a file's whole path for it to view: one
    line, written whole, then taken by the dialog on its tick (component/dialog/src/goto.rs); an older request
    is replaced."""
    temp = runtime / ("spark-home.goto.%d" % os.getpid())
    fd = os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(section + "\n")
    os.replace(temp, runtime / "spark-home.goto")


TAKE_WAIT = 3.0   # seconds: home takes a request on its tick, every 120 ms


def taken(runtime, section):
    """The open home took the page asked for, or the verb says it did not and fails (A6's force quit proof: a page
    asked of an open home was dropped, and the verb answered 0). A request left untaken is removed, so a later home
    does not go there unasked."""
    goto = runtime / "spark-home.goto"
    deadline = time.monotonic() + TAKE_WAIT
    while time.monotonic() < deadline:
        if not goto.exists():
            return
        time.sleep(0.05)
    try:
        if goto.read_text() == section + "\n":
            goto.unlink()
    except OSError:
        pass
    raise ValueError("home is open but did not take the page asked for (%s)" % section)


def launch(shell, section, own, quiet=False):
    """Home started: as a window of the dialog's own (spark-shell dialog asked for one), or in the terminal's."""
    if own:
        argv = [shell, "dialog"]
        env = dict(os.environ, SPARK_DIALOG_WINDOW="own")
    else:
        argv = compositor.terminal_argv(compositor.terminal_config("dialog"), "spark-dialog", shell, "dialog")
        env = None
    if section:
        argv.append(section)
    # QUIET: a file handed over by xdg-open, whose terminal hears nothing from the home it starts
    out = subprocess.DEVNULL if quiet else None
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True)


def file_ok(path):
    """A file home is asked to view: a whole path of 4096 bytes at most, no control character (goto.rs reads it so)."""
    return path.startswith("/") and len(os.fsencode(path)) <= 4096 and not re.search(r"[\x00-\x1f\x7f]", path)


def open_home(shell, section=None, file=None):
    section = section or None   # an empty word is no section: Super+Space and the bar's sign ask for none
    if section is not None and not re.fullmatch(r"[a-z]{1,32}", section):
        raise ValueError("a section is one word in lowercase letters")
    if file is not None and not file_ok(file):
        raise ValueError("a file to view is a whole path with no control character, 4096 bytes at most")
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", str(config_dir())))
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = os.open(runtime / "spark-home.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock, "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        asked = section and home_id(wm("-t", "get_tree")) is not None
        if asked:
            ask_section(runtime, section)   # home is open: it goes there, its draft and its way back kept
        if file:
            ask_section(runtime, file)   # open or about to be: either takes it on its tick, a new one within ten seconds
        if focus_existing():
            if asked:
                taken(runtime, section)
            return
        # the dialog's own window first; where it cannot open one (a library it draws with is missing), the terminal's
        for own in (True, False):
            child = launch(shell, section, own, quiet=file is not None)
            # Hold the launch lock until the compositor owns the window. Concurrent
            # invocations then focus it instead of racing a second window into view.
            deadline = time.monotonic() + 10
            ended = None
            while time.monotonic() < deadline:
                if focus_existing():
                    return
                ended = child.poll()
                if ended is not None:
                    break
                time.sleep(0.05)
            if ended is None:
                # its whole group: the shell alone ended would leave the dialog it runs, and a window nobody opened
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=3)
                raise ValueError("home did not map; the incomplete launch was stopped")
            if ended == 0:
                return   # opened and closed again before it was seen
            if not own:
                raise ValueError("home did not open (terminal exit %s)" % ended)


def main(argv):
    command, source, *rest = argv
    if command == "open" and rest[:1] == ["--file"] and len(rest) == 2:
        open_home(source, file=rest[1])
    elif command == "open":
        open_home(source, rest[0] if rest else None)
    elif command in ("render", "keys", "map"):
        file = Path(source)
        rendered, keys = bindings(file.read_text(), read_overrides())
        if command == "render":
            file.write_text(rendered)
        elif command == "map":
            print(json.dumps(dict(keys)))
        else:
            for action, key in keys:
                print(key + " " + action + ".")
    elif command == "help":
        for row in help_said(source, rest[0], [r for r in sys.stdin.read().splitlines() if r]):
            print(row)
    else:
        raise ValueError("expected open, render, keys, map or help")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print("home: " + str(error), file=sys.stderr)
        sys.exit(1)
