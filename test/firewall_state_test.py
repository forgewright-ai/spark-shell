#!/usr/bin/env python3
"""Failure boundaries for durable firewall execution and restart readback."""
import copy
from pathlib import Path
import sys
import os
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

    def test_another_programs_commit_keeps_an_active_trial_confirmable(self):
        self.apply()
        moved = observation(self.spec, active=True, generation=12)
        self.assertEqual(moved['binding']['state'], self.applied['binding']['state'])
        self.domain.observed.side_effect = None
        self.domain.observed.return_value = moved
        selected = self.domain.select()
        self.assertTrue(selected['active'])
        self.domain.observed.side_effect = [moved, moved, observation(self.spec, generation=13, confirmed=True)]
        with patch.object(state, 'confirmation', return_value=['confirm']), patch.object(state, 'revalidate'):
            self.assertEqual(self.domain.change('confirm', selected['reference'], 'c' * 64)['status'], 'confirmed')
        self.native.transaction.assert_called_with(12, ['confirm'])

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

    def test_journal_records_with_unknown_fields_or_orphan_intents_are_refused(self):
        apply_anchor = state.anchor(self.applied['snapshot'], self.spec, 'apply')
        undo_anchor = state.anchor(self.applied['snapshot'], self.spec, 'undo')
        cases = (('confirmed firewall record is invalid', dict(current=dict(self.current(), extra=1))),
                 ('pending firewall record is invalid', dict(pending=dict(self.pending(), extra=1))),
                 ('undo has no confirmed selection', dict(current=self.current(), pending=self.pending('undo', undo_anchor))),
                 ('ownership record is incomplete', dict(pending=self.pending('apply', apply_anchor))),
                 ('retired firewall intent is incomplete', dict(retired={'current': None, 'pending': None,
                     'receipt': 'c' * 64, 'absence': self.initial['binding']})))
        for pattern, change in cases:
            with self.subTest(pattern=pattern), self.assertRaisesRegex(Refused, pattern):
                state.record(dict(state.record(None), **change))

    def changed(self, receipt='b' * 64, after=None):
        with patch.object(state, 'specification', return_value=self.spec), \
                patch.object(state, 'compile_trial', return_value=['compiled']), patch.object(state, 'revalidate'):
            reference = self.domain.select()['reference']
            if after is not None:
                self.domain.observed.side_effect = [self.initial, after]
            return self.domain.change('apply', reference, receipt, POLICY_OFF)

    def test_an_unknown_operation_never_acts_on_an_active_trial(self):
        self.domain.state['current'] = self.current()
        self.domain.observed.return_value = self.applied
        with self.assertRaisesRegex(Refused, 'choose a fixed firewall operation'):
            self.domain.change('remove', self.domain.select()['reference'], 'c' * 64)
        self.authorized.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_a_retired_recovery_receipt_cannot_be_reused(self):
        self.domain.state['retired'] = {'current': None, 'pending': self.pending(), 'receipt': 'c' * 64,
                                        'absence': self.initial['binding']}
        with self.assertRaisesRegex(Refused, 'recovery receipt was already used'):
            self.changed('c' * 64)
        self.journal.save.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_an_exhausted_native_generation_never_dispatches(self):
        self.domain.observed.return_value = observation(generation=2 ** 32 - 1)
        with self.assertRaisesRegex(Refused, 'refresh the native firewall generation'):
            self.changed()
        self.journal.save.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_a_change_not_sent_or_aborted_by_the_kernel_keeps_no_recovery_intent(self):
        refused = Refused('native firewall state changed; refresh the selected policy')
        for failure in ('revalidate', 'role', 'kernel'):
            with self.subTest(failure=failure):
                self.domain.state = state.record(None)
                self.authorized.reset_mock(side_effect=True)
                self.native.transaction.reset_mock(side_effect=True)
                if failure == 'role': self.authorized.side_effect = [None, refused]
                if failure == 'kernel': self.native.transaction.side_effect = Refused('the native firewall transaction was refused')
                with patch.object(state, 'specification', return_value=self.spec), \
                        patch.object(state, 'compile_trial', return_value=['compiled']), \
                        patch.object(state, 'revalidate', side_effect=refused if failure == 'revalidate' else None), \
                        self.assertRaises(Refused) as caught:
                    self.domain.change('apply', self.reference, 'b' * 64, POLICY_OFF)
                self.assertEqual(caught.exception.status, 'failed')
                durable = self.journal.save.call_args.args[0]
                self.assertIsNone(durable['pending'])
                self.assertEqual(durable['last'], {'receipt': 'b' * 64, 'status': 'not-applied'})
                self.assertEqual(self.domain.state, durable)

    def test_another_commit_during_dispatch_is_unconfirmed(self):
        with self.assertRaisesRegex(Refused, 'changed before complete verification') as caught:
            self.changed(after=observation(self.spec, active=True, generation=12))
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertIsNotNone(self.domain.state['pending'])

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

    def adoptable(self, confirmed=False):
        self.domain.state['pending'] = self.pending()
        if confirmed:
            self.domain.state['current'] = self.current()
            self.domain.state['pending'] = self.pending('confirm', state.anchor(self.applied['snapshot'], self.spec, 'confirm'))
            self.domain.state['pending']['before'] = self.applied['binding']
        observed = observation(self.spec, generation=14, confirmed=confirmed)
        self.domain.observed.return_value = observed
        verification = patch.object(state, 'verify_snapshot', return_value=copy.deepcopy(observed))
        self.verify_snapshot = verification.start()
        self.addCleanup(verification.stop)
        return observed

    def test_fresh_adoption_retains_history_and_has_no_native_write_or_historical_undo(self):
        for confirmed in (False, True):
            self.domain.state = state.record(None)
            observed = self.adoptable(confirmed)
            before = copy.deepcopy(self.domain.state)
            selected = self.domain.select()
            self.assertEqual(self.domain.state, before)
            self.assertEqual(selected['policy'], observed['policy'])
            with patch.object(state, 'revalidate') as revalidate:
                result = self.domain.change('adopt', selected['reference'], 'c' * 64)
            self.assertEqual(result, {'receipt': 'c' * 64, 'status': 'adopted'})
            self.assertEqual(revalidate.call_count, 2)
            self.assertEqual(self.domain.state['retired']['pending'], before['pending'])
            self.assertEqual(self.domain.state['retired']['current'], before['current'])
            self.assertEqual(self.domain.state['retired']['adoption'], observed['binding'])
            self.assertFalse(self.domain.state['current']['undo'])
            self.assertEqual(state.record(self.domain.state), self.domain.state)
            self.journal.read.return_value = self.domain.state
            restarted = state.Firewall(self.journal, self.native, self.module, self.authorized)
            restarted.observed = self.domain.observed
            refreshed = restarted.select()
            self.assertEqual(refreshed['policy'], observed['policy'])
            with self.assertRaises(Refused):
                restarted.change('undo', refreshed['reference'], 'd' * 64)
        self.native.transaction.assert_not_called()

    def test_adoption_after_replacement_requires_a_new_selection(self):
        original = self.adoptable()
        selected = self.domain.select()
        for change in ('module', 'boot', 'namespace', 'generation', 'state', 'journal'):
            modified = copy.deepcopy(original)
            if change == 'module': modified['binding']['module']['inode'] += 1
            elif change == 'boot': modified['binding']['boot'] = '00000000-0000-0000-0000-000000000002'
            elif change in ('namespace', 'generation'): modified['binding'][change] += 1
            elif change == 'state': modified['binding']['state'] = 'd' * 64
            else: self.domain.state['last'] = {'receipt': 'e' * 64, 'status': 'recovered'}
            self.domain.observed.return_value = modified
            with self.subTest(change=change), self.assertRaises(Refused):
                self.domain.change('adopt', selected['reference'], 'c' * 64)
            self.assertNotEqual(self.domain.select()['reference'], selected['reference'])
        self.journal.save.assert_not_called()
        self.authorized.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_adoption_refuses_active_trials_or_unknown_policy(self):
        self.adoptable()
        for error in ('active', 'unknown'):
            if error == 'active': self.verify_snapshot.return_value['active'] = True
            else: self.verify_snapshot.side_effect = Refused('unknown native expression', 'unconfirmed')
            with self.subTest(error=error), self.assertRaises(Refused) as caught:
                self.domain.select()
            self.assertEqual(caught.exception.status, 'unconfirmed')
        self.journal.save.assert_not_called()
        self.native.transaction.assert_not_called()

    def test_adoption_can_verify_the_recorded_policy_before_an_interrupted_transition(self):
        observed = self.adoptable()
        self.domain.state['current'] = self.current(observed)
        before = self.domain.state['current']
        self.verify_snapshot.side_effect = [Refused('pending policy differs', 'unconfirmed'), observed]
        selected = self.domain.select()
        self.assertEqual(selected['adoption'], {'spec': before['spec'], 'confirmed': before['confirmed']})
        calls = self.verify_snapshot.call_args_list
        self.assertIs(calls[0].args[2], calls[1].args[2])
        self.native.transaction.assert_not_called()

    def test_adoption_failure_never_writes_native_state_or_discards_old_intent(self):
        self.adoptable()
        selected = self.domain.select()
        before = copy.deepcopy(self.domain.state)
        for failure in ('role', 'role-after-read', 'native', 'save-before-rename', 'save-after-rename', 'post-read'):
            self.domain.state = copy.deepcopy(before)
            self.journal.save.reset_mock(side_effect=True)
            self.authorized.reset_mock(side_effect=True)
            self.journal.read.return_value = copy.deepcopy(before)
            if failure == 'role': self.authorized.side_effect = Refused('denied')
            if failure == 'role-after-read': self.authorized.side_effect = [None, Refused('revoked')]
            def save(value):
                if failure != 'save-before-rename': self.journal.read.return_value = copy.deepcopy(value)
                if failure.startswith('save-'): raise OSError('sync failed')
            self.journal.save.side_effect = save
            readback = [None, Refused('changed')] if failure == 'post-read' else Refused('changed') if failure == 'native' else None
            with patch.object(state, 'revalidate', side_effect=readback), self.subTest(failure=failure), self.assertRaises(Refused) as caught:
                self.domain.change('adopt', selected['reference'], 'c' * 64)
            if failure.startswith('save-') or failure == 'post-read':
                self.assertEqual(caught.exception.status, 'unconfirmed')
            durable = state.record(self.journal.read())
            historical = durable['pending'] or durable['retired']['pending']
            self.assertEqual(historical, before['pending'])
            if durable['pending'] is None: self.assertFalse(durable['current']['undo'])
        self.native.transaction.assert_not_called()

    def test_adopted_baseline_is_the_only_undo_for_a_subsequent_change(self):
        observed = self.adoptable(confirmed=True)
        self.module.identity = observed['binding']['module']
        with patch.object(state, 'revalidate'):
            self.domain.change('adopt', self.domain.select()['reference'], 'c' * 64)
        candidate = dict(POLICY_OFF, inbound='accept')
        spec = specification(observed['policy'], candidate)
        spec['previous_id'] = self.spec['candidate_id']
        verified = observation(spec, generation=15, active=True)
        # The native transition preserves base chains and the adopted policy.
        with patch.object(state, 'prepare_transition', return_value=(spec, ['compiled'], observed['snapshot'])), \
                patch.object(state, 'anchor', return_value={'original': True}), patch.object(state, 'revalidate'):
            selected = self.domain.select()
            self.domain.observed.side_effect = [observed, observed, verified]
            self.domain.change('apply', selected['reference'], 'd' * 64, candidate)
        self.assertNotIn('undo', self.domain.state['current'])
        self.assertEqual(self.domain.state['current']['spec']['previous'], observed['policy'])
        self.assertEqual(self.domain.state['retired']['pending']['receipt'], 'b' * 64)


