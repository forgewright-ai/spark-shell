"""Root-owned firewall intent, exact selection and restart reconciliation.

The installed permission boundary supplies the journal, native connection,
module observation and current-role check. This layer accepts public policy
data only. Neither a command nor a caller-selected filename crosses it.
"""
import copy
import os
import re

from firewall import digest, discovery, snapshot, validate
from firewall_identity import validate as validate_binding, revalidate
from firewall_nft import Refused
from firewall_transaction import (POLICY_OFF, compile_trial, confirmation, prepare_transition,
                                  specification, validate_spec, verify, verify_snapshot)


def binding(found, module):
    module.check()
    return {'version': 1, 'boot': found['identity']['boot'], 'namespace': found['identity']['namespace'],
            'module': dict(module.identity), 'generation': found['generation'], 'state': found['fingerprint']}


def layout(found):
    """Stable owned objects; lease state is verified separately, exactly."""
    value = copy.deepcopy(found['identity'])
    value.pop('native_trials')
    for row in value['objects']:
        if 'set' in row:
            row['set'].pop('elem', None)
    return digest(value)


def token(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise Refused('choose an exact firewall operation receipt')
    return value


def absent(expected):
    identity = {'boot': expected['boot'], 'namespace': expected['namespace'],
                'objects': [], 'native_rules': [], 'native_trials': {}}
    return expected['state'] == digest(identity)


def intended_policy(pending):
    return copy.deepcopy(pending['spec']['previous' if pending['action'] == 'cancel' else 'candidate'])


def anchor(found, spec, action):
    names = {'input', 'output'} | {'c_' + spec['previous_id'] + '_' + suffix for suffix in ('i', 'o')}
    if action not in ('apply', 'undo'):
        names |= {'c_' + spec['candidate_id'] + '_' + suffix for suffix in ('i', 'o')}
    chains = {row['chain']['name']: row['chain']['handle'] for row in found['objects']
              if 'chain' in row and row['chain']['name'] in names}
    rules = {name: [rule['handle'] for rule in found['identity']['native_rules'] if rule['chain'] == name] for name in names}
    if set(chains) != names or any(not values for values in rules.values()):
        raise Refused('the original managed firewall identities are incomplete', 'unconfirmed')
    return {'table': found['table']['handle'], 'chains': chains, 'rules': rules}


def record(value):
    if value is None:
        return {'version': 1, 'current': None, 'pending': None, 'last': None, 'retired': None}
    if (not isinstance(value, dict) or set(value) not in ({'version', 'current', 'pending', 'last'}, {'version', 'current', 'pending', 'last', 'retired'})
            or type(value['version']) is not int or value['version'] != 1):
        raise Refused('the firewall journal needs administrator review')
    current, pending, last = value['current'], value['pending'], value['last']
    if current is not None:
        keys = {'spec', 'confirmed', 'binding', 'layout', 'receipt'}
        if (not isinstance(current, dict) or set(current) not in (keys, keys | {'undo'})
                or type(current['confirmed']) is not bool or type(current.get('undo', True)) is not bool):
            raise Refused('the confirmed firewall record is invalid')
        validate_spec(current['spec'])
        validate_binding(current['binding'])
        token(current['layout'])
        token(current['receipt'])
    if pending is not None:
        if (not isinstance(pending, dict) or set(pending) != {'action', 'spec', 'confirmed', 'before', 'receipt', 'anchor'}
                or pending['action'] not in ('apply', 'confirm', 'cancel', 'undo') or type(pending['confirmed']) is not bool):
            raise Refused('the pending firewall record is invalid')
        validate_spec(pending['spec'])
        validate_binding(pending['before'])
        token(pending['receipt'])
        if pending['confirmed'] != (pending['action'] == 'confirm'):
            raise Refused('the pending firewall phase is inconsistent')
        if pending['action'] in ('confirm', 'cancel') and (current is None or current['confirmed']
                or pending['spec'] != current['spec']):
            raise Refused('the pending firewall trial is not the recorded selection')
        if pending['action'] == 'undo' and (current is None or not current['confirmed'] or not current.get('undo', True)):
            raise Refused('the pending firewall undo has no confirmed selection')
        original = pending['anchor']
        if original is None and (pending['action'] != 'apply' or not absent(pending['before'])
                                 or pending['spec']['previous'] != POLICY_OFF):
            raise Refused('the pending initial firewall policy was not selected as absent')
        if original is not None and current is None:
            raise Refused('the pending firewall ownership record is incomplete')
        if original is not None:
            names = {'input', 'output'} | {'c_' + pending['spec']['previous_id'] + '_' + suffix for suffix in ('i', 'o')}
            if pending['action'] in ('confirm', 'cancel'):
                names |= {'c_' + pending['spec']['candidate_id'] + '_' + suffix for suffix in ('i', 'o')}
            if (not isinstance(original, dict) or set(original) != {'table', 'chains', 'rules'}
                    or not isinstance(original['chains'], dict) or not isinstance(original['rules'], dict)
                    or set(original['chains']) != names or set(original['rules']) != names
                    or any(not isinstance(values, list) or not 1 <= len(values) <= 144 for values in original['rules'].values())):
                raise Refused('the pending firewall identities are invalid')
            handles = [original['table'], *original['chains'].values(), *(handle for values in original['rules'].values() for handle in values)]
            if any(type(handle) is not int or not 0 < handle < 2**64 for handle in handles):
                raise Refused('the pending firewall handles are invalid')
    if last is not None:
        if (not isinstance(last, dict) or set(last) != {'receipt', 'status'}
                or last['status'] not in ('not-applied', 'trial', 'confirmed', 'recovered', 'reconciled', 'adopted')):
            raise Refused('the firewall outcome record is invalid')
        token(last['receipt'])
    retired = value.get('retired')
    if retired is not None:
        keys = {'current', 'pending', 'receipt'}
        if (not isinstance(retired, dict) or set(retired) not in (keys | {'absence'}, keys | {'adoption'})
                or retired['pending'] is None):
            raise Refused('the retired firewall intent is incomplete')
        record({'version': 1, 'current': retired['current'], 'pending': retired['pending'], 'last': None})
        observed = retired.get('absence', retired.get('adoption'))
        validate_binding(observed)
        if ('absence' in retired) != absent(observed):
            raise Refused('the retired firewall intent has no verified native absence')
        token(retired['receipt'])
    return copy.deepcopy(dict(value, retired=retired))


def bare(policy):
    """POLICY without network discovery's key: two policies that differ in it alone are one change."""
    return discovery(policy, False)


class Firewall:
    # whether network discovery's switch is on: the root entry reads its own file (firewall_root.discovery_on); off
    # where nothing says
    switch = staticmethod(lambda: False)

    def __init__(self, journal, native, module, authorized):
        self.journal, self.native, self.module, self.authorized = journal, native, module, authorized
        self.state = record(journal.read())
        # The receipt of an interrupted change whose outcome this read found.
        # Its record stays durable until the next authorized change writes.
        self.interrupted = None

    def observed(self, spec=None, confirmed=False):
        self.module.check()
        if spec is None:
            found = snapshot(self.native)
            result = {'snapshot': found, 'active': False, 'policy': copy.deepcopy(POLICY_OFF), 'handles': {}}
        else:
            result = verify(self.native, spec, confirmed)
        result['binding'] = binding(result['snapshot'], self.module)
        return result

    @staticmethod
    def same_lifetime(left, right):
        return all(left[key] == right[key] for key in ('boot', 'namespace', 'module'))

    def outcome(self, pending, observed):
        """The record a verified native result yields; the caller decides to write it."""
        if pending['anchor'] is not None and anchor(observed['snapshot'], pending['spec'], pending['action']) != pending['anchor']:
            raise Refused('the managed firewall identities were replaced; preserve native state', 'unconfirmed')
        if pending['action'] == 'cancel' and observed['active']:
            raise Refused('the native firewall trial cancellation is unconfirmed', 'unconfirmed')
        current = {'spec': pending['spec'], 'confirmed': pending['confirmed'],
                   'binding': observed['binding'], 'layout': layout(observed['snapshot']), 'receipt': pending['receipt']}
        status = 'confirmed' if current['confirmed'] else 'trial' if observed['active'] else 'recovered'
        return dict(self.state, current=current, pending=None, last={'receipt': pending['receipt'], 'status': status})

    def settle(self, pending, observed):
        state = self.outcome(pending, observed)
        self.journal.save(state)
        self.state = state
        return observed

    def resolved(self, state):
        self.interrupted, self.state = self.state['pending']['receipt'], state

    def recover(self):
        """Find an interrupted atomic write's outcome; never replay or record it.

        Status reads without authorization, so the outcome is held in memory
        only. The next authorized change writes it with its own intent.
        """
        pending = self.state['pending']
        if pending is None:
            return
        observed = self.observed()
        before, actual = pending['before'], observed['binding']
        if actual == before:
            self.resolved(dict(self.state, pending=None, last={'receipt': pending['receipt'], 'status': 'not-applied'}))
            return
        current = self.state['current']
        if (current is not None and self.same_lifetime(before, actual) and actual['generation'] == before['generation']):
            previous = self.observed(current['spec'], current['confirmed'])
            if (previous['binding'] == actual and not previous['active']
                    and layout(previous['snapshot']) == current['layout']):
                self.resolved(dict(self.state, pending=None, last={'receipt': pending['receipt'], 'status': 'not-applied'}))
                return
        if (not self.same_lifetime(before, actual) or before['generation'] == 2**32 - 1
                or actual['generation'] != before['generation'] + 1):
            raise Refused('the interrupted firewall change has concurrent native edits; preserve its recovery record', 'unconfirmed')
        verified = self.observed(pending['spec'], pending['confirmed'])
        if verified['binding']['generation'] != actual['generation']:
            raise Refused('native firewall state changed during recovery readback', 'unconfirmed')
        self.resolved(self.outcome(pending, verified))

    def select(self):
        try:
            self.recover()
        except Refused as error:
            if error.status != 'unconfirmed' or self.state['pending'] is None:
                raise
            observed = self.observed()
            if observed['snapshot']['table'] is not None:
                observed = self.adoption(observed)
            else:
                observed['saved_policy'] = intended_policy(self.state['pending'])
            # Reboot or native removal can end the policy while its historical
            # outcome remains unknown. Reading status never retires that intent.
            observed['unresolved'] = self.state['pending']['receipt']
            observed['reference'] = 'firewall:' + digest({'binding': observed['binding'], 'journal': self.state})
            return observed
        current = self.state['current']
        if current is None:
            observed = self.observed()
            if observed['snapshot']['table'] is not None:
                raise Refused('an existing native table is not owned by this journal; preserve it')
            if self.state['retired'] is not None:
                observed['saved_policy'] = intended_policy(self.state['retired']['pending'])
        else:
            observed = self.observed()
            if observed['snapshot']['table'] is None:
                # Native deletion or a reboot does not authorize reactivation.
                # Keep the old record, and expose a fresh absence selection.
                # Only an explicit apply may atomically create a new table.
                observed['saved_policy'] = copy.deepcopy(current['spec']['candidate' if current['confirmed'] else 'previous'])
                if self.state['retired'] is not None and current == self.state['retired']['current']:
                    observed['saved_policy'] = intended_policy(self.state['retired']['pending'])
                observed['reference'] = 'firewall:' + digest({'binding': observed['binding'], 'journal': self.state})
                return observed
            observed = self.observed(current['spec'], current['confirmed'])
            if (not self.same_lifetime(current['binding'], observed['binding'])
                    or layout(observed['snapshot']) != current['layout']):
                raise Refused('the managed firewall changed outside this record; preserve native policy')
            # The generation counts every program's commits in this namespace
            # (Docker, libvirt): only the owned state decides, and dispatch pins the fresh generation.
            if observed['active'] and current['binding']['state'] != observed['binding']['state']:
                raise Refused('the native firewall trial changed; wait for verified expiry or inspect native recovery', 'unconfirmed')
        observed['reference'] = 'firewall:' + digest({'binding': observed['binding'], 'journal': self.state})
        return observed

    def adoption(self, observed):
        """Offer fresh ownership only for a fully verified, inactive trial.

        Matching policy is not evidence about the interrupted operation or
        the lifetime of its table. All alternatives use this one snapshot;
        transport failures and cancellation are never retried here.
        """
        for recorded in (self.state['pending'], self.state['current']):
            if recorded is None:
                continue
            try:
                verified = verify_snapshot(self.native, recorded['spec'], observed['snapshot'], recorded['confirmed'])
            except Refused:
                continue
            if verified['active']:
                raise Refused('wait for the native firewall trial to expire before fresh adoption', 'unconfirmed')
            return dict(verified, binding=observed['binding'],
                        adoption={'spec': recorded['spec'], 'confirmed': recorded['confirmed']})
        raise Refused('the current native firewall does not match a complete recorded policy; preserve it', 'unconfirmed')

    def discovery(self, on, check=False):
        """Network discovery's rule with the switch: our firewall on and settled takes it in or out, applied, read
        back and confirmed; else nothing here changes. CHECK: only say what a change would meet. -> none (no firewall
        of ours, or it is off), same, left (a trial or a change cut short: network finishes it), changed (a table
        changed outside this record), ready (CHECK) or confirmed."""
        if type(on) is not bool or type(check) is not bool:
            raise Refused('choose network discovery on or off')
        try:
            observed = self.select()
        except Refused:
            return {'status': 'changed'}   # rules changed outside this record: nothing here acts on them
        if observed.get('unresolved') is not None or 'adoption' in observed or observed['active']:
            return {'status': 'left'}
        current = self.state['current']
        if observed['snapshot']['table'] is None or current is None or not observed['policy']['enabled']:
            return {'status': 'none'}
        policy = observed['policy']
        if bool(policy.get('discovery')) == on:
            return {'status': 'same'}
        if check:
            return {'status': 'ready'}
        self.change('apply', observed['reference'], os.urandom(32).hex(), discovery(policy, on), 30, on)
        observed = self.select()
        return self.change('confirm', observed['reference'], os.urandom(32).hex())

    def change(self, action, reference, receipt, candidate=None, seconds=30, switch=None):
        """SWITCH: network discovery's key, from the root entry alone (discovery); a caller's policy never holds it,
        and a change otherwise takes it from the switch as it is now."""
        if action not in ('apply', 'confirm', 'cancel', 'undo', 'reconcile', 'adopt'):
            raise Refused('choose a fixed firewall operation')
        token(receipt)
        if not isinstance(reference, str) or not re.fullmatch('firewall:[0-9a-f]{64}', reference):
            raise Refused('refresh and select the current firewall policy')
        if action == 'apply':
            candidate = validate(candidate)
            if 'discovery' in candidate and switch is None:
                raise Refused('network discovery is turned on and off by its own step')
            specification(POLICY_OFF, candidate, seconds)  # All public input precedes discovery and journal writes.
        elif candidate is not None or type(seconds) is not int or seconds != 30:
            raise Refused('confirmation and cancellation take only the selected firewall trial')
        observed = self.select()
        if reference != observed['reference']:
            raise Refused('the selected firewall state changed; refresh its policy')
        if any(value is not None and value['receipt'] == receipt for value in
               (self.state['current'], self.state['pending'], self.state['last'])):
            raise Refused('this firewall operation receipt was already used')
        retired = self.state['retired']
        if retired and receipt in (retired['receipt'], retired['pending']['receipt']):
            raise Refused('this firewall recovery receipt was already used')
        if action in ('reconcile', 'adopt'):
            adopting = action == 'adopt'
            if (observed.get('unresolved') is None
                    or adopting != (observed['snapshot']['table'] is not None)
                    or adopting and ('adoption' not in observed or observed['active'])):
                raise Refused('select verified native absence for reconciliation or the current inactive trial for fresh adoption')
            self.authorized()
            revalidate(self.native, self.module, observed['binding'])
            retired = {'current': self.state['current'], 'pending': self.state['pending'],
                       'adoption' if adopting else 'absence': observed['binding'], 'receipt': receipt}
            current = (dict(observed['adoption'], binding=observed['binding'], layout=layout(observed['snapshot']),
                            receipt=receipt, undo=False) if adopting else self.state['current'])
            state = dict(self.state, current=current, pending=None, retired=retired,
                         last={'receipt': receipt, 'status': 'adopted' if adopting else 'reconciled'})
            self.authorized()
            try:
                self.journal.save(state)
                self.state = state
                revalidate(self.native, self.module, observed['binding'])
                return self.state['last']
            except (Refused, OSError):
                raise Refused('firewall intent reconciliation could not be verified; retain both receipts', 'unconfirmed') from None
        if observed.get('unresolved') is not None:
            raise Refused('acknowledge native absence or explicitly adopt the current policy before another change')
        current = self.state['current']
        if observed['snapshot']['table'] is None:
            current = None
        if action == 'undo':
            if current is None or not current['confirmed'] or not current.get('undo', True):
                raise Refused('only the current confirmed firewall change can be undone')
            candidate = current['spec']['previous']
            if bare(candidate) == bare(current['spec']['candidate']):
                raise Refused('a change of network discovery alone has no undo; turn it on or off')
        if action in ('apply', 'undo'):
            candidate = discovery(candidate, self.switch() if switch is None else switch)
            if current is None:
                spec = specification(POLICY_OFF, candidate, seconds)
                commands = compile_trial(self.native, spec)
            else:
                spec, commands, original = prepare_transition(self.native, current['spec'], current['confirmed'], candidate, seconds)
                if binding(original, self.module) != observed['binding']:
                    raise Refused('native firewall state changed while preparing the complete policy')
            confirmed = False
        else:
            if current is None or current['confirmed'] or not observed['active']:
                raise Refused('the selected firewall trial is no longer active')
            spec, confirmed = current['spec'], action == 'confirm'
            commands = (confirmation(self.native, spec, observed['handles']) if confirmed
                        else [self.native.selector_element('s_' + spec['selector_id'])])
        if observed['binding']['generation'] == 2**32 - 1:
            raise Refused('refresh the native firewall generation before another change')
        pending = {'action': action, 'spec': spec, 'confirmed': confirmed, 'before': observed['binding'],
                   'receipt': receipt, 'anchor': anchor(observed['snapshot'], spec, action) if current else None}
        self.authorized()
        state = dict(self.state, pending=pending)
        self.journal.save(state)  # Durable before native dispatch; it also records an interrupted outcome.
        self.state, self.interrupted = state, None
        stage = 'before'
        try:
            revalidate(self.native, self.module, pending['before'])
            self.authorized()
            self.module.check()
            stage = 'dispatch'
            self.native.transaction(pending['before']['generation'], commands)
            stage = 'readback'
            verified = self.observed(spec, confirmed)
            if verified['binding']['generation'] != pending['before']['generation'] + 1:
                raise Refused('native firewall state changed before complete verification', 'unconfirmed')
            self.settle(pending, verified)
            return self.state['last']
        except Refused as error:
            if stage == 'before' or (stage == 'dispatch' and error.status != 'unconfirmed'):
                # Nothing was sent, or the kernel aborted the whole batch.
                state = dict(self.state, pending=None, last={'receipt': receipt, 'status': 'not-applied'})
                self.journal.save(state)
                self.state = state
                raise
            error.status = 'unconfirmed'
            raise
        except OSError:
            raise Refused('the firewall result could not be durably verified; retain its recovery receipt', 'unconfirmed') from None
