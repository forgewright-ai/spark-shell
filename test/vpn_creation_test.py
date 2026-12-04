#!/usr/bin/env python3
"""Creation recovery never follows a reused identity or a later editor's work."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO/'lib'), str(REPO/'test')]
from vpn_connections_test import NativeConnections
from vpn_creation import load, recover
from vpn import Refused, save


class Recovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.native = NativeConnections()
        self.addCleanup(self.native.observer.close)
        row = self.native.snapshot()[0]
        self.token = 'vpn-created:' + 'c'*32
        self.record = {'version': 1, 'action': 'create', 'phase': 'created', 'dispatching': True,
            'bus': self.native.bus_id, 'owner': self.native.owner, 'uuid': row['uuid'], 'type': row['type'],
            'path': row['path'], 'target': self.native.binding(row)}
        self.save()

    def save(self):
        save(self.folder, self.token.split(':')[1], self.record)

    def test_interrupted_final_removal_receipt_remains_discoverable(self):
        from vpn_recovery import discover
        def interrupted(folder, token, record):
            if record['phase'] == 'removed':
                raise OSError('fixture interrupted final receipt')
            save(folder, token, record)
        with patch('vpn_creation.save', side_effect=interrupted), self.assertRaises(Refused):
            recover(self.native, self.token, self.folder)
        rows = discover(self.native, self.folder)['rows']
        self.assertEqual([(row['id'], row['available']) for row in rows], [(self.token, True)])
        count = len(self.native.mutations)
        self.assertEqual(recover(self.native, self.token, self.folder)['status'], 'succeeded')
        self.assertEqual(len(self.native.mutations), count)
        self.assertEqual(discover(self.native, self.folder)['rows'], [])

    def test_edit_during_final_activation_read_is_preserved(self):
        calls = 0
        active = self.native.active
        def edit():
            nonlocal calls
            calls += 1
            if calls == 2:
                entry = self.native.entries[self.record['path']]
                entry['version'] += 1
                entry['settings']['connection']['id'] = 'native editor'
            return active()
        with patch.object(self.native, 'active', edit), self.assertRaises(Refused):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)
        self.assertEqual(self.native.entries[self.record['path']]['settings']['connection']['id'], 'native editor')

    def test_replacement_or_native_restart_refuses_removal(self):
        self.native.emit('Removed', path=self.record['path'])
        with self.assertRaises(Refused):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)
        self.native.bus_id = 'e'*32
        with self.assertRaises(Refused):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)

    def test_unacknowledged_creation_never_adopts_matching_uuid(self):
        self.record.update(phase='pending', path=None, target=None)
        self.save()
        with self.assertRaises(Refused):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)

    def test_failed_readback_never_claims_success_and_permission_denial_is_final(self):
        for flag in ('noop', 'deny', 'unreadable'):
            with self.subTest(flag=flag), patch.object(self.native, flag, True), self.assertRaises(Refused):
                recover(self.native, self.token, self.folder)
            self.assertIn(self.record['path'], self.native.entries)

    def test_a_receipt_naming_another_profile_never_removes_it(self):
        self.record['path'] = '/profile/1'
        self.save()
        with self.assertRaisesRegex(Refused, 'creation receipt is unavailable'):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)
        self.assertIn('/profile/1', self.native.entries)

    def test_removal_waits_for_live_observation(self):
        observer, self.native.observer = self.native.observer, None
        self.addCleanup(setattr, self.native, 'observer', observer)
        with self.assertRaisesRegex(Refused, 'manager ended; preserve its current profiles'):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)

    def test_a_change_observed_during_the_activation_read_refuses_removal(self):
        active = self.native.active
        def changed():
            self.native.activations.append({'path': '/active/other', 'profile': '/profile/1', 'state': 2,
                                            'devices': ['/device/other']})
            self.native.emit('PropertiesChanged', 'org.freedesktop.NetworkManager',
                             {'ActiveConnections': [a['path'] for a in self.native.activations]}, [])
            return active()
        with patch.object(self.native, 'active', changed), self.assertRaisesRegex(Refused, 'state changed during recovery'):
            recover(self.native, self.token, self.folder)
        self.assertFalse(self.native.mutations)

    def test_a_cancellation_before_dispatch_leaves_no_creation_to_undo(self):
        import os, pwd
        from types import SimpleNamespace
        import vpn_creation
        flags = SimpleNamespace(ALL='private', NO_SECRETS='public')
        public = {'connection': {'uuid': '12345678-1234-4234-8234-123456789abc', 'type': 'wireguard', 'autoconnect': False,
                                 'permissions': ['user:' + pwd.getpwuid(os.getuid()).pw_name + ':']}}
        connection = SimpleNamespace(verify=lambda: None, verify_secrets=lambda: None, to_dbus=lambda flag: flag)
        folder = self.folder/'create'
        def cancel_after(folder, token, record):
            save(folder, token, record)
            self.native.cancelled = lambda: True
        with patch.dict('sys.modules', {'gi.repository': SimpleNamespace(GLib=None, NM=SimpleNamespace(ConnectionSerializationFlags=flags))}), \
                patch.object(vpn_creation, 'dbus_value', lambda value, _: {} if value == 'private' else public), \
                patch.object(vpn_creation, 'save', cancel_after), self.assertRaises(Refused) as caught:
            vpn_creation.create(self.native, connection, folder)
        self.assertEqual(caught.exception.status, 'cancelled')
        self.assertIsNone(getattr(caught.exception, 'recovery', None))
        self.assertEqual(list(folder.iterdir()), [])
        self.assertFalse(self.native.mutations)

    def test_public_receipts_are_strict_and_contain_no_credentials(self):
        text = (self.folder/('c'*32 + '.json')).read_text()
        self.assertNotIn('synthetic-private-credential', text)
        self.assertNotIn('/private/client.key', text)
        self.record['version'] = True
        self.save()
        with self.assertRaises(Refused):
            load(self.folder, self.token)


if __name__ == '__main__':
    unittest.main()
