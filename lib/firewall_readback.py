"""Read complete managed rule expressions without nft's JSON simplification.

Only the fixed inet table is queried. This does not execute expressions or
accept a caller ruleset. Unknown native attributes remain part of the
observation, so a later native extension cannot silently disappear from it.
"""
import ctypes as C
import struct

from firewall_nft import INET, TABLE, Refused

LIMIT = 4 * 1024 * 1024


def attributes(data):
    result, offset = [], 0
    while offset < len(data):
        if len(data) - offset < 4:
            raise Refused('the native firewall attribute was truncated', 'unconfirmed')
        size, kind = struct.unpack_from('=HH', data, offset)
        if size < 4 or size > len(data) - offset:
            raise Refused('the native firewall attribute has an invalid size', 'unconfirmed')
        result.append((kind, data[offset + 4:offset + size]))
        offset += (size + 3) & ~3
    if offset != len(data):
        raise Refused('the native firewall attribute padding is invalid', 'unconfirmed')
    return result


def tree(data, depth=0):
    if depth > 16:
        raise Refused('the native firewall expression is too deeply nested', 'unconfirmed')
    return [[kind, tree(value, depth + 1) if kind & 0x8000 else value.hex()]
            for kind, value in attributes(data)]


def unique(data):
    result = {}
    for kind, value in attributes(data):
        number = kind & 0x3fff
        if number in result:
            raise Refused('the native firewall reply repeats an attribute', 'unconfirmed')
        result[number] = (kind, value)
    return result


def fields(data, nested=None, defaults=None):
    """The kernel may omit NLA_F_NESTED; nesting follows the native schema."""
    values = unique(data)
    for number, value in (defaults or {}).items():
        values.setdefault(number, (number, value))
    return [[number, (nested or {})[number](value) if number in (nested or {}) else value.hex()]
            for number, (_, value) in sorted(values.items())]


def data_value(value):
    return fields(value, {2: fields})  # NFTA_DATA_VERDICT contains verdict attributes.


def expressions(data):
    """Canonical native expression attributes, retaining unknown fields.

    Attribute order and nesting flags do not alter a native attribute map.
    Expression order does. Only documented zero defaults are expanded.
    """
    result = []
    for kind, value in attributes(data):
        if kind & 0x3fff != 1:
            raise Refused('the native firewall expression list is invalid', 'unconfirmed')
        found = unique(value)
        if 1 not in found or 2 not in found:
            raise Refused('the native firewall expression is incomplete', 'unconfirmed')
        name = found[1][1]
        nested = {b'cmp\0': {3: data_value}, b'immediate\0': {2: data_value},
                  b'bitwise\0': {4: data_value, 5: data_value, 7: data_value}}.get(name, {})
        defaults = {6: b'\0' * 4} if name == b'bitwise\0' else {5: b'\0' * 4} if name == b'lookup\0' else {}
        result.append(fields(value, {2: lambda payload: fields(payload, nested, defaults)}))
    return result


def rules(native):
    """A bounded, complete, generation-checked dump of the managed rules."""
    before = native.generation()
    with native.object('rule') as rule:
        native._string('rule', rule, 1, TABLE.encode())
        header = native.header(7, 0x300)  # NFT_MSG_GETRULE, NLM_F_DUMP
        sequence = native.sequence
        native.function('nftnl_rule_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, rule)
        request = native.bytes(header)
    found, size = [], 0
    try:
        native.send(request)
        complete = False
        while not complete:
            for kind, seq, _, data in native.receive():
                size += len(data)
                if size > LIMIT or len(found) > 4096:
                    raise Refused('native firewall rule discovery exceeded its bound', 'unconfirmed')
                if seq != sequence or complete:
                    raise Refused('the native firewall dump has a different request', 'unconfirmed')
                if kind == 2:
                    native.error(data)
                    continue
                if kind == 3:  # NLMSG_DONE may carry a native error.
                    if len(data) != 20:
                        raise Refused('the native firewall dump completion is invalid', 'unconfirmed')
                    native.error(data)
                    complete = True
                    continue
                if kind != (10 << 8 | 6) or len(data) < 20 or data[16:18] != bytes([INET, 0]):
                    raise Refused('the native firewall dump contains a different object', 'unconfirmed')
                fields = unique(data[20:])
                if (not {1, 2, 3, 4} <= fields.keys() or fields[1][1] != TABLE.encode() + b'\0'
                        or len(fields[3][1]) != 8 or not fields[2][1].endswith(b'\0')):
                    raise Refused('the native firewall rule identity is invalid', 'unconfirmed')
                try:
                    chain = fields[2][1][:-1].decode('ascii')
                except UnicodeError:
                    raise Refused('the managed firewall chain is unsupported', 'unconfirmed') from None
                handle = struct.unpack('!Q', fields[3][1])[0]
                if not handle or not chain or len(chain) > 256 or '\0' in chain:
                    raise Refused('the native firewall rule identity is invalid', 'unconfirmed')
                found.append({'chain': chain, 'handle': handle, 'expressions': expressions(fields[4][1]),
                              'attributes': tree(data[20:])})
        if native.generation() != before:
            raise Refused('native firewall policy changed during rule discovery; refresh its state')
        return found
    except BaseException:
        # An interrupted multipart response must not be reused as readback.
        native.close()
        raise
