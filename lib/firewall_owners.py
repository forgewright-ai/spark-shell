"""Passive native-owner evidence, independent of managed-policy authority.

Service presence, saved configuration and named kernel objects are different
observations. None authenticates ownership of a rule or proves connectivity.
Never start a manager, run ufw/iptables, or turn this data into a write target.
"""
import os
from pathlib import Path
import re
import stat

from firewall import native_read
from firewall_nft import Refused


def text(path, limit=65536, check=lambda: None):
    """Bounded regular data, with replacement/edit detection; no special files."""
    descriptor = None
    try:
        check()
        descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            return None
        data = bytearray()
        while len(data) <= limit:
            check()
            part = os.read(descriptor, min(8192, limit + 1 - len(data)))
            if not part:
                break
            data.extend(part)
        def identity(info):
            return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        check()
        if (len(data) > limit or before.st_size > 0 and len(data) != before.st_size
                or identity(before) != identity(os.fstat(descriptor))
                or identity(before) != identity(os.stat(path, follow_symlinks=False))):
            return None
        return data.decode('utf-8')
    except (OSError, UnicodeError):
        return None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def setting(path, key, values, check=lambda: None):
    data = text(path, check=check)
    if data is None:
        return 'unknown'
    found = []
    for line in data.splitlines():
        line = line.strip()
        if not line or line.startswith(('#', ';')):
            continue
        name, separator, value = line.partition('=')
        if name.strip() == key:
            found.append(value.strip() if separator else '')
    return found[0] if len(found) == 1 and found[0] in values else 'unknown'


def legacy(path, check=lambda: None):
    data = text(path, 4096, check)
    if data is None or any(not re.fullmatch('[a-zA-Z0-9_]{1,32}', line) for line in data.splitlines()):
        return 'unknown'
    return 'observed' if 'filter' in data.splitlines() else 'not-observed'


def service(native):
    try:
        data = native_read(native, ['firewalld-owner']).decode('ascii')
        # NameHasOwner queries the existing bus daemon; it cannot activate firewalld.
        values = re.findall(r'^\s*boolean (true|false)\s*$', data, flags=re.M)
        if len(values) == 1:
            return 'present' if values[0] == 'true' else 'absent'
    except (Refused, OSError, UnicodeError):
        native.check()  # Optional metadata never swallows cancellation or the operation deadline.
    return 'unknown'


def evidence(native, snapshot, root=Path('/')):
    native.check()
    def chains(family, prefix):
        wanted = {prefix + direction for direction in ('input', 'output', 'forward')}
        found = {row.get('name') for row in snapshot['other_chains']
                 if row.get('family') == family and row.get('table') == 'filter'} & wanted
        return 'complete' if found == wanted else 'partial' if found else 'not-observed'
    result = {
        'firewalld': {
            'service': service(native),
            'configured_backend': setting(root / 'etc/firewalld/firewalld.conf', 'FirewallBackend', ('nftables', 'iptables'), native.check),
            'nft_table': 'observed' if any(row.get('family') in ('inet', 'ip', 'ip6')
                and row.get('name') == 'firewalld' for row in snapshot['other_tables']) else 'not-observed'},
        'ufw': {
            'configured_enabled': setting(root / 'etc/ufw/ufw.conf', 'ENABLED', ('yes', 'no'), native.check),
            'ipv4_chains': chains('ip', 'ufw-user-'), 'ipv6_chains': chains('ip6', 'ufw6-user-')},
        'legacy': {'ipv4_filter_table': legacy(root / 'proc/net/ip_tables_names', native.check),
                   'ipv6_filter_table': legacy(root / 'proc/net/ip6_tables_names', native.check)}}
    native.check()
    return result


def valid(value):
    choices = {
        'firewalld': {'service': ('present', 'absent', 'unknown'),
                     'configured_backend': ('nftables', 'iptables', 'unknown'),
                     'nft_table': ('observed', 'not-observed')},
        'ufw': {'configured_enabled': ('yes', 'no', 'unknown'),
                'ipv4_chains': ('complete', 'partial', 'not-observed'),
                'ipv6_chains': ('complete', 'partial', 'not-observed')},
        'legacy': {'ipv4_filter_table': ('observed', 'not-observed', 'unknown'),
                   'ipv6_filter_table': ('observed', 'not-observed', 'unknown')}}
    return (isinstance(value, dict) and value.keys() == choices.keys()
            and all(isinstance(value[owner], dict) and value[owner].keys() == fields.keys()
                    and all(value[owner][key] in allowed for key, allowed in fields.items())
                    for owner, fields in choices.items()))
