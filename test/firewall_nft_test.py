#!/usr/bin/env python3
"""Native firewall transport failures without privileged sockets or libraries."""
import errno
from contextlib import contextmanager
import os
from pathlib import Path
import struct
import subprocess
import signal
import select
import sys
import time
import tempfile
import unittest
from unittest import skipUnless
from unittest.mock import Mock, patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from firewall_nft import Nft, Refused, RESTART, MAX_COMMANDS, BUFFER, generation, messages, name
from firewall import compile_policy, validate, snapshot, native_json, READ_GUARD
from firewall_identity import Module, commit, revalidate
from firewall_readback import attributes, tree, rules as native_rules, elements


def message(kind=2, sequence=10, code=0, flags=0):
    return struct.pack('=IHHIIi', 20, kind, flags, sequence, 123, -code)


def attribute(kind, value):
    data = struct.pack('=HH', len(value) + 4, kind) + value
    return data + b'\0' * (-len(data) % 4)


class Readback(unittest.TestCase):
    def test_malformed_nested_attributes_are_refused(self):
        for value in (b'x', b'xxx', struct.pack('=HH', 3, 1), struct.pack('=HH', 6, 1) + b'x',
                      struct.pack('=HH', 5, 1) + b'x'):
            with self.subTest(value=value), self.assertRaises(Refused):
                attributes(value)
        value = attribute(1, b'value')
        for _ in range(18):
            value = attribute(0x8001, value)
        with self.assertRaises(Refused):
            tree(value)

    def test_nested_expression_order_and_unknown_fields_survive(self):
        self.assertEqual(tree(attribute(0x8001, attribute(1, b'first') + attribute(1, b'second'))
                              + attribute(123, b'unknown')),
                         [[0x8001, [[1, b'first'.hex()], [1, b'second'.hex()]]], [123, b'unknown'.hex()]])

    def native(self, packets, generations=(10, 10)):
        @contextmanager
        def object_(*_):
            yield 1
        native = Mock(sequence=12)
        native.error = Nft.error
        native.generation.side_effect = generations
        native.object = object_
        native.header.return_value = bytearray(20)
        native.bytes.return_value = b'fixed request'
        native.receive.side_effect = [packets]
        return native

    def test_dump_waits_for_completion_and_retains_native_expression_bytes(self):
        payload = (attribute(1, b'spark_shell\0') + attribute(2, b'input\0')
                   + attribute(3, struct.pack('!Q', 8)) + attribute(0x8004, attribute(0x8001,
                       attribute(1, b'meta\0') + attribute(0x8002, attribute(1, b'\0\0\0\1')))))
        reply = struct.pack('=IHHII', 20 + len(payload), 0xa06, 2, 12, 0) + bytes([1, 0, 0, 0]) + payload
        native = self.native([(0xa06, 12, 0, reply), (3, 12, 0, message(kind=3, sequence=12))])
        found = native_rules(native)
        self.assertEqual((found[0]['chain'], found[0]['handle']), ('input', 8))
        self.assertEqual(found[0]['expressions'], [[[1, b'meta\0'.hex()], [2, [[1, '00000001']]]]])
        native.close.assert_not_called()
        self.assertEqual(native.generation.call_count, 2)

    def test_rules_outside_the_managed_table_or_with_bad_identities_are_refused(self):
        for table, chain, handle in ((b'other\0', b'input\0', struct.pack('!Q', 8)),
                                     (b'spark_shell\0', b'input', struct.pack('!Q', 8)),
                                     (b'spark_shell\0', b'input\0', struct.pack('!I', 8))):
            payload = attribute(1, table) + attribute(2, chain) + attribute(3, handle) + attribute(0x8004, b'')
            reply = struct.pack('=IHHII', 20 + len(payload), 0xa06, 2, 12, 0) + bytes([1, 0, 0, 0]) + payload
            native = self.native([(0xa06, 12, 0, reply), (3, 12, 0, message(kind=3, sequence=12))])
            with self.subTest(table=table, chain=chain, handle=handle), \
                    self.assertRaisesRegex(Refused, 'rule identity is invalid'):
                native_rules(native)

    def test_interrupted_or_rejected_dumps_retire_the_socket(self):
        for packets, generations in (([(3, 11, 0, message(kind=3))], (10, 10)),
                ([(3, 12, 0, message(kind=3, code=errno.EIO))], (10, 10)),
                ([(3, 12, 0, message(kind=3))], (10, 11)),
                ([(3, 12, 0, message(kind=3)), (3, 12, 0, message(kind=3))], (10, 10))):
            native = self.native(packets, generations)
            with self.subTest(packets=packets), self.assertRaises(Refused):
                native_rules(native)
            native.close.assert_called_once()

    def element_reply(self, timeout=1501, remaining=1001, extra=b'', selector='s_' + '1' * 32, key=1):
        part = (attribute(1, attribute(1, struct.pack('=I', key)))
                + attribute(4, struct.pack('!Q', timeout)) + attribute(5, struct.pack('!Q', remaining)) + extra)
        payload = (attribute(1, b'spark_shell\0') + attribute(2, selector.encode() + b'\0')
                   + attribute(3, attribute(1, part)))
        return struct.pack('=IHHII', 20 + len(payload), 0xa0c, 2, 12, 0) + bytes([1, 0, 0, 0]) + payload

    def test_exact_element_timeout_and_expiry_are_not_rounded(self):
        native = self.native([(0xa0c, 12, 0, self.element_reply()), (3, 12, 0, message(kind=3))])
        self.assertEqual(elements(native, 's_' + '1' * 32), [{'timeout_ms': 1501, 'remaining_ms': 1001}])
        native.close.assert_not_called()
        self.assertEqual(elements(self.native([(3, 12, 0, message(kind=3))]), 's_' + '1' * 32), [])

    def test_replaced_invalid_or_extended_trial_elements_are_refused(self):
        for changes in ({'timeout': 0}, {'timeout': 60001}, {'remaining': 1502}, {'key': 2},
                        {'extra': attribute(6, b'external')}, {'selector': 's_' + '2' * 32}):
            native = self.native([(0xa0c, 12, 0, self.element_reply(**changes)), (3, 12, 0, message(kind=3))])
            with self.subTest(changes=changes), self.assertRaises(Refused):
                elements(native, 's_' + '1' * 32)
            native.close.assert_called_once()
        native = Mock()
        with self.assertRaises(Refused):
            elements(native, 'unrelated')
        native.generation.assert_not_called()


