"""Root-owned firewall intent, exact selection and restart reconciliation.

The installed permission boundary supplies the journal, native connection,
module observation and current-role check. This layer accepts public policy
data only. Neither a command nor a caller-selected filename crosses it.
"""
import copy
import re

from firewall import digest, snapshot, validate
from firewall_identity import validate as validate_binding, revalidate
from firewall_nft import Refused
from firewall_transaction import (POLICY_OFF, compile_trial, confirmation, prepare_transition,
                                  specification, validate_spec, verify)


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
        return {'version': 1, 'current': None, 'pending': None, 'last': None}
    if (not isinstance(value, dict) or set(value) != {'version', 'current', 'pending', 'last'}
            or type(value['version']) is not int or value['version'] != 1):
        raise Refused('the firewall journal needs administrator review')
    current, pending, last = value['current'], value['pending'], value['last']
    if current is not None:
        if (not isinstance(current, dict) or set(current) != {'spec', 'confirmed', 'binding', 'layout', 'receipt'}
                or type(current['confirmed']) is not bool):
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
        if pending['action'] == 'undo' and (current is None or not current['confirmed']):
            raise Refused('the pending firewall undo has no confirmed selection')
        original = pending['anchor']
        if (original is None) != (current is None):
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
                or last['status'] not in ('not-applied', 'trial', 'confirmed', 'recovered')):
            raise Refused('the firewall outcome record is invalid')
        token(last['receipt'])
    return copy.deepcopy(value)


class Firewall:
    def __init__(self, journal, native, module, authorized):
        self.journal, self.native, self.module, self.authorized = journal, native, module, authorized
        self.state = record(journal.read())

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

    def settle(self, pending, observed):
        if pending['anchor'] is not None and anchor(observed['snapshot'], pending['spec'], pending['action']) != pending['anchor']:
            raise Refused('the managed firewall identities were replaced; preserve native state', 'unconfirmed')
        if pending['action'] == 'cancel' and observed['active']:
            raise Refused('the native firewall trial cancellation is unconfirmed', 'unconfirmed')
        current = {'spec': pending['spec'], 'confirmed': pending['confirmed'],
                   'binding': observed['binding'], 'layout': layout(observed['snapshot']), 'receipt': pending['receipt']}
        status = 'confirmed' if current['confirmed'] else 'trial' if observed['active'] else 'recovered'
        state = dict(self.state, current=current, pending=None, last={'receipt': pending['receipt'], 'status': status})
        self.journal.save(state)
        self.state = state
        return observed

    def recover(self):
        """Reconcile an interrupted atomic write; never replay it automatically."""
        pending = self.state['pending']
        if pending is None:
            return
        observed = self.observed()
        before, actual = pending['before'], observed['binding']
        if actual == before:
            state = dict(self.state, pending=None, last={'receipt': pending['receipt'], 'status': 'not-applied'})
            self.journal.save(state)
            self.state = state
            return
        current = self.state['current']
        if (current is not None and self.same_lifetime(before, actual) and actual['generation'] == before['generation']):
            previous = self.observed(current['spec'], current['confirmed'])
            if (previous['binding'] == actual and not previous['active']
                    and layout(previous['snapshot']) == current['layout']):
                state = dict(self.state, pending=None, last={'receipt': pending['receipt'], 'status': 'not-applied'})
                self.journal.save(state)
                self.state = state
                return
        if (not self.same_lifetime(before, actual) or before['generation'] == 2**32 - 1
                or actual['generation'] != before['generation'] + 1):
            raise Refused('the interrupted firewall change has concurrent native edits; preserve its recovery record', 'unconfirmed')
        verified = self.observed(pending['spec'], pending['confirmed'])
        if verified['binding']['generation'] != actual['generation']:
            raise Refused('native firewall state changed during recovery readback', 'unconfirmed')
        self.settle(pending, verified)

    def select(self):
        self.recover()
        current = self.state['current']
        if current is None:
            observed = self.observed()
            if observed['snapshot']['table'] is not None:
                raise Refused('an existing native table is not owned by this journal; preserve it')
        else:
            observed = self.observed(current['spec'], current['confirmed'])
            if (not self.same_lifetime(current['binding'], observed['binding'])
                    or layout(observed['snapshot']) != current['layout']):
                raise Refused('the managed firewall changed outside this record; preserve native policy')
            if observed['active'] and current['binding'] != observed['binding']:
                raise Refused('the native firewall trial changed; wait for verified expiry or inspect native recovery', 'unconfirmed')
        observed['reference'] = 'firewall:' + digest({'binding': observed['binding'], 'journal': self.state})
        return observed

    def change(self, action, reference, receipt, candidate=None, seconds=30):
        if action not in ('apply', 'confirm', 'cancel', 'undo'):
            raise Refused('choose a fixed firewall operation')
        token(receipt)
        if not isinstance(reference, str) or not re.fullmatch('firewall:[0-9a-f]{64}', reference):
            raise Refused('refresh and select the current firewall policy')
        if action == 'apply':
            candidate = validate(candidate)
            specification(POLICY_OFF, candidate, seconds)  # All public input precedes discovery and journal writes.
        elif candidate is not None or type(seconds) is not int or seconds != 30:
            raise Refused('confirmation and cancellation take only the selected firewall trial')
        observed = self.select()
        if reference != observed['reference']:
            raise Refused('the selected firewall state changed; refresh its policy')
        if any(value is not None and value['receipt'] == receipt for value in
               (self.state['current'], self.state['pending'], self.state['last'])):
            raise Refused('this firewall operation receipt was already used')
        current = self.state['current']
        if action == 'undo':
            if current is None or not current['confirmed']:
                raise Refused('only the current confirmed firewall change can be undone')
            candidate = current['spec']['previous']
        if action in ('apply', 'undo'):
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
        self.journal.save(state)  # Durable before native dispatch.
        self.state = state
        revalidate(self.native, self.module, pending['before'])
        self.authorized()
        self.module.check()
        try:
            self.native.transaction(pending['before']['generation'], commands)
            verified = self.observed(spec, confirmed)
            if verified['binding']['generation'] != pending['before']['generation'] + 1:
                raise Refused('native firewall state changed before complete verification', 'unconfirmed')
            self.settle(pending, verified)
            return self.state['last']
        except Refused as error:
            error.status = 'unconfirmed'
            raise
        except OSError:
            raise Refused('the firewall result could not be durably verified; retain its recovery receipt', 'unconfirmed') from None
