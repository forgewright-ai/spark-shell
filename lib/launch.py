#!/usr/bin/env python3
"""Dispatch an approved absolute path through the host's native file handler;
--reveal shows it in the file manager instead (the folder opened, the item
selected where the file manager takes org.freedesktop.FileManager1); --url
opens a web or mail address the caller has checked."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
from spark_lang import session_env, tr  # noqa: E402

# How long the opener has to say it failed; one still running then is taken as opened. On sway xdg-open runs the
# app in the foreground and lives as long as it does, so a success waits the whole time. When xdg-mime names a
# default app for the file's type or the link's scheme, a failure shows at once: QUICK. With none xdg-open still
# tries $BROWSER, a list of browsers and mimeopen, which started cold on a slow disk take a second or two to rule
# out: WAIT. macOS's open exits as soon as the app started, so it keeps WAIT.
QUICK = 0.5
WAIT = 3.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("Darwin", "Linux"))
    parser.add_argument("path")
    parser.add_argument("--reveal", action="store_true", help="show the path in the file manager")
    parser.add_argument("--url", action="store_true", help="the argument is a web or mail address")
    args = parser.parse_args()
    nothing = tr("nothing on this machine opens links") if args.url else tr("nothing on this machine opens that kind of file")
    if args.url:
        argv = ["open" if args.platform == "Darwin" else "xdg-open", args.path]
        return 0 if run(argv, nothing, url=True) else 1
    args.path = Path(args.path)
    if not args.path.is_absolute():
        print("opening needs an absolute path", file=sys.stderr)
        return 1
    program = "open" if args.platform == "Darwin" else "xdg-open"
    argv = [program, str(args.path)]
    if args.reveal:
        if args.platform == "Darwin":
            argv = ["open", "-R", str(args.path)]
        elif shown(args.path):
            print(json.dumps({"receipt": tr("revealed %s") % args.path.name}))
            return 0
        else:
            argv = ["xdg-open", str(args.path.parent)]
    if not run(argv, nothing):
        return 1
    print(json.dumps({"receipt": (tr("revealed %s") if args.reveal else tr("opening requested for %s")) % args.path.name}))
    return 0


def run(argv, nothing, url=False):
    """The opener started and given time to fail; False, with NOTHING said, when it is missing or fails in time."""
    session_env()   # the app that opens it speaks the language chosen since the session started
    wait = QUICK if argv[0] == "xdg-open" and has_default(argv[-1], url) else WAIT
    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True, close_fds=True)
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
