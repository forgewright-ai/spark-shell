#!/usr/bin/env python3
"""Consume one native consent record from an inherited socket, never MCP.

Possession of the endpoint is the trust boundary. This protects against a
model that can only send MCP messages, not arbitrary code running as the
desktop user. OS permissions and native authentication remain mandatory.
No credential, request, digest or refusal detail is printed or persisted.
"""
import json
import fcntl
import os
from pathlib import Path
import select
import signal
import socket
import stat
import subprocess
import sys
import time

LIMIT = 65536


def refused(status, message):
    return {"isError": True, "structuredContent": {"status": status, "receipt": message},
            "content": [{"type": "text", "text": message}]}


def human_call(section, request, model=True):
    """A terminal host grants exactly the operation the person confirmed."""
    if (not section.isascii() or not section.isalpha() or not isinstance(request, dict)
            or set(request) != {"name", "arguments"} or not isinstance(request["name"], str)
            or not request["name"].startswith(section + "_") or not isinstance(request["arguments"], dict)):
        raise ValueError("invalid native request")
    # This host never accepts credential fields. Those belong to native secure
    # entry, not a planner, a terminal proposal or its confirmation text.
    if any(any(word in key.lower() for word in ("password", "secret", "token", "private", "credential"))
           for key in request["arguments"]):
        raise ValueError("use native secure input")
    try:
        with open("/dev/tty", "r") as answer, open("/dev/tty", "w") as prompt:
            prompt.write("Authorize " + json.dumps(request, ensure_ascii=True) + "? Type yes: ")
            prompt.flush()
            if answer.readline(16).rstrip("\n") != "yes":
                return refused("cancelled", "cancelled")
    except (KeyboardInterrupt, InterruptedError):
        return refused("cancelled", "cancelled before authorization")
    except OSError:
        return refused("failed", "authorization requires an interactive terminal")
    return _native_call(section, request) if model else _native_call(section, request, model=False)


def _native_call(section, request, model=True):
    # Kept separate from confirmation for a fixture to exercise only the wire.
    host, child = socket.socketpair()
    fd = fcntl.fcntl(child.fileno(), fcntl.F_DUPFD_CLOEXEC, 10)
    child.close()
    reader, writer = os.pipe()
    lifetime = fcntl.fcntl(reader, fcntl.F_DUPFD_CLOEXEC, 10)
    os.close(reader)
    broker = None
    process = None
    dispatched = False
    try:
        environment = {**os.environ, "SPARK_SHELL_AUTH_FD": str(fd), "SPARK_SHELL_MODEL_CALL": "1" if model else "0"}
        environment.pop('SPARK_SHELL_AUTH_AGENT_FD', None)
        descriptors = [fd, lifetime]
        try:
            if sys.platform == 'linux' and os.geteuid() != 0:
                terminal = os.open('/dev/tty', os.O_RDWR | os.O_NOCTTY | os.O_CLOEXEC)
                os.close(terminal)
                from native_agent import Broker
                broker = Broker()
                environment['SPARK_SHELL_AUTH_AGENT_FD'] = str(broker.descriptor)
                descriptors.append(broker.descriptor)
        except OSError:
            pass  # A graphical session may already have its native OS agent.
        process = subprocess.Popen([sys.executable, "-B", "-I", str(Path(__file__).resolve()), '--provider', section, str(lifetime)],
            env=environment, pass_fds=descriptors,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True)
        if broker:
            broker.start(process.pid)
        host.sendall((json.dumps({"id": 1, **request}) + "\n").encode())
        messages = [dict(jsonrpc="2.0", id=0, method="initialize", params=dict(
            protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="native-terminal", version="1"))),
            dict(jsonrpc="2.0", method="notifications/initialized"),
            dict(jsonrpc="2.0", id=1, method="tools/call", params=request)]
        dispatched = True
        output, _ = process.communicate("".join(json.dumps(m) + "\n" for m in messages).encode(), timeout=65)
        for line in output.splitlines():
            reply = json.loads(line)
            if reply.get("id") == 1:
                if "result" in reply:
                    return reply["result"]
                if "error" in reply:
                    return refused("failed", str(reply["error"].get("message", "the provider refused the request"))[:1024])
                raise ValueError("the provider refused the approved request")
        raise ValueError("the provider returned no operation result")
    except (OSError, ValueError, TypeError, KeyboardInterrupt, subprocess.TimeoutExpired):
        return refused("unconfirmed" if dispatched else "failed", "native authorization or the operation result was unavailable")
    finally:
        host.close()
        os.close(fd)
        os.close(lifetime)
        os.close(writer)
        if process and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        if broker:
            broker.close()


