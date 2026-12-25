#!/usr/bin/python3 -I
"""Fixed native firewall entry point; no commands, paths or credentials.

Installed source is validated before imports. The existing network helper
provides the shared native administrator-role and requesting-host lifetime
checks. Its source is installed beside this helper, independently of dhcpcd.
"""
import json
import os
from pathlib import Path
import re
import select
import stat
import sys
import time
from types import ModuleType

HELPER = Path('/usr/libexec/spark-shell/firewall/firewall_root.py')
DIRECTORY = Path('/var/lib/spark-shell/firewall')
OBSERVATION_SECONDS = 300
# network discovery's own settings file (lib/step_root.sh step_discovery writes it, root's): there, the switch is on
DISCOVERY = Path('/etc/spark-shell/avahi-daemon.conf')
MODULES = ('network_root', 'firewall_nft', 'firewall_readback', 'firewall',
           'firewall_owners', 'firewall_identity', 'firewall_journal', 'firewall_transaction', 'firewall_state')


class PermissionRefused(ValueError):
    pass


def trusted(path, directory=False):
    """Bootstrap only: do not import even shared validation from an unsafe tree."""
    path = Path(path)
    if not path.is_absolute():
        raise PermissionRefused('the firewall helper needs its fixed installation path')
    for item in (*reversed(path.parents), path):
        info = item.lstat()
        folder = item != path or directory
        if (not (stat.S_ISDIR if folder else stat.S_ISREG)(info.st_mode)
                or info.st_uid != 0 or info.st_mode & 0o022
                or folder and not info.st_mode & 0o001
                or not folder and info.st_nlink != 1):
            raise PermissionRefused('the firewall helper installation needs administrator review')


def installation():
    for name in ('firewall_root', *MODULES):
        trusted(HELPER.parent / (name + '.py'))
    if not os.access(HELPER, os.X_OK):
        raise PermissionRefused('the installed firewall helper is not executable')


def backend():
    """Load exact installed source, bypassing caches and inherited modules."""
    for name in MODULES:
        path = HELPER.parent / (name + '.py')
        trusted(path)
        with path.open('rb') as source:
            code = source.read(1024 * 1024 + 1)
        if len(code) > 1024 * 1024:
            raise PermissionRefused('the installed firewall helper exceeds its supported size')
        module = ModuleType(name)
        module.__file__ = str(path)
        sys.modules[name] = module
        exec(compile(code, str(path), 'exec'), module.__dict__)
    return sys.modules['network_root'], module


def arguments(argv):
    # Observation extends only the fixed read lifetime, never its authority.
    if argv in (['status'], ['status', 'observe']):
        return None
    # network discovery's rule, from its step alone (as root, never through pkexec: main): on or off, or a check of
    # what a change would meet
    if argv in (['discovery', 'on'], ['discovery', 'off'], ['discovery', 'on', 'check'], ['discovery', 'off', 'check']):
        return {'discovery': argv[1] == 'on', 'check': len(argv) == 3}
    if len(argv) != 2 or argv[0] != 'change' or not isinstance(argv[1], str) or len(argv[1].encode()) > 65536:
        raise PermissionRefused('choose a fixed firewall status or change operation')
    from firewall_journal import no_duplicates, invalid_constant
    from firewall_transaction import specification, POLICY_OFF
    from firewall_state import token
    try:
        value = json.loads(argv[1], object_pairs_hook=no_duplicates, parse_constant=invalid_constant)
    except (ValueError, RecursionError, UnicodeError):
        raise PermissionRefused('the public firewall request is invalid') from None
    if (not isinstance(value, dict) or set(value) != {'action', 'reference', 'receipt', 'policy', 'seconds'}
            or value['action'] not in ('apply', 'confirm', 'cancel', 'undo', 'reconcile', 'adopt')
            or not isinstance(value['reference'], str) or not re.fullmatch('firewall:[0-9a-f]{64}', value['reference'])):
        raise PermissionRefused('choose a complete fixed firewall change')
    token(value['receipt'])
    if value['action'] == 'apply':
        if isinstance(value['policy'], dict) and 'discovery' in value['policy']:
            raise PermissionRefused('network discovery is turned on and off by its own step')
        specification(POLICY_OFF, value['policy'], value['seconds'])
    elif value['policy'] is not None or type(value['seconds']) is not int or value['seconds'] != 30:
        raise PermissionRefused('confirmation and cancellation accept only the selected trial')
    return value


def machine_namespace():
    for name in ('net', 'user'):
        here, machine = os.stat('/proc/self/ns/' + name), os.stat('/proc/1/ns/' + name)
        if (here.st_dev, here.st_ino) != (machine.st_dev, machine.st_ino):
            raise PermissionRefused('the fixed firewall helper requires the system namespace')


def discovery_on():
    """Whether network discovery's switch is on: its own file, root's, a plain file."""
    try:
        info = DISCOVERY.lstat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_uid == 0


