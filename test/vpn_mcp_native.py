"""The real VPN provider and host authorization channel in an isolated fixture."""
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import threading
import time

from mcp_client import Consent


class Client:
    def __init__(self, repo, human=True):
        self.consent = Consent() if human else None
        argv = ['sh', str(repo/'spark-shell'), 'provide', 'vpn']
        env = dict(os.environ, SPARK_SHELL_NO_APPLY='1', SPARK_SHELL_PROVIDE_POLL='0.2')
        pipes = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.process = (self.consent.spawn(argv, env, **pipes) if human else
                        subprocess.Popen(argv, env=env, **pipes))
        self.messages = queue.Queue()
        self.reader = threading.Thread(target=lambda: [self.messages.put(json.loads(line)) for line in self.process.stdout], daemon=True)
        self.reader.start()
        self.number = 0
        self.notices = []
        self.private_values = ()
        self.request('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                   'clientInfo': {'name': 'spark-shell', 'version': 'fixture'}})
        self.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def send(self, value):
        self.process.stdin.write(json.dumps(value) + '\n')
        self.process.stdin.flush()

    def request(self, method, params=None, approve=False):
        number = self.number
        self.number += 1
        params = {} if params is None else params
        if approve:
            assert self.consent is not None
            self.consent.approve(number, params['name'], params['arguments'])
        self.send({'jsonrpc': '2.0', 'id': number, 'method': method, 'params': params})
        while True:
            reply = self.messages.get(timeout=50)
            assert all(value not in json.dumps(reply) for value in self.private_values), 'a private value reached the MCP response'
            if reply.get('id') == number:
                return reply
            self.notices.append(reply)

    def call(self, tool, arguments, approve=True):
        return self.request('tools/call', {'name': tool, 'arguments': arguments}, approve)

    def rows(self, uri='spark-shell://vpn/rows'):
        reply = self.request('resources/read', {'uri': uri})
        return json.loads(reply['result']['contents'][0]['text'])['rows']

    def close(self, interrupted=False):
        if interrupted:
            self.process.terminate()
        if not self.process.stdin.closed:
            self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
        self.reader.join(timeout=2)
        self.process.stdout.close()
        if self.consent:
            self.consent.close()
        assert self.process.returncode in ((0, -signal.SIGTERM, 128 + signal.SIGTERM) if interrupted else (0,)), 'the VPN provider did not close cleanly'


def exercise(repo, native, path, traffic):
    """Use one generated profile before the broader native lifecycle proof."""
    client = Client(repo)
    try:
        tools = client.request('tools/list')['result']['tools']
        assert len(tools) == 18 and all(tool['_meta'].get('spark-shell/approval') or
            tool['_meta'].get('spark-shell/person') for tool in tools)
        rows = client.rows()
        assert len([row for row in rows if row.get('tool') and row['tool']['name'] == 'vpn_connect']) == 1, 'native MCP profile discovery failed'
        assert {row['tool']['name'] for row in rows if row['id'].startswith('vpn:create-') or row['id'] == 'vpn:import'} == {
            'vpn_prepare_import', 'vpn_prepare_wireguard', 'vpn_prepare_openvpn'}
        selected = rows[0]['tool']['arguments']['profile']
        assert selected.startswith('vpn:') and len(selected.split(':')) == 3
        before = native.profile(path)
        denied = client.call('vpn_connect', {'profile': selected}, approve=False)
        assert 'authorization' in denied['error']['message']
        assert native.profile(path) == before and not any(a['profile'] == path for a in native.active())
        invalid = client.call('vpn_dns', {'profile': selected, 'family': 'ipv4', 'servers': '198.51.100.53', 'password': 'synthetic-private-input'})
        assert 'error' in invalid and 'synthetic-private-input' not in json.dumps(invalid)
        assert native.profile(path) == before
        client.request('resources/subscribe', {'uri': 'spark-shell://vpn/rows'})
        changed = client.call('vpn_dns', {'profile': selected, 'family': 'ipv4', 'servers': '198.51.100.53'})['result']
        assert changed['structuredContent']['status'] == 'succeeded', changed
        end = time.monotonic() + 10
        while not any(note.get('method') == 'notifications/resources/updated' for note in client.notices):
            assert time.monotonic() < end, 'subscribed VPN changes were not notified'
            client.notices.append(client.messages.get(timeout=10))
        stale = client.call('vpn_connect', {'profile': selected})['result']
        assert stale['isError'] and not any(a['profile'] == path for a in native.active())
        undo = changed['structuredContent']['undo']
        restored = client.call(undo['name'], undo['arguments'])['result']
        assert restored['structuredContent']['status'] == 'succeeded', restored
        # Lose the caller and its result after native dispatch. The new
        # provider has no original token or observer; only private history can
        # rediscover the exact guarded recovery.
        selected = client.rows()[0]['tool']['arguments']['profile']
        number = client.number
        args = {'profile': selected, 'family': 'ipv4', 'servers': '198.51.100.54'}
        client.consent.approve(number, 'vpn_dns', args)
        client.send({'jsonrpc': '2.0', 'id': number, 'method': 'tools/call',
                     'params': {'name': 'vpn_dns', 'arguments': args}})
        end = time.monotonic() + 20
        while True:
            try:
                if native.profile(path)[1]['ipv4'].get('dns-data') == ['198.51.100.54']:
                    break
            except Exception as why:
                # read while the provider writes it: refused, as half of it would be old, and asked again as a person is told
                # to (twice in CI, 2026-12-22 and 25). Any other refusal ends the proof
                if type(why).__name__ != 'Refused' or 'profile changed' not in str(why):
                    raise
            assert time.monotonic() < end, 'native lost-result fixture did not dispatch'
            time.sleep(.05)
        client.close(interrupted=True)
        history = Path(os.environ['XDG_STATE_HOME'])/'spark-shell/vpn'
        original = next(json.loads(file.read_text()) for file in history.glob('*.json')
                        if json.loads(file.read_text()).get('phase') in ('pending', 'ready'))
        for index in range(129):
            # Private fixture history makes the real recovery cross a page
            # boundary. These earlier markers own no current native change.
            marker = format(index, '032x')
            file = history/(marker + '.json')
            file.write_text(json.dumps({**original, 'marker': marker}))
            file.chmod(0o600)
        client = Client(repo)
        rows = client.rows()
        recoveries = []
        pages = 0
        while True:
            recoveries += [row['tool'] for row in rows if row.get('tool') and row['tool']['name'] == 'vpn_restore']
            following = [row['children'] for row in rows if row.get('children')]
            if not following:
                break
            assert len(following) == 1 and pages < 4, 'recovery pagination did not advance'
            pages += 1
            rows = client.rows(following[0])
        assert pages > 0, 'native recovery fixture did not exercise continuation'
        assert len(recoveries) == 1, 'restart did not recover the private configuration receipt'
        restored = client.call(recoveries[0]['name'], recoveries[0]['arguments'])['result']
        assert restored['structuredContent']['status'] == 'succeeded', restored
        for index in range(129):
            (history/(format(index, '032x') + '.json')).unlink()
        assert not any(row.get('tool', {}).get('name') == 'vpn_restore' for row in client.rows() if row.get('tool'))
        selected = client.rows()[0]['tool']['arguments']['profile']
        connected = client.call('vpn_connect', {'profile': selected})['result']
        assert connected['structuredContent']['status'] == 'succeeded', connected
        traffic()
        active_row = client.rows()[0]
        assert active_row['tool']['name'] == 'vpn_disconnect'
        undo = connected['structuredContent']['undo']
        restored = client.call(undo['name'], undo['arguments'])['result']
        assert restored['structuredContent']['status'] == 'succeeded', restored
        assert not any(a['profile'] == path for a in native.active())
        return ['native MCP discovery', 'exact human authorization', 'secret argument refusal',
                'native MCP configuration and guarded undo', 'stale MCP selection refusal',
                'MCP subscriptions', 'provider interruption and paginated receipt rediscovery',
                'MCP activation and authenticated traffic', 'MCP activation recovery']
    finally:
        client.close()


def credentials(repo, native, path, password, traffic):
    """Human private input crosses the real provider; model discovery cannot see it."""
    model = Client(repo, human=False)
    try:
        tools = model.request('tools/list')['result']['tools']
        assert 'vpn_authenticate' not in {tool['name'] for tool in tools}
        selected = next(row['tool']['arguments']['profile'] for row in model.rows() if row['tool'])
        denied = model.call('vpn_authenticate', {'profile': selected, 'password': '',
            'certificate_password': 'synthetic-refused-credential'}, approve=False)
        assert 'authorization' in denied['error']['message']
        assert not any(a['profile'] == path for a in native.active())
    finally:
        model.close()
    human = Client(repo)
    wrong = 'synthetic-rejected-certificate-password'
    human.private_values = password, wrong
    try:
        tool = next(tool for tool in human.request('tools/list')['result']['tools'] if tool['name'] == 'vpn_authenticate')
        assert tool['_meta']['spark-shell/person'] and tool['_meta']['spark-shell/approval']
        assert all(tool['inputSchema']['properties'][field]['format'] == 'password'
                   for field in ('password', 'certificate_password'))
        for secret, success in ((wrong, False), (password, True)):
            selected = next(row['tool']['arguments']['profile'] for row in human.rows()
                            if (row.get('tool') or {}).get('name') == 'vpn_connect')
            response = human.call('vpn_authenticate', {'profile': selected, 'password': '',
                'certificate_password': secret})['result']['structuredContent']
            assert (response['status'] == 'succeeded') == success, 'private native authentication outcome differs'
            if success:
                traffic()
                undo = response['undo']
                assert human.call(undo['name'], undo['arguments'])['result']['structuredContent']['status'] == 'succeeded'
            else:
                assert response['status'] in ('failed', 'unconfirmed')
                assert 'undo' in response, 'failed private activation lost its recovery receipt'
                undo = response['undo']
                recovered = human.call(undo['name'], undo['arguments'])['result']['structuredContent']
                assert recovered['status'] == 'succeeded', 'rejected authentication recovery was not confirmed'
            assert not any(a['profile'] == path for a in native.active())
        for file in (Path(os.environ['XDG_STATE_HOME'])/'spark-shell/vpn').glob('*.json'):
            assert all(secret not in file.read_text() for secret in human.private_values)
        return ['human-only private MCP discovery', 'MCP credential authorization denial',
                'rejected credential and fresh human retry', 'private MCP authentication and traffic',
                'private activation guarded recovery', 'credential-free MCP replies and recovery receipts']
    finally:
        human.close()


def saved_credentials(repo, native, path, password, traffic, work, key='cert-pass'):
    """Use a real private keyring and real OpenVPN authentication through MCP."""
    import secrets
    import dbus
    from vault import Vault, BUS, COL_I, ITEM_I
    from vpn import NM
    assert Path('/tmp/repo/test/vpn_tunnel_proof.py').is_file() and str(work) == '/tmp/work'
    assert key in ('cert-pass', 'password')
    previous_bus = os.environ.get('DBUS_SESSION_BUS_ADDRESS')
    identity = secrets.token_hex(8)
    socket_path = '/run/dbus/vpn_keyring_' + identity
    address = 'unix:path=' + socket_path
    os.environ['DBUS_SESSION_BUS_ADDRESS'] = address
    private = secrets.token_urlsafe(32).encode()
    home = work / ('keyring-' + identity)
    home.mkdir(mode=0o700)
    environment = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home/'data'), XDG_CACHE_HOME=str(home/'cache'))
    log_path = home / 'keyring.log'
    children, human, vault = [], None, None
    try:
        with log_path.open('wb') as log:
            children.append(subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--address=' + address],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log))
            end = time.monotonic() + 5
            while not Path(socket_path).is_socket():
                assert time.monotonic() < end and children[0].poll() is None
                time.sleep(.05)
            daemon = subprocess.Popen(['gnome-keyring-daemon', '--foreground', '--unlock', '--components=secrets',
                '--control-directory=/run/user/0/vpn-keyring-' + identity], stdin=subprocess.PIPE, stdout=log, stderr=log,
                env=environment)
            children.append(daemon)
            daemon.stdin.write(private)
            daemon.stdin.close()
        # This long-running fixture already initialized libdbus before it had
        # a session bus. Use the explicit new address instead of its cached
        # default; fresh provider/credential workers inherit the new address.
        bus = dbus.bus.BusConnection(address)
        end = time.monotonic() + 10
        while not bus.name_has_owner(BUS):
            assert time.monotonic() < end and daemon.poll() is None, 'private keyring did not start'
            time.sleep(.05)
        from unittest.mock import patch
        with patch.object(dbus, 'SessionBus', return_value=bus):
            vault = Vault()
        assert not vault.locked()
        version, _ = native.profile(path)
        settings = native.call(path, NM + '.Settings.Connection', 'GetSettings')
        settings['vpn']['data'][key + '-flags'] = '1'
        native.call(path, NM + '.Settings.Connection', 'Update2', settings, dbus.UInt32(1),
                    dbus.Dictionary({'version-id': dbus.UInt64(version)}, signature='sv'))
        collection = dbus.Interface(vault.obj(vault.collection()), COL_I)
        attrs = {'connection-uuid': str(settings['connection']['uuid']), 'setting-name': 'vpn',
                 'setting-key': key, 'xdg:schema': 'org.freedesktop.NetworkManager.Connection'}
        def create():
            props = dbus.Dictionary({ITEM_I + '.Label': dbus.String('private VPN fixture', variant_level=1),
                ITEM_I + '.Attributes': dbus.Dictionary(attrs, signature='ss', variant_level=1)}, signature='sv')
            item, prompt = collection.CreateItem(props, vault.secret(password.encode()), False, timeout=3)
            assert str(item) != '/' and str(prompt) == '/'
            return item
        create()
        model = Client(repo, human=False)
        try:
            assert 'vpn_connect_saved' not in {tool['name'] for tool in model.request('tools/list')['result']['tools']}
            selected = next(row['tool']['arguments']['profile'] for row in model.rows() if row.get('tool'))
            denied = model.call('vpn_connect_saved', {'profile': selected}, approve=False)
            assert 'authorization' in denied['error']['message']
        finally:
            model.close()
        human = Client(repo)
        human.private_values = password, private.decode()
        tool = next(tool for tool in human.request('tools/list')['result']['tools'] if tool['name'] == 'vpn_connect_saved')
        assert tool['_meta']['spark-shell/person'] and set(tool['inputSchema']['properties']) == {'profile'}
        def selected():
            return next(row['tool']['arguments']['profile'] for row in human.rows()
                        if (row.get('tool') or {}).get('name') == 'vpn_connect')
        before = native.profile(path)[0]
        for failure in ('locked', 'duplicate'):
            if failure == 'locked':
                vault.lock()
            else:
                duplicate = create()
            response = human.call('vpn_connect_saved', {'profile': selected()})['result']['structuredContent']
            assert response['status'] == 'failed', 'unavailable saved credentials started a VPN'
            assert native.profile(path)[0] == before and not any(a['profile'] == path for a in native.active())
            if failure == 'locked':
                vault.unlock(private)
            else:
                assert str(dbus.Interface(vault.obj(duplicate), ITEM_I).Delete(timeout=3)) == '/'
        response = human.call('vpn_connect_saved', {'profile': selected()})['result']['structuredContent']
        if response['status'] != 'succeeded':
            print('saved VPN outcome: ' + response['status'] + '; ' + response['receipt'], flush=True)
        assert response['status'] == 'succeeded'
        traffic()
        assert human.call(response['undo']['name'], response['undo']['arguments'])['result']['structuredContent']['status'] == 'succeeded'
        assert not any(a['profile'] == path for a in native.active())
        for file in (Path(os.environ['XDG_STATE_HOME']) / 'spark-shell/vpn').glob('*.json'):
            assert all(value not in file.read_text() for value in human.private_values)
        print('PASS: native saved-keyring VPN ' + key + ' authentication, traffic and guarded recovery through MCP', flush=True)
        return ['human-only saved-keyring MCP authorization', 'locked and duplicate keyring entries refuse before activation',
                'native saved ' + key + ' activation and authenticated traffic', 'saved credential guarded recovery',
                'saved credentials absent from protocol and receipts']
    finally:
        if human is not None:
            human.close()
        if vault is not None:
            vault.bus.close()
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        if previous_bus is None:
            os.environ.pop('DBUS_SESSION_BUS_ADDRESS', None)
        else:
            os.environ['DBUS_SESSION_BUS_ADDRESS'] = previous_bus
        if log_path.exists():
            assert password.encode() not in log_path.read_bytes() and private not in log_path.read_bytes()
