"""Commit one reviewed appearance. Run only the installed copy with python3 -IS."""

import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile


def trusted(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError("unsafe machine file")


def publish(folder, name, data):
    # The directory is private to the administrator. Readers see either version.
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
            os.replace(stream.name, folder / name)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def commit(folder, choice, expected, picture):
    trusted(folder, True)
    trusted(folder / "catalog")
    kind, _, key = choice.partition(".")
    if choice == "none":
        key = "none"
    elif kind not in ("theme", "colors") or key == "none":
        raise ValueError("unknown choice")
    row = next(line for line in (folder / "catalog").read_text("ascii").splitlines()
               if line.partition(" ")[0] == key)
    if not re.fullmatch(r"[a-z0-9-]{1,40}(?: [0-9a-f]{6}){11} (?:- -|[a-z]+ [0-9a-f]{64})", row):
        raise ValueError("invalid palette")
    _, colors = row.split(" ", 1)
    colors, _, digest = colors.rsplit(" ", 2)
    if kind == "theme":
        if len(picture) > 524288 or hashlib.sha256(picture).hexdigest() != digest:
            raise ValueError("unrecognized artwork")
    elif picture:
        raise ValueError("unexpected artwork")
    else:
        digest = "-"
    # No names from the caller reach the filesystem. A late or competing
    # authorization must not silently overwrite a more recent choice.
    fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        state = folder / "appearance"
        try:
            trusted(state)
            current = state.read_bytes()
        except FileNotFoundError:
            current = b""
        if hashlib.sha256(current).hexdigest() != expected:
            raise ValueError("appearance changed")
        if picture:
            publish(folder, digest + ".png", picture)
            os.fsync(fd)
        # Single commit point. Previous art remains available to in-flight readers.
        publish(folder, "appearance", f"{choice} {colors} {digest}\n".encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        root = Path("/etc/spark-shell/login")
        for parent in root.parents:
            trusted(parent, True)
        if os.geteuid() != 0 or len(sys.argv) != 3:
            raise ValueError("administrator required")
        commit(root, sys.argv[1], sys.argv[2], sys.stdin.buffer.read(524289))
    except (OSError, StopIteration, ValueError):
        sys.exit(3)   # spark-shell says it, in the person's language: root reads no catalog
