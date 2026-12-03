"""Bind nf_tables to its native kernfs module incarnation.

On 64-bit Linux >=5.5, kernfs exports its full generation-aware node ID as
st_ino. A module reload creates a new node even when nft handles restart.
The descriptor retains that identity, not the module: recheck the pathname
immediately before dispatch. The final check/write boundary remains the
existing native compare-before-write contract.
"""
import ctypes as C
import os
import re
import stat
import struct
import sys

from firewall_nft import Refused

MODULE = '/sys/module/nf_tables'
SYSFS_MAGIC = 0x62656572


class Module:
    def __init__(self):
        self.fd = None
        release = re.match(r'^(\d+)\.(\d+)', os.uname().release)
        if (not sys.platform.startswith('linux') or struct.calcsize('P') != 8
                or C.sizeof(C.c_long) != 8 or release is None
                or tuple(map(int, release.groups())) < (5, 5)):
            raise Refused('firewall mutation needs a verified 64-bit Linux module lifetime')
        try:
            self.fd = self.open()
            self.identity = self.record(self.fd)
            self.check()
        except (OSError, Refused):
            self.close()
            raise Refused('the native firewall module lifetime is unavailable') from None

    @staticmethod
    def open():
        return os.open(MODULE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)

    @staticmethod
    def record(fd):
        if not sys.platform.startswith('linux') or struct.calcsize('P') != 8 or C.sizeof(C.c_long) != 8:
            raise Refused('native sysfs identity needs the supported Linux ABI')
        # fstatfs starts with a native long f_type. The oversized aligned
        # buffer accommodates the supported 64-bit Linux statfs layouts.
        buffer = (C.c_long * 128)()
        libc = C.CDLL(None, use_errno=True)
        libc.fstatfs.argtypes = [C.c_int, C.c_void_p]
        libc.fstatfs.restype = C.c_int
        if libc.fstatfs(fd, buffer) != 0 or buffer[0] != SYSFS_MAGIC:
            raise Refused('the firewall module identity must come from native sysfs')
        found = os.fstat(fd)
        if not stat.S_ISDIR(found.st_mode) or not 0 < found.st_ino < 2**64:
            raise Refused('the firewall module identity is invalid')
        return {'device': found.st_dev, 'inode': found.st_ino}

    def check(self):
        if self.fd is None:
            raise Refused('the native firewall module observation ended')
        current = None
        try:
            current = self.open()
            if self.record(current) != self.identity or self.record(self.fd) != self.identity:
                raise Refused('the native firewall module was replaced; refresh its state')
            named = os.stat(MODULE, follow_symlinks=False)
            if (not stat.S_ISDIR(named.st_mode) or named.st_dev != self.identity['device']
                    or named.st_ino != self.identity['inode']):
                raise Refused('the native firewall module changed during validation')
        except OSError:
            raise Refused('the native firewall module disappeared; refresh its state') from None
        finally:
            if current is not None:
                os.close(current)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def binding(native, module):
    """Capture the original generation; equal JSON never renews this binding."""
    from firewall import snapshot
    module.check()
    found = snapshot(native)
    module.check()
    return {'version': 1, 'boot': found['identity']['boot'], 'namespace': found['identity']['namespace'],
            'module': dict(module.identity), 'generation': found['generation'], 'state': found['fingerprint']}


def validate(value):
    if (not isinstance(value, dict) or set(value) != {'version', 'boot', 'namespace', 'module', 'generation', 'state'}
            or type(value['version']) is not int or value['version'] != 1
            or not isinstance(value['boot'], str) or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', value['boot'])
            or type(value['namespace']) is not int or not 0 < value['namespace'] < 2**64
            or type(value['generation']) is not int or not 0 < value['generation'] < 2**32
            or not isinstance(value['state'], str) or not re.fullmatch(r'[0-9a-f]{64}', value['state'])
            or not isinstance(value['module'], dict) or set(value['module']) != {'device', 'inode'}
            or any(type(part) is not int or not 0 < part < 2**64 for part in value['module'].values())):
        raise Refused('select an exact native firewall observation')


def revalidate(native, module, expected):
    validate(expected)
    if binding(native, module) != expected:
        raise Refused('native firewall state changed; refresh the selected policy')
    module.check()


def commit(native, module, expected, commands):
    """Dispatch only against the originally selected native generation."""
    revalidate(native, module, expected)
    native.transaction(expected['generation'], commands)
