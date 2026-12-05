#!/usr/bin/env python3
"""Native nftables transactions and traffic in an isolated network namespace.

No host policy is read or changed. Requires installed nftables, libnftnl,
libmnl, iproute2 and bubblewrap. These are simulated native results.
"""
import json
import os
from pathlib import Path
from unittest.mock import patch
import socket
import select
import signal
import struct
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]


def nonloopback(Nft, compile_policy, input_handle, output_handle):
    def run(*args):
        subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=3)
    run('ip', 'netns', 'add', 'firewall-peer')
    run('ip', 'link', 'add', 'arc-client', 'type', 'veth', 'peer', 'name', 'arc-peer')
    run('ip', 'link', 'set', 'arc-peer', 'netns', 'firewall-peer')
    run('ip', 'address', 'add', '198.18.0.1/24', 'dev', 'arc-client')
    run('ip', '-6', 'address', 'add', '2001:db8:1::1/64', 'dev', 'arc-client', 'nodad')
    run('ip', 'link', 'set', 'arc-client', 'up')
    run('ip', '-n', 'firewall-peer', 'address', 'add', '198.18.0.2/24', 'dev', 'arc-peer')
    run('ip', '-n', 'firewall-peer', '-6', 'address', 'add', '2001:db8:1::2/64', 'dev', 'arc-peer', 'nodad')
    run('ip', '-n', 'firewall-peer', 'link', 'set', 'arc-peer', 'up')
    base = {'enabled': True, 'inbound': 'drop', 'outbound': 'accept', 'rules': []}

    def apply(revision, policy):
        native = Nft()
        try:
            commands = compile_policy(native, revision, policy)
            commands += [native.dispatch('input', 'c_' + revision + '_i', handle=input_handle),
                         native.dispatch('output', 'c_' + revision + '_o', handle=output_handle)]
            native.transaction(native.generation(), commands)
        finally:
            native.close()

    sender = ('import socket,sys; family,source,destination,port,target=sys.argv[1:]; '
              's=socket.socket(int(family),socket.SOCK_DGRAM); '
              's.bind((source,int(port))); s.sendto(b"fixture",(destination,int(target))); s.close()')
    echo = ('import socket,sys; family,source=sys.argv[1:]; '
            's=socket.socket(int(family),socket.SOCK_DGRAM); s.settimeout(5); '
            's.bind((source,39004)); print("ready",flush=True)\n'
            'for _ in range(2):\n data,peer=s.recvfrom(32); s.sendto(data,peer)\n')
    dhcp = ('import socket,sys; family,source,port=sys.argv[1:]; '
            's=socket.socket(int(family),socket.SOCK_DGRAM); s.settimeout(.8); '
            's.bind((source,int(port))); print("ready",flush=True)\n'
            'try:\n data,peer=s.recvfrom(32); s.sendto(data,peer); print("received",flush=True)\n'
            'except TimeoutError:\n print("none",flush=True)\n')
    for index, (family, address, peer, server_port, client_port) in enumerate((
            (socket.AF_INET, '198.18.0.1', '198.18.0.2', 67, 68),
            (socket.AF_INET6, '2001:db8:1::1', '2001:db8:1::2', 547, 546))):
        apply(format(100 + index * 2, '032x'), base)
        for source, target, allowed in ((server_port, client_port, True),
                                         (39003, client_port, False), (server_port, 39002, False),
                                         (39003, 39002, False)):
            with socket.socket(family, socket.SOCK_DGRAM) as receiver:
                receiver.settimeout(.4)
                receiver.bind((address, target))
                run('ip', 'netns', 'exec', 'firewall-peer', 'python3', '-I', '-c', sender,
                    str(family), peer, address, str(source), str(target))
                try:
                    received = receiver.recv(32) == b'fixture'
                except TimeoutError:
                    received = False
                assert received == allowed, 'new non-loopback packet did not match the selected default'
        # A fresh peer address avoids reusing an established DHCP tuple from
        # the inbound proof. Drop-default output must allow only the port pair.
        alternate = '198.18.0.3' if family == socket.AF_INET else '2001:db8:1::3'
        options = ['-6'] if family == socket.AF_INET6 else []
        run('ip', '-n', 'firewall-peer', *options, 'address', 'add',
            alternate + ('/24' if family == socket.AF_INET else '/64'), 'dev', 'arc-peer',
            *(['nodad'] if family == socket.AF_INET6 else []))
        apply(format(200 + index, '032x'), base | {'outbound': 'drop'})
        for source, destination, allowed in ((client_port, server_port, True),
                                             (client_port + 10, server_port, False),
                                             (client_port, server_port + 10, False)):
            child = subprocess.Popen(['ip', 'netns', 'exec', 'firewall-peer', 'python3', '-I', '-c',
                dhcp, str(family), alternate, str(destination)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                assert select.select([child.stdout], [], [], 3)[0] and child.stdout.readline() == b'ready\n'
                with socket.socket(family, socket.SOCK_DGRAM) as connection:
                    connection.settimeout(.4)
                    connection.bind((address, source))
                    try:
                        connection.sendto(b'fixture', (alternate, destination))
                        received = connection.recv(32) == b'fixture'
                    except (TimeoutError, PermissionError):
                        received = False
                    assert received == allowed, 'outbound DHCP did not match its exact port pair'
                assert child.wait(timeout=2) == 0
                assert child.stdout.read() == (b'received\n' if allowed else b'none\n')
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
                child.stdout.close()
        apply(format(300 + index, '032x'), base)
        child = subprocess.Popen(['ip', 'netns', 'exec', 'firewall-peer', 'python3', '-I', '-c', echo, str(family), peer],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            assert select.select([child.stdout], [], [], 3)[0] and child.stdout.readline() == b'ready\n'
            with socket.socket(family, socket.SOCK_DGRAM) as connection:
                connection.settimeout(.4)
                connection.bind((address, 39005))
                connection.sendto(b'first', (peer, 39004))
                assert connection.recv(32) == b'first', 'established non-loopback reply was dropped'
                drop = {'id': 'a' * 32, 'direction': 'input', 'verdict': 'drop', 'protocol': 'udp',
                        'port': 39005, 'interface': 'arc-client'}
                apply(format(101 + index * 2, '032x'), base | {'rules': [drop]})
                connection.sendto(b'second', (peer, 39004))
                try:
                    connection.recv(32)
                    raise AssertionError('an established connection bypassed its explicit drop')
                except TimeoutError:
                    pass
            assert child.wait(timeout=3) == 0, 'the native peer did not send both replies'
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
            child.stdout.close()


def inside(parent_net, parent_pid):
    if (sys.flags.optimize or str(Path(__file__)) != '/tmp/repo/test/firewall_native_proof.py'
            or os.readlink('/proc/self/ns/net') == parent_net
            or os.readlink('/proc/self/ns/pid') == parent_pid
            or Path('/proc/1/comm').read_text().strip() != 'bwrap'
            or len(Path('/proc/self/uid_map').read_text().split()) != 3
            or Path('/proc/self/uid_map').read_text().split()[0::2] != ['0', '1']
            or int(Path('/proc/self/uid_map').read_text().split()[1]) <= 0
            or not any(' /tmp ' in line and ' - tmpfs ' in line
                       for line in Path('/proc/self/mountinfo').read_text().splitlines())):
        raise RuntimeError('the firewall proof requires its private namespaces')
    sys.path.insert(0, str(REPO / 'lib'))
    from firewall_nft import Nft, Refused, MAX_COMMANDS
    from firewall import compile_policy, snapshot
    from firewall_identity import Module, binding, commit, revalidate
    from firewall_readback import rules as native_rules, expressions, unique, elements
    from firewall_transaction import specification, compile_trial, verify as verify_trial, confirmation, prepare_transition, POLICY_OFF
    from firewall_journal import Journal
    from firewall_state import Firewall

    def nft(script):
        result = subprocess.run(['nft', '-f', '-'], input=script, text=True, capture_output=True, timeout=3)
        assert result.returncode == 0, 'native fixture setup failed: ' + result.stderr[:1000]
        return result

    def listed(*args):
        return json.loads(subprocess.check_output(['nft', '-j', '-a', 'list', *args], timeout=3))['nftables']

    def handle():
        return next(v['table']['handle'] for v in listed('table', 'inet', 'spark_shell') if 'table' in v)

    def compiled_readback(client, commands):
        actual = native_rules(client)
        new = {}
        for command in commands:
            if int.from_bytes(command[4:6], sys.byteorder) != 0xa06:
                continue
            fields = unique(command[20:])
            chain, expected = fields[2][1][:-1].decode(), expressions(fields[4][1])
            if 3 in fields:
                handle = int.from_bytes(fields[3][1], 'big')
                selected = [rule['expressions'] for rule in actual if rule['chain'] == chain and rule['handle'] == handle]
                assert selected == [expected], 'the replaced native dispatcher differs from its compiled expressions'
            else:
                new.setdefault(chain, []).append(expected)
        for chain, expected in new.items():
            selected = [rule['expressions'] for rule in actual if rule['chain'] == chain]
            assert selected == expected, ('native expressions differ from the compiled policy', chain,
                next(((a, b) for a, b in zip(expected, selected) if a != b), (len(expected), len(selected))))

    def refused(client, expected, commands, reason):
        try:
            client.transaction(expected, commands)
        except Refused as error:
            if str(error) != reason:
                raise
        else:
            raise AssertionError('an invalid native transaction was accepted')
        finally:
            client.close()

    client = Nft()
    client.generation()  # Load the installed native module before observing its kernfs node.
    initial = snapshot(client)
    assert initial['table'] is None and initial['objects'] == []
    before = client.generation()
    with Module() as module:
        captured = binding(client, module)
        commit(client, module, captured, [client.create_table()])
    assert client.generation() != before
    selected, before = handle(), client.generation()
    selected_snapshot = snapshot(client)
    assert selected_snapshot['table']['handle'] == selected
    with Module() as module:
        captured = binding(client, module)
    nft('create table inet unrelated')
    external_snapshot = snapshot(client)
    assert external_snapshot['fingerprint'] == selected_snapshot['fingerprint']
    assert len(external_snapshot['other_tables']) == 1
    with Module() as module:
        try:
            revalidate(client, module, captured)
        except Refused as error:
            assert str(error) == 'native firewall state changed; refresh the selected policy'
        else:
            raise AssertionError('equal managed JSON renewed an expired generation binding')
    foreign = listed('table', 'inet', 'unrelated')
    refused(client, before, [client.delete_table(selected)],
            'native firewall policy changed; refresh the selected target')
    assert handle() == selected
    client = Nft()
    before = client.generation()
    nft('delete table inet spark_shell\ncreate table inet spark_shell')
    replacement = handle()
    assert replacement != selected
    assert snapshot(client)['fingerprint'] != selected_snapshot['fingerprint']
    refused(client, before, [client.delete_table(selected)],
            'native firewall policy changed; refresh the selected target')
    assert handle() == replacement
    client = Nft()
    refused(client, client.generation(), [client.delete_table(selected)],
            'the selected native firewall object expired or disappeared')
    assert handle() == replacement

    subprocess.run(['ip', 'link', 'set', 'lo', 'up'], check=True, timeout=3)
    old, candidate, selector = 'c_' + '1' * 32, 'c_' + '2' * 32, 's_' + '3' * 32
    client = Nft()
    commands = [client.chain(old), client.chain(candidate), client.selector(selector),
                client.filter(old, 'accept'),
                client.filter(candidate, 'drop', 'udp', 39001, 'lo'),
                client.filter(candidate, 'accept'), client.chain('input'),
                client.dispatch('input', candidate, selector), client.dispatch('input', old)]
    client.transaction(client.generation(), commands)
    compiled_readback(client, commands)
    client.close()

    def traffic(family, port=39001, kind=socket.SOCK_DGRAM):
        address = '127.0.0.1' if family == socket.AF_INET else '::1'
        with socket.socket(family, kind) as receiver, socket.socket(family, kind) as sender:
            receiver.settimeout(.15)
            sender.settimeout(.15)
            receiver.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            receiver.bind((address, port))
            try:
                if kind == socket.SOCK_STREAM:
                    receiver.listen(1)
                    sender.connect((address, port))
                    connected, _ = receiver.accept()
                    connected.close()
                    return True
                sender.sendto(b'fixture', (address, port))
                return receiver.recv(32) == b'fixture'
            except TimeoutError:
                return False

    families = (socket.AF_INET, socket.AF_INET6)
    assert all(traffic(family) for family in families), 'the prior policy did not pass traffic'
    client = Nft()
    assert elements(client, selector) == []
    client.close()
    read, write = os.pipe()
    worker = os.fork()
    if worker == 0:
        os.close(read)
        try:
            client = Nft()
            client.transaction(client.generation(), [client.selector_element(selector, 1500)])
            os.write(write, b'ready')
            time.sleep(30)
        finally:
            os._exit(1)
    os.close(write)
    try:
        assert select.select([read], [], [], 3)[0] and os.read(read, 5) == b'ready', 'trial worker did not start'
        assert not any(traffic(family) for family in families), 'the candidate did not filter both families'
        client = Nft()
        selected_element = elements(client, selector)
        assert len(selected_element) == 1 and selected_element[0]['timeout_ms'] == 1500
        assert 0 <= selected_element[0]['remaining_ms'] <= 1500
        client.close()
        assert all(traffic(family, 39002) for family in families), 'another port was filtered'
        assert all(traffic(family, kind=socket.SOCK_STREAM) for family in families), 'another protocol was filtered'
    finally:
        os.close(read)
        os.kill(worker, signal.SIGKILL)
        _, ended = os.waitpid(worker, 0)
        assert os.WIFSIGNALED(ended) and os.WTERMSIG(ended) == signal.SIGKILL, 'the worker did not end through SIGKILL'
    time.sleep(1.7)
    assert all(traffic(family) for family in families), 'kernel expiry did not restore traffic'
    client = Nft()
    assert elements(client, selector) == []
    client.close()
    rules = [v['rule'] for v in listed('chain', 'inet', 'spark_shell', 'input') if 'rule' in v]
    permanent = rules[-1]['handle']
    client = Nft()
    refused(client, client.generation(), [client.selector_element(selector),
        client.dispatch('input', candidate, handle=permanent)],
        'the selected native firewall object expired or disappeared')
    assert all(traffic(family) for family in families), 'an expired trial changed permanent policy'
    client = Nft()
    client.transaction(client.generation(), [client.selector_element(selector, 10000)])
    client.transaction(client.generation(), [client.selector_element(selector),
        client.dispatch('input', candidate, handle=permanent)])
    client.close()
    assert not any(traffic(family) for family in families), 'confirmed candidate did not remain active'
    client = Nft()
    client.transaction(client.generation(), [client.dispatch('input', old, handle=permanent)])
    client.close()
    assert all(traffic(family) for family in families), 'the prior chain could not be restored'
    outbound = 'c_' + '4' * 32
    client = Nft()
    client.transaction(client.generation(), [client.chain(outbound),
        client.filter(outbound, 'drop', 'tcp', 39001, 'lo', 'output'),
        client.filter(outbound, 'accept'), client.chain('output'), client.dispatch('output', outbound)])
    client.close()
    assert not any(traffic(family, kind=socket.SOCK_STREAM) for family in families), 'outbound TCP was not filtered'
    assert all(traffic(family) for family in families), 'outbound TCP filtered UDP'
    for chain, expected in ((candidate, 'iifname'), (outbound, 'oifname')):
        predicate = next(v['rule']['expr'] for v in listed('chain', 'inet', 'spark_shell', chain) if 'rule' in v)
        assert any(value.get('match', {}).get('left') == {'meta': {'key': expected}} for value in predicate), 'native interface direction differs'
    # Compile the largest supported policy and prove a nonmatching interface
    # cannot filter loopback traffic, even for otherwise matching predicates.
    revision = '6' * 32
    policy = {'enabled': True, 'inbound': 'drop', 'outbound': 'drop', 'rules': [
        {'id': format(index, '032x'), 'direction': 'input' if index % 2 == 0 else 'output',
         'verdict': 'drop', 'protocol': 'udp' if index % 2 == 0 else 'tcp', 'port': 39001,
         'interface': 'unused' + str(index)} for index in range(128)]}
    output_handle = next(v['rule']['handle'] for v in listed('chain', 'inet', 'spark_shell', 'output') if 'rule' in v)
    client = Nft()
    commands = compile_policy(client, revision, policy)
    commands += [client.dispatch('input', 'c_' + revision + '_i', handle=permanent),
                 client.dispatch('output', 'c_' + revision + '_o', handle=output_handle)]
    client.transaction(client.generation(), commands)
    compiled_readback(client, commands)
    client.close()
    assert all(traffic(family) for family in families), 'a nonmatching interface filtered UDP'
    assert all(traffic(family, kind=socket.SOCK_STREAM) for family in families), 'a nonmatching interface filtered TCP'
    bulk = 'c_' + '5' * 32
    client = Nft()
    commands = [client.chain(bulk)] + [client.filter(bulk, 'accept') for _ in range(MAX_COMMANDS - 1)]
    client.transaction(client.generation(), commands)
    client.close()
    assert len([v for v in listed('chain', 'inet', 'spark_shell', bulk) if 'rule' in v]) == MAX_COMMANDS - 1
    nonloopback(Nft, compile_policy, permanent, output_handle)
    # Start a separate lifecycle fixture, then preserve its native base hooks
    # across every subsequent transition, including fallback after timeout.
    spec = specification(policy, policy, 30)
    client = Nft(seconds=15)
    client.transaction(client.generation(), [client.delete_table(handle())])
    commands = compile_trial(client, spec)
    batch_commands = len(commands)
    batch_bytes = sum(map(len, commands))
    started = time.monotonic()
    client.transaction(client.generation(), commands)
    trial = verify_trial(client, spec)
    assert trial['active'] and trial['policy'] == policy
    client.transaction(client.generation(), confirmation(client, spec, trial['handles']))
    confirmed = verify_trial(client, spec, confirmed=True)
    assert not confirmed['active'] and confirmed['policy'] == policy
    batch_seconds = time.monotonic() - started
    hooks = {row['chain']['name']: row['chain']['handle'] for row in confirmed['snapshot']['objects']
             if 'chain' in row and row['chain']['name'] in ('input', 'output')}
    previous_dispatchers = {name: confirmed['handles'][name] for name in hooks}
    spec, commands, original = prepare_transition(client, spec, True, policy)
    transition_size = {'commands': len(commands), 'bytes': sum(map(len, commands))}
    client.transaction(original['generation'], commands)
    trial = verify_trial(client, spec)
    assert trial['active']
    client.transaction(client.generation(), confirmation(client, spec, trial['handles']))
    confirmed = verify_trial(client, spec, confirmed=True)
    assert hooks == {row['chain']['name']: row['chain']['handle'] for row in confirmed['snapshot']['objects']
                     if 'chain' in row and row['chain']['name'] in ('input', 'output')}
    assert previous_dispatchers == {name: confirmed['handles'][name] for name in hooks}
    client.close()
    # A later foreign hook at the same priority counts packets before the
    # existing managed drop. Recreating that hook would invert this ordering
    # and prevent its counter from observing packets after trial expiry.
    drop = {'enabled': True, 'inbound': 'accept', 'outbound': 'accept', 'rules': [
        {'id': 'a' * 32, 'direction': 'input', 'verdict': 'drop', 'protocol': 'udp', 'port': 39002, 'interface': 'lo'}]}
    client = Nft(seconds=15)
    spec, commands, original = prepare_transition(client, spec, True, drop)
    client.transaction(original['generation'], commands)
    trial = verify_trial(client, spec)
    client.transaction(client.generation(), confirmation(client, spec, trial['handles']))
    verify_trial(client, spec, confirmed=True)
    client.close()
    nft('add chain inet unrelated input { type filter hook input priority 0; policy accept; }\n'
        'add rule inet unrelated input udp dport 39002 counter')
    def counted():
        return next(expression['counter']['packets'] for row in listed('table', 'inet', 'unrelated')
                    if 'rule' in row for expression in row['rule']['expr'] if 'counter' in expression)
    before_count = counted()
    assert not traffic(socket.AF_INET, 39002), 'the selected managed policy did not drop traffic'
    assert counted() == before_count + 1, 'the foreign hook did not precede the managed drop'
    client = Nft(seconds=15)
    spec, commands, original = prepare_transition(client, spec, True, POLICY_OFF, 15)
    client.transaction(original['generation'], commands)
    verify_trial(client, spec)
    client.close()
    assert traffic(socket.AF_INET, 39002), 'the candidate did not pass traffic'
    assert counted() == before_count + 2, 'the foreign hook changed during the trial'
    time.sleep(15.1)
    assert not traffic(socket.AF_INET, 39002), 'fallback did not restore the managed drop'
    assert counted() == before_count + 3, 'fallback changed native equal-priority hook ordering'
    foreign = listed('table', 'inet', 'unrelated')
    client = Nft()
    expired = verify_trial(client, spec)
    assert not expired['active'] and expired['policy'] == drop
    spec, commands, original = prepare_transition(client, spec, False, POLICY_OFF)
    client.transaction(original['generation'], commands)
    resumed = verify_trial(client, spec)
    assert resumed['active'], 'a new trial did not resume from the expired policy'
    client.transaction(client.generation(), confirmation(client, spec, resumed['handles']))
    assert verify_trial(client, spec, confirmed=True)['policy'] == POLICY_OFF
    client.close()
    nft('add rule inet spark_shell input counter accept')
    changed = listed('table', 'inet', 'spark_shell')
    client = Nft()
    try:
        verify_trial(client, spec, confirmed=True)
    except Refused:
        pass
    else:
        raise AssertionError('a concurrent managed-table edit was adopted as the prepared policy')
    finally:
        client.close()
    assert listed('table', 'inet', 'spark_shell') == changed, 'readback overwrote a concurrent native edit'
    client = Nft()
    client.transaction(client.generation(), [client.delete_table(handle())])
    client.close()
    # The operation layer records intent before dispatch and reconstructs a
    # completed native trial after its worker dies before saving the result.
    journal_path = Path('/tmp/firewall-domain')
    client = Nft(seconds=15)
    authorized = []
    with Module() as module, Journal(journal_path, client.check) as journal:
        domain = Firewall(journal, client, module, lambda: authorized.append(True))
        selected = domain.select()['reference']
        assert domain.change('apply', selected, 'a' * 64, POLICY_OFF, 15)['status'] == 'trial'
        selected = domain.select()['reference']
        assert domain.change('confirm', selected, 'b' * 64)['status'] == 'confirmed'
        before_refusal = client.generation()
        try:
            domain.change('apply', selected, 'c' * 64, POLICY_OFF)
        except Refused:
            pass
        else:
            raise AssertionError('a stale domain selection reached mutation')
        assert client.generation() == before_refusal
        assert len(authorized) == 4
        assert domain.change('apply', domain.select()['reference'], 'c' * 64, drop, 15)['status'] == 'trial'
        assert domain.change('cancel', domain.select()['reference'], 'd' * 64)['status'] == 'recovered'
        assert domain.select()['policy'] == POLICY_OFF
    client.close()
    worker = os.fork()
    if worker == 0:
        try:
            client = Nft(seconds=15)
            with Module() as module, Journal(journal_path, client.check) as journal:
                domain = Firewall(journal, client, module, lambda: None)
                with patch.object(domain, 'settle', side_effect=lambda *_: os.kill(os.getpid(), signal.SIGKILL)):
                    domain.change('apply', domain.select()['reference'], 'e' * 64, POLICY_OFF, 15)
        finally:
            os._exit(1)
    _, ended = os.waitpid(worker, 0)
    assert os.WIFSIGNALED(ended) and os.WTERMSIG(ended) == signal.SIGKILL
    client = Nft(seconds=15)
    with Module() as module, Journal(journal_path, client.check) as journal:
        assert journal.read()['pending']['receipt'] == 'e' * 64
        domain = Firewall(journal, client, module, lambda: None)
        selected = domain.select()
        # Status finds the outcome but never writes it; the next change does.
        assert selected['active'] and journal.read()['pending']['receipt'] == 'e' * 64
        assert domain.interrupted == 'e' * 64 and domain.state['last'] == {'receipt': 'e' * 64, 'status': 'trial'}
        assert domain.change('cancel', selected['reference'], 'f' * 64)['status'] == 'recovered'
        assert journal.read()['pending'] is None
        selected = domain.select()
        with patch.object(client, 'transaction', side_effect=Refused('fixture dispatch interruption', 'unconfirmed')):
            try:
                domain.change('apply', selected['reference'], '1' * 64, POLICY_OFF, 15)
            except Refused:
                pass
            else:
                raise AssertionError('a failed native dispatch was reported as complete')
        domain = Firewall(journal, client, module, lambda: None)
        domain.select()
        assert journal.read()['pending']['receipt'] == '1' * 64
        assert domain.state['last'] == {'receipt': '1' * 64, 'status': 'not-applied'}
    client.close()
    assert listed('table', 'inet', 'unrelated') == foreign, 'unrelated native policy changed'
    # Lost completion plus an unrelated native edit must not silently infer
    # success. Fresh adoption changes only the journal, even after replacement
    # by an identical table, and cannot authorize historical undo.
    from firewall_root import public
    client = Nft(seconds=45)
    client.transaction(client.generation(), [client.delete_table(handle())])
    with Module() as module, Journal(Path('/tmp/firewall-adoption'), client.check) as journal:
        domain = Firewall(journal, client, module, lambda: None)
        with patch.object(domain, 'settle', side_effect=OSError('fixture lost completion')):
            try:
                domain.change('apply', domain.select()['reference'], '2' * 64, drop, 15)
            except Refused as error:
                assert error.status == 'unconfirmed'
            else:
                raise AssertionError('lost completion was reported as successful')
        pending = journal.read()['pending']
        assert pending['anchor'] is None
        nft('add table inet adoption_noise')
        try:
            domain.select()
        except Refused as error:
            assert error.status == 'unconfirmed'
        else:
            raise AssertionError('an active trial was offered for adoption')
        deadline = time.monotonic() + 17
        while verify_trial(client, pending['spec'])['active']:
            assert time.monotonic() < deadline, 'native trial did not expire'
            time.sleep(.1)
        domain = Firewall(journal, client, module, lambda: None)
        selected = domain.select()
        exposed = public(domain, selected)
        assert exposed['status'] == 'adoptable' and exposed['undo_policy'] is None
        assert exposed['unresolved'] == '2' * 64 and exposed['policy'] == POLICY_OFF
        assert journal.read()['pending'] == pending
        nft('add rule inet spark_shell input counter accept')
        altered = listed('table', 'inet', 'spark_shell')
        with patch.object(client, 'transaction', side_effect=AssertionError('discovery changed native policy')):
            try:
                domain.select()
            except Refused:
                pass
            else:
                raise AssertionError('altered native expressions were offered for adoption')
        assert listed('table', 'inet', 'spark_shell') == altered
        extra = [row['rule']['handle'] for row in altered if 'rule' in row and row['rule']['chain'] == 'input'][-1]
        client.transaction(client.generation(), [client.delete_rule('input', extra)])
        # Recreate the exact expired expression program with new handles.
        commands = [command for command in compile_trial(client, pending['spec'])
                    if struct.unpack_from('=H', command, 4)[0] != 0xa0c]
        client.transaction(client.generation(), [client.delete_table(handle()), *commands])
        replacement = listed('table', 'inet', 'spark_shell')
        with patch.object(client, 'transaction', side_effect=AssertionError('adoption wrote native policy')):
            try:
                domain.change('adopt', selected['reference'], '3' * 64)
            except Refused:
                pass
            else:
                raise AssertionError('stale adoption selected a replacement table')
            fresh = domain.select()
            assert fresh['reference'] != selected['reference']
            unresolved = journal.read()
            assert domain.change('adopt', fresh['reference'], '3' * 64)['status'] == 'adopted'
        assert listed('table', 'inet', 'spark_shell') == replacement
        assert journal.read()['retired']['pending'] == pending
        domain = Firewall(journal, client, module, lambda: None)
        baseline = domain.select()
        exposed = public(domain, baseline)
        assert exposed['status'] == 'adopted' and exposed['undo_policy'] is None
        assert exposed['retired'] == '2' * 64 and exposed['receipt'] == '3' * 64
        # Faults on either side of the real atomic journal save keep the old
        # intent available. A completed rename may survive a lost fsync reply;
        # its caller must still receive unconfirmed, never historical success.
        save = journal.save
        for renamed in (False, True):
            save(unresolved)
            domain = Firewall(journal, client, module, lambda: None)
            target = domain.select()['reference']
            def failed_save(value):
                if renamed:
                    save(value)
                raise OSError('fixture journal acknowledgement lost')
            with patch.object(journal, 'save', side_effect=failed_save), \
                    patch.object(client, 'transaction', side_effect=AssertionError('adoption wrote native policy')):
                try:
                    domain.change('adopt', target, '8' * 64)
                except Refused as error:
                    assert error.status == 'unconfirmed'
                else:
                    raise AssertionError('a failed journal acknowledgement reported success')
            durable = journal.read()
            assert (durable['retired']['pending'] if renamed else durable['pending']) == pending
            assert listed('table', 'inet', 'spark_shell') == replacement
        domain = Firewall(journal, client, module, lambda: None)
        baseline = domain.select()
        assert public(domain, baseline)['undo_policy'] is None
        try:
            domain.change('undo', baseline['reference'], '4' * 64)
        except Refused:
            pass
        else:
            raise AssertionError('fresh adoption retained historical undo')
        domain.change('apply', baseline['reference'], '4' * 64, drop, 15)
        domain.change('confirm', domain.select()['reference'], '5' * 64)
        assert public(domain, domain.select())['undo_policy'] == POLICY_OFF
        domain.change('undo', domain.select()['reference'], '6' * 64)
        domain.change('confirm', domain.select()['reference'], '7' * 64)
        assert domain.select()['policy'] == POLICY_OFF
        assert journal.read()['retired']['pending'] == pending
    client.close()
    assert listed('table', 'inet', 'unrelated') == foreign
    print(json.dumps({'result': 'passed', 'simulated_native': True,
        'two_policy_transaction': {'commands': batch_commands, 'bytes': batch_bytes, 'apply_verify_confirm_seconds': batch_seconds},
        'maximum_transition': transition_size, 'checks': [
        'full native generation', 'unrelated concurrent edit refusal', 'table replacement refusal',
        'native module inode and original generation binding',
        'exact-handle deletion refusal', 'compiled interface/protocol/port rule',
        'IPv4 and IPv6 candidate traffic', 'kernel expiry recovery after worker SIGKILL',
        'expired confirmation atomic refusal', 'live confirmation', 'prior chain restoration',
        'outbound TCP and protocol isolation', 'complete native policy expression readback', 'nonmatching interfaces preserved',
        'complete maximum policy and command batch', 'two maximum policies atomically trialled and confirmed',
        'base-chain and dispatcher handles preserved', 'equal-priority foreign hook ordering preserved after fallback',
        'new trial after expiry prunes only inactive policy',
        'durable domain apply/confirm/cancel and stale refusal',
        'domain recovery after SIGKILL before result journal', 'interrupted pre-dispatch intent reconciliation',
        'explicit adoption after concurrent native edits and identical table replacement',
        'active-trial adoption refusal', 'adoption retains unconfirmed history without native writes',
        'altered native expression adoption refusal', 'adoption journal failure before and after atomic save',
        'adoption restart and historical undo refusal', 'subsequent undo restores only the adopted baseline',
        'non-loopback new traffic denied', 'DHCP client reply ports and source ports',
        'established replies allowed', 'explicit drops override established traffic',
        'unrelated native policy preservation']}))


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--inside':
        inside(sys.argv[2], sys.argv[3])
        return 0
    if sys.argv[1:]:
        raise ValueError('run the isolated native firewall proof without arguments')
    command = ['bwrap', '--unshare-all', '--uid', '0', '--gid', '0', '--cap-add', 'CAP_NET_ADMIN',
        '--cap-add', 'CAP_SYS_ADMIN', '--cap-add', 'CAP_NET_BIND_SERVICE',
        '--die-with-parent', '--ro-bind', '/', '/', '--tmpfs', '/run', '--tmpfs', '/tmp',
        '--proc', '/proc', '--dev', '/dev', '--ro-bind', str(REPO), '/tmp/repo',
        '--setenv', 'PATH', os.environ['PATH'] + ':/usr/sbin:/sbin',
        '--', 'python3', '-B', '-I', '/tmp/repo/test/firewall_native_proof.py', '--inside',
        os.readlink('/proc/self/ns/net'), os.readlink('/proc/self/ns/pid')]
    return subprocess.run(command, timeout=120).returncode


if __name__ == '__main__':
    sys.exit(main())
