#!/usr/bin/env python3
"""Whole-policy validation and rejection of incomplete native trial readback."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from firewall_transaction import specification, compile_trial, verify, confirmation, Refused

POLICY = {'enabled': False, 'inbound': 'drop', 'outbound': 'accept', 'rules': []}


class Trial(unittest.TestCase):
    def test_both_policies_and_all_identifiers_precede_native_allocation(self):
        for change in ('candidate', 'previous', 'identity', 'phase', 'seconds'):
            spec = specification(POLICY, POLICY)
            confirmed = False
            if change in ('candidate', 'previous'):
                spec[change]['rules'].append({'id': 'a' * 32, 'direction': 'input', 'verdict': 'accept',
                    'protocol': 'tcp', 'port': 0, 'interface': None})
            elif change == 'identity':
                spec['candidate_id'] = spec['previous_id']
            elif change == 'seconds':
                spec['seconds'] = True
            else:
                confirmed = 1
            native = Mock()
            with self.subTest(change=change), self.assertRaises(Refused):
                compile_trial(native, spec, confirmed)
            self.assertEqual(native.mock_calls, [])

    def test_confirmation_requires_complete_exact_dispatcher_handles(self):
        for handles in ({}, {'input': [1, 2]}, {'input': [1, True], 'output': [3, 4]},
                        {'input': [1, 2], 'output': [3, 0]}, {'input': [1, 2, 3], 'output': [4, 5]}):
            native = Mock()
            with self.subTest(handles=handles), self.assertRaises(Refused):
                confirmation(native, specification(POLICY, POLICY), handles)
            self.assertEqual(native.mock_calls, [])

    def fixture(self):
        spec = specification(POLICY, POLICY)
        table = {'family': 'inet', 'name': 'spark_shell', 'handle': 100}
        objects = [{'table': table}]
        expected, rules = {}, []
        names = ['input', 'output'] + ['c_' + spec[key] + '_' + suffix
                    for key in ('previous_id', 'candidate_id') for suffix in ('i', 'o')]
        for index, name in enumerate(names):
            value = {'family': 'inet', 'table': 'spark_shell', 'name': name, 'handle': index + 1}
            if name in ('input', 'output'):
                value.update(type='filter', hook=name, prio=0, policy='accept')
            objects.append({'chain': value})
            expected[name] = [[['fixed-expression', index]]]
            rules.append({'chain': name, 'handle': index + 10, 'expressions': expected[name][0], 'attributes': [[1, '']]})
        selector = 's_' + spec['selector_id']
        objects.append({'set': {'family': 'inet', 'table': 'spark_shell', 'name': selector, 'handle': 20,
                                'type': 'integer', 'flags': ['timeout']}})
        found = {'table': table, 'objects': objects, 'identity': {'native_rules': rules,
                 'native_trials': {selector: [{'timeout_ms': 30000}]}}}
        return spec, expected, found

    def read(self, spec, expected, found, confirmed=False):
        with patch('firewall_transaction.compile_trial', return_value=[]), \
                patch('firewall_transaction.expected_rules', return_value=expected), \
                patch('firewall_transaction.snapshot', return_value=found):
            return verify(Mock(), spec, confirmed)

    def test_expiry_and_confirmation_report_the_observed_policy(self):
        spec, expected, found = self.fixture()
        spec['candidate']['enabled'] = True
        self.assertEqual(self.read(spec, expected, found)['policy'], spec['candidate'])
        found['identity']['native_trials']['s_' + spec['selector_id']] = []
        self.assertEqual(self.read(spec, expected, found)['policy'], spec['previous'])
        self.assertEqual(self.read(spec, expected, found, confirmed=True)['policy'], spec['candidate'])

    def test_native_changes_are_never_accepted_as_the_prepared_policy(self):
        for change in ('hook', 'chain', 'missing', 'expression', 'handle', 'selector', 'stateful', 'attribute', 'timeout',
                       'confirmed', 'family', 'property'):
            spec, expected, found = self.fixture()
            regular = next(o['chain'] for o in found['objects'] if 'chain' in o and o['chain']['name'].startswith('c_'))
            if change == 'hook':
                found['objects'][1]['chain']['prio'] = 1
            elif change == 'family':
                regular['family'] = 'ip'
            elif change == 'property':
                regular['comment'] = 'external'

            elif change == 'chain':
                extra = copy.deepcopy(found['objects'][1])
                extra['chain']['name'] = 'external'
                found['objects'].append(extra)
            elif change == 'missing':
                found['objects'].pop(3)
            elif change == 'expression':
                found['identity']['native_rules'][0]['expressions'] = ['different-native-predicate']
            elif change == 'handle':
                found['identity']['native_rules'][0]['handle'] = 20
            elif change == 'selector':
                found['objects'].pop()
            elif change == 'stateful':
                found['objects'].append({'counter': {'name': 'external'}})
            elif change == 'attribute':
                found['identity']['native_rules'][0]['attributes'].append([7, 'external userdata'])
            elif change == 'timeout':
                found['identity']['native_trials']['s_' + spec['selector_id']] = [{'timeout_ms': 30001}]
            with self.subTest(change=change), self.assertRaises(Refused) as caught:
                self.read(spec, expected, found, confirmed=change == 'confirmed')
            self.assertEqual(caught.exception.status, 'unconfirmed')


if __name__ == '__main__':
    unittest.main()
