"""The clipboard's history (A4): the text copied, newest first, 50 at most, for the person's own dialog.

One file, $STATE_DIR/clipboard, mode 600 in a private folder: a version line, the file's key line, then each entry
ended by a NUL byte. An entry's id is an HMAC under that key, a new key at each remove and clear, so an id said
anywhere (the audit) names nothing once its entry is gone. A copy marked sensitive, or offered with a password
manager's hint, is never written; nor is one over 64 KB. The shell names the files (src/clipboard.sh owns STATE_DIR);
nothing here is offered to a model.

    clipboard.py keep FILE CONFIG       the reader wl-paste --watch runs: the copy on stdin, CLIPBOARD_STATE; nothing
                                        kept unless CONFIG says CLIPBOARD_HISTORY=yes
    clipboard.py rows FILE on|off       the page's rows resource, as JSON
    clipboard.py copy FILE ID           the entry back on the clipboard
    clipboard.py remove FILE ID RECEIPT one entry gone; RECEIPT holds what it took, for undo
    clipboard.py clear FILE RECEIPT     every entry gone, the same receipt
    clipboard.py restore FILE RECEIPT   what the receipt took, back; a copy made since stays on top
    clipboard.py forget FILE            the file gone, and any temporary a stopped write left beside it
"""
from contextlib import contextmanager, suppress
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
import compositor  # noqa: E402

FORMAT = b"spark-shell clipboard 1\n"   # the version line: images may come later in another
KEY_BYTES = 32
LIMIT = 50
ENTRY_MAX = 64 * 1024
ROW_CHARS = 200   # an entry's row: its first characters, on one line
PASSWORD_HINT = "x-kde-passwordManagerHint"   # what a password manager offers beside a secret, and the vault's copy too
SENSITIVE = "sensitive"   # CLIPBOARD_STATE of wl-clipboard 2.3 and later for a copy with that hint
STORABLE_STATES = ("data", None)   # None: a wl-paste older than CLIPBOARD_STATE; the hint still guards it


def entry_id(text, key):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()[:16]


def new_key():
    return os.urandom(KEY_BYTES)


def added(entries, text):
    """The history with text on top: a copy made again moves up, the oldest past the limit goes."""
    return ([text] + [e for e in entries if e != text])[:LIMIT]


def keepable(data, state, type_reads, now):
    """Whether a copy is kept: plain text of 64 KB at most, not marked sensitive in its state, and still what the
    clipboard holds (now); the types read before and after that text (type_reads) each read, and neither with the
    hint. A read that failed (None) keeps nothing."""
    if state not in STORABLE_STATES or any(types is None or PASSWORD_HINT in types for types in type_reads):
        return False
    if len(data) > ENTRY_MAX or b"\0" in data or now != data:
        return False
    try:
        return bool(data.decode().strip())
    except UnicodeDecodeError:
        return False


def read_bytes(path):
    """A file of ours whole; None when there is none, or a link stands in its place."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as handle:
        return handle.read()


def load(path):
    """The file's key and its entries, newest first; a new key and none when there is no file, or it is not ours
    (another format, a link)."""
    data = read_bytes(path) or b""
    head, _, rest = data[len(FORMAT):].partition(b"\n")
    if not data.startswith(FORMAT) or len(head) != 2 * KEY_BYTES:
        return new_key(), []
    try:
        key = bytes.fromhex(head.decode())
    except ValueError:
        return new_key(), []
    return key, [e.decode(errors="replace") for e in rest.split(b"\0") if e]


def read(path):
    return load(path)[1]


def write(path, entries, key):
    write_bytes(path, FORMAT + key.hex().encode() + b"\n" + b"".join(e.encode() + b"\0" for e in entries))


def write_bytes(path, data):
    """The whole file anew, mode 600, by a rename: a reader sees the old or the new, never a half."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".clipboard.")   # mkstemp makes it 600
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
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
        key, entries = load(path)
        write(path, added(entries, text), key)


