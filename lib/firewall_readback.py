"""Read complete managed rule expressions without nft's JSON simplification.

Only the fixed inet table is queried. This does not execute expressions or
accept a caller ruleset. Unknown native attributes remain part of the
observation, so a later native extension cannot silently disappear from it.
"""
import ctypes as C
import re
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


def multipart(native, request, sequence, reply, before):
    """Read one complete native dump; no interrupted socket is reusable."""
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
                if kind != (10 << 8 | reply) or len(data) < 20 or data[16:18] != bytes([INET, 0]):
                    raise Refused('the native firewall dump contains a different object', 'unconfirmed')
                found.append(data[20:])
        if native.generation() != before:
            raise Refused('native firewall policy changed during rule discovery; refresh its state')
        return found
    except BaseException:
        # An interrupted multipart response must not be reused as readback.
        native.close()
        raise


def rules(native):
    """A bounded, complete, generation-checked dump of the managed rules."""
    before = native.generation()
    with native.object('rule') as rule:
        native._string('rule', rule, 1, TABLE.encode())
        header = native.header(7, 0x300)  # NFT_MSG_GETRULE, NLM_F_DUMP
        sequence = native.sequence
        native.function('nftnl_rule_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, rule)
        request = native.bytes(header)
    found = []
    payloads = multipart(native, request, sequence, 6, before)
    try:
        for data in payloads:
            values = unique(data)
            if (not {1, 2, 3, 4} <= values.keys() or values[1][1] != TABLE.encode() + b'\0'
                    or len(values[3][1]) != 8 or not values[2][1].endswith(b'\0')):
                raise Refused('the native firewall rule identity is invalid', 'unconfirmed')
            try:
                chain = values[2][1][:-1].decode('ascii')
            except UnicodeError:
                raise Refused('the managed firewall chain is unsupported', 'unconfirmed') from None
            handle = struct.unpack('!Q', values[3][1])[0]
            if not handle or not chain or len(chain) > 256 or '\0' in chain:
                raise Refused('the native firewall rule identity is invalid', 'unconfirmed')
            found.append({'chain': chain, 'handle': handle, 'expressions': expressions(values[4][1]),
                          'attributes': tree(data)})
        return found
    except BaseException:
        native.close()
        raise


def elements(native, selector):
    """Read the exact configured timeout; JSON rounds it to whole seconds."""
    if not isinstance(selector, str) or not re.fullmatch('s_[0-9a-f]{32}', selector):
        raise Refused('choose an exact managed firewall trial selector')
    before = native.generation()
    with native.object('set') as value:
        native._string('set', value, 0, TABLE.encode())
        native._string('set', value, 1, selector.encode())
        header = native.header(13, 0x300)  # NFT_MSG_GETSETELEM, NLM_F_DUMP
        sequence = native.sequence
        native.function('nftnl_set_elems_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
        request = native.bytes(header)
    found = []
    payloads = multipart(native, request, sequence, 12, before)
    try:
        for data in payloads:
            values = unique(data)
            if (set(values) != {1, 2, 3} or values[1][1] != TABLE.encode() + b'\0'
                    or values[2][1] != selector.encode() + b'\0'):
                raise Refused('the native firewall trial selector changed', 'unconfirmed')
            for kind, element in attributes(values[3][1]):
                if kind & 0x3fff != 1:
                    raise Refused('the native firewall trial element is invalid', 'unconfirmed')
                parts = unique(element)
                if (set(parts) - {1, 4, 5, 8} or not {1, 4, 5} <= parts.keys()
                        or len(parts[4][1]) != 8 or len(parts[5][1]) != 8
                        or data_value(parts[1][1]) != [[1, struct.pack('=I', 1).hex()]]):
                    raise Refused('the native firewall trial element is unsupported', 'unconfirmed')
                timeout, remaining = struct.unpack('!Q', parts[4][1])[0], struct.unpack('!Q', parts[5][1])[0]
                if not 0 < timeout <= 60000 or remaining > timeout:
                    raise Refused('the native firewall trial lifetime changed', 'unconfirmed')
                found.append({'timeout_ms': timeout, 'remaining_ms': remaining})
                if len(found) > 1:
                    raise Refused('the native firewall trial element is ambiguous', 'unconfirmed')
        return found
    except BaseException:
        native.close()
        raise
