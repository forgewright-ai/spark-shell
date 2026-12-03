#!/usr/bin/env python3
"""Public firewall requests preserve exact selections and complete policies."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from firewall_contract import FIELDS, schema, normalize, prepare
from firewall_nft import Refused
from firewall_transaction import POLICY_OFF

TARGET = 'firewall:' + 'a' * 64
RULE = {'id': 'b' * 32, 'direction': 'input', 'verdict': 'accept', 'protocol': 'tcp', 'port': 22, 'interface': 'eth0'}
ARGUMENTS = {'target': TARGET, 'rule': RULE['id'], 'direction': 'input', 'verdict': 'accept',
             'protocol': 'tcp', 'port': 443, 'interface': 'eth0'}


class Contract(unittest.TestCase):
    def setUp(self):
        self.observed = {'reference': TARGET, 'status': 'confirmed', 'policy': dict(POLICY_OFF, enabled=True, rules=[RULE]),
                         'saved_policy': None, 'undo_policy': POLICY_OFF}

    def change(self, tool, args):
        return prepare(tool, args, self.observed, 'c' * 64)

    def test_all_tools_have_bounded_public_schemas(self):
        self.assertEqual(len(FIELDS), 10)
        for tool in FIELDS:
            found = schema(tool)
            self.assertFalse(found['additionalProperties'])
            self.assertEqual(set(found['required']), set(found['properties']))
            self.assertTrue(all(value['type'] in ('string', 'integer') for value in found['properties'].values()))
            found['properties']['target']['pattern'] = 'poison'
            self.assertNotEqual(schema(tool)['properties']['target']['pattern'], 'poison')

    def test_invalid_and_private_fields_never_become_policies(self):
        for args in ({}, dict(ARGUMENTS, password='private'), dict(ARGUMENTS, target='label'),
                     dict(ARGUMENTS, port=True), dict(ARGUMENTS, port=-1), dict(ARGUMENTS, port=65536),
                     dict(ARGUMENTS, protocol='icmp'), dict(ARGUMENTS, interface='eth0\n'),
                     dict(ARGUMENTS, rule='B' * 32), dict(ARGUMENTS, command='whoami')):
            with self.subTest(keys=list(args)), self.assertRaises(Refused):
                normalize('firewall_rule', args)

    def test_stale_reference_and_missing_rule_never_select_similar_targets(self):
        for args in (dict(ARGUMENTS, target='firewall:' + 'b' * 64), dict(ARGUMENTS, rule='d' * 32)):
            with self.subTest(args=args), self.assertRaises(Refused):
                self.change('firewall_rule', args)
        with self.assertRaises(Refused):
            self.change('firewall_remove_rule', {'target': TARGET, 'rule': 'd' * 32})

    def test_rule_changes_preserve_order_other_rules_and_selected_identity(self):
        other = dict(RULE, id='d' * 32, interface='eth1')
        self.observed['policy']['rules'].append(other)
        before = copy.deepcopy(self.observed)
        output = self.change('firewall_rule', ARGUMENTS)
        self.assertEqual(output['action'], 'apply')
        self.assertEqual(output['reference'], TARGET)
        self.assertEqual(output['policy']['rules'], [dict(RULE, port=443), other])
        self.assertEqual(self.observed, before)
        output = self.change('firewall_remove_rule', {'target': TARGET, 'rule': RULE['id']})
        self.assertEqual(output['policy']['rules'], [other])

    def test_new_rule_and_all_ports_interfaces_have_unambiguous_meanings(self):
        output = self.change('firewall_rule', dict(ARGUMENTS, rule='new', protocol='any', port=0, interface=''))
        self.assertEqual(output['policy']['rules'][0], RULE)
        added = output['policy']['rules'][1]
        self.assertNotEqual(added['id'], RULE['id'])
        self.assertEqual(len(added['id']), 32)
        self.assertIsNone(added['port'])
        self.assertIsNone(added['interface'])

    def test_unresolved_native_absence_requires_explicit_reconciliation(self):
        self.observed.update(status='unresolved', unresolved='d' * 64)
        for tool in ('firewall_enable', 'firewall_disable', 'firewall_undo', 'firewall_confirm'):
            with self.subTest(tool=tool), self.assertRaises(Refused):
                self.change(tool, {'target': TARGET})
        output = self.change('firewall_reconcile', {'target': TARGET})
        self.assertEqual(output['action'], 'reconcile')
        self.assertIsNone(output['policy'])

    def test_native_absence_preserves_saved_rules_without_automatic_activation(self):
        self.observed.update(status='unmanaged', saved_policy=copy.deepcopy(self.observed['policy']), policy=POLICY_OFF, undo_policy=None)
        output = self.change('firewall_rule', ARGUMENTS)
        self.assertFalse(output['policy']['enabled'])
        self.assertEqual(output['policy']['rules'], [dict(RULE, port=443)])
        self.assertTrue(self.change('firewall_enable', {'target': TARGET})['policy']['enabled'])
        with self.assertRaises(Refused):
            self.change('firewall_undo', {'target': TARGET})

    def test_present_policy_adoption_has_a_distinct_authorized_contract(self):
        self.observed.update(status='adoptable', unresolved='d' * 64, undo_policy=None)
        for tool in ('firewall_reconcile', 'firewall_enable', 'firewall_cancel', 'firewall_confirm', 'firewall_undo'):
            with self.subTest(tool=tool), self.assertRaises(Refused):
                self.change(tool, {'target': TARGET})
        output = self.change('firewall_adopt', {'target': TARGET})
        self.assertEqual(output['action'], 'adopt')
        self.assertIsNone(output['policy'])
        self.observed.update(status='adopted', unresolved=None)
        self.assertEqual(self.change('firewall_disable', {'target': TARGET})['action'], 'apply')
        for tool in ('firewall_adopt', 'firewall_undo'):
            with self.subTest(tool=tool), self.assertRaises(Refused):
                self.change(tool, {'target': TARGET})

    def test_trial_changes_are_only_explicit_confirmation_or_cancellation(self):
        self.observed['status'] = 'trial'
        for tool in ('firewall_enable', 'firewall_disable', 'firewall_undo'):
            with self.subTest(tool=tool), self.assertRaises(Refused):
                self.change(tool, {'target': TARGET})
        for tool in ('firewall_confirm', 'firewall_cancel'):
            output = self.change(tool, {'target': TARGET})
            self.assertIsNone(output['policy'])
            self.assertEqual(output['action'], tool.removeprefix('firewall_'))
        self.observed['status'] = 'recovered'
        with self.assertRaises(Refused):
            self.change('firewall_confirm', {'target': TARGET})

    def test_complete_policy_bound_is_enforced_before_returning_a_change(self):
        self.observed['policy']['rules'] = [dict(RULE, id=format(index, '032x')) for index in range(128)]
        with self.assertRaises(Refused):
            self.change('firewall_rule', dict(ARGUMENTS, rule='new'))


if __name__ == '__main__':
    unittest.main()