# v0.238.3's policy check, as an older installed helper holds it: the four keys exactly
OLDER = """
def validate(policy):
    if (not isinstance(policy, dict) or set(policy) != {'enabled', 'inbound', 'outbound', 'rules'}
            or type(policy['enabled']) is not bool or policy['inbound'] not in ('accept', 'drop')
            or policy['outbound'] not in ('accept', 'drop') or not isinstance(policy['rules'], list)):
        raise Refused('provide a complete, bounded managed firewall policy')
    return policy
"""


class Discovery(unittest.TestCase):
    """Network discovery's rule: a key of the stored policy, stored only while on, filled in by the helper, flipped by
    the step's root entry alone, and compiled after the person's rules and before the default"""

    def setUp(self):
        self.on = dict(POLICY_OFF, enabled=True)
        self.journal = Mock()
        self.journal.read.return_value = None
        self.domain = state.Firewall(self.journal, Mock(), Mock(), Mock())

    def test_the_key_is_stored_only_when_true_and_a_journal_of_today_stays_valid(self):
        from firewall import validate, discovery
        self.assertEqual(validate(self.on), self.on)   # v0.238.3's policy, read by the new helper
        self.assertEqual(validate(dict(self.on, discovery=True))['discovery'], True)
        for bad in (False, 'yes', 1, None):
            with self.subTest(bad=bad), self.assertRaises(Refused):
                validate(dict(self.on, discovery=bad))
        self.assertNotIn('discovery', discovery(dict(self.on, discovery=True), False))
        spec = specification(POLICY_OFF, self.on)   # a v0.238.3 journal's current record
        journal = {'version': 1, 'current': {'spec': spec, 'confirmed': True, 'binding': observation(spec)['binding'],
                   'layout': 'a' * 64, 'receipt': 'c' * 64}, 'pending': None, 'last': None}
        with patch.object(state, 'validate_binding'):
            self.assertEqual(state.record(journal)['current']['spec']['candidate'], self.on)

    def test_an_older_helper_refuses_a_journal_with_the_key_and_writes_nothing(self):
        older = {'Refused': Refused}
        exec(OLDER, older)
        older['validate'](self.on)
        with self.assertRaises(Refused):
            older['validate'](dict(self.on, discovery=True))   # its status read fails; the rules in place stay

    def compiled(self, policy):
        from firewall import compile_policy
        native = Mock()
        native.chain.side_effect = lambda chain: ('chain', chain)
        native.filter.side_effect = lambda chain, verdict, protocol='any', port=None, interface=None, direction='input': ('filter', chain, verdict, protocol, port, interface)
        native.established.side_effect = lambda chain: ('established', chain)
        native.dhcp_client.side_effect = lambda chain, family, direction: ('dhcp', chain, family)
        native.mdns.side_effect = lambda chain, family, direction: ('mdns', chain, family, direction)
        return compile_policy(native, 'a' * 32, policy)

    def test_the_rule_follows_the_person_s_rules_and_the_built_ins_and_comes_before_the_default(self):
        rule = {'id': 'b' * 32, 'direction': 'input', 'verdict': 'drop', 'protocol': 'udp', 'port': 5353, 'interface': None}
        policy = dict(self.on, rules=[rule], discovery=True)
        for suffix, direction in (('i', 'input'), ('o', 'output')):
            chain = 'c_' + 'a' * 32 + '_' + suffix
            got = [c for c in self.compiled(policy) if c[1] == chain]
            kinds = [c[0] for c in got]
            self.assertEqual(kinds[-3:], ['mdns', 'mdns', 'filter'], got)   # then the default
            self.assertEqual(got[-3][2:], (4, direction))
            self.assertEqual(got[-2][2:], (6, direction))
            if direction == 'input':   # a drop of the person's own comes first and wins
                self.assertEqual(got[1], ('filter', chain, 'drop', 'udp', 5353, None))
        self.assertNotIn('mdns', [c[0] for c in self.compiled(dict(self.on, rules=[rule]))])
        self.assertNotIn('mdns', [c[0] for c in self.compiled(dict(POLICY_OFF, discovery=True))])   # the firewall off: nothing

    def test_the_native_rule_matches_udp_5353_to_the_two_group_addresses_alone(self):
        from firewall_nft import Nft
        native = Nft.__new__(Nft)
        seen = []
        native._rule = lambda chain, handle: __import__('contextlib').nullcontext('rule')
        native._expression = lambda rule, kind, integers=(), strings=(), blobs=(): seen.append((kind, integers, blobs))
        native._rule_message = lambda rule: 'message'
        for family, offset, group in ((4, 16, bytes([224, 0, 0, 251])), (6, 24, bytes.fromhex('ff0200000000000000000000000000fb'))):
            seen.clear()
            native.mdns('c_x_i', family, 'input')
            self.assertIn(('payload', ((1, 1), (2, 1), (3, offset), (4, len(group))), ()), seen)
            self.assertIn(('cmp', ((1, 1), (2, 0)), ((3, group),)), seen)
            self.assertIn(('cmp', ((1, 1), (2, 0)), ((3, bytes([17])),)), seen)   # udp
            self.assertIn(('cmp', ((1, 1), (2, 0)), ((3, (5353).to_bytes(2, 'big')),)), seen)
            self.assertEqual(seen[-1], ('immediate', ((1, 0), (3, 1)), ()))
        for family, direction in ((5, 'input'), (4, 'forward')):
            with self.assertRaises(Refused):
                native.mdns('c_x_i', family, direction)

    def test_a_caller_never_sends_the_key(self):
        with self.assertRaisesRegex(Refused, 'its own step'):
            self.domain.change('apply', 'firewall:' + 'a' * 64, 'b' * 64, dict(self.on, discovery=True))
        from firewall_root import arguments, PermissionRefused
        import json
        request = {'action': 'apply', 'reference': 'firewall:' + 'a' * 64, 'receipt': 'b' * 64,
                   'policy': dict(self.on, discovery=True), 'seconds': 30}
        with self.assertRaises(PermissionRefused):
            arguments(['change', json.dumps(request)])
        self.assertEqual(arguments(['discovery', 'on']), {'discovery': True, 'check': False})
        self.assertEqual(arguments(['discovery', 'off', 'check']), {'discovery': False, 'check': True})
        for argv in (['discovery'], ['discovery', 'yes'], ['discovery', 'on', 'now'], ['discovery', 'on', 'check', 'x']):
            with self.assertRaises(PermissionRefused):
                arguments(argv)

    def apply_with(self, switch, candidate, own=None):
        """the firewall applied with the switch as SWITCH: the candidate compiled"""
        self.domain = state.Firewall(self.journal, Mock(), Mock(), Mock())
        self.domain.switch = lambda: switch
        self.domain.observed = Mock(side_effect=[observation(), observation(), observation(generation=11)])
        reference = self.domain.select()['reference']
        compiled = []
        with patch.object(state, 'specification', side_effect=lambda previous, c, seconds=30: compiled.append(c) or specification(previous, c, seconds)), \
                patch.object(state, 'compile_trial', return_value=['compiled']), patch.object(state, 'revalidate'), \
                patch.object(state.Firewall, 'settle'):
            self.domain.change('apply', reference, 'b' * 64, candidate, 30, own)
        return compiled[-1]

    def test_a_settings_file_moved_aside_at_off_reads_off_and_the_next_apply_holds_no_key(self):
        import firewall_root, tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "avahi-daemon.conf"
            with patch.object(firewall_root, "DISCOVERY", path):
                self.assertFalse(firewall_root.discovery_on())   # gone: moved aside as .kept by the step's off
                (Path(folder) / "avahi-daemon.conf.kept").write_text("# mine\n")
                self.assertFalse(firewall_root.discovery_on())
                path.write_text("# not root's\n")
                self.assertEqual(firewall_root.discovery_on(), os.getuid() == 0)   # a file only root owns counts
                path.unlink()
                self.assertNotIn('discovery', self.apply_with(firewall_root.discovery_on(), self.on))

    def test_the_firewall_turned_on_after_discovery_takes_the_rule_and_without_it_none(self):
        self.assertEqual(self.apply_with(True, self.on).get('discovery'), True)
        self.journal.reset_mock()
        self.assertNotIn('discovery', self.apply_with(False, self.on))

    def settled(self, policy, active=False):
        spec = specification(POLICY_OFF, policy)
        observed = observation(spec, active=active, confirmed=not active)
        self.domain.state['current'] = {'spec': spec, 'confirmed': not active, 'binding': observed['binding'],
                                        'layout': state.layout(observed['snapshot']), 'receipt': 'a' * 64}
        self.domain.observed = Mock(return_value=observed)
        return observed

    def test_discovery_after_the_firewall_applies_reads_back_and_confirms_the_rule_and_off_takes_it_out(self):
        for on, policy in ((True, self.on), (False, dict(self.on, discovery=True))):
            self.settled(policy)
            calls = []
            with patch.object(state.Firewall, 'change', side_effect=lambda *a: calls.append(a) or {'status': 'confirmed'}):
                self.assertEqual(self.domain.discovery(on, check=True), {'status': 'ready'})
                self.assertEqual(calls, [])   # a check changes nothing
                self.assertEqual(self.domain.discovery(on), {'status': 'confirmed'})
            self.assertEqual([c[0] for c in calls], ['apply', 'confirm'])
            self.assertEqual(calls[0][3].get('discovery', False), on)
            self.assertEqual(calls[0][5], on)

    def test_a_trial_a_change_cut_short_or_a_changed_table_leaves_the_firewall_alone(self):
        with patch.object(state.Firewall, 'change') as change:
            self.settled(self.on, active=True)
            self.assertEqual(self.domain.discovery(True), {'status': 'left'})
            self.domain.select = Mock(side_effect=Refused('the managed firewall changed outside this record'))
            self.assertEqual(self.domain.discovery(True), {'status': 'changed'})
            self.domain.select = Mock(return_value=dict(observation(), unresolved='c' * 64))
            self.assertEqual(self.domain.discovery(True), {'status': 'left'})
            change.assert_not_called()

    def test_the_firewall_off_or_not_ours_takes_no_rule(self):
        with patch.object(state.Firewall, 'change') as change:
            self.domain.observed = Mock(return_value=observation())
            self.assertEqual(self.domain.discovery(True), {'status': 'none'})
            self.settled(POLICY_OFF)
            self.assertEqual(self.domain.discovery(True), {'status': 'none'})
            self.settled(dict(self.on, discovery=True))
            self.assertEqual(self.domain.discovery(True), {'status': 'same'})
            change.assert_not_called()

    def test_a_change_of_the_key_alone_has_no_undo(self):
        spec = specification(self.on, dict(self.on, discovery=True))
        observed = observation(spec, confirmed=True)
        self.domain.state['current'] = {'spec': spec, 'confirmed': True, 'binding': observed['binding'],
                                        'layout': state.layout(observed['snapshot']), 'receipt': 'a' * 64}
        self.domain.observed = Mock(return_value=observed)
        with self.assertRaisesRegex(Refused, 'no undo'):
            self.domain.change('undo', self.domain.select()['reference'], 'b' * 64)
        self.journal.save.assert_not_called()

    def test_the_public_status_never_holds_the_key(self):
        import firewall_root
        spec = specification(self.on, dict(self.on, discovery=True))
        domain = Mock(state={'current': {'spec': spec, 'confirmed': True, 'receipt': 'a' * 64}, 'last': None, 'retired': None}, interrupted=None)
        observed = observation(spec, confirmed=True)
        observed['reference'] = 'firewall:' + 'a' * 64
        observed['policy'] = dict(self.on, discovery=True)
        observed['snapshot'].update(other_tables=[], other_chains=[], live_trials={})
        with patch('firewall_owners.evidence', return_value={}):
            got = firewall_root.public(domain, observed)
        self.assertEqual(got['policy'], self.on)
        self.assertIsNone(got['undo_policy'])   # a change of the switch alone has no undo


if __name__ == '__main__':
    unittest.main()
