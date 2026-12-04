"""Human-only native VPN imports through the real MCP authorization channel."""
import json
import os
from pathlib import Path
import time
import subprocess

from vpn_mcp_native import Client


def exercise(repo, native, protocol, source, content, form=None, private_values=()):
    root = Path(os.environ['XDG_STATE_HOME'])/'spark-shell/vpn-imports'
    previous = set(root.iterdir()) if root.exists() else set()
    before = {row['uuid'] for row in native.snapshot()}
    tool = 'vpn_prepare_import' if form is None else 'vpn_prepare_' + protocol
    arguments = {'protocol': protocol, 'source': str(source), 'name': 'Office'} if form is None else form
    ordinary = Client(repo, human=False)
    ordinary.private_values = private_values
    try:
        tools = ordinary.request('tools/list')['result']['tools']
        assert len(tools) == 11 and not any(tool['_meta'].get('spark-shell/person') for tool in tools)
        denied = ordinary.call(tool, arguments, approve=False)
        assert 'authorization' in denied['error']['message']
        assert (set(root.iterdir()) if root.exists() else set()) == previous
    finally:
        ordinary.close()
    client = Client(repo)
    client.private_values = private_values
    try:
        tools = client.request('tools/list')['result']['tools']
        assert len(tools) == 18
        templates = client.request('resources/templates/list')['result']['resourceTemplates']
        assert any('prepared' in item['uriTemplate'] for item in templates)
        assert {tool['name'] for tool in tools if tool['_meta'].get('spark-shell/person')} == {
            'vpn_prepare_import', 'vpn_prepare_wireguard', 'vpn_prepare_openvpn', 'vpn_import_create', 'vpn_import_cancel', 'vpn_authenticate', 'vpn_connect_saved'}
        denied = client.call(tool, arguments, approve=False)
        assert 'authorization' in denied['error']['message']
        prepared = client.call(tool, arguments)['result']['structuredContent']
        assert prepared['status'] == 'succeeded', prepared
        if protocol == 'wireguard':
            assert len(prepared['review']['public_key']) == 44
            assert prepared['review']['ipv4']['addresses'] == ['198.18.0.2/24']
            if form:
                assert prepared['review']['ipv6']['addresses'] == ['2001:db8:1::2/64']
        reference = prepared['prepared']
        review_uri = 'spark-shell://vpn/rows/prepared/' + reference
        assert prepared['open'] == review_uri
        assert any(row.get('children') == review_uri for row in client.rows())
        review_rows = client.rows(review_uri)
        assert [row['tool'] for row in review_rows if row.get('tool')] == [
            {'name': 'vpn_import_create', 'arguments': {'prepared': reference}},
            {'name': 'vpn_import_cancel', 'arguments': {'prepared': reference}}]
        assert any(prepared['review']['name'] in row['columns'] for row in review_rows)
        ordinary = Client(repo, human=False)
        try:
            refusal = ordinary.request('resources/read', {'uri': review_uri})
            assert 'human-only' in refusal['error']['message']
            templates = ordinary.request('resources/templates/list')['result']['resourceTemplates']
            assert not any('prepared' in item['uriTemplate'] for item in templates)
        finally:
            ordinary.close()
        assert str(source) not in json.dumps(prepared) and content not in json.dumps(prepared)
        assert {row['uuid'] for row in native.snapshot()} == before
        draft = set(root.iterdir())
        assert len(draft - previous) == 1
        if protocol == 'wireguard':
            owner = next(iter(draft - previous))
            private = next(line.split('=', 1)[1].strip() for line in
                (owner/'assets/profile.conf').read_text().splitlines() if line.startswith('PrivateKey='))
            derived = subprocess.run(['wg', 'pubkey'], input=(private + '\n').encode(),
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, check=True).stdout.decode().strip()
            assert prepared['review']['public_key'] == derived, 'review showed a different WireGuard identity'
            assert private not in json.dumps(prepared), 'review exposed private key material'
            client.private_values = (*private_values, private)
        denied = client.call('vpn_import_create', {'prepared': reference}, approve=False)
        assert 'authorization' in denied['error']['message']
        # Review binds the private snapshot, not a file replaced after selection.
        source.write_text('replacement after human review')
        created = client.call('vpn_import_create', {'prepared': reference})['result']['structuredContent']
        assert created['status'] == 'succeeded', created
        assert created['open'] == 'spark-shell://vpn/rows/profiles'
        assert not any(row['id'] == reference for row in client.rows(created['open']))
        assert 'error' in client.request('resources/read', {'uri': review_uri}), 'submitted draft remained reviewable'
        profiles = [row for row in native.snapshot() if row['uuid'] not in before]
        assert len(profiles) == 1 and profiles[0]['type'] == protocol and not profiles[0]['active']
        if protocol == 'openvpn' and form:
            data = native.profile(profiles[0]['path'])[1]['vpn']['data']
            assert data['connection-type'] == form['authentication'] == prepared['review']['authentication']
            if form['authentication'] != 'tls':
                assert data['username'] == form['username'] and data['password-flags'] == '2'
            if form['authentication'] != 'password':
                assert data['cert-pass-flags'] == '2'
        assert set(root.iterdir()) == draft
        reused = client.call('vpn_import_create', {'prepared': reference})['result']
        assert reused['isError']
        assert len([row for row in native.snapshot() if row['uuid'] not in before]) == 1
        # A provider restart rediscovers the acknowledged creation, never a new
        # prepared token. It may remove only the unchanged, inactive profile.
        client.close()
        client = Client(repo)
        client.private_values = private_values
        choices = [row['tool'] for row in client.rows() if row.get('tool') and
                   row['tool']['name'] == 'vpn_restore' and
                   row['tool']['arguments']['receipt'] == created['undo']['arguments']['receipt']]
        assert len(choices) == 1
        restored = client.call(choices[0]['name'], choices[0]['arguments'])['result']['structuredContent']
        assert restored['status'] == 'succeeded', restored
        assert {row['uuid'] for row in native.snapshot()} == before
        assert set(root.iterdir()) == previous, 'confirmed removal retained unreferenced import credentials'
        draft = previous
        source.write_text(content)
        prepared = client.call(tool, arguments)['result']['structuredContent']
        assert prepared['status'] == 'succeeded', prepared
        assert len(set(root.iterdir()) - draft) == 1
        cancelled = client.call('vpn_import_cancel', {'prepared': prepared['prepared']})['result']['structuredContent']
        assert cancelled['status'] == 'succeeded' and set(root.iterdir()) == draft
        assert cancelled['open'] == 'spark-shell://vpn/rows/profiles'
        assert not any(row['id'] == prepared['prepared'] for row in client.rows(cancelled['open']))
        assert 'error' in client.request('resources/read', {'uri': 'spark-shell://vpn/rows/prepared/' + prepared['prepared']})
        prepared = client.call(tool, arguments)['result']['structuredContent']
        assert prepared['status'] == 'succeeded', prepared
        client.close(interrupted=True)
        end = time.monotonic() + 5
        while set(root.iterdir()) != draft and time.monotonic() < end:
            time.sleep(.05)
        assert set(root.iterdir()) == draft, 'provider interruption retained an unsubmitted credential draft'
        client = Client(repo)
        client.private_values = private_values
        stale = client.call('vpn_import_create', {'prepared': prepared['prepared']})['result']
        assert stale['isError'] and {row['uuid'] for row in native.snapshot()} == before
    finally:
        client.close()