class Socket:
    def __init__(self, responses=(), after_send=lambda: None, error=None):
        self.responses, self.after_send, self.error = list(responses), after_send, error
        self.sent, self.timeouts, self.closed = [], [], False

    def settimeout(self, seconds):
        self.timeouts.append(seconds)

    def sendto(self, data, destination):
        assert self.timeouts and 0 < self.timeouts[-1] <= .1
        if self.error:
            raise self.error
        self.sent.append(data)
        self.after_send()
        return len(data)

    def recvmsg(self, limit):
        if not self.responses:
            raise TimeoutError()
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value, [], 0, (0, 0)

    def close(self):
        self.closed = True


def client(peer, cancelled=lambda: False):
    native = object.__new__(Nft)
    native.socket, native.closed = peer, False
    native.sequence, native.deadline, native.cancelled = 20, time.monotonic() + 1, cancelled
    def begin(buffer, sequence):
        struct.pack_into('=IHHII', buffer, 0, 16, 16, 1, sequence, 0)
    def attribute(buffer, kind, value):
        struct.pack_into('=I', buffer, 0, 24)
        struct.pack_into('=HHI', buffer, 16, 8, kind, value)
    def function(symbol, *_):
        return attribute if symbol == 'mnl_attr_put_u32' else begin
    native.function = function
    return native


