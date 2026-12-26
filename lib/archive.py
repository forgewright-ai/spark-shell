#!/usr/bin/env python3
"""What an archive holds, an archive extracted beside it, files compressed to a zip.

    archive.py list ARCHIVE                  -> JSON: its files, folders and unpacked bytes, each file's name,
                                                folder, size and time
    archive.py extract ARCHIVE FOLDER        -> JSON {"made": PATH}: unpacked into FOLDER under a name of its own
    archive.py compress FOLDER NAME PATH...  -> JSON {"made": PATH}: the PATHs in a zip in FOLDER, named NAME

The archive is untrusted. A member with an absolute path or a '..' in it refuses the whole archive, and so do a link
that leaves the folder, a password, and a size far past the archive's own (a zip bomb). Nothing is overwritten: the
work is done in a hidden folder beside, and the result takes the first free name, NAME 2 when NAME is taken. Zip and
tar (gz, bz2, xz, zst) are read here; 7z, rar and a zip Python cannot unpack through bsdtar (libarchive), when it is
installed, as a tar stream read here with the same checks. bsdtar is given a file only when it begins as one of those
three: it reads any format it knows, an mtree manifest among them, whose members are files of this computer named by
path. A refusal is one line on stderr, exit 1.
"""
import errno
import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

BOMB_RATIO = 100            # unpacked past this many times the archive's size ...
BOMB_FLOOR = 1 << 30        # ... and past 1 GiB is a zip bomb
MEMBERS_MAX = 200_000       # members at most
LIST_MAX = 4000             # files the list gives at most, as a folder's page reads
ROOM = 64 << 20             # free space kept on the disk past what the files take
MARK = '.spark-part.'       # a leftover of ours: .spark-part.NAME.xxxxxxxx beside the archive or the zip
SWEPT_AFTER = 86400         # a leftover older than a day is no running job's
RANDOM = '[a-z0-9_]{8}'     # the part tempfile makes
CHUNK = 1 << 20
LINK_MAX = 4096
# the name an archive's folder takes: its own without these
SUFFIXES = ('.tar.gz', '.tar.bz2', '.tar.xz', '.tar.zst', '.tgz', '.tbz', '.tbz2', '.txz', '.tzst',
            '.zip', '.tar', '.7z', '.rar', '.gz', '.bz2', '.xz', '.zst')
# already compressed: stored in a zip as they are
STORED = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.heic', '.avif', '.mp3', '.m4a', '.aac', '.ogg', '.opus', '.flac',
          '.mp4', '.m4v', '.mkv', '.webm', '.mov', '.zip', '.gz', '.tgz', '.bz2', '.xz', '.zst', '.7z', '.rar', '.docx',
          '.xlsx', '.pptx', '.odt', '.ods', '.odp', '.pdf'}
CONTROL = re.compile('[\x00-\x1f\x7f]')


class Refused(Exception):
    """A refusal: its words, a printf format the person's language translates, then the values it names."""

    def line(self):
        return '\t'.join(str(a).replace('\t', ' ').replace('\n', ' ') for a in self.args)


