#!/usr/bin/env python3
"""Real Secret Service lookup in private namespaces with synthetic credentials.

No host keyring, session bus or network is used. This is simulated native
validation; the separate VPN traffic proof exercises actual activation.
"""
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import time
import threading

REPO = Path(__file__).resolve().parents[1]


def stalled_bus(lookup, Refused, uuid):
    """Exercise real libdbus blocking in authentication and Hello registration."""
    address = os.environ['DBUS_SESSION_BUS_ADDRESS']
    for stage in ('authentication', 'hello'):
        for reason in ('deadline', 'cancelled', 'caller-loss'):
            path = '/tmp/stalled-bus'
            server = socket.socket(socket.AF_UNIX)
            server.bind(path)
            server.listen(1)
            server.settimeout(4)
            entered, release = threading.Event(), threading.Event()
            peer, failures = [], []
            def serve():
                connection = None
                try:
                    connection, _ = server.accept()
                    connection.settimeout(4)
                    import struct
                    peer.append(struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0])
                    with connection.makefile('rwb', buffering=0) as stream:
                        line = stream.readline()
                        assert line.startswith(b'\0AUTH ')
                        if stage == 'hello':
                            stream.write(b'OK 0123456789abcdef0123456789abcdef\r\n')
                            line = stream.readline()
                            if line.startswith(b'NEGOTIATE_UNIX_FD'):
                                stream.write(b'ERROR unsupported\r\n')
                                line = stream.readline()
                            assert line == b'BEGIN\r\n'
                            assert stream.read(1) in (b'l', b'B'), 'the client did not send a native Hello'
                        entered.set()
                        release.wait(4)
                except Exception as error:
                    failures.append(type(error).__name__)
                finally:
                    if connection is not None:
                        connection.close()
            thread = threading.Thread(target=serve)
            thread.start()
            os.environ['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path=' + path
            caller = None
            try:
                start = time.monotonic()
                if reason == 'caller-loss':
                    code = ('import sys,time;sys.path.insert(0,sys.argv[1]);from vpn_saved import lookup;'
                            'lookup(sys.argv[2],{"password":"password"},lambda:None,time.monotonic()+20)')
                    caller = subprocess.Popen([sys.executable, '-B', '-I', '-c', code, str(REPO / 'lib'), uuid],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    assert entered.wait(3), 'the saved-credential child did not reach stalled native startup'
                    caller.kill()
                    caller.wait(timeout=2)
                    end = time.monotonic() + 2
                    while Path('/proc', str(peer[0]), 'stat').exists() and time.monotonic() < end:
                        try:
                            state = Path('/proc', str(peer[0]), 'stat').read_text().rpartition(') ')[2].split()[0]
                        except (FileNotFoundError, ProcessLookupError):   # gone, or going as its stat is read (ESRCH)
                            break
                        if state == 'Z':
                            break
                        time.sleep(.02)
                    else:
                        assert not Path('/proc', str(peer[0])).exists(), 'the private keyring reader survived its caller'
                else:
                    def check():
                        if reason == 'cancelled' and entered.is_set():
                            raise Refused('fixture cancellation', 'cancelled')
                    try:
                        lookup(uuid, {'password': 'password'}, check, start + (1.5 if reason == 'deadline' else 5))
                    except Refused as error:
                        assert error.status == 'cancelled'
                    else:
                        raise AssertionError('stalled native bus startup completed')
                    assert entered.is_set(), 'the real native bus client did not reach the selected stall'
                    assert time.monotonic() - start < 2.5
                    assert not Path('/proc', str(peer[0])).exists(), 'the cancelled reader was not reaped'
            finally:
                if caller is not None and caller.poll() is None:
                    caller.kill()
                    caller.wait()
                release.set()
                thread.join(5)
                server.close()
                os.unlink(path)
                os.environ['DBUS_SESSION_BUS_ADDRESS'] = address
            assert not thread.is_alive() and not failures, 'the native startup stall fixture failed'


def inside(parent_net, parent_pid):
    if (sys.flags.optimize or str(Path(__file__)) != '/tmp/repo/test/vpn_saved_native.py'
            or os.readlink('/proc/self/ns/net') == parent_net or os.readlink('/proc/self/ns/pid') == parent_pid
            or Path('/proc/1/comm').read_text().strip() != 'bwrap'
            or os.environ.get('HOME') != '/tmp/home'
            or not any(' /tmp ' in line and ' - tmpfs ' in line for line in Path('/proc/self/mountinfo').read_text().splitlines())):
        raise RuntimeError('the saved VPN proof requires private namespaces and its own session bus')
    sys.path.insert(0, str(REPO / 'lib'))
    import dbus
    from vault import Vault, BUS, SVC_I, COL_I, ITEM_I, PROP_I
    from vpn_saved import Saved, lookup
    from vpn import Refused
    password, credential = secrets.token_urlsafe(32).encode(), secrets.token_urlsafe(32).encode()
    log = Path('/tmp/keyring.log')
    with log.open('wb') as output:
        process = subprocess.Popen(['gnome-keyring-daemon', '--foreground', '--unlock', '--components=secrets',
            '--control-directory=/tmp/runtime/keyring'], stdin=subprocess.PIPE, stdout=output, stderr=output)
    process.stdin.write(password)
    process.stdin.close()
    bus = dbus.SessionBus()
    reader = None
    try:
        end = time.monotonic() + 15
        while not bus.name_has_owner(BUS):
            if process.poll() is not None or time.monotonic() >= end:
                raise RuntimeError('the private native keyring did not start')
            time.sleep(.05)
        vault = Vault()
        collection = vault.collection()
        assert not vault.locked()
        uuid = '00000000-1111-2222-3333-444444444444'
        attributes = {'connection-uuid': uuid, 'setting-name': 'vpn', 'setting-key': 'password',
                      'xdg:schema': 'org.freedesktop.NetworkManager.Connection'}
        native_collection = dbus.Interface(vault.obj(collection), COL_I)
        def create(attrs):
            properties = dbus.Dictionary({ITEM_I + '.Label': dbus.String('native VPN fixture', variant_level=1),
                ITEM_I + '.Attributes': dbus.Dictionary(attrs, signature='ss', variant_level=1)}, signature='sv')
            item, prompt = native_collection.CreateItem(properties, vault.secret(credential), False, timeout=3)
            assert str(item) != '/' and str(prompt) == '/'
            return item
        item = create(attributes)
        def refused(reader, message):
            try:
                reader.read(uuid, 'password')
            except Refused as error:
                assert credential.decode() not in str(error)
            else:
                raise AssertionError(message)
        reader = Saved(lambda: None, time.monotonic() + 10)
        reader.open()
        assert reader.read(uuid, 'password') == credential.decode()
        values = lookup(uuid, {'password': 'password'}, lambda: None, time.monotonic() + 10)
        assert values == {'password': credential.decode(), 'certificate_password': ''}
        values.clear()
        assert reader.read(uuid, 'cert-pass') == ''
        duplicate = create(attributes)
        refused(reader, 'duplicate native keyring items were silently selected')
        assert str(dbus.Interface(vault.obj(duplicate), ITEM_I).Delete(timeout=3)) == '/'
        assert reader.read(uuid, 'password') == credential.decode()
        vault.svc.Lock([dbus.ObjectPath(collection)], timeout=3)
        assert vault.locked()
        refused(reader, 'locked native credentials were reused')
        reader.close()
        vault.unlock(password)
        reader = Saved(lambda: None, time.monotonic() + 10)
        reader.open()
        assert reader.read(uuid, 'password') == credential.decode()
        # A nonmatching UUID or field is never selected by a similar label.
        properties = dbus.Interface(vault.obj(item), PROP_I)
        properties.Set(ITEM_I, 'Attributes', dbus.Dictionary(dict(attributes, **{'setting-key': 'Password'}), signature='ss'), timeout=3)
        assert reader.read(uuid, 'password') == ''
        properties.Set(ITEM_I, 'Attributes', dbus.Dictionary(attributes, signature='ss'), timeout=3)
        # The private client never follows a replacement service owner.
        original_owner = reader.owner
        process.terminate()
        assert process.wait(timeout=5) == 0
        assert not bus.name_has_owner(BUS)
        refused(reader, 'a lost native service was accepted')
        assert reader.owner == original_owner
        stalled_bus(lookup, Refused, uuid)
        for value in (password, credential):
            assert value not in log.read_bytes(), 'a synthetic credential entered a native diagnostic'
            for path in Path('/tmp/home').rglob('*'):
                if path.is_file():
                    assert value not in path.read_bytes(), 'the native keyring wrote a plaintext synthetic credential'
        print(json.dumps({'result': 'passed', 'simulated_native': True, 'checks': [
            'native encrypted keyring lookup', 'duplicate identity refusal', 'locked collection refusal',
            'explicit native unlock', 'case-sensitive native credential attributes', 'service owner loss',
            'stalled bus authentication and Hello deadlines, cancellation and caller SIGKILL',
            'bounded private read', 'credentials absent from diagnostics and plaintext files']}))
    finally:
        if reader is not None:
            reader.close()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        bus.close()


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--inside':
        inside(sys.argv[2], sys.argv[3])
        return 0
    if sys.argv[1:] or sys.platform != 'linux':
        raise RuntimeError('run the isolated Linux Secret Service proof without arguments')
    command = ['bwrap', '--unshare-all', '--die-with-parent', '--new-session',
        '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
        '--perms', '0700', '--dir', '/tmp/home', '--perms', '0700', '--dir', '/tmp/runtime',
        '--ro-bind', str(REPO), '/tmp/repo', '--setenv', 'HOME', '/tmp/home',
        '--setenv', 'XDG_RUNTIME_DIR', '/tmp/runtime', '--setenv', 'XDG_CONFIG_HOME', '/tmp/home/config',
        '--setenv', 'XDG_DATA_HOME', '/tmp/home/data', '--setenv', 'XDG_STATE_HOME', '/tmp/home/state',
        '--setenv', 'XDG_CACHE_HOME', '/tmp/home/cache', '--unsetenv', 'DBUS_SESSION_BUS_ADDRESS',
        '--unsetenv', 'DISPLAY', '--unsetenv', 'WAYLAND_DISPLAY',
        '--', 'dbus-run-session', '--', 'python3', '-B', '-I', '/tmp/repo/test/vpn_saved_native.py', '--inside',
        os.readlink('/proc/self/ns/net'), os.readlink('/proc/self/ns/pid')]
    return subprocess.run(command, timeout=45).returncode


if __name__ == '__main__':
    raise SystemExit(main())