class Transport(unittest.TestCase):
    def test_icmp_builders_bind_the_address_family_before_protocol(self):
        native = object.__new__(Nft)
        @contextmanager
        def rule(*_):
            yield 'rule'
        for protocol, family, number in (('icmp', 2, 1), ('icmpv6', 10, 58)):
            with self.subTest(protocol=protocol), patch.object(native, '_rule', rule), \
                    patch.object(native, '_expression') as emit, patch.object(native, '_rule_message'):
                native.filter('input', 'accept', protocol)
                self.assertEqual([(call.args, call.kwargs) for call in emit.call_args_list[:4]], [
                    (('rule', 'meta', ((1, 15), (2, 1))), {}),
                    (('rule', 'cmp', ((1, 1), (2, 0))), {'blobs': ((3, bytes([family])),)}),
                    (('rule', 'meta', ((1, 16), (2, 1))), {}),
                    (('rule', 'cmp', ((1, 1), (2, 0))), {'blobs': ((3, bytes([number])),)})])

    def test_an_unbounded_lifetime_is_refused(self):
        for seconds, cancelled in ((0, lambda: False), (46, lambda: False), ('5', lambda: False), (5, None)):
            with self.subTest(seconds=seconds), self.assertRaisesRegex(Refused, 'bounded lifetime'):
                Nft(seconds, cancelled)

    def read_generation(self, reply, parsed=0, present=True):
        native = client(Socket([reply]))
        @contextmanager
        def gen(_):
            yield None
        results = {'nftnl_gen_nlmsg_parse': parsed, 'nftnl_gen_is_set': present, 'nftnl_gen_get_u32': 77}
        native.function = lambda symbol, *_: (lambda *args: results[symbol])
        with patch.object(native, 'header'), patch.object(native, 'bytes'), patch.object(native, 'send'), \
                patch.object(native, 'object', gen):
            return native.generation()

    def test_only_a_complete_generation_reply_is_used(self):
        reply = struct.pack('=IHHIIi', 28, 10 << 8 | 15, 0, 20, 123, 0) + b'\0' * 8
        self.assertEqual(self.read_generation(reply), 77)
        with self.assertRaisesRegex(Refused, 'generation reply is invalid'):
            self.read_generation(message(kind=10 << 8 | 0, sequence=20))
        for parsed, present in ((-1, True), (0, False)):
            with self.subTest(parsed=parsed, present=present), self.assertRaisesRegex(Refused, 'generation is unavailable'):
                self.read_generation(reply, parsed, present)

    def test_success_waits_for_every_command_acknowledgement(self):
        peer = Socket([message(sequence=11), message(sequence=10)])
        native = client(peer)
        native.transaction(123, [message(kind=0xa00), message(kind=0xa03, sequence=11)])
        self.assertFalse(peer.closed)
        self.assertFalse(peer.responses)
        self.assertEqual(len(peer.sent), 1)
        self.assertEqual(peer.sent[0][20:24], struct.pack('!I', 123))

    def test_cancellation_before_dispatch_does_not_send(self):
        peer = Socket()
        with self.assertRaises(Refused) as caught:
            client(peer, cancelled=lambda: True).transaction(1, [message(kind=0xa00)])
        self.assertEqual(caught.exception.status, 'cancelled')
        self.assertEqual(peer.sent, [])

    def test_cancellation_after_dispatch_is_unconfirmed_and_retires_socket(self):
        stopped = []
        peer = Socket(after_send=lambda: stopped.append(True))
        native = client(peer, cancelled=lambda: bool(stopped))
        with self.assertRaises(Refused) as caught:
            native.transaction(1, [message(kind=0xa00)])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(len(peer.sent), 1)
        self.assertTrue(peer.closed)
        with self.assertRaises(Refused):
            native.check()

    def test_send_and_reply_failures_remain_unconfirmed_without_retry(self):
        for peer in (Socket(error=OSError(errno.ENOBUFS, 'fixture')),
                     Socket(error=TimeoutError()), Socket([OSError('fixture')]),
                     Socket([message(sequence=99)])):
            with self.subTest(peer=peer), self.assertRaises(Refused) as caught:
                client(peer).transaction(1, [message(kind=0xa00)])
            self.assertEqual(caught.exception.status, 'unconfirmed')
            self.assertTrue(peer.closed)
            self.assertLessEqual(len(peer.sent), 1)

    def test_rejected_batch_with_queued_acks_cannot_be_reused(self):
        for code in (errno.EEXIST, RESTART, errno.ENOENT, errno.EPERM):
            peer = Socket([message(code=code), message(sequence=11)])
            native = client(peer)
            with self.subTest(code=code), self.assertRaises(Refused) as caught:
                native.transaction(1, [message(kind=0xa00), message(kind=0xa03, sequence=11)])
            self.assertEqual(caught.exception.status, 'failed')
            self.assertTrue(peer.closed)
            self.assertEqual(len(peer.responses), 1)
            with self.assertRaises(Refused):
                native.check()

    def test_missing_ack_expires_without_another_dispatch(self):
        peer = Socket()
        native = client(peer)
        native.deadline = time.monotonic() + .01
        with self.assertRaises(Refused) as caught:
            native.transaction(1, [message(kind=0xa00)])
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(len(peer.sent), 1)
        self.assertTrue(peer.closed)

    def test_oversize_batches_are_refused_before_dispatch(self):
        for commands in ([], [message(sequence=i) for i in range(MAX_COMMANDS + 1)], [b'x' * (BUFFER + 1)]):
            peer = Socket()
            with self.subTest(count=len(commands)), self.assertRaises(Refused):
                client(peer).transaction(1, commands)
            self.assertFalse(peer.sent, 'an oversized batch reached native dispatch')

    def test_zero_missing_or_truncated_generation_cannot_disable_guard(self):
        for value in (0, -1, 2**32, True, 1.0, None, '1'):
            with self.subTest(value=value), self.assertRaises(Refused):
                generation(value)
        self.assertEqual(generation(2**32 - 1), 2**32 - 1)

    def test_incomplete_datagrams_and_interrupted_dumps_are_refused(self):
        for data in (b'\0', message()[:-1], message(flags=0x10), message() + b'\0'):
            with self.subTest(data=data), self.assertRaises(Refused):
                messages(data)
        self.assertEqual(len(messages(message() + message(sequence=11))), 2)

    def test_untrusted_object_names_and_rule_fields_are_refused_before_native_calls(self):
        native = object.__new__(Nft)
        for value in ('other_table', '../input', 'input; flush ruleset', 'c_' + 'a' * 31, 'input\0'):
            with self.subTest(value=value), self.assertRaises(Refused):
                name(value)
        for options in ({'verdict': 'jump'}, {'protocol': 'exec'}, {'port': 0}, {'port': True},
                        {'port': 65536}, {'port': 443, 'protocol': 'icmp'},
                        {'interface': '*'}, {'interface': 'eth0\n'}, {'direction': 'forward'}):
            with self.subTest(options=options), self.assertRaises(Refused):
                native.filter('c_' + 'a' * 32, **({'verdict': 'accept', 'protocol': 'tcp'} | options))


