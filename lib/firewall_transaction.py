"""Compile and verify one bounded, recoverable managed-policy replacement.

The caller owns authorization, the original native binding and the durable
intent. This module neither dispatches nor elevates. Existing base chains
retain their native incarnations and ordering relative to foreign hooks.
"""
import copy
import re
import struct
import uuid

from firewall import compile_policy, snapshot, validate
from firewall_nft import Refused, TABLE
from firewall_readback import expressions, unique


def specification(previous, candidate, seconds=30):
    previous, candidate = validate(previous), validate(candidate)
    if type(seconds) is not int or not 15 <= seconds <= 60:
        raise Refused('choose a firewall recovery period between 15 and 60 seconds')
    return {'version': 1, 'previous': previous, 'candidate': candidate, 'seconds': seconds,
            'previous_id': uuid.uuid4().hex, 'candidate_id': uuid.uuid4().hex, 'selector_id': uuid.uuid4().hex}


def validate_spec(value):
    if (not isinstance(value, dict) or set(value) != {'version', 'previous', 'candidate', 'seconds',
            'previous_id', 'candidate_id', 'selector_id'} or type(value['version']) is not int or value['version'] != 1
            or type(value['seconds']) is not int or not 15 <= value['seconds'] <= 60):
        raise Refused('the firewall trial record is invalid')
    identities = [value[key] for key in ('previous_id', 'candidate_id', 'selector_id')]
    if (any(not isinstance(part, str) or not re.fullmatch('[0-9a-f]{32}', part) for part in identities)
            or len(set(identities)) != 3):
        raise Refused('the firewall trial identities are invalid')
    validate(value['previous'])
    validate(value['candidate'])
    return copy.deepcopy(value)


def compile_trial(native, spec, confirmed=False):
    spec = validate_spec(spec)  # Validate both full policies before allocating any message.
    if type(confirmed) is not bool:
        raise Refused('choose a valid firewall trial phase')
    commands = [native.create_table()]
    commands.extend(compile_policy(native, spec['previous_id'], spec['previous']))
    commands.extend(compile_policy(native, spec['candidate_id'], spec['candidate']))
    selector = 's_' + spec['selector_id']
    commands.append(native.selector(selector))
    if not confirmed:
        commands.append(native.selector_element(selector, spec['seconds'] * 1000))
    for direction, suffix in (('input', 'i'), ('output', 'o')):
        target = 'c_' + spec['candidate_id'] + '_' + suffix
        fallback = 'c_' + spec['previous_id'] + '_' + suffix
        commands.extend((native.chain(direction), native.dispatch(direction, target, selector),
                         native.dispatch(direction, target if confirmed else fallback)))
    return commands


def prepare_transition(native, previous, confirmed, candidate, seconds=30):
    """Retain base hooks and the active policy; replace inactive owned objects.

    The returned snapshot is the original observation for the caller's
    module/generation guard. Building these commands changes no native state.
    """
    candidate = validate(candidate)
    prepared = specification(POLICY_OFF, candidate, seconds)
    current = verify(native, previous, confirmed)
    if current['active']:
        raise Refused('confirm or cancel the current firewall trial before another change')
    active = 'candidate_id' if confirmed else 'previous_id'
    inactive = 'previous_id' if confirmed else 'candidate_id'
    prepared['previous_id'] = previous[active]
    prepared['previous'] = current['policy']
    validate_spec(prepared)
    commands = compile_policy(native, prepared['candidate_id'], prepared['candidate'])
    selector = 's_' + prepared['selector_id']
    commands.extend((native.selector(selector), native.selector_element(selector, seconds * 1000)))
    for direction, suffix in (('input', 'i'), ('output', 'o')):
        commands.extend((native.dispatch(direction, 'c_' + prepared['candidate_id'] + '_' + suffix,
                                         selector, current['handles'][direction][0]),
                         native.dispatch(direction, 'c_' + prepared['previous_id'] + '_' + suffix,
                                         handle=current['handles'][direction][1])))
    objects = current['snapshot']['objects']
    for suffix in ('i', 'o'):
        name = 'c_' + previous[inactive] + '_' + suffix
        for handle in current['handles'][name]:
            commands.append(native.delete_rule(name, handle))
        handle = next(row['chain']['handle'] for row in objects if 'chain' in row and row['chain']['name'] == name)
        commands.append(native.delete_chain(handle))
    old_selector = next(row['set']['handle'] for row in objects if 'set' in row)
    commands.append(native.delete_selector(old_selector))
    return prepared, commands, current['snapshot']


POLICY_OFF = {'enabled': False, 'inbound': 'drop', 'outbound': 'accept', 'rules': []}


def expected_rules(commands):
    found = {}
    for command in commands:
        if struct.unpack_from('=H', command, 4)[0] != 0xa06:
            continue
        fields = unique(command[20:])
        chain = fields[2][1][:-1].decode('ascii')
        found.setdefault(chain, []).append(expressions(fields[4][1]))
    return found


