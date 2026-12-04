#!/usr/bin/env python3
"""Bounded helper transport, credential isolation and host cancellation."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import firewall_client as client
import firewall_session as session
from firewall_nft import Refused
from firewall_transaction import POLICY_OFF

REQUEST = {'action': 'apply', 'reference': 'firewall:' + 'a' * 64, 'receipt': 'b' * 64,
           'policy': POLICY_OFF, 'seconds': 30}
STATUS = {'status': 'unmanaged', 'reference': REQUEST['reference'], 'receipt': None, 'unresolved': None, 'retired': None, 'policy': POLICY_OFF,
          'undo_policy': None, 'saved_policy': None, 'trial_remaining_ms': 0, 'other_tables': 1, 'other_filter_hooks': 2,
          'native_owners': {'firewalld': {'service': 'unknown', 'configured_backend': 'unknown', 'nft_table': 'not-observed'},
              'ufw': {'configured_enabled': 'unknown', 'ipv4_chains': 'not-observed', 'ipv6_chains': 'not-observed'},
              'legacy': {'ipv4_filter_table': 'unknown', 'ipv6_filter_table': 'unknown'}},
          'scope': 'managed rules; existing native policies remain authoritative'}


class ObservationSession(unittest.TestCase):
    def test_native_authentication_does_not_block_a_read_or_cancel_the_observer(self):
        release = threading.Event()
        def native(publish, check):
            while not release.wait(.01):
                check()
            publish(STATUS)
            while True:
                check(); time.sleep(.01)
        with patch.object(session, 'observe', side_effect=native) as start:
            executor = session.Executor()
            try:
                began = time.monotonic()
                self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False)['status'], 'pending')
                self.assertEqual(executor.dispatch({'action': 'read'}, lambda: True)['status'], 'cancelled')
                self.assertLess(time.monotonic() - began, .5)
                self.assertTrue(executor.lifetime.alive)
                release.set(); self.assertTrue(executor.ready.wait(2))
                self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False), STATUS)
                self.assertEqual(start.call_count, 1)
            finally:
                executor.close()

    def test_cache_reads_never_restart_an_expired_or_failed_native_operation(self):
        ended = threading.Event()
        def native(publish, check):
            publish(STATUS)
            while not ended.wait(.01):
                check()
        with patch.object(session, 'observe', side_effect=native) as start:
            executor = session.Executor()
            try:
                self.assertTrue(executor.ready.wait(2))
                for _ in range(3):
                    self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False), STATUS)
                with executor.lock:
                    executor.sampled = time.monotonic() - 11
                self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False)['status'], 'unconfirmed')
                executor.publish(STATUS)
                self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False), STATUS)
                ended.set(); executor.worker.join(timeout=2)
                self.assertFalse(executor.worker.is_alive())
                for _ in range(3):
                    self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False)['status'], 'unconfirmed')
                self.assertIsNone(executor.state)
                self.assertEqual(start.call_count, 1)
            finally:
                ended.set(); executor.close()

    def test_denial_is_preserved_and_observation_accepts_no_mutation(self):
        with patch.object(session, 'observe', side_effect=Refused('native authentication denied', 'failed')) as start:
            executor = session.Executor()
            try:
                self.assertTrue(executor.ready.wait(2))
                for request in ({'action': 'change'}, {'action': 'read', 'policy': POLICY_OFF}, {'action': 'read', 'seconds': 600}):
                    self.assertEqual(executor.dispatch(request, lambda: False)['status'], 'failed')
                for _ in range(3):
                    self.assertEqual(executor.dispatch({'action': 'read'}, lambda: False),
                        {'status': 'failed', 'receipt': 'native authentication denied'})
                self.assertEqual(start.call_count, 1)
            finally:
                executor.close()

    def test_closed_provider_scratch_cancels_the_owned_native_reader(self):
        def native(publish, check):
            publish(STATUS)
            while True:
                check(); time.sleep(.01)
        with tempfile.TemporaryDirectory() as folder, patch.object(session, 'observe', side_effect=native) as start:
            scratch = Path(folder) / 'provider'
            scratch.mkdir()
            executor = session.Executor(folder=scratch)
            try:
                self.assertTrue(executor.ready.wait(2))
                scratch.rmdir()
                executor.worker.join(timeout=2)
                self.assertFalse(executor.worker.is_alive())
                self.assertFalse(executor.lifetime.alive)
                self.assertIsNone(executor.state)
                self.assertEqual(start.call_count, 1)
            finally:
                executor.close()


class Transport(unittest.TestCase):
    def invoke(self, script, request=None, check=lambda: None, elevated=False, observer=False, publish=None):
        actual = subprocess.Popen
        launched = []
        self.commands = []
        def launch(_command, **kwargs):
            self.commands.append(_command)
            process = actual([sys.executable, '-B', '-I', '-c', script], **kwargs)
            if elevated:
                def denied():
                    raise PermissionError()
                process.terminate = denied
            launched.append(process)
            return process
        with patch.object(client, 'installation'), patch.object(client.os, 'geteuid', return_value=0), \
                patch.object(client, 'terminal_authentication', return_value=nullcontext()) as auth, \
                patch.object(client.subprocess, 'Popen', side_effect=launch):
            try:
                return client.observe(publish, check) if observer else client.invoke(request, check)
            finally:
                self.auth_count = auth.call_count
                for process in launched:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=3)

    def test_observation_validates_fragmented_samples_and_never_reauthenticates_at_eof(self):
        samples = [STATUS, dict(STATUS, other_tables=2)]
        encoded = ''.join(json.dumps(value) + '\n' for value in samples).encode()
        script = 'import os\ndata=' + repr(encoded) + '\nfor i in range(0,len(data),7): os.write(1,data[i:i+7])\n'
        observed = []
        with self.assertRaises(Refused) as ended:
            self.invoke(script, observer=True, publish=observed.append)
        self.assertEqual(ended.exception.status, 'unconfirmed')
        self.assertEqual(observed, samples)
        self.assertEqual(self.commands, [[str(client.HELPER), 'status', 'observe']])
        self.assertEqual(self.auth_count, 1)

    def test_observation_refuses_bad_snapshots_and_discards_native_diagnostics(self):
        for data in (b'{"status":"confirmed"}\n', b'NaN\n', b'{"status":1,"status":2}\n', b'x' * 70000):
            observed = []
            with self.subTest(length=len(data)), self.assertRaises(Refused) as refused:
                self.invoke('import os; os.write(2,b"synthetic-private-diagnostic"); os.write(1,' + repr(data) + ')',
                            observer=True, publish=observed.append)
            self.assertEqual(observed, [])
            self.assertEqual(self.auth_count, 1)
            self.assertNotIn('synthetic-private', str(refused.exception))

    def test_observation_cancellation_closes_the_elevated_helpers_lifetime_pipe(self):
        observed = []
        def check():
            if observed:
                raise Refused('cancelled by the host', 'cancelled')
        script = 'import sys; print(' + repr(json.dumps(STATUS)) + ',flush=True); sys.stdin.buffer.read()'
        with self.assertRaises(Refused) as cancelled:
            self.invoke(script, observer=True, publish=observed.append, check=check, elevated=True)
        self.assertEqual(cancelled.exception.status, 'cancelled')
        self.assertEqual(len(observed), 1)
        self.assertEqual(self.auth_count, 1)

    def test_observation_denial_is_not_retried(self):
        for code, status in ((126, 'cancelled'), (127, 'failed')):
            with self.assertRaises(Refused) as refused:
                self.invoke('import sys; sys.exit(' + str(code) + ')', observer=True, publish=lambda _: self.fail('denied sample'))
            self.assertEqual(refused.exception.status, status)
            self.assertEqual(len(self.commands), 1)

    def test_invalid_public_request_never_reaches_native_authentication(self):
        for request in ({}, dict(REQUEST, password='private'), dict(REQUEST, policy={'rules': ['invalid']})):
            with self.subTest(keys=list(request)), patch.object(client, 'installation') as install, \
                    patch.object(client, 'terminal_authentication') as auth, self.assertRaises(Refused):
                client.invoke(request)
            install.assert_not_called()
            auth.assert_not_called()

    def test_status_and_exact_mutation_receipt_round_trip(self):
        self.assertEqual(self.invoke('print(' + repr(json.dumps(STATUS)) + ')'), STATUS)
        output = {'status': 'trial', 'receipt': REQUEST['receipt']}
        self.assertEqual(self.invoke('print(' + repr(json.dumps(output)) + ')', REQUEST), output)

    def test_incomplete_state_wrong_receipt_and_duplicate_json_are_unconfirmed(self):
        for value, request in (({'status': 'unmanaged'}, None), (dict(STATUS, reference='label'), None),
                (dict(STATUS, other_tables=True), None), ({'status': 'trial', 'receipt': 'c' * 64}, REQUEST)):
            with self.subTest(value=value), self.assertRaises(Refused) as caught:
                self.invoke('print(' + repr(json.dumps(value)) + ')', request)
            self.assertEqual(caught.exception.status, 'unconfirmed')
        with self.assertRaises(Refused) as caught:
            self.invoke('print(\'{"status":"trial","status":"confirmed"}\')', REQUEST)
        self.assertEqual(caught.exception.status, 'unconfirmed')

    def test_malformed_recovery_identities_are_unconfirmed(self):
        self.assertEqual(client.state(dict(STATUS, unresolved='c' * 64))['unresolved'], 'c' * 64)
        for key, value in (('unresolved', 'x'), ('retired', 'C' * 64), ('retired', 7)):
            with self.subTest(key=key, value=value), self.assertRaisesRegex(Refused, 'recovery identity is incomplete'):
                client.state(dict(STATUS, **{key: value}))

    def test_native_diagnostics_and_authentication_denial_are_not_echoed(self):
        for code, output, expected in ((126, '', 'cancelled'), (127, '', 'failed'),
                (1, '{"status":"failed"}', 'failed'), (1, 'malformed private content', 'unconfirmed')):
            script = 'import sys; sys.stdout.write(' + repr(output) + '); sys.stderr.write("private native diagnostic"); sys.exit(' + str(code) + ')'
            with self.subTest(code=code, expected=expected), self.assertRaises(Refused) as caught:
                self.invoke(script, REQUEST)
            self.assertEqual(caught.exception.status, expected)
            self.assertNotIn('private', str(caught.exception))

    def test_large_stdout_and_stderr_are_drained_and_bounded(self):
        for stream in ('stdout', 'stderr'):
            with self.subTest(stream=stream), self.assertRaises(Refused) as caught:
                self.invoke('import sys; sys.' + stream + '.write("x"*70000); sys.' + stream + '.flush()', REQUEST)
            self.assertEqual(caught.exception.status, 'unconfirmed')

    def test_only_matching_elevated_error_receipts_are_propagated(self):
        for receipt in (None, REQUEST['receipt'], 'c' * 64):
            output = {'status': 'failed'}
            if receipt:
                output['receipt'] = receipt
            script = 'import sys; print(' + repr(json.dumps(output)) + '); sys.exit(1)'
            with self.subTest(receipt=receipt), self.assertRaises(Refused) as caught:
                self.invoke(script, REQUEST)
            self.assertEqual(getattr(caught.exception, 'receipt', None), receipt if receipt == REQUEST['receipt'] else None)
            self.assertEqual(caught.exception.status, 'unconfirmed' if receipt == 'c' * 64 else 'failed')

    def test_host_cancellation_closes_pipe_without_permission_to_signal(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / 'closed'
            script = 'import sys; from pathlib import Path; sys.stdin.buffer.read(); Path(' + repr(str(marker)) + ').write_text("closed")'
            started = time.monotonic()
            def check():
                if time.monotonic() - started > .15:
                    raise Refused('host cancelled', 'cancelled')
            with self.assertRaises(Refused) as caught:
                self.invoke(script, REQUEST, check, elevated=True)
            self.assertEqual(caught.exception.status, 'unconfirmed')
            self.assertEqual(marker.read_text(), 'closed')


if __name__ == '__main__':
    unittest.main()
