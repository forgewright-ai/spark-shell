"""Private human form input for native WireGuard and OpenVPN creation.

The output is secret-bearing parser input, never a receipt or model response.
Installed native importers remain responsible for the resulting settings.
"""
import base64
import ipaddress

from vpn import Refused, host, port, public_key
from vpn_import import openvpn_quote


def key(value, generate=False, check=lambda: None):
    if value == '' and generate:
        from vpn_keys import run
        value = run('genkey', check=check)
    if not isinstance(value, str) or len(value) != 44:
        raise Refused('enter a valid WireGuard key')
    try:
        raw = base64.b64decode(value, validate=True)
        if len(raw) != 32 or not any(raw) or base64.b64encode(raw).decode() != value:
            raise ValueError()
    except ValueError:
        raise Refused('enter a valid WireGuard key') from None
    return value


def addresses(value, routes=False):
    if not isinstance(value, str) or not 1 <= len(value) <= 1024:
        raise Refused('enter comma-separated VPN addresses or networks')
    parts = value.split(',')
    if not 1 <= len(parts) <= 16 or any('/' not in item or '%' in item for item in parts):
        raise Refused('enter up to sixteen addresses or networks with prefix lengths')
    try:
        parsed = [(ipaddress.ip_network(item.strip(), strict=True) if routes else
                   ipaddress.ip_interface(item.strip())) for item in parts]
        if len(set(parsed)) != len(parsed) or any(
            (item.network_address.is_multicast if routes else
             item.ip.is_multicast or item.ip.is_unspecified or item.ip.is_loopback) for item in parsed):
            raise ValueError()
    except ValueError:
        raise Refused('enter valid VPN addresses or canonical networks with prefix lengths') from None
    return ', '.join(map(str, parsed))


def path(value):
    if (not isinstance(value, str) or not value.startswith('/') or len(value) > 1024 or
        any(not char.isprintable() for char in value)):
        raise Refused('choose a local VPN certificate or private-key file')
    return openvpn_quote(value)


def profile(protocol, values, check=lambda: None):
    """Validate the whole form before generating keys or invoking a parser."""
    common = {'name', 'host', 'port'}
    expected = (common | {'address', 'peer', 'allowed_ips', 'private_key', 'preshared_key'}
                if protocol == 'wireguard' else common | {'transport', 'ca', 'certificate', 'private_key_file'})
    if protocol not in ('wireguard', 'openvpn') or not isinstance(values, dict) or set(values) != expected:
        raise Refused('the private VPN form has incomplete or unknown fields')
    name = values['name']
    if not isinstance(name, str) or not name.strip() or len(name) > 80 or any(not c.isprintable() for c in name):
        raise Refused('enter a VPN profile name of up to eighty characters')
    server, number = host(values['host']), port(values['port'])
    if protocol == 'wireguard':
        address = addresses(values['address'])
        routes = addresses(values['allowed_ips'], routes=True)
        peer = public_key(values['peer'])
        preshared = '' if values['preshared_key'] == '' else key(values['preshared_key'])
        # Generation follows all public and optional-secret validation. Values
        # reach wg only through its fixed genkey operation; none are arguments.
        private = key(values['private_key'], generate=True, check=check)
        endpoint = ('[' + server + ']' if ':' in server else server) + ':' + str(number)
        text = ('[Interface]\nPrivateKey=' + private + '\nAddress=' + address + '\n'
                '[Peer]\nPublicKey=' + peer + '\nAllowedIPs=' + routes + '\nEndpoint=' + endpoint + '\n')
        if preshared:
            text += 'PresharedKey=' + preshared + '\n'
    else:
        if values['transport'] not in ('tcp', 'udp'):
            raise Refused('choose TCP or UDP for OpenVPN')
        ca, certificate, private = [path(values[field]) for field in ('ca', 'certificate', 'private_key_file')]
        text = ('client\ndev tun\nremote-cert-tls server\nproto ' + values['transport'] + '\nremote ' +
                openvpn_quote(server) + ' ' + str(number) + '\nca ' + ca + '\ncert ' + certificate + '\nkey ' + private + '\n')
    return text.encode('utf-8')
