"""Native VPN IP changes through the real MCP authorization boundary."""
import copy

from vpn_contract import normalize
from vpn_mcp_native import Client
import vpn


def exercise(repo, native, identifiers, private_values):
    client = Client(repo)
    client.private_values = private_values
    try:
        for identifier in identifiers[:2]:
            row = next(row for row in native.snapshot() if row['uuid'] == identifier)
            path, protocol = row['path'], row['type']
            def selected():
                return next(item['tool']['arguments']['profile'] for item in client.rows()
                            if item.get('tool') and identifier in item.get('columns', []))
            def apply(tool, values):
                args = {'profile': selected(), **values}
                before = native.profile(path)
                refused = client.call(tool, args, approve=False)
                assert 'authorization' in refused['error']['message']
                assert native.profile(path) == before
                action = normalize(tool, args)
                old = vpn.owned(before[1], action['action'], action['value'])
                result = client.call(tool, args)['result']
                assert result['structuredContent']['status'] == 'succeeded', result
                settings = native.profile(path)[1]
                assert vpn.owned(settings, action['action'], action['value']) == vpn.desired(protocol, action['action'], action['value'])
                assert settings['connection']['uuid'] == identifier
                return result['structuredContent']['undo'], action, old
            def restore(receipt):
                undo, action, old = receipt
                result = client.call(undo['name'], undo['arguments'])['result']
                assert result['structuredContent']['status'] == 'succeeded', result
                assert vpn.owned(native.profile(path)[1], action['action'], action['value']) == old
            untouched = copy.deepcopy(native.profile(path)[1].get('vpn', {}))
            for family in (4, 6):
                address = apply('vpn_address', {'family': 'ipv'+str(family), 'method': 'manual',
                    'addresses': '198.18.1.10/24' if family == 4 else '2001:db8:1::10/64', 'gateway': 'none'})
                # Native Update2 normalizes never-default=true by clearing an
                # explicit gateway. Prove the public policy operation refuses
                # that conflict before dispatch, for both IP families.
                version, original = native.profile(path)
                modified = native.dbus.Dictionary(original, signature='sa{sv}')
                group = modified['ipv'+str(family)] = native.dbus.Dictionary(original['ipv'+str(family)], signature='sv')
                group['never-default'] = native.dbus.Boolean(False)
                group['gateway'] = '198.18.1.1' if family == 4 else 'fe80::1'
                native.update(path, version, vpn.canonical_ip_settings(modified))
                before = native.profile(path)
                assert before[1]['ipv'+str(family)]['gateway'] == group['gateway'], 'native gateway fixture was not applied'
                assert not before[1]['ipv'+str(family)].get('never-default', False)
                refused = client.call('vpn_routing', {'profile': selected(), 'family': 'ipv'+str(family),
                    'automatic': False, 'default_route': False})['result']
                assert refused['structuredContent']['status'] == 'failed', refused
                assert native.profile(path) == before, 'routing refusal changed the native gateway'
                native.update(path, before[0], vpn.canonical_ip_settings(original))
                route = apply('vpn_route', {'family': 'ipv'+str(family), 'present': True,
                    'destination': '198.18.2.0/24' if family == 4 else '2001:db8:2::/64', 'gateway': 'none', 'metric': 550})
                policy = apply('vpn_routing', {'family': 'ipv'+str(family), 'automatic': False, 'default_route': False})
                restore(policy)
                restore(route)
                if protocol == 'openvpn':
                    restore(apply('vpn_address', {'family': 'ipv'+str(family), 'method': 'auto', 'addresses': 'none', 'gateway': 'none'}))
                restore(address)
            if protocol == 'wireguard':
                peer = native.profile(path)[1]['wireguard']['peers'][0]['public-key']
                restore(apply('vpn_wireguard_routes', {'peer': str(peer), 'networks': '198.18.0.0/16,2001:db8::/32'}))
                restore(apply('vpn_wireguard_routes', {'peer': str(peer), 'networks': 'none'}))
            assert native.profile(path)[1].get('vpn', {}) == untouched
            assert not any(item['profile'] == path for item in native.active())
        print('PASS: native MCP VPN IPv4/IPv6 addresses, routes, peer networks, authorization denial and guarded recovery', flush=True)
    finally:
        client.close()
