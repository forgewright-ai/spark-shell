#!/usr/bin/env python3
"""Credential isolation across native target changes and private agent requests."""
import copy
from contextlib import contextmanager
from pathlib import Path
import sys
import threading
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
from vpn import Refused, OPENVPN, settings_digest
from vpn_agent import Credentials, agent


class Native:
    def __init__(self):
        self.owner = ':1.20'
        self.settings = {'connection': {'uuid': '00000000-1111-2222-3333-444444444444', 'type': 'vpn'},
                         'vpn': {'service-type': OPENVPN, 'data': {'remote': 'vpn.example',
                             'password-flags': '2', 'cert-pass-flags': '1'}}}
        self.generation, self.is_cancelled, self.active = 1, False, None
        self.cancelled = lambda: self.is_cancelled
        self.deadline = float('inf')

    def check(self):
        if self.cancelled():
            raise Refused('cancelled', 'cancelled')

    def selected_activation(self, reference):
        if reference != 'selected':
            raise Refused('stale selection')
        return {'type': 'openvpn'}, self.active

    def binding(self, row):
        return {'owner': self.owner, 'path': '/profile/1', 'uuid': self.settings['connection']['uuid'],
                'digest': settings_digest(self.settings), 'version': self.generation}

    def profile_matches(self, target, unchanged=False):
        self.check()
        if target != self.binding({}) or not unchanged:
            raise Refused('selected profile changed')
        return self.generation, copy.deepcopy(self.settings)


