#!/usr/bin/env python3
"""Installed firewall helper in private namespaces of a disposable Linux VM.

This exercises fixed privileged execution and role checks. It does not
claim physical firewall or polkit/PAM authentication evidence.
"""
import fcntl
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]


def fence():
    if sys.flags.optimize or os.geteuid() != 0 or os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1':
        raise RuntimeError('the firewall permission proof requires an explicitly disposable root VM')
    product = Path('/sys/class/dmi/id/product_name').read_text()
    if not any(name in product for name in ('QEMU', 'KVM', 'Standard PC')):
        raise RuntimeError('the firewall permission proof requires a disposable QEMU/KVM guest')


def inside(parent_net, parent_pid):
    fence()
    if (str(Path(__file__)) != '/tmp/repo/test/firewall_permission_native.py'
            or os.readlink('/proc/self/ns/net') == parent_net or os.readlink('/proc/self/ns/pid') == parent_pid
            or Path('/proc/1/comm').read_text().strip() != 'bwrap'
            or not all(any(' ' + name + ' ' in line and ' - tmpfs ' in line
                for line in Path('/proc/self/mountinfo').read_text().splitlines()) for name in ('/tmp', '/var'))):
        raise RuntimeError('the firewall helper proof requires its private namespaces and state')
    sys.path.insert(0, str(REPO / 'lib'))
    from firewall_nft import Nft
    from firewall_root import HELPER, DIRECTORY, installation
    from firewall_transaction import POLICY_OFF
    installation()
    subprocess.run(['nft', 'add', 'table', 'inet', 'fixture_foreign'], check=True, capture_output=True, timeout=5)

    def native_generation():
        native = Nft()
        try:
            return native.generation()
        finally:
            native.close()

    def spawn(arguments, uid=0, blocked=False):
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM, signal.SIGTERM} if blocked else set())
        try:
            return subprocess.Popen([str(HELPER), *arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C',
                    'PKEXEC_UID': str(uid), 'PYTHONPATH': '/tmp/untrusted', 'SUDO_UID': '0'})
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)

    def result(process):
        try:
            process.wait(timeout=10)
            output = process.stdout.read(65537)
            error = process.stderr.read(65537)
            if len(output) > 65536 or len(error) > 65536:
                raise AssertionError('the fixed helper exceeded its output bound')
            return process.returncode, json.loads(output), error
        finally:
            if process.stdin:
                process.stdin.close()
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3)
            process.stdout.close()
            process.stderr.close()

    def status():
        code, output, _ = result(spawn(['status'], pwd.getpwnam('nobody').pw_uid))
        assert code == 0, 'the standard account cannot read public firewall status'
        return output

    def change(action, selected, receipt, policy=None, uid=0):
        request = {'action': action, 'reference': selected['reference'], 'receipt': receipt * 64,
                   'policy': policy, 'seconds': 15 if action == 'apply' else 30}
        return result(spawn(['change', json.dumps(request)], uid))

    initial = status()
    assert initial['status'] == 'unmanaged' and initial['policy'] == POLICY_OFF and initial['other_tables'] == 1
    before = native_generation()
    code, output, error = change('apply', initial, 'a', POLICY_OFF, pwd.getpwnam('nobody').pw_uid)
    assert code == 1 and output['status'] == 'failed' and b'administrator' in error
    assert native_generation() == before and not (DIRECTORY / 'state.json').exists(), 'standard role reached native or journal mutation'
    code, output, _ = result(spawn(['status', json.dumps({'action': 'apply'})]))
    assert code == 1 and output['status'] == 'failed' and native_generation() == before
    assert change('apply', initial, 'b', POLICY_OFF)[:2] == (0, {'receipt': 'b' * 64, 'status': 'trial'})
    trial = status()
    assert trial['status'] == 'trial' and trial['other_tables'] == 1
    assert change('confirm', trial, 'c')[:2] == (0, {'receipt': 'c' * 64, 'status': 'confirmed'})
    confirmed = status()
    assert confirmed['status'] == 'confirmed'
    before = native_generation()
    assert change('apply', trial, 'd', POLICY_OFF)[0] == 1 and native_generation() == before
    drop = dict(POLICY_OFF, enabled=True)
    assert change('apply', confirmed, 'd', drop)[0] == 0
    trial = status()
    assert trial['policy'] == drop
    assert change('cancel', trial, 'e')[:2] == (0, {'receipt': 'e' * 64, 'status': 'recovered'})
    assert status()['policy'] == POLICY_OFF

    assert change('apply', status(), 'f', drop)[0] == 0
    assert change('confirm', status(), '1')[0] == 0
    selected = status()
    assert selected['policy'] == drop and selected['undo_policy'] == POLICY_OFF
    assert change('undo', selected, '2')[:2] == (0, {'receipt': '2' * 64, 'status': 'trial'})
    assert status()['policy'] == POLICY_OFF
    assert change('confirm', status(), '3')[0] == 0

    # A blocked inherited signal mask cannot defeat requesting-host lifetime.
    lock = os.open(DIRECTORY / '.lock', os.O_RDWR | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        process = spawn(['status'], blocked=True)
        time.sleep(.4)
        assert process.poll() is None, 'the fixture did not hold the journal lock'
        process.stdin.close()
        process.stdin = None
        code, output, _ = result(process)
        assert code == 1 and output['status'] == 'cancelled', 'lost host did not cancel the elevated helper'
    finally:
        os.close(lock)
    assert status()['policy'] == POLICY_OFF
    foreign = subprocess.run(['nft', '--json', 'list', 'table', 'inet', 'fixture_foreign'],
        check=True, capture_output=True, timeout=5)
    assert len(json.loads(foreign.stdout)['nftables']) == 2, 'unrelated native table was modified'
    print(json.dumps({'result': 'passed', 'simulated_native': True, 'checks': [
        'fixed installed source', 'standard public status', 'standard mutation denied before journal access',
        'status cannot select mutation', 'apply/confirm/cancel readback', 'guarded undo with native trial recovery', 'stale selection refused',
        'blocked-signal host-loss cancellation', 'foreign policy preserved']}))


def main():
    fence()
    if len(sys.argv) == 4 and sys.argv[1] == '--inside':
        inside(sys.argv[2], sys.argv[3])
        return 0
    if sys.argv[1:]:
        raise RuntimeError('run the disposable permission proof without arguments')
    sys.path.insert(0, str(REPO / 'lib'))
    from firewall_root import MODULES
    with tempfile.TemporaryDirectory(prefix='firewall-helper-', dir='/var/tmp') as folder:
        Path(folder).chmod(0o755)
        staging = Path(folder) / 'spark-shell' / 'firewall'
        staging.mkdir(parents=True, mode=0o755)
        for name in ('firewall_root', *MODULES):
            shutil.copyfile(REPO / 'lib' / (name + '.py'), staging / (name + '.py'))
            (staging / (name + '.py')).chmod(0o755 if name == 'firewall_root' else 0o644)
        command = ['bwrap', '--unshare-net', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
            '--die-with-parent', '--cap-drop', 'ALL', '--cap-add', 'CAP_NET_ADMIN',
            '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/tmp', '--tmpfs', '/var',
            '--dir', '/var/lib', '--dir', '/var/lib/spark-shell', '--proc', '/proc', '--dev', '/dev',
            '--ro-bind', str(staging.parent.parent), '/usr/libexec', '--ro-bind', str(REPO), '/tmp/repo',
            '--', 'python3', '-B', '-I', '/tmp/repo/test/firewall_permission_native.py', '--inside',
            os.readlink('/proc/self/ns/net'), os.readlink('/proc/self/ns/pid')]
        return subprocess.run(command, timeout=60).returncode


if __name__ == '__main__':
    sys.exit(main())