def public(domain, observed):
    from firewall_owners import evidence
    from firewall_state import bare
    current = domain.state['current']
    managed = observed['snapshot']['table'] is not None
    phase = ('adoptable' if observed.get('adoption') else 'unresolved' if observed.get('unresolved') else
             'unmanaged' if not managed else 'adopted' if not current.get('undo', True) else
             'confirmed' if current['confirmed'] else 'trial' if observed['active'] else 'recovered')
    found = observed['snapshot']
    remaining = found.get('live_trials', {}).get('s_' + current['spec']['selector_id'], []) if managed and current else []
    # network discovery's key stays with the helper: a caller never sees it, so it never sends it back
    undo = (current['spec']['previous'] if managed and current and current['confirmed']
            and current.get('undo', True) and not observed.get('unresolved') else None)
    if undo is not None and bare(undo) == bare(current['spec']['candidate']):
        undo = None   # a change of the switch alone has no undo
    return {'status': phase, 'reference': observed['reference'], 'policy': bare(observed['policy']),
            'receipt': domain.state['last']['receipt'] if not managed and domain.state['last'] else current['receipt'] if current else None,
            'unresolved': observed.get('unresolved'),
            # An interrupted change whose outcome this read found; the next change records it.
            'interrupted': domain.interrupted,
            'retired': domain.state['retired']['pending']['receipt'] if domain.state['retired'] else None,
            'undo_policy': bare(undo) if undo is not None else None,
            'saved_policy': bare(observed['saved_policy']) if observed.get('saved_policy') is not None else None,
            'trial_remaining_ms': remaining[0]['remaining_ms'] if observed['active'] and remaining else 0,
            'other_tables': len(found['other_tables']),
            'other_filter_hooks': sum(1 for row in found['other_chains'] if row.get('type') == 'filter' and 'hook' in row),
            'native_owners': evidence(domain.native, found),
            'scope': 'managed rules; existing native policies remain authoritative'}


def run(request, authorized, domain_module):
    from firewall_nft import Nft
    from firewall_identity import Module
    from firewall_journal import Journal
    trusted(DIRECTORY.parent, directory=True)
    native = Nft(seconds=40)
    try:
        native.generation()  # Native discovery may load nf_tables before its sysfs identity exists.
        # Status needs no administrator, so it never writes: its journal is
        # read-only. Only an authorized change opens it for writing.
        with Module() as module, Journal(DIRECTORY, native.check, writable=request is not None) as journal:
            domain = domain_module.Firewall(journal, native, module, authorized)
            domain.switch = discovery_on
            if request is not None and 'discovery' in request:
                return domain.discovery(request['discovery'], request['check'])
            if request is not None:
                outcome = domain.change(request['action'], request['reference'], request['receipt'],
                                        request['policy'], request['seconds'])
                return outcome
            return public(domain, domain.select())
    finally:
        native.close()


def observe(authorized, domain_module):
    """One authorized read operation; each sample releases its native lock.

    The host's pipe and the outer lifetime bound every sample and wait. Slow
    consumers cannot retain a privileged process by leaving its stdout full.
    No input can turn this read operation into a change or extend its lifetime.
    """
    descriptor = sys.stdout.fileno()
    os.set_blocking(descriptor, False)
    while True:
        data = (json.dumps(run(None, authorized, domain_module), sort_keys=True, separators=(',', ':')) + '\n').encode()
        if len(data) > 65536:
            raise PermissionRefused('the native firewall snapshot exceeds its supported size')
        end = time.monotonic() + 2
        while data:
            if time.monotonic() >= end:
                raise PermissionRefused('the firewall status consumer stopped reading')
            try:
                data = data[os.write(descriptor, data):]
            except BlockingIOError:
                select.select([], [descriptor], [], .05)
        time.sleep(3)


def main():
    os.umask(0o077)  # pkexec keeps the caller's umask; the journal checks exact modes.
    executing, permission, request = False, None, None
    try:
        if os.geteuid() != 0 or not sys.flags.isolated or Path(__file__) != HELPER:
            raise PermissionRefused('use the installed native firewall permission helper')
        installation()
        caller = os.environ.get('PKEXEC_UID', '0')
        if not re.fullmatch('0|[1-9][0-9]{0,9}', caller) or int(caller) >= 2**32:
            raise PermissionRefused('the native authentication caller is unavailable')
        discovering = sys.argv[1:2] == ['discovery']
        if discovering and 'PKEXEC_UID' in os.environ:
            raise PermissionRefused('network discovery is turned on and off by its own step')
        os.environ.clear()
        os.environ.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin', LC_ALL='C')
        sys.dont_write_bytecode = True
        machine_namespace()
        permission, domain_module = backend()
        request = arguments(sys.argv[1:])
        observing = sys.argv[1:] == ['status', 'observe']
        def authorized():
            try:
                permission.administrator(int(caller))
            except permission.PermissionRefused:
                raise domain_module.Refused('this firewall change requires the caller to be an administrator') from None
        with (permission.lifetime(seconds=OBSERVATION_SECONDS) if observing else permission.lifetime()):
            if request is not None:
                authorized()  # Denial precedes root journal or native policy access.
                executing = True
            if observing:
                observe(authorized, domain_module)
            output = run(request, authorized, domain_module)
        print(json.dumps(output, sort_keys=True, separators=(',', ':')))
        return 0
    except BaseException as error:
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        cancelled = permission is not None and isinstance(error, permission.Cancelled)
        known = isinstance(error, PermissionRefused) or type(error).__name__ == 'Refused'
        output = {'status': 'unconfirmed' if cancelled and executing else
                  'cancelled' if cancelled else getattr(error, 'status', 'unconfirmed' if executing else 'failed')}
        if executing and 'receipt' in request:
            output['receipt'] = request['receipt']
        # The lifetime alarm has unwound. Neither error stream may retain this
        # privileged process if its caller supplied a full or abandoned pipe.
        for stream in (sys.stdout, sys.stderr):
            try:
                os.set_blocking(stream.fileno(), False)
            except (OSError, ValueError):
                pass
        try:
            print(json.dumps(output), flush=True)
        except OSError:
            pass  # A vanished or blocked observer cannot delay privileged cleanup.
        try:
            print(str(error) if known else 'firewall work stopped; refresh native state before retrying', file=sys.stderr, flush=True)
        except OSError:
            pass
        return 1


if __name__ == '__main__':
    sys.exit(main())