def turned_on(config):
    """Whether the config file says CLIPBOARD_HISTORY=yes, its last line on it as the shell reads it; no file: off."""
    value = ""
    with suppress(OSError):
        for line in Path(config).read_text(errors="replace").splitlines():
            if line.startswith("CLIPBOARD_HISTORY="):
                value = line.split("=", 1)[1].strip()
    return value.strip('"') == "yes"


def keep(path, config):
    """wl-paste --watch's reader: the copy on stdin, kept unless it is left out, and only while the history is on."""
    data = sys.stdin.buffer.read(ENTRY_MAX + 1)
    state = os.environ.get("CLIPBOARD_STATE")
    if not turned_on(config) or state not in STORABLE_STATES or len(data) > ENTRY_MAX:   # the clipboard is not asked
        return
    before = compositor.paste_types()   # the types on both sides of the text: see keepable
    now = compositor.paste_text()
    after = compositor.paste_types()
    if keepable(data, state, [before, after], now):
        store(path, data.decode())


def write_receipt(receipt, before, taken):
    write_bytes(receipt, json.dumps({"before": before, "taken": taken}).encode())


def remove(path, wanted, receipt):
    """The entry with that id gone, under a new key; False when there is none."""
    with locked(path):
        key, entries = load(path)
        kept = [e for e in entries if entry_id(e, key) != wanted]
        if len(kept) == len(entries):
            return False
        write_receipt(receipt, entries, [e for e in entries if e not in kept])
        write(path, kept, new_key())
    return True


def clear(path, receipt):
    with locked(path):
        entries = read(path)
        write_receipt(receipt, entries, entries)
        write(path, [], new_key())


def restore(path, receipt):
    """What the receipt's step took, back in its place, under the copies made since; what a later step took stays
    gone. The receipt is spent."""
    held = json.loads(read_bytes(receipt) or b"{}")
    before, taken = held.get("before", []), held.get("taken", [])
    with locked(path):
        key, entries = load(path)
        since = [e for e in entries if e not in before]
        back = [e for e in before if e in taken or e in entries]
        write(path, (since + back)[:LIMIT], key)
    os.unlink(receipt)


def copy(path, wanted):
    """The entry back on the clipboard; False when it is gone or the clipboard did not take it."""
    key, entries = load(path)
    text = next((e for e in entries if entry_id(e, key) == wanted), None)
    return text is not None and compositor.copy(text)


def forget(path):
    """The file gone, and any temporary of a write stopped half way, which holds the history too."""
    for leftover in [Path(path)] + list(Path(path).parent.glob(".clipboard.*")):
        with suppress(FileNotFoundError):
            os.unlink(leftover)


def row_line(text):
    return " ".join(text.split())[:ROW_CHARS]


def entry_row(text, key):
    remove_call = {"name": "clipboard_remove", "arguments": {"id": entry_id(text, key)}}
    return {"id": "clipboard:entry:" + entry_id(text, key), "sign": "blank", "text": row_line(text), "columns": [],
            "tool": {"name": "clipboard_copy", "arguments": {"id": entry_id(text, key)}},
            "more": [dict(remove_call, said="remove")], "delete": remove_call, "object": True}


def note_row(key, text):
    return {"id": "clipboard:" + key, "sign": "blank", "text": text, "columns": [], "tool": None, "more": [], "muted": True}


def rows(path, on):
    """The page: each entry a row, Enter copies it, Delete removes it; then clear history. Private: never a model's."""
    if not on:
        listed = [note_row("off", "clipboard history is off: settings > home window turns it on")]
    elif not (keyed := load(path))[1]:
        listed = [note_row("empty", "nothing copied yet")]
    else:
        listed = [entry_row(e, keyed[0]) for e in keyed[1]] + [
            {"id": "clipboard:clear", "sign": "blank", "text": "clear history", "columns": [], "more": [],
             "tool": {"name": "clipboard_clear", "arguments": {}}}]
    return {"title": "clipboard", "state": "on" if on else "off", "rows": listed, "short": [r["id"] for r in listed],
            "private": True}


def main(argv):
    verb, path, rest = argv[0], argv[1], argv[2:]
    if verb == "keep":
        keep(path, rest[0])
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
