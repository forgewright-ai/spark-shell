#!/usr/bin/env python3
"""Authenticated WireGuard and OpenVPN traffic in two disposable network namespaces.

All keys are generated inside the private fixture, kept off arguments and output,
and discarded with it. A separate peer namespace prevents a local-route false
positive. This is simulated native evidence, never physical hardware evidence.
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import uuid

REPO = Path(__file__).resolve().parents[1]


def run(*args, data=None, timeout=15):
    result = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if result.returncode:
        # Native diagnostics may contain credentials. Name only the executable.
        detail = result.stderr.decode(errors='replace')[:500] if args[0] in ('ip', 'ping') else ''
        raise AssertionError('private fixture command failed: ' + Path(args[0]).name + ' ' + detail)
    return result.stdout


def wait_for(check, message, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(.1)
    raise AssertionError(message)


def inside():
    print('native VPN proof: isolated fixture starting', flush=True)
    assert Path('/tmp/repo/test/vpn_tunnel_proof.py').resolve() == Path(__file__).resolve()
    assert os.readlink('/proc/self/ns/net') != os.environ['SPARK_PROOF_PARENT_NET']
    assert any(' /etc ' in line and ' - tmpfs ' in line for line in Path('/proc/self/mountinfo').read_text().splitlines())
    os.umask(0o077)
    service_accounts = os.environ.get('SPARK_PROOF_SERVICE_ACCOUNTS') == '1'
    work = Path('/tmp/work')
    (work/'home').mkdir()
    Path('/run/user/0').mkdir(parents=True, mode=0o700)
    Path('/run/dbus').mkdir()
    Path('/var/tmp').mkdir(mode=0o1777)
    Path('/etc/NetworkManager/system-connections').mkdir(parents=True, mode=0o700)
    plugins = Path('/usr/lib/NetworkManager/VPN')
    # System files outside this user namespace have an unmapped owner. Copy
    # only the installed descriptor into the fixture so NM's ownership check
    # can accept it; the native plugin executable remains read-only.
    descriptor = Path('/tmp/native-vpn-plugin.name').read_text()
    program = next(line.removeprefix('program=') for line in descriptor.splitlines() if line.startswith('program='))
    wrapper = work/'openvpn-service'
    # setgroups is intentionally forbidden in an unprivileged user namespace.
    # The plugin keeps the fixture's only mapped UID, already isolated from the
    # host, instead of attempting a nonexistent service-account transition.
    identity = '' if service_accounts else ' NM_OPENVPN_USER= NM_OPENVPN_GROUP= NM_OPENVPN_CHROOT='
    wrapper.write_text('#!/bin/sh\nexport TMPDIR=/tmp NM_VPN_LOG_SYSLOG=0 NM_VPN_LOG_LEVEL=4' + identity + '\nexec '
                       + shlex.quote(program) + ' "$@" >>/tmp/work/plugin.log 2>&1\n')
    wrapper.chmod(0o700)
    (plugins/'nm-openvpn-service.name').write_text(descriptor.replace('program=' + program, 'program=' + str(wrapper)))
    Path('/var/lib/NetworkManager').mkdir(parents=True)
    Path('/var/run').symlink_to('/run')
    Path('/etc/passwd').write_text('root:x:0:0:fixture:/tmp/work/home:/bin/sh\n')
    Path('/etc/group').write_text('root:x:0:\n')
    if service_accounts:
        uid, gid = int(os.environ['SPARK_PROOF_VPN_UID']), int(os.environ['SPARK_PROOF_VPN_GID'])
        assert uid > 0 and gid > 0
        with Path('/etc/passwd').open('a') as accounts:
            accounts.write('nm-openvpn:x:' + str(uid) + ':' + str(gid) + ':fixture:/var/lib/openvpn/chroot:/usr/sbin/nologin\n')
        with Path('/etc/group').open('a') as groups:
            groups.write('nm-openvpn:x:' + str(gid) + ':\n')
        Path('/var/lib/openvpn/chroot/tmp').mkdir(parents=True)
        for directory in ('/var/lib', '/var/lib/openvpn'):
            os.chmod(directory, 0o755)
        for directory in ('/var/lib/openvpn/chroot', '/var/lib/openvpn/chroot/tmp'):
            os.chown(directory, uid, gid)
            os.chmod(directory, 0o700)
    Path('/etc/machine-id').write_text('22222222222222222222222222222222\n')
    Path('/etc/resolv.conf').touch()
    Path('/etc/NetworkManager/NetworkManager.conf').write_text(
        '[main]\nplugins=keyfile\nauth-polkit=false\ndns=none\nrc-manager=unmanaged\n')
    os.environ.update(HOME=str(work/'home'), XDG_RUNTIME_DIR='/run/user/0',
        DBUS_SYSTEM_BUS_ADDRESS='unix:path=/run/dbus/system_bus_socket', XDG_STATE_HOME=str(work/'home/state'))
    for key in ('SWAYSOCK', 'WAYLAND_DISPLAY', 'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SPARK_SHELL_AUTH_FD'):
        os.environ.pop(key, None)
    children = []
    generated_credentials = []
    native_log = (work/'native.log').open('wb')
    observer = loop = events = None
    try:
        run('ip', 'link', 'set', 'lo', 'up')
        run('ip', 'netns', 'add', 'peer')
        run('ip', 'link', 'add', 'arc-uplink', 'type', 'veth', 'peer', 'name', 'arc-peer')
        run('ip', 'link', 'set', 'arc-peer', 'netns', 'peer')
        run('ip', '-n', 'peer', 'link', 'set', 'lo', 'up')
        run('ip', '-n', 'peer', 'address', 'add', '192.0.2.1/24', 'dev', 'arc-peer')
        run('ip', '-n', 'peer', 'link', 'set', 'arc-peer', 'up')
        peer_net = run('ip', 'netns', 'exec', 'peer', 'readlink', '/proc/self/ns/net').decode().strip()
        assert peer_net != os.readlink('/proc/self/ns/net')
        for argv in (['dbus-daemon', '--session', '--nofork', '--address=unix:path=/run/dbus/system_bus_socket'],
                     ['NetworkManager', '--debug', '--log-level=INFO']):
            children.append(subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                stdout=native_log, stderr=native_log))
        def ready():
            result = subprocess.run(['nmcli', '-t', '-f', 'RUNNING', 'general'], capture_output=True, timeout=2)
            return result.stdout.strip() == b'running'
        wait_for(ready, 'private native manager did not start')
        print('native VPN proof: isolated manager ready', flush=True)
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop, threads_init
        from gi.repository import GLib
        threads_init()
        DBusGMainLoop(set_as_default=True)
        sys.path.insert(0, str(REPO/'lib'))
        import vpn
        from vpn_connections import Connections
        native = Connections()
        observer = native.observer = vpn.Lifetime(native, 'f' * 32)
        loop = GLib.MainLoop()
        events = threading.Thread(target=loop.run, daemon=True)
        events.start()
        def settings(name, protocol, interface):
            return dbus.Dictionary({
                'connection': dbus.Dictionary({'id': name, 'uuid': str(uuid.uuid4()), 'type': protocol,
                    'interface-name': interface, 'autoconnect': dbus.Boolean(False)}, signature='sv'),
                'ipv4': dbus.Dictionary({'method': 'manual', 'never-default': dbus.Boolean(True),
                    'address-data': dbus.Array([dbus.Dictionary({'address': '198.18.0.2', 'prefix': dbus.UInt32(24)}, signature='sv')], signature='a{sv}')}, signature='sv'),
                'ipv6': dbus.Dictionary({'method': 'disabled'}, signature='sv')}, signature='sa{sv}')
        def add(value):
            path, _ = native.call(vpn.ROOT + '/Settings', vpn.NM + '.Settings', 'AddConnection2',
                value, dbus.UInt32(1), dbus.Dictionary({}, signature='sv'))
            return str(path)
        def selected(path):
            # Subscription delivery can race the first discovery snapshot.
            end = time.monotonic() + 3
            while True:
                try:
                    return next(row['id'] for row in native.snapshot() if row['path'] == path)
                except vpn.Refused:
                    if time.monotonic() >= end:
                        raise
                    time.sleep(.05)
        uplink = settings('base', '802-3-ethernet', 'arc-uplink')
        uplink['802-3-ethernet'] = dbus.Dictionary({}, signature='sv')
        uplink['ipv4']['never-default'] = dbus.Boolean(False)
        uplink['ipv4']['gateway'] = '192.0.2.1'
        uplink['ipv4']['address-data'][0]['address'] = '192.0.2.2'
        base = add(uplink)
        run('nmcli', 'device', 'set', 'arc-uplink', 'managed', 'yes')
        base_active = str(native.call(vpn.ROOT, vpn.NM, 'ActivateConnection', dbus.ObjectPath(base),
                                     dbus.ObjectPath('/'), dbus.ObjectPath('/')))
        wait_for(lambda: str(native.get(vpn.ROOT, vpn.NM, 'PrimaryConnection')) == base_active,
                 'private base network did not activate')
        wait_for(lambda: subprocess.run(['ping', '-n', '-c', '1', '-W', '1', '192.0.2.1'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0,
            'private base network has no peer traffic')
        client_key, peer_key = run('wg', 'genkey'), run('wg', 'genkey')
        generated_credentials.extend((client_key.decode().strip(), peer_key.decode().strip()))
        client_public, peer_public = run('wg', 'pubkey', data=client_key).strip(), run('wg', 'pubkey', data=peer_key).strip()
        (work/'peer.key').write_bytes(peer_key)
        run('ip', '-n', 'peer', 'link', 'add', 'arc-wg-peer', 'type', 'wireguard')
        run('ip', 'netns', 'exec', 'peer', 'wg', 'set', 'arc-wg-peer', 'private-key', str(work/'peer.key'),
            'listen-port', '51820', 'peer', client_public.decode(), 'allowed-ips', '198.18.0.2/32')
        run('ip', '-n', 'peer', 'address', 'add', '198.18.0.1/24', 'dev', 'arc-wg-peer')
        run('ip', '-n', 'peer', 'link', 'set', 'arc-wg-peer', 'up')
        wg = settings('VPN traffic', 'wireguard', 'arc-wg')
        wg['wireguard'] = dbus.Dictionary({'private-key': client_key.decode().strip(),
            'peers': dbus.Array([dbus.Dictionary({'public-key': peer_public.decode(), 'endpoint': '192.0.2.1:51820',
                'allowed-ips': dbus.Array(['198.18.0.0/24'], signature='s')}, signature='sv')], signature='a{sv}')}, signature='sv')
        wg_path = add(wg)
        wg.clear()
        client_key = peer_key = b''
        sys.path.insert(0, str(REPO/'test'))
        from vpn_mcp_native import exercise
        print('native VPN proof: WireGuard MCP lifecycle', flush=True)
        mcp_checks = exercise(REPO, native, wg_path,
            lambda: run('ping', '-n', '-I', 'arc-wg', '-c', '1', '-W', '3', '198.18.0.1'))
        assert native.connect(selected(wg_path))['status'] == 'succeeded'
        run('ping', '-n', '-I', 'arc-wg', '-c', '2', '-W', '3', '198.18.0.1')
        handshake = run('wg', 'show', 'arc-wg', 'latest-handshakes').split()
        assert len(handshake) == 2 and int(handshake[1]) > 0
        disconnected = native.disconnect(selected(wg_path))
        assert disconnected['status'] == 'succeeded'
        assert native.restore_connection(disconnected['recovery'])['status'] == 'succeeded'
        run('ping', '-n', '-I', 'arc-wg', '-c', '1', '-W', '3', '198.18.0.1')
        native.disconnect(selected(wg_path))
        native.remove(selected(wg_path))
        print('PASS: WireGuard native traffic and recovery', flush=True)
        run('ip', '-n', 'peer', 'link', 'delete', 'arc-wg-peer')
        # Native OpenSSL creates a private CA and distinct client/server keys.
        (work/'openssl.cnf').write_text('[req]\ndistinguished_name=dn\n[dn]\n')
        os.environ['OPENSSL_CONF'] = str(work/'openssl.cnf')
        run('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(work/'ca.key'),
            '-out', str(work/'ca.crt'), '-days', '1', '-subj', '/CN=fixture-ca',
            '-addext', 'basicConstraints=critical,CA:TRUE', timeout=30)
        for name, usage in (('server', 'serverAuth'), ('client', 'clientAuth')):
            run('openssl', 'req', '-new', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(work/(name + '.key')),
                '-out', str(work/(name + '.csr')), '-subj', '/CN=fixture-' + name, timeout=30)
            (work/(name + '.ext')).write_text('basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=' + usage + '\n')
            run('openssl', 'x509', '-req', '-in', str(work/(name + '.csr')), '-CA', str(work/'ca.crt'),
                '-CAkey', str(work/'ca.key'), '-CAcreateserial', '-out', str(work/(name + '.crt')),
                '-days', '1', '-extfile', str(work/(name + '.ext')))
        (work/'server.conf').write_text('port 1194\nproto udp\ndev arc-ovpn-peer\ndev-type tun\ntopology subnet\n'
            'server 198.18.0.0 255.255.255.0\nca /tmp/work/ca.crt\ncert /tmp/work/server.crt\nkey /tmp/work/server.key\n'
            'dh none\nremote-cert-tls client\ndata-ciphers AES-256-GCM\nkeepalive 2 10\nverb 0\n')
        server = subprocess.Popen(['ip', 'netns', 'exec', 'peer', 'openvpn', '--config', str(work/'server.conf')],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        children.append(server)
        wait_for(lambda: any(i.get('ifname') == 'arc-ovpn-peer' for i in json.loads(run('ip', '-n', 'peer', '-j', 'link'))),
                 'private OpenVPN server did not start')
        ovpn = settings('VPN traffic', 'vpn', 'arc-ovpn')
        del ovpn['connection']['interface-name']  # VPN connection binding is the base interface, not its tunnel
        ovpn['ipv4'] = dbus.Dictionary({'method': 'auto', 'never-default': dbus.Boolean(True)}, signature='sv')
        ovpn['vpn'] = dbus.Dictionary({'service-type': vpn.OPENVPN,
            'data': dbus.Dictionary({'connection-type': 'tls', 'remote': '192.0.2.1', 'port': '1194', 'proto-tcp': 'no',
                'ca': str(work/'ca.crt'), 'cert': str(work/'client.crt'), 'key': str(work/'client.key'),
                'remote-cert-tls': 'server', 'dev': 'arc-ovpn', 'dev-type': 'tun'}, signature='ss')}, signature='sv')
        ovpn_path = add(ovpn)
        def traffic_openvpn(count='1'):
            run('ping', '-n', '-I', 'arc-ovpn', '-c', count, '-W', '3', '198.18.0.1')
            if service_accounts:
                found = []
                for process in Path('/proc').iterdir():
                    if not process.name.isdigit():
                        continue
                    try:
                        arguments = (process/'cmdline').read_bytes().split(b'\0')
                        if b'--dev' not in arguments or arguments[arguments.index(b'--dev')+1] != b'arc-ovpn':
                            continue
                        state = (process/'status').read_text().splitlines()
                        real_uid = next(line.split()[1:] for line in state if line.startswith('Uid:'))
                        real_gid = next(line.split()[1:] for line in state if line.startswith('Gid:'))
                        assert real_uid == [str(uid)]*4 and real_gid == [str(gid)]*4, 'native VPN did not drop to the service account'
                        assert os.readlink(process/'root') == '/var/lib/openvpn/chroot', 'native VPN did not enter its chroot'
                        found.append(process.name)
                    except (FileNotFoundError, ProcessLookupError):   # a process gone, or going as it is read (ESRCH)
                        continue
                assert len(found) == 1, 'native OpenVPN service process is not uniquely identified'
        assert native.connect(selected(ovpn_path))['status'] == 'succeeded'
        traffic_openvpn('2')
        disconnected = native.disconnect(selected(ovpn_path))
        assert disconnected['status'] == 'succeeded'
        assert native.restore_connection(disconnected['recovery'])['status'] == 'succeeded'
        traffic_openvpn()
        native.disconnect(selected(ovpn_path))
        native.remove(selected(ovpn_path))
        print('PASS: OpenVPN native traffic and recovery', flush=True)
        # An encrypted client key requires an actual native agent request.
        # Generate the passphrase here; OpenSSL receives it only through stdin.
        import base64
        from vpn_agent import agent
        passphrase = base64.b64encode(os.urandom(24)).decode()
        generated_credentials.append(passphrase)
        run('openssl', 'pkcs8', '-topk8', '-v2', 'aes-256-cbc', '-in', str(work/'client.key'),
            '-out', str(work/'client-encrypted.key'), '-passout', 'stdin', data=(passphrase+'\n').encode())
        ovpn['connection']['uuid'] = str(uuid.uuid4())
        ovpn['vpn']['data']['key'] = str(work/'client-encrypted.key')
        ovpn['vpn']['data']['cert-pass-flags'] = '2'
        private_path = add(ovpn)
        private_target = selected(private_path)
        with agent(native, private_target, {'password': '', 'certificate_password': passphrase}) as credentials:
            original_get = credentials.get
            def credential_request(*arguments):
                try:
                    return original_get(*arguments)
                except vpn.Refused as error:
                    # Domain refusals contain only fixed messages; values and
                    # native server messages never enter fixture diagnostics.
                    print('native credential refusal: ' + str(error), flush=True)
                    version, current = native.profile(private_path)
                    print('native credential revision delta: ' + str(version - credentials.target['version'])
                          + '; public settings unchanged: ' + str(vpn.settings_digest(current) == credentials.target['digest']), flush=True)
                    raise
            credentials.get = credential_request
            try:
                assert native.connect(private_target, credentials=credentials)['status'] == 'succeeded'
            finally:
                version, current = native.profile(private_path)
                print('native authenticated revision delta: ' + str(version - credentials.target['version'])
                      + '; public settings unchanged: ' + str(vpn.settings_digest(current) == credentials.target['digest']), flush=True)
            assert credentials.supplied, 'the installed native plugin did not request its private credential'
            traffic_openvpn()
        assert credentials.closed and not credentials._values
        private_settings = native.profile(private_path)[1]
        assert 'secrets' not in private_settings['vpn']
        native.disconnect(selected(private_path))
        from vpn_mcp_native import credentials as credential_mcp
        generated_credentials.append('synthetic-rejected-certificate-password')
        mcp_checks += credential_mcp(REPO, native, private_path, passphrase, traffic_openvpn)
        from vpn_mcp_native import saved_credentials
        mcp_checks += saved_credentials(REPO, native, private_path, passphrase, traffic_openvpn, work)
        native.remove(selected(private_path))
        # Account-owned credential files require native setgroups support.
        # The disposable VM runner supplies that without a user namespace.
        if os.environ.get('SPARK_PROOF_NATIVE_USERS') == '1':
            # Native password verification stays in a private file, never argv,
            # environment or diagnostic output. OpenVPN owns the authentication.
            server.terminate()
            server.wait(timeout=5)
            account, password = 'fixture-' + uuid.uuid4().hex, uuid.uuid4().hex + uuid.uuid4().hex
            generated_credentials.append(password)
            (work/'expected-auth.json').write_text(json.dumps([account, password]))
            verifier = work/'verify-auth'
            verifier.write_text('#!/usr/bin/python3\nimport json,sys\nfrom pathlib import Path\n'
                'received=Path(sys.argv[-1]).read_text().splitlines()\n'
                'expected=json.loads(Path("/tmp/work/expected-auth.json").read_text())\n'
                'sys.exit(0 if received==expected else 1)\n')
            verifier.chmod(0o700)
            config = (work/'server.conf').read_text().replace('remote-cert-tls client\n',
                'verify-client-cert optional\nscript-security 2\nauth-user-pass-verify /tmp/work/verify-auth via-file\n')
            (work/'password-server.conf').write_text(config)
            server = subprocess.Popen(['ip', 'netns', 'exec', 'peer', 'openvpn', '--config', str(work/'password-server.conf')],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            children.append(server)
            wait_for(lambda: any(i.get('ifname') == 'arc-ovpn-peer' for i in json.loads(run('ip', '-n', 'peer', '-j', 'link'))),
                     'private password OpenVPN server did not start')
            def password_traffic():
                devices = [device['ifname'] for device in json.loads(run('ip', '-j', 'address'))
                           if any(address.get('local', '').startswith('198.18.0.') for address in device.get('addr_info', []))]
                assert len(devices) == 1
                run('ping', '-n', '-I', devices[0], '-c', '1', '-W', '3', '198.18.0.1')
            from vpn_prepared_native import passwords
            mcp_checks += passwords(REPO, native, work, account, password, password_traffic)
        assert str(native.get(vpn.ROOT, vpn.NM, 'PrimaryConnection')) == base_active
        run('ping', '-n', '-c', '1', '-W', '2', '192.0.2.1')
        assert not native.snapshot()
        print(json.dumps({'result': 'passed', 'simulated': True, 'separate_peer_namespace': True,
            'checks': ['WireGuard authenticated peer traffic', 'OpenVPN TLS authenticated peer traffic',
                       'guarded reconnect for both protocols', 'exact profile removal', 'base connectivity preserved',
                       'private native credential agent and encrypted client key'] + mcp_checks +
                       (['native service-account and chroot transition'] if service_accounts else [])}))
    finally:
        if observer:
            observer.close()
        if loop:
            loop.quit()
        if events:
            events.join(timeout=2)
        for child in reversed(children):
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        native_log.close()
        diagnostic = (work/'native.log').read_text(errors='replace')
        if (work/'plugin.log').exists():
            diagnostic += (work/'plugin.log').read_text(errors='replace')
        for keyfile in work.glob('*.key'):
            generated_credentials.extend(line for line in keyfile.read_text().splitlines()
                                         if len(line) >= 40 and not line.startswith('-'))
        if any(secret in diagnostic for secret in generated_credentials):
            raise AssertionError('a generated fixture credential appeared in native diagnostics') from None
        if sys.exc_info()[0] is not None:
            # Fixed categories only: no plugin message, profile metadata or
            # secret-bearing native diagnostic is copied into test output.
            categories = ('setgroups', 'setuid', 'uid for user', 'permission denied',
                'tls error', 'verify error', 'auth_failed', 'service-start-failed',
                'connect-failed', 'connection-failed', 'invalid option', 'cannot open')
            print(json.dumps({'native_failure_categories': [key for key in categories if key in diagnostic.lower()]}))


def main():
    if sys.argv[1:] == ['--inside']:
        inside()
        return 0
    assert len(sys.argv) == 1
    with tempfile.TemporaryDirectory(prefix='spark-shell-vpn-tunnel-') as temp:
        command = ['bwrap', '--unshare-all', '--uid', '0', '--gid', '0', '--cap-add', 'CAP_NET_ADMIN',
            '--cap-add', 'CAP_SYS_ADMIN', '--cap-add', 'CAP_NET_RAW',
            '--die-with-parent', '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/etc', '--tmpfs', '/var', '--tmpfs', '/tmp',
            '--proc', '/proc', '--dev', '/dev', '--dev-bind', '/dev/net/tun', '/dev/net/tun',
            '--ro-bind', '/usr/lib/NetworkManager/VPN/nm-openvpn-service.name', '/tmp/native-vpn-plugin.name',
            '--tmpfs', '/usr/lib/NetworkManager/VPN',
            '--bind', temp, '/tmp/work', '--ro-bind', str(REPO), '/tmp/repo', '--chdir', '/tmp/work',
            '--setenv', 'SPARK_PROOF_PARENT_NET', os.readlink('/proc/self/ns/net'),
            '--setenv', 'TMPDIR', '/tmp/work', '--setenv', 'PATH', os.environ['PATH'] + ':/usr/sbin:/sbin']
        if Path('/etc/alternatives').is_dir():
            command += ['--ro-bind', '/etc/alternatives', '/etc/alternatives']
        command += ['--', 'python3', '-B', '-I', '/tmp/repo/test/vpn_tunnel_proof.py', '--inside']
        result = subprocess.run(command, timeout=150)
        if result.returncode:
            print('native VPN namespace exited with status ' + str(result.returncode), file=sys.stderr)
        return result.returncode


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        # dbus.service can install a logging exception hook. Credential-safe
        # production logging must not hide the fixture's failing source line.
        import traceback
        traceback.print_tb(error.__traceback__)
        print('native VPN proof failed: ' + type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
