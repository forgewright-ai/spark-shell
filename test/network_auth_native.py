#!/usr/bin/env python3
"""Native polkit/PAM proof; only in an explicitly disposable Linux VM.

A random, temporary fixture password travels only through private memory and
native stdin/TTY. The original password hash is restored in finally. Nothing
prints credentials, hashes, prompts or native private configuration.
"""
import hashlib
import ctypes
import json
import os
from pathlib import Path
import pty
import pwd
import secrets
import select
import signal
import stat
import subprocess
import sys
import termios
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
import dhcp
import network_root

# dhcpcd 10.5.x: the helper refuses every change (dhcp.require_mutation), so success is authentication then that refusal
UNSAFE_DHCPCD = False


def children(parent):
    observed = {}
    for entry in Path('/proc').iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            fields = (entry / 'stat').read_text().rpartition(') ')[2].split()
            observed[int(entry.name)] = (int(fields[1]), fields[19])
        except (OSError, IndexError):
            pass
    # Authorization hosts can borrow an observer several processes below the
    # original caller. Check the whole captured subtree before terminal close.
    found, frontier = {}, {parent}
    while frontier:
        following = {pid for pid, (owner, _) in observed.items() if owner in frontier and pid not in found}
        found.update({pid: observed[pid][1] for pid in following})
        frontier = following
    return list(found.items())


def alive(pid, started):
    try:
        fields = Path('/proc', str(pid), 'stat').read_text().rpartition(') ')[2].split()
        return fields[19] == started and fields[0] != 'Z'
    except (OSError, IndexError):
        return False


def conversation(account, token, password, mode, code=None, *, rounds=2, expected_prompts=None, approve=False):
    pid, terminal = pty.fork()
    if pid == 0:
        os.setgroups([])
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
        os.environ.clear()
        os.environ.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin', LC_ALL='C', HOME=account.pw_dir,
                          SUDO_UID='0')  # pkexec must supply the actual caller instead
        code = code or '''import sys
sys.path.insert(0, sys.argv[1])
import network
for _ in range(int(sys.argv[3])):
    result = network.privileged_dhcp(['--check'], 'restore', sys.argv[2], [])
    print('VERIFIED' if result.returncode == 0 and result.stdout.strip() == '{}' else 'REFUSED ' + result.stderr.strip(), flush=True)
'''
        os.execv(sys.executable, [sys.executable, '-I', '-c', code, str(REPO / 'lib'), token,
                                 str(rounds) if mode == 'success' else '1'])
    output = b''
    pending = b''
    prompts = 0
    confirmations = 0
    descendants = []
    deadline = time.monotonic() + 30
    status = None
    try:
        while time.monotonic() < deadline:
            if not select.select([terminal], [], [], .1)[0]:
                continue
            try:
                data = os.read(terminal, 8192)
            except OSError:
                break
            if not data:
                break
            output += data
            pending += data
            assert len(output) <= 65536, 'native authentication output exceeded its bound'
            assert password not in output, 'native authentication echoed a credential'
            if b'Type yes:' in pending:
                assert approve and token.encode() in pending, 'unexpected or inexact native human confirmation'
                confirmations += 1
                os.write(terminal, b'yes\n')
                pending = b''
            if b'password:' in pending.lower():
                prompts += 1
                # Polkit writes the prompt just before changing terminal mode.
                # The fixture supplies no credential until native entry is ready.
                for _ in range(100):
                    if not termios.tcgetattr(terminal)[3] & termios.ECHO:
                        break
                    time.sleep(.01)
                assert not termios.tcgetattr(terminal)[3] & termios.ECHO, 'native credential entry has echo enabled'
                descendants.extend(children(pid))
                if mode == 'cancel' and (not approve or confirmations):
                    # Kill only the caller, verifying native agent parent-death
                    # handling and pending pkexec cancellation independently.
                    os.kill(pid, signal.SIGKILL)
                else:
                    answer = password if mode == 'success' or (approve and not confirmations) else b'incorrect-fixture-answer'
                    os.write(terminal, answer + b'\n')
                pending = b''
        else:
            raise AssertionError('native authentication did not finish before its deadline')
        _, status = os.waitpid(pid, 0)
        wanted = expected_prompts if expected_prompts is not None else rounds if mode == 'success' else 1
        refused = [line[line.index(b'REFUSED'):].decode(errors='replace') for line in output.splitlines() if b'REFUSED' in line]
        assert prompts == wanted, 'native authentication did not ask freshly for each operation: ' + str((prompts, confirmations, refused))
        assert confirmations == (rounds if approve else 0), 'human authorization count changed'
        if mode != 'cancel':
            assert os.waitstatus_to_exitcode(status) == 0, 'the native caller or provider cleanup failed after its result'
        if mode == 'success':
            detail = [line[line.index(b'REFUSED'):].decode(errors='replace') for line in output.splitlines() if b'REFUSED' in line]
            detail += [line.decode(errors='replace') for line in output.splitlines()
                       if any(word in line.lower() for word in (b'failed', b'error', b'failure', b'complete'))]
            if UNSAFE_DHCPCD:
                # dhcpcd 10.5.x refuses every change after authentication (a recorded limit, its control-socket
                # double free): each round authenticates, then the helper refuses it, and nothing is verified.
                assert (output.count(b'AUTHENTICATION COMPLETE') == rounds and b'VERIFIED' not in output
                        and len(refused) == rounds and all('can stop when asked to change' in line for line in refused)), \
                    'dhcpcd 10.5.x did not refuse after authentication: ' + str(detail)
            else:
                assert output.count(b'VERIFIED') == rounds and b'REFUSED' not in output, 'native private preflight was not authorized: ' + str(detail)
        elif mode == 'deny':
            assert b'REFUSED' in output and b'VERIFIED' not in output, 'native authentication denial did not propagate'
        else:
            assert os.waitstatus_to_exitcode(status) == -signal.SIGKILL
        for _ in range(30):
            if not any(alive(*child) for child in descendants):
                break
            time.sleep(.1)
        assert not any(alive(*child) for child in descendants), 'an authentication child survived its caller'
    finally:
        if status is None:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)
        os.close(terminal)