def human(n):
    for unit, size in (('GB', 1 << 30), ('MB', 1 << 20), ('KB', 1 << 10)):
        if n >= size:
            return '%.1f %s' % (n / size, unit) if unit != 'KB' else '%d KB' % (n // size)
    return '%d B' % n


def bsdtar():
    """The libarchive tar here: bsdtar, or macOS's tar, which is one."""
    found = shutil.which('bsdtar')
    if found:
        return found
    tar = shutil.which('tar')
    if tar:
        try:
            out = subprocess.run([tar, '--version'], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        if 'bsdtar' in out:
            return tar
    return None


def zstd_here():
    try:
        import compression.zstd  # noqa: F401
        return True
    except ImportError:
        return False


def parts_of(name):
    """A member's path as its parts, or None for the archive's root itself; an absolute path or a '..' refuses it."""
    n = name.replace('\\', '/')
    if n.startswith('/') or re.match('^[A-Za-z]:', n):
        raise Refused('it holds %s, an absolute path', CONTROL.sub('?', name))
    parts = [p for p in n.split('/') if p not in ('', '.')]
    if '..' in parts:
        raise Refused('it holds %s, a path that leaves its folder', CONTROL.sub('?', name))
    if any(CONTROL.search(p) for p in parts):
        raise Refused('it holds a name with a control character in it')
    return parts or None


class Member:
    __slots__ = ('parts', 'kind', 'size', 'mtime', 'mode', 'link', 'read')

    def __init__(self, parts, kind, size=0, mtime=0, mode=0, link='', read=None):
        self.parts, self.kind, self.size, self.mtime, self.mode, self.link, self.read = parts, kind, size, mtime, mode, link, read


def stripped(name):
    low = name.lower()
    for s in SUFFIXES:
        if low.endswith(s) and len(name) > len(s):
            return name[:-len(s)]
    return name


def zip_members(path):
    zf = zipfile.ZipFile(path)
    infos = zf.infolist()
    if len(infos) > MEMBERS_MAX:
        raise Refused('it holds more than %s files', MEMBERS_MAX)
    if any(i.flag_bits & 0x1 for i in infos):
        raise Refused('it has a password: password archives are not opened here')
    out = []
    for i in infos:
        parts = parts_of(i.filename)
        if parts is None:
            continue
        mode = i.external_attr >> 16
        try:
            mtime = time.mktime(i.date_time + (0, 0, -1))
        except (OverflowError, ValueError):
            mtime = 0
        if stat.S_ISLNK(mode):
            if i.file_size > LINK_MAX:
                raise Refused('it holds a link longer than %s bytes', LINK_MAX)
            out.append(Member(parts, 'link', 0, mtime, 0, zf.read(i).decode('utf-8', 'surrogateescape')))
        elif i.is_dir():
            out.append(Member(parts, 'dir', 0, mtime, mode & 0o7777))
        else:
            out.append(Member(parts, 'file', i.file_size, mtime, mode & 0o7777, read=lambda i=i: zf.open(i)))
    return zf, out


def tar_member(t, m):
    parts = parts_of(m.name)
    if parts is None:
        return None
    if m.isreg():
        return Member(parts, 'file', m.size, m.mtime, m.mode & 0o7777, read=lambda: t.extractfile(m))
    if m.isdir():
        return Member(parts, 'dir', 0, m.mtime, m.mode & 0o7777)
    if m.issym():
        return Member(parts, 'link', 0, m.mtime, 0, m.linkname)
    if m.islnk():
        target = parts_of(m.linkname)
        if target is None:
            raise Refused('it holds a hard link to its own folder')
        return Member(parts, 'hard', 0, m.mtime, 0, '/'.join(target))
    return None   # a device, a pipe: not made


def single_member(path, opener):
    """A file compressed alone (notes.txt.gz): one member, the archive's name without its suffix."""
    name = stripped(os.path.basename(path))
    if name == os.path.basename(path):
        name = name + '.out'
    st = os.stat(path)
    return Member([name], 'file', -1, st.st_mtime, 0o644, read=lambda: opener(path, 'rb'))


def magic(path):
    with open(path, 'rb') as f:
        return f.read(8)


ZSTD = b'\x28\xb5\x2f\xfd'
# what bsdtar may be given, by the bytes a file begins with: 7z, rar, a zip. Nothing else: see the top of this file
BSDTAR_READS = (b'7z\xbc\xaf\x27\x1c', b'Rar!\x1a\x07', b'PK\x03\x04')


def unzstd():
    """A program that unpacks zstd to its output and reads no format inside: zstd, or libarchive's bsdcat."""
    for name, args in (('zstd', ['-dc', '--']), ('bsdcat', ['--'])):
        found = shutil.which(name)
        if found:
            return [found, *args]
    return None


def open_archive(path):
    """-> (closer, members, streamed): the members in order; streamed when their data must be read in that order."""
    if zipfile.is_zipfile(path):
        try:
            zf, members = zip_members(path)
            return zf, members, False
        except NotImplementedError:
            pass   # a compression Python lacks (deflate64): bsdtar below, if it is here
    else:
        head = magic(path)
        compressed = None
        if head[:2] == b'\x1f\x8b':
            import gzip
            compressed = gzip.open
        elif head[:3] == b'BZh':
            import bz2
            compressed = bz2.open
        elif head[:6] == b'\xfd7zXZ\x00':
            import lzma
            compressed = lzma.open
        elif head[:4] == ZSTD and zstd_here():
            from compression import zstd
            compressed = zstd.open
        is_tar = False
        if head[:4] != ZSTD or zstd_here():
            try:
                is_tar = tarfile.is_tarfile(path)
            except (OSError, tarfile.TarError, EOFError):
                is_tar = False
        if is_tar:
            t = tarfile.open(path, 'r:*')
            members = []
            for m in t:
                if len(members) >= MEMBERS_MAX:
                    raise Refused('it holds more than %s files', MEMBERS_MAX)
                one = tar_member(t, m)
                if one:
                    members.append(one)
            if members or not compressed:
                return t, members, False
            t.close()   # a stream of zeros reads as an empty tar: it is one file compressed alone
        if compressed:
            return None, [single_member(path, compressed)], False
    head = magic(path)
    if head[:4] == ZSTD:   # no zstd in this Python: unpacked by a program, and the tar inside read here
        tool = unzstd()
        if not tool:
            raise Refused('it is not an archive this computer reads')
        return tar_stream([*tool, path])
    if not head.startswith(BSDTAR_READS):
        raise Refused('it is not an archive this computer reads')
    tar = bsdtar()
    if not tar:
        raise Refused('this kind of archive needs bsdtar (libarchive) to be read')
    return tar_stream([tar, '-cf', '-', '--format', 'pax', '@' + path])


class Stream:
    """A program writing the archive's members as one tar stream (bsdtar, or zstd unpacking a tar), read here member
    by member."""

    def __init__(self, argv):
        self.bsdtar = '-cf' in argv
        self.err = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=self.err)
        try:
            self.tar = tarfile.open(fileobj=self.proc.stdout, mode='r|')
        except BaseException:
            self.proc.stdout.close()
            self.proc.kill()
            self.proc.wait()
            self.err.close()
            raise

    def close(self):
        self.tar.close()
        self.proc.stdout.close()
        self.proc.kill()
        self.proc.wait()
        self.err.close()

    def check(self):
        """bsdtar's own refusal, after the stream ended: a password, a damaged archive."""
        self.proc.stdout.close()
        code = self.proc.wait()
        self.err.seek(0)
        said = self.err.read(4096).decode('utf-8', 'replace')
        if re.search('passphrase|encrypt|password', said, re.I):
            raise Refused('it has a password: password archives are not opened here')
        if code != 0:
            last = (said.strip().splitlines() or ['no reason given'])[-1][:200]
            if not self.bsdtar:
                raise tarfile.ReadError(last)
            raise Refused('bsdtar could not read it: %s', last)


def tar_stream(argv):
    s = Stream(argv)

    def members():
        n = 0
        for m in s.tar:
            n += 1
            if n > MEMBERS_MAX:
                raise Refused('it holds more than %s files', MEMBERS_MAX)
            one = tar_member(s.tar, m)
            if one:
                yield one
        s.check()
    return s, members(), True


def skipped(m):
    return m.parts[0] == '__MACOSX'   # a Mac's resource forks: nothing a file here uses


def listing(path):
    closer, members, streamed = open_archive(path)
    files = folders = total = 0
    dirs = set()
    out = []
    try:
        for m in members:
            if skipped(m):
                continue
            dirs.update('/'.join(m.parts[:k]) for k in range(1, len(m.parts)))
            if m.kind == 'dir':
                dirs.add('/'.join(m.parts))
            elif m.kind == 'file':
                size = m.size
                if size < 0:   # a file compressed alone: counted as it unpacks, to the bomb's size at most
                    size = 0
                    with m.read() as f:
                        while chunk := f.read(CHUNK):
                            size += len(chunk)
                            if size > bomb_limit(path):
                                raise Refused('it unpacks to more than %s: a zip bomb', human(bomb_limit(path)))
                files += 1
                total += size
                if len(out) < LIST_MAX:
                    out.append([m.parts[-1], m.parts[-2] if len(m.parts) > 1 else '', size, int(m.mtime)])
    finally:
        if closer:
            closer.close()
    folders = len(dirs)
    return {'files': files, 'folders': folders, 'size': total, 'members': out}


def bomb_limit(path):
    return max(BOMB_FLOOR, BOMB_RATIO * os.path.getsize(path))


def free_name(folder, name, is_dir):
    """NAME, else NAME 2, NAME 3 (NAME 2.EXT for a file), reserved by making it: the first not there."""
    stem, ext = name, ''
    if not is_dir and '.' in name.lstrip('.'):
        stem, ext = name[:name.rindex('.')], name[name.rindex('.'):]
    k = 1
    while True:
        candidate = os.path.join(folder, name if k == 1 else '%s %d%s' % (stem, k, ext))
        try:
            if is_dir:
                os.mkdir(candidate, 0o700)
            else:
                os.close(os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
            return candidate
        except FileExistsError:
            k += 1
            if k > 10000:
                raise Refused('no free name for %s', name)


def place(src, folder, name, is_dir):
    """src to FOLDER under the first free name: renamed over the empty one reserved, so nothing there is replaced."""
    target = free_name(folder, name, is_dir)
    try:
        os.rename(src, target)
    except OSError:
        (os.rmdir if is_dir else os.unlink)(target)
        raise
    return target


def umask():
    m = os.umask(0)
    os.umask(m)
    return m


def room(folder):
    """The bytes this user may still write there: root's reserve is not theirs."""
    st = os.statvfs(folder)
    return st.f_bavail * st.f_frsize


def write_file(dest, m, budget, written, folder, progress=None):
    """written: [bytes so far], across the archive's files. The room is looked at before each chunk, one statvfs a
    megabyte, so a stream whose size is known only as it is written stops with ROOM still free."""
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        with m.read() as src, os.fdopen(fd, 'wb', closefd=False) as out:
            while chunk := src.read(CHUNK):
                out.flush()
                if room(folder) < ROOM + len(chunk):
                    raise Refused('there is not enough room on the disk')
                written[0] += len(chunk)
                if written[0] > budget:
                    raise Refused('it unpacks to more than %s: a zip bomb', human(budget))
                out.write(chunk)
                if progress:
                    progress(written[0])
        os.fchmod(fd, ((m.mode & 0o777) or (0o666 & ~umask())) | 0o600)
    finally:
        os.close(fd)


def cut(name):
    """NAME as a leftover of ours carries it: 200 bytes of it at most, whole characters, so the mark, the name and
    the random part fit in the 255 bytes a file name may have."""
    return os.fsencode(name)[:200].decode('utf-8', 'ignore')


def sweep(folder, name):
    """Leftovers in the folder a job starts in, older than a day, removed: any with our mark, and v0.194's unmarked
    ones only for NAME, this job's own (its pattern is common enough to be a person's file). Only the person's own,
    never one a running job holds locked; a link goes as a link, and a folder only where the removal cannot be led
    out of it."""
    ours = re.compile(re.escape(MARK) + '.+\\.' + RANDOM + '\\Z', re.S)
    unmarked = re.compile('\\.' + re.escape(name) + '\\.' + RANDOM + '\\.part\\Z', re.S)
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return
    for entry in entries:
        if not (ours.match(entry.name) or unmarked.match(entry.name)):
            continue
        full = os.path.join(folder, entry.name)
        try:
            st = os.lstat(full)
            if st.st_uid != os.geteuid() or time.time() - st.st_mtime < SWEPT_AFTER:
                continue
            if stat.S_ISLNK(st.st_mode):
                os.unlink(full)
            elif stat.S_ISREG(st.st_mode) or (stat.S_ISDIR(st.st_mode) and shutil.rmtree.avoids_symlink_attacks):
                removed_unlocked(full, st)
        except OSError:
            continue


def removed_unlocked(full, st):
    """FULL removed while this holds its lock, unless a running job holds it, or it is no longer what was looked at."""
    is_dir = stat.S_ISDIR(st.st_mode)
    fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_DIRECTORY if is_dir else 0))
    try:
        now = os.fstat(fd)
        if (now.st_dev, now.st_ino) != (st.st_dev, st.st_ino):
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if is_dir:
            shutil.rmtree(full)
        else:
            os.unlink(full)
    finally:
        os.close(fd)


