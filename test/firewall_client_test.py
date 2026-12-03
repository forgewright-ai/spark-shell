#!/usr/bin/env python3
"""Bounded helper transport, credential isolation and host cancellation."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import firewall_client as client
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


class Transport(unittest.TestCase):
    def invoke(self, script, request=None, check=lambda: None, elevated=False):
        actual = subprocess.Popen
        launched = []
        def launch(_command, **kwargs):
            process = actual([sys.executable, '-B', '-I', '-c', script], **kwargs)
            if elevated:
                def denied():
                    raise PermissionError()
                process.terminate = denied
            launched.append(process)
            return process
        with patch.object(client, 'installation'), patch.object(client.os, 'geteuid', return_value=0), \
                patch.object(client, 'terminal_authentication', return_value=nullcontext()), \
                patch.object(client.subprocess, 'Popen', side_effect=launch):
            try:
                return client.invoke(request, check)
            finally:
                for process in launched:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=3)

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
