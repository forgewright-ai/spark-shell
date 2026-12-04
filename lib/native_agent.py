"""Scope native terminal agents to one approved call and its exact children.

Only process identities and private lifetime endpoints cross this channel.
The native agent inherits the caller's controlling terminal; credentials
never enter these sockets, protocol pipes or Python memory.
"""
from array import array
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import select
import socket
import threading
import time


def identity(pid):
    fields = Path('/proc', str(pid), 'stat').read_text().rpartition(') ')[2].split()
    if fields[0] in ('Z', 'X'):
        raise ValueError('the native authentication subject ended')
    return int(fields[1]), fields[19]


@contextmanager
def registration():
    """Keep the agent alive only while this native operation owns its socket."""
    local, remote = socket.socketpair()
    try:
        _, started = identity(os.getpid())
        with socket.socket(fileno=os.dup(8)) as channel:
            if channel.family != socket.AF_UNIX or channel.type != socket.SOCK_DGRAM:
                raise ValueError('invalid native authentication channel')
            channel.setblocking(False)
            channel.sendmsg([json.dumps([os.getpid(), started]).encode()],
                [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array('i', [remote.fileno()]))], socket.MSG_DONTWAIT)
        remote.close()
        local.settimeout(7)
        if local.recv(1) != b'1':
            raise ValueError('the native terminal agent was unavailable')
        yield
    finally:
        local.close()
        remote.close()


class Broker:
    def __init__(self):
        self.channel, remote = socket.socketpair(type=socket.SOCK_DGRAM)
        self.descriptor = fcntl.fcntl(remote.fileno(), fcntl.F_DUPFD_CLOEXEC, 10)
        remote.close()
        self.stopped = threading.Event()
        self.thread = None

    def start(self, supervisor):
        self.supervisor = supervisor
        self.started = identity(supervisor)[1]
        os.close(self.descriptor)
        self.descriptor = None
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def current(self, pid, started):
        if type(pid) is not int or not isinstance(started, str) or not started.isdecimal():
            return False
        try:
            parent, actual = identity(pid)
            if actual != started or identity(self.supervisor)[1] != self.started:
                return False
            for _ in range(64):
                if parent == self.supervisor:
                    return True
                if parent <= 1:
                    break
                parent = identity(parent)[0]
        except (OSError, ValueError, IndexError):
            pass
        return False

    def run(self):
        # Import here so normal providers and macOS never need this adapter.
        from network import terminal_authentication
        while not self.stopped.is_set():
            if not select.select([self.channel], [], [], .05)[0]:
                continue
            descriptors = array('i')
            endpoint = None
            try:
                data, ancillary, flags, _ = self.channel.recvmsg(512, socket.CMSG_SPACE(4 * descriptors.itemsize))
                for level, kind, value in ancillary:
                    if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                        descriptors.frombytes(value[:len(value) - len(value) % descriptors.itemsize])
                for fd in descriptors:
                    os.set_inheritable(fd, False)
                if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC) or len(descriptors) != 1:
                    continue
                pid, started = json.loads(data)
                if not self.current(pid, started):
                    continue
                fd = descriptors.pop()
                try:
                    endpoint = socket.socket(fileno=fd)
                except OSError:
                    os.close(fd)
                    raise
                if endpoint.family != socket.AF_UNIX or endpoint.type != socket.SOCK_STREAM:
                    continue
                endpoint.setblocking(False)
                with terminal_authentication((pid, started)):
                    if not self.current(pid, started) or self.stopped.is_set():
                        continue
                    if endpoint.send(b'1', socket.MSG_DONTWAIT) != 1:
                        raise OSError('native authentication acknowledgement was unavailable')
                    deadline = time.monotonic() + 55
                    while not self.stopped.is_set() and time.monotonic() < deadline and self.current(pid, started):
                        if select.select([endpoint], [], [], .05)[0]:
                            break  # EOF or unexpected bytes both end this registration.
            except (OSError, ValueError, TypeError, IndexError):
                pass  # Closing the private endpoint refuses this registration.
            finally:
                if endpoint:
                    endpoint.close()
                for fd in descriptors:
                    os.close(fd)

    def close(self):
        self.stopped.set()
        if self.thread:
            self.thread.join(timeout=8)
        self.channel.close()
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None
