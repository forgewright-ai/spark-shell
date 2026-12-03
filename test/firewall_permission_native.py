#!/usr/bin/env python3
"""Installed firewall helper in private namespaces of a disposable Linux VM.

This exercises fixed privileged execution and role checks. It does not
claim physical firewall or polkit/PAM authentication evidence.
"""
import fcntl
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]


def fence():
    if sys.flags.optimize or os.geteuid() != 0 or os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1':
        raise RuntimeError('the firewall permission proof requires an explicitly disposable root VM')
    product = Path('/sys/class/dmi/id/product_name').read_text()
    if not any(name in product for name in ('QEMU', 'KVM', 'Standard PC')):
        raise RuntimeError('the firewall permission proof requires a disposable QEMU/KVM guest')


def inside(parent_net, parent_pid, mcp=False):
    fence()
    if (str(Path(__file__)) != '/tmp/repo/test/firewall_permission_native.py'
            or os.readlink('/proc/self/ns/net') == parent_net or os.readlink('/proc/self/ns/pid') == parent_pid
            or Path('/proc/1/comm').read_text().strip() != 'bwrap'
            or not all(any(' ' + name + ' ' in line and ' - tmpfs ' in line
                for line in Path('/proc/self/mountinfo').read_text().splitlines()) for name in ('/tmp', '/var'))):
        raise RuntimeError('the firewall helper proof requires its private namespaces and state')
    sys.path.insert(0, str(REPO / 'lib'))
    from firewall_nft import Nft
    from firewall_root import HELPER, DIRECTORY, installation
    from firewall_transaction import POLICY_OFF
    installation()
    subprocess.run(['nft', 'add', 'table', 'inet', 'fixture_foreign'], check=True, capture_output=True, timeout=5)

    def native_generation():
        native = Nft()
        try:
            return native.generation()
        finally:
            native.close()

    def spawn(arguments, uid=0, blocked=False):
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM, signal.SIGTERM} if blocked else set())
        try:
            return subprocess.Popen([str(HELPER), *arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C',
                    'PKEXEC_UID': str(uid), 'PYTHONPATH': '/tmp/untrusted', 'SUDO_UID': '0'})
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)

    def result(process):
        try:
            process.wait(timeout=10)
            output = process.stdout.read(65537)
            error = process.stderr.read(65537)
            if len(output) > 65536 or len(error) > 65536:
                raise AssertionError('the fixed helper exceeded its output bound')
            return process.returncode, json.loads(output), error
        finally:
            if process.stdin:
                process.stdin.close()
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3)
            process.stdout.close()
            process.stderr.close()

    def status():
        code, output, _ = result(spawn(['status'], pwd.getpwnam('nobody').pw_uid))
        assert code == 0, 'the standard account cannot read public firewall status'
        return output

    def change(action, selected, receipt, policy=None, uid=0):
        request = {'action': action, 'reference': selected['reference'], 'receipt': receipt * 64,
                   'policy': policy, 'seconds': 15 if action == 'apply' else 30}
        return result(spawn(['change', json.dumps(request)], uid))

    initial = status()
    assert initial['status'] == 'unmanaged' and initial['policy'] == POLICY_OFF and initial['other_tables'] == 1
    before = native_generation()
    code, output, error = change('apply', initial, 'a', POLICY_OFF, pwd.getpwnam('nobody').pw_uid)
    assert code == 1 and output['status'] == 'failed' and b'administrator' in error
    assert native_generation() == before and not (DIRECTORY / 'state.json').exists(), 'standard role reached native or journal mutation'
    code, output, _ = result(spawn(['status', json.dumps({'action': 'apply'})]))
    assert code == 1 and output['status'] == 'failed' and native_generation() == before
    assert change('apply', initial, 'b', POLICY_OFF)[:2] == (0, {'receipt': 'b' * 64, 'status': 'trial'})
    trial = status()
    assert trial['status'] == 'trial' and trial['other_tables'] == 1
    assert change('confirm', trial, 'c')[:2] == (0, {'receipt': 'c' * 64, 'status': 'confirmed'})
    confirmed = status()
    assert confirmed['status'] == 'confirmed'
    before = native_generation()
    assert change('apply', trial, 'd', POLICY_OFF)[0] == 1 and native_generation() == before
    drop = dict(POLICY_OFF, enabled=True)
    assert change('apply', confirmed, 'd', drop)[0] == 0
    trial = status()
    assert trial['policy'] == drop
    assert change('cancel', trial, 'e')[:2] == (0, {'receipt': 'e' * 64, 'status': 'recovered'})
    assert status()['policy'] == POLICY_OFF

    assert change('apply', status(), 'f', drop)[0] == 0
    assert change('confirm', status(), '1')[0] == 0
    selected = status()
    assert selected['policy'] == drop and selected['undo_policy'] == POLICY_OFF
    assert change('undo', selected, '2')[:2] == (0, {'receipt': '2' * 64, 'status': 'trial'})
    assert status()['policy'] == POLICY_OFF
    assert change('confirm', status(), '3')[0] == 0

    # External native removal is a fresh absence selection, never permission
    # to reactivate. Retain the saved configuration for explicit human reuse.
    configured = dict(drop, rules=[{'id': 'a' * 32, 'direction': 'input', 'verdict': 'accept',
                                   'protocol': 'tcp', 'port': 22, 'interface': 'eth0'}])
    assert change('apply', status(), '4', configured)[0] == 0
    assert change('confirm', status(), '5')[0] == 0
    selected = status()
    subprocess.run(['nft', 'delete', 'table', 'inet', 'spark_shell'], check=True, capture_output=True, timeout=5)
    before = native_generation()
    missing = status()
    assert missing['status'] == 'unmanaged' and missing['policy'] == POLICY_OFF and missing['saved_policy'] == configured
    assert native_generation() == before, 'native removal caused automatic policy activation'
    assert change('apply', selected, '6', configured)[0] == 1 and native_generation() == before
    inactive = dict(configured, enabled=False)
    assert change('apply', missing, '6', inactive)[0] == 0
    assert change('confirm', status(), '7')[0] == 0
    assert status()['policy'] == inactive

    def host(tool, arguments):
        response = subprocess.run(['python3', '-B', '-I', str(REPO / 'lib/firewall_service.py'), 'call', tool],
            input=json.dumps(arguments).encode(), capture_output=True, timeout=20)
        output = json.loads(response.stdout)
        assert response.returncode == 0 and output['status'] == 'succeeded', 'the shared firewall host operation did not verify'
        return output
    trial = host('firewall_enable', {'target': status()['reference']})
    assert trial['phase'] == 'trial' and trial['state']['policy'] == configured
    assert 0 < trial['state']['trial_remaining_ms'] <= 30000
    recovered = host(trial['undo']['name'], trial['undo']['arguments'])
    assert recovered['phase'] == 'recovered' and recovered['state']['policy'] == inactive
    changed = host('firewall_rule', {'target': status()['reference'], 'rule': 'new', 'direction': 'output',
                                    'verdict': 'accept', 'protocol': 'tcp', 'port': 443, 'interface': ''})
    assert not changed['state']['policy']['enabled'] and len(changed['state']['policy']['rules']) == 2
    confirmed = host('firewall_confirm', {'target': changed['state']['reference']})
    assert confirmed['phase'] == 'confirmed'
    inactive = confirmed['state']['policy']

    # A blocked inherited signal mask cannot defeat requesting-host lifetime.
    lock = os.open(DIRECTORY / '.lock', os.O_RDWR | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        process = spawn(['status'], blocked=True)
        time.sleep(.4)
        assert process.poll() is None, 'the fixture did not hold the journal lock'
        process.stdin.close()
        process.stdin = None
        code, output, _ = result(process)
        assert code == 1 and output['status'] == 'cancelled', 'lost host did not cancel the elevated helper'
    finally:
        os.close(lock)
    assert status()['policy'] == inactive
    if mcp:
        mcp_workflow(status, native_generation)
    # Inject loss of the completion write after a real native commit. The
    # durable intent remains, then an external removal ends its native policy.
    # This is a simulated interruption inside this proof's private namespace.
    from firewall_identity import Module
    from firewall_journal import Journal
    from firewall_state import Firewall
    from firewall_nft import Refused
    native = Nft()
    try:
        with Module() as module, Journal(DIRECTORY, native.check) as journal:
            domain = Firewall(journal, native, module, lambda: None)
            selected = domain.select()
            candidate = dict(selected['policy'], enabled=not selected['policy']['enabled'])
            save, calls = journal.save, 0
            def interrupted(value):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError('simulated completion write loss')
                save(value)
            journal.save = interrupted
            try:
                domain.change('apply', selected['reference'], 'e' * 64, candidate)
            except Refused as error:
                assert error.status == 'unconfirmed' and calls == 2
            else:
                raise AssertionError('injected loss of completion was not reported')
    finally:
        native.close()
    # Preserve the interrupted record while verifying a fresh present-policy
    # adoption through the installed permission boundary and exact MCP grant.
    # The traffic proof separately exercises real kernel timeout expiry.
    from firewall_journal import no_duplicates
    unresolved = json.loads((DIRECTORY / 'state.json').read_text(), object_pairs_hook=no_duplicates)
    selector = 's_' + unresolved['pending']['spec']['selector_id']
    native = Nft()
    try:
        native.transaction(native.generation(), [native.selector_element(selector)])
    finally:
        native.close()
    selected = status()
    assert selected['status'] == 'adoptable' and selected['unresolved'] == 'e' * 64
    generation = native_generation()
    before = (DIRECTORY / 'state.json').read_bytes()
    code, output, error = change('adopt', selected, '9', uid=pwd.getpwnam('nobody').pw_uid)
    assert code == 1 and output['status'] == 'failed' and b'administrator' in error
    assert native_generation() == generation and (DIRECTORY / 'state.json').read_bytes() == before
    if mcp:
        mcp_workflow(status, native_generation, adopt=True)
    else:
        ack = host('firewall_adopt', {'target': selected['reference']})
        assert ack['phase'] == 'adopted' and 'undo' not in ack
    assert status()['status'] == 'adopted' and status()['retired'] == 'e' * 64
    assert status()['undo_policy'] is None and native_generation() == generation
    assert change('undo', status(), '9')[0] == 1 and native_generation() == generation
    # Restore the private fault record to exercise the independent verified-
    # absence acknowledgement below; no real system journal is involved.
    native = Nft()
    try:
        with Journal(DIRECTORY, native.check) as journal:
            journal.save(unresolved)
    finally:
        native.close()
    subprocess.run(['nft', 'delete', 'table', 'inet', 'spark_shell'], check=True, capture_output=True, timeout=5)
    selected = status()
    assert selected['status'] == 'unresolved' and selected['unresolved'] == 'e' * 64
    generation = native_generation()
    ack = host('firewall_reconcile', {'target': selected['reference']})
    assert ack['phase'] == 'reconciled' and ack['state']['retired'] == 'e' * 64
    assert ack['state']['status'] == 'unmanaged' and native_generation() == generation
    saved = json.loads((DIRECTORY / 'state.json').read_text())
    assert saved['pending'] is None and saved['retired']['pending']['receipt'] == 'e' * 64
    fresh = host('firewall_disable', {'target': ack['state']['reference']})
    assert not fresh['state']['policy']['enabled']
    host('firewall_confirm', {'target': fresh['state']['reference']})
    foreign = subprocess.run(['nft', '--json', 'list', 'table', 'inet', 'fixture_foreign'],
        check=True, capture_output=True, timeout=5)
    assert len(json.loads(foreign.stdout)['nftables']) == 2, 'unrelated native table was modified'
    print(json.dumps({'result': 'passed', 'simulated_native': True, 'checks': [
        'fixed installed source', 'standard public status', 'standard mutation denied before journal access',
        'status cannot select mutation', 'apply/confirm/cancel readback', 'guarded undo with native trial recovery', 'stale selection refused',
        'external deletion preserves saved rules without activation', 'explicit guarded recreation',
        'interrupted native commit and removal require explicit reconciliation without replay',
        'fresh adoption requires administrator role and preserves unresolved history without native changes or historical undo',
        'shared host enable/cancel/rule/confirm workflows with current readback and lease progress',
        'blocked-signal host-loss cancellation', 'foreign policy preserved'], 'mcp': mcp}))


def mcp_workflow(status, native_generation, adopt=False):
    import authorization
    selected = status()
    directory = Path('/tmp/firewall-host')
    directory.mkdir(mode=0o700, exist_ok=True)
    environment = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': str(directory),
        'LC_ALL': 'C', 'SPARK_SHELL_NO_APPLY': '1', 'SPARK_SHELL_ROOT': str(directory / 'root'),
        'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/tmp/no-session', 'DBUS_SYSTEM_BUS_ADDRESS': 'unix:path=/tmp/no-system'}
    for key, name in (('CONFIG', 'config'), ('STATE', 'state'), ('DATA', 'data'), ('CACHE', 'cache')):
        environment['XDG_' + key + '_HOME'] = str(directory / name)
    environment['XDG_RUNTIME_DIR'] = str(directory / 'run')
    previous = dict(os.environ)
    os.environ.clear()
    os.environ.update(environment)
    try:
        request = {'name': 'firewall_adopt' if adopt else 'firewall_enable', 'arguments': {'target': selected['reference']}}
        packets = [dict(jsonrpc='2.0', id=0, method='initialize', params=dict(protocolVersion='2025-06-18',
            capabilities={}, clientInfo=dict(name='native-terminal', version='fixture'))),
            dict(jsonrpc='2.0', method='notifications/initialized'),
            dict(jsonrpc='2.0', id=1, method='tools/list', params={}),
            dict(jsonrpc='2.0', id=2, method='tools/call', params=request)]
        before = native_generation()
        process = subprocess.run(['sh', str(REPO / 'spark-shell'), 'provide', 'firewall'],
            input=''.join(json.dumps(packet) + '\n' for packet in packets).encode(), capture_output=True, timeout=15)
        replies = {reply['id']: reply for reply in map(json.loads, process.stdout.splitlines()) if 'id' in reply}
        assert process.returncode == 0 and 'error' in replies[2], 'an untrusted client label gained native authority'
        tools = replies[1]['result']['tools']
        assert len(tools) == 7 and all(tool['name'] not in ('firewall_confirm', 'firewall_adopt') for tool in tools)
        assert native_generation() == before
        if adopt:
            os.environ['AI_ACCESS'] = 'off'
            applied = authorization._native_call('firewall', request, model=False)
            assert not applied['isError'] and applied['structuredContent']['phase'] == 'adopted'
            assert 'undo' not in applied['structuredContent'] and native_generation() == before
            stale = authorization._native_call('firewall', request, model=False)
            assert stale['isError'] and native_generation() == before
            print('PASS: human-only adoption MCP, exact grant, AI-off operation, stale refusal and no native writes', flush=True)
            return
        applied = authorization._native_call('firewall', request)
        assert not applied['isError'] and applied['structuredContent']['phase'] == 'trial', 'the exact authorized MCP trial failed'
        before = native_generation()
        stale = authorization._native_call('firewall', request)
        assert stale['isError'] and native_generation() == before, 'MCP substituted another policy for a stale selection'
        reverted = authorization._native_call('firewall', applied['structuredContent']['undo'])
        assert not reverted['isError'] and reverted['structuredContent']['phase'] == 'recovered'
        assert status()['policy'] == selected['policy'], 'MCP cancellation did not verify the exact prior policy'
        changed = authorization._native_call('firewall', {'name': 'firewall_rule', 'arguments': {
            'target': status()['reference'], 'rule': 'a' * 32, 'direction': 'input', 'verdict': 'accept',
            'protocol': 'tcp', 'port': 2222, 'interface': 'eth0'}})
        assert not changed['isError'] and status()['policy']['rules'][0]['port'] == 2222
        current = status()
        kept = authorization._native_call('firewall', {'name': 'firewall_confirm', 'arguments': {'target': current['reference']}})
        assert not kept['isError'] and kept['structuredContent']['phase'] == 'confirmed'
        assert status()['policy']['rules'][1:] == selected['policy']['rules'][1:]
        print('PASS: real MCP discovery, spoof refusal, exact grants, stale refusal, cancellation, rule edit and confirmation', flush=True)
        os.environ['AI_ACCESS'] = 'off'
        request = {'name': 'firewall_enable', 'arguments': {'target': status()['reference']}}
        generation = native_generation()
        denied = authorization._native_call('firewall', request)
        assert denied['isError'] and native_generation() == generation, 'AI-off did not block a model proposal'
        terminal_workflow(status, native_generation)
    finally:
        os.environ.clear()
        os.environ.update(previous)