def verify(native, spec, confirmed=False):
    """Complete native readback, including fixed dispatchers and lease timeout.

    Returned handles are observations, never dispatch permission. The caller
    must retain the original generation and module binding before any write.
    """
    spec = validate_spec(spec)
    return verify_snapshot(native, spec, snapshot(native), confirmed)


def verify_snapshot(native, spec, found, confirmed=False):
    """Check one complete observation without rereading or writing native state."""
    spec = validate_spec(spec)
    expected = expected_rules(compile_trial(native, spec, confirmed=confirmed))
    if found['table'] is None:
        raise Refused('the managed firewall table disappeared', 'unconfirmed')
    regular = {'c_' + spec[key] + '_' + suffix for key in ('previous_id', 'candidate_id') for suffix in ('i', 'o')}
    chains, tables, selectors = {}, [], []
    for object_ in found['objects']:
        if not isinstance(object_, dict) or len(object_) != 1:
            raise Refused('the managed firewall contains an unsupported object', 'unconfirmed')
        kind, value = next(iter(object_.items()))
        if not isinstance(value, dict):
            raise Refused('the managed firewall object is invalid', 'unconfirmed')
        if kind == 'table':
            if set(value) != {'family', 'name', 'handle'} or value['family'] != 'inet' or value['name'] != TABLE:
                raise Refused('the managed firewall table properties changed', 'unconfirmed')
            tables.append(value)
        elif kind == 'chain':
            name = value.get('name')
            if name not in regular | {'input', 'output'} or name in chains:
                raise Refused('the managed firewall chain identity changed', 'unconfirmed')
            keys = {'family', 'table', 'name', 'handle'}
            if name in ('input', 'output'):
                keys |= {'type', 'hook', 'prio', 'policy'}
                if (value.get('type'), value.get('hook'), value.get('prio'), value.get('policy')) != ('filter', name, 0, 'accept'):
                    raise Refused('the native firewall hook changed', 'unconfirmed')
            if set(value) != keys or value['family'] != 'inet' or value['table'] != TABLE:
                raise Refused('the managed firewall chain properties changed', 'unconfirmed')
            chains[name] = value
        elif kind == 'set':
            if (set(value) - {'family', 'table', 'name', 'handle', 'type', 'flags', 'elem'}
                    or value.get('family') != 'inet' or value.get('table') != TABLE
                    or value.get('name') != 's_' + spec['selector_id'] or value.get('type') != 'integer'
                    or value.get('flags') != ['timeout']):
                raise Refused('the native firewall trial selector changed', 'unconfirmed')
            selectors.append(value)
        elif kind != 'rule':
            raise Refused('the managed firewall contains an unsupported object', 'unconfirmed')
    if len(tables) != 1 or len(selectors) != 1 or set(chains) != regular | {'input', 'output'}:
        raise Refused('the managed firewall structure is incomplete', 'unconfirmed')
    observed, handles = {}, {}
    all_handles = [row.get('handle') for row in [*tables, *selectors, *chains.values()]]
    for rule in found['identity']['native_rules']:
        # Position is native list metadata; ordering is verified below. No
        # caller compatibility/userdata/unknown attribute is silently ignored.
        if any(kind & 0x3fff not in (1, 2, 3, 4, 6, 8) for kind, _ in rule['attributes']):
            raise Refused('the managed firewall rule has unsupported native attributes', 'unconfirmed')
        observed.setdefault(rule['chain'], []).append(rule['expressions'])
        handles.setdefault(rule['chain'], []).append(rule['handle'])
        all_handles.append(rule['handle'])
    if (any(type(handle) is not int or not 0 < handle < 2**64 for handle in all_handles)
            or len(set(all_handles[1:])) != len(all_handles[1:]) or observed != expected):
        raise Refused('native firewall rules differ from the prepared policy', 'unconfirmed')
    trial = found['identity']['native_trials'].get('s_' + spec['selector_id'])
    if trial not in ([], [{'timeout_ms': spec['seconds'] * 1000}]) or confirmed and trial:
        raise Refused('the native firewall trial lifetime differs from the prepared policy', 'unconfirmed')
    return {'snapshot': found, 'handles': handles, 'active': bool(trial),
            'policy': spec['candidate'] if confirmed or trial else spec['previous']}


def confirmation(native, spec, handles):
    """Strict deletion fails atomically if the native trial has expired."""
    spec = validate_spec(spec)
    if (not isinstance(handles, dict) or any(not isinstance(handles.get(direction), list)
            or len(handles[direction]) != 2 or any(type(value) is not int or not 0 < value < 2**64 for value in handles[direction])
            for direction in ('input', 'output'))):
        raise Refused('select exact native firewall dispatchers')
    commands = [native.selector_element('s_' + spec['selector_id'])]
    for direction, suffix in (('input', 'i'), ('output', 'o')):
        commands.append(native.dispatch(direction, 'c_' + spec['candidate_id'] + '_' + suffix, handle=handles[direction][1]))
    return commands
