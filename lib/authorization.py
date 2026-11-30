#!/usr/bin/env python3
"""Consume one native consent record from an inherited socket, never MCP.

Possession of the endpoint is the trust boundary. This protects against a
model that can only send MCP messages, not arbitrary code running as the
desktop user. OS permissions and native authentication remain mandatory.
No credential, request, digest or refusal detail is printed or persisted.
"""
import json
import os
import select
import socket
import stat
import sys
import time

LIMIT = 65536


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
