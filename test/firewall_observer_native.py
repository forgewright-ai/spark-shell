#!/usr/bin/env python3
"""Five-minute native read lifetime and authority restart in disposable VMs.

Only read operations run. The fixture temporarily installs the fixed helper
and restarts the VM's policy authority; native firewall rules stay unchanged.
Real unprivileged PAM and MCP subscription checks are in firewall_auth_native.
"""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
sys.path.insert(0, str(REPO / 'test'))
import firewall_root
from firewall_auth_native import installed, generation
from firewall_permission_native import fence


def restart_authority():
    import dbus
    bus = dbus.SystemBus(private=True)
    try:
        daemon = dbus.Interface(bus.get_object('org.freedesktop.DBus', '/org/freedesktop/DBus'), 'org.freedesktop.DBus')
        previous = str(daemon.GetNameOwner('org.freedesktop.PolicyKit1', timeout=3))
        pid = int(daemon.GetConnectionUnixProcessID(previous, timeout=3))
        descriptor = os.pidfd_open(pid)
        try:
            if Path('/proc', str(pid), 'comm').read_text().strip() != 'polkitd':
                raise RuntimeError('refuse an unexpected native authority process')
            signal.pidfd_send_signal(descriptor, signal.SIGTERM)
        finally:
            os.close(descriptor)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                subprocess.run(['pkaction'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                current = str(daemon.GetNameOwner('org.freedesktop.PolicyKit1', timeout=3))
                if current != previous:
                    return
            except (dbus.DBusException, subprocess.TimeoutExpired):
                pass
            time.sleep(.1)
        raise RuntimeError('the disposable native policy authority did not restart')
    finally:
        bus.close()


def run():
    fence()
    if firewall_root.DIRECTORY.exists() or firewall_root.DIRECTORY.is_symlink():
        raise RuntimeError('preserve existing native recovery state; use a fresh disposable fixture')
    before = generation()
    with installed():
        try:
            for cancelled in (True, False):
                started = time.monotonic()
                process = subprocess.Popen([str(firewall_root.HELPER), 'status', 'observe'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C', 'PKEXEC_UID': '0'})
                buffer, snapshots, ending, restarted = bytearray(), 0, None, False
                try:
                    deadline = started + firewall_root.OBSERVATION_SECONDS + 15
                    while time.monotonic() < deadline:
                        if not select.select([process.stdout], [], [], .25)[0]:
                            continue
                        chunk = os.read(process.stdout.fileno(), 8192)
                        if not chunk:
                            break
                        buffer.extend(chunk)
                        while b'\n' in buffer:
                            line, _, buffer = buffer.partition(b'\n')
                            assert len(line) <= 65536
                            value = json.loads(line)
                            if value.get('status') == 'cancelled':
                                ending = value
                                continue
                            assert value['status'] == 'unmanaged'
                            snapshots += 1
                            if snapshots == 1:
                                if cancelled:
                                    # Input cannot change this fixed read or extend its lease.
                                    process.stdin.write(b'{"action":"apply"}\n'); process.stdin.flush()
                                else:
                                    restart_authority()
                                    restarted = True
                        assert len(buffer) <= 65536
                    elapsed = time.monotonic() - started
                    assert process.wait(timeout=3) == 1
                    assert ending == {'status': 'cancelled'} and not buffer
                    if cancelled:
                        assert snapshots == 1 and elapsed < 5
                    else:
                        assert restarted and snapshots > 80
                        assert firewall_root.OBSERVATION_SECONDS - 1 <= elapsed <= firewall_root.OBSERVATION_SECONDS + 10
                    assert generation() == before and not (firewall_root.DIRECTORY / 'state.json').exists()
                    print('PASS: ' + ('read-only input cancellation' if cancelled else 'native five-minute expiry across a policy-authority restart')
                          + '; samples=' + str(snapshots) + '; seconds=' + str(round(elapsed, 2)) + '; native policy unchanged', flush=True)
                finally:
                    process.stdin.close()
                    if process.poll() is None:
                        process.kill(); process.wait(timeout=3)
                    process.stdout.close(); process.stderr.close()
        finally:
            if firewall_root.DIRECTORY.exists():
                entries = list(firewall_root.DIRECTORY.iterdir())
                if any(path.name != '.lock' for path in entries):
                    raise RuntimeError('preserve unexpected fixture recovery state')
                for entry in entries:
                    entry.unlink()
                firewall_root.DIRECTORY.rmdir()


if __name__ == '__main__':
    run()
