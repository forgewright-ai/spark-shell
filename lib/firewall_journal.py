"""Durable public firewall intent in the permission helper's private directory.

The installed helper chooses and validates the fixed directory and its
ancestors before entering this module. No caller filename is accepted.
Native target validation is separate from this file transaction.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import time
import uuid

from firewall_nft import Refused

LIMIT = 1024 * 1024


def no_duplicates(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise ValueError('duplicate journal field')
        found[key] = value
    return found


def invalid_constant(_):
    raise ValueError('non-finite journal value')


class Journal:
    def __init__(self, directory, check, writable=True):
        # A status read opens the journal read-only: it creates no directory,
        # lock or record, and save refuses. Only an authorized change writes.
        self.directory, self.check, self.writable = Path(directory), check, writable
        self.folder, self.lock = None, None
        self.observed = None

    def __enter__(self):
        try:
            self.check()
            parent = os.open(self.directory.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                if self.writable:
                    try:
                        os.mkdir(self.directory.name, 0o700, dir_fd=parent)
                    except FileExistsError:
                        pass
                try:
                    self.folder = os.open(self.directory.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                                          dir_fd=parent)
                except FileNotFoundError:
                    if self.writable:
                        raise
                    return self  # No change has started here, so there is no record to read.
                if self.writable:
                    os.fsync(parent)  # The journal's directory entry must survive before native dispatch.
            finally:
                os.close(parent)
            self.identity = self.directory_identity()
            self.verify()
            try:
                self.lock = os.open('.lock', (os.O_RDWR | os.O_CREAT if self.writable else os.O_RDONLY)
                                    | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, 0o600, dir_fd=self.folder)
            except FileNotFoundError:
                if self.writable:
                    raise
            if self.lock is not None:
                self.file_identity(self.lock)
                while True:
                    self.check()
                    try:
                        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        time.sleep(.025)
                named = os.stat('.lock', dir_fd=self.folder, follow_symlinks=False)
                held = os.fstat(self.lock)
                if (named.st_dev, named.st_ino) != (held.st_dev, held.st_ino):
                    raise Refused('the firewall journal lock changed')
            self.verify()
            self.read()
            return self
        except BaseException:
            self.close()
            raise

    def directory_identity(self):
        info = os.fstat(self.folder)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise Refused('the firewall journal directory needs administrator review')
        return info.st_dev, info.st_ino

    def verify(self):
        self.check()
        named = os.stat(self.directory, follow_symlinks=False)
        if (not stat.S_ISDIR(named.st_mode) or (named.st_dev, named.st_ino) != self.identity
                or self.directory_identity() != self.identity):
            raise Refused('the firewall journal directory changed')

    @staticmethod
    def file_identity(fd):
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1 or info.st_size > LIMIT):
            raise Refused('the firewall journal file needs administrator review')
        return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size

    def contents(self):
        if self.folder is None:
            return None, None
        self.verify()
        try:
            fd = os.open('state.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=self.folder)
        except FileNotFoundError:
            return None, None
        try:
            before = self.file_identity(fd)
            parts, size = [], 0
            while True:
                self.check()
                part = os.read(fd, 65536)
                if not part:
                    break
                parts.append(part)
                size += len(part)
                if size > LIMIT:
                    raise Refused('the firewall journal exceeded its bound')
            data = b''.join(parts)
            named = os.stat('state.json', dir_fd=self.folder, follow_symlinks=False)
            if (self.file_identity(fd) != before or (named.st_dev, named.st_ino) != before[:2]):
                raise Refused('the firewall journal changed during readback')
            return data, (*before, hashlib.sha256(data).hexdigest())
        finally:
            os.close(fd)

    def read(self):
        data, self.observed = self.contents()
        if data is None:
            return None
        try:
            value = json.loads(data, object_pairs_hook=no_duplicates, parse_constant=invalid_constant)
            if not isinstance(value, dict):
                raise ValueError()
            return value
        except (ValueError, UnicodeError, RecursionError):
            raise Refused('the firewall journal is invalid; preserve it for administrator review') from None

    def save(self, value):
        if not self.writable:
            raise Refused('firewall status only reads; the next authorized change records its outcome')
        if not isinstance(value, dict):
            raise Refused('the firewall journal needs a complete public record')
        data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n'
        if len(data) > LIMIT:
            raise Refused('the firewall journal exceeded its bound')
        self.verify()
        temporary = '.intent-' + uuid.uuid4().hex
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=self.folder)
        committing = False
        try:
            self.file_identity(fd)
            remaining = memoryview(data)
            while remaining:
                self.check()
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError('the firewall journal write stopped')
                remaining = remaining[written:]
            os.fsync(fd)
            self.verify()
            if self.contents()[1] != self.observed:
                raise Refused('the firewall journal changed; preserve the newer record')
            named = os.stat(temporary, dir_fd=self.folder, follow_symlinks=False)
            if (named.st_dev, named.st_ino) != self.file_identity(fd)[:2]:
                raise Refused('the pending firewall journal changed; preserve the newer record')
            committing = True
            os.replace(temporary, 'state.json', src_dir_fd=self.folder, dst_dir_fd=self.folder)
            os.fsync(self.folder)
            committed, observed = self.contents()
            if committed != data or observed[:5] != self.file_identity(fd):
                raise Refused('the committed firewall journal changed; preserve the newer record', 'unconfirmed')
            self.observed = observed
        except Refused as error:
            if committing:
                error.status = 'unconfirmed'
            raise
        finally:
            try:
                named, held = os.stat(temporary, dir_fd=self.folder, follow_symlinks=False), os.fstat(fd)
                if (named.st_dev, named.st_ino) == (held.st_dev, held.st_ino):
                    os.unlink(temporary, dir_fd=self.folder)
            except FileNotFoundError:
                pass
            finally:
                os.close(fd)

    def close(self):
        for name in ('lock', 'folder'):
            fd = getattr(self, name)
            if fd is not None:
                os.close(fd)
                setattr(self, name, None)

    def __exit__(self, *_):
        self.close()
