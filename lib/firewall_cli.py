#!/usr/bin/env python3
"""Native terminal adapter for the same authorized firewall MCP operations."""
import argparse
import json
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from authorization import human_call
from firewall_contract import FIELDS, normalize
from firewall_nft import Refused
from firewall_service import invoke, operation


def request(argv):
    if argv in ([], ['status']):
        return None
    tool = 'firewall_' + argv[0].replace('-', '_')
    if tool not in FIELDS or len(argv) != len(FIELDS[tool]) + 1:
        raise Refused('choose a firewall operation and every public argument shown by firewall --help')
    arguments = dict(zip(FIELDS[tool], argv[1:]))
    if 'port' in arguments:
        port = arguments['port']
        if not port.isascii() or not port.isdecimal() or len(port) > 5:
            raise Refused('choose a TCP/UDP port, or zero for all ports')
        arguments['port'] = int(port)
    normalize(tool, arguments)
    return {'name': tool, 'arguments': arguments}


def execute(argv, dry_run=False):
    selected = request(argv)
    if selected is None:
        return invoke()
    # Whole-request and current-target validation precede the human question.
    # Execution then revalidates through the provider and native permission
    # boundary. A direct human command does not depend on AI being enabled.
    operation(selected['name'], selected['arguments'], preflight=True)
    if dry_run:
        return {'status': 'validated', 'proposal': selected}
    return human_call('firewall', selected, model=False)


def parse(argv):
    parser = argparse.ArgumentParser(prog='spark-shell firewall', description=__doc__,
        epilog='Copy TARGET and RULE from status. Use new to append a rule, port 0 for all ports, and "" for all interfaces. Every change needs human authorization and native permissions.')
    parser.add_argument('--dry-run', action='store_true', help='validate without authorizing or changing policy')
    commands = parser.add_subparsers(dest='operation')
    commands.add_parser('status', help='inspect current native policy and exact references')
    for tool, fields in FIELDS.items():
        command = commands.add_parser(tool.removeprefix('firewall_').replace('_', '-'))
        for key in fields:
            command.add_argument(key, metavar=key.upper())
    values = parser.parse_args(argv)
    action = values.operation or 'status'
    arguments = [] if action == 'status' else [getattr(values, key) for key in FIELDS['firewall_' + action.replace('-', '_')]]
    return [action, *arguments], values.dry_run


def main(argv):
    arguments, dry_run = parse(argv)
    result = execute(arguments, dry_run)
    print(json.dumps(result.get('structuredContent', result), indent=2))
    return 1 if result.get('isError') else 0


if __name__ == '__main__':
    def cancelled(*_):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, cancelled)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM, signal.SIGINT, signal.SIGHUP})
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, ValueError, OSError, KeyboardInterrupt) as error:
        print(str(error) if isinstance(error, Refused) else 'firewall work stopped; refresh native status before retrying', file=sys.stderr)
        sys.exit(1)