class ScopedCredentials(unittest.TestCase):
    def setUp(self):
        self.native = Native()
        self.values = {'password': 'synthetic-private-password', 'certificate_password': ''}

    def request(self, grant, **overrides):
        if not grant.armed:
            grant.arm(grant.target)
        if self.native.generation == grant.target['version']:
            self.native.generation += 1  # Native activation clears its secret cache.
        arguments = {'sender': self.native.owner, 'connection': copy.deepcopy(self.native.settings),
                     'path': '/profile/1', 'setting': 'vpn', 'hints': [], 'flags': 5}
        arguments.update(overrides)
        return grant.get(**arguments)

    def test_secret_is_only_returned_to_the_selected_native_manager_and_profile(self):
        grant = Credentials(self.native, 'selected', self.values)
        for changes in ({'sender': ':1.21'}, {'path': '/profile/2'}, {'setting': 'wireguard'},
                        {'hints': ['external-secret-name']}, {'flags': 128}, {'flags': 4}, {'flags': 0}):
            with self.subTest(changes=changes), self.assertRaises(Refused) as error:
                self.request(grant, **changes)
            self.assertNotIn(self.values['password'], str(error.exception))
        self.assertEqual(self.request(grant), {'password': self.values['password']})

    def test_applied_connection_cannot_substitute_another_endpoint_with_the_same_uuid(self):
        grant = Credentials(self.native, 'selected', self.values)
        supplied = copy.deepcopy(self.native.settings)
        supplied['vpn']['data']['remote'] = 'changed.example'
        with self.assertRaisesRegex(Refused, 'different connection settings'):
            self.request(grant, connection=supplied)

    def test_native_replacement_and_cancellation_refuse_before_credential_release(self):
        for change in ('revision', 'owner', 'endpoint', 'cancelled'):
            self.native = Native()
            grant = Credentials(self.native, 'selected', self.values)
            if change == 'revision':
                self.native.generation += 2  # Cache clear plus a concurrent secret edit.
            elif change == 'owner':
                self.native.owner = ':1.21'
            elif change == 'endpoint':
                self.native.settings['vpn']['data']['remote'] = 'changed.example'
            else:
                self.native.is_cancelled = True
            with self.subTest(change=change), self.assertRaises(Refused):
                self.request(grant)

    def test_interactive_request_requires_exactly_the_native_cache_clear_revision(self):
        for delta in (0, 1, 2):
            self.native = Native()
            grant = Credentials(self.native, 'selected', self.values)
            grant.arm(grant.target)
            self.native.generation += delta
            def request():
                return grant.get(self.native.owner, self.native.settings, '/profile/1', 'vpn', [], 5)
            with self.subTest(delta=delta):
                if delta == 1:
                    self.assertEqual(request(), {'password': self.values['password']})
                else:
                    with self.assertRaises(Refused):
                        request()

    def test_close_revokes_a_request_while_native_readback_is_pending(self):
        grant = Credentials(self.native, 'selected', self.values)
        entered, release = threading.Event(), threading.Event()
        original = self.native.profile_matches
        def waiting(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(2))
            return original(*args, **kwargs)
        self.native.profile_matches = waiting
        result = []
        def request():
            try:
                result.append(self.request(grant))
            except Refused:
                result.append('refused')
        worker = threading.Thread(target=request)
        worker.start()
        try:
            self.assertTrue(entered.wait(2))
            grant.close()
        finally:
            release.set()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result, ['refused'])

    def test_close_revokes_a_prepared_reply_before_it_crosses_the_bus(self):
        grant = Credentials(self.native, 'selected', self.values)
        prepared = self.request(grant)
        grant.close()
        sent = []
        with self.assertRaises(Refused):
            grant.deliver(prepared, sent.append)
        self.assertEqual(sent, [])
        self.assertEqual(prepared, {})

    def test_delivery_observation_waits_for_the_native_reply_to_finish(self):
        grant = Credentials(self.native, 'selected', self.values)
        accepted, release, observed = threading.Event(), threading.Event(), threading.Event()
        result = []
        def reply(value):
            accepted.set()
            self.assertTrue(release.wait(2))
        sender = threading.Thread(target=lambda: grant.deliver(self.request(grant), reply))
        reader = threading.Thread(target=lambda: (result.append(grant.delivery_complete()), observed.set()))
        sender.start()
        try:
            self.assertTrue(accepted.wait(2))
            reader.start()
            self.assertFalse(observed.wait(.05))
        finally:
            release.set()
            sender.join(2)
            reader.join(2)
        self.assertEqual(result, [True])

    def test_rejected_password_requires_new_human_input_and_close_revokes_the_grant(self):
        grant = Credentials(self.native, 'selected', self.values)
        self.request(grant, flags=7)
        with self.assertRaisesRegex(Refused, 'fresh human credentials'):
            self.request(grant, flags=7)
        grant.close()
        with self.assertRaises(Refused):
            self.request(grant)
        self.assertEqual(grant._values, {})

    def test_native_secrets_and_server_messages_are_never_adopted(self):
        grant = Credentials(self.native, 'selected', self.values)
        settings = copy.deepcopy(self.native.settings)
        settings['vpn']['secrets'] = {'password': 'untrusted-native-value', 'other': 'untrusted-token'}
        result = self.request(grant, connection=settings, hints=['x-vpn-message:untrusted prompt'])
        self.assertEqual(result, {'password': self.values['password']})

    def test_native_system_storage_and_active_profiles_are_not_silently_changed(self):
        for flag in ('0', '4', 'invalid'):
            self.native.settings['vpn']['data']['password-flags'] = flag
            with self.subTest(flag=flag), self.assertRaisesRegex(Refused, 'agent-owned or not-saved'):
                Credentials(self.native, 'selected', self.values)
        self.native.settings['vpn']['data']['password-flags'] = '2'
        self.native.active = {'state': 2}
        with self.assertRaisesRegex(Refused, 'disconnected'):
            Credentials(self.native, 'selected', self.values)

    def test_incomplete_or_extra_credential_fields_are_refused(self):
        for values in ({'password': 'p'}, {**self.values, 'token': 't'}, ['p']):
            with self.subTest(values=values), self.assertRaisesRegex(Refused, 'complete the private VPN credential form'):
                Credentials(self.native, 'selected', values)

    def test_a_grant_arms_only_its_own_target_while_open(self):
        grant = Credentials(self.native, 'selected', self.values)
        with self.assertRaisesRegex(Refused, 'differs'):
            grant.arm({**grant.target, 'path': '/profile/2'})
        grant.close()
        with self.assertRaisesRegex(Refused, 'differs'):
            grant.arm(grant.target)

    def test_a_rejected_password_is_refused_before_any_native_read(self):
        grant = Credentials(self.native, 'selected', self.values)
        self.request(grant, flags=7)
        reads, actual = [], self.native.profile_matches
        self.native.profile_matches = lambda *args, **kwargs: (reads.append(1), actual(*args, **kwargs))[1]
        with self.assertRaisesRegex(Refused, 'fresh human credentials'):
            self.request(grant, flags=7)
        self.assertEqual(reads, [])

    def test_a_reply_supplied_during_the_native_read_ends_the_grant(self):
        grant = Credentials(self.native, 'selected', self.values)
        actual = self.native.profile_matches
        def concurrent(*args, **kwargs):
            self.native.profile_matches = actual
            self.request(grant, flags=7)  # another request is answered meanwhile
            return actual(*args, **kwargs)
        self.native.profile_matches = concurrent
        with self.assertRaisesRegex(Refused, 'fresh human credentials'):
            self.request(grant, flags=7)

    def test_invalid_private_input_never_selects_or_binds_a_native_profile(self):
        def forbidden(*args):
            raise AssertionError('invalid input reached native selection')
        self.native.selected_activation = forbidden
        for password in ('', 'x'*1025, '\ud800', 'bad\ninput', None):
            with self.subTest(password_type=type(password).__name__), self.assertRaises(Refused):
                Credentials(self.native, 'selected', {'password': password, 'certificate_password': ''})


