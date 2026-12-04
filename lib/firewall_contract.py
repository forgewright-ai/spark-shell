#!/usr/bin/env python3
"""Whole-request firewall contracts shared by native CLI, MCP and forms."""
import copy
import json
from pathlib import Path
import re
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))

from firewall import validate
from firewall_nft import Refused
from firewall_journal import no_duplicates, invalid_constant

TARGET = {'type': 'string', 'pattern': '^firewall:[0-9a-f]{64}$',
          'description': 'Exact current policy or live trial reference from firewall status'}
RULE = {'type': 'string', 'pattern': '^[0-9a-f]{32}$', 'description': 'Exact rule identity from the selected policy'}
VERDICT = {'type': 'string', 'enum': ['accept', 'drop']}
FIELDS = {
    'firewall_enable': {'target': TARGET},
    'firewall_disable': {'target': TARGET},
    'firewall_defaults': {'target': TARGET, 'inbound': VERDICT, 'outbound': VERDICT},
    'firewall_rule': {'target': TARGET, 'rule': {**RULE, 'pattern': '^(new|[0-9a-f]{32})$',
        'description': 'Exact selected rule identity, or new to append a rule'},
        'direction': {'type': 'string', 'enum': ['input', 'output']}, 'verdict': VERDICT,
        'protocol': {'type': 'string', 'enum': ['tcp', 'udp', 'icmp', 'icmpv6', 'any']},
        'port': {'type': 'integer', 'minimum': 0, 'maximum': 65535, 'description': 'TCP/UDP port; zero means all ports'},
        'interface': {'type': 'string', 'minLength': 0, 'maxLength': 15, 'pattern': '^([A-Za-z0-9_.:-]{1,15})?$',
                      'description': 'Exact native interface name; empty means all interfaces'}},
    'firewall_remove_rule': {'target': TARGET, 'rule': RULE},
    'firewall_confirm': {'target': TARGET},
    'firewall_cancel': {'target': TARGET},
    'firewall_undo': {'target': TARGET},
    'firewall_reconcile': {'target': TARGET},
    'firewall_adopt': {'target': TARGET},
}


def schema(tool):
    if tool not in FIELDS:
        raise Refused('choose a fixed firewall operation')
    return {'type': 'object', 'properties': copy.deepcopy(FIELDS[tool]),
            'required': list(FIELDS[tool]), 'additionalProperties': False}


def normalize(tool, arguments):
    fields = schema(tool)['properties']
    if not isinstance(arguments, dict) or set(arguments) != set(fields):
        raise Refused('provide all and only the public fields of this firewall operation')
    for key, field in fields.items():
        value = arguments[key]
        if field['type'] == 'integer':
            if type(value) is not int or not field['minimum'] <= value <= field['maximum']:
                raise Refused('choose a valid firewall port, or zero for all ports')
        elif not isinstance(value, str) or len(value) > 128:
            raise Refused('the firewall selection or public predicate is invalid')
        elif 'pattern' in field and not re.fullmatch(field['pattern'], value):
            raise Refused('choose the exact firewall selection and supported public predicates')
        elif 'enum' in field and value not in field['enum']:
            raise Refused('choose a supported firewall traffic predicate')
    if tool == 'firewall_rule' and arguments['port'] and arguments['protocol'] not in ('tcp', 'udp'):
        raise Refused('a firewall port requires TCP or UDP')
    return {'action': tool.removeprefix('firewall_'), 'target': arguments['target'],
            'value': {key: value for key, value in arguments.items() if key != 'target'}}


def prepare(tool, arguments, observed, receipt):
    """Resolve only within the selected policy; never substitute a fresh target."""
    request = normalize(tool, arguments)
    if observed['reference'] != request['target']:
        raise Refused('the firewall policy changed; refresh and select it again')
    action, value = request['action'], request['value']
    result = {'action': action, 'reference': request['target'], 'receipt': receipt, 'policy': None, 'seconds': 30}
    if action in ('reconcile', 'adopt'):
        if observed['status'] != ('adoptable' if action == 'adopt' else 'unresolved') or observed.get('unresolved') is None:
            raise Refused('select verified native absence for reconciliation or the current inactive trial for fresh adoption')
        return result
    if observed['status'] in ('unresolved', 'adoptable'):
        raise Refused('acknowledge the interrupted firewall intent before another change')
    if action in ('confirm', 'cancel'):
        if observed['status'] != 'trial':
            raise Refused('the selected firewall trial is no longer active')
        return result
    if action == 'undo':
        if observed['status'] != 'confirmed' or observed.get('undo_policy') is None:
            raise Refused('select a confirmed firewall change with guarded recovery')
        return result
    if observed['status'] == 'trial':
        raise Refused('confirm or cancel the current firewall trial before another change')
    policy = validate(observed['policy'])
    if observed['status'] == 'unmanaged' and observed.get('saved_policy') is not None:
        policy = validate(observed['saved_policy'])
        policy['enabled'] = False  # Editing absent configuration cannot activate it.
    if action in ('enable', 'disable'):
        policy['enabled'] = action == 'enable'
    elif action == 'defaults':
        policy.update(value)
    else:
        identity = value['rule']
        selected = next((index for index, rule in enumerate(policy['rules']) if rule['id'] == identity), None)
        if identity != 'new' and selected is None:
            raise Refused('the exact selected firewall rule is no longer present')
        if action == 'remove_rule':
            policy['rules'].pop(selected)
        else:
            rule = {key: value[key] for key in ('direction', 'verdict', 'protocol')}
            rule.update(id=uuid.uuid4().hex if identity == 'new' else identity,
                        port=value['port'] or None, interface=value['interface'] or None)
            if selected is None:
                policy['rules'].append(rule)
            else:
                policy['rules'][selected] = rule
    result.update(action='apply', policy=validate(policy))
    return result


def main(argv):
    if argv == ['schemas']:   # every operation's input at once: a tools/list starts one python3, not one a tool
        print(json.dumps({'schema': {tool: schema(tool) for tool in FIELDS}}))
        return 0
    if len(argv) != 2 or argv[0] not in ('schema', 'check', 'call'):
        raise Refused('choose a fixed firewall contract operation')
    if argv[0] == 'schema':
        print(json.dumps(schema(argv[1])))
        return 0
    raw = sys.stdin.buffer.read(8193)
    if len(raw) > 8192:
        raise Refused('the firewall request exceeds its supported size')
    value = json.loads(raw, object_pairs_hook=no_duplicates, parse_constant=invalid_constant)
    result = normalize(argv[1], value)
    if argv[0] == 'call':
        print(json.dumps(result))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, ValueError, TypeError, RecursionError) as error:
        print(str(error) if isinstance(error, Refused) else 'the firewall request is invalid')
        sys.exit(1)
