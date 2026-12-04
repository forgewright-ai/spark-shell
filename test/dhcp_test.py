#!/usr/bin/env python3
"""Native scope preservation, live ownership and guarded dhcpcd recovery."""
from pathlib import Path
import shutil
import json
import os
import stat
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import dhcp as native


class Wire(unittest.TestCase):
    def test_legacy_barrier_retries_dropped_probes_and_preserves_partial_frames(self):
        for command in (b'--listen\n\0', b'dhcpcd\0-n\0eth0\n\0'):
            with self.subTest(command=command):
                client, server = socket.socketpair()
                self.addCleanup(client.close)
                self.addCleanup(server.close)
                received, errors = [], []
                def proxy():
                    try:
                        # Force the interleaving: a read consumes the command
                        # and its first probe; the legacy proxy drops the probe.
                        first = bytearray()
                        while b'--version' not in first:
                            first.extend(server.recv(4096))
                        received.append(bytes(first))
                        received.append(server.recv(4096))
                        # An unrelated listener event is not an acknowledgement.
                        frame = self.block('interface=other0\0reason=BOUND') + self.block('10.1.0')
                        for byte in frame:
                            server.sendall(bytes([byte]))
                    except Exception as exc:
                        errors.append(exc)
                server.settimeout(2)
                worker = threading.Thread(target=proxy)
                worker.start()
                client.settimeout(2)
                client.sendall(command)
                native.legacy_barrier(client, '10.1.0')
                worker.join(timeout=3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(errors, [])
                self.assertEqual(received, [command + b'--version\n\0', b'--version\n\0'])

    def test_legacy_barrier_refuses_replacement_and_invalid_framing(self):
        for response in (self.block('10.3.2'), struct.pack('@N', 1048577),
                         struct.pack('@N', 0), self.block('not an event')):
            with self.subTest(response=response):
                client, server = socket.socketpair()
                self.addCleanup(client.close)
                self.addCleanup(server.close)
                server.sendall(response)
                with self.assertRaises(native.Refused):
                    native.legacy_barrier(client, '10.1.0')

    def test_native_event_alone_cannot_acknowledge_a_legacy_listener(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        server.sendall(self.block('interface=eth0\0reason=BOUND'))
        with self.assertRaisesRegex(native.Refused, 'did not acknowledge'):
            native.legacy_barrier(client, '10.1.0')

    def test_legacy_barrier_is_bounded_when_probes_never_receive_a_reply(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        with patch.object(native.time, 'monotonic', side_effect=[0, 0, 0, 4]), \
                patch.object(native.select, 'select', return_value=([], [], [])), \
                self.assertRaisesRegex(native.Refused, 'did not acknowledge'):
            native.legacy_barrier(client, '10.1.0')
        self.assertEqual(server.recv(4096), b'--version\n\0')

    class Socket:
        def __init__(self, response):
            self.response, self.sent = response, []
        def recv(self, count):
            # Split frames to exercise stream handling, not packet boundaries.
            part = self.response[:min(count, 3)]
            self.response = self.response[len(part):]
            return part
        def sendall(self, value):
            self.sent.append(value)
        def close(self):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.close()

    @staticmethod
    def block(value):
        encoded = value.encode() + b'\0'
        return struct.pack('@N', len(encoded)) + encoded

    def test_native_interface_frames_in_both_supported_protocols(self):
        for version in ('10.1.0', '10.3.2', '10.5.2'):
            with self.subTest(version=version):
                status = struct.pack('@i', 0) if version.startswith('10.5.') else b''
                sock = self.Socket(self.block(version) + status + struct.pack('@N', 1)
                                   + self.block('interface=eth0\0if_up=true\0reason=BOUND'))
                with patch.object(native, 'connect', return_value=(sock, 123)):
                    self.assertEqual(native.query('--getinterfaces'),
                                     (123, [dict(interface='eth0', if_up='true', reason='BOUND')]))
                self.assertEqual(sock.response, b'')
                self.assertEqual(sock.sent, [b'--version\n\0', b'--getinterfaces\0'])

    def test_denied_native_read_is_not_an_empty_success(self):
        sock = self.Socket(self.block('10.5.2') + struct.pack('@i', 1))
        with patch.object(native, 'connect', return_value=(sock, 123)), \
                self.assertRaisesRegex(native.Refused, 'denied permission'):
            native.query('--getinterfaces')

    def test_unknown_protocol_and_truncated_status_are_refused(self):
        for response in (self.block('10.4.1'), self.block('10.5.2') + b'\0'):
            with self.subTest(response=response):
                sock = self.Socket(response)
                with patch.object(native, 'connect', return_value=(sock, 123)), \
                        self.assertRaises(native.Refused):
                    native.query('--getinterfaces')

    def test_denied_control_does_not_claim_rebind(self):
        listener = self.Socket(b'')
        control = self.Socket(self.block('10.3.2'))
        with patch.object(native, 'connect', side_effect=[(listener, 123), (control, 123)]), \
                patch.object(native, 'owner'), patch.object(native, 'revalidate_interface'), \
                patch.object(native, 'revalidate_selection'), \
                patch.object(native, 'legacy_barrier', side_effect=[None, native.Refused('denied permission')]), \
                patch.object(native, 'query', return_value=(123, '10.3.2')), \
                self.assertRaisesRegex(native.Refused, 'denied permission'):
            native.rebind('eth0', 123, {}, {})
        self.assertEqual(control.sent[-1], b'dhcpcd\0-n\0eth0\n\0')
        self.assertEqual(listener.sent, [b'--listen\n\0'])

    def test_an_owner_restarted_after_the_rebind_command_is_not_confirmed(self):
        listener, control = self.Socket(b''), self.Socket(b'')
        with patch.object(native, 'connect', side_effect=[(listener, 123), (control, 123)]), \
                patch.object(native, 'owner'), patch.object(native, 'require_mutation'), \
                patch.object(native, 'revalidate_interface'), patch.object(native, 'revalidate_selection'), \
                patch.object(native, 'permission_result'), \
                patch.object(native, 'protocol', side_effect=['10.5.4', '10.5.5']), \
                patch.object(native, 'query', return_value=(123, '10.5.4')), \
                self.assertRaisesRegex(native.Refused, 'owner changed'):
            native.rebind('eth0', 123, {}, {})
        self.assertEqual(control.sent, [b'dhcpcd\0-n\0eth0\n\0'])

    def test_replacement_during_protocol_handshake_never_receives_rebind(self):
        listener = self.Socket(b'')
        control = self.Socket(self.block('10.3.2'))
        with patch.object(native, 'connect', side_effect=[(listener, 123), (control, 123)]), \
                patch.object(native, 'owner'), \
                patch.object(native, 'legacy_barrier'), \
                patch.object(native, 'query', return_value=(123, '10.3.2')), \
                patch.object(native, 'revalidate_interface', side_effect=native.Refused('interface changed')), \
                self.assertRaisesRegex(native.Refused, 'interface changed'):
            native.rebind('eth0', 123, {}, {})
        self.assertEqual(control.sent, [b'--version\n\0'])

    def test_unsafe_native_writer_is_refused_before_subscription(self):
        for version in ('10.5.2', '10.5.3', '10.5.99'):
            with self.subTest(version=version), patch.object(native, 'owner'), \
                    patch.object(native, 'query', return_value=(123, version)), \
                    patch.object(native, 'connect') as connect, \
                    self.assertRaisesRegex(native.Refused, 'safety update'):
                native.rebind('eth0', 123, {}, {})
            connect.assert_not_called()

    def test_unsafe_build_refuses_apply_preflight_and_restore_before_state_writes(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(native, 'STATE', Path(folder)/'absent'), \
                patch.object(native.os, 'geteuid', return_value=0), \
                patch.object(native, 'query', return_value=(123, '10.5.3')), \
                patch.object(native, 'replace_config') as write, \
                patch.object(native, 'write_record') as record:
            for action, values in (('dns', ['192.0.2.53']), ('restore', [])):
                for check in (False, True):
                    with self.subTest(action=action, check=check), \
                            self.assertRaisesRegex(native.Refused, 'safety update'):
                        native.run(action, 'a'*64, values, check=check)
            self.assertFalse(native.STATE.exists())
            write.assert_not_called()
            record.assert_not_called()

    def test_mutation_gate_keeps_inventory_and_supported_native_owners(self):
        for version in ('10.1.0', '10.3.2', '10.5.3'):
            def query(command):
                return 123, {'--version': version, '--getconfigfile': str(native.CONFIG),
                             '--getinterfaces': [{'interface': 'eth0'}]}[command]
            with self.subTest(version=version), patch.object(native, 'query', query):
                self.assertEqual(native.owner('eth0'), (123, [{'interface': 'eth0'}]))
                if version.startswith('10.5.'):
                    with self.assertRaisesRegex(native.Refused, 'safety update'):
                        native.owner('eth0', 123, mutation=True)
                else:
                    self.assertEqual(native.owner('eth0', 123, mutation=True)[0], 123)


class Config(unittest.TestCase):
    def test_public_field_edits_round_trip_without_native_credentials_or_comments(self):
        secret = 'synthetic-auth-token-only'
        for position in ('global', 'selected', 'other'):
            lines = {'global': '', 'selected': '', 'other': ''}
            lines[position] = 'authtoken 1 realm forever "' + secret + '"\n'
            text = (lines['global'] + 'interface eth0\n' + lines['selected']
                    + '  static ip_address=192.0.2.2/24 # private comment ' + secret + '\n'
                    + 'static routers=192.0.2.1\nmetric 200\n'
                    + 'interface eth1\n' + lines['other'])
            _, old, _, settings = native.section(text, 'eth0')
            for update in (native.changes('address', ['192.0.2.8/24', 'none']), native.changes('auto', []), native.changes('dns', ['192.0.2.53'])):
                with self.subTest(position=position, update=update):
                    new, edits = native.render_edits(old, 'eth0', {**settings, **update})
                    self.assertNotIn(secret, json.dumps(edits))
                    self.assertNotIn('authtoken', json.dumps(edits))
                    self.assertIn('# private comment ' + secret, new)
                    self.assertEqual(native.apply_edits(new, native.invert_edits(edits)), old)
                    self.assertEqual(native.apply_edits(old, edits), new)

    def test_native_edits_and_permission_changes_during_final_guard_are_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'dhcpcd.conf'
            def read():
                return path.read_text(), path.stat()
            for change in ('content', 'permissions'):
                path.write_text('option domain_name_servers\n')
                path.chmod(0o644)
                before, info = read()
                def guard():
                    if change == 'content':
                        path.write_text(before + '# native edit\n')
                    else:
                        path.chmod(0o600)
                with patch.object(native, 'CONFIG', path), patch.object(native, 'read_config', read), \
                        patch.object(native.os, 'fchown'), self.assertRaises(native.Refused):
                    native.replace_config(before, before + 'interface eth0\n', info, guard)
                self.assertEqual(path.read_text(), before + '# native edit\n' if change == 'content' else before)
                self.assertEqual(path.stat().st_mode & 0o777, 0o644 if change == 'content' else 0o600)

    def test_edit_preserves_other_interfaces_comments_and_ipv6(self):
        text = ('# native defaults\noption domain_name_servers\n'
                'interface eth0\n# keep this\nmetric 200\n'
                'static ip_address=192.0.2.2/24\nstatic routers=192.0.2.1\n'
                'static ip6_address=2001:db8::2/64\n'
                'interface wlan0\nmetric 500\n')
        prefix, old, suffix, settings = native.section(text, 'eth0')
        self.assertEqual(settings['ipv4.gateway'], '192.0.2.1')
        new = native.render(old, 'eth0', {**settings, **native.changes('dns', ['192.0.2.53'])})
        self.assertIn('# keep this\nmetric 200\n', new)
        self.assertIn('static ip6_address=2001:db8::2/64\n', new)
        self.assertEqual(prefix + old + suffix, text)
        self.assertTrue(suffix.startswith('interface wlan0\n'))
        auto = native.render(new, 'eth0', native.DEFAULT)
        self.assertNotIn('static ip_address=', auto)
        self.assertIn('static ip6_address=', auto)

    def test_ambiguous_or_special_configuration_is_never_rewritten(self):
        examples = ['profile home\n', 'ssid example\n', 'interface eth*\n',
                    'interface eth0\ninterface eth0\n',
                    'static ip_address=192.0.2.2/24\n',
                    'nohook resolv.conf\n', 'noipv4\n', 'fallback home\n',
                    'interface eth0\nstatic routers=192.0.2.1\n',
                    'interface eth0\nstatic routers=\n',
                    'interface eth0\nstatic domain_name_servers=\n',
                    'interface eth0\nstatic ip_address=192.0.2.2/24\n'
                    'static ip_address=192.0.2.3/24\n']
        for text in examples:
            with self.subTest(text=text), self.assertRaises(native.Refused):
                native.section(text, 'eth0')

    def test_new_section_and_exact_native_round_trip(self):
        text = 'option domain_name_servers\n'
        prefix, old, suffix, settings = native.section(text, 'eth0')
        self.assertEqual(settings, native.DEFAULT)
        self.assertEqual(old, '')
        new = native.render(old, 'eth0', {**settings, **native.changes('address', ['192.0.2.8/24', 'none'])})
        p2, s2, tail, _ = native.section(prefix + new + suffix, 'eth0')
        self.assertEqual(s2, new)
        self.assertEqual(p2 + old + tail, text)

    def test_cached_leases_and_other_interfaces_do_not_prove_ownership(self):
        def query(command):
            return 123, {'--version': '10.3.2', '--getconfigfile': str(native.CONFIG),
                         '--getinterfaces': [{'interface': 'wlan0'}]}[command]
        with patch.object(native, 'query', query), self.assertRaisesRegex(native.Refused, 'does not own'):
            native.owner('eth0')
        with patch.object(native, 'query', query), self.assertRaisesRegex(native.Refused, 'owner or config changed'):
            native.owner('wlan0', 456)

    def test_reconfigure_notice_cannot_confirm_a_new_lease(self):
        row = dict(interface='eth0', if_up='true', reason='RECONFIGURE',
                   new_ip_address='192.0.2.20',
                   new_dhcp_server_identifier='192.0.2.1')
        self.assertFalse(native.live_matches([row], native.DEFAULT))
        row['reason'] = 'BOUND'
        self.assertTrue(native.live_matches([row], native.DEFAULT))

    def test_static_lease_cannot_confirm_automatic_addressing(self):
        row = dict(interface='eth0', if_up='true', reason='STATIC',
                   new_ip_address='192.0.2.8', new_subnet_cidr='24')
        self.assertFalse(native.live_matches([row], native.DEFAULT))
        wanted = {**native.DEFAULT, **native.changes('address', ['192.0.2.8/24', 'none'])}
        self.assertTrue(native.live_matches([row], wanted))
        wanted.update(native.changes('dns', ['192.0.2.53']))
        self.assertFalse(native.live_matches([row], wanted))


class Authority(unittest.TestCase):
    """Only root, for a valid caller, with a root-only undo directory and the caller's own receipts."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.owner = {'uid': 0, 'mode': stat.S_IFDIR | 0o700}
        owner = self.owner
        class State(type(Path())):
            def lstat(self):
                return SimpleNamespace(st_uid=owner['uid'], st_mode=owner['mode'])
        self.state = State(temp.name)
        self.target = dict(boot='a', namespace=1, index='2', incarnation=[1, 2, 3])
        self.writes = []
        selection = lambda device, pid: dict(backend='dhcpcd', pid=pid, started='1', device=self.target.copy())
        for name, value in {'STATE': self.state, 'require_mutation': lambda *_: None,
                            'owner': lambda *args, **kwargs: (123, []), 'selection_identity': selection,
                            'read_config': lambda: ('', None), 'interface_identity': lambda _: self.target.copy(),
                            'replace_config': lambda *args, **kwargs: self.writes.append(args),
                            'write_record': lambda *args: self.writes.append(args)}.items():
            mock = patch.object(native, name, value)
            mock.start()
            self.addCleanup(mock.stop)
        euid = patch.object(native.os, 'geteuid', return_value=0)
        self.euid = euid.start()
        self.addCleanup(euid.stop)

    def run_dns(self, **kwargs):
        return native.run('dns', 'net:eth0:' + 'a' * 64, ['192.0.2.53'], caller_uid=1000, **kwargs)

    def receipt(self, **record):
        token = 'b' * 64
        (self.state / (token + '.json')).write_text(json.dumps({'uid': 1000, 'edits': [], 'previous': 'x',
            'device': 'eth0', 'target': self.target, 'ready': True, 'expected': 'y', **record}))
        return token

    def test_only_root_reaches_authorization(self):
        self.euid.return_value = 1000
        with self.assertRaisesRegex(native.Refused, 'require administrator permission'):
            self.run_dns(authorized=Mock(side_effect=AssertionError('authorization started')))

    def test_an_invalid_caller_is_refused(self):
        with patch.object(native, 'require_mutation', side_effect=AssertionError('continued')):
            for uid in (-1, 2 ** 32, '1000', True):
                with self.subTest(uid=uid), self.assertRaisesRegex(native.Refused, 'authorization caller is invalid'):
                    native.run('dns', 'net:eth0:' + 'a' * 64, ['192.0.2.53'], caller_uid=uid)

    def test_an_undo_directory_others_can_write_is_refused(self):
        for uid, mode in ((1000, stat.S_IFDIR | 0o700), (0, stat.S_IFDIR | 0o770), (0, stat.S_IFREG | 0o700)):
            self.owner.update(uid=uid, mode=mode)
            with self.subTest(uid=uid, mode=oct(mode)), self.assertRaisesRegex(native.Refused, 'needs administrator review'):
                self.run_dns()
        self.assertEqual(self.writes, [])

    def test_a_malformed_or_used_receipt_name_is_refused(self):
        for receipt in ('../' + 'a' * 61, self.receipt()):
            with self.subTest(receipt=receipt), self.assertRaisesRegex(native.Refused, 'invalid or already used'):
                self.run_dns(receipt=receipt)
        self.assertEqual(self.writes, [])

    def test_another_users_or_an_older_receipt_never_restores(self):
        for record, pattern in (({'uid': 1001}, 'undo receipt is not available'),
                                ({'target': None}, 'older receipt has no native device identity')):
            token = self.receipt(**record)
            with self.subTest(record=record), self.assertRaisesRegex(native.Refused, pattern):
                native.run('restore', token, [], caller_uid=1000)
        self.assertEqual(self.writes, [])

    def test_show_refuses_an_owner_replaced_while_reading(self):
        started = iter(('1', '2'))
        with patch.object(native, 'selection_identity',
                          lambda device, pid: dict(backend='dhcpcd', pid=pid, started=next(started), device=self.target)), \
                self.assertRaisesRegex(native.Refused, 'owner changed; refresh its settings'):
            native.run('show', 'eth0', [])


class Recovery(unittest.TestCase):
    def setUp(self):
        self.original_owner = native.owner
        self.before = 'option domain_name_servers\n'
        self.new = 'interface eth0\nstatic domain_name_servers=192.0.2.53\n'
        self.after = self.before + self.new
        self.settings = {**native.DEFAULT, **native.changes('dns', ['192.0.2.53'])}
        self.current = self.before
        self.records = []
        self.rebinds = []
        self.target = dict(boot='a', namespace=1, index='2', incarnation=[1, 2, 3])
        def write(before, after, info, guard=lambda: None):
            guard()
            self.assertEqual(self.current, before)
            self.current = after
        self.owner_started = '1'
        mocks = {'selection_identity': lambda device, pid: dict(backend='dhcpcd', pid=pid, started=self.owner_started, device=self.target.copy()),
                 'query': lambda command: (123, '10.3.2'),
                 'read_config': lambda: (self.current, None),
                 'interface_identity': lambda _: self.target.copy(),
                 'owner': lambda *args, **kwargs: (123, []),
                 'replace_config': write,
                 'rebind': lambda *args: self.rebinds.append(args),
                 'write_record': lambda token, record: self.records.append(record.copy())}
        for name, method in mocks.items():
            p = patch.object(native, name, method)
            p.start()
            self.addCleanup(p.stop)

    def apply(self):
        return native.transaction('eth0', self.before, self.after, '', self.new,
                                  self.settings, 123, 1000)

    def recovery(self):
        """The failed apply's record: is the file restored, is it live."""
        self.assertFalse(any(r['ready'] for r in self.records))
        return self.records[-1]['restored'], self.records[-1]['live']

    def test_native_failure_restores_prior_config_and_confirms_recovery(self):
        with patch.object(native, 'await_live', side_effect=[native.Refused('failed'), None]):
            with self.assertRaisesRegex(native.Refused, 'prior native network settings restored and confirmed'):
                self.apply()
        self.assertEqual(self.current, self.before)
        self.assertEqual(len(self.rebinds), 2)
        self.assertEqual(self.recovery(), (True, True))

    def test_unsafe_owner_refuses_direct_transaction_before_receipt(self):
        def query(command):
            return 123, {'--version': '10.5.3', '--getconfigfile': str(native.CONFIG),
                         '--getinterfaces': [{'interface': 'eth0'}]}[command]
        with patch.object(native, 'owner', self.original_owner), \
                patch.object(native, 'query', query), \
                self.assertRaisesRegex(native.Refused, 'safety update'):
            self.apply()
        self.assertEqual(self.current, self.before)
        self.assertEqual(self.records, [])
        self.assertEqual(self.rebinds, [])

    def test_revoked_administrator_role_stops_the_final_config_write(self):
        allowed = Mock(side_effect=[None, native.Refused('administrator role was revoked')])
        with self.assertRaisesRegex(native.Refused, 'role was revoked'):
            native.transaction('eth0', self.before, self.after, '', self.new,
                               self.settings, 123, 1000, authorized=allowed)
        self.assertEqual(self.current, self.before)
        self.assertEqual(self.rebinds, [])
        self.assertTrue(self.records)
        self.assertFalse(any(record['ready'] for record in self.records))

    def test_unsafe_replacement_retains_guarded_file_recovery_without_rebind(self):
        def rebind(*args):
            self.rebinds.append(args)
            raise native.Refused('safety update')
        with patch.object(native, 'rebind', rebind), \
                self.assertRaisesRegex(native.Refused, 'recovery is not confirmed'):
            self.apply()
        self.assertEqual(self.current, self.before)
        self.assertEqual(self.recovery(), (True, False))

    def test_later_edit_wins_during_failure(self):
        def external(*args):
            self.current += '# native editor\n'
            raise native.Refused('failure')
        with patch.object(native, 'await_live', external):
            with self.assertRaisesRegex(native.Refused, 'inspect them before recovery'):
                self.apply()
        self.assertEqual(self.current, self.after + '# native editor\n')
        self.assertEqual(len(self.rebinds), 1)
        self.assertEqual(self.recovery(), (False, False))

    def test_replacement_after_write_is_never_rebound_or_overwritten_by_recovery(self):
        def replaced(before, after, info, guard=lambda: None):
            guard()
            self.current = after
            self.target['incarnation'] = [1, 2, 4]
        with patch.object(native, 'replace_config', replaced), self.assertRaisesRegex(native.Refused, 'interface changed'):
            self.apply()
        self.assertEqual(self.current, self.after)
        self.assertEqual(self.rebinds, [])
        self.assertEqual(self.recovery(), (False, False))

    def test_stale_selected_device_is_refused_before_any_write(self):
        old = self.target.copy()
        self.target['index'] = '3'
        with self.assertRaisesRegex(native.Refused, 'interface changed'):
            native.transaction('eth0', self.before, self.after, '', self.new,
                               native.DEFAULT, 123, 1000, old)
        self.assertEqual(self.current, self.before)
        self.assertEqual(self.records, [])

    def test_pid_reuse_during_receipt_persistence_is_refused_before_write(self):
        def replaced(token, record):
            self.records.append(record.copy())
            self.owner_started = '2'
        with patch.object(native, 'write_record', replaced), self.assertRaisesRegex(native.Refused, 'owner or interface changed'):
            self.apply()
        self.assertEqual(self.current, self.before)
        self.assertEqual(self.rebinds, [])

    def test_daemon_exit_after_the_write_restores_prior_config(self):
        def gone(*args):
            self.rebinds.append(args)
            raise ConnectionRefusedError('dhcpcd is gone')
        def owner(*args, **kwargs):
            if self.rebinds:
                raise ConnectionRefusedError('dhcpcd is gone')
            return 123, []
        with patch.object(native, 'rebind', gone), patch.object(native, 'owner', owner):
            with self.assertRaisesRegex(native.Refused, 'prior config restored; native connection recovery is not confirmed'):
                self.apply()
        self.assertEqual(self.current, self.before)
        self.assertEqual(len(self.rebinds), 1)
        self.assertEqual(self.recovery(), (True, False))

    def test_restarted_daemon_is_checked_again_before_recovery(self):
        pids = [123]
        def owner(device, expected=None, mutation=False):
            if expected not in (None, pids[0]):
                raise native.Refused('the native network owner or config changed')
            return pids[0], []
        def rebind(device, pid, *_):
            if not self.rebinds:
                pids[0] = 456  # dhcpcd restarted after the write
            self.rebinds.append((device, pid))
            owner(device, pid)
        with patch.object(native, 'rebind', rebind), patch.object(native, 'owner', owner), \
                patch.object(native, 'await_live', return_value=None) as live:
            with self.assertRaisesRegex(native.Refused, 'prior native network settings restored and confirmed'):
                self.apply()
        self.assertEqual(self.current, self.before)
        self.assertEqual(self.rebinds, [('eth0', 123), ('eth0', 456)])
        live.assert_called_once_with('eth0', 456, native.DEFAULT, self.before, None)
        self.assertEqual(self.recovery(), (True, True))

    def test_failed_restore_write_never_claims_restoration(self):
        full = OSError(28, 'No space left on device')
        def write(before, after, info, guard=lambda: None):
            guard()
            if after == self.before:
                raise full
            self.current = after
        def record(token, record):
            self.records.append(record.copy())
            if 'restored' in record:
                raise full
        with patch.object(native, 'replace_config', write), patch.object(native, 'write_record', record), \
                patch.object(native, 'await_live', side_effect=native.Refused('failed')):
            with self.assertRaisesRegex(native.Refused, 'settings could not be restored'):
                self.apply()
        self.assertEqual(self.current, self.after)
        self.assertEqual(len(self.rebinds), 1)
        self.assertEqual(self.recovery(), (False, False))

    def test_a_receipt_name_outside_the_undo_directory_is_refused(self):
        with self.assertRaisesRegex(native.Refused, 'invalid native recovery receipt'):
            native.transaction('eth0', self.before, self.after, '', self.new, self.settings, 123, 1000,
                               token='../' + 'a' * 61)
        self.assertEqual((self.current, self.records), (self.before, []))

    def test_stale_receipt_edits_never_apply(self):
        for edits in ([{'offset': 0, 'before': 'x', 'after': 'y'}], [{'offset': 9, 'before': '', 'after': 'y'}],
                      [{'offset': '0', 'before': 'a', 'after': 'y'}]):
            with self.subTest(edits=edits), self.assertRaisesRegex(native.Refused, 'fields changed since this receipt'):
                native.apply_edits('abc', edits)

    def test_success_records_only_target_section_and_config_digest(self):
        with patch.object(native, 'await_live', return_value=None):
            result = self.apply()
        self.assertEqual(len(result['undo']), 64)
        self.assertTrue(self.records[-1]['ready'])
        self.assertEqual(self.records[-1]['edits'], [dict(offset=0, before='', after=self.new)])
        self.assertEqual(self.records[-1]['expected'], native.digest(self.after))
        self.assertEqual(self.records[-1]['previous'], native.digest(self.before))
        self.assertNotIn(self.before, str(self.records))

    def test_interrupted_config_commit_recovers_from_public_receipt(self):
        def interrupted(before, after, info, guard=lambda: None):
            guard()
            self.current = after
            raise SystemExit('interrupted after native commit')
        with patch.object(native, 'replace_config', interrupted), self.assertRaises(SystemExit):
            self.apply()
        pending = self.records[-1]
        self.assertFalse(pending['ready'])
        self.assertEqual(self.current, self.after)
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            token = 'a' * 64
            (state / (token + '.json')).write_text(json.dumps(pending))
            original_lstat = Path.lstat
            def root_state(path, *args, **kwargs):
                info = original_lstat(path, *args, **kwargs)
                if path == state:
                    fields = list(info)
                    fields[4] = 0
                    return os.stat_result(fields)
                return info
            with patch.object(native, 'STATE', state), patch.object(Path, 'lstat', root_state), \
                    patch.object(native.os, 'geteuid', return_value=0), patch.dict(os.environ, SUDO_UID='1000'), \
                    patch.object(native, 'await_live', return_value=None):
                # A later native edit is preserved even for a pending receipt.
                self.current += '# native edit\n'
                with self.assertRaisesRegex(native.Refused, 'changed since this receipt'):
                    native.run('restore', token, [])
                self.current = self.after
                native.run('restore', token, [])
                self.assertEqual(self.current, self.before)
                # Interruption before the file write confirms old native state.
                self.assertIn('confirmed', native.run('restore', token, [])['receipt'])

    def test_transaction_receipt_never_contains_authentication_tokens(self):
        text = 'authtoken 1 realm forever synthetic-global\ninterface eth0\nauthtoken 2 realm forever synthetic-local\n# synthetic-comment\n'
        prefix, old, suffix, settings = native.section(text, 'eth0')
        settings.update(native.changes('dns', ['192.0.2.53']))
        new = native.render(old, 'eth0', settings)
        self.current = text
        with patch.object(native, 'await_live', return_value=None):
            native.transaction('eth0', text, prefix + new + suffix, old, new, settings, 123, 1000)
        self.assertNotIn('synthetic-', json.dumps(self.records))
        self.assertNotIn('authtoken', json.dumps(self.records))

    def test_a_file_beside_the_helper_stands_in_for_no_module(self):
        # the permission helper runs it isolated, as root
        with tempfile.TemporaryDirectory() as folder:
            for name in ('dhcp.py', 'network.py'):
                shutil.copy(Path(native.__file__).with_name(name), folder)
            for name in ('argparse', 'ipaddress', 'subprocess'):
                Path(folder, name + '.py').write_text('raise SystemExit("planted")\n')
            out = subprocess.run([sys.executable, '-I', str(Path(folder, 'dhcp.py')), 'show', 'no/such'],
                                 text=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
        self.assertNotIn('planted', out.stdout + out.stderr)


if __name__ == '__main__':
    unittest.main()
