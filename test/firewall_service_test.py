#!/usr/bin/env python3
"""Shared host operations validate, dispatch once and verify final native state."""
import copy
import json
from pathlib import Path
import subprocess
import signal
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import firewall_service as service
from firewall_nft import Refused
from firewall_transaction import POLICY_OFF

TARGET = 'firewall:' + 'a' * 64


class Operations(unittest.TestCase):
    def setUp(self):
        self.before = {'reference': TARGET, 'status': 'unmanaged', 'receipt': None, 'policy': copy.deepcopy(POLICY_OFF),
                       'saved_policy': None, 'undo_policy': None}
        self.calls = []
        self.receipt = None
        self.after = None
        self.failure = None

    def native(self, request=None, check=lambda: None):
        self.calls.append(copy.deepcopy(request))
        if request is not None:
            self.receipt = request['receipt']
            return {'status': 'trial', 'receipt': self.receipt}
        if len(self.calls) == 1:
            return copy.deepcopy(self.before)
        if self.failure:
            raise self.failure
        return self.after or dict(self.before, status='trial', receipt=self.receipt, reference='firewall:' + 'b' * 64)

    def execute(self, tool='firewall_enable', args=None, preflight=False):
        with patch.object(service, 'invoke', side_effect=self.native):
            return service.operation(tool, args or {'target': TARGET}, preflight=preflight)

    def test_invalid_request_precedes_all_native_access(self):
        with self.assertRaises(Refused):
            self.execute(args={'target': TARGET, 'password': 'private'})
        self.assertEqual(self.calls, [])

    def test_isolated_cli_validates_before_native_access(self):
        output = subprocess.run([sys.executable, '-B', '-I', str(Path(service.__file__)), 'check', 'firewall_enable'],
            input=b'{}', capture_output=True, timeout=5)
        self.assertEqual(output.returncode, 1)
        self.assertEqual(output.stderr, b'')
        self.assertEqual(json.loads(output.stdout)['status'], 'failed')

    def test_open_request_pipe_remains_cancellable(self):
        child = subprocess.Popen([sys.executable, '-B', '-I', str(Path(service.__file__)), 'call', 'firewall_enable'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            child.stdin.write(b'{')
            child.stdin.flush()
            time.sleep(.3)
            child.send_signal(signal.SIGTERM)
            child.wait(timeout=3)  # EOF is deliberately withheld.
            self.assertEqual(json.loads(child.stdout.read())['status'], 'cancelled')
            self.assertEqual(child.stderr.read(), b'')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdin.close()
            child.stdout.close()
            child.stderr.close()

    def test_preflight_validates_the_current_selection_without_dispatching(self):
        self.assertEqual(self.execute(preflight=True), {'valid': True})
        self.assertEqual(self.calls, [None])
        self.calls.clear()
        with self.assertRaises(Refused):
            self.execute(args={'target': 'firewall:' + 'c' * 64})
        self.assertEqual(self.calls, [None])

    def test_single_dispatch_and_fresh_undo_reference(self):
        output = self.execute()
        self.assertEqual(len(self.calls), 3)
        self.assertIsNone(self.calls[0])
        self.assertIsNone(self.calls[2])
        self.assertEqual(self.calls[1]['reference'], TARGET)
        self.assertTrue(self.calls[1]['policy']['enabled'])
        self.assertEqual(output['status'], 'succeeded')
        self.assertEqual(output['operation'], self.receipt)
        self.assertEqual(output['undo'], {'name': 'firewall_cancel', 'arguments': {'target': 'firewall:' + 'b' * 64}})

    def test_failed_or_cancelled_final_readback_is_unconfirmed_with_receipt(self):
        for failure in (Refused('read denied', 'failed'), Refused('cancelled', 'cancelled'), OSError('reader ended')):
            self.calls = []
            self.failure = failure
            with self.subTest(failure=type(failure).__name__), self.assertRaises(Refused) as caught:
                self.execute()
            self.assertEqual(caught.exception.status, 'unconfirmed')
            self.assertEqual(caught.exception.receipt, self.receipt)
            self.assertEqual(sum(call is not None for call in self.calls), 1)

    def test_another_operation_receipt_never_confirms_this_operation(self):
        self.after = dict(self.before, status='confirmed', receipt='d' * 64)
        with self.assertRaises(Refused) as caught:
            self.execute()
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(caught.exception.receipt, self.receipt)

    def test_denied_native_authorization_never_requests_another_write(self):
        def denied(request=None, check=lambda: None):
            if request is None:
                return self.before
            raise Refused('native authorization denied', 'failed')
        with patch.object(service, 'invoke', side_effect=denied) as invoke, self.assertRaises(Refused) as caught:
            service.operation('firewall_enable', {'target': TARGET})
        self.assertEqual(caught.exception.status, 'failed')
        self.assertFalse(hasattr(caught.exception, 'receipt'))
        self.assertEqual(invoke.call_count, 2)

    def test_reconciliation_verifies_absence_and_retained_unresolved_receipt(self):
        self.before.update(status='unresolved', unresolved='d' * 64)
        def native(request=None, check=lambda: None):
            if request:
                self.receipt = request['receipt']
                return {'status': 'reconciled', 'receipt': self.receipt}
            return self.before if self.receipt is None else dict(self.before, status='unmanaged', unresolved=None,
                retired='d' * 64, receipt=self.receipt)
        with patch.object(service, 'invoke', side_effect=native):
            output = service.operation('firewall_reconcile', {'target': TARGET})
        self.assertEqual(output['phase'], 'reconciled')
        self.assertNotIn('undo', output)

    def test_adoption_requires_verified_current_policy_and_retained_history(self):
        self.before.update(status='adoptable', unresolved='d' * 64)
        for change in ('none', 'status', 'policy', 'undo_policy', 'retired', 'unresolved'):
            self.receipt = None
            def native(request=None, check=lambda: None):
                if request:
                    self.receipt = request['receipt']
                    return {'status': 'adopted', 'receipt': self.receipt}
                if self.receipt is None:
                    return self.before
                result = dict(self.before, status='adopted', receipt=self.receipt, retired='d' * 64, unresolved=None)
                if change == 'status': result['status'] = 'confirmed'
                elif change == 'policy': result['policy'] = dict(POLICY_OFF, enabled=True)
                elif change == 'undo_policy': result['undo_policy'] = POLICY_OFF
                elif change in ('retired', 'unresolved'): result[change] = 'e' * 64
                return result
            with patch.object(service, 'invoke', side_effect=native), self.subTest(change=change):
                if change == 'none':
                    output = service.operation('firewall_adopt', {'target': TARGET})
                    self.assertEqual(output['phase'], 'adopted')
                    self.assertNotIn('undo', output)
                else:
                    with self.assertRaises(Refused) as caught:
                        service.operation('firewall_adopt', {'target': TARGET})
                    self.assertEqual(caught.exception.status, 'unconfirmed')
                    self.assertEqual(caught.exception.receipt, self.receipt)


if __name__ == '__main__':
    unittest.main()
