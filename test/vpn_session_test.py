#!/usr/bin/env python3
"""VPN public session contract shares operations and refuses hidden authority."""
import os
import json
import hashlib
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'test'))
from vpn_connections_test import NativeConnections, vpn
sys.path.insert(0, str(REPO/'lib'))
from vpn_session import Executor
from vpn_contract import normalize, schema
from wifi_session import endpoint, SessionEnded


class PrivateTransport(unittest.TestCase):
    def test_mcp_ingress_does_not_spool_private_fields_to_unlinked_shell_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inspect = root / 'inspect.py'
            inspect.write_text('''import json,os,stat,sys
from pathlib import Path
regular=stat.S_ISREG(os.fstat(0).st_mode)
private=regular and b'synthetic-vpn-ingress' in os.pread(0,1048576,0)
with (Path(os.environ['FIXTURE'])/'descriptors').open('a') as out:
 out.write(json.dumps({'regular':regular,'private':private})+'\\n')
''')
            capture = root / 'capture.py'
            capture.write_text('''import hashlib,json,sys
name=sys.stdin.readline().rstrip('\\n')
token=sys.stdin.readline().rstrip('\\n')
value=json.load(sys.stdin)
print(json.dumps({'name':name,'token':token,'digest':hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()}))
''')
            script = '''. "$REPO/src/mcp.sh"
NL='
'
IFS= read -r message
read() { python3 -B -I "$FIXTURE/inspect.py"; command read "$@"; }
provide_fresh() { :; }
vpn_session_refresh() { :; }
rpc_error() { :; }
tool_spec() { printf '%s\\n%s\\n%s\\n' "$1" "$_tok" "$_args" | python3 -B -I "$FIXTURE/capture.py"; return 1; }
sec=vpn; PROVIDE_READY=1; PROVIDE_LINE_MAX=1048576
provide_one "$message"
'''
            for token in (None, 12, 'progress\\nwith escapes'):
                # Large input also covers shells that use a pipe only for small
                # here-documents. It reaches validation without being executed.
                arguments = {'profile': 'vpn:' + 'a' * 32 + ':' + 'b' * 64,
                    'password': 'synthetic-vpn-ingress' * 1024, 'certificate_password': 'spaces \\ " and newline\n'}
                params = {'name': 'vpn_authenticate', 'arguments': arguments}
                if token is not None:
                    params['_meta'] = {'progressToken': token}
                message = {'jsonrpc': '2.0', 'id': 7, 'method': 'tools/call', 'params': params}
                result = subprocess.run(['/bin/sh', '-c', script], input=json.dumps(message) + '\n',
                    env={**os.environ, 'REPO': str(REPO), 'TMP': str(root), 'FIXTURE': str(root)},
                    capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = hashlib.sha256(json.dumps(arguments, sort_keys=True).encode()).hexdigest()
                self.assertEqual(json.loads(result.stdout), {'name': 'vpn_authenticate', 'digest': expected,
                    'token': '' if token is None else json.dumps(token, separators=(',', ':'))})
                descriptors = root / 'descriptors'
                observed = [json.loads(line) for line in descriptors.read_text().splitlines()] if descriptors.exists() else []
                self.assertFalse(any(item['private'] for item in observed), 'private input reached a shell temporary file')

    def test_private_input_never_reaches_scratch_during_execution_or_interruption(self):
        reference = 'vpn:' + 'a' * 32 + ':' + 'b' * 64
        private = 'AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE='
        calls = (
            ('vpn_authenticate', {'profile': reference, 'password': 'synthetic-vpn-password',
                                  'certificate_password': 'synthetic-client-passphrase'}),
            ('vpn_prepare_wireguard', {'name': 'fixture', 'host': 'vpn.example', 'port': 51820,
                'address': '192.0.2.2/24', 'allowed_ips': '192.0.2.0/24', 'peer': private,
                'private_key': private, 'preshared_key': private}),
        )
        for tool, arguments in calls:
            for interrupted in (False, True):
                with self.subTest(tool=tool, interrupted=interrupted), tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)
                    scratch = root / 'scratch'
                    scratch.mkdir()
                    # The native consumer has the normalized request but has not
                    # replied. Inspect scratch before cleanup can hide a leak.
                    native = root / 'native.py'
                    native.write_text('''import hashlib,json,os,sys,time
from pathlib import Path
value=json.load(sys.stdin)
root=Path(os.environ['FIXTURE'])
(root/'ready.next').write_text(hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest())
(root/'ready.next').rename(root/'ready')
while not (root/'release').exists(): time.sleep(.01)
print(json.dumps({'status':'succeeded','receipt':'fixture completed'}))
''')
                    script = '''. "$REPO/src/vpn.sh"
vpn_request() { python3 -B -I "$FIXTURE/native.py"; }
provide_vpn_rows() { printf '%s\\n' '{"rows":[]}'; }
rpc_result() { printf '%s\\n' "$2"; }
provide_refuse() { printf '%s\\n' "$2"; return 1; }
IFS= read -r arguments
provide_vpn_call 1 "$1" "$arguments"
'''
                    process = subprocess.Popen(['sh', '-c', script, 'fixture', tool],
                        env={**os.environ, 'REPO': str(REPO), 'TMP': str(scratch), 'FIXTURE': str(root)},
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
                    try:
                        process.stdin.write((json.dumps(arguments) + '\n').encode())
                        process.stdin.flush()
                        deadline = time.monotonic() + 5
                        while not (root / 'ready').exists() and process.poll() is None and time.monotonic() < deadline:
                            time.sleep(.01)
                        self.assertTrue((root / 'ready').exists(), 'the native consumer did not receive the request')
                        expected = hashlib.sha256(json.dumps(normalize(tool, arguments), sort_keys=True).encode()).hexdigest()
                        self.assertEqual((root / 'ready').read_text(), expected)
                        def no_private_files():
                            for path in scratch.rglob('*'):
                                if path.is_file():
                                    content = path.read_bytes()
                                    for key, value in arguments.items():
                                        if key in ('password', 'certificate_password', 'private_key', 'preshared_key'):
                                            self.assertNotIn(value.encode(), content, str(path))
                        no_private_files()
                        if interrupted:
                            os.killpg(process.pid, signal.SIGTERM)
                            process.wait(timeout=3)
                            no_private_files()
                        else:
                            (root / 'release').touch()
                        output, error = process.communicate(timeout=5)
                        if not interrupted:
                            self.assertEqual(process.returncode, 0, error)
                            self.assertEqual(json.loads(output)['structuredContent']['status'], 'succeeded')
                        for key, value in arguments.items():
                            if key in ('password', 'certificate_password', 'private_key', 'preshared_key'):
                                self.assertNotIn(value.encode(), output + error)
                    finally:
                        if process.poll() is None:
                            os.killpg(process.pid, signal.SIGKILL)
                        process.communicate(timeout=5)


class Session(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, XDG_STATE_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.native = NativeConnections()
        self.addCleanup(self.native.observer.close)
        dbus = patch.dict(sys.modules, dbus=self.native.dbus)
        dbus.start()
        self.addCleanup(dbus.stop)
        self.executor = Executor(self.native, self.native.observer)

    def call(self, action, target=None, value=None, cancelled=lambda: False):
        return self.executor.dispatch({'action': action, 'target': target, 'value': value}, cancelled)

    def test_targets_from_another_session_or_with_extra_text_are_refused(self):
        locator = self.executor.lifetime.locator
        other = 'f' * len(locator) if locator != 'f' * len(locator) else 'e' * len(locator)
        profile = self.call('list')[0]['id']
        for action, target, pattern in (
                ('prepared-show', 'vpn-prepared:' + other + ':' + 'a' * 32, 'prepared in this VPN session'),
                ('import-cancel', 'vpn-prepared:' + locator + ':' + 'a' * 32 + ':x', 'prepared in this VPN session'),
                ('restore', 'vpn-other:' + 'a' * 32, 'exact VPN recovery receipt'),
                ('restore', 'vpn-recovery:' + 'a' * 32 + ':x', 'exact VPN recovery receipt'),
                ('show', profile.replace(locator, other), 'profile from this live VPN session'),
                ('disconnect', profile + ':x', 'profile from this live VPN session')):
            with self.subTest(action=action, target=target), self.assertRaisesRegex(vpn.Refused, pattern):
                self.call(action, target)
        self.assertEqual(self.native.mutations, [])

    def test_discovery_has_exact_session_references_and_no_credentials(self):
        rows = self.call('list')
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({row['id'] for row in rows}), 3)
        self.assertNotIn('synthetic-private-credential', repr(rows))
        self.assertEqual(self.call('show', rows[1]['id'])['path'], '/profile/1')

    def test_public_preflight_validates_exact_profile_and_writes_nothing(self):
        rows = self.call('list')
        for row in rows:
            for name, arguments in (
                ('vpn_remove', {'profile': row['id']}),
                ('vpn_dns', {'profile': row['id'], 'family': 'ipv4', 'servers': '198.51.100.53'}),
                ('vpn_disconnect', {'profile': row['id']})):
                with self.subTest(name=name, target=row['id']):
                    self.assertEqual(self.call('check', value={'name': name, 'arguments': arguments}), {'valid': True})
        self.assertFalse(self.native.mutations)
        self.assertFalse(list(Path(self.temp.name).rglob('*.json')))

    def test_readonly_preflight_never_registers_an_authentication_agent(self):
        target = self.call('list')[0]['id']
        with patch.object(vpn, 'terminal_authentication', side_effect=AssertionError('preflight started an agent')):
            self.assertEqual(self.call('check', value={'name': 'vpn_remove', 'arguments': {'profile': target}}), {'valid': True})

    def test_public_preflight_refuses_stale_profiles_wrong_peers_and_private_forms(self):
        rows = self.call('list')
        reference = rows[0]['id']
        requests = [
            {'name': 'vpn_dns', 'arguments': {'profile': reference, 'family': 'ipv4', 'servers': 'invalid'}},
            {'name': 'vpn_wireguard_endpoint', 'arguments': {'profile': reference,
                'peer': 'AgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgI=', 'host': 'vpn.example', 'port': 51820}},
            {'name': 'vpn_authenticate', 'arguments': {'profile': rows[1]['id'], 'password': '', 'certificate_password': ''}},
            {'name': 'vpn_remove', 'arguments': {'profile': reference}, 'extra': True},
        ]
        for request in requests:
            with self.subTest(request=request), self.assertRaises(vpn.Refused):
                self.call('check', value=request)
        self.native.entries['/profile/0']['version'] += 1
        with self.assertRaises(vpn.Refused):
            self.call('check', value={'name': 'vpn_remove', 'arguments': {'profile': reference}})
        self.assertFalse(self.native.mutations)
        self.assertFalse(list(Path(self.temp.name).rglob('*.json')))

    def test_recovery_preflight_reuses_guarded_eligibility_without_writes(self):
        changed = self.call('dns', self.call('list')[0]['id'], {'family': 4, 'servers': ['198.51.100.53']})
        before = {path: path.read_bytes() for path in Path(self.temp.name).rglob('*.json')}
        mutations = list(self.native.mutations)
        request = {'name': 'vpn_restore', 'arguments': {'receipt': changed['undo']}}
        self.assertEqual(self.call('check', value=request), {'valid': True})
        self.assertEqual(self.native.mutations, mutations)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.native.entries['/profile/0']['settings']['ipv4']['dns-data'] = ['203.0.113.53']
        self.native.entries['/profile/0']['version'] += 1
        with self.assertRaises(vpn.Refused):
            self.call('check', value=request)
        self.assertEqual(self.native.mutations, mutations)

    def test_configuration_preflight_rejects_an_unknown_native_recovery_marker(self):
        entry = self.native.entries['/profile/0']['settings']
        entry['user'] = {'data': {vpn.MARKER: 'external-unrecognized-marker'}}
        target = self.call('list')[0]['id']
        request = {'name': 'vpn_dns', 'arguments': {'profile': target, 'family': 'ipv4', 'servers': '198.51.100.53'}}
        with self.assertRaisesRegex(vpn.Refused, 'marker'):
            self.call('check', value=request)
        self.assertFalse(self.native.mutations)
        self.assertFalse(list(Path(self.temp.name).rglob('*.json')))

    def test_restore_preflight_preserves_a_later_unrelated_gateway(self):
        changed = self.call('routing', self.call('list')[0]['id'],
                            {'family': 4, 'automatic': False, 'default_route': True})
        request = {'name': 'vpn_restore', 'arguments': {'receipt': changed['undo']}}
        self.assertEqual(self.call('check', value=request), {'valid': True})
        self.native.entries['/profile/0']['settings']['ipv4']['gateway'] = '192.0.2.1'
        self.native.entries['/profile/0']['version'] += 1
        mutations = list(self.native.mutations)
        before = {path: path.read_bytes() for path in Path(self.temp.name).rglob('*.json')}
        with self.assertRaises(vpn.Refused):
            self.call('check', value=request)
        with self.assertRaisesRegex(vpn.Refused, 'gateway changed'):
            self.call('restore', changed['undo'])
        self.assertEqual(self.native.mutations, mutations)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_disconnect_preflight_rejects_a_disappeared_native_base(self):
        self.call('connect', self.call('list')[1]['id'])
        self.native.activations = [row for row in self.native.activations if row['path'] != '/active/base']
        self.native.emit('PropertiesChanged', vpn.NM,
                         {'ActiveConnections': [row['path'] for row in self.native.activations]}, [])
        target = self.call('list')[1]['id']
        mutations = list(self.native.mutations)
        before = {path: path.read_bytes() for path in Path(self.temp.name).rglob('*.json')}
        with self.assertRaisesRegex(vpn.Refused, 'base connection changed'):
            self.call('check', value={'name': 'vpn_disconnect', 'arguments': {'profile': target}})
        with self.assertRaisesRegex(vpn.Refused, 'base connection changed'):
            self.call('disconnect', target)
        self.assertEqual(self.native.mutations, mutations)
        self.assertEqual({path: path.read_bytes() for path in Path(self.temp.name).rglob('*.json')}, before)

    def pending_reconnection(self):
        self.call('connect', self.call('list')[0]['id'])
        disconnected = self.call('disconnect', self.call('list')[0]['id'])
        with patch.object(self.native, 'wait_connected', side_effect=vpn.Refused('interrupted', 'unconfirmed')):
            with self.assertRaises(vpn.Refused):
                self.call('restore', disconnected['recovery'])
        return {'name': 'vpn_restore', 'arguments': {'receipt': disconnected['recovery']}}

    def test_interrupted_reconnect_preflight_refuses_an_extra_secret_revision(self):
        request = self.pending_reconnection()
        self.assertEqual(self.call('check', value=request), {'valid': True})
        self.native.entries['/profile/0']['version'] += 1
        mutations = list(self.native.mutations)
        before = {path: path.read_bytes() for path in Path(self.temp.name).rglob('*.json')}
        with self.assertRaises(vpn.Refused):
            self.call('check', value=request)
        with self.assertRaisesRegex(vpn.Refused, 'profile changed during reconnection'):
            self.call('restore', request['arguments']['receipt'])
        self.assertEqual(self.native.mutations, mutations)
        self.assertEqual({path: path.read_bytes() for path in Path(self.temp.name).rglob('*.json')}, before)

    def test_interrupted_reconnect_preflight_refuses_replaced_activation(self):
        request = self.pending_reconnection()
        active = next(row for row in self.native.activations if row['profile'] == '/profile/0')
        self.native.emit('PropertiesChanged', vpn.NM,
                         {'ActiveConnections': [row['path'] for row in self.native.activations if row != active]}, [])
        self.native.emit('PropertiesChanged', vpn.NM,
                         {'ActiveConnections': [row['path'] for row in self.native.activations]}, [])
        mutations = list(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.call('check', value=request)
        self.assertEqual(self.native.mutations, mutations)

    def test_lost_configuration_result_is_discovered_after_provider_restart(self):
        selected = self.call('list')[0]['id']
        result = self.call('dns', selected, {'family': 4, 'servers': ['198.51.100.53']})
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, 'c'*32)
        self.executor = Executor(self.native, self.native.observer)
        self.addCleanup(self.native.observer.close)
        before = list(self.native.mutations)
        history = self.call('recoveries')
        self.assertTrue(history['complete'])
        self.assertEqual([row['id'] for row in history['rows']], [result['undo']])
        self.assertTrue(history['rows'][0]['available'])
        self.assertEqual(self.native.mutations, before)
        self.assertEqual(self.call('restore', history['rows'][0]['id'])['status'], 'succeeded')
        self.assertEqual(self.call('recoveries')['rows'], [])

    def test_lost_disconnect_reply_never_claims_an_external_disconnection(self):
        self.call('connect', self.call('list')[0]['id'])
        selected = self.call('list')[0]['id']
        original = self.native.call
        def lost(path, interface, method, *args):
            result = original(path, interface, method, *args)
            if method == 'DeactivateConnection':
                raise vpn.Refused('reply lost', 'unconfirmed')
            return result
        with patch.object(self.native, 'call', side_effect=lost):
            with self.assertRaises(vpn.Refused):
                self.call('disconnect', selected)
        rows = self.call('recoveries')['rows']
        choices = [row for row in rows if row['action'] == 'disconnect']
        self.assertEqual(len(choices), 1)
        self.assertFalse(choices[0]['available'])
        self.assertEqual(choices[0]['phase'], 'pending')
        before = list(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.call('restore', choices[0]['id'])
        self.assertEqual(self.native.mutations, before)

    def test_known_predispatch_failure_cannot_reconnect_an_external_disconnection(self):
        import vpn_connections
        self.call('connect', self.call('list')[0]['id'])
        selected = self.call('list')[0]['id']
        original = vpn_connections.save
        def externally_disconnected(folder, token, record):
            original(folder, token, record)
            if record['action'] == 'disconnect' and record['dispatching']:
                self.native.activations = [a for a in self.native.activations if a['profile'] != '/profile/0']
                self.native.emit('PropertiesChanged', vpn.NM,
                    {'ActiveConnections': [a['path'] for a in self.native.activations]}, [])
        before = list(self.native.mutations)
        with patch('vpn_connections.save', side_effect=externally_disconnected):
            with self.assertRaises(vpn.Refused) as caught:
                self.call('disconnect', selected)
        self.assertEqual(caught.exception.status, 'failed')
        rows = [row for row in self.call('recoveries')['rows'] if row['action'] == 'disconnect']
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]['available'])
        with self.assertRaises(vpn.Refused):
            self.call('restore', rows[0]['id'])
        self.assertEqual(self.native.mutations, before)

    def test_lost_recovery_results_can_be_verified_without_a_second_native_write(self):
        for action, method in (('dns', 'Update2'), ('connect', 'DeactivateConnection')):
            result = self.call(action, self.call('list')[0]['id'],
                {'family': 4, 'servers': ['198.51.100.53']} if action == 'dns' else None)
            token = result.get('undo', result.get('recovery'))
            original = self.native.call
            def lost(path, interface, operation, *args):
                result = original(path, interface, operation, *args)
                if operation == method:
                    raise vpn.Refused('reply lost', 'unconfirmed')
                return result
            with patch.object(self.native, 'call', side_effect=lost):
                with self.assertRaises(vpn.Refused):
                    self.call('restore', token)
            rows = self.call('recoveries')['rows']
            self.assertTrue(next(row for row in rows if row['id'] == token)['available'])
            before = list(self.native.mutations)
            self.assertEqual(self.call('restore', token)['status'], 'succeeded')
            self.assertEqual(self.native.mutations, before)
            self.assertFalse(any(row['id'] == token for row in self.call('recoveries')['rows']))

    def test_recovery_discovery_cannot_adopt_unknown_or_replaced_activation(self):
        original = self.native.call
        def lost(path, interface, method, *args):
            result = original(path, interface, method, *args)
            if method == 'ActivateConnection':
                raise vpn.Refused('reply lost', 'unconfirmed')
            return result
        with patch.object(self.native, 'call', side_effect=lost):
            with self.assertRaises(vpn.Refused):
                self.call('connect', self.call('list')[0]['id'])
        rows = self.call('recoveries')['rows']
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]['available'])
        before = list(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.call('restore', rows[0]['id'])
        self.assertEqual(self.native.mutations, before)
        self.native.emit('Removed', path='/profile/0')
        self.assertEqual(self.call('recoveries')['rows'], [])

    def test_external_edits_are_visible_but_never_offered_as_recovery(self):
        self.call('connect', self.call('list')[0]['id'])
        self.native.entries['/profile/0']['version'] += 1
        rows = self.call('recoveries')['rows']
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]['available'])
        self.native.owner = ':2.99'
        with self.assertRaises(vpn.Refused):
            self.call('recoveries')
        self.native.bus.get_name_owner = lambda _: ':2.99'
        self.assertEqual(self.call('recoveries')['rows'], [])

    def test_recovery_discovery_bounds_history_and_ignores_unsafe_payloads(self):
        with patch('vpn.uuid.uuid4', return_value=SimpleNamespace(hex='f'*32)):
            result = self.call('dns', self.call('list')[0]['id'], {'family': 4, 'servers': ['198.51.100.53']})
        folder = vpn.receipts()
        source = folder/(result['undo'].split(':')[1] + '.json')
        record = json.loads(source.read_text())
        for index in range(129):
            marker = format(index, '032x')
            vpn.save(folder, marker, {**record, 'marker': marker})
        history = self.call('recoveries')
        self.assertFalse(history['complete'])
        self.assertEqual(len(history['rows']), 128)
        self.assertFalse(any(row['available'] for row in history['rows']))
        following = self.call('recoveries', history['next'])
        self.assertTrue(following['complete'])
        self.assertIsNone(following['next'])
        self.assertEqual([row['id'] for row in following['rows'] if row['available']], [result['undo']])
        for cursor in ('../escape', 'f'*33, True, []):
            with self.assertRaises(vpn.Refused):
                self.call('recoveries', cursor)
        for entry in folder.iterdir():
            entry.unlink()
        private = folder/'private'
        private.write_text('synthetic-private-credential')
        (folder/('a'*32 + '.json')).symlink_to(private)
        history = self.call('recoveries')
        self.assertFalse(history['complete'])
        self.assertEqual(history['rows'], [])
        self.assertNotIn('synthetic-private-credential', repr(history))
        folder.chmod(0o755)
        with self.assertRaises(vpn.Refused):
            self.call('recoveries')

    def test_unknown_secret_and_authority_fields_never_dispatch(self):
        value = {'action': 'connect', 'target': self.call('list')[0]['id'], 'value': None}
        for field in ('password', 'command', 'root', 'authorized', 'method'):
            with self.assertRaises(vpn.Refused):
                self.executor.dispatch({**value, field: 'untrusted'}, lambda: False)
        for action in ('GetSecrets', 'Update2', 'shell', 'sudo', 'create'):
            with self.assertRaises(vpn.Refused):
                self.call(action, value['target'])
        with self.assertRaises(vpn.Refused):
            self.call('connect', value['target'], {'password': 'untrusted'})
        self.assertEqual(self.native.mutations, [])

    def test_other_observer_or_unobserved_reference_cannot_mutate(self):
        selected = self.call('list')[0]['id']
        for ref in (selected.replace('b'*32, 'c'*32), 'vpn:' + 'c'*64, 'Office'):
            with self.assertRaises(vpn.Refused):
                self.call('connect', ref)
        self.assertEqual(self.native.mutations, [])

    def test_public_configuration_and_recovery_use_shared_domain_operations(self):
        selected = self.call('list')[0]['id']
        result = self.call('dns', selected, {'family': 4, 'servers': ['198.51.100.53']})
        self.assertEqual(self.native.entries['/profile/0']['settings']['ipv4']['dns-data'], ['198.51.100.53'])
        self.assertEqual(self.call('restore', result['undo'])['status'], 'succeeded')
        self.assertEqual(self.native.entries['/profile/0']['settings']['ipv4']['dns-data'], ['192.0.2.53#dns.example'])

    def test_connections_disconnect_reconnect_and_remove_are_the_same_operations(self):
        selected = self.call('list')[0]['id']
        self.assertEqual(self.call('connect', selected)['status'], 'succeeded')
        self.assertEqual(self.native.mutations[-1][1], 'ActivateConnection')
        token = self.call('disconnect', self.call('list')[0]['id'])['recovery']
        self.assertEqual(self.call('restore', token)['status'], 'succeeded')
        self.call('disconnect', self.call('list')[0]['id'])
        self.assertEqual(self.call('remove', self.call('list')[0]['id'])['status'], 'succeeded')

    def test_cancellation_and_native_denial_leave_no_writes_or_cached_authority(self):
        selected = self.call('list')[0]['id']
        with self.assertRaises(vpn.Refused) as caught:
            self.call('connect', selected, cancelled=lambda: True)
        self.assertEqual(caught.exception.status, 'cancelled')
        self.native.deny = True
        with self.assertRaises(vpn.Refused):
            self.call('connect', selected)
        self.assertEqual(self.native.mutations, [])
        self.assertFalse(self.native.cancelled())
        self.assertEqual(self.native.deadline, float('inf'))

    def test_public_configuration_rejects_private_native_fields_whole(self):
        selected = self.call('list')[0]['id']
        with self.assertRaises(vpn.Refused):
            self.call('dns', selected, {'family': 4, 'servers': ['198.51.100.53'], 'private-key': 'untrusted'})
        self.assertEqual(self.native.mutations, [])

    def test_transport_names_are_fixed_and_sessions_cannot_share_sockets(self):
        # A private path identity check only; no server or native bus starts.
        with tempfile.TemporaryDirectory() as folder, patch('wifi_session.Path', side_effect=lambda path: Path(folder) if path == '/var/tmp' else Path(path)):
            wifi_path = endpoint('a'*32)
            vpn_path = endpoint('a'*32, 'vpn')
            self.assertNotEqual(wifi_path, vpn_path)
            self.assertEqual(vpn_path.parent.stat().st_mode & 0o777, 0o700)
            with self.assertRaises(SessionEnded):
                endpoint('a'*32, '../escape')

    def test_model_contract_preserves_the_native_target_and_ip_family(self):
        selected = self.call('list')[1]['id']
        request = normalize('vpn_openvpn_endpoint', {'profile': selected, 'host': 'VPN.Example', 'port': 443, 'transport': 'tcp'})
        result = self.executor.dispatch(request, lambda: False)
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.native.entries['/profile/1']['settings']['vpn']['data']['remote'], 'vpn.example')
        selected = self.call('list')[1]['id']
        request = normalize('vpn_dns', {'profile': selected, 'family': 'ipv6', 'servers': '2001:db8::53,2001:db8::54'})
        self.executor.dispatch(request, lambda: False)
        self.assertEqual(self.native.entries['/profile/1']['settings']['ipv6']['dns-data'], ['2001:db8::53', '2001:db8::54'])
        self.assertEqual(self.native.entries['/profile/1']['settings']['ipv4']['dns-data'], ['192.0.2.53#dns.example'])

    def test_model_contract_rejects_credentials_extra_fields_and_malformed_ports(self):
        selected = self.call('list')[0]['id']
        for key in ('password', 'private-key', 'token', 'authorization', 'command'):
            with self.assertRaises(vpn.Refused):
                normalize('vpn_connect', {'profile': selected, key: 'private-input'})
        for port in ('1194', True, 0, 65536, 1194.5):
            with self.assertRaises(vpn.Refused):
                normalize('vpn_openvpn_endpoint', {'profile': selected, 'host': 'vpn.example', 'port': port, 'transport': 'udp'})
        for host in ('you@example.com', 'vpn.example\nup /script', 'https://vpn.example', '--script-security'):
            with self.assertRaises(vpn.Refused):
                normalize('vpn_openvpn_endpoint', {'profile': selected, 'host': host, 'port': 1194, 'transport': 'udp'})
        self.assertEqual(self.native.mutations, [])

    def test_private_authentication_uses_the_same_connection_operation_and_revokes_input(self):
        selected = self.call('list')[1]['id']
        values = {'password': 'synthetic-private-input', 'certificate_password': ''}
        request = normalize('vpn_authenticate', {'profile': selected, **values})
        grant = object()
        closed = []
        @contextmanager
        def scoped(native, target, supplied):
            self.assertIs(native, self.native)
            self.assertEqual(target, selected)
            self.assertEqual(supplied, values)
            try:
                yield grant
            finally:
                closed.append(True)
        with patch('vpn_agent.agent', scoped), patch.object(self.native, 'connect',
                side_effect=vpn.Refused('native authentication refused', 'unconfirmed')) as connect:
            with self.assertRaises(vpn.Refused):
                self.executor.dispatch(request, lambda: False)
        connect.assert_called_once_with(selected, credentials=grant)
        self.assertEqual(request['value'], {})
        self.assertEqual(closed, [True])
        self.assertEqual(self.native.deadline, float('inf'))
        for field in values:
            self.assertEqual(schema('vpn_authenticate')['properties'][field]['format'], 'password')

    def test_saved_authentication_requires_only_a_profile_and_uses_the_same_connection(self):
        selected = self.call('list')[1]['id']
        request = normalize('vpn_connect_saved', {'profile': selected})
        self.assertEqual(request, {'action': 'connect-saved', 'target': selected, 'value': None})
        self.assertEqual(set(schema('vpn_connect_saved')['properties']), {'profile'})
        grant, closed = object(), []
        @contextmanager
        def scoped(native, target):
            self.assertIs(native, self.native)
            self.assertEqual(target, selected)
            try:
                yield grant
            finally:
                closed.append(True)
        with patch('vpn_saved.saved_agent', scoped), patch.object(self.native, 'connect',
                side_effect=vpn.Refused('native activation refused')) as connect:
            with self.assertRaises(vpn.Refused):
                self.executor.dispatch(request, lambda: False)
        connect.assert_called_once_with(selected, credentials=grant)
        self.assertEqual(closed, [True])
        with patch('vpn_saved.saved_agent', side_effect=AssertionError('invalid proposal queried the keyring')):
            with self.assertRaises(vpn.Refused):
                self.call('check', value={'name': 'vpn_connect_saved', 'arguments': {'profile': selected}})
            with self.assertRaises(vpn.Refused):
                self.call('connect-saved', selected, {'password': 'private'})

    def test_model_contract_rejects_protocol_mismatch_before_mutation(self):
        selected = self.call('list')[0]['id']
        request = normalize('vpn_openvpn_endpoint', {'profile': selected, 'host': 'vpn.example', 'port': 1194, 'transport': 'udp'})
        with self.assertRaises(vpn.Refused):
            self.executor.dispatch(request, lambda: False)
        self.assertEqual(self.native.mutations, [])

    def test_model_schema_cannot_offer_private_or_unbounded_inputs(self):
        fields = schema('vpn_openvpn_endpoint')['properties']
        self.assertEqual(set(fields), {'profile', 'host', 'port', 'transport'})
        self.assertEqual(fields['port']['type'], 'integer')
        self.assertEqual(fields['port']['maximum'], 65535)
        self.assertFalse(schema('vpn_dns')['additionalProperties'])


if __name__ == '__main__':
    unittest.main()
