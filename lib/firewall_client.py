"""Unprivileged invocation of the fixed native firewall permission boundary."""
import json
import os
import re
import select
import subprocess
import time

from firewall_nft import Refused
from firewall import validate
from firewall_owners import valid as valid_owners
from firewall_journal import no_duplicates, invalid_constant
from firewall_root import HELPER, arguments, installation
from network import terminal_authentication


def invoke(request=None, check=lambda: None):
    """Public fields only; native credentials stay with the OS agent or TTY.

    The requesting host keeps stdin open. Closing it cancels the elevated
    helper even when the caller cannot signal that process after elevation.
    """
    try:
        args = ['status'] if request is None else ['change', json.dumps(request, allow_nan=False, separators=(',', ':'))]
        arguments(args)
    except (ValueError, TypeError, RecursionError):
        raise Refused('provide a complete fixed firewall operation with public policy fields') from None
    try:
        installation()
    except (OSError, ValueError):
        raise Refused('install the fixed firewall helper with spark-shell on desktop') from None
    check()
    command = [str(HELPER), *args]
    if os.geteuid() != 0:
        command = ['pkexec', '--disable-internal-agent', *command]
    with terminal_authentication():
        check()
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env={**os.environ, 'LC_ALL': 'C'})
        output, error = bytearray(), bytearray()
        streams = {process.stdout: output, process.stderr: error}
        deadline = time.monotonic() + 50
        def current():
            try:
                check()
            except Refused as stopped:
                if request is not None:
                    stopped.status = 'unconfirmed'
                raise
        try:
            while streams or process.poll() is None:
                current()
                if time.monotonic() >= deadline:
                    raise Refused('native firewall authorization or readback timed out', 'unconfirmed' if request else 'failed')
                for stream in select.select(list(streams), [], [], .05)[0]:
                    part = os.read(stream.fileno(), 8192)
                    if not part:
                        del streams[stream]
                        continue
                    streams[stream].extend(part)
                    if len(streams[stream]) > 65536:
                        raise Refused('the native firewall reply exceeded its bound', 'unconfirmed')
            if process.returncode in (126, 127) and not output.strip():
                raise Refused('native firewall authentication was cancelled' if process.returncode == 126 else
                              'native firewall authentication was denied or no agent is available',
                              'cancelled' if process.returncode == 126 else 'failed')
            try:
                value = json.loads(output, object_pairs_hook=no_duplicates, parse_constant=invalid_constant)
                if (not isinstance(value, dict) or value.get('status') not in
                        ('unmanaged', 'trial', 'confirmed', 'recovered', 'reconciled', 'unresolved', 'adoptable', 'adopted', 'failed', 'cancelled', 'unconfirmed')):
                    raise ValueError()
            except (ValueError, UnicodeError, RecursionError):
                raise Refused('the native firewall result could not be verified', 'unconfirmed') from None
            if process.returncode:
                # Neither PAM diagnostics nor arbitrary child output becomes
                # model-visible error text. The public receipt remains usable.
                if (set(value) - {'status', 'receipt'} or 'receipt' in value
                        and (request is None or value['receipt'] != request['receipt'])):
                    raise Refused('the native firewall error receipt did not match', 'unconfirmed')
                refused = Refused('native firewall work did not complete; refresh its status and recovery receipt',
                                  value['status'] if value['status'] in ('failed', 'cancelled', 'unconfirmed') else 'unconfirmed')
                if 'receipt' in value:
                    refused.receipt = value['receipt']
                raise refused
            if request is not None and (set(value) != {'status', 'receipt'} or value['receipt'] != request['receipt']
                                        or value['status'] not in ('trial', 'confirmed', 'recovered', 'reconciled', 'adopted')):
                raise Refused('the native firewall operation receipt did not match', 'unconfirmed')
            if request is None:
                if (set(value) != {'status', 'reference', 'policy', 'receipt', 'unresolved', 'retired', 'undo_policy', 'saved_policy', 'trial_remaining_ms', 'other_tables', 'other_filter_hooks', 'scope', 'native_owners'}
                        or value['status'] not in ('unmanaged', 'trial', 'confirmed', 'recovered', 'unresolved', 'adoptable', 'adopted')
                        or not isinstance(value['reference'], str) or not re.fullmatch('firewall:[0-9a-f]{64}', value['reference'])
                        or value['receipt'] is not None and (not isinstance(value['receipt'], str) or not re.fullmatch('[0-9a-f]{64}', value['receipt']))
                        or any(type(value[key]) is not int or value[key] < 0 for key in ('other_tables', 'other_filter_hooks'))
                        or not valid_owners(value['native_owners'])
                        or type(value['trial_remaining_ms']) is not int or not 0 <= value['trial_remaining_ms'] <= 60000
                        or value['scope'] != 'managed rules; existing native policies remain authoritative'):
                    raise Refused('the public native firewall state is incomplete', 'unconfirmed')
                if any(value[key] is not None and (not isinstance(value[key], str) or not re.fullmatch('[0-9a-f]{64}', value[key])) for key in ('unresolved', 'retired')):
                    raise Refused('the native firewall recovery identity is incomplete', 'unconfirmed')
                validate(value['policy'])
                if value['undo_policy'] is not None:
                    validate(value['undo_policy'])
                if value['saved_policy'] is not None:
                    validate(value['saved_policy'])
            current()
            return value
        except OSError:
            raise Refused('the native firewall connection ended before verified readback', 'unconfirmed' if request else 'failed') from None
        finally:
            process.stdin.close()
            if process.poll() is None:
                try:
                    process.terminate()
                except (PermissionError, ProcessLookupError):
                    pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass  # The independent root lifetime owns the final bound.
            process.stdout.close()
            process.stderr.close()