class Policy(unittest.TestCase):
    def setUp(self):
        self.policy = {'enabled': True, 'inbound': 'drop', 'outbound': 'accept', 'rules': [
            {'id': 'a' * 32, 'direction': 'input', 'verdict': 'accept', 'protocol': 'tcp',
             'port': 443, 'interface': 'eth0'}]}

    def test_complete_policy_is_validated_before_any_native_allocation(self):
        for change in ({'port': True}, {'protocol': 'udp; flush ruleset'}, {'direction': 'forward'},
                       {'interface': 'eth0\n'}, {'id': 'a' * 32}, {'unknown': 1}):
            policy = {**self.policy, 'rules': [*self.policy['rules'], self.policy['rules'][0] | {'id': 'b' * 32} | change]}
            native = Mock()
            with self.subTest(change=change), self.assertRaises(Refused):
                compile_policy(native, 'c' * 32, policy)
            self.assertEqual(native.mock_calls, [])

    def test_validation_keeps_a_private_copy_of_the_complete_plan(self):
        before = validate(self.policy)
        self.policy['rules'][0]['port'] = 22
        self.assertEqual(before['rules'][0]['port'], 443)
        self.assertEqual(self.policy['rules'][0]['port'], 22)

    def test_policy_limits_and_default_choices_are_explicit(self):
        for change in ({'enabled': 1}, {'inbound': 'allow'}, {'outbound': None},
                       {'extra': 'setting'}, {'rules': self.policy['rules'] * 129}):
            with self.subTest(change=change), self.assertRaises(Refused):
                validate(self.policy | change)


