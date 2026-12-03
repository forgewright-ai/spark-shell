#!/usr/bin/env python3
"""Native polkit permission denial remains separate from human MCP consent.

Run through vpn_service_native.py --permissions in a disposable VM. These
fixture roles are a native policy test, not a replacement distribution policy.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

REPO = Path(__file__).resolve().parents[1]


def client(role, identifier):
    if (role not in ('standard', 'administrator') or os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1'
        or os.getppid() != 1 or os.environ.get('DBUS_SYSTEM_BUS_ADDRESS') != 'unix:path=/run/dbus/system_bus_socket'
        or Path(__file__).resolve() != Path('/tmp/repo/test/vpn_permissions_native.py')
        or Path('/proc/1/cmdline').read_bytes().split(b'\0')[1:] !=
           [b'-B', b'-I', b'/tmp/repo/test/vpn_permissions_native.py', b'--inside', b'']):
        raise RuntimeError('the permission client requires its private disposable parent and bus')
    for namespace in ('mnt', 'pid', 'net'):
        if os.readlink('/proc/self/ns/' + namespace) == os.environ['SPARK_PROOF_PARENT_' + namespace.upper()]:
            raise RuntimeError('the permission client namespace is not isolated')
    expected_uid = 10001 if role == 'standard' else 10002
    if os.getuid() != expected_uid:
        raise RuntimeError('the permission proof needs the selected native account')
    sys.path.insert(0, str(REPO/'test'))
    sys.path.insert(0, str(REPO/'lib'))
    from vpn_mcp_native import Client
    from wifi_session import request
    import vpn
    native = vpn.Profiles()
    paths = [row['path'] for row in native.snapshot() if row['uuid'] == identifier]
    assert len(paths) == 1
    path = paths[0]
    before = native.profile(path)
    host = Client(REPO)
    try:
        rows = host.rows()
        target = next(row['tool']['arguments']['profile'] for row in rows
                      if identifier in row.get('columns', []) and row.get('tool'))
        arguments = {'profile': target, 'host': 'changed.example', 'port': 1195, 'transport': 'udp'}
        preflight = {'action': 'check', 'target': None,
                     'value': {'name': 'vpn_openvpn_endpoint', 'arguments': arguments}}
        assert request(target.split(':')[1], preflight, 'vpn') == {'valid': True}
        assert native.profile(path) == before, 'whole-plan preflight changed native settings'
        denied = host.call('vpn_openvpn_endpoint', arguments, approve=False)
        assert 'authorization' in denied['error']['message']
        assert native.profile(path) == before, 'missing human consent changed native settings'
        result = host.call('vpn_openvpn_endpoint', arguments)['result']['structuredContent']
        observed = native.profile(path)
        if role == 'standard':
            assert result['status'] == 'failed' and result['receipt'] == 'the native VPN manager denied permission', result['receipt']
            assert observed == before, 'native permission denial changed the profile'
        else:
            assert result['status'] == 'succeeded', result['receipt']
            assert observed[0] == before[0] + 1
            data = observed[1]['vpn']['data']
            assert (data['remote'], data['port'], data['proto-tcp']) == ('changed.example', '1195', 'no')
            assert data['username'] == before[1]['vpn']['data']['username']
            assert data['password-flags'] == before[1]['vpn']['data']['password-flags']
            assert observed[1]['user']['data']['org.example.permission-fixture'] == 'preserve'
            assert request(target.split(':')[1], preflight, 'vpn')['status'] == 'failed'
            assert native.profile(path) == observed, 'stale preflight changed the updated profile'
            assert host.call(result['undo']['name'], result['undo']['arguments'])['result']['structuredContent']['status'] == 'succeeded'
            restored = native.profile(path)
            assert restored[0] == before[0] + 2 and vpn.settings_digest(restored[1]) == vpn.settings_digest(before[1])
        print(json.dumps({'role': role, 'status': result['status']}), flush=True)
    finally:
        host.close()


def inside():
    if os.geteuid() != 0 or os.getpid() != 1 or os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1':
        raise RuntimeError('the permission proof requires the disposable namespace runner')
    for namespace in ('mnt', 'pid', 'net'):
        if os.readlink('/proc/self/ns/' + namespace) == os.environ['SPARK_PROOF_PARENT_' + namespace.upper()]:
            raise RuntimeError('the permission proof namespace is not isolated')
    os.umask(0o077)
    work = Path('/tmp/work')
    work.chmod(0o755)
    uid, gid = int(os.environ['SPARK_PROOF_POLKIT_UID']), int(os.environ['SPARK_PROOF_POLKIT_GID'])
    if uid <= 0 or gid <= 0 or uid in (10001, 10002) or gid in (10001, 10002):
        raise RuntimeError('the native polkit account conflicts with the fixture accounts')
    Path('/etc/passwd').write_text('root:x:0:0:fixture:/tmp/work:/bin/sh\n'
        + f'polkitd:x:{uid}:{gid}:fixture:/:/usr/sbin/nologin\n'
        + 'standard:x:10001:10001:fixture:/tmp/work/standard:/bin/sh\n'
        + 'administrator:x:10002:10002:fixture:/tmp/work/administrator:/bin/sh\n')
    Path('/etc/group').write_text(f'root:x:0:\npolkitd:x:{gid}:\nstandard:x:10001:\nvpn-admin:x:10002:administrator\n')
    for path in ('/etc/passwd', '/etc/group'):
        Path(path).chmod(0o644)
    Path('/etc/machine-id').write_text('33333333333333333333333333333333\n')
    for directory in ('/run/dbus', '/run/user', '/etc/polkit-1', '/etc/polkit-1/rules.d',
                      '/etc/NetworkManager', '/etc/NetworkManager/system-connections', '/var/lib/NetworkManager'):
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(0o755)
    Path('/var/run').symlink_to('/run')
    Path('/var/tmp').mkdir(mode=0o1777)
    Path('/var/tmp').chmod(0o1777)
    Path('/etc/resolv.conf').touch()
    rule = Path('/etc/polkit-1/rules.d/00-spark-fixture.rules')
    rule.write_text('polkit.addRule(function(action, subject) {\n'
        ' if (action.id.indexOf("org.freedesktop.NetworkManager.") === 0)\n'
        '  return subject.isInGroup("vpn-admin") ? polkit.Result.YES : polkit.Result.NO;\n});\n')
    rule.chmod(0o644)
    Path('/etc/NetworkManager/NetworkManager.conf').write_text(
        '[main]\nplugins=keyfile\nauth-polkit=true\ndns=none\nrc-manager=unmanaged\n')
    config = work/'bus.conf'
    config.write_text('<busconfig><type>system</type><listen>unix:path=/run/dbus/system_bus_socket</listen>'
        '<auth>EXTERNAL</auth><policy context="default"><allow user="*"/><allow own="*"/>'
        '<allow send_destination="*"/><allow receive_sender="*"/></policy></busconfig>')
    os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/run/dbus/system_bus_socket'
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'SWAYSOCK', 'WAYLAND_DISPLAY', 'DISPLAY', 'SPARK_SHELL_AUTH_FD'):
        os.environ.pop(key, None)
    children = []
    with (work/'native.log').open('wb') as log:
        try:
            children.append(subprocess.Popen(['dbus-daemon', '--nofork', '--config-file=' + str(config)], stdout=log, stderr=log))
            end = time.monotonic() + 10
            while not Path('/run/dbus/system_bus_socket').exists():
                assert time.monotonic() < end
                time.sleep(.05)
            import dbus
            bus = dbus.SystemBus()
            children.append(subprocess.Popen(['/usr/lib/polkit-1/polkitd', '--no-debug'], stdout=log, stderr=log))
            while not bus.name_has_owner('org.freedesktop.PolicyKit1'):
                assert children[-1].poll() is None and time.monotonic() < end, 'private polkit did not start'
                time.sleep(.05)
            children.append(subprocess.Popen(['NetworkManager', '--debug', '--log-level=INFO'], stdout=log, stderr=log))
            while not bus.name_has_owner('org.freedesktop.NetworkManager'):
                assert children[-1].poll() is None and time.monotonic() < end, 'private manager did not start'
                time.sleep(.05)
            sys.path.insert(0, str(REPO/'lib'))
            import vpn
            native = vpn.Profiles()
            identifier = str(uuid.uuid4())
            settings = dbus.Dictionary({
                'connection': dbus.Dictionary({'id': 'Native permission fixture', 'uuid': identifier, 'type': 'vpn',
                    'autoconnect': dbus.Boolean(False), 'permissions': dbus.Array([], signature='s')}, signature='sv'),
                'vpn': dbus.Dictionary({'service-type': vpn.OPENVPN, 'data': dbus.Dictionary({
                    'connection-type': 'password', 'remote': 'vpn.example', 'port': '1194', 'proto-tcp': 'no',
                    'username': 'fixture', 'password-flags': '2'}, signature='ss')}, signature='sv'),
                'ipv4': dbus.Dictionary({'method': 'auto'}, signature='sv'),
                'ipv6': dbus.Dictionary({'method': 'disabled'}, signature='sv'),
                'user': dbus.Dictionary({'data': dbus.Dictionary({'org.example.permission-fixture': 'preserve'}, signature='ss')}, signature='sv')}, signature='sa{sv}')
            path, _ = native.call(vpn.ROOT + '/Settings', vpn.NM + '.Settings', 'AddConnection2', settings,
                dbus.UInt32(1), dbus.Dictionary({}, signature='sv'))
            before = native.profile(path)
            for role, role_uid in (('standard', 10001), ('administrator', 10002)):
                home, runtime = work/role, Path('/run/user')/str(role_uid)
                for directory in (home, runtime):
                    directory.mkdir(mode=0o700)
                    os.chown(directory, role_uid, role_uid)
                env = {**os.environ, 'HOME': str(home), 'XDG_RUNTIME_DIR': str(runtime),
                       'XDG_STATE_HOME': str(home/'state'), 'XDG_CONFIG_HOME': str(home/'config'),
                       'XDG_DATA_HOME': str(home/'data'), 'XDG_CACHE_HOME': str(home/'cache'), 'TMPDIR': str(home)}
                def drop():
                    os.setgroups([role_uid])
                    os.setgid(role_uid)
                    os.setuid(role_uid)
                subprocess.run([sys.executable, '-B', '-I', str(Path(__file__).resolve()), '--client', role, identifier],
                    env=env, preexec_fn=drop, check=True, timeout=45)
                observed = native.profile(path)
                assert observed == before if role == 'standard' else vpn.settings_digest(observed[1]) == vpn.settings_digest(before[1])
            print('PASS: native polkit denial survives human consent; authorized account configures and recovers', flush=True)
        finally:
            for child in reversed(children):
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--client']:
        client(*sys.argv[2:])
    elif sys.argv[1:] == ['--inside']:
        inside()
    else:
        raise SystemExit('use vpn_service_native.py --permissions in a disposable VM')
