#!/usr/bin/env python3
"""Assert actual dhcpcd state and kernel addressing in the isolated proof."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import dhcp as native
import network

assert os.geteuid() == 0
assert os.environ.get('SPARK_DHCPCD_PROOF_HOST_NET')
assert os.readlink('/proc/self/ns/net') != os.environ['SPARK_DHCPCD_PROOF_HOST_NET']
state = Path('/run/proof-receipts')
original = native.CONFIG.read_text()
for _ in range(100):
    try:
        pid, rows = native.owner('proof0')
        if native.live_matches(rows, native.DEFAULT):
            break
    except (OSError, native.Refused):
        pass
    time.sleep(.1)
else:
    raise AssertionError('the native DHCP client did not acquire the test lease')


def check(address, dns):
    data = json.loads(subprocess.check_output(
        ['ip', '-j', '-4', 'addr', 'show', 'dev', 'proof0']))
    assert [a['local'] for a in data[0]['addr_info']] == [address], data
    if dns is not None:
        if os.environ.get('SPARK_DHCPCD_PROOF_RESOLVED') == '1':
            actual = subprocess.check_output(['resolvectl', 'dns', 'proof0'], text=True)
            assert dns in actual.split(), 'native resolver has not applied the expected link DNS'
        else:
            assert 'nameserver ' + dns in Path('/etc/resolv.conf').read_text()


def action(name, value, *args):
    if name not in ('show', 'restore'):
        value = network.run(state, 'show', value, [])['target']
    return network.run(state, name, value, list(args))

check('192.0.2.20', '192.0.2.53')
assert action('show', 'proof0')['profile'] == 'dhcpcd:proof0'
if native.query('--version')[1].startswith('10.5.'):
    # A refused unsafe dependency is a safety proof, not configuration
    # acceptance. Keep the vendor daemon and lease intact for native readback.
    selection = action('show', 'proof0')['target']
    for name, value, args in (('address', selection, ['192.0.2.8/24', 'none']),
                              ('dns', selection, ['198.51.100.53']),
                              ('restore', 'a'*64, [])):
        for check_only in (True, False):
            for operation in (lambda: native.run(name, value, args, check=check_only),
                              lambda: network.dhcpcd(state, name, value, args, check=check_only)):
                try:
                    operation()
                except network.Refused as exc:
                    assert 'can stop when asked to change' in str(exc), exc
                else:
                    raise AssertionError('an unsafe native writer received a mutation')
            assert native.CONFIG.read_text() == original
            assert not list(state.glob('*.json'))
            assert not list(native.STATE.glob('*.json'))
    assert native.query('--version')[0] == pid
    check('192.0.2.20', '192.0.2.53')
    print('PASS: affected dhcpcd refused before receipts, subscriptions or configuration writes', flush=True)
    print('BLOCKED: native mutation acceptance requires a verified fixed dhcpcd dependency', flush=True)
    sys.exit(0)
fixed = action('address', 'proof0', '192.0.2.8/24', '192.0.2.1')
check('192.0.2.8', None)
routes = json.loads(subprocess.check_output(
    ['ip', '-j', '-4', 'route', 'show', 'default', 'dev', 'proof0']))
assert routes[0]['gateway'] == '192.0.2.1', routes
print('PASS: native static IPv4 and gateway', flush=True)
dns = action('dns', 'proof0', '198.51.100.53')
check('192.0.2.8', '198.51.100.53')
print('PASS: native DNS and private root receipt', flush=True)
assert (native.STATE / (dns['undo'] + '.json')).stat().st_mode & 0o777 == 0o600
assert json.loads((state / (dns['undo'] + '.json')).read_text()) == {'backend': 'dhcpcd', 'device': 'proof0'}
assert network.run(state, 'restore', dns['undo'], [], check=True) == {}
private = native.STATE / (dns['undo'] + '.json')
saved = private.read_text()
for changed in ('missing', 'caller', 'target'):
    record = json.loads(saved)
    if changed == 'missing':
        private.unlink()
    else:
        if changed == 'caller': record['uid'] = 1000
        else: record['target']['index'] = '99999'
        private.write_text(json.dumps(record))
    try:
        # The preflight reads only the local pointer; dispatch checks the rest.
        network.run(state, 'restore', dns['undo'], [])
    except network.Refused:
        pass
    else:
        raise AssertionError('private undo accepted ' + changed)
    finally:
        private.write_text(saved)
        private.chmod(0o600)
    check('192.0.2.8', '198.51.100.53')
print('PASS: installed helper checks private receipt, native caller and target before undo', flush=True)
action('restore', dns['undo'])
action('restore', fixed['undo'])
assert native.CONFIG.read_text() == original
check('192.0.2.20', '192.0.2.53')
print('PASS: exact undo and native DHCP recovery', flush=True)
action('address', 'proof0', '192.0.2.9/24', 'none')
action('auto', 'proof0')
check('192.0.2.20', '192.0.2.53')
print('PASS: automatic IPv4', flush=True)
dns = action('dns', 'proof0', '198.51.100.53')
auto = action('dns', 'proof0', 'auto')
check('192.0.2.20', '192.0.2.53')
print('PASS: automatic DNS from the native lease', flush=True)
before_failure = native.CONFIG.read_text()
try:
    # The test server already owns this address: real native DAD must fail.
    action('address', 'proof0', '192.0.2.1/24', 'none')
except network.Refused as exc:
    assert 'prior native network settings restored' in str(exc), exc
else:
    raise AssertionError('a duplicate address received a success receipt')
assert native.CONFIG.read_text() == before_failure
check('192.0.2.20', '192.0.2.53')
print('PASS: native duplicate-address failure and verified recovery', flush=True)

caller = int(os.environ.get('SUDO_UID', '0'))
if caller:
    client_state = Path('/run/proof-client')
    client_state.mkdir(mode=0o700)
    os.chown(client_state, caller, -1)
    command = ['sudo', '-n', '-u', '#' + str(caller), sys.executable, '-I',
               str(Path(network.__file__)), '--state', str(client_state)]
    before_permission = native.CONFIG.read_text()
    result = subprocess.run(command + ['dns', action('show', 'proof0')['target'], '198.51.100.53'],
                            capture_output=True, text=True, timeout=50)
    # This namespace deliberately has no authentication agent or system bus.
    assert result.returncode != 0, result.stdout
    assert 'native administrator authentication' in result.stderr, result.stderr
    assert native.CONFIG.read_text() == before_permission
    print('PASS: native permission refusal leaves config intact', flush=True)

native.CONFIG.write_text(native.CONFIG.read_text() + '# later native edit\n')
try:
    action('restore', auto['undo'])
except network.Refused as exc:
    assert 'changed since' in str(exc), exc
else:
    raise AssertionError('stale undo overwrote a later native edit')
print('PASS: later native edit preserved', flush=True)

# An abrupt exit after committing native config leaves a pending public
# receipt. Restarted host code can recover it with the original selection.
before_interruption = native.CONFIG.read_text()
pending = '7' * 64
network.save(state, pending, {'backend': 'dhcpcd'})
selected = native.run('show', 'proof0', [])['target']
child = os.fork()
if child == 0:
    replace = native.replace_config
    def interrupted(*args):
        replace(*args)
        os._exit(77)
    native.replace_config = interrupted
    native.run('dns', selected, ['198.51.100.53'], receipt=pending, caller_uid=0)
    os._exit(1)
_, status = os.waitpid(child, 0)
assert os.waitstatus_to_exitcode(status) == 77
record = json.loads((native.STATE / (pending + '.json')).read_text())
assert record['ready'] is False and 'before' not in record and 'after' not in record
assert native.CONFIG.read_text() != before_interruption
action('restore', pending)
assert native.CONFIG.read_text() == before_interruption
check('192.0.2.20', '192.0.2.53')
print('PASS: interrupted config commit recovered after restart from public fields', flush=True)
