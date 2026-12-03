#!/usr/bin/env python3
"""VPN public session contract shares operations and refuses hidden authority."""
import os
import json
from pathlib import Path
import sys
import tempfile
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

    def test_discovery_has_exact_session_references_and_no_credentials(self):
        rows = self.call('list')
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({row['id'] for row in rows}), 3)
        self.assertNotIn('synthetic-private-credential', repr(rows))
        self.assertEqual(self.call('show', rows[1]['id'])['path'], '/profile/1')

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
