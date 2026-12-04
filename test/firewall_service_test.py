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

    def test_preflight_validates_the_current_selection_without_dispatching(self):
        self.assertEqual(self.execute(preflight=True), {'valid': True})
        self.assertEqual(self.calls, [None])
        self.calls.clear()
        with self.assertRaises(Refused):
            self.execute(args={'target': 'firewall:' + 'c' * 64})
        self.assertEqual(self.calls, [None])


if __name__ == '__main__':
    unittest.main()
