"""Bounded native nftables messages with an atomic generation precondition.

libnftnl builds the native messages; libmnl appends NFNL_BATCH_GENID. Neither
library receives caller-supplied expressions or a ruleset. The domain layer
owns selection, authorization and readback. This module never elevates itself.
"""
from contextlib import contextmanager
import ctypes as C
import ctypes.util
import errno
import os
import re
import socket
import struct
import time

TABLE = 'spark_shell'
INET = 1
REQUEST, ACK, EXCL, CREATE, APPEND, REPLACE = 1, 4, 0x200, 0x400, 0x800, 0x100
BUFFER = 131072
MAX_COMMANDS = 320
RESTART = 85  # Linux ERESTART, including when the wire tests run on another OS


try:
    from spark_lang import tr
except ImportError:   # the installed root helper has no catalog and speaks English
    def tr(message):
        return message


class Refused(ValueError):
    def __init__(self, message, status='failed'):
        super().__init__(tr(message))   # said in the person's language; code reads the status, never these words
        self.status = status


def messages(data):
    """Validate complete datagrams before handing their payload to a library."""
    result, offset = [], 0
    while offset < len(data):
        if len(data) - offset < 16:
            raise Refused('the native firewall reply was truncated', 'unconfirmed')
        size, kind, flags, sequence, port = struct.unpack_from('=IHHII', data, offset)
        if size < 16 or size > len(data) - offset or flags & 0x10:  # NLM_F_DUMP_INTR
            raise Refused('the native firewall snapshot was interrupted', 'unconfirmed')
        result.append((kind, sequence, port, data[offset:offset + size]))
        offset += (size + 3) & ~3
    if offset != len(data):
        raise Refused('the native firewall reply had invalid padding', 'unconfirmed')
    return result


def generation(value):
    # Zero disables the kernel precondition; never silently accept it.
    if type(value) is not int or not 0 < value < 2**32:
        raise Refused('the native firewall generation is unavailable')
    return value


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r'(input|output|[cst]_[0-9a-f]{32}(_[io])?)', value):
        raise Refused('the managed firewall object is invalid')
    return value.encode('ascii')