def passwords(repo, native, work, username, password, traffic):
    """Prepare, create and authenticate both password modes through the host."""
    client = Client(repo)
    client.private_values = username, password
    saved_checks = []
    try:
        for mode in ('password', 'password-tls'):
            before = {row['uuid'] for row in native.snapshot()}
            form = {'name': 'Password fixture', 'host': '192.0.2.1', 'port': 1194, 'transport': 'udp',
                    'authentication': mode, 'username': username, 'ca': str(work/'ca.crt'),
                    'certificate': '' if mode == 'password' else str(work/'client.crt'),
                    'private_key_file': '' if mode == 'password' else str(work/'client.key')}
            prepared = client.call('vpn_prepare_openvpn', form)['result']['structuredContent']
            assert prepared['status'] == 'succeeded' and prepared['review']['authentication'] == mode
            created = client.call('vpn_import_create', {'prepared': prepared['prepared']})['result']['structuredContent']
            assert created['status'] == 'succeeded', created['receipt']
            profiles = [row for row in native.snapshot() if row['uuid'] not in before]
            assert len(profiles) == 1 and not profiles[0]['active']
            profile = profiles[0]
            selected = next(row['tool']['arguments']['profile'] for row in client.rows()
                            if profile['uuid'] in row.get('columns', []) and row.get('tool'))
            authenticated = client.call('vpn_authenticate', {'profile': selected,
                'password': password, 'certificate_password': ''})['result']['structuredContent']
            if authenticated['status'] != 'succeeded':
                print('password-mode outcome: ' + authenticated['status'] + '; ' + authenticated['receipt'], flush=True)
                raise AssertionError('password-mode activation was not verified')
            traffic()
            recovered = client.call(authenticated['undo']['name'], authenticated['undo']['arguments'])['result']['structuredContent']
            assert recovered['status'] == 'succeeded'
            from vpn_mcp_native import saved_credentials
            saved_checks += saved_credentials(repo, native, profile['path'], password, traffic, work, key='password')
            # Activation changes the native profile revision. Creation undo
            # deliberately refuses that changed baseline; remove a fresh row.
            selected = next(row['tool']['arguments']['profile'] for row in client.rows()
                            if profile['uuid'] in row.get('columns', []) and row.get('tool'))
            removed = client.call('vpn_remove', {'profile': selected})['result']['structuredContent']
            assert removed['status'] == 'succeeded'
            assert {row['uuid'] for row in native.snapshot()} == before
        for path in (Path(os.environ['XDG_STATE_HOME'])/'spark-shell/vpn').glob('*.json'):
            assert password not in path.read_text()
        return ['MCP password and password-TLS creation, private authentication, traffic and removal'] + saved_checks
    finally:
        client.close()
