"""The clipboard's history (A4): the text copied, newest first, 50 at most, for the person's own dialog.

One file, $STATE_DIR/clipboard, mode 600 in a private folder: a version line, then each entry ended by a NUL byte.
A copy marked sensitive, or offered with a password manager's hint, is never written; nor is one over 64 KB.
The shell names the file (src/clipboard.sh owns STATE_DIR); nothing here is offered to a model.

    clipboard.py keep FILE              the reader wl-paste --watch runs: the copy on stdin, CLIPBOARD_STATE
    clipboard.py rows FILE on|off       the page's rows resource, as JSON
    clipboard.py copy FILE ID           the entry back on the clipboard
    clipboard.py remove FILE ID RECEIPT one entry gone; RECEIPT holds the history as it was, for undo
    clipboard.py clear FILE RECEIPT     every entry gone, the same receipt
    clipboard.py restore FILE RECEIPT   the receipt's entries back; a copy made since stays on top
    clipboard.py forget FILE            the file gone
"""
from contextlib import contextmanager, suppress
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
import compositor  # noqa: E402

FORMAT = b"spark-shell clipboard 1\n"   # the version line: images may come later in another
LIMIT = 50
ENTRY_MAX = 64 * 1024
ROW_CHARS = 200   # an entry's row: its first characters, on one line
PASSWORD_HINT = "x-kde-passwordManagerHint"   # what a password manager offers beside a secret, and the vault's copy too
SENSITIVE = "sensitive"   # CLIPBOARD_STATE of wl-clipboard 2.3 and later for a copy with that hint
STORABLE_STATES = ("data", None)   # None: a wl-paste older than CLIPBOARD_STATE; the hint still guards it


def entry_id(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def added(entries, text):
    """The history with text on top: a copy made again moves up, the oldest past the limit goes."""
    return ([text] + [e for e in entries if e != text])[:LIMIT]


def keepable(data, state, types, now):
    """Whether a copy is kept: plain text of 64 KB at most, not marked sensitive in its state or by its types, and still
    what the clipboard holds (now), so the types read speak for this copy and not a later one."""
    if state not in STORABLE_STATES or PASSWORD_HINT in types:
        return False
    if len(data) > ENTRY_MAX or b"\0" in data or now != data:
        return False
    try:
        return bool(data.decode().strip())
    except UnicodeDecodeError:
        return False


def read(path):
    """The entries, newest first; none when there is no file, or it is not ours (another format, a link)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return []
    with os.fdopen(fd, "rb") as handle:
        data = handle.read()
    if not data.startswith(FORMAT):
        return []
    return [e.decode(errors="replace") for e in data[len(FORMAT):].split(b"\0") if e]


def write(path, entries):
    """The whole file anew, mode 600, by a rename: a reader sees the old or the new, never a half."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".clipboard.")   # mkstemp makes it 600
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(FORMAT + b"".join(e.encode() + b"\0" for e in entries))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        with suppress(OSError):
            os.unlink(temporary)
        raise
    os.chmod(path, 0o600)


@contextmanager
def locked(path):
    """One change at a time, the reader's and the page's: a lock on the folder, so no lock file is left."""
    Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(Path(path).parent, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def store(path, text):
    with locked(path):
        write(path, added(read(path), text))


def keep(path):
    """wl-paste --watch's reader: the copy on stdin, kept unless it is left out."""
    data = sys.stdin.buffer.read(ENTRY_MAX + 1)
    state = os.environ.get("CLIPBOARD_STATE")
    if state not in STORABLE_STATES or len(data) > ENTRY_MAX:   # left out already: the clipboard is not asked
        return
    types = compositor.paste_types()   # first the types, then the text: see keepable
    if keepable(data, state, types, compositor.paste_text()):
        store(path, data.decode())


def remove(path, wanted, receipt):
    """The entry with that id gone; False when there is none."""
    with locked(path):
        entries = read(path)
        kept = [e for e in entries if entry_id(e) != wanted]
        if len(kept) == len(entries):
            return False
        write(receipt, entries)
        write(path, kept)
    return True


def clear(path, receipt):
    with locked(path):
        write(receipt, read(path))
        write(path, [])


def restore(path, receipt):
    """The history as the receipt holds it, under the copies made since; the receipt is spent."""
    before = read(receipt)
    with locked(path):
        since = [e for e in read(path) if e not in before]
        write(path, (since + before)[:LIMIT])
    os.unlink(receipt)


def copy(path, wanted):
    """The entry back on the clipboard; False when it is gone or the clipboard did not take it."""
    text = next((e for e in read(path) if entry_id(e) == wanted), None)
    return text is not None and compositor.copy(text)


def forget(path):
    with suppress(FileNotFoundError):
        os.unlink(path)


def row_line(text):
    return " ".join(text.split())[:ROW_CHARS]


def entry_row(text):
    remove_call = {"name": "clipboard_remove", "arguments": {"id": entry_id(text)}}
    return {"id": "clipboard:entry:" + entry_id(text), "sign": "blank", "text": row_line(text), "columns": [],
            "tool": {"name": "clipboard_copy", "arguments": {"id": entry_id(text)}},
            "more": [dict(remove_call, said="remove")], "delete": remove_call}


def note_row(key, text):
    return {"id": "clipboard:" + key, "sign": "blank", "text": text, "columns": [], "tool": None, "more": [], "muted": True}


def rows(path, on):
    """The page: each entry a row, Enter copies it, Delete removes it; then clear history. Private: never a model's."""
    if not on:
        listed = [note_row("off", "clipboard history is off: settings > home turns it on")]
    elif not (entries := read(path)):
        listed = [note_row("empty", "nothing copied yet")]
    else:
        listed = [entry_row(e) for e in entries] + [
            {"id": "clipboard:clear", "sign": "blank", "text": "clear history", "columns": [], "more": [],
             "tool": {"name": "clipboard_clear", "arguments": {}}}]
    return {"title": "clipboard", "state": "on" if on else "off", "rows": listed, "short": [r["id"] for r in listed],
            "private": True}


def main(argv):
    verb, path, rest = argv[0], argv[1], argv[2:]
    if verb == "keep":
        keep(path)
    elif verb == "rows":
        print(json.dumps(rows(path, rest[0] == "on")))
    elif verb == "copy":
        return 0 if copy(path, rest[0]) else 1
    elif verb == "remove":
        return 0 if remove(path, rest[0], rest[1]) else 1
    elif verb == "clear":
        clear(path, rest[0])
    elif verb == "restore":
        restore(path, rest[0])
    elif verb == "forget":
        forget(path)
    else:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
