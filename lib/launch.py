#!/usr/bin/env python3
"""Dispatch an approved absolute path through the host's native file handler;
--reveal shows it in the file manager instead (the folder opened, the item
selected where the file manager takes org.freedesktop.FileManager1); --url
opens a web or mail address the caller has checked.

What a file is decides first, for every caller (files, notes, search, the model's files tool): a program file or a
package file is never handed to the opener, nor a file to an app that would run it (its Exec line read); a script or
text with no app of its own, or whose app runs it, is shown in home's own view; the opener is started only for a type
whose set app is still on this computer and only shows the file; its fallback, a browser, never is.
Exit 0 with {"receipt"} opened, 0 with {"view": PATH} for home's view, 2 refused for what it is, 1 nothing opened it;
the line said on stderr."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
import compositor  # noqa: E402
from spark_lang import session_env, tr  # noqa: E402

# How long the opener has to say it failed; one still running then is taken as opened. On sway xdg-open runs the
# app in the foreground and lives as long as it does, so a success waits the whole time. When xdg-mime names a
# default app for the file's type or the link's scheme, a failure shows at once: QUICK. With none xdg-open still
# tries $BROWSER, a list of browsers and mimeopen, which started cold on a slow disk take a second or two to rule
# out: WAIT. macOS's open exits as soon as the app started, so it keeps WAIT.
QUICK = 0.5
WAIT = 3.0

# What a file is, read on Enter alone: never for a list or the row lit
HEAD = 1 << 20              # the bytes read: a script holding a zero byte in them is a program with a payload
TEXT = 128 << 10            # the view's own test (src/preview.sh, files_page_text): no zero byte in these
PROGRAM_ENDINGS = (".run", ".appimage", ".jar", ".desktop", ".exe", ".msi", ".bat", ".lnk", ".com", ".scr", ".cmd", ".pif",
                   ".vbs", ".hta", ".ps1")
MAC_PROGRAM_ENDINGS = (".command", ".terminal", ".tool", ".fileloc", ".inetloc", ".scptd")
MAC_PROGRAM_FOLDERS = (".app", ".workflow", ".action", ".prefpane")   # a bundle: open starts it; browsing inside stays
PACKAGE_ENDINGS = (".deb", ".rpm", ".xbps")
MAC_PACKAGE_ENDINGS = (".pkg", ".mpkg")   # a file or a folder
# an app that runs the file it is given (runs_file): the file goes no further
INTERPRETER = re.compile(r"(sh|bash|dash|zsh|ksh|mksh|fish|python|perl|ruby|node|nodejs|php|lua|luajit|pwsh)[0-9.]*")
CODE_OPTIONS = {"sh": ("-c",), "bash": ("-c",), "dash": ("-c",), "zsh": ("-c",), "ksh": ("-c",), "mksh": ("-c",), "fish": ("-c", "--command"),
                "python": ("-c", "-m"), "perl": ("-e", "-E"), "ruby": ("-e", "-E"),
                "node": ("-e", "-p", "--eval", "--print"), "nodejs": ("-e", "-p", "--eval", "--print"), "php": ("-r",),
                "lua": ("-e",), "luajit": ("-e",), "pwsh": ("-Command", "-EncodedCommand")}   # the program is on the line
MONO = re.compile(r"mono[0-9]*(-sgen)?")   # wine is any word naming it: wine64, wine-stable, a flatpak's org.winehq.Wine
JAVA = re.compile(r"java[0-9.]*")
FIELDS = ("%f", "%F", "%u", "%U")
PROGRAM_TYPES = {"application/x-executable", "application/x-pie-executable", "application/x-sharedlib",
                 "application/x-elf", "application/x-mach-binary", "application/vnd.appimage",
                 "application/x-iso9660-appimage", "application/x-java-archive", "application/java-archive",
                 "application/x-desktop", "application/x-ms-dos-executable", "application/x-msdownload",
                 "application/x-msdos-program", "application/x-dosexec", "application/vnd.microsoft.portable-executable",
                 "application/x-msi", "application/x-ms-installer", "application/x-bat", "application/x-ms-shortcut"}
PACKAGE_TYPES = {"application/vnd.debian.binary-package", "application/x-deb", "application/x-debian-package",
                 "application/x-rpm", "application/x-redhat-package-manager"}
MACH_O = (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe")
TEXT_KINDS = ("markdown", "json", "code", "text")   # src/preview.sh's FILES_KINDS that the view shows as text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("Darwin", "Linux"))
    parser.add_argument("path")
    parser.add_argument("--reveal", action="store_true", help="show the path in the file manager")
    parser.add_argument("--url", action="store_true", help="the argument is a web or mail address")
    parser.add_argument("--kind", default="", help="the view's kind of the file (src/preview.sh, files_kind)")
    parser.add_argument("--aside", default="", help="a file made once the opener is about to start: the dialog steps aside then")
    parser.add_argument("--what", action="store_true", help="say what Enter would do with the file, and do nothing (src/install.sh)")
    args = parser.parse_args()
    if args.what:
        print(decide(args.platform, Path(args.path), args.kind))
        return 0
    nothing = tr("nothing on this machine opens links") if args.url else tr("nothing on this computer opens that kind of file")
    if args.url:
        argv = ["open" if args.platform == "Darwin" else "xdg-open", args.path]
        return 0 if run(argv, nothing, url=True) else 1
    args.path = Path(args.path)
    if not args.path.is_absolute():
        print("opening needs an absolute path", file=sys.stderr)
        return 1
    program = "open" if args.platform == "Darwin" else "xdg-open"
    argv = [program, str(args.path)]
    bundle = args.platform == "Darwin" and args.path.is_dir() and args.path.name.lower().endswith(MAC_PROGRAM_FOLDERS + MAC_PACKAGE_ENDINGS)
    if not args.reveal and (bundle or not args.path.is_dir()):   # a folder is a folder, a Mac's bundle aside; reveal is not an open
        what = ("package" if args.path.name.lower().endswith(MAC_PACKAGE_ENDINGS) else "program") if bundle else decide(args.platform, args.path, args.kind)
        if what in ("program", "package"):
            print(tr("home does not run program files") if what == "program" else tr("home does not install package files"), file=sys.stderr)
            return 2
        if what == "view":
            print(json.dumps({"view": str(args.path)}))
            return 0
        if what == "none":
            print(nothing, file=sys.stderr)
            return 1
        if args.platform == "Linux" and not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            print(tr("files: opening a file needs the desktop"), file=sys.stderr)
            return 1
        if what == "edit":
            if args.platform == "Darwin":
                argv = ["open", "-t", str(args.path)]
            else:
                # Generic xdg-mime often calls a blank .md inode/x-empty. Its author may still
                # have chosen an editor specifically for Markdown.
                for mime in ("text/markdown", "text/plain"):
                    app = set_app(mime)
                    if app and not runs_file(app[0]):
                        break
                else:
                    print(tr("no text editor on this computer"), file=sys.stderr)
                    return 1
                # Keep xdg-open in charge of the association. Scope the type to this blank note.
                os.environ["SPARK_EMPTY_MARKDOWN"] = str(args.path)
                os.environ["SPARK_EMPTY_MARKDOWN_TYPE"] = mime
                os.environ["PATH"] = str(Path(__file__).resolve().parent / "markdown") + os.pathsep + os.environ["PATH"]
                what = "terminal" if app[1] else "open"
        if what == "terminal":
            argv = [compositor.TERMINAL, "-e", *argv]
            nothing = tr("could not open %s") % args.path.name
    if args.reveal:
        if args.platform == "Darwin":
            argv = ["open", "-R", str(args.path)]
        elif shown(args.path):
            print(json.dumps({"receipt": tr("revealed %s") % args.path.name}))
            return 0
        else:
            argv = ["xdg-open", str(args.path.parent)]
    if args.aside:
        try:
            with open(args.aside, "x"):
                pass
        except OSError:
            pass
    if not run(argv, nothing):
        return 1
    print(json.dumps({"receipt": (tr("revealed %s") if args.reveal else tr("opening requested for %s")) % args.path.name}))
    return 0


def decide(platform, path, kind):
    """What Enter does with the file at PATH: "program" or "package" (refused), "view" (home's own view), "open" (the
    opener, its app is here), "terminal" (the opener needs a terminal),
    "edit" (empty Markdown needs the text app) or "none" (nothing here opens it). KIND is the view's kind by the name or `file`."""
    name = path.name.lower()
    head = first_bytes(path)   # None: unreadable, decided by its ending
    data = head or b""
    endings = PROGRAM_ENDINGS + (MAC_PROGRAM_ENDINGS if platform == "Darwin" else ())
    script_name = name.endswith(".sh")
    if name.endswith(endings):
        return "program"
    if name.endswith(PACKAGE_ENDINGS + (MAC_PACKAGE_ENDINGS if platform == "Darwin" else ())):
        return "package"
    if (data.startswith(b"\x7fELF") or (data.startswith(b"MZ") and b"\0" in data[:1024]) or data[:4] in MACH_O
            or (platform == "Darwin" and data.startswith(b"\xca\xfe\xba\xbe"))):
        return "program"
    if (data.startswith(b"!<arch>\ndebian-binary")) or data.startswith(b"\xed\xab\xee\xdb"):
        return "package"
    if (data.startswith(b"#!") or script_name) and b"\0" in data:   # a script with a payload
        return "program"
    mime = filetype(path) if platform == "Linux" else ""
    if mime in PROGRAM_TYPES:
        return "program"
    if mime in PACKAGE_TYPES:
        return "package"
    scriptish = data.startswith(b"#!") or script_name
    text = head is not None and b"\0" not in data[:TEXT] and (kind in TEXT_KINDS or not data or scriptish or texty(path, kind))
    blank_note = head == b"" and name.endswith(".md")
    if platform == "Darwin":
        if blank_note:
            return "edit"
        if text and (scriptish or (os.access(path, os.X_OK) and "." not in name)):
            return "view"   # open could run it in a terminal, and its app cannot be read here
        return "open"
    if not has_xdg_mime():
        return "view" if text and scriptish else "open"   # nothing to ask: a script to home's view, the rest as before
    app = set_app(mime)
    # Keep the detected type when it already has a usable app.
    if blank_note and (app is None or runs_file(app[0])):
        return "edit"
    if app is None:
        return "view" if text else "none"
    words, terminal = app
    if runs_file(words):
        return "view" if text else "program"   # its app would run it: text is read here, the rest refused
    return "terminal" if terminal else "open"   # an app that shows it, a script's editor too