def terminal_workflow(status, native_generation):
    import select
    import time
    target = status()['reference']
    command = ['sh', str(REPO / 'spark-shell'), 'firewall']
    before = native_generation()
    dry = subprocess.run([*command, '--dry-run', 'enable', target], capture_output=True, timeout=10)
    assert dry.returncode == 0 and json.loads(dry.stdout)['status'] == 'validated'
    assert native_generation() == before
    script = ('import fcntl,os,sys,termios; os.setsid(); '
        'fcntl.ioctl(int(sys.argv[1]),termios.TIOCSCTTY,0); os.execv(sys.argv[2],sys.argv[2:])')
    def terminal(action, target, answer, kill_host=False):
        import fcntl
        from firewall_root import DIRECTORY
        master, slave = os.openpty()
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT, signal.SIGHUP} if kill_host else set())
        try:
            process = subprocess.Popen(['python3', '-B', '-I', '-c', script, str(slave), '/bin/sh',
                str(REPO / 'spark-shell'), 'firewall', action, target],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(slave,))
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)
        os.close(slave)
        lock = None
        try:
            prompt = bytearray()
            deadline = time.monotonic() + 10
            generation = native_generation()
            while b'Type yes:' not in prompt and len(prompt) < 8192 and time.monotonic() < deadline:
                if select.select([master], [], [], .1)[0]:
                    prompt.extend(os.read(master, 8192 - len(prompt)))
            assert b'Type yes:' in prompt and target.encode() in prompt, 'the exact terminal confirmation was not shown'
            assert native_generation() == generation, 'terminal work ran before human authorization'
            if kill_host:
                lock = os.open(DIRECTORY / '.lock', os.O_RDWR | os.O_NOFOLLOW)
                fcntl.flock(lock, fcntl.LOCK_EX)
            os.write(master, answer + b'\n')
            if kill_host:
                deadline = time.monotonic() + 5
                helper = None
                while helper is None and time.monotonic() < deadline:
                    pending = [process.pid]
                    while pending:
                        pid = pending.pop()
                        try:
                            pending.extend(map(int, Path(f'/proc/{pid}/task/{pid}/children').read_text().split()))
                            if b'firewall_root.py' in Path(f'/proc/{pid}/cmdline').read_bytes():
                                helper = pid
                        except (FileNotFoundError, ProcessLookupError):
                            pass
                    if helper is None:
                        time.sleep(.02)
                assert helper is not None, 'the authorized native read did not reach the held journal'
                process.kill()
                process.communicate(timeout=5)
                deadline = time.monotonic() + 3
                while Path(f'/proc/{helper}').exists() and time.monotonic() < deadline:
                    time.sleep(.05)
                assert not Path(f'/proc/{helper}').exists(), 'the native helper survived its requesting CLI'
                assert native_generation() == generation, 'a killed CLI dispatched a later firewall mutation'
                return process.returncode, {'status': 'caller-killed'}
            output, error = process.communicate(timeout=15)
            assert not error, 'the terminal operation emitted unexpected diagnostics'
            return process.returncode, json.loads(output)
        finally:
            if lock is not None:
                os.close(lock)
            os.close(master)
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
            process.stderr.close()
    code, declined = terminal('enable', target, b'no')
    assert code == 1 and declined['status'] == 'cancelled' and native_generation() == before
    code, applied = terminal('enable', target, b'yes')
    assert code == 0 and applied['phase'] == 'trial' and status()['policy']['enabled']
    code, reverted = terminal('cancel', status()['reference'], b'yes')
    assert code == 0 and reverted['phase'] == 'recovered'
    code, stopped = terminal('enable', status()['reference'], b'yes', kill_host=True)
    assert code == -signal.SIGKILL and stopped['status'] == 'caller-killed'
    print('PASS: real terminal dry-run, exact TTY denial/consent, recovery and caller SIGKILL with AI disabled (simulated human input)', flush=True)