class AgentEndpoint(unittest.TestCase):
    """Call the production D-Bus endpoint with only its transport replaced."""
    @contextmanager
    def opened(self, removal_failure=False, manager_owner=None):
        self.native, self.workers = Native(), []
        transport = SimpleNamespace(closed=False)
        transport.get_name_owner = lambda name: manager_owner or self.native.owner
        transport.get_object = lambda *args, **kwargs: SimpleNamespace(
            get_dbus_method=lambda *args: lambda *args, **kwargs: None)
        transport.close = lambda: setattr(transport, 'closed', True)
        transport.set_exit_on_disconnect = lambda value: self.assertFalse(value)
        dbus, service = ModuleType('dbus'), ModuleType('dbus.service')
        class Object:
            def __init__(endpoint, bus, path):
                transport.endpoint = endpoint
            def remove_from_connection(endpoint):
                if removal_failure:
                    raise RuntimeError('fixture endpoint removal failed')
        service.Object = Object
        service.method = lambda *args, **kwargs: lambda function: function
        dbus.service, dbus.DBusException = service, Exception
        dbus.SystemBus = lambda private: transport
        dbus.UInt32 = int
        dbus.Dictionary = lambda values, **kwargs: dict(values)
        gi, repository = ModuleType('gi'), ModuleType('gi.repository')
        repository.GLib = SimpleNamespace(idle_add=lambda function: function())
        gi.repository = repository
        real_thread = threading.Thread
        def tracked(*args, **kwargs):
            worker = real_thread(*args, **kwargs)
            self.workers.append(worker)
            return worker
        grant = None
        with patch.dict(sys.modules, {'dbus': dbus, 'dbus.service': service,
                                     'gi': gi, 'gi.repository': repository}), \
                patch('vpn_agent.threading.Thread', tracked):
            try:
                with agent(self.native, 'selected', {'password': 'synthetic-private-password',
                                                    'certificate_password': ''}) as grant:
                    self.grant = grant
                    yield grant, transport.endpoint
            finally:
                self.assertTrue(transport.closed)
                if grant is not None:
                    self.assertTrue(grant.closed)
                    self.assertEqual(grant._values, {})

    def test_failed_endpoint_cleanup_still_closes_bus_and_preserves_original_recovery(self):
        failure = Refused('original native readback failed', 'unconfirmed')
        failure.recovery = 'vpn-connection:' + 'a'*32
        with self.assertRaises(Refused) as caught:
            with self.opened(removal_failure=True):
                raise failure
        self.assertIs(caught.exception, failure)
        self.assertEqual(caught.exception.recovery, 'vpn-connection:' + 'a'*32)
        self.assertIn('original native readback failed', str(caught.exception))
        self.assertIn('cleanup is unconfirmed', str(caught.exception))

    def test_cleanup_after_success_reports_uncertainty_with_the_activation_receipt(self):
        with self.assertRaises(Refused) as caught:
            with self.opened(removal_failure=True) as (grant, _):
                grant.recovery = 'vpn-connection:' + 'b'*32
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(caught.exception.recovery, 'vpn-connection:' + 'b'*32)

    def invoke(self, endpoint, flags=5, path='/profile/1', wait=True):
        if self.grant.armed and self.native.generation == self.grant.target['version']:
            self.native.generation += 1  # The real daemon clears its cache before GetSecrets.
        ready, result = threading.Event(), []
        def reply(value):
            result.append(value)
            ready.set()
        def error(value):
            result.append(type(value).__name__)
            ready.set()
        endpoint.GetSecrets(copy.deepcopy(self.native.settings), path, 'vpn', [], flags,
                            reply, error, sender=self.native.owner)
        if wait:
            self.assertTrue(ready.wait(2))
            for worker in self.workers:
                worker.join(2)
                self.assertFalse(worker.is_alive())
        return ready, result

    def test_only_the_selected_manager_may_cancel_credential_entry(self):
        with self.opened() as (grant, endpoint):
            grant.arm(grant.target)
            with self.assertRaises(Exception) as caught:
                endpoint.CancelGetSecrets('/profile/1', 'vpn', sender=':1.99')
            self.assertEqual(type(caught.exception).__name__, 'NoSecrets')
            self.assertFalse(grant.closed)

    def test_a_replaced_manager_gets_no_credential_agent(self):
        with self.assertRaisesRegex(Refused, 'manager changed before credential entry'):
            with self.opened(manager_owner=':1.99'):
                pass

    def test_noninteractive_reads_cannot_obtain_or_consume_a_human_activation_grant(self):
        with self.opened() as (grant, endpoint):
            self.assertEqual(self.invoke(endpoint)[1], ['NoSecrets'])
            grant.arm(grant.target)
            for flags in (0, 1, 3, 4):
                self.assertEqual(self.invoke(endpoint, flags=flags)[1], ['NoSecrets'])
                self.assertFalse(grant.supplied)
            self.assertEqual(self.invoke(endpoint)[1], [{'vpn': {'secrets': {'password': 'synthetic-private-password'}}}])

    def test_unrelated_native_requests_do_not_exhaust_the_selected_grant(self):
        with self.opened() as (grant, endpoint):
            grant.arm(grant.target)
            for _ in range(6):
                self.assertEqual(self.invoke(endpoint, path='/profile/2')[1], ['NoSecrets'])
            self.assertFalse(grant.supplied)
            self.assertIsInstance(self.invoke(endpoint)[1][0], dict)

    def test_cancellation_and_deadline_win_before_prepared_credentials_are_sent(self):
        for reason in ('native-cancel', 'caller-cancel', 'deadline'):
            with self.subTest(reason=reason), self.opened() as (grant, endpoint):
                grant.arm(grant.target)
                prepared, release = threading.Event(), threading.Event()
                original = grant.get
                def waiting(*args):
                    value = original(*args)
                    prepared.set()
                    self.assertTrue(release.wait(2))
                    return value
                grant.get = waiting
                ready, result = self.invoke(endpoint, wait=False)
                try:
                    self.assertTrue(prepared.wait(2))
                    if reason == 'native-cancel':
                        endpoint.CancelGetSecrets('/profile/1', 'vpn', sender=self.native.owner)
                        self.assertTrue(grant.closed)
                    elif reason == 'caller-cancel':
                        self.native.is_cancelled = True
                    else:
                        self.native.deadline = 0
                finally:
                    release.set()
                self.assertTrue(ready.wait(2))
                for worker in self.workers:
                    worker.join(2)
                self.assertEqual(result, ['NoSecrets'])


if __name__ == '__main__':
    unittest.main()