def provider(section, lifetime):
    """One temporary process owns the approved call's isolated process group.

    Only the requesting host holds the pipe writer. Its death is observable
    even after normal request EOF, without PID reuse or inherited signal-mask
    ambiguity. No consent endpoint reaches domain children through this guard.
    """
    if not stat.S_ISFIFO(os.fstat(lifetime).st_mode) or os.getpgrp() != os.getpid():
        return 1
    stopped = False
    def stop(*_):
        nonlocal stopped
        stopped = True
    owned = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
    for number in owned:
        signal.signal(number, stop)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, owned)
    if stopped or select.select([lifetime], [], [], 0)[0]:
        return 1
    fd = int(os.environ['SPARK_SHELL_AUTH_FD'])
    os.dup2(fd, 9)
    os.close(fd)
    environment = {**os.environ, 'SPARK_SHELL_AUTH_FD': '9'}
    descriptors = [9]
    if 'SPARK_SHELL_AUTH_AGENT_FD' in environment:
        endpoint = int(environment['SPARK_SHELL_AUTH_AGENT_FD'])
        os.dup2(endpoint, 8)
        os.close(endpoint)
        environment['SPARK_SHELL_AUTH_AGENT_FD'] = '8'
        descriptors.append(8)
    reader, monitor = os.pipe()
    backstop = fcntl.fcntl(reader, fcntl.F_DUPFD_CLOEXEC, 10)
    os.close(reader)
    environment['SPARK_SHELL_LIFETIME_FD'] = str(backstop)
    descriptors.append(backstop)
    child = subprocess.Popen([str(Path(__file__).resolve().parents[1] / 'spark-shell'), 'provide', section],
                             env=environment, pass_fds=descriptors)
    os.close(backstop)
    while child.poll() is None:
        if stopped or select.select([lifetime], [], [], .05)[0]:
            # We still own this group, so its numeric ID cannot be recycled.
            # TERM lets the provider run descendant cleanup; KILL bounds it.
            os.killpg(os.getpgrp(), signal.SIGTERM)
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            os.killpg(os.getpgrp(), signal.SIGKILL)
        # Only the host's private read end is watched; no grants are consumed.
    if child.returncode:
        os.killpg(os.getpgrp(), signal.SIGTERM)
        time.sleep(.1)
        os.killpg(os.getpgrp(), signal.SIGKILL)
    os.close(monitor)
    return child.returncode


def same(left, right):
    """JSON equality: booleans never stand in for numbers."""
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same(value, right[key]) for key, value in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def channel():
    value = os.environ.get("SPARK_SHELL_AUTH_FD", "")
    if value != "9":
        raise ValueError("no local authorization channel")
    fd = int(value)
    if not stat.S_ISSOCK(os.fstat(fd).st_mode):
        raise ValueError("no local authorization channel")
    peer = socket.socket(fileno=os.dup(fd))
    if peer.family != socket.AF_UNIX or peer.type != socket.SOCK_STREAM:
        peer.close()
        raise ValueError("not a local stream")
    return peer


def check(peer, expected):
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        if not select.select([peer], [], [], max(0, deadline - time.monotonic()))[0]:
            return False
        pending = peer.recv(LIMIT + 1, socket.MSG_PEEK)
        if not pending:
            return False
        end = pending.find(b"\n")
        if end < 0 and len(pending) > LIMIT:
            return False
        if end < 0:
            time.sleep(0.005)
            continue
        grant = json.loads(pending[:end])
        if not isinstance(grant, dict) or not isinstance(expected, dict):
            return False
        old, requested = grant.get("id"), expected.get("id")
        # Native request IDs increase monotonically. Withdrawn calls can leave
        # stale grants, but a future grant must stay in the socket for its call.
        stale = type(old) is int and type(requested) is int and old < requested
        if old != requested and not stale:
            return False
        remaining = end + 1
        while remaining:
            part = peer.recv(remaining)
            if not part:
                return False
            remaining -= len(part)
        if not stale:
            return same(grant, expected)
    return False


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--provider':
        return provider(sys.argv[2], int(sys.argv[3]))
    if len(sys.argv) == 3 and sys.argv[1] == "call":
        def cancelled(*_):
            raise InterruptedError()
        signal.signal(signal.SIGTERM, cancelled)
        try:
            raw = sys.stdin.buffer.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError()
            print(json.dumps(human_call(sys.argv[2], json.loads(raw))))
            return 0
        except (OSError, ValueError, TypeError, RecursionError, KeyboardInterrupt):
            print(json.dumps(refused("failed", "the native authorization request was invalid")))
            return 1
    if sys.argv[1:] == ["available"]:
        try:
            with channel():
                print("available")
        except (OSError, ValueError):
            print("python")
        return 0
    try:
        with channel() as peer:
            raw = sys.stdin.buffer.read(LIMIT + 1)
            if len(raw) > LIMIT:
                return 1
            if check(peer, json.loads(raw)):
                print("authorized")
                return 0
            return 1
    except (OSError, ValueError, TypeError, RecursionError):
        return 1


if __name__ == "__main__":
    sys.exit(main())