def main():
    fence()
    if len(sys.argv) in (4, 5) and sys.argv[1] == '--inside' and (len(sys.argv) == 4 or sys.argv[4] == '--mcp'):
        inside(sys.argv[2], sys.argv[3], mcp=len(sys.argv) == 5)
        return 0
    if sys.argv[1:] not in ([], ['--mcp']):
        raise RuntimeError('run the disposable permission proof without arguments')
    if sys.argv[1:] and not (REPO / 'config.example').is_file():
        raise RuntimeError('the native MCP proof needs the complete repository fixture')
    sys.path.insert(0, str(REPO / 'lib'))
    from firewall_root import MODULES
    with tempfile.TemporaryDirectory(prefix='firewall-helper-', dir='/var/tmp') as folder:
        Path(folder).chmod(0o755)
        staging = Path(folder) / 'spark-shell' / 'firewall'
        staging.mkdir(parents=True, mode=0o755)
        for name in ('firewall_root', *MODULES):
            shutil.copyfile(REPO / 'lib' / (name + '.py'), staging / (name + '.py'))
            (staging / (name + '.py')).chmod(0o755 if name == 'firewall_root' else 0o644)
        command = ['bwrap', '--unshare-net', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
            '--die-with-parent', '--cap-drop', 'ALL', '--cap-add', 'CAP_NET_ADMIN',
            '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/tmp', '--tmpfs', '/var',
            '--dir', '/var/lib', '--dir', '/var/lib/spark-shell', '--proc', '/proc', '--dev', '/dev',
            '--ro-bind', str(staging.parent.parent), '/usr/libexec', '--ro-bind', str(REPO), '/tmp/repo',
            '--', 'python3', '-B', '-I', '/tmp/repo/test/firewall_permission_native.py', '--inside',
            os.readlink('/proc/self/ns/net'), os.readlink('/proc/self/ns/pid'), *sys.argv[1:]]
        return subprocess.run(command, timeout=60).returncode


if __name__ == '__main__':
    sys.exit(main())
