#!/usr/bin/env python3
"""Saved VPN secrets stay private and bound to the exact native selection."""
import copy
from contextlib import contextmanager
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'test'))
sys.path.insert(0, str(REPO / 'lib'))
from vpn_agent_test import Native
from vpn_agent import Credentials
from vpn import Refused
import vpn_saved as saved

UUID = '00000000-1111-2222-3333-444444444444'
PRIVATE = 'synthetic-private-password'


class Keyring(unittest.TestCase):
    def setUp(self):
        self.reader = saved.Saved(lambda: None, time.monotonic() + 10)
        self.reader.session = '/session/1'
        self.attrs = {'connection-uuid': UUID, 'setting-name': 'vpn', 'setting-key': 'password'}
        self.selection = (['/item/1'], [])
        self.secret = ('/session/1', b'', PRIVATE.encode(), 'text/plain')
        self.calls = []
        self.effect = lambda method: None
        def call(path, interface, method, *args):
            self.calls.append((path, interface, method, args))
            self.effect(method)
            if method == 'SearchItems':
                self.assertEqual(args, ({'connection-uuid': UUID, 'setting-name': 'vpn', 'setting-key': 'password'},))
                return copy.deepcopy(self.selection)
            if method == 'Get': return dict(self.attrs)
            if method == 'GetSecret': return self.secret
            self.fail('unexpected native operation: ' + method)
        self.reader.call = call

    def test_only_one_exact_native_credential_is_read_and_revalidated(self):
        self.assertEqual(self.reader.read(UUID, 'password'), PRIVATE)
        self.assertEqual([call[2] for call in self.calls], ['SearchItems', 'Get', 'GetSecret', 'Get', 'SearchItems'])
        self.assertFalse(any(PRIVATE in repr(call) for call in self.calls))

    def test_locked_missing_or_duplicate_items_never_release_a_secret(self):
        for selected in (([], []), (['/item/1'], ['/item/2']), ([], ['/item/1']), (['/item/1', '/item/2'], [])):
            self.selection, self.calls = selected, []
            with self.subTest(selected=selected):
                if selected == ([], []): self.assertEqual(self.reader.read(UUID, 'password'), '')
                else:
                    with self.assertRaises(Refused): self.reader.read(UUID, 'password')
            self.assertFalse(any(call[2] == 'GetSecret' for call in self.calls))

    def test_changed_or_disappeared_item_never_releases_the_read_value(self):
        for change in ('attributes', 'removed', 'duplicate', 'locked'):
            self.setUp()
            def effect(method):
                if method != 'GetSecret': return
                if change == 'attributes': self.attrs['setting-name'] = 'different'
                elif change == 'removed': self.selection = ([], [])
                elif change == 'duplicate': self.selection = (['/item/1', '/item/2'], [])
                else: self.selection = ([], ['/item/1'])
            self.effect = effect
            with self.subTest(change=change), self.assertRaises(Refused) as error:
                self.reader.read(UUID, 'password')
            self.assertNotIn(PRIVATE, str(error.exception))

    def test_invalid_secret_reply_is_not_decoded_or_returned(self):
        for value in (('/session/2', b'', PRIVATE.encode(), 'text/plain'),
                      ('/session/1', b'iv', PRIVATE.encode(), 'text/plain'),
                      ('/session/1', b'', b'x' * 1025, 'text/plain'),
                      ('/session/1', b'', b'\xff', 'text/plain'),
                      ('/session/1', b'', PRIVATE.encode(), 'application/octet-stream')):
            self.secret = value
            with self.subTest(content_type=value[3]), self.assertRaises(Refused) as error:
                self.reader.read(UUID, 'password')
            self.assertNotIn(PRIVATE, str(error.exception))

    def test_rpc_is_bounded_owner_bound_and_diagnostics_are_not_exposed(self):
        reader = saved.Saved(lambda: None, time.monotonic() + 10)
        reader.bus, reader.owner = Mock(), ':1.42'
        method = reader.bus.get_object.return_value.get_dbus_method.return_value
        method.return_value = 'public'
        self.assertEqual(reader.call('/item/1', 'interface', 'Read'), 'public')
        reader.bus.get_object.assert_called_once_with(':1.42', '/item/1', introspect=False)
        self.assertTrue(0 < method.call_args.kwargs['timeout'] <= 2)
        method.side_effect = RuntimeError(PRIVATE)
        with self.assertRaises(Refused) as error:
            reader.call('/item/1', 'interface', 'Read')
        self.assertNotIn(PRIVATE, str(error.exception))
        reader.deadline = 0
        reader.bus.reset_mock()
        with self.assertRaises(Refused): reader.call('/item/1', 'interface', 'Read')
        reader.bus.get_object.assert_not_called()


class Scope(unittest.TestCase):
    def setUp(self):
        self.native = Native()
        self.native.settings['vpn']['data']['password-flags'] = '1'
        self.reader = Mock()
        self.reader.read.return_value = PRIVATE
        self.credentials = None

    @contextmanager
    def agent(self, native, reference, values):
        self.credentials = Credentials(native, reference, values)
        try:
            yield self.credentials
        finally:
            self.credentials.close()

    @contextmanager
    def session(self):
        def lookup(uuid, keys, check, deadline):
            self.reader.open()
            try:
                return {field: self.reader.read(uuid, key) if field in keys else '' for field, key in saved.FIELDS.items()}
            finally:
                self.reader.close()
        with patch.object(saved, 'lookup', side_effect=lookup), patch.object(saved, 'agent', self.agent):
            with saved.saved_agent(self.native, 'selected') as credentials:
                yield credentials

    def test_saved_values_are_scoped_to_the_existing_activation_agent(self):
        with self.session() as credentials:
            self.assertEqual(credentials._values, {'password': PRIVATE, 'cert-pass': PRIVATE})
            self.reader.read.assert_any_call(UUID, 'password')
            self.reader.read.assert_any_call(UUID, 'cert-pass')
            self.reader.close.assert_called_once()
        self.assertEqual(credentials._values, {})
        self.assertTrue(credentials.closed)

    def test_not_saved_system_and_not_required_flags_never_query_the_keyring(self):
        for flags in ('0', '2', '3', '4', '5', 'unknown'):
            self.native.settings['vpn']['data'].update({'password-flags': flags, 'cert-pass-flags': flags})
            with self.subTest(flags=flags), self.assertRaises(Refused), self.session():
                self.fail('non-agent-owned credentials were reused')
            self.reader.open.assert_not_called()

    def test_profile_change_or_cancellation_during_lookup_prevents_agent_registration(self):
        for change in ('revision', 'owner', 'endpoint', 'cancelled'):
            self.setUp()
            def read(*_):
                if change == 'revision': self.native.generation += 1
                elif change == 'owner': self.native.owner = ':1.21'
                elif change == 'endpoint': self.native.settings['vpn']['data']['remote'] = 'different.example'
                else: self.native.is_cancelled = True
                return PRIVATE
            self.reader.read.side_effect = read
            with self.subTest(change=change), self.assertRaises(Refused), self.session():
                self.fail('changed profile received saved secrets')
            self.assertIsNone(self.credentials)
            self.reader.close.assert_called()

    def test_lookup_failure_and_missing_credentials_never_start_an_agent(self):
        for error in (Refused('locked'), None):
            self.reader.read.side_effect = error
            self.reader.read.return_value = ''
            with self.subTest(error=error), self.assertRaises(Refused), self.session():
                self.fail('unavailable saved credentials were accepted')
            self.assertIsNone(self.credentials)
            self.reader.close.assert_called()


if __name__ == '__main__':
    unittest.main()