class Discovery(unittest.TestCase):
    def test_inventory_has_no_caller_controlled_command_or_path(self):
        for args in (['ruleset'], ['table', 'inet', 'foreign'], ['-f', '/etc/nftables.conf'], ['tables', 'extra']):
            with self.subTest(args=args), patch('firewall.subprocess.Popen') as process, self.assertRaises(Refused):
                native_json(Mock(), args)
            process.assert_not_called()

    def read(self, handle=1, other=False, expires=1000, present=True, cookie=1, generations=(1, 1), raw_rules=None):
        native = Mock()
        native.socket.getsockopt.return_value = struct.pack('=Q', cookie)
        native.generation.side_effect = generations
        table = {'family': 'inet', 'name': 'spark_shell', 'handle': handle}
        objects = [{'table': table}, {'set': {'family': 'inet', 'table': 'spark_shell', 'name': 'trial',
            'elem': [{'elem': {'val': 1, 'timeout': 10000, 'expires': expires}}] if present else []}}]
        tables = [{'table': table}] + ([{'table': {'family': 'inet', 'name': 'foreign', 'handle': 7}}] if other else [])
        with patch('firewall.native_json', side_effect=[tables, objects, []]), \
                patch('firewall.native_rules', return_value=raw_rules or []), \
                patch('firewall.Path.read_text', return_value='11111111-1111-1111-1111-111111111111'):
            return snapshot(native)

    def test_target_survives_unrelated_edits_and_timer_countdown_but_not_expiry(self):
        before = self.read()['fingerprint']
        self.assertEqual(before, self.read(other=True, generations=(2, 2))['fingerprint'])
        self.assertEqual(before, self.read(expires=10)['fingerprint'])
        self.assertNotEqual(before, self.read(present=False)['fingerprint'])
        self.assertNotEqual(before, self.read(handle=2)['fingerprint'])
        self.assertNotEqual(before, self.read(cookie=2)['fingerprint'])
        self.assertNotEqual(before, self.read(raw_rules=[{'native_predicate': 'omitted by JSON'}])['fingerprint'])

    def test_interrupted_discovery_or_missing_namespace_identity_is_refused(self):
        for changes in ({'generations': (1, 2)}, {'cookie': 0}):
            with self.subTest(changes=changes), self.assertRaises(Refused):
                self.read(**changes)


