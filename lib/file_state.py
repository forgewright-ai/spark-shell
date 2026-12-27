#!/usr/bin/env python3
"""A file tree's version, without reading or exposing its contents.

Inode identity and nanosecond change times detect writes, replacements and
metadata edits, including edits within a copied directory. Symlinks are
observed without following them. This is a conflict check, not isolation
from an adversarial process running as the same user.
"""
import hashlib
import os
from pathlib import Path
import stat
import sys


def version(path, replaced=None):
    digest = hashlib.sha256()
    def identity(value):
        return (value.st_dev, value.st_ino, value.st_mode, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
    def visit(current, relative):
        before = current.lstat()
        digest.update(repr((relative, identity(before))).encode('utf-8', 'surrogateescape'))
        if stat.S_ISDIR(before.st_mode):
            for name in sorted(os.listdir(current)):
                visit(current / name, relative + '/' + name)
        if identity(current.lstat()) != identity(before):
            raise OSError('file changed during observation')
    visit(Path(path), '')
    if replaced is not None:
        visit(Path(replaced), 'replaced')
    return digest.hexdigest()


if __name__ == '__main__':
    try:
        print(version(*sys.argv[1:]))
    except (OSError, ValueError, IndexError, RecursionError):
        sys.exit(1)
