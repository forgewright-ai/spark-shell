#!/usr/bin/env python3
"""VPN profile contract proof in a private Linux network and system bus.

This validates native saved-profile behavior; tunnel traffic and server
authentication belong to the separate VPN connection acceptance workflow.
"""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

REPO = Path(__file__).resolve().parents[1]

RECEIPT = json.dumps({'result': 'passed', 'private_network': True, 'native_vpn_profiles': 3,
    'checks': ['duplicate and case-colliding labels', 'WireGuard public endpoint', 'OpenVPN public endpoint and DNS',
               'private and preshared keys preserved', 'OpenVPN password preserved', 'unrelated profile preserved',
               'stale selection and concurrent edit refusal', 'DNS-over-TLS metadata preserved',
               'guarded endpoint and DNS recovery', 'provider restart recovery', 'later unrelated native edits preserved',
               'native activation property subscription and invalidation',
               'shared WireGuard connect, disconnect and profile removal', 'guarded activation recovery',
               'guarded reconnect after provider restart', 'profile removal during enumeration',
               'stale removal preserves the surviving same-name profile', 'base network preserved']})


def inside(imports=False):
    start = time.monotonic()

    def done(phase):
        print(f'native vpn {phase} done after {time.monotonic() - start:.3f}s', file=sys.stderr, flush=True)

    assert Path('/tmp/repo/test/vpn_native_proof.py').resolve() == Path(__file__).resolve()
    assert os.readlink('/proc/self/ns/net') != os.environ['SPARK_PROOF_PARENT_NET']
    assert any(' /etc ' in line and ' - tmpfs ' in line for line in Path('/proc/self/mountinfo').read_text().splitlines())
    home = Path('/tmp/work/home')
    home.mkdir()
    Path('/run/user/0').mkdir(parents=True, mode=0o700)
    Path('/etc/NetworkManager/system-connections').mkdir(parents=True, mode=0o700)
    Path('/var/lib/NetworkManager').mkdir(parents=True)
    Path('/var/tmp').mkdir(mode=0o1777)
    Path('/etc/passwd').write_text('root:x:0:0:root:/tmp/work/home:/bin/sh\n')
    Path('/etc/group').write_text('root:x:0:\n')
    Path('/etc/machine-id').write_text('11111111111111111111111111111111\n')
    Path('/etc/resolv.conf').touch()
    Path('/etc/NetworkManager/NetworkManager.conf').write_text(
        '[main]\nplugins=keyfile\nauth-polkit=false\ndns=none\nrc-manager=unmanaged\n')
    os.environ.update(HOME=str(home), XDG_RUNTIME_DIR='/run/user/0',
        DBUS_SYSTEM_BUS_ADDRESS='unix:path=/run/bus', XDG_STATE_HOME=str(home/'state'))
    for key in ('SWAYSOCK', 'WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SPARK_SHELL_AUTH_FD'):
        os.environ.pop(key, None)
    children = []
    observer = loop = events = None
    try:
        for argv in (['dbus-daemon', '--session', '--nofork', '--address=unix:path=/run/bus'],
                     ['NetworkManager', '--debug', '--log-level=ERR']):
            children.append(subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        end = time.monotonic() + 10
        while time.monotonic() < end:
            ready = subprocess.run(['nmcli', '-t', '-f', 'RUNNING', 'general'], capture_output=True, timeout=2)
            if ready.stdout.strip() == b'running':
                break
            time.sleep(.1)
        else:
            raise AssertionError('private native manager did not start')
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop, threads_init
        from gi.repository import GLib
        threads_init()
        DBusGMainLoop(set_as_default=True)
        sys.path.insert(0, str(REPO/'lib'))
        import vpn
        from vpn_connections import Connections
        native = Connections()
        observer = native.observer = vpn.Lifetime(native, 'c' * 32)
        loop = GLib.MainLoop()
        events = threading.Thread(target=loop.run, daemon=True)
        events.start()
        # Import through the installed native parsers, save inactive profiles,
        # and recover their exact creation inside this private manager only.
        if imports:
            sys.path.insert(0, str(REPO/'test'))
            from vpn_import_native import main as imported_profiles
            imported_profiles(native)
        base_settings = dbus.Dictionary({
            'connection': dbus.Dictionary({'id': 'base', 'uuid': str(uuid.uuid4()), 'type': 'dummy',
                'interface-name': 'arc-base', 'autoconnect': dbus.Boolean(False)}, signature='sv'),
            'dummy': dbus.Dictionary({}, signature='sv'),
            'ipv4': dbus.Dictionary({'method': 'manual', 'gateway': '198.51.100.1',
                'address-data': dbus.Array([dbus.Dictionary({'address': '198.51.100.10', 'prefix': dbus.UInt32(24)}, signature='sv')], signature='a{sv}')}, signature='sv'),
            'ipv6': dbus.Dictionary({'method': 'disabled'}, signature='sv')}, signature='sa{sv}')
        base_path, _ = native.call(vpn.ROOT + '/Settings', vpn.NM + '.Settings', 'AddConnection2',
            base_settings, dbus.UInt32(1), dbus.Dictionary({}, signature='sv'))
        base_active = str(native.call(vpn.ROOT, vpn.NM, 'ActivateConnection', base_path, dbus.ObjectPath('/'), dbus.ObjectPath('/')))
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if native.get(base_active, vpn.ACTIVE, 'State') == 2 and str(native.get(vpn.ROOT, vpn.NM, 'PrimaryConnection')) == base_active:
                break
            time.sleep(.1)
        else:
            raise AssertionError('private native base network did not activate')
        private = base64.b64encode(os.urandom(32)).decode()
        preshared = base64.b64encode(os.urandom(32)).decode()
        peer_key = 'AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE='
        uuids = []
        for number, (name, protocol) in enumerate((('Office', 'wireguard'), ('Office', 'openvpn'), ('office', 'wireguard'))):
            identifier = str(uuid.uuid4())
            uuids.append(identifier)
            settings = {
                'connection': dbus.Dictionary({'id': name, 'uuid': identifier, 'type': 'wireguard' if protocol == 'wireguard' else 'vpn',
                    'interface-name': 'arc-vpn' + str(number), 'autoconnect': dbus.Boolean(False)}, signature='sv'),
                'ipv4': dbus.Dictionary({'method': 'manual', 'never-default': dbus.Boolean(True),
                    'address-data': dbus.Array([dbus.Dictionary({'address': '192.0.2.10', 'prefix': dbus.UInt32(24)}, signature='sv')], signature='a{sv}'),
                    'dns-data': dbus.Array(['192.0.2.53#dns.example'], signature='s')}, signature='sv'),
                'ipv6': dbus.Dictionary({'method': 'disabled'}, signature='sv')}
            if protocol == 'wireguard':
                settings['wireguard'] = dbus.Dictionary({'private-key': private,
                    'peers': dbus.Array([dbus.Dictionary({'public-key': peer_key, 'preshared-key': preshared,
                        'preshared-key-flags': dbus.UInt32(0),
                        'endpoint': '192.0.2.1:51820', 'allowed-ips': dbus.Array(['192.0.2.0/24'], signature='s')}, signature='sv')], signature='a{sv}')}, signature='sv')
            else:
                settings['vpn'] = dbus.Dictionary({'service-type': vpn.OPENVPN,
                    'data': dbus.Dictionary({'remote': 'vpn.example', 'port': '1194', 'proto-tcp': 'no',
                        'connection-type': 'password', 'username': 'fixture', 'password-flags': '0'}, signature='ss'),
                    'secrets': dbus.Dictionary({'password': private}, signature='ss')}, signature='sv')
                settings['ipv4'] = dbus.Dictionary({'method': 'auto', 'never-default': dbus.Boolean(True)}, signature='sv')
            native.call(vpn.ROOT + '/Settings', vpn.NM + '.Settings', 'AddConnection2',
                        dbus.Dictionary(settings, signature='sa{sv}'), dbus.UInt32(1), dbus.Dictionary({}, signature='sv'))
        # Let subscription delivery settle before selecting reusable native paths.
        time.sleep(.1)
        rows = {row['uuid']: row for row in native.snapshot()}
        assert len(rows) == 3 and len({row['id'] for row in rows.values()}) == 3
        assert private not in json.dumps(list(rows.values())) and preshared not in json.dumps(list(rows.values()))
        first, openvpn, other = (rows[identifier] for identifier in uuids)
        sys.path.insert(0, str(REPO/'test'))
        from vpn_ip_native import exercise as ip_configuration
        ip_configuration(REPO, native, uuids, (private, preshared))
        done('ip')
        rows = {row['uuid']: row for row in native.snapshot()}
        first, openvpn, other = (rows[identifier] for identifier in uuids)
        original_other = native.profile(other['path'])
        initial_secrets = native.call(first['path'], vpn.SETTINGS, 'GetSecrets', 'wireguard')['wireguard']
        assert initial_secrets['peers'][0].get('preshared-key') == preshared, 'native fixture did not save its preshared key'
        first = next(row for row in native.snapshot() if row['uuid'] == uuids[0])
        change = native.configure(first['id'], 'endpoint', {'host': 'new.example', 'port': 51821, 'peer': peer_key})
        public = native.profile(first['path'])[1]
        assert public['wireguard']['peers'][0]['endpoint'] == 'new.example:51821'
        assert list(public['ipv4']['dns-data']) == ['192.0.2.53#dns.example']
        # Only this native fixture reads its own generated credentials to prove
        # preservation. Production code has no GetSecrets call or secret output.
        secrets = native.call(first['path'], vpn.SETTINGS, 'GetSecrets', 'wireguard')['wireguard']
        assert secrets['private-key'] == private, 'native private key changed'
        assert secrets['peers'][0]['preshared-key'] == preshared, 'native preshared key changed'
        assert native.profile(other['path']) == original_other
        version, public = native.profile(first['path'])
        public['ipv6']['route-metric'] = dbus.Int64(80)
        native.call(first['path'], vpn.SETTINGS, 'Update2', public, dbus.UInt32(65),
                    dbus.Dictionary({'version-id': dbus.UInt64(version)}, signature='sv'))
        observer.close()
        observer = native.observer = vpn.Lifetime(native, 'd' * 32)
        native.restore(change['undo'])
        restored = native.profile(first['path'])[1]
        assert restored['wireguard']['peers'][0]['endpoint'] == '192.0.2.1:51820'
        assert restored['ipv6']['route-metric'] == 80
        assert vpn.marker(restored) is None
        assert native.call(first['path'], vpn.SETTINGS, 'GetSecrets', 'wireguard')['wireguard']['private-key'] == private
        assert native.call(openvpn['path'], vpn.SETTINGS, 'GetSecrets', 'vpn')['vpn']['secrets'].get('password') == private, 'native fixture did not save its VPN password'
        openvpn = next(row for row in native.snapshot() if row['uuid'] == uuids[1])
        native.configure(openvpn['id'], 'endpoint', {'host': 'new.example', 'port': 443, 'transport': 'tcp'})
        assert native.call(openvpn['path'], vpn.SETTINGS, 'GetSecrets', 'vpn')['vpn']['secrets']['password'] == private
        rows = {row['uuid']: row for row in native.snapshot()}
        dns_change = native.configure(rows[uuids[1]]['id'], 'dns', {'family': 4, 'servers': ['198.51.100.53']})
        assert list(native.profile(openvpn['path'])[1]['ipv4']['dns-data']) == ['198.51.100.53']
        native.restore(dns_change['undo'])
        assert list(native.profile(openvpn['path'])[1]['ipv4'].get('dns-data', [])) == []
        try:
            native.configure(first['id'], 'endpoint', {'host': 'stale.example', 'port': 51821, 'peer': peer_key})
            raise AssertionError('stale native revision was accepted')
        except vpn.Refused:
            pass
        rows = {row['uuid']: row for row in native.snapshot()}
        selected = rows[uuids[0]]['id']
        version, public = native.profile(first['path'])
        public['connection']['id'] = 'Native external edit'
        native.call(first['path'], vpn.SETTINGS, 'Update2', public, dbus.UInt32(65),
                    dbus.Dictionary({'version-id': dbus.UInt64(version)}, signature='sv'))
        try:
            native.configure(selected, 'endpoint', {'host': 'stale.example', 'port': 51821, 'peer': peer_key})
            raise AssertionError('external native edit was overwritten')
        except vpn.Refused:
            pass
        assert native.profile(first['path'])[1]['connection']['id'] == 'Native external edit'
        # Observe the native ActiveConnections property, including its removal;
        # internal NM GObject signals are not exported over D-Bus.
        activation = str(native.call(vpn.ROOT, vpn.NM, 'ActivateConnection',
                                     dbus.ObjectPath(other['path']), dbus.ObjectPath('/'), dbus.ObjectPath('/')))
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if int(native.get(activation, vpn.ACTIVE, 'State')) == 2 and activation in (observer.activations or set()):
                break
            time.sleep(.1)
        else:
            raise AssertionError('native WireGuard activation was not observed')
        selected = next(row for row in native.snapshot() if row['uuid'] == uuids[2])['id']
        generation = observer.version(activation)
        native.call(vpn.ROOT, vpn.NM, 'DeactivateConnection', dbus.ObjectPath(activation))
        end = time.monotonic() + 5
        while time.monotonic() < end and activation in (observer.activations or set()):
            time.sleep(.05)
        assert activation not in observer.activations, 'native activation removal was not observed'
        assert observer.version(activation) != generation, 'native activation lifetime was reused'
        try:
            native.selected(selected)
            raise AssertionError('a disconnected activation retained its selection')
        except vpn.Refused:
            pass
        selected = next(row for row in native.snapshot() if row['uuid'] == uuids[2])['id']
        connected = native.connect(selected)
        assert connected['status'] == 'succeeded' and connected['peer_reachability'] == 'unconfirmed'
        assert native.restore_connection(connected['recovery'])['status'] == 'succeeded'
        assert str(native.get(vpn.ROOT, vpn.NM, 'PrimaryConnection')) == base_active
        selected = next(row for row in native.snapshot() if row['uuid'] == uuids[2])['id']
        assert native.connect(selected)['status'] == 'succeeded'
        selected = next(row for row in native.snapshot() if row['uuid'] == uuids[2])['id']
        disconnected = native.disconnect(selected)
        assert disconnected['status'] == 'succeeded'
        observer.close()
        observer = native.observer = vpn.Lifetime(native, 'e' * 32)
        assert native.restore_connection(disconnected['recovery'])['status'] == 'succeeded'
        assert native.restore_connection(disconnected['recovery'])['status'] == 'succeeded'
        selected = next(row for row in native.snapshot() if row['uuid'] == uuids[2])['id']
        assert native.disconnect(selected)['status'] == 'succeeded'
        selected = next(row for row in native.snapshot() if row['uuid'] == uuids[2])['id']
        assert native.remove(selected)['status'] == 'succeeded'
        assert not any(row['uuid'] == uuids[2] for row in native.snapshot())
        # Force real native removal after ListConnections and before the first
        # property read. Discovery must restart from verified absence, and an
        # earlier selection must never redirect to the surviving same-name VPN.
        from unittest.mock import patch
        disappearing = next(row for row in native.snapshot() if row['uuid'] == uuids[1])
        profile = native.profile
        removed = []
        def vanish(path):
            if str(path) == disappearing['path'] and not removed:
                native.call(path, vpn.SETTINGS, 'Delete')
                removed.append(path)
                try:
                    profile(path)
                except vpn.Refused:
                    raise
                raise AssertionError('removed native profile remained readable')
            return profile(path)
        with patch.object(native, 'profile', side_effect=vanish):
            remaining = native.snapshot()
        assert removed and {row['uuid'] for row in remaining} == {uuids[0]}
        try:
            native.remove(disappearing['id'])
            raise AssertionError('a disappeared selection redirected removal')
        except vpn.Refused:
            pass
        assert {row['uuid'] for row in native.snapshot()} == {uuids[0]}
        assert str(native.get(vpn.ROOT, vpn.NM, 'PrimaryConnection')) == base_active
        done('lifecycle')
    finally:
        if observer:
            observer.close()
        if loop:
            loop.quit()
        if events:
            events.join(timeout=2)
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        done('cleanup')
    print(RECEIPT)


def main():
    if sys.argv[1:] in (['--inside'], ['--inside-imports']):
        inside(imports=sys.argv[1:] == ['--inside-imports'])
        return 0
    assert sys.argv[1:] in ([], ['--imports'])
    imports = sys.argv[1:] == ['--imports']
    with tempfile.TemporaryDirectory(prefix='spark-shell-vpn-native-') as temp:
        command = ['bwrap', '--unshare-all', '--uid', '0', '--gid', '0', '--cap-add', 'CAP_NET_ADMIN',
            '--die-with-parent', '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/etc', '--tmpfs', '/var', '--tmpfs', '/tmp',
            '--proc', '/proc', '--dev', '/dev', '--bind', temp, '/tmp/work', '--ro-bind', str(REPO), '/tmp/repo',
            '--chdir', '/tmp/work', '--setenv', 'SPARK_PROOF_PARENT_NET', os.readlink('/proc/self/ns/net'),
            '--setenv', 'TMPDIR', '/tmp/work', '--setenv', 'PATH', os.environ['PATH'] + ':/usr/sbin:/sbin']
        # libnm checks the editor plugin's root ownership too. Preserve its
        # installed bytes in a fixture-owned copy mapped to the same path.
        if imports:
            plugins = Path(temp)/'plugins'
            plugins.mkdir()
            (plugins/'nm-openvpn-service.name').write_bytes(
                Path('/usr/lib/NetworkManager/VPN/nm-openvpn-service.name').read_bytes())
            (plugins/'nm-openvpn-service.name').chmod(0o644)
            command += ['--ro-bind', str(plugins), '/usr/lib/NetworkManager/VPN']
            libraries = set(Path('/usr/lib').glob('*/NetworkManager/libnm-vpn-plugin-openvpn.so'))
            libraries.update(path for path in (Path('/usr/lib/NetworkManager/libnm-vpn-plugin-openvpn.so'),
                Path('/usr/lib64/NetworkManager/libnm-vpn-plugin-openvpn.so')) if path.is_file())
            assert libraries, 'the installed native OpenVPN importer is unavailable'
            for index, library in enumerate(sorted(libraries)):
                copied = Path(temp)/('importer-' + str(index) + '.so')
                shutil.copyfile(library, copied)
                copied.chmod(0o644)
                command += ['--ro-bind', str(copied), str(library)]
        if Path('/etc/alternatives').is_dir():
            command += ['--ro-bind', '/etc/alternatives', '/etc/alternatives']
        command += ['--', 'python3', '-B', '-I', '/tmp/repo/test/vpn_native_proof.py', '--inside-imports' if imports else '--inside']
        return run_proof(command, imports)


def run_proof(command, imports):
    # Bound the whole fixture, including lifecycle checks and cleanup after IP.
    result = subprocess.run(command, timeout=240 if imports else 75, stdout=subprocess.PIPE, text=True)
    print(result.stdout, end='')
    if result.returncode:
        return result.returncode
    if result.stdout.splitlines()[-1:] != [RECEIPT]:
        print('native vpn proof missing complete final receipt', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