class Nft:
    def __init__(self, seconds=5, cancelled=lambda: False):
        if type(seconds) not in (int, float) or not 0 < seconds <= 45 or not callable(cancelled):
            raise Refused('the native firewall operation needs a bounded lifetime')
        if not sys_linux():
            raise Refused('the native nftables backend requires Linux')
        self.deadline, self.cancelled = time.monotonic() + seconds, cancelled
        self.sequence = int.from_bytes(os.urandom(4), 'little') & 0x7fffffff
        self.functions = {}
        self.socket, self.closed = None, False
        try:
            self.nft = C.CDLL(ctypes.util.find_library('nftnl') or 'libnftnl.so.11', use_errno=True)
            self.mnl = C.CDLL(ctypes.util.find_library('mnl') or 'libmnl.so.0', use_errno=True)
            self.socket = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 12)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, BUFFER * 4)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, BUFFER * 2)
            self.socket.setsockopt(270, 10, 1)  # SOL_NETLINK, NETLINK_CAP_ACK: bounded ACKs without echoed payloads.
            self.socket.bind((0, 0))
        except OSError:
            self.close()
            raise Refused('install the native nftables libraries before using this backend') from None

    def close(self):
        self.closed = True
        if self.socket is not None:
            self.socket.close()

    def check(self):
        if self.closed:
            raise Refused('refresh native firewall state with a new connection')
        if self.cancelled():
            raise Refused('the firewall operation was cancelled', 'cancelled')
        if time.monotonic() >= self.deadline:
            raise Refused('the native firewall deadline expired', 'unconfirmed')

    def function(self, symbol, result, *arguments):
        if symbol not in self.functions:
            library = self.mnl if symbol.startswith('mnl_') else self.nft
            function = getattr(library, symbol)
            function.restype, function.argtypes = result, arguments
            self.functions[symbol] = function
        return self.functions[symbol]

    @contextmanager
    def object(self, kind):
        value = self.function('nftnl_' + kind + '_alloc', C.c_void_p)()
        if not value:
            raise Refused('native firewall memory is unavailable')
        try:
            yield value
        finally:
            self.function('nftnl_' + kind + '_free', None, C.c_void_p)(value)

    def header(self, kind, flags=0, family=INET):
        self.sequence += 1
        buffer = C.create_string_buffer(BUFFER)
        self.function('nftnl_nlmsg_build_hdr', C.c_void_p,
            C.c_void_p, C.c_uint16, C.c_uint16, C.c_uint16, C.c_uint32)(
                buffer, kind, family, REQUEST | flags, self.sequence)
        return buffer

    @staticmethod
    def bytes(buffer):
        length = struct.unpack_from('=I', buffer)[0]
        if not 16 <= length <= BUFFER:
            raise Refused('the native firewall message exceeded its bound')
        return buffer.raw[:length]

    def receive(self):
        self.check()
        self.socket.settimeout(min(.1, max(.001, self.deadline - time.monotonic())))
        try:
            data, _, flags, sender = self.socket.recvmsg(BUFFER)
        except TimeoutError:
            return []
        except OSError:
            raise Refused('the native firewall reply was lost', 'unconfirmed') from None
        if flags & socket.MSG_TRUNC or sender != (0, 0):
            raise Refused('the native firewall reply is unavailable', 'unconfirmed')
        return messages(data)

    def send(self, data):
        self.check()
        self.socket.settimeout(min(.1, max(.001, self.deadline - time.monotonic())))
        try:
            if self.socket.sendto(data, (0, 0)) != len(data):
                raise OSError()
        except OSError:
            self.close()
            raise Refused('the native firewall dispatch could not be confirmed', 'unconfirmed') from None

    @staticmethod
    def error(data):
        if len(data) < 20:
            raise Refused('the native firewall acknowledgement was truncated', 'unconfirmed')
        code = -struct.unpack_from('=i', data, 16)[0]
        if code:
            if code == RESTART:
                raise Refused('native firewall policy changed; refresh the selected target')
            if code in (errno.EPERM, errno.EACCES):
                raise Refused('native firewall permission was denied')
            if code == errno.ENOENT:
                raise Refused('the selected native firewall object expired or disappeared')
            raise Refused('the native firewall transaction was refused')

    def generation(self):
        header = self.header(16)  # NFT_MSG_GETGEN
        sequence = self.sequence
        self.send(self.bytes(header))
        while True:
            for kind, seq, _, data in self.receive():
                if seq != sequence:
                    raise Refused('the native firewall reply has a different request', 'unconfirmed')
                if kind == 2:
                    self.error(data)
                    continue
                if kind != (10 << 8 | 15) or len(data) < 28:
                    raise Refused('the native firewall generation reply is invalid', 'unconfirmed')
                with self.object('gen') as value:
                    parsed = self.function('nftnl_gen_nlmsg_parse', C.c_int, C.c_void_p, C.c_void_p)(data, value)
                    present = self.function('nftnl_gen_is_set', C.c_bool, C.c_void_p, C.c_uint16)(value, 0)
                    if parsed < 0 or not present:
                        raise Refused('the native firewall generation is unavailable')
                    return generation(self.function('nftnl_gen_get_u32', C.c_uint32, C.c_void_p, C.c_uint16)(value, 0))

    def transaction(self, expected, commands):
        expected = generation(expected)
        if not commands or len(commands) > MAX_COMMANDS or sum(map(len, commands)) > BUFFER:
            raise Refused('the managed firewall transaction exceeds its bound')
        begin = C.create_string_buffer(BUFFER)
        self.sequence += 1
        first = self.sequence
        self.function('nftnl_batch_begin', C.c_void_p, C.c_void_p, C.c_uint32)(begin, first)
        self.function('mnl_attr_put_u32', None, C.c_void_p, C.c_uint16, C.c_uint32)(begin, 1, socket.htonl(expected))
        end = C.create_string_buffer(BUFFER)
        self.sequence += 1
        self.function('nftnl_batch_end', C.c_void_p, C.c_void_p, C.c_uint32)(end, self.sequence)
        pending = {struct.unpack_from('=I', command, 8)[0] for command in commands}
        if len(pending) != len(commands):
            raise Refused('the managed firewall transaction repeats a request')
        dispatched = False
        try:
            self.send(self.bytes(begin) + b''.join(commands) + self.bytes(end))
            dispatched = True
            while pending:
                for kind, seq, _, data in self.receive():
                    if kind != 2 or seq not in pending | {first, self.sequence}:
                        raise Refused('the native firewall transaction reply is invalid', 'unconfirmed')
                    self.error(data)
                    pending.discard(seq)
        except Refused as error:
            # Rejected batches can have later ACKs queued. Never reuse this
            # socket for readback or a retry after an interrupted transaction.
            self.close()
            if dispatched and error.status == 'cancelled':
                error.status = 'unconfirmed'
            raise

    def create_table(self):
        with self.object('table') as table:
            self._string('table', table, 0, TABLE.encode())
            header = self.header(0, ACK | CREATE | EXCL)
            self.function('nftnl_table_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, table)
            return self.bytes(header)

    def delete_table(self, handle):
        if type(handle) is not int or not 0 < handle < 2**64:
            raise Refused('select an exact native firewall table')
        with self.object('table') as table:
            self.function('nftnl_table_set_u64', None, C.c_void_p, C.c_uint16, C.c_uint64)(table, 4, handle)
            header = self.header(2, ACK)
            self.function('nftnl_table_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, table)
            return self.bytes(header)

    def _string(self, kind, value, attr, text):
        if self.function('nftnl_' + kind + '_set_str', C.c_int,
                C.c_void_p, C.c_uint16, C.c_char_p)(value, attr, text) < 0:
            raise Refused('native firewall memory is unavailable')

    def _u32(self, kind, value, attr, number):
        self.function('nftnl_' + kind + '_set_u32', None,
            C.c_void_p, C.c_uint16, C.c_uint32)(value, attr, number)

    def _data(self, kind, value, attr, data):
        symbol = 'nftnl_' + kind + ('_set' if kind in ('expr', 'set_elem') else '_set_data')
        if self.function(symbol, C.c_int, C.c_void_p, C.c_uint16, C.c_void_p, C.c_uint32)(
                value, attr, data, len(data)) < 0:
            raise Refused('native firewall memory is unavailable')

    def chain(self, chain):
        encoded = name(chain)
        with self.object('chain') as value:
            self._string('chain', value, 0, encoded)
            self._string('chain', value, 2, TABLE.encode())
            if chain in ('input', 'output'):
                self._string('chain', value, 10, b'filter')
                self._u32('chain', value, 3, 1 if chain == 'input' else 3)
                self._u32('chain', value, 4, 0)  # native filter priority
                self._u32('chain', value, 5, 1)  # accept; policies terminate in child chains
            header = self.header(3, ACK | CREATE | EXCL)
            self.function('nftnl_chain_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
            return self.bytes(header)

    def selector(self, selector):
        encoded = name(selector)
        with self.object('set') as value:
            self._string('set', value, 0, TABLE.encode())
            self._string('set', value, 1, encoded)
            self._u32('set', value, 2, 0x10)  # NFT_SET_TIMEOUT
            self._u32('set', value, 3, 4)  # native integer datatype
            self._u32('set', value, 4, 4)
            self._u32('set', value, 8, 1)  # transaction-local set ID
            header = self.header(9, ACK | CREATE | EXCL)
            self.function('nftnl_set_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
            return self.bytes(header)

    def delete_chain(self, handle):
        if type(handle) is not int or not 0 < handle < 2**64:
            raise Refused('select an exact managed firewall chain')
        with self.object('chain') as value:
            self._string('chain', value, 2, TABLE.encode())
            self.function('nftnl_chain_set_u64', None, C.c_void_p, C.c_uint16, C.c_uint64)(value, 9, handle)
            header = self.header(5, ACK)
            self.function('nftnl_chain_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
            return self.bytes(header)

    def delete_selector(self, handle):
        if type(handle) is not int or not 0 < handle < 2**64:
            raise Refused('select an exact managed firewall trial selector')
        with self.object('set') as value:
            self._string('set', value, 0, TABLE.encode())
            self.function('nftnl_set_set_u64', None, C.c_void_p, C.c_uint16, C.c_uint64)(value, 15, handle)
            header = self.header(11, ACK)
            self.function('nftnl_set_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
            return self.bytes(header)

    def selector_element(self, selector, milliseconds=None):
        encoded = name(selector)
        if milliseconds is not None and (type(milliseconds) is not int or not 100 <= milliseconds <= 60000):
            raise Refused('the firewall trial needs a bounded native timeout')
        with self.object('set') as value:
            self._string('set', value, 0, TABLE.encode())
            self._string('set', value, 1, encoded)
            element = self.function('nftnl_set_elem_alloc', C.c_void_p)()
            if not element:
                raise Refused('native firewall memory is unavailable')
            # The set owns its element from here, including failure cleanup.
            self.function('nftnl_set_elem_add', None, C.c_void_p, C.c_void_p)(value, element)
            self._data('set_elem', element, 1, struct.pack('=I', 1))
            if milliseconds is not None:
                self.function('nftnl_set_elem_set_u64', None, C.c_void_p, C.c_uint16, C.c_uint64)(element, 5, milliseconds)
            header = self.header(12 if milliseconds is not None else 14,
                                 ACK | CREATE | EXCL if milliseconds is not None else ACK)
            self.function('nftnl_set_elems_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
            return self.bytes(header)

    def _expression(self, rule, kind, integers=(), strings=(), blobs=()):
        value = self.function('nftnl_expr_alloc', C.c_void_p, C.c_char_p)(kind.encode())
        if not value:
            raise Refused('native firewall memory is unavailable')
        self.function('nftnl_rule_add_expr', None, C.c_void_p, C.c_void_p)(rule, value)
        for attr, number in integers:
            self._u32('expr', value, attr, number)
        for attr, text in strings:
            self._string('expr', value, attr, text)
        for attr, data in blobs:
            self._data('expr', value, attr, data)

    @contextmanager
    def _rule(self, chain, handle):
        encoded = name(chain)
        if handle is not None and (type(handle) is not int or not 0 < handle < 2**64):
            raise Refused('select an exact native firewall rule')
        with self.object('rule') as value:
            self._string('rule', value, 1, TABLE.encode())
            self._string('rule', value, 2, encoded)
            if handle is not None:
                self.function('nftnl_rule_set_u64', None, C.c_void_p, C.c_uint16, C.c_uint64)(value, 3, handle)
            yield value

    def _rule_message(self, value, handle=None, delete=False):
        flags = ACK if delete else ACK | REPLACE if handle is not None else ACK | CREATE | APPEND
        header = self.header(8 if delete else 6, flags)
        self.function('nftnl_rule_nlmsg_build_payload', None, C.c_void_p, C.c_void_p)(header, value)
        return self.bytes(header)

    def dispatch(self, chain, target, selector=None, handle=None):
        target = name(target)
        if selector is not None:
            selector = name(selector)
        with self._rule(chain, handle) as rule:
            if selector is not None:
                self._expression(rule, 'immediate', ((1, 1),), blobs=((2, struct.pack('=I', 1)),))
                self._expression(rule, 'lookup', ((1, 1),), strings=((3, selector),))
            self._expression(rule, 'immediate', ((1, 0), (3, 0xfffffffc)), strings=((4, target),))  # NFT_GOTO
            return self._rule_message(rule, handle)

    def delete_rule(self, chain, handle):
        with self._rule(chain, handle) as rule:
            return self._rule_message(rule, handle, delete=True)

    def filter(self, chain, verdict, protocol='any', port=None, interface=None, direction='input'):
        if verdict not in ('accept', 'drop') or protocol not in ('any', 'tcp', 'udp', 'icmp', 'icmpv6'):
            raise Refused('choose a supported firewall protocol and verdict')
        if port is not None and (protocol not in ('tcp', 'udp') or type(port) is not int or not 1 <= port <= 65535):
            raise Refused('a firewall port needs TCP or UDP and a valid port number')
        if direction not in ('input', 'output'):
            raise Refused('choose inbound or outbound firewall traffic')
        if interface is not None and (not isinstance(interface, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,15}', interface)):
            raise Refused('choose an exact native firewall interface')
        with self._rule(chain, None) as rule:
            if protocol in ('icmp', 'icmpv6'):
                self._expression(rule, 'meta', ((1, 15), (2, 1)))  # NFT_META_NFPROTO
                self._expression(rule, 'cmp', ((1, 1), (2, 0)),
                    blobs=((3, bytes([2 if protocol == 'icmp' else 10])),))
            if protocol != 'any':
                self._expression(rule, 'meta', ((1, 16), (2, 1)))  # NFT_META_L4PROTO
                self._expression(rule, 'cmp', ((1, 1), (2, 0)),
                    blobs=((3, bytes([{'tcp': 6, 'udp': 17, 'icmp': 1, 'icmpv6': 58}[protocol]])),))
            if port is not None:
                self._expression(rule, 'payload', ((1, 1), (2, 2), (3, 2), (4, 2)))  # transport destination port
                self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, struct.pack('!H', port)),))
            if interface is not None:
                self._expression(rule, 'meta', ((1, 6 if direction == 'input' else 7), (2, 1)))
                self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, interface.encode() + b'\0'),))
            self._expression(rule, 'immediate', ((1, 0), (3, int(verdict == 'accept'))))
            return self._rule_message(rule)

    def established(self, chain):
        with self._rule(chain, None) as rule:
            self._expression(rule, 'ct', ((1, 1), (2, 0)))  # NFT_CT_STATE
            self._expression(rule, 'bitwise', ((1, 1), (2, 1), (3, 4)),
                blobs=((4, struct.pack('=I', 6)), (5, struct.pack('=I', 0))))
            self._expression(rule, 'cmp', ((1, 1), (2, 1)), blobs=((3, struct.pack('=I', 0)),))
            self._expression(rule, 'immediate', ((1, 0), (3, 1)))
            return self._rule_message(rule)

    def dhcp_client(self, chain, family, direction):
        if family not in (4, 6) or type(family) is not int or direction not in ('input', 'output'):
            raise Refused('choose a native DHCP client traffic direction')
        ports = (67, 68) if family == 4 else (547, 546)
        if direction == 'output':
            ports = ports[::-1]
        with self._rule(chain, None) as rule:
            self._expression(rule, 'meta', ((1, 15), (2, 1)))  # NFT_META_NFPROTO
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, bytes([2 if family == 4 else 10])),))
            self._expression(rule, 'meta', ((1, 16), (2, 1)))
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, bytes([17])),))
            self._expression(rule, 'payload', ((1, 1), (2, 2), (3, 0), (4, 4)))
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, struct.pack('!HH', *ports)),))
            self._expression(rule, 'immediate', ((1, 0), (3, 1)))
            return self._rule_message(rule)

    def mdns(self, chain, family, direction):
        """Network discovery's rule: UDP port 5353 sent to the local mDNS group, 224.0.0.251 or ff02::fb, alone."""
        if family not in (4, 6) or type(family) is not int or direction not in ('input', 'output'):
            raise Refused('choose a native network discovery traffic direction')
        group = bytes([224, 0, 0, 251]) if family == 4 else bytes.fromhex('ff0200000000000000000000000000fb')
        with self._rule(chain, None) as rule:
            self._expression(rule, 'meta', ((1, 15), (2, 1)))  # NFT_META_NFPROTO
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, bytes([2 if family == 4 else 10])),))
            self._expression(rule, 'meta', ((1, 16), (2, 1)))  # NFT_META_L4PROTO
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, bytes([17])),))
            # network header destination address: IPv4 at 16, four bytes; IPv6 at 24, sixteen
            self._expression(rule, 'payload', ((1, 1), (2, 1), (3, 16 if family == 4 else 24), (4, len(group))))
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, group),))
            self._expression(rule, 'payload', ((1, 1), (2, 2), (3, 2), (4, 2)))  # transport destination port
            self._expression(rule, 'cmp', ((1, 1), (2, 0)), blobs=((3, struct.pack('!H', 5353)),))
            self._expression(rule, 'immediate', ((1, 0), (3, 1)))
            return self._rule_message(rule)


def sys_linux():
    import sys
    return sys.platform.startswith('linux')