def first_bytes(path):
    """The file's first HEAD bytes, or None when it cannot be read."""
    try:
        with open(path, "rb") as handle:
            return handle.read(HEAD)
    except OSError:
        return None


def texty(path, kind):
    """The view's other test for text, where the name says no kind: file(1) names a text/ type."""
    if kind:
        return False
    return ask(["file", "-b", "--mime-type", "--", str(path)]).startswith("text/")


def has_xdg_mime():
    return any(os.access(os.path.join(d, "xdg-mime"), os.X_OK) for d in os.environ.get("PATH", "").split(os.pathsep) if d)


def filetype(path):
    """The type xdg-mime gives the file, "" when it cannot say."""
    return ask(["xdg-mime", "query", "filetype", str(path)]).split(";")[0].strip().lower()


def set_app(mime):
    """The Exec words and terminal flag of the app set for MIME when it is still here (its .desktop file found and its program too), else
    None. xdg-open run for a set app whose file is gone falls back to a browser."""
    entry = ask(["xdg-mime", "query", "default", mime]).split(";")[0].strip() if mime else ""
    if not entry.endswith(".desktop") or "/" in entry or entry.startswith("."):
        return None
    home = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    dirs = [home] + [d for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
    names = [entry] + [entry.replace("-", "/", n) for n in range(1, entry.count("-") + 1)]   # a desktop id's dash can be a folder
    for d in dirs:
        for n in names:
            f = os.path.join(d, "applications", n)
            if os.path.isfile(f):
                return entry_runs(f)
    return None


def runs_file(words):
    """True when the app whose Exec WORDS these are runs the file it is given: wine or mono anywhere, java -jar with the
    file, or an interpreter anywhere in the line (foot python3 %f, xterm -e sh %f) that reaches the file's place, or the
    line's end, before its own code option or a word naming a program by its path ("python3 /usr/bin/app %f",
    "sh -c '...' x %f" and "python3 -m app %f" only show the file). In doubt: it runs, which sends text to the view."""
    names = [os.path.basename(w) for w in words]
    if any("wine" in n.lower() or MONO.fullmatch(n) for n in names):
        return True
    for i, n in enumerate(names):
        if JAVA.fullmatch(n) and "-jar" in words[i + 1:]:
            after = words[words.index("-jar", i + 1) + 1:]
            if not after or after[0] in FIELDS:
                return True
    for i, n in enumerate(names):
        found_one = INTERPRETER.fullmatch(n)
        if found_one and interpreter_runs(found_one.group(1), words[i + 1:]):
            return True
    return False


def interpreter_runs(interpreter, rest):
    """True when the words after INTERPRETER give it the file: its own code option or a path first, it runs that,
    unless that code itself names the file (sh -c %f, sh -c "bash %f")."""
    for i, w in enumerate(rest):
        if w in FIELDS:
            return True
        if w in CODE_OPTIONS[interpreter]:
            code = rest[i + 1] if i + 1 < len(rest) else ""
            return any(f in code for f in FIELDS)
        if "/" in w and not w.startswith("-"):
            return False
    return True


def entry_runs(path):
    """The Exec words and terminal flag of the desktop entry at PATH when it is not hidden and the program its Exec (and TryExec) names
    is found, else None."""
    fields, group = {}, ""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle.read(65536).splitlines():
                line = line.strip()
                if line.startswith("["):
                    group = line
                elif group == "[Desktop Entry]" and "=" in line:
                    k, v = line.split("=", 1)
                    fields.setdefault(k.strip(), v.strip())
    except OSError:
        return None
    if fields.get("Hidden", "").lower() == "true":
        return None
    try:
        words = shlex.split(fields.get("Exec", ""))
    except ValueError:
        return None
    while words and (os.path.basename(words[0]) == "env" or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0])):
        words = words[1:]   # env and its settings; an option of env's is read as the program, not found: nothing opens
    ok = bool(words) and found(words[0]) and (not fields.get("TryExec") or found(fields["TryExec"]))
    return (words, fields.get("Terminal", "").lower() == "true") if ok else None


