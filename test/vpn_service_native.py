#!/usr/bin/env python3
"""Native VPN service-account proof, only in an explicitly disposable Linux VM.

Run as root with SPARK_SHELL_DISPOSABLE_VM=1. The installed nm-openvpn account
is reproduced inside private mount, PID and network namespaces. The VM root is
read-only; only the fixture workspace and new tmpfs mounts accept writes.
Unlike an unprivileged user namespace, this permits native UID/GID transitions
and OpenVPN's ambient network capability after its privilege drop.
Use --namespace where the package has no service account; this still permits
native supplementary-group changes when opening account-owned credentials.
"""
import ctypes
import os
import pwd
import signal
from pathlib import Path
import subprocess
import sys
import tempfile


def inside(repo, work):
    # Refuse a direct worker invocation before changing any mount. A VM flag
    # alone does not prove that this process owns the mount or network scope.
    if os.geteuid() != 0 or os.getpid() != 1:
        raise RuntimeError('the native fixture needs its own root PID namespace')
    for namespace in ('mnt', 'pid', 'net'):
        if os.readlink('/proc/self/ns/' + namespace) == os.environ['SPARK_PROOF_PARENT_' + namespace.upper()]:
            raise RuntimeError('the native fixture namespace is not isolated')
    library = ctypes.CDLL(None, use_errno=True)
    library.mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_void_p]
    def mount(source, target, kind=None, flags=0, data=None):
        encode = lambda value: None if value is None else os.fsencode(value)
        if library.mount(encode(source), encode(target), encode(kind), flags, encode(data)):
            raise OSError(ctypes.get_errno(), 'isolated native fixture mount failed')
    folders = {name: os.open(path, os.O_PATH) for name, path in {'repo': repo, 'work': work}.items()}
    if Path('/etc/alternatives').is_dir():
        folders['alternatives'] = os.open('/etc/alternatives', os.O_PATH)
    descriptor = Path('/usr/lib/NetworkManager/VPN/nm-openvpn-service.name').read_bytes()
    mount(None, '/', flags=(1 << 18) | (1 << 14))
    mount('/', '/', flags=4096)
    mount(None, '/', flags=4096 | 32 | 1)
    for target in ('/run', '/etc', '/var', '/tmp', '/dev', '/usr/lib/NetworkManager/VPN'):
        mount('tmpfs', target, 'tmpfs', data='mode=755')
    for name, fd in folders.items():
        target = '/etc/alternatives' if name == 'alternatives' else '/tmp/' + name
        Path(target).mkdir()
        mount('/proc/self/fd/' + str(fd), target, flags=4096)
        mount(None, target, flags=4096 | 32 | (0 if name == 'work' else 1))
        os.close(fd)
    mount('sysfs', '/sys', 'sysfs', flags=1)
    Path('/tmp/native-vpn-plugin.name').write_bytes(descriptor)
    Path('/dev/net').mkdir()
    for path, major, minor in (('null', 1, 3), ('zero', 1, 5), ('random', 1, 8), ('urandom', 1, 9), ('tty', 5, 0), ('net/tun', 10, 200)):
        os.mknod('/dev/' + path, 0o20666, os.makedev(major, minor))
        os.chmod('/dev/' + path, 0o666)
    Path('/dev/pts').mkdir()
    mount('devpts', '/dev/pts', 'devpts', data='newinstance,ptmxmode=0666,mode=0620')
    Path('/dev/ptmx').symlink_to('pts/ptmx')
    for name, target in (('fd', '/proc/self/fd'), ('stdin', '/proc/self/fd/0'), ('stdout', '/proc/self/fd/1'), ('stderr', '/proc/self/fd/2')):
        Path('/dev', name).symlink_to(target)
    os.chdir('/tmp/work')
    os.environ['TMPDIR'] = '/tmp/work'
    proof = 'vpn_permissions_native.py' if os.environ.get('SPARK_PROOF_VPN_PERMISSIONS') == '1' else 'vpn_tunnel_proof.py'
    os.execv(sys.executable, [sys.executable, '-B', '-I', '/tmp/repo/test/' + proof, '--inside'])


def main():
    if os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1' or os.geteuid() != 0:
        raise RuntimeError('explicit disposable VM approval and root are required')
    if not any(value in Path('/sys/class/dmi/id/product_name').read_text() for value in ('QEMU', 'KVM', 'Standard PC')):
        raise RuntimeError('this fixture only runs in a disposable virtual machine')
    if sys.argv[1:2] == ['--inside']:
        inside(*sys.argv[2:])
    else:
        if sys.argv[1:] not in ([], ['--namespace'], ['--permissions']):
            raise RuntimeError('choose the native service-account, namespace or permissions proof')
        service_account = not sys.argv[1:]
        if service_account:
            account = pwd.getpwnam('nm-openvpn')
            if account.pw_uid <= 0 or account.pw_gid <= 0 or account.pw_dir != '/var/lib/openvpn/chroot':
                raise RuntimeError('this fixture needs the installed non-root OpenVPN account and chroot')
            os.environ.update(SPARK_PROOF_VPN_UID=str(account.pw_uid), SPARK_PROOF_VPN_GID=str(account.pw_gid))
        os.environ.update(SPARK_PROOF_SERVICE_ACCOUNTS='1' if service_account else '0', SPARK_PROOF_NATIVE_USERS='1')
        permissions = sys.argv[1:] == ['--permissions']
        os.environ['SPARK_PROOF_VPN_PERMISSIONS'] = '1' if permissions else '0'
        if permissions:
            account = pwd.getpwnam('polkitd')
            os.environ.update(SPARK_PROOF_POLKIT_UID=str(account.pw_uid), SPARK_PROOF_POLKIT_GID=str(account.pw_gid))
        for namespace in ('mnt', 'pid', 'net'):
            os.environ['SPARK_PROOF_PARENT_' + namespace.upper()] = os.readlink('/proc/self/ns/' + namespace)
        parent = os.getpid()
        def guard():
            # unshare supervises PID 1 with --kill-child. Bind that supervisor
            # to this runner too, including SIGKILL, and keep a deadline which
            # survives exec even when the runner can no longer enforce one.
            library = ctypes.CDLL(None, use_errno=True)
            if os.getppid() != parent or library.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
                os._exit(1)
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.alarm(180)
        with tempfile.TemporaryDirectory(dir='/var/tmp', prefix='spark-vpn-service-') as work:
            return subprocess.run(['unshare', '--mount', '--net', '--pid', '--ipc', '--uts', '--fork', '--kill-child', '--mount-proc',
                sys.executable, '-B', '-I', str(Path(__file__).resolve()), '--inside', str(Path(__file__).resolve().parents[1]), work],
                preexec_fn=guard, timeout=185).returncode


if __name__ == '__main__':
    raise SystemExit(main())
