#!/usr/bin/python3 -I
"""Fixed dhcpcd operations, installed with root-owned modules and polkit policy.

No caller-controlled program, file path, environment or shell command is run.
The native authentication agent owns administrator credentials. Stdin is a
lifetime pipe: losing the requesting process stops work, leaving the native
backend's durable recovery record for an explicitly authorized retry.
"""
from contextlib import contextmanager
import json
import grp
import os
from pathlib import Path
import platform
import pwd
import re
import select
import signal
import stat
import sys
import time
from types import ModuleType

HELPER = Path('/usr/libexec/spark-shell/network/network_root.py')
MODULES = ('network_root.py', 'spark_lang.py', 'dhcp.py', 'network.py')


class PermissionRefused(ValueError):
    pass


def administrator(uid):
    """Authentication of another identity does not grant the caller its role."""
    if type(uid) is not int or not 0 <= uid < 2**32:
        raise PermissionRefused('the native authentication caller is unavailable')
    if uid == 0:
        return
    try:
        release = platform.freedesktop_os_release()
        family = next((value for value in [release.get('ID', ''), *release.get('ID_LIKE', '').split()]
                       if value in ('debian', 'arch', 'void', 'fedora', 'opensuse')), None)
        if family is None:
            raise PermissionRefused('the distribution administrator role is unavailable')
        account = pwd.getpwuid(uid)
        group_name = 'sudo' if family == 'debian' else 'wheel'
        group = grp.getgrnam(group_name)
        memberships = os.getgrouplist(account.pw_name, account.pw_gid)
        current = pwd.getpwnam(account.pw_name)
        current_group = grp.getgrnam(group_name)
        if (account.pw_uid != uid or group.gr_gid not in memberships
                or (current.pw_uid, current.pw_name, current.pw_gid) != (account.pw_uid, account.pw_name, account.pw_gid)
                or (current_group.gr_name, current_group.gr_gid) != (group.gr_name, group.gr_gid)):
            raise PermissionRefused('this fixed native operation requires the caller to be an administrator')
    except (KeyError, OSError):
        raise PermissionRefused('the native administrator role could not be verified') from None


def trusted(path, directory=False):
    """Refuse links and writable ancestors before any privileged import."""
    path = Path(path)
    if not path.is_absolute():
        raise PermissionRefused('the native network helper needs an absolute installation path')
    for item in (*reversed(path.parents), path):
        info = item.lstat()
        folder = item != path or directory
        kind = stat.S_ISDIR if folder else stat.S_ISREG
        if not kind(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise PermissionRefused('the native network helper installation needs administrator review')
        if folder and not info.st_mode & 0o001:
            raise PermissionRefused('the native network helper directory is not accessible to all local accounts')
        if not folder and info.st_nlink != 1:
            raise PermissionRefused('the native network helper installation needs administrator review')


def installation(path=HELPER):
    for name in MODULES:
        trusted(path.parent / name)
    if not os.access(path, os.X_OK):
        raise PermissionRefused('the native network helper is not executable')


def backend():
    """Execute only validated source, never cached or search-path modules."""
    for name in ('spark_lang', 'network', 'dhcp'):   # the words first: network imports them from here, not a search path
        path = HELPER.parent / (name + '.py')
        trusted(path)
        with path.open('rb') as source:
            code = source.read(1024 * 1024 + 1)
        if len(code) > 1024 * 1024:
            raise PermissionRefused('the native network helper needs administrator review')
        module = ModuleType(name)
        module.__file__ = str(path)
        sys.modules[name] = module
        exec(compile(code, str(path), 'exec'), module.__dict__)
    return module


def destination(path):
    """Read-only installer preflight, including not-yet-created directories."""
    path = Path(path)
    parent = path.parent
    while not parent.exists():
        if parent.is_symlink() or parent == parent.parent:
            raise PermissionRefused('the native network installation path is unavailable')
        parent = parent.parent
    trusted(parent, directory=True)
    if path.exists() or path.is_symlink():
        trusted(path)


def arguments(argv):
    """The privileged boundary accepts only public, bounded native operations."""
    args = list(argv)
    check = args[:1] == ['--check']
    if check:
        args.pop(0)
    receipt = None
    if args[:1] == ['--receipt'] and len(args) >= 2:
        receipt = args[1]
        del args[:2]
    if len(args) < 2 or args[0] not in ('address', 'auto', 'dns', 'restore'):
        raise PermissionRefused('choose a supported native network operation')
    if any(not isinstance(value, str) or len(value) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in value) for value in args):
        raise PermissionRefused('the native network arguments are invalid')
    if check and receipt is not None or not check and (receipt is None or not re.fullmatch('[0-9a-f]{64}', receipt)):
        raise PermissionRefused('the native network operation needs its recovery receipt')
    sizes = {'address': 4, 'auto': 2, 'dns': 3, 'restore': 2}
    if len(args) != sizes[args[0]]:
        raise PermissionRefused('the native network arguments are incomplete')
    if args[0] == 'restore' and not re.fullmatch('[0-9a-f]{64}', args[1]):
        raise PermissionRefused('choose a native recovery receipt')
    return args[0], args[1], args[2:], check, receipt


