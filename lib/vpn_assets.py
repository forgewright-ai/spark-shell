"""Private import file ownership, bounded by native profile references.

A kernel file lock distinguishes an active preparation from an abandoned one.
The durable phase is written before dispatch: uncertainty retains credentials.
A submitted or saved creation's files are removed only once no native profile
has its UUID or reads them; a verified save keeps only the files it reads.
"""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

from vpn import NM, ROOT, SETTINGS, Denied, Refused
from vpn_import import private_workspace


def sync_directory(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def state(folder, phase, identifier=None, recovery=None):
    value = {'version': 1, 'phase': phase, 'uuid': identifier, 'recovery': recovery}
    fd = os.open(folder/'.state-new', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(folder/'.state-new', folder/'.state')
        sync_directory(folder)
    finally:
        (folder/'.state-new').unlink(missing_ok=True)


def allocate(root):
    created, ancestor = [], root
    while not ancestor.exists():
        created.append(ancestor)
        ancestor = ancestor.parent
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Persist every new directory name through its existing parent. Flushing
    # just the credential file cannot preserve a missing ancestor after a crash.
    for directory in [*created, ancestor]:
        sync_directory(directory)
    folder = Path(tempfile.mkdtemp(prefix='import-', dir=private_workspace(root)))
    fd = None
    try:
        fd = os.open(folder/'.owner', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state(folder, 'prepared')
        sync_directory(root)
        assets = folder/'assets'
        assets.mkdir(mode=0o700)
        return folder, assets, fd
    except Exception:
        if fd is not None:
            os.close(fd)
        shutil.rmtree(folder)
        raise


def release(folder, fd, retain):
    try:
        if not retain:
            shutil.rmtree(folder)
    finally:
        os.close(fd)


def prune(folder, settings):
    """After a verified save, remove what the saved profile never reads."""
    referenced = set()
    def paths(value):
        if isinstance(value, dict):
            for item in value.values():
                paths(item)
        elif isinstance(value, (tuple, list)):
            for item in value:
                paths(item)
        elif isinstance(value, str) and value.startswith('/'):
            referenced.add(Path(value).resolve())
    paths(settings)
    for directory, _, files in os.walk(private_workspace(folder), followlinks=False):
        for name in files:
            if (Path(directory)/name).resolve() not in referenced:
                (Path(directory)/name).unlink()
        sync_directory(directory)


def read(folder):
    fd = os.open(folder/'.state', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError()
        value = json.loads(os.read(fd, 4097))
    finally:
        os.close(fd)
    if (set(value) != {'version', 'phase', 'uuid', 'recovery'} or type(value['version']) is not int or
        value['version'] != 1 or value['phase'] not in ('prepared', 'submitting', 'saved') or
        value['uuid'] is not None and not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', value['uuid']) or
        value['recovery'] is not None and not re.fullmatch(r'vpn-created:[0-9a-f]{32}', value['recovery']) or
        value['phase'] == 'prepared' and (value['uuid'] is not None or value['recovery'] is not None) or
        value['phase'] != 'prepared' and value['uuid'] is None or
        value['phase'] == 'saved' and value['recovery'] is None):
        raise ValueError()
    return value


def unreferenced(native, folder, identifier):
    if native.observer is None:
        return False
    revision = native.observer.version()
    assets = (folder/'assets').resolve()
    def refers(value):
        if isinstance(value, dict):
            return any(refers(item) for item in value.values())
        if isinstance(value, (tuple, list)):
            return any(refers(item) for item in value)
        return isinstance(value, str) and value.startswith('/') and Path(value).resolve().is_relative_to(assets)
    def certificates(settings):
        # Native 802.1X paths use a file:// prefix and terminating NUL in an
        # ay value, not a path string. Unknown encodings preserve the assets.
        enterprise = settings.get('802-1x', {})
        for key in ('ca-cert', 'client-cert', 'private-key', 'phase2-ca-cert',
                    'phase2-client-cert', 'phase2-private-key'):
            if key not in enterprise:
                continue
            try:
                value = enterprise[key]
                if not isinstance(value, (bytes, bytearray, list, tuple)):
                    return True
                data = bytes(value)
                if data.startswith(b'file://'):
                    if not data.endswith(b'\0') or b'\0' in data[:-1]:
                        return True
                    path = data[7:-1].decode('utf-8')
                    if not path.startswith('/') or refers(path):
                        return True
                elif data and not (data.startswith(b'\x30') or
                                   data.startswith(b'pkcs11:') and data.endswith(b'\0')):
                    return True
            except (UnicodeError, ValueError, TypeError):
                return True
        return False
    paths = native.call(ROOT + '/Settings', NM + '.Settings', 'ListConnections')
    versions = {}
    for path in paths:
        native.check()
        try:
            versions[path], settings = native.profile(path)
        except Denied:
            continue  # another account's private profile: its files are in that account's home
        if settings.get('connection', {}).get('uuid') == identifier or refers(settings) or certificates(settings):
            return False
    native.check()
    return (set(paths) == set(native.call(ROOT + '/Settings', NM + '.Settings', 'ListConnections')) and
            all(int(native.get(path, SETTINGS, 'VersionId')) == version for path, version in versions.items()) and
            native.observer.version() == revision)


def collect(root, native):
    if not root.exists():
        return
    root = private_workspace(root)
    with os.scandir(root) as entries:
        for item in entries:
            native.check()
            if not item.name.startswith('import-') or not item.is_dir(follow_symlinks=False):
                continue
            fd = None
            try:
                folder = private_workspace(Path(item.path))
                fd = os.open(folder/'.owner', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
                    continue
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                record = read(folder)
                if record['phase'] == 'prepared' or (record['phase'] in ('submitting', 'saved') and
                    unreferenced(native, folder, record['uuid'])):
                    shutil.rmtree(folder)
            except (OSError, ValueError, TypeError, Refused):
                # Unknown ownership, readback failure and active preparations
                # preserve the files. A subsequent explicit refresh retries.
                native.check()
            finally:
                if fd is not None:
                    os.close(fd)