class ModuleIdentity(unittest.TestCase):
    def module(self):
        module = object.__new__(Module)
        module.fd = 11
        module.identity = {'device': 4, 'inode': 2**32 + 123}
        return module

    def test_full_kernfs_generation_survives_low_inode_reuse(self):
        module = self.module()
        for inode in (module.identity['inode'], 2 * 2**32 + 123):
            with self.subTest(inode=inode), patch.object(Module, 'open', return_value=12), \
                    patch.object(Module, 'record', side_effect=[{'device': 4, 'inode': inode}, module.identity]), \
                    patch('firewall_identity.os.stat', return_value=SimpleNamespace(st_mode=0o040755, st_dev=4, st_ino=inode)), \
                    patch('firewall_identity.os.close') as close:
                if inode == module.identity['inode']:
                    module.check()
                else:
                    with self.assertRaises(Refused):
                        module.check()
                close.assert_called_once_with(12)

    def test_path_replacement_after_open_is_refused(self):
        module = self.module()
        with patch.object(Module, 'open', return_value=12), patch.object(Module, 'record', return_value=module.identity), \
                patch('firewall_identity.os.stat', return_value=SimpleNamespace(st_mode=0o040755, st_dev=4, st_ino=2**32 + 124)), \
                patch('firewall_identity.os.close') as close, self.assertRaises(Refused):
            module.check()
        close.assert_called_once_with(12)

    def test_missing_or_closed_module_cannot_be_revalidated(self):
        module = self.module()
        with patch.object(Module, 'open', side_effect=FileNotFoundError()), self.assertRaises(Refused):
            module.check()
        with patch('firewall_identity.os.close') as close:
            module.close()
            module.close()
            close.assert_called_once_with(11)
        with self.assertRaises(Refused):
            module.check()

    def test_equal_state_cannot_renew_a_changed_native_generation(self):
        expected = {'version': 1, 'boot': '11111111-1111-1111-1111-111111111111',
            'namespace': 12, 'module': {'device': 4, 'inode': 123}, 'generation': 8, 'state': 'a' * 64}
        for change in ({'generation': 9}, {'module': {'device': 4, 'inode': 2**32 + 123}}, {'namespace': 13}):
            native = Mock()
            with self.subTest(change=change), patch('firewall_identity.binding', return_value=expected | change), self.assertRaises(Refused):
                commit(native, Mock(), expected, [b'fixed command'])
            native.transaction.assert_not_called()
        with patch('firewall_identity.binding', return_value=expected):
            native = Mock()
            commit(native, Mock(), expected, [b'fixed command'])
            native.transaction.assert_called_once_with(8, [b'fixed command'])

    def test_binding_validation_precedes_native_discovery(self):
        for expected in ({}, {'version': True}, {'state': 'a' * 64}, None):
            with self.subTest(expected=expected), patch('firewall_identity.binding') as read, self.assertRaises(Refused):
                revalidate(Mock(), Mock(), expected)
            read.assert_not_called()


@skipUnless(sys.platform.startswith('linux'), 'native reader lifetime uses Linux prctl')
class ReaderLifetime(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.worker = self.path / 'reader'
        self.worker.write_text('#!' + sys.executable + '\nimport os,time\n'
            'open(' + repr(str(self.path / 'pid')) + ',"w").write(str(os.getpid()))\ntime.sleep(30)\n')
        self.worker.chmod(0o700)

    def test_reader_deadline_survives_exec(self):
        child = subprocess.Popen([sys.executable, '-B', '-I', '-c', READ_GUARD,
            str(os.getpid()), str(self.worker)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertEqual(child.wait(timeout=8), -signal.SIGALRM)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()

    def test_reader_deadline_replaces_inherited_ignore_and_block(self):
        for setup in ('signal.signal(signal.SIGALRM,signal.SIG_IGN)',
                      'signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM})'):
            driver = ('import os,signal,sys; ' + setup + '; '
                'os.execv(sys.executable,[sys.executable,"-B","-I","-c",sys.argv[1],sys.argv[2],sys.argv[3]])')
            child = subprocess.Popen([sys.executable, '-B', '-I', '-c', driver,
                READ_GUARD.replace('signal.alarm(5)', 'signal.alarm(1)'), str(os.getpid()), str(self.worker)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with self.subTest(setup=setup):
                    self.assertEqual(child.wait(timeout=4), -signal.SIGALRM)
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()

    def test_reader_cannot_survive_its_requester(self):
        script = ('import os,subprocess,sys,time; '
            'child=subprocess.Popen([sys.executable,"-B","-I","-c",sys.argv[1],str(os.getpid()),sys.argv[2]]); '
            'time.sleep(30)')
        parent = subprocess.Popen([sys.executable, '-B', '-I', '-c', script, READ_GUARD, str(self.worker)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pidfd = None
        try:
            end = time.monotonic() + 3
            while time.monotonic() < end:
                try:
                    pid = int((self.path / 'pid').read_text())
                    break
                except (FileNotFoundError, ValueError):
                    time.sleep(.01)
            else:
                self.fail('the native reader did not start')
            pidfd = os.pidfd_open(pid)
            parent.kill()
            parent.wait()
            self.assertTrue(select.select([pidfd], [], [], 2)[0], 'the native reader survived its requesting process')
        finally:
            if parent.poll() is None:
                parent.kill()
            parent.wait()
            if pidfd is not None:
                try:
                    signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.close(pidfd)


if __name__ == '__main__':
    unittest.main()
