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
        assert len(tools) == 17
        assert {tool['name'] for tool in tools if tool['_meta'].get('spark-shell/person')} == {
            'vpn_prepare_import', 'vpn_prepare_wireguard', 'vpn_prepare_openvpn', 'vpn_import_create', 'vpn_import_cancel', 'vpn_authenticate'}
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
        profiles = [row for row in native.snapshot() if row['uuid'] not in before]
        assert len(profiles) == 1 and profiles[0]['type'] == protocol and not profiles[0]['active']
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
