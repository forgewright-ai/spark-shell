#!/usr/bin/env python3
"""A native host fixture. Grants are explicit; clientInfo never authorizes."""
import json
import fcntl
import os
import queue
import socket
import subprocess
import sys
import threading

PROTECTED = {"lan_address", "lan_auto", "lan_dns", "lan_restore", "wifi_address", "wifi_auto", "wifi_dns", "wifi_restore",
             "wifi_connect", "wifi_disconnect", "wifi_forget", "bt_disconnect", "bt_remove", "bt_power",
             "printers_add", "printers_remove", "printers_test",
             "storage_mount", "storage_unmount", "storage_open", "storage_eject", "storage_unlock", "storage_lock", "storage_connect", "storage_disconnect", "storage_forget", "storage_login", "storage_restore", "wifi_setup", "wifi_hidden", "bt_pair", "display_keep", "display_back",
             "system_fix", "system_update", "system_update_system", "system_clean_packages",
             "passwords_unlock", "passwords_lock", "passwords_add", "passwords_copy", "passwords_rename",
             "passwords_change", "passwords_remove", "accounts_ai", "accounts_own_password", "accounts_add",
             "accounts_role", "accounts_disable", "accounts_enable", "accounts_remove", "accounts_password",
             "accounts_group_add", "accounts_group_remove", "accounts_member_add", "accounts_member_remove",
             "clipboard_copy", "clipboard_remove", "clipboard_clear", "clipboard_restore", "home_clipboard",
             "files_job", "files_job_stop", "theme_firefox", "theme_thunderbird",
             "theme_device", "theme_online", "theme_keep", "theme_let_go", "theme_job", "theme_job_stop"}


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
    argv = sys.argv[1:]
    questions = argv[:1] == ['--questions']
    if questions:
        argv = argv[1:]
    consent = Consent()
    process = None
    reader = None
    asked = queue.Queue()
    try:
        process = consent.spawn(argv, os.environ, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE if questions else None)
        if questions:
            def receive():
                for line in process.stdout:
                    sys.stdout.buffer.write(line); sys.stdout.buffer.flush()
                    packet = json.loads(line)
                    if packet.get('method') == 'elicitation/create':
                        asked.put(packet['id'])
            reader = threading.Thread(target=receive, daemon=True)
            reader.start()
        for line in sys.stdin:
            try:
                message = json.loads(line)
                args = message.get("params", {})
                if questions and 'result' in message and str(message.get('id', '')).startswith('ask-'):
                    assert asked.get(timeout=10) == message['id'], 'the answer must follow its question'
                if message.get("method") == "tools/call" and (args.get("name") in PROTECTED or "password" in args.get("arguments", {})):
                    consent.approve(message["id"], args["name"], args.get("arguments", {}))
            except (ValueError, AttributeError, TypeError):
                pass  # malformed packets still exercise the real provider
            process.stdin.write(line.encode())
            process.stdin.flush()
        process.stdin.close()
        status = process.wait(timeout=120)
        if reader:
            reader.join(timeout=2)
            assert not reader.is_alive(), 'the provider kept its output open'
        return status
    finally:
        if process:
            if process.poll() is None:
                process.terminate(); process.wait(timeout=15)
            process.stdin.close()
            if process.stdout:
                process.stdout.close()
        consent.close()


if __name__ == "__main__":
    sys.exit(main())
