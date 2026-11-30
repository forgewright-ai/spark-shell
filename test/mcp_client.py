#!/usr/bin/env python3
"""A native host fixture. Grants are explicit; clientInfo never authorizes."""
import json
import fcntl
import os
import socket
import subprocess
import sys

PROTECTED = {"wifi_setup", "wifi_hidden", "bt_pair", "display_keep", "display_back",
             "system_fix", "system_update", "system_update_system", "system_clean_packages"}


def session(*messages):
    """A complete standard lifecycle for small, unauthenticated test clients."""
    initial = {"jsonrpc":"2.0", "id":0, "method":"initialize", "params":{
        "protocolVersion":"2025-06-18", "capabilities":{}, "clientInfo":{"name":"test", "version":"0"}}}
    ready = {"jsonrpc":"2.0", "method":"notifications/initialized"}
    return "".join((m if isinstance(m, str) else json.dumps(m)) + "\n" for m in (initial, ready, *messages))


class Consent:
    def __init__(self):
        self.host, self.child = socket.socketpair()
        fd = fcntl.fcntl(self.child.fileno(), fcntl.F_DUPFD_CLOEXEC, 10)
        self.child.close()
        self.child = socket.socket(fileno=fd)

    def spawn(self, argv, env, **kwargs):
        fd = self.child.fileno()
        # Normalize in the child, after Popen closes unrelated descriptors. fd 9
        # is the production host contract; never overwrite a test runner's fd.
        enter = ('import os,sys; f=int(os.environ["SPARK_SHELL_AUTH_FD"]); '
                 'os.dup2(f,9); os.close(f); os.environ["SPARK_SHELL_AUTH_FD"]="9"; '
                 'os.execvp(sys.argv[1],sys.argv[1:])')
        process = subprocess.Popen([sys.executable, "-c", enter, *argv], env=dict(env, SPARK_SHELL_AUTH_FD=str(fd)), pass_fds=(fd,), **kwargs)
        self.child.close()
        return process

    def approve(self, number, name, arguments):
        self.host.sendall((json.dumps({"id": number, "name": name, "arguments": arguments}) + "\n").encode())

    def close(self):
        self.host.close()
        self.child.close()


def main():
    consent = Consent()
    try:
        process = consent.spawn(sys.argv[1:], os.environ, stdin=subprocess.PIPE)
        for line in sys.stdin:
            try:
                message = json.loads(line)
                args = message.get("params", {})
                if message.get("method") == "tools/call" and (args.get("name") in PROTECTED or "password" in args.get("arguments", {})):
                    consent.approve(message["id"], args["name"], args.get("arguments", {}))
            except (ValueError, AttributeError, TypeError):
                pass  # malformed packets still exercise the real provider
            process.stdin.write(line.encode())
            process.stdin.flush()
        process.stdin.close()
        return process.wait(timeout=120)
    finally:
        consent.close()


if __name__ == "__main__":
    sys.exit(main())
