#!/usr/bin/env python3
"""Native import preparation with generated credentials, without changing a bus.

The installed libnm and OpenVPN importer parse private fixture files. Nothing
is registered or activated; successful parsing is not tunnel acceptance.
"""
import base64
import json
import os
from pathlib import Path
import pwd
import select
import signal
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
from vpn_import import Refused, dbus_value, identity, prepare, stage
SETTINGS = 'org.freedesktop.NetworkManager.Settings.Connection'


def worker_lifetime(root):
    """Exercise the actual Linux worker guards around a deliberately slow parser."""
    library = str(Path(__file__).resolve().parents[1]/'lib')
    code = ("import sys,time; sys.path.insert(0,sys.argv.pop(1)); import vpn_import as module\n"
            "def slow(**kw):\n print('ready',flush=True)\n time.sleep(30)\n"
            "module.parse_native=slow; sys.exit(module.worker())")
    command = [sys.executable, '-B', '-I', '-c', code, library, 'prepare']
    request = {'protocol': 'wireguard', 'path': str(root/'unused'), 'name': 'fixture',
               'workspace': str(root), 'parent': os.getpid(), 'seconds': .1}
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    output, errors = child.communicate(json.dumps(request).encode(), timeout=3)
    assert child.returncode == -signal.SIGALRM and output == b'ready\n' and not errors
    # A separate parent lets the proof kill only its own process and observe
    # the parser's parent-death signal, without terminating this proof.
    driver_code = ("import json,os,subprocess,sys; command,request=json.load(sys.stdin); "
        "request['parent']=os.getpid(); request['seconds']=15; "
        "child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL); "
        "child.stdin.write(json.dumps(request).encode()); child.stdin.close(); "
        "assert child.stdout.readline()==b'ready\\n'; "
        "print(child.pid,flush=True); child.wait()")
    driver = subprocess.Popen([sys.executable, '-B', '-I', '-c', driver_code],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        driver.stdin.write(json.dumps([command, request]).encode())
        driver.stdin.close()
        assert select.select([driver.stdout], [], [], 3)[0], 'private parser parent did not start'
        pid = int(driver.stdout.readline())
        driver.kill()
        driver.wait(timeout=3)
        end = time.monotonic() + 3
        while time.monotonic() < end:
            try:
                state = Path('/proc')/str(pid)/'stat'
                if state.read_text().rsplit(')', 1)[1].split()[0] == 'Z':
                    break
            except (FileNotFoundError, ProcessLookupError):   # gone, or going as its stat is read (ESRCH, v0.234.1's run)
                break
            time.sleep(.02)
        else:
            raise AssertionError('private parser survived its parent')
    finally:
        if driver.poll() is None:
            driver.kill()
        driver.wait()
        driver.stdout.close()
        if not driver.stdin.closed:
            driver.stdin.close()


def main(native=None):
    import dbus
    import gi
    gi.require_version('NM', '1.0')
    from gi.repository import NM
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='spark-vpn-import-', dir='/var/tmp') as directory:
        root = Path(directory)
        worker_lifetime(root)
        from vpn_keys_native import exercise as key_lifetime
        key_lifetime()
        key, peer, preshared = [base64.b64encode(os.urandom(32)).decode() for _ in range(3)]
        subprocess.run(['openssl', 'req', '-x509', '-config', '/dev/null', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=fixture',
            '-keyout', str(root/'client.key'), '-out', str(root/'client.crt'), '-days', '1'],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        sources = {
            'wireguard': ('[Interface]\nPrivateKey=' + key + '\nAddress=198.18.0.2/24\n'
                          '[Peer]\nPublicKey=' + peer + '\nPresharedKey=' + preshared + '\n'
                          'AllowedIPs=198.18.0.0/24\nEndpoint=192.0.2.1:51820\n'),
            'openvpn': ('client\ndev tun\nremote vpn.example 1194\nca client.crt\n'
                        '<cert>\n' + (root/'client.crt').read_text() + '</cert>\n'
                        '<key>\n' + (root/'client.key').read_text() + '</key>\n'),
        }
        from vpn_forms import profile
        forms = {
            'wireguard': {'name': 'Office', 'host': '192.0.2.1', 'port': 51820,
                'address': '198.18.0.2/24,2001:db8:1::2/64', 'allowed_ips': '198.18.0.0/24,2001:db8:1::/64',
                'peer': peer, 'private_key': '', 'preshared_key': preshared},
            'openvpn': {'name': 'Office', 'host': 'vpn.example', 'port': 1194, 'transport': 'udp',
                'authentication': 'tls', 'username': '',
                'ca': str(root/'client.crt'), 'certificate': str(root/'client.crt'), 'private_key_file': str(root/'client.key')},
        }
        password_forms = [('openvpn', {**forms['openvpn'], 'authentication': mode, 'username': 'fixture-private-user',
            **({'certificate': '', 'private_key_file': ''} if mode == 'password' else {})})
            for mode in ('password', 'password-tls')]
        for index, (protocol, form) in enumerate(list(forms.items()) + password_forms):
            source = root/(protocol + str(index) + '.form')
            source.write_bytes(profile(protocol, form))
            private = root/('form-' + protocol + str(index))
            private.mkdir(mode=0o700)
            staged = stage(protocol, source, identity(source.stat()), private, form=True)
            connection = prepare(protocol, staged, form['name'], private)
            if protocol == 'openvpn':
                from vpn_forms import configure_openvpn
                configure_openvpn(connection, form)
            if protocol == 'wireguard':
                assert connection.get_setting_ip4_config().get_address(0).get_address() == '198.18.0.2'
                assert connection.get_setting_ip6_config().get_address(0).get_address() == '2001:db8:1::2'
                assert len(connection.to_dbus(NM.ConnectionSerializationFlags.NO_SECRETS).unpack()['wireguard']['peers']) == 1
            else:
                assert connection.get_setting_vpn().get_data_item('remote-cert-tls') == 'server'
            if native is not None:
                from vpn_creation import create, recover
                result = create(native, connection)
                assert result['status'] == 'succeeded'
                assert recover(native, result['recovery'])['status'] == 'succeeded'
                from vpn_prepared_native import exercise
                exercise(Path(__file__).resolve().parents[1], native, protocol, source, source.read_text(), form=form,
                         private_values=(preshared, 'fixture-private-user', (root/'client.key').read_text().splitlines()[1]))
        for protocol, content in sources.items():
            source = root/(protocol + '.source')
            source.write_text(content)
            if native is not None:
                from vpn_prepared_native import exercise
                exercise(Path(__file__).resolve().parents[1], native, protocol, source, content,
                         private_values=(key, preshared, (root/'client.key').read_text().splitlines()[1]))
            private = root/protocol
            private.mkdir(mode=0o700)
            if protocol == 'openvpn':
                # The native importer treats adjacent quoted tokens differently
                # from a shell. This reference must fail before an outside file
                # can become proxy credentials, even with a real parser present.
                malformed = private/'untrusted.ovpn'
                malformed.write_text(content + "\n'http-proxy'-retry 8080 /outside/credential-file\n")
                try:
                    prepare(protocol, malformed, 'Office', private)
                except Refused:
                    pass
                else:
                    raise AssertionError('native import accepted mixed-token quoting')
                malformed.unlink()
            staged = stage(protocol, source, identity(source.stat()), private)
            connection = prepare(protocol, staged, 'Office', private)
            setting = connection.get_setting_connection()
            assert setting.get_id() == 'Office' and not setting.get_autoconnect()
            assert setting.get_num_permissions() == 1
            values = dbus_value(connection.to_dbus(NM.ConnectionSerializationFlags.ALL), dbus)
            assert list(values['connection']['permissions']) == ['user:' + pwd.getpwuid(os.getuid()).pw_name + ':']
            # Marshal with the actual wire signature, without sending a message.
            message = dbus.lowlevel.MethodCallMessage(None, '/example', 'example.Interface', 'Prepare')
            message.append(values, signature='a{sa{sv}}')
            assert message.get_args_list()[0] == values
            if protocol == 'wireguard':
                assert values['wireguard']['private-key'] == key
                assert values['wireguard']['peers'][0]['preshared-key'] == preshared
                assert len(setting.get_interface_name()) <= 15
            else:
                for name in ('ca', 'cert', 'key'):
                    asset = Path(values['vpn']['data'][name])
                    assert asset.resolve().is_relative_to(private.resolve())
                    assert asset.stat().st_mode & 0o777 == 0o600
                    assert asset.read_bytes()
            source.write_text('untrusted replacement')
            assert prepare(protocol, staged, 'Office', private).verify()
            if native is not None:
                from vpn_creation import create, recover
                result = create(native, connection)
                assert result['status'] == 'succeeded'
                try:
                    create(native, connection)
                except Refused:
                    pass
                else:
                    raise AssertionError('a prepared profile was registered twice')
                assert recover(native, result['recovery'])['status'] == 'succeeded'
                call = native.call
                def lose_reply(path, interface, method, *args):
                    reply = call(path, interface, method, *args)
                    if method == 'AddConnection2':
                        raise Refused('fixture lost its native reply', 'unconfirmed')
                    return reply
                with patch.object(native, 'call', lose_reply):
                    try:
                        create(native, connection)
                    except Refused as exc:
                        assert exc.status == 'unconfirmed'
                        lost = exc.recovery
                    else:
                        raise AssertionError('an unacknowledged creation reported success')
                try:
                    recover(native, lost)
                except Refused:
                    pass
                else:
                    raise AssertionError('recovery adopted an unacknowledged profile')
                # Fresh current selection is required after a lost reply.
                current = next(row for row in native.snapshot() if row['uuid'] == setting.get_uuid())
                assert native.remove(current['id'])['status'] == 'succeeded'
                # Another client edits the new profile before its readback.
                def edited_elsewhere(path, interface, method, *args):
                    reply = call(path, interface, method, *args)
                    if method == 'AddConnection2':
                        created = native.bus.get_object(native.owner, str(reply[0]), introspect=False)
                        settings = created.get_dbus_method('GetSettings', SETTINGS)(timeout=5)
                        settings['connection']['id'] = native.dbus.String('edited elsewhere')
                        created.get_dbus_method('Update2', SETTINGS)(
                            settings, native.dbus.UInt32(1), native.dbus.Dictionary({}, signature='sv'), timeout=5)
                    return reply
                with patch.object(native, 'call', edited_elsewhere):
                    try:
                        create(native, connection)
                    except Refused as exc:
                        assert exc.status == 'unconfirmed'
                    else:
                        raise AssertionError('a profile edited before its readback was claimed')
                current = next(row for row in native.snapshot() if row['uuid'] == setting.get_uuid())
                assert native.remove(current['id'])['status'] == 'succeeded'
            try:
                prepare(protocol, staged, 'Office', private, seconds=0)
            except Refused as exc:
                assert 'timed out' in str(exc)
            else:
                raise AssertionError('import deadline was ignored')
        print(json.dumps({'simulated': True, 'native_imports': ['wireguard', 'openvpn'],
            'checks': ['inactive', 'account-scoped', 'typed-dbus', 'private-assets', 'staged-selection',
                       'native-quote-guard', 'deadline', 'worker-deadline', 'parent-death', 'native-creation-forms']
                      + (['native-create', 'guarded-removal', 'duplicate-registration', 'lost-creation-reply',
                          'human-only-MCP-import', 'MCP-import-review-binding', 'MCP-creation-restart-recovery',
                          'MCP-import-cancellation-and-cleanup'] if native is not None else [])}))


if __name__ == '__main__':
    main()