def main():
    if sys.flags.optimize or os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1' or os.geteuid() != 0:
        raise RuntimeError('this proof requires unoptimized Python and explicit disposable VM root approval')
    product = Path('/sys/class/dmi/id/product_name').read_text()
    if not any(name in product for name in ('QEMU', 'KVM', 'Standard PC')):
        raise RuntimeError('this proof requires a disposable VM')
    uid = int(os.environ['SUDO_UID'])
    if uid < 1000:
        raise RuntimeError('this proof requires an unprivileged fixture caller')
    account = pwd.getpwuid(uid)
    network_root.installation()
    interface = sys.argv[1]
    global UNSAFE_DHCPCD
    UNSAFE_DHCPCD = dhcp.query('--version')[1].startswith('10.5.')
    before, _ = dhcp.read_config()
    pid, _ = dhcp.owner(interface)
    target = dhcp.selection_identity(interface, pid)['device']
    standard = pwd.getpwnam('nobody')
    denied = subprocess.Popen([str(network_root.HELPER), '--check', 'auto', dhcp.reference(interface, dhcp.selection_identity(interface, pid))],
                              env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C', 'PKEXEC_UID': str(standard.pw_uid)},
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        denied.wait(timeout=10)
        result = json.loads(denied.stdout.read(65536))
        error = denied.stderr.read(65536)
        assert denied.returncode != 0 and result.get('status') == 'failed'
        assert b'requires the caller to be an administrator' in error, 'a root authentication context bypassed the caller role'
    finally:
        denied.stdin.close()
        if denied.poll() is None:
            denied.kill()
        denied.wait()
        denied.stdout.close()
        denied.stderr.close()
    print('PASS: standard native caller denied inside the privileged helper before configuration access', flush=True)
    password = secrets.token_urlsafe(32).encode()
    previous = next(line.split(':') for line in Path('/etc/shadow').read_text().splitlines()
                    if line.split(':')[0] == account.pw_name)
    token = hashlib.sha256(os.urandom(32)).hexdigest()
    created = not dhcp.STATE.exists()
    dhcp.STATE.mkdir(mode=0o700, exist_ok=True)
    info = dhcp.STATE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise RuntimeError('the native fixture receipt directory is unsafe')
    record = dhcp.STATE / (token + '.json')
    # A private pending receipt for unchanged native config: preflight proves
    # caller UID and target without changing routes, DNS, addresses or secrets.
    dhcp.write_record(token, dict(uid=uid, device=interface, target=target, ready=False,
                                  previous=dhcp.digest(before), expected=dhcp.digest(before), edits=[]))
    try:
        changed = subprocess.run(['chpasswd', '-c', 'SHA512'], input=account.pw_name.encode() + b':' + password + b'\n',
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        assert changed.returncode == 0, 'fixture credential setup failed'
        current = next(line.split(':')[1] for line in Path('/etc/shadow').read_text().splitlines()
                       if line.split(':')[0] == account.pw_name).encode()
        crypt = ctypes.CDLL('libcrypt.so.1').crypt
        crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        crypt.restype = ctypes.c_char_p
        assert crypt(password, current) == current, ('native fixture password did not verify against its hash; '
            + ('locked account' if current.startswith((b'!', b'*')) else 'unlocked account')
            + '; entries=' + str(sum(line.split(':')[0] == account.pw_name for line in Path('/etc/shadow').read_text().splitlines())))
        for mode in ('success', 'deny', 'cancel'):
            conversation(account, token, password, mode)
            assert dhcp.read_config()[0] == before, 'read-only authentication proof changed native configuration'
            print('PASS: native authentication ' + mode + ', private caller check and credential isolation'
                  + (' (dhcpcd 10.5.x: refused after authentication)' if UNSAFE_DHCPCD and mode == 'success' else ''), flush=True)
    finally:
        restored = subprocess.run(['chpasswd', '-e'], input=(account.pw_name + ':' + previous[1] + '\n').encode(),
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        age = subprocess.run(['chage', '-d', previous[2] or '-1', account.pw_name],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        record.unlink(missing_ok=True)
        if created:
            dhcp.STATE.rmdir()
        assert restored.returncode == 0 and age.returncode == 0, 'fixture credential restoration failed'
        actual = next(line.split(':') for line in Path('/etc/shadow').read_text().splitlines()
                      if line.split(':')[0] == account.pw_name)
        assert actual == previous, 'native fixture credential restoration readback failed'


if __name__ == '__main__':
    main()