def found(program):
    if os.path.isabs(program):
        return os.path.isfile(program) and os.access(program, os.X_OK)
    return shutil.which(program) is not None


def terminal_reader(terminal, path):
    """The opener can exit zero even when the program failed. Look below this terminal alone for the
    file (or its URI) in a program's arguments, not just in the opener or its type query."""
    try:
        rows = subprocess.check_output(["ps", "-eo", "pid=,ppid=,comm="], timeout=1).splitlines()
    except (OSError, subprocess.SubprocessError):
        return set()
    children = {}
    for row in rows:
        fields = row.split(None, 2)
        if len(fields) == 3:
            pid, parent, name = fields
            children.setdefault(parent, []).append((pid, os.path.basename(name)))
    targets = {os.fsencode(path), Path(path).as_uri().encode()}
    readers = set()
    for opener, name in children.get(str(terminal.pid).encode(), []):
        # xdg-open runs the program in the foreground or replaces itself with it.
        for pid, program in [(opener, name), *children.get(opener, [])]:
            if program in (b"xdg-open", b"xdg-mime"):
                continue
            try:
                args = Path("/proc", pid.decode(), "cmdline").read_bytes().split(b"\0")
            except OSError:
                continue
            if targets.intersection(args[1:]):
                readers.add(pid)
    return readers