class Cancelled(BaseException):
    pass


@contextmanager
def lifetime(fd=0, seconds=45):
    if not stat.S_ISFIFO(os.fstat(fd).st_mode):
        raise PermissionRefused('the native network operation needs a requesting host')
    end = time.monotonic() + seconds

    def cancel(*_):
        signal.setitimer(signal.ITIMER_REAL, 0)
        raise Cancelled()

    def tick(*_):
        if time.monotonic() >= end or select.select([fd], [], [], 0)[0]:
            cancel()

    owned = {signal.SIGALRM, signal.SIGTERM}
    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, owned)
    old_alarm = signal.signal(signal.SIGALRM, tick)
    old_term = signal.signal(signal.SIGTERM, cancel)
    try:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, owned)
        tick()
        signal.setitimer(signal.ITIMER_REAL, 0.1, 0.1)
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK, owned)
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_alarm)
        signal.signal(signal.SIGTERM, old_term)
        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)


def main():
    print(flush=True)  # authentication is over: the caller's budget starts here
    executing = False
    try:
        if os.geteuid() != 0 or not sys.flags.isolated or Path(__file__) != HELPER:
            raise PermissionRefused('use the installed native network permission helper')
        installation()
        action, device, values, check, receipt = arguments(sys.argv[1:])
        caller = os.environ.get('PKEXEC_UID', '0')
        if not re.fullmatch('0|[1-9][0-9]{0,9}', caller) or int(caller) >= 2**32:
            raise PermissionRefused('the native authentication caller is unavailable')
        os.environ.clear()
        os.environ.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin', LC_ALL='C')
        sys.dont_write_bytecode = True
        with lifetime():
            administrator(int(caller))
            dhcp = backend()
            def authorized():
                try:
                    administrator(int(caller))
                except PermissionRefused as error:
                    raise dhcp.Refused(str(error)) from None
            executing = not check
            output = dhcp.run(action, device, values, check, receipt, caller_uid=int(caller), authorized=authorized)
        print(json.dumps(output))
        return 0
    except Cancelled:
        print(json.dumps({'status': 'unconfirmed'}))
        print('network work stopped; inspect the recovery receipt before retrying', file=sys.stderr)
        return 1
    except Exception as error:
        print(json.dumps({'status': getattr(error, 'status', 'unconfirmed' if executing else 'failed')}))
        # Native Refused messages describe public state. Unexpected exceptions
        # never copy arbitrary caller or native data into an error channel.
        known = isinstance(error, PermissionRefused) or type(error).__name__ == 'Refused'
        print(str(error) if known else 'the native network operation could not be confirmed', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
