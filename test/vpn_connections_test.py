#!/usr/bin/env python3
"""VPN lifecycle dispatch and readback stay attached to the selected objects."""
import copy
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'test'))
from vpn_test import Native, vpn
sys.path.insert(0, str(REPO/'lib'))
from vpn_connections import Connections


class NativeConnections(Native, Connections):
    def __init__(self):
        super().__init__()
        self.dbus.ObjectPath = str
        self.primary = '/active/base'
        self.activations = [{'path': self.primary, 'profile': '/profile/base', 'state': 2, 'devices': ['/device/base']}]
        self.devices = {'/device/base': 'eth0'}
        self.replace_after_disconnect = False
        self.reuse_path_after_disconnect = False
        self.change_during_readback = False
        self.sequence = 0
        for index, entry in enumerate(self.entries.values()):
            entry['settings']['connection']['interface-name'] = 'arc-vpn' + str(index)

    def call(self, path, interface, method, *args):
        self.check()
        if method == 'Get':
            group, key = args
            if key == 'PrimaryConnection':
                return self.primary
            if key == 'SpecificObject':
                return '/active/base'
            if key == 'Interface':
                return self.devices[path]
            if key in ('Ip4Config', 'Ip6Config'):
                return '/ip/4' if key == 'Ip4Config' else '/'
            if key == 'AddressData':
                if self.change_during_readback:
                    self.change_during_readback = False
                    self.activations[-1]['devices'] = ['/device/other']
                return [{'address': '192.0.2.10', 'prefix': 24}]
            if key == 'RouteData':
                return [{'dest': '192.0.2.0', 'prefix': 24, 'next-hop': '0.0.0.0'}]
        if method == 'GetDevices':
            return list(self.devices)
        if method not in ('ActivateConnection', 'DeactivateConnection', 'Delete'):
            return super().call(path, interface, method, *args)
        if self.deny:
            raise vpn.Refused('native permission denied')
        self.dispatched = True
        self.mutations.append((path, method, args))
        if self.noop:
            return '/active/noop'
        if method == 'ActivateConnection':
            profile, device, base = args
            self.entries[profile]['version'] += 1
            self.sequence += 1
            active = '/active/vpn' + str(self.sequence)
            self.activations.append({'path': active, 'profile': profile, 'state': 2, 'devices': ['/device/vpn']})
            self.emit('PropertiesChanged', vpn.NM, {'ActiveConnections': [a['path'] for a in self.activations]}, [])
            return active
        if method == 'DeactivateConnection':
            active = next(a for a in self.activations if a['path'] == args[0])
            self.activations.remove(active)
            self.emit('PropertiesChanged', vpn.NM, {'ActiveConnections': [a['path'] for a in self.activations]}, [])
            if self.reuse_path_after_disconnect:
                self.activations.append({**active, 'profile': '/profile/1'})
                self.emit('PropertiesChanged', vpn.NM, {'ActiveConnections': [a['path'] for a in self.activations]}, [])
            if self.replace_after_disconnect:
                self.activations.append({**active, 'path': '/active/replacement'})
                self.emit('PropertiesChanged', vpn.NM, {'ActiveConnections': [a['path'] for a in self.activations]}, [])
        else:
            del self.entries[path]
            self.emit('Removed', path=path)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, XDG_STATE_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.native = NativeConnections()
        self.addCleanup(self.native.observer.close)

    def selected(self, index=0):
        return self.native.snapshot()[index]['id']

    def test_wireguard_and_openvpn_connect_the_exact_duplicate_named_profile(self):
        first, second = self.selected(0), self.selected(1)
        self.assertEqual(self.native.connect(second)['status'], 'succeeded')
        self.assertEqual(self.native.mutations[-1], (vpn.ROOT, 'ActivateConnection', ('/profile/1', '/', '/active/base')))
        self.assertEqual(self.native.connect(first)['status'], 'succeeded')
        self.assertEqual(self.native.mutations[-1], (vpn.ROOT, 'ActivateConnection', ('/profile/0', '/', '/')))
        self.assertEqual(self.native.activations[0]['path'], '/active/base')

    def private_activation(self, extra_edit=False):
        from vpn_agent import Credentials
        entry = self.native.entries['/profile/1']
        entry['settings']['vpn']['data']['password-flags'] = '2'
        selected = self.selected(1)
        grant = Credentials(self.native, selected, {'password': 'synthetic-private-password', 'certificate_password': ''})
        original = self.native.call
        sent = []
        def native_call(path, interface, method, *args):
            if method == 'ActivateConnection':
                self.assertTrue(grant.armed, 'only the final native dispatch arms the grant')
            result = original(path, interface, method, *args)
            if method == 'ActivateConnection':
                public = self.native.profile('/profile/1')[1]
                secret = grant.get(self.native.owner, public, '/profile/1', 'vpn', [], 5)
                grant.deliver(secret, lambda value: sent.append(dict(value)))
                entry['version'] += 1 + int(extra_edit)
            return result
        with patch.object(self.native, 'call', native_call):
            result = self.native.connect(selected, credentials=grant)
        self.assertEqual(sent, [{'password': 'synthetic-private-password'}])
        self.assertTrue(grant.delivered)
        grant.close()
        return result

    def test_private_activation_accounts_only_for_its_delivered_native_secret_update(self):
        result = self.private_activation()
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.native.restore_connection(result['recovery'])['status'], 'succeeded')

    def test_an_extra_secret_edit_cannot_become_private_activation_recovery_state(self):
        with self.assertRaisesRegex(vpn.Refused, 'profile changed'):
            self.private_activation(extra_edit=True)
        self.assertEqual([call[1] for call in self.native.mutations], ['ActivateConnection'])

    def test_private_reply_is_recoverable_after_interruption_and_provider_restart(self):
        from vpn_connections import load
        class Interrupted(BaseException):
            pass
        wait = self.native.wait_connected
        def interrupted(*args, **kwargs):
            wait(*args, **kwargs)
            raise Interrupted()
        with patch.object(self.native, 'wait_connected', interrupted), self.assertRaises(Interrupted):
            self.private_activation()
        file = next(vpn.receipts().glob('*.json'))
        token = 'vpn-connection:' + file.stem
        record = load(vpn.receipts(), token)
        self.assertEqual(record['phase'], 'connecting')
        self.assertTrue(record['credential_reply'])
        self.assertNotIn('synthetic-private-password', file.read_text())
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, 'd'*32)
        self.addCleanup(self.native.observer.close)
        self.assertTrue(self.native.connection_recovery_available(record))
        # Neither missing delivery evidence nor an additional secret-only edit
        # can explain the authenticated activation's second native revision.
        for changed in (False, True):
            uncertain = dict(record)
            if changed:
                self.native.entries['/profile/1']['version'] += 1
            else:
                uncertain.pop('credential_reply')
            self.assertFalse(self.native.connection_recovery_available(uncertain))
            if changed:
                self.native.entries['/profile/1']['version'] -= 1
        self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')
        self.assertEqual([call[1] for call in self.native.mutations], ['ActivateConnection', 'DeactivateConnection'])

    def test_a_credential_grant_for_another_profile_refuses_before_native_dispatch(self):
        from vpn_agent import Credentials
        self.native.entries['/profile/1']['settings']['vpn']['data']['password-flags'] = '2'
        grant = Credentials(self.native, self.selected(1), {'password': 'synthetic-private-password', 'certificate_password': ''})
        with self.assertRaisesRegex(vpn.Refused, 'credential target'):
            self.native.connect(self.selected(0), credentials=grant)
        self.assertFalse(grant.armed)
        self.assertEqual(self.native.mutations, [])

    def test_rejected_private_authentication_can_recover_its_pending_activation(self):
        from vpn_connections import load
        def reject(activation):
            self.native.activations[-1]['state'] = 1
            raise vpn.Refused('authentication rejected', 'unconfirmed')
        with patch.object(self.native, 'ip_configuration', reject), self.assertRaises(vpn.Refused) as caught:
            self.private_activation()
        token = caught.exception.recovery
        record = load(vpn.receipts(), token)
        self.assertTrue(record['credential_reply'])
        self.assertTrue(self.native.connection_recovery_available(record))
        self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')
        self.assertEqual(self.native.activations,
            [{'path': '/active/base', 'profile': '/profile/base', 'state': 2, 'devices': ['/device/base']}])

    def test_disconnection_leaves_a_later_activation_of_the_same_profile_alone(self):
        self.native.connect(self.selected())
        selected = self.selected()
        self.native.replace_after_disconnect = True
        result = self.native.disconnect(selected)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(self.native.activations[-1]['path'], '/active/replacement')
        self.assertEqual(self.native.mutations[-1], (vpn.ROOT, 'DeactivateConnection', ('/active/vpn1',)))

    def test_disconnection_and_repeated_disconnection_use_observed_state(self):
        self.native.connect(self.selected())
        self.assertEqual(self.native.disconnect(self.selected())['status'], 'succeeded')
        count = len(self.native.mutations)
        self.assertEqual(self.native.disconnect(self.selected())['status'], 'succeeded')
        self.assertEqual(len(self.native.mutations), count)
        self.assertEqual([a['path'] for a in self.native.activations], ['/active/base'])

    def test_remove_refuses_active_profiles_and_never_removes_an_equal_name(self):
        self.native.connect(self.selected())
        with self.assertRaises(vpn.Refused):
            self.native.remove(self.selected())
        before = copy.deepcopy(self.native.entries['/profile/0'])
        self.assertEqual(self.native.remove(self.selected(1))['status'], 'succeeded')
        self.assertEqual(self.native.entries['/profile/0'], before)
        self.assertIn('/profile/2', self.native.entries)
        self.assertNotIn('/profile/1', self.native.entries)

    def test_agent_registration_precedes_current_target_validation(self):
        ended = []
        @contextmanager
        def agent():
            self.native.entries['/profile/0']['version'] += 1
            self.native.entries['/profile/0']['settings']['connection']['id'] = 'edited during registration'
            try:
                yield
            finally:
                ended.append(True)
        for method in (self.native.connect, self.native.remove):
            selected = self.selected()
            with self.subTest(method=method.__name__), patch.object(vpn, 'terminal_authentication', agent):
                with self.assertRaisesRegex(vpn.Refused, 'stale'):
                    method(selected)
            self.assertFalse(self.native.mutations)
            self.assertFalse(list(Path(self.temp.name).rglob('*.json')))
        self.assertEqual(ended, [True, True])

    def test_cancellation_during_agent_registration_never_dispatches(self):
        selected = self.selected()
        @contextmanager
        def agent():
            self.native.cancelled = lambda: True
            yield
        with patch.object(vpn, 'terminal_authentication', agent):
            with self.assertRaises(vpn.Refused) as caught:
                self.native.remove(selected)
        self.assertEqual(caught.exception.status, 'cancelled')
        self.assertFalse(self.native.mutations)

    def test_stale_replaced_and_ambiguous_activations_never_dispatch(self):
        selected = self.selected()
        self.native.emit('Removed', path='/profile/0')
        with self.assertRaises(vpn.Refused):
            self.native.connect(selected)
        self.native.activations.extend([{'path': '/active/' + str(i), 'profile': '/profile/0', 'state': 2, 'devices': []} for i in (1, 2)])
        with self.assertRaises(vpn.Refused):
            self.native.disconnect(self.selected())
        self.assertEqual(self.native.mutations, [])

    def test_wireguard_never_takes_an_existing_native_interface(self):
        self.native.devices['/device/other'] = 'arc-vpn0'
        with self.assertRaisesRegex(vpn.Refused, 'already exists'):
            self.native.connect(self.selected())
        self.assertEqual(self.native.mutations, [])

    def test_openvpn_waits_for_native_tunnel_cleanup_without_reusing_it(self):
        self.native.entries['/profile/1']['settings']['vpn']['data']['dev'] = 'arc-ovpn'
        self.native.devices['/device/closing'] = 'arc-ovpn'
        call, reads = self.native.call, []
        def cleanup(path, interface, method, *args):
            if method == 'GetDevices':
                reads.append(method)
                if len(reads) == 3:
                    self.native.devices.pop('/device/closing')
            return call(path, interface, method, *args)
        with patch.object(self.native, 'call', side_effect=cleanup):
            result = self.native.connect(self.selected(1))
        self.assertEqual(result['status'], 'succeeded')
        self.assertGreaterEqual(len(reads), 3)
        self.assertEqual(len(self.native.mutations), 1)

    def test_openvpn_preserves_an_occupied_interface_at_the_deadline(self):
        self.native.entries['/profile/1']['settings']['vpn']['data']['dev'] = 'arc-ovpn'
        self.native.devices['/device/external'] = 'arc-ovpn'
        selected = self.selected(1)
        self.native.deadline = time.monotonic() + .05
        with self.assertRaises(vpn.Refused):
            self.native.connect(selected)
        self.assertEqual(self.native.mutations, [])
        self.assertEqual(self.native.devices['/device/external'], 'arc-ovpn')

    def test_disappearing_interface_readback_retries_only_after_confirmed_removal(self):
        self.native.entries['/profile/1']['settings']['vpn']['data']['dev'] = 'arc-ovpn'
        call = self.native.call
        for disappear in (False, True):
            with self.subTest(disappear=disappear):
                self.native.devices['/device/closing'] = 'arc-ovpn'
                def unavailable(path, interface, method, *args):
                    if method == 'Get' and path == '/device/closing':
                        if disappear:
                            self.native.devices.pop(path)
                        raise vpn.Refused('native interface unavailable', 'unconfirmed')
                    return call(path, interface, method, *args)
                with patch.object(self.native, 'call', side_effect=unavailable):
                    if disappear:
                        self.assertEqual(self.native.connect(self.selected(1))['status'], 'succeeded')
                    else:
                        with self.assertRaises(vpn.Refused):
                            self.native.connect(self.selected(1))
                        self.assertEqual(self.native.mutations, [])

    def test_profile_edit_during_base_revalidation_refuses_before_activation(self):
        base_connection = self.native.base_connection
        count = [0]
        def edited():
            count[0] += 1
            if count[0] == 2:
                entry = self.native.entries['/profile/0']
                entry['settings']['wireguard']['peers'][0]['endpoint'] = 'external.example:5555'
                entry['version'] += 1
            return base_connection()
        with patch.object(self.native, 'base_connection', side_effect=edited), self.assertRaises(vpn.Refused):
            self.native.connect(self.selected())
        self.assertEqual(self.native.mutations, [])
        self.assertEqual(self.native.entries['/profile/0']['settings']['wireguard']['peers'][0]['endpoint'], 'external.example:5555')

    def test_permission_denial_and_cancel_before_dispatch_leave_native_state_alone(self):
        selected = self.selected()
        self.native.deny = True
        with self.assertRaises(vpn.Refused):
            self.native.connect(selected)
        self.native.deny = False
        self.native.cancelled = lambda: True
        with self.assertRaises(vpn.Refused):
            self.native.remove(selected)
        self.assertEqual(self.native.mutations, [])

    def test_failed_remove_readback_is_unconfirmed_and_retains_its_receipt(self):
        self.native.noop = True
        with self.assertRaises(vpn.Refused) as caught:
            self.native.remove(self.selected())
        self.assertEqual(caught.exception.status, 'unconfirmed')
        token = caught.exception.recovery
        record = json.loads((vpn.receipts()/(token.split(':')[1] + '.json')).read_text())
        self.assertTrue(record['dispatching'])
        self.assertEqual(record['phase'], 'pending')
        self.assertEqual(len(self.native.entries), 3)

    def test_activation_waits_for_delayed_native_ip_property_readback(self):
        readback = self.native.ip_configuration
        count = [0]
        def delayed(path):
            count[0] += 1
            return {} if count[0] < 3 else readback(path)
        with patch.object(self.native, 'ip_configuration', side_effect=delayed):
            result = self.native.connect(self.selected())
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(count[0], 3)

    def test_connect_recovery_ends_only_its_original_activation_and_is_idempotent(self):
        result = self.native.connect(self.selected())
        self.assertEqual(self.native.restore_connection(result['recovery'])['status'], 'succeeded')
        count = len(self.native.mutations)
        self.assertEqual(self.native.restore_connection(result['recovery'])['status'], 'succeeded')
        self.assertEqual(len(self.native.mutations), count)
        self.assertEqual([a['path'] for a in self.native.activations], ['/active/base'])

    def test_connect_recovery_preserves_reactivation_and_concurrent_profile_changes(self):
        result = self.native.connect(self.selected())
        self.native.entries['/profile/0']['version'] += 1
        with self.assertRaises(vpn.Refused):
            self.native.restore_connection(result['recovery'])
        self.assertEqual(self.native.activations[-1]['path'], '/active/vpn1')
        self.native.activations[-1]['path'] = '/active/replacement'
        self.assertEqual(self.native.restore_connection(result['recovery'])['status'], 'partial')
        self.assertEqual(self.native.activations[-1]['path'], '/active/replacement')

    def test_connect_recovery_after_provider_restart_keeps_native_target_binding(self):
        result = self.native.connect(self.selected())
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, 'd' * 32)
        self.addCleanup(self.native.observer.close)
        self.assertEqual(self.native.restore_connection(result['recovery'])['status'], 'succeeded')

    def test_unacknowledged_activation_is_never_adopted_by_profile_name_or_uuid(self):
        call = self.native.call
        def lost_reply(path, interface, method, *args):
            result = call(path, interface, method, *args)
            if method == 'ActivateConnection':
                raise vpn.Refused('reply lost', 'unconfirmed')
            return result
        with patch.object(self.native, 'call', side_effect=lost_reply), self.assertRaises(vpn.Refused) as caught:
            self.native.connect(self.selected())
        count = len(self.native.mutations)
        with self.assertRaisesRegex(vpn.Refused, 'not acknowledged'):
            self.native.restore_connection(caught.exception.recovery)
        self.assertEqual(len(self.native.mutations), count)
        self.assertEqual(self.native.activations[-1]['path'], '/active/vpn1')

    def test_pending_activation_cannot_claim_an_external_secret_revision(self):
        call = self.native.call
        def pending(path, interface, method, *args):
            value = call(path, interface, method, *args)
            if method == 'ActivateConnection':
                self.native.entries[args[0]]['version'] -= 1  # native secret retrieval is still pending
                self.native.activations[-1]['state'] = 1
            return value
        with patch.object(self.native, 'call', side_effect=pending), patch.object(self.native, 'wait_connected',
            side_effect=vpn.Refused('cancelled during authentication', 'unconfirmed')):
            with self.assertRaises(vpn.Refused) as caught:
                self.native.connect(self.selected())
        self.native.entries['/profile/0']['version'] += 1  # a separate credential editor
        count = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore_connection(caught.exception.recovery)
        self.assertEqual(len(self.native.mutations), count)

    def test_interrupted_connect_recovery_verifies_the_original_activation_absence(self):
        result = self.native.connect(self.selected())
        call = self.native.call
        def lost_reply(path, interface, method, *args):
            value = call(path, interface, method, *args)
            if method == 'DeactivateConnection':
                raise vpn.Refused('reply lost', 'unconfirmed')
            return value
        with patch.object(self.native, 'call', side_effect=lost_reply), self.assertRaises(vpn.Refused) as caught:
            self.native.restore_connection(result['recovery'])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        count = len(self.native.mutations)
        self.assertEqual(self.native.restore_connection(result['recovery'])['status'], 'succeeded')
        self.assertEqual(len(self.native.mutations), count)

    def test_receipt_cannot_redirect_its_saved_activation_path(self):
        result = self.native.connect(self.selected())
        path = vpn.receipts()/(result['recovery'].split(':')[1] + '.json')
        record = json.loads(path.read_text())
        record['activation'] = '/active/base'
        path.write_text(json.dumps(record))
        count = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore_connection(result['recovery'])
        self.assertEqual(len(self.native.mutations), count)

    def tamper(self, token, change):
        path = vpn.receipts()/(token.split(':')[1] + '.json')
        record = json.loads(path.read_text())
        change(record)
        path.write_text(json.dumps(record))

    def refused(self, pattern, token):
        count = len(self.native.mutations)
        with self.assertRaisesRegex(vpn.Refused, pattern):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)

    def bump(self, path):
        """The native manager drops and re-adds an activation at the same path."""
        paths = [a['path'] for a in self.native.activations]
        self.native.emit('PropertiesChanged', vpn.NM, {'ActiveConnections': [p for p in paths if p != path]}, [])
        self.native.emit('PropertiesChanged', vpn.NM, {'ActiveConnections': paths}, [])

    def test_tampered_receipts_are_refused_before_any_native_change(self):
        def base(record):
            del record['base']['lifetime']
        for index, change in ((0, lambda r: r.update(activation_lifetime='later')),
                              (0, lambda r: r.update(credential_reply='yes')), (1, base)):
            with self.subTest(index=index):
                self.setUp()
                token = self.native.connect(self.selected(index))['recovery']
                self.tamper(token, change)
                self.refused('connection receipt is invalid', token)

    def restarted(self):
        """A new provider bound to a restarted native manager."""
        self.native.owner = self.native.current_owner = ':1.99'

    def test_recovery_after_the_manager_restarts_preserves_connections(self):
        token = self.native.connect(self.selected())['recovery']
        self.restarted()
        self.refused('manager ended; recovery preserves current connections', token)

    def test_a_binding_from_before_a_manager_restart_is_refused(self):
        target = self.native.binding(self.native.snapshot()[0])
        self.restarted()
        with self.assertRaisesRegex(vpn.Refused, 'manager ended; refresh the profiles'):
            self.native.profile_matches(target)

    def test_a_closed_credential_grant_never_dispatches(self):
        target = self.native.binding(self.native.snapshot()[0])
        with self.assertRaisesRegex(vpn.Refused, 'differs from the authorized credential target'):
            self.native.connect(self.selected(), credentials=SimpleNamespace(closed=True, target=target))
        self.assertEqual(self.native.mutations, [])

    def test_a_failed_activation_is_reported_at_once(self):
        actual = self.native.call
        def failed(path, interface, method, *args):
            value = actual(path, interface, method, *args)
            if method == 'ActivateConnection':
                self.native.activations[-1]['state'] = 4
            return value
        start = time.monotonic()
        with patch.object(self.native, 'call', failed), self.assertRaisesRegex(vpn.Refused, 'did not reach its active state'):
            self.native.connect(self.selected())
        self.assertLess(time.monotonic() - start, 2)

    def test_an_activation_changed_during_readback_is_unconfirmed(self):
        self.native.change_during_readback = True
        with self.assertRaisesRegex(vpn.Refused, 'activation changed during verification'):
            self.native.connect(self.selected())

    def test_a_path_reused_by_another_profile_after_disconnect_is_unconfirmed(self):
        self.native.connect(self.selected())
        self.native.reuse_path_after_disconnect = True
        with self.assertRaisesRegex(vpn.Refused, 'activation was replaced; its state is unconfirmed'):
            self.native.disconnect(self.selected())

    def test_a_changed_base_connection_is_never_reconnected_over(self):
        token = self.disconnected(1)
        self.native.activations[0]['devices'] = ['/device/other']
        self.refused('original base connection changed', token)

    def test_a_removed_profile_is_never_recreated_from_its_receipt(self):
        token = self.native.remove(self.selected())['recovery']
        self.refused('removed VPN credentials require a new human import', token)

    def test_connect_recovery_refuses_a_used_receipt_or_changed_activation(self):
        for change, pattern in ((lambda: None, 'receipt was already used'),
                                (lambda: self.bump(self.native.activations[-1]['path']), 'original VPN activation was replaced'),
                                (lambda: self.native.activations[-1].update(devices=['/device/other']), 'VPN devices changed')):
            with self.subTest(pattern=pattern):
                self.setUp()
                token = self.native.connect(self.selected())['recovery']
                if pattern == 'receipt was already used':
                    self.tamper(token, lambda r: r.update(phase='recovered'))
                change()
                self.refused(pattern, token)

    def test_connect_recovery_refuses_an_activation_changed_during_its_own_check(self):
        token = self.native.connect(self.selected())['recovery']
        actual = self.native.profile_matches
        def changed(target, unchanged=False):
            value = actual(target, unchanged)
            if unchanged:
                self.native.activations[-1]['state'] = 1
            return value
        with patch.object(self.native, 'profile_matches', changed):
            self.refused('activation changed before recovery', token)

    def test_reconnect_recovery_refuses_a_doubled_or_replaced_activation(self):
        token = self.disconnected()
        with patch.object(self.native, 'wait_connected', side_effect=vpn.Refused('readback interrupted', 'unconfirmed')):
            with self.assertRaises(vpn.Refused):
                self.native.restore_connection(token)
        self.native.activations.append({**self.native.activations[-1], 'path': '/active/other'})
        self.refused('recovering VPN activation ended or changed', token)
        self.setUp()
        token = self.disconnected()
        self.native.restore_connection(token)
        self.bump(self.native.activations[-1]['path'])
        self.refused('recovered VPN activation was replaced', token)

    def disconnected(self, index=0):
        self.native.connect(self.selected(index))
        return self.native.disconnect(self.selected(index))['recovery']

    def test_disconnect_recovery_reconnects_the_original_profile_and_base(self):
        for index in (0, 1):
            token = self.disconnected(index)
            self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')
            self.assertEqual(self.native.mutations[-1], (vpn.ROOT, 'ActivateConnection',
                ('/profile/' + str(index), '/', '/' if index == 0 else '/active/base')))
            count = len(self.native.mutations)
            self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')
            self.assertEqual(len(self.native.mutations), count)

    def test_disconnect_recovery_preserves_external_profile_changes(self):
        token = self.disconnected()
        self.native.entries['/profile/0']['version'] += 1
        count = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_native_dispatch_never_adopts_an_intervening_profile_edit_for_recovery(self):
        for method in ('ActivateConnection', 'DeactivateConnection'):
            with self.subTest(method=method):
                if method == 'DeactivateConnection':
                    self.native.connect(self.selected(1))
                call = self.native.call
                def edited(path, interface, operation, *args):
                    value = call(path, interface, operation, *args)
                    if operation == method:
                        entry = self.native.entries['/profile/1']
                        entry['settings']['vpn']['data']['remote'] = 'external.example'
                        entry['version'] += 1
                    return value
                operation = self.native.connect if method == 'ActivateConnection' else self.native.disconnect
                with patch.object(self.native, 'call', side_effect=edited), self.assertRaises(vpn.Refused) as caught:
                    operation(self.selected(1))
                self.assertEqual(caught.exception.status, 'unconfirmed')
                count = len(self.native.mutations)
                with self.assertRaises(vpn.Refused):
                    self.native.restore_connection(caught.exception.recovery)
                self.assertEqual(len(self.native.mutations), count)
                self.native.disconnect(self.selected(1))

    def test_disconnect_recovery_never_replaces_a_later_activation(self):
        token = self.disconnected()
        self.native.connect(self.selected())
        count = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)
        self.assertEqual(self.native.activations[-1]['path'], '/active/vpn2')

    def test_disconnect_recovery_refuses_base_device_replacement(self):
        token = self.disconnected()
        self.native.emit('DeviceRemoved', '/device/base')
        count = len(self.native.mutations)
        with self.assertRaises(vpn.Refused):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_disconnect_recovery_after_restart_uses_original_native_objects(self):
        token = self.disconnected(1)
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, 'd' * 32)
        self.addCleanup(self.native.observer.close)
        self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')

    def test_interrupted_reconnect_resumes_readback_without_replaying_activation(self):
        token = self.disconnected()
        with patch.object(self.native, 'wait_connected', side_effect=vpn.Refused('readback interrupted', 'unconfirmed')):
            with self.assertRaises(vpn.Refused):
                self.native.restore_connection(token)
        count = len(self.native.mutations)
        self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')
        self.assertEqual(len(self.native.mutations), count)

    def test_interrupted_reconnect_readback_can_resume_after_observer_restart(self):
        token = self.disconnected()
        with patch.object(self.native, 'ip_configuration', side_effect=vpn.Refused('readback interrupted', 'unconfirmed')):
            with self.assertRaises(vpn.Refused):
                self.native.restore_connection(token)
        count = len(self.native.mutations)
        self.native.observer.close()
        self.native.observer = vpn.Lifetime(self.native, 'd' * 32)
        self.addCleanup(self.native.observer.close)
        self.assertEqual(self.native.restore_connection(token)['status'], 'succeeded')
        self.assertEqual(len(self.native.mutations), count)

    def test_lost_reconnect_reply_never_adopts_or_retries_an_activation(self):
        token = self.disconnected()
        call = self.native.call
        def lost(path, interface, method, *args):
            value = call(path, interface, method, *args)
            if method == 'ActivateConnection':
                raise vpn.Refused('reply lost', 'unconfirmed')
            return value
        with patch.object(self.native, 'call', side_effect=lost), self.assertRaises(vpn.Refused):
            self.native.restore_connection(token)
        count = len(self.native.mutations)
        with self.assertRaisesRegex(vpn.Refused, 'not acknowledged'):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_reconnect_refuses_an_interface_appearing_during_preparation(self):
        token = self.disconnected()
        from vpn_connections import save
        def appeared(folder, name, record):
            save(folder, name, record)
            if record['phase'] == 'reconnecting':
                self.native.devices['/device/external'] = 'arc-vpn0'
        count = len(self.native.mutations)
        with patch('vpn_connections.save', side_effect=appeared), self.assertRaisesRegex(vpn.Refused, 'already exists'):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_used_disconnect_receipt_cannot_reconnect_again(self):
        token = self.disconnected()
        self.native.restore_connection(token)
        self.native.disconnect(self.selected())
        count = len(self.native.mutations)
        with self.assertRaisesRegex(vpn.Refused, 'already used'):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)

    def test_disconnect_without_a_base_remains_available_but_cannot_undo_blindly(self):
        self.native.connect(self.selected())
        self.native.primary = '/'
        token = self.native.disconnect(self.selected())['recovery']
        count = len(self.native.mutations)
        with self.assertRaisesRegex(vpn.Refused, 'not recorded'):
            self.native.restore_connection(token)
        self.assertEqual(len(self.native.mutations), count)


if __name__ == '__main__':
    unittest.main()
