#!/usr/bin/env python3
"""Failure boundaries for durable firewall execution and restart readback."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import firewall_state as state
from firewall_nft import Refused
from firewall_transaction import POLICY_OFF, specification


def observation(spec=None, active=False, generation=10, confirmed=False):
    objects, rules, trials, table = [], [], {}, None
    if spec:
        table = {'name': 'spark_shell', 'handle': 100}
        objects.append({'table': table})
        names = ['input', 'output'] + ['c_' + spec[key] + '_' + suffix
            for key in ('previous_id', 'candidate_id') for suffix in ('i', 'o')]
        for index, name in enumerate(names):
            objects.append({'chain': {'name': name, 'handle': index + 1}})
            rules.append({'chain': name, 'handle': index + 10, 'expressions': ['fixed', index]})
        selector = 's_' + spec['selector_id']
        objects.append({'set': {'name': selector, 'handle': 30, 'elem': [1] if active else []}})
        trials[selector] = [{'timeout_ms': spec['seconds'] * 1000}] if active else []
    identity = {'boot': '00000000-0000-0000-0000-000000000001', 'namespace': 7,
                'objects': objects, 'native_rules': rules, 'native_trials': trials}
    found = {'table': table, 'objects': objects, 'identity': identity, 'generation': generation,
             'fingerprint': state.digest(identity)}
    module = Mock(identity={'device': 1, 'inode': 42})
    return {'snapshot': found, 'active': active, 'policy': copy.deepcopy(
            spec['candidate' if active or confirmed else 'previous'] if spec else POLICY_OFF),
            'binding': state.binding(found, module), 'handles': {'input': [10, 11], 'output': [12, 13]}}


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.spec = specification(POLICY_OFF, dict(POLICY_OFF, enabled=True))
        self.initial = observation()
        self.applied = observation(self.spec, active=True, generation=11)
        self.journal = Mock()
        self.journal.read.return_value = None
        self.native, self.module, self.authorized = Mock(), Mock(), Mock()
        self.domain = state.Firewall(self.journal, self.native, self.module, self.authorized)
        self.domain.observed = Mock(return_value=self.initial)
        self.reference = self.domain.select()['reference']

    def current(self, observed=None, confirmed=False):
        observed = observed or self.applied
        return {'spec': self.spec, 'confirmed': confirmed, 'binding': observed['binding'],
                'layout': state.layout(observed['snapshot']), 'receipt': 'a' * 64}

    def pending(self, action='apply', anchor=None):
        return {'action': action, 'spec': self.spec, 'confirmed': action == 'confirm',
                'before': self.initial['binding'], 'receipt': 'b' * 64, 'anchor': anchor}

    def apply(self):
        with patch.object(state, 'specification', return_value=self.spec), \
                patch.object(state, 'compile_trial', return_value=['compiled']), \
                patch.object(state, 'revalidate') as validate:
            self.domain.observed.side_effect = [self.initial, self.applied]
            output = self.domain.change('apply', self.reference, 'b' * 64, POLICY_OFF)
        return output, validate

    def test_complete_policy_validation_precedes_discovery_or_authorization(self):
        for policy in ({}, dict(POLICY_OFF, rules=[{'port': 0}]), dict(POLICY_OFF, enabled=1)):
            self.domain.observed.reset_mock()
            with self.subTest(policy=policy), self.assertRaises(Refused):
                self.domain.change('apply', self.reference, 'b' * 64, policy)
            self.domain.observed.assert_not_called()
            self.journal.save.assert_not_called()
            self.authorized.assert_not_called()
            self.native.transaction.assert_not_called()

    def test_stale_selection_and_reused_receipt_never_dispatch(self):
        self.domain.observed.return_value = observation(generation=12)
        with self.assertRaises(Refused):
            self.domain.change('apply', self.reference, 'b' * 64, POLICY_OFF)
        self.domain.state['last'] = {'receipt': 'b' * 64, 'status': 'not-applied'}
        reference = self.domain.select()['reference']
        with self.assertRaises(Refused):
            self.domain.change('apply', reference, 'b' * 64, POLICY_OFF)
        self.native.transaction.assert_not_called()
        self.journal.save.assert_not_called()

    def test_durable_intent_precedes_dispatch_and_verified_completion(self):
        events = []
        self.journal.save.side_effect = lambda value: events.append('pending' if value['pending'] else 'completed')
        self.native.transaction.side_effect = lambda *_: events.append('dispatch')
        self.authorized.side_effect = lambda: events.append('role')
        output, validate = self.apply()
        self.assertEqual(events, ['role', 'pending', 'role', 'dispatch', 'completed'])
        self.assertEqual(output, {'receipt': 'b' * 64, 'status': 'trial'})
        validate.assert_called_once_with(self.native, self.module, self.initial['binding'])
        self.native.transaction.assert_called_once_with(10, ['compiled'])

    def test_failed_intent_never_dispatches_or_changes_memory(self):
        self.journal.save.side_effect = Refused('disk unavailable')
        with self.assertRaises(Refused):
            self.apply()
        self.native.transaction.assert_not_called()
        self.assertIsNone(self.domain.state['pending'])

    def test_failed_completion_keeps_durable_intent_and_unconfirmed_outcome(self):
        self.journal.save.side_effect = [None, OSError('failed fsync')]
        with self.assertRaises(Refused) as caught:
            self.apply()
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertIsNotNone(self.domain.state['pending'])
        self.assertIsNone(self.domain.state['current'])
        self.assertIsNone(self.domain.state['last'])
        self.native.transaction.assert_called_once()

    def test_role_revocation_after_intent_never_dispatches(self):
        self.authorized.side_effect = [None, Refused('role revoked')]
        with self.assertRaises(Refused):
            self.apply()
        self.assertIsNotNone(self.domain.state['pending'])
        self.native.transaction.assert_not_called()
        self.assertEqual(self.journal.save.call_count, 1)

    def test_final_native_revalidation_failure_preserves_intent(self):
        with patch.object(state, 'compile_trial', return_value=[]), \
                patch.object(state, 'revalidate', side_effect=Refused('changed')):
            with self.assertRaises(Refused):
                self.domain.change('apply', self.reference, 'b' * 64, POLICY_OFF)
        self.native.transaction.assert_not_called()
        self.assertIsNotNone(self.domain.state['pending'])

    def test_failed_readback_never_reports_success(self):
        with patch.object(state, 'compile_trial', return_value=[]), patch.object(state, 'revalidate'):
            self.domain.observed.side_effect = [self.initial, Refused('device disappeared')]
            with self.assertRaises(Refused) as caught:
                self.domain.change('apply', self.reference, 'b' * 64, POLICY_OFF)
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertIsNotNone(self.domain.state['pending'])
        self.assertIsNone(self.domain.state['last'])

    def test_restart_reconciles_unchanged_intent_without_replaying_mutation(self):
        self.domain.state['pending'] = self.pending()
        self.domain.recover()
        self.assertEqual(self.domain.state['last'], {'receipt': 'b' * 64, 'status': 'not-applied'})
        self.assertIsNone(self.domain.state['pending'])
        self.native.transaction.assert_not_called()
        self.authorized.assert_not_called()

    def test_restart_verifies_exact_single_native_commit(self):
        self.domain.state['pending'] = self.pending()
        self.domain.observed.return_value = self.applied
        self.domain.recover()
        self.assertEqual(self.domain.state['last']['status'], 'trial')
        self.assertIsNone(self.domain.state['pending'])
        self.native.transaction.assert_not_called()

    def test_restart_preserves_intent_after_concurrent_edits_or_replacement(self):
        for change in ('boot', 'namespace', 'module', 'generation', 'anchor', 'during-readback'):
            self.domain.state = state.record(None)
            pending = self.pending(anchor=state.anchor(self.applied['snapshot'], self.spec, 'apply'))
            self.domain.state['pending'] = pending
            modified = copy.deepcopy(self.applied)
            if change in ('boot', 'namespace', 'module'):
                modified['binding'][change] = 'replaced'
            elif change == 'generation':
                modified['binding']['generation'] += 1
            elif change == 'anchor':
                modified['snapshot']['table']['handle'] += 1
            else:
                modified['binding']['generation'] += 1
            self.domain.observed.side_effect = [self.applied if change == 'during-readback' else modified, modified]
            with self.subTest(change=change), self.assertRaises(Refused) as caught:
                self.domain.recover()
            self.assertEqual(caught.exception.status, 'unconfirmed')
            self.assertEqual(self.domain.state['pending'], pending)
            self.assertIsNone(self.domain.state['last'])
        self.native.transaction.assert_not_called()
        self.journal.save.assert_not_called()

    def test_expired_trial_can_refresh_but_replaced_policy_cannot(self):
        self.domain.state['current'] = self.current()
        expired = observation(self.spec, generation=14)
        self.domain.observed.return_value = expired
        self.assertFalse(self.domain.select()['active'])
        for change in ('lifetime', 'layout', 'active'):
            modified = copy.deepcopy(expired)
            if change == 'lifetime':
                modified['binding']['module']['inode'] += 1
            elif change == 'layout':
                modified['snapshot']['objects'][1]['chain']['handle'] += 1
            else:
                modified['active'] = True
            self.domain.observed.return_value = modified
            with self.subTest(change=change), self.assertRaises(Refused):
                self.domain.select()

    def test_expiry_before_dispatch_reconciles_as_not_applied(self):
        self.domain.state['current'] = self.current()
        pending = self.pending('confirm')
        pending['before'] = self.applied['binding']
        self.domain.state['pending'] = pending
        self.domain.observed.return_value = observation(self.spec, generation=11)
        self.domain.recover()
        self.assertEqual(self.domain.state['last']['status'], 'not-applied')
        self.native.transaction.assert_not_called()

    def test_existing_unowned_table_is_not_adopted(self):
        self.domain.observed.return_value = self.applied
        with self.assertRaises(Refused):
            self.domain.select()
        self.native.transaction.assert_not_called()
        self.journal.save.assert_not_called()

    def test_undo_requires_the_current_confirmed_policy(self):
        with self.assertRaises(Refused):
            self.domain.change('undo', self.reference, 'b' * 64)
        self.domain.state['current'] = self.current()
        self.domain.observed.return_value = self.applied
        with self.assertRaises(Refused):
            self.domain.change('undo', self.domain.select()['reference'], 'b' * 64)
        self.native.transaction.assert_not_called()
        self.journal.save.assert_not_called()

    def test_inconsistent_journal_records_are_not_adopted(self):
        for change in ('phase', 'no-current', 'anchor', 'names', 'current', 'last'):
            value = state.record(None)
            value['current'] = self.current()
            value['pending'] = self.pending('confirm', state.anchor(self.applied['snapshot'], self.spec, 'confirm'))
            if change == 'phase': value['pending']['confirmed'] = False
            elif change == 'no-current': value['current'] = None
            elif change == 'anchor': value['pending']['anchor'] = None
            elif change == 'names': value['pending']['anchor']['chains']['external'] = 99
            elif change == 'current': value['current']['confirmed'] = 1
            else: value['last'] = {'receipt': 'b' * 64, 'status': 'success'}
            with self.subTest(change=change), self.assertRaises(Refused):
                state.record(value)

    def test_native_removal_exposes_absence_without_reactivating_old_policy(self):
        self.domain.state['current'] = self.current(confirmed=True)
        previous = copy.deepcopy(self.domain.state)
        self.domain.observed.return_value = observation(generation=12)
        selected = self.domain.select()
        self.assertEqual(selected['policy'], POLICY_OFF)
        self.assertEqual(selected['saved_policy'], self.spec['candidate'])
        self.assertIsNone(selected['snapshot']['table'])
        self.assertEqual(self.domain.state, previous)
        self.journal.save.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_explicit_absence_selection_is_journalled_before_recreation(self):
        self.domain.state['current'] = self.current(confirmed=True)
        self.domain.observed.return_value = self.initial
        selected = self.domain.select()['reference']
        original = copy.deepcopy(self.domain.state['current'])
        self.native.transaction.side_effect = Refused('interrupted before dispatch')
        with patch.object(state, 'compile_trial', return_value=[]), patch.object(state, 'revalidate'):
            with self.assertRaises(Refused):
                self.domain.change('apply', selected, 'b' * 64, POLICY_OFF)
        saved = state.record(self.domain.state)
        self.assertEqual(saved['current'], original)
        self.assertIsNone(saved['pending']['anchor'])
        self.assertTrue(state.absent(saved['pending']['before']))
        self.domain.recover()
        self.assertEqual(self.domain.state['current'], original)
        self.assertEqual(self.domain.state['last']['status'], 'not-applied')

    def test_interrupted_absent_policy_requires_authorized_nonreplaying_reconciliation(self):
        for reason in ('native-deletion', 'reboot', 'module-reload'):
            self.domain.state = state.record(None)
            self.domain.state['pending'] = self.pending()
            removed = observation(generation=12)
            if reason == 'reboot':
                removed['binding']['boot'] = '00000000-0000-0000-0000-000000000002'
                removed['snapshot']['identity']['boot'] = removed['binding']['boot']
                removed['binding']['state'] = state.digest(removed['snapshot']['identity'])
            elif reason == 'module-reload':
                removed['binding']['module']['inode'] += 1
            self.domain.observed.return_value = removed
            before = copy.deepcopy(self.domain.state)
            selected = self.domain.select()
            self.assertEqual(selected['unresolved'], 'b' * 64)
            self.assertEqual(self.domain.state, before)
            with self.assertRaises(Refused):
                self.domain.change('apply', selected['reference'], 'c' * 64, POLICY_OFF)
            with patch.object(state, 'revalidate') as revalidate:
                self.domain.change('reconcile', selected['reference'], 'c' * 64)
            self.assertEqual(revalidate.call_count, 2)
            self.assertIsNone(self.domain.state['pending'])
            self.assertEqual(self.domain.state['retired']['pending'], before['pending'])
            self.assertEqual(self.domain.state['retired']['receipt'], 'c' * 64)
            self.assertEqual(self.domain.state['last']['status'], 'reconciled')
            self.assertEqual(state.record(self.domain.state), self.domain.state)
            self.assertEqual(self.domain.select()['policy'], POLICY_OFF)
            self.assertEqual(self.domain.select()['saved_policy'], self.spec['candidate'])
        self.native.transaction.assert_not_called()
        self.assertEqual(self.authorized.call_count, 6)

    def test_reconciliation_refuses_stale_absence_and_retains_intent_on_save_failure(self):
        self.domain.state['pending'] = self.pending()
        self.domain.observed.return_value = observation(generation=12)
        selected = self.domain.select()
        original = copy.deepcopy(self.domain.state)
        for failure in ('stale', 'role', 'revoked-after-read', 'native', 'save'):
            self.journal.save.reset_mock(side_effect=True)
            self.authorized.reset_mock(side_effect=True)
            if failure == 'role': self.authorized.side_effect = Refused('role revoked')
            if failure == 'revoked-after-read': self.authorized.side_effect = [None, Refused('role revoked')]
            if failure == 'save': self.journal.save.side_effect = OSError('fsync failed')
            with patch.object(state, 'revalidate', side_effect=Refused('native edit') if failure == 'native' else None):
                with self.subTest(failure=failure), self.assertRaises(Refused):
                    self.domain.change('reconcile', self.reference if failure == 'stale' else selected['reference'], 'c' * 64)
            self.assertEqual(self.domain.state, original)
            if failure != 'save': self.journal.save.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_interrupted_cancellation_preserves_the_requested_previous_policy(self):
        self.domain.state['current'] = self.current()
        pending = self.pending('cancel', state.anchor(self.applied['snapshot'], self.spec, 'cancel'))
        pending['before'] = self.applied['binding']
        self.domain.state['pending'] = pending
        self.domain.observed.return_value = observation(generation=13)
        selected = self.domain.select()
        self.assertEqual(selected['saved_policy'], self.spec['previous'])
        with patch.object(state, 'revalidate'):
            self.domain.change('reconcile', selected['reference'], 'c' * 64)
        self.assertEqual(self.domain.select()['saved_policy'], self.spec['previous'])
        self.assertEqual(self.domain.state['retired']['pending'], pending)
        self.native.transaction.assert_not_called()


if __name__ == '__main__':
    unittest.main()
