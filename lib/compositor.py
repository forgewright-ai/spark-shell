"""The compositor and the terminal, the one helper that names them (sway, foot)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

NAME = "sway"
TERMINAL = "foot"
COPY_MISSING = "copying needs wl-copy in a Wayland session"


def session():
    return bool(os.environ.get("SWAYSOCK"))


def here():
    return bool(shutil.which("swaymsg"))


def argv(*args):
    """The argv of a command whose reply is raw JSON."""
    return ["swaymsg", "-r", *args]


def call(*args, timeout=5):
    """A command's CompletedProcess, the reply unparsed."""
    return subprocess.run(["swaymsg", *args], text=True, errors="replace", capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout)


def msg(*args, timeout=5):
    """A command, its reply parsed; raises on a refused one."""
    result = subprocess.run(argv(*args), check=True, capture_output=True, text=True, errors="replace", timeout=timeout)
    return json.loads(result.stdout)


def config_loaded(timeout=3):
    """The config the compositor loaded, as it was read: sway's reply holds the main file alone, its includes not in
    it (1.12). None outside a session or when it does not answer."""
    if not session():
        return None
    try:
        return msg("-t", "get_config", timeout=timeout).get("config")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None


def copy_here():
    return bool(shutil.which("wl-copy") and os.environ.get("WAYLAND_DISPLAY"))


def copy(text, timeout=4):
    """text on the clipboard; False when the clipboard did not take it. The holder wl-copy leaves behind is in a
    session of its own, so it outlives whoever asked (a dialog that closes on the copy)."""
    done = subprocess.run(["wl-copy", "--"], input=text, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True,
                          timeout=timeout, start_new_session=True)
    return done.returncode == 0


def paste_types(timeout=4):
    """The types the clipboard offers now; None when they could not be read (an empty clipboard, an error, too slow)."""
    try:
        done = subprocess.run(["wl-paste", "--list-types"], capture_output=True, text=True, errors="replace",
                              stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.split() if done.returncode == 0 else None


def paste_text(timeout=4):
    """The clipboard's text now, as bytes, nothing added; None when it holds no text."""
    try:
        done = subprocess.run(["wl-paste", "--no-newline", "--type", "text"], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def terminal_here():
    return bool(shutil.which("foot"))


def terminal_config(kind="dialog"):
    return Path.home() / ".config/foot" / ("dialog.ini" if kind == "dialog" else "foot.ini")


def terminal_argv(config, app_id, *command):
    """The argv that opens a window of the terminal running command."""
    return ["foot", "--config", str(config), "--app-id", app_id, "-e", *command]
