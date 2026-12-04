#!/usr/bin/env python3
"""Saved VPN secrets stay private and bound to the exact native selection."""
import copy
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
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


class Guards(unittest.TestCase):
    """Each keyring and helper check refuses on its own, before any secret is read or returned."""
    def keyring(self, owner=':1.5', session=('', '/session/1')):
        reader = saved.Saved(lambda: None, time.monotonic() + 10)
        def call(path, interface, method, *args):
            return owner if method == 'GetNameOwner' else session
        reader.call = call
        dbus = ModuleType('dbus')
        dbus.SessionBus = lambda private: Mock()
        dbus.String = lambda value, variant_level=0: value
        with patch.dict(sys.modules, {'dbus': dbus}), patch.dict(os.environ, {'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/none'}):
            reader.open()
        return reader

    def test_a_keyring_without_a_unique_owner_or_session_is_refused(self):
        self.assertEqual(self.keyring().session, '/session/1')
        with self.assertRaisesRegex(Refused, 'keyring owner is unavailable'):
            self.keyring(owner='org.example')
        for session in (('', '/'), ('x', '/session/1'), ('',)):
            with self.subTest(session=session), self.assertRaisesRegex(Refused, 'keyring session is unavailable'):
                self.keyring(session=session)

    def test_a_malformed_selection_or_changed_item_never_reads_a_secret(self):
        reader, calls = saved.Saved(lambda: None, time.monotonic() + 10), []
        state = {'selection': None, 'attrs': None}
        def call(path, interface, method, *args):
            calls.append(method)
            return copy.deepcopy(state['selection'] if method == 'SearchItems' else state['attrs'])
        reader.call, reader.session = call, '/session/1'
        state['attrs'] = {'connection-uuid': UUID, 'setting-name': 'vpn', 'setting-key': 'password'}
        for selection in ('bad', (['/item/1'],), (['/item/1'], 'x')):
            state['selection'] = selection
            with self.subTest(selection=selection), self.assertRaisesRegex(Refused, 'invalid VPN selection'):
                reader.read(UUID, 'password')
        state['selection'], state['attrs']['setting-name'] = (['/item/1'], []), 'different'
        with self.assertRaisesRegex(Refused, 'credential changed'):
            reader.read(UUID, 'password')
        self.assertNotIn('GetSecret', calls)

    def helper(self, reply, code=0, close=True):
        read, write = os.pipe()
        os.write(write, reply if isinstance(reply, bytes) else json.dumps(reply).encode())
        if close:
            os.close(write)
        else:
            self.addCleanup(os.close, write)
        process = SimpleNamespace(stdin=io.BytesIO(), stdout=os.fdopen(read, 'rb'), returncode=code,
                                  poll=lambda: code, kill=lambda: None, wait=lambda timeout=None: code)
        return patch.object(saved.subprocess, 'Popen', return_value=process)

    def lookup(self):
        return saved.lookup(UUID, {'password': 'password'}, lambda: None, time.monotonic() + 1)

    def test_only_a_bounded_well_formed_helper_reply_is_used(self):
        good = {'password': PRIVATE, 'certificate_password': ''}
        with self.helper({'values': good}):
            self.assertEqual(self.lookup(), good)
        with self.helper(b'x' * 16385, close=False), self.assertRaisesRegex(Refused, 'exceeded its supported size'):
            self.lookup()
        for reply, code in (({'values': good, 'extra': 1}, 0), ({'values': good}, 2)):
            with self.subTest(reply=reply, code=code), self.helper(reply, code), \
                    self.assertRaisesRegex(Refused, 'lookup could not be verified'):
                self.lookup()
        for reply, code in (({'values': {'password': PRIVATE}}, 0), ({'values': {**good, 'password': 1}}, 0),
                            ({'values': good}, 1)):
            with self.subTest(reply=reply, code=code), self.helper(reply, code), \
                    self.assertRaisesRegex(Refused, 'unsupported VPN values'):
                self.lookup()

    def test_helper_diagnostics_are_never_shown(self):
        for message in ('x' * 300, 'bad\nline', 7):
            with self.subTest(message=message), self.helper({'error': message}, 1), \
                    self.assertRaisesRegex(Refused, 'could not supply this VPN credential'):
                self.lookup()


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

    def test_only_a_disconnected_openvpn_profile_reaches_the_keyring(self):
        self.native.active = {'state': 2}
        with self.assertRaisesRegex(Refused, 'disconnected OpenVPN profile'), self.session():
            self.fail('an active VPN reached the keyring')
        self.reader.open.assert_not_called()

    def test_no_saved_credential_never_starts_an_agent(self):
        self.reader.read.return_value = ''
        with self.assertRaisesRegex(Refused, 'no saved credential matches'), self.session():
            self.fail('empty saved credentials were used')
        self.assertIsNone(self.credentials)

    def test_an_agent_for_another_target_receives_nothing(self):
        @contextmanager
        def other(native, reference, values):
            yield SimpleNamespace(target={'path': '/profile/2'})
        values = {field: PRIVATE for field in saved.FIELDS}
        with patch.object(saved, 'lookup', return_value=values), patch.object(saved, 'agent', other), \
                self.assertRaisesRegex(Refused, 'changed after private credential lookup'):
            with saved.saved_agent(self.native, 'selected'):
                self.fail('another target received saved secrets')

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