def terminal_started(child, path):
    """Allow a slow terminal to start, then give the same program QUICK to fail."""
    end = time.monotonic() + WAIT
    while child.poll() is None and time.monotonic() < end:
        readers = terminal_reader(child, path)
        try:
            child.wait(timeout=QUICK if readers else 0.1)
        except subprocess.TimeoutExpired:
            if readers and readers.intersection(terminal_reader(child, path)):
                return True
    return False


def run(argv, nothing, url=False):
    """The opener started and given time to fail; False, with NOTHING said, when it is missing or fails in time."""
    session_env()   # the app that opens it speaks the language chosen since the session started
    wait = QUICK if argv[0] == "xdg-open" and has_default(argv[-1], url) else WAIT
    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True, close_fds=True)
        if argv[0] == compositor.TERMINAL:
            code = 0 if terminal_started(child, argv[-1]) else 1
        else:
            try:
                code = child.wait(timeout=wait)
            except subprocess.TimeoutExpired:
                code = None  # some native handlers remain alive with the opened app
    except OSError:   # no xdg-open here
        code = 127
    if code not in (None, 0):
        print(nothing, file=sys.stderr)
        return False
    return True


def has_default(target, url):
    """True when xdg-mime names a default app for TARGET's file type, or for a link its scheme's; False when it
    names none, is missing or cannot say."""
    if url:
        scheme = target.split(":", 1)[0].lower()
        if not re.fullmatch(r"[a-z][a-z0-9+.-]*", scheme):
            return False
        kind = "x-scheme-handler/" + scheme
    else:
        kind = ask(["xdg-mime", "query", "filetype", target]).split(";")[0].strip()
    return bool(kind) and bool(ask(["xdg-mime", "query", "default", kind]))


def ask(argv):
    """ARGV's first line of output, or "" when it fails, is missing or takes over two seconds."""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return ""
    lines = done.stdout.strip().splitlines() if done.returncode == 0 else []
    return lines[0].strip() if lines else ""


def shown(path):
    """The file manager asked to show the item, over the session bus; False when none answers."""
    url = "file://" + str(path).replace("%", "%25").replace(" ", "%20").replace("\"", "%22").replace(",", "%2C")
    try:
        done = subprocess.run(["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                               "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                               "array:string:" + url, "string:"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=3)
        return done.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


if __name__ == "__main__":
    sys.exit(main())