def held(path):
    """A descriptor holding PATH's lock for as long as the job runs: the sweep leaves it."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return fd


def extract(path, folder, progress=None):
    """PROGRESS(done, total), when given: the bytes written so far, and the bytes the archive says it holds (0 where a
    size is known only as it is written)."""
    closer, members, streamed = open_archive(path)
    budget = bomb_limit(path)
    name = cut(os.path.basename(path))
    sweep(folder, name)
    work = lock = made = None
    try:   # from before the work folder is there: a stop right after it was made left it behind
        work = tempfile.mkdtemp(prefix=MARK + name + '.', dir=folder)
        lock = held(work)
        if not streamed:   # every size known before a byte is written: a bomb or a full disk refused at once
            declared = sum(max(m.size, 0) for m in members if m.kind == 'file')
            if declared > budget:
                raise Refused('it unpacks to more than %s: a zip bomb', human(budget))
            free = room(folder)
            if declared + ROOM > free:
                raise Refused('it needs %s and the disk has %s free', human(declared), human(free))
        written = [0]
        whole = 0 if streamed or any(m.kind == 'file' and m.size < 0 for m in members) else declared
        tell = (lambda done: progress(done, whole)) if progress else None
        links, hards, dirs, files, kinds, tops = [], [], [], set(), {}, set()
        try:
            for m in members:
                if skipped(m):
                    continue
                key = '/'.join(m.parts)
                for k in range(1, len(m.parts)):   # nothing under a link or a file
                    above = '/'.join(m.parts[:k])
                    if kinds.get(above, 'dir') != 'dir':
                        raise Refused('it holds %s under %s, which is not a folder', CONTROL.sub('?', key), CONTROL.sub('?', above))
                    kinds[above] = 'dir'
                if key in kinds and (kinds[key] == 'dir') != (m.kind == 'dir'):
                    raise Refused('it holds %s twice, as a folder and not', CONTROL.sub('?', key))
                kinds[key] = 'dir' if m.kind == 'dir' else m.kind
                tops.add(m.parts[0])
                dest = os.path.join(work, *m.parts)
                if m.kind == 'dir':
                    os.makedirs(dest, 0o700, exist_ok=True)
                    dirs.append((dest, m))
                    continue
                os.makedirs(os.path.dirname(dest), 0o700, exist_ok=True)
                if m.kind == 'file':
                    write_file(dest, m, budget, written, folder, tell)
                    files.add(key)
                    try:
                        os.utime(dest, (m.mtime, m.mtime), follow_symlinks=False)
                    except (OSError, OverflowError):
                        pass
                elif m.kind == 'link':
                    if not m.link or m.link.startswith('/') or '\x00' in m.link:
                        raise Refused('it holds a link to %s, outside its folder', CONTROL.sub('?', m.link[:200] or 'nothing'))
                    links.append((dest, m.link))
                elif m.kind == 'hard':
                    if m.link not in files:
                        raise Refused('it holds a hard link to %s, which it does not hold', CONTROL.sub('?', m.link[:200]))
                    hards.append((dest, os.path.join(work, *m.link.split('/'))))
        except OSError as e:
            if e.errno == errno.ENOSPC:
                raise Refused('the disk filled up') from None
            raise
        if streamed:
            pass   # the stream's own check ran at its end
        for dest, src in hards:
            os.link(src, dest, follow_symlinks=False)
        # the links last, then each one resolved as it now stands: inside the folder or the archive is refused
        for dest, target in links:
            os.symlink(target, dest)
        if not tops:
            raise Refused('it holds nothing')
        # one item at the top lands as it is; more go in a folder named after the archive. Links are judged against
        # the folder that lands: a lone top item's own, never the work folder around it
        top = next(iter(tops))
        alone = len(tops) == 1 and not top.startswith('.') and len(top.encode()) <= 255
        root = os.path.realpath(work)
        if alone:
            if os.path.islink(os.path.join(work, top)):
                raise Refused('it holds a link to %s, outside its folder', CONTROL.sub('?', os.readlink(os.path.join(work, top))[:200]))
            root = os.path.realpath(os.path.join(work, top))
        for dest, target in links:
            real = os.path.realpath(dest)
            if real != root and not real.startswith(root + os.sep):
                raise Refused('it holds a link to %s, outside its folder', CONTROL.sub('?', target[:200]))
        for dest, m in sorted(dirs, key=lambda d: -len(d[0])):
            os.chmod(dest, ((m.mode & 0o777) or (0o777 & ~umask())) | 0o700)
            try:
                os.utime(dest, (m.mtime, m.mtime))
            except (OSError, OverflowError):
                pass
        listed = {dest for dest, _m in dirs}
        for key, kind in kinds.items():   # a folder the archive only implies: as a new folder is made here
            dest = os.path.join(work, *key.split('/'))
            if kind == 'dir' and dest not in listed:
                os.chmod(dest, 0o777 & ~umask() | 0o700)
        if tell:
            tell(written[0])   # files with nothing in them, links and folders told nothing: a stop is looked for once more
        if alone:
            src = os.path.join(work, top)
            made = place(src, folder, top, os.path.isdir(src) and not os.path.islink(src))
        else:
            os.chmod(work, 0o777 & ~umask())
            made = place(work, folder, stripped(os.path.basename(path)).lstrip('.') or 'archive', True)
            work = None
        return {'made': made, 'files': len(files)}
    finally:
        if closer:
            closer.close()
        if work and os.path.lexists(work):
            shutil.rmtree(work, ignore_errors=True)
        if lock is not None:
            os.close(lock)


def compress(folder, name, paths, progress=None):
    """The paths in a zip: folders whole, a link kept as a link where it points inside them (never followed), else
    left out, as pipes and devices are."""
    total = 0
    for p in paths:
        for top, _dirs, names in (os.walk(p) if os.path.isdir(p) and not os.path.islink(p) else [(os.path.dirname(p), [], [os.path.basename(p)])]):
            for n in names:
                try:
                    total += os.lstat(os.path.join(top, n)).st_size
                except OSError:
                    pass
    sweep(folder, cut(name))   # first: old leftovers may be what frees the room
    free = room(folder)
    if total + ROOM > free:
        raise Refused('it needs up to %s and the disk has %s free', human(total), human(free))
    part = lock = None
    count = 0
    read = [0]
    try:   # from before the part is there, as in extract
        fd, part = tempfile.mkstemp(prefix=MARK + cut(name) + '.', dir=folder)
        lock = os.dup(fd)   # the same open file as the part: its lock lasts until the job ends
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        own = os.fstat(fd)
        with os.fdopen(fd, 'wb') as raw, zipfile.ZipFile(raw, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            def add(full, arc):
                nonlocal count
                st = os.lstat(full)
                if (st.st_dev, st.st_ino) == (own.st_dev, own.st_ino):
                    return
                if stat.S_ISLNK(st.st_mode):
                    target = os.readlink(full)
                    inside = os.path.normpath(os.path.join(os.path.dirname(arc), target))
                    if target.startswith('/') or inside.split('/')[0] not in tops:
                        return   # a link out of what is compressed: left out, as the extract here refuses one
                    info = zipfile.ZipInfo(arc, time.localtime(max(st.st_mtime, 315532800))[:6])
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    info.create_system = 3
                    zf.writestr(info, target)
                    count += 1
                elif stat.S_ISDIR(st.st_mode):
                    zf.writestr(zipfile.ZipInfo.from_file(full, arc, strict_timestamps=False), b'')
                elif stat.S_ISREG(st.st_mode):
                    info = zipfile.ZipInfo.from_file(full, arc, strict_timestamps=False)
                    info.compress_type = zipfile.ZIP_STORED if os.path.splitext(arc)[1].lower() in STORED else zipfile.ZIP_DEFLATED
                    src = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                    try:
                        if not stat.S_ISREG(os.fstat(src).st_mode):
                            return
                        with os.fdopen(src, 'rb', closefd=False) as f, zf.open(info, 'w', force_zip64=True) as out:
                            while chunk := f.read(CHUNK):
                                out.write(chunk)
                                read[0] += len(chunk)
                                if progress:
                                    progress(read[0], total)
                    finally:
                        os.close(src)
                    count += 1
            tops = {os.path.basename(p) for p in paths}
            for p in paths:
                base = os.path.basename(p)
                add(p, base)
                if os.path.isdir(p) and not os.path.islink(p):
                    for top, dirs, names in os.walk(p):
                        dirs.sort()
                        rel = os.path.relpath(top, os.path.dirname(p))
                        for n in dirs + sorted(names):
                            add(os.path.join(top, n), rel + '/' + n)
        os.chmod(part, 0o666 & ~umask())
        if progress:
            progress(read[0], total)   # as in extract: a stop is looked for once more
        made = place(part, folder, name, False)
        part = None
        return {'made': made, 'files': count}
    except OSError as e:
        if e.errno == errno.ENOSPC:
            raise Refused('the disk filled up') from None
        raise
    finally:
        if part and os.path.lexists(part):
            os.unlink(part)
        if lock is not None:
            os.close(lock)


def formats():
    """The archive suffixes this computer extracts, a line of them: zip and tar always, zst with Python 3.14, zstd or
    bsdcat, 7z and rar with bsdtar."""
    out = ['.zip', '.tar', '.tgz', '.tbz', '.tbz2', '.txz', '.gz', '.bz2', '.xz']
    if zstd_here() or unzstd():
        out += ['.zst', '.tzst']
    if bsdtar():
        out += ['.7z', '.rar']
    return ' '.join(out)


def main(argv):
    try:
        if argv[:1] == ['formats'] and len(argv) == 1:
            print(formats())
            return 0
        if argv[:1] == ['list'] and len(argv) == 2:
            result = listing(argv[1])
        elif argv[:1] == ['extract'] and len(argv) == 3:
            result = extract(argv[1], argv[2])
        elif argv[:1] == ['compress'] and len(argv) >= 4:
            result = compress(argv[1], argv[2], argv[3:])
        else:
            print('usage: archive.py formats | list ARCHIVE | extract ARCHIVE FOLDER | compress FOLDER NAME PATH...', file=sys.stderr)
            return 2
    except Refused as e:
        print(e.line(), file=sys.stderr)
        return 1
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, zipfile.LargeZipFile) as e:
        print('it is damaged: %s\t' + CONTROL.sub('?', str(e)[:200]), file=sys.stderr)
        return 1
    except NotImplementedError:
        print('it uses a compression method this computer cannot read', file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError) as e:
        if 'password' in str(e).lower() or 'encrypt' in str(e).lower():
            print('it has a password: password archives are not opened here', file=sys.stderr)
        else:
            print('%s\t' + CONTROL.sub('?', (e.strerror if isinstance(e, OSError) and e.strerror else str(e))[:300]), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
