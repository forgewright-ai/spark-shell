#!/usr/bin/env python3
"""Shared, bounded domain operations for firewall hosts; no resident service."""
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

from spark_lang import tr
from firewall_client import invoke
from firewall_contract import normalize, prepare
from firewall_journal import no_duplicates, invalid_constant
from firewall_nft import Refused


def operation(tool, arguments, check=lambda: None, preflight=False):
    normalize(tool, arguments)  # Whole public request precedes all native access.
    check()
    selected = invoke(check=check)
    receipt = hashlib.sha256(os.urandom(32)).hexdigest()
    request = prepare(tool, arguments, selected, receipt)
    if preflight:
        return {'valid': True}
    completed = False
    try:
        result = invoke(request, check)
        completed = True
        observed = invoke(check=check)
    except Refused as error:
        if completed:
            error.status = 'unconfirmed'
        if error.status == 'unconfirmed' or getattr(error, 'receipt', None) == receipt:
            error.receipt = receipt
        raise
    except OSError:
        refused = Refused('the native firewall transport ended; retain its recovery receipt', 'unconfirmed')
        refused.receipt = receipt
        raise refused from None
    phase = observed['status']
    if tool == 'firewall_reconcile' and phase == 'unmanaged' and observed.get('retired') == selected.get('unresolved'):
        phase = 'reconciled'
    adopted = tool == 'firewall_adopt'
    if (observed['receipt'] != receipt or phase not in ('trial', 'confirmed', 'recovered', 'reconciled', 'adopted')
            or adopted != (phase == 'adopted')
            or adopted and (observed.get('retired') != selected.get('unresolved')
                            or observed.get('unresolved') is not None or observed.get('undo_policy') is not None
                            or observed['policy'] != selected['policy'])):
        refused = Refused('the managed firewall changed before final readback; retain its recovery receipt', 'unconfirmed')
        refused.receipt = receipt
        raise refused
    messages = {'trial': tr('Managed firewall trial applied; confirm before the recovery timer expires.'),
                'confirmed': tr('Managed firewall policy confirmed.'), 'recovered': tr('Previous managed firewall policy verified.'),
                'reconciled': tr('Native firewall absence verified; interrupted intent retained as unresolved history. No policy was activated.'),
                'adopted': tr('Current native policy adopted as a new baseline. Interrupted intent remains unconfirmed; historical undo is unavailable. No native policy was changed.')}
    output = {'status': 'succeeded', 'receipt': messages[phase], 'operation': result['receipt'],
              'phase': phase, 'state': observed}
    if phase == 'trial' or phase == 'confirmed' and observed.get('undo_policy') is not None:
        output['undo'] = {'name': 'firewall_cancel' if phase == 'trial' else 'firewall_undo',
                          'arguments': {'target': observed['reference']}}
    return output


def main(argv):
    end = time.monotonic() + 55
    cancelled = False
    def stop(*_):
        nonlocal cancelled
        cancelled = True
    def check():
        if cancelled:
            raise Refused('firewall work was cancelled; refresh native state', 'cancelled')
        if time.monotonic() >= end:
            raise Refused('the firewall operation deadline expired; refresh native state', 'unconfirmed')
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM, signal.SIGINT})
    if argv == ['status']:
        output = invoke(check=check)
    else:
        if len(argv) != 2 or argv[0] not in ('check', 'call'):
            raise Refused('choose a fixed firewall domain operation')
        raw = bytearray()
        while len(raw) <= 8192:
            check()
            if not select.select([sys.stdin], [], [], .1)[0]:
                continue
            chunk = os.read(sys.stdin.fileno(), 8193 - len(raw))
            if not chunk:
                break
            raw.extend(chunk)
        if len(raw) > 8192:
            raise Refused('the firewall request exceeds its supported size')
        arguments = json.loads(raw, object_pairs_hook=no_duplicates, parse_constant=invalid_constant)
        output = operation(argv[1], arguments, check, preflight=argv[0] == 'check')
    print(json.dumps(output, sort_keys=True, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, ValueError, TypeError, RecursionError, OSError) as error:
        result = {'status': getattr(error, 'status', 'unconfirmed'),
                  'receipt': str(error) if isinstance(error, Refused) else tr('native firewall work could not be verified')}
        if getattr(error, 'receipt', None):
            result['recovery'] = error.receipt
        print(json.dumps(result))
        sys.exit(1)
