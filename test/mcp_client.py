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

PROTECTED = {"wired_address", "wired_auto", "wired_method", "wired_dns", "wired_restore", "wifi_address", "wifi_auto", "wifi_method", "wifi_dns", "wifi_restore",
             "wifi_power", "wifi_connect", "wifi_disconnect", "wifi_forget", "bluetooth_disconnect", "bluetooth_forget", "bluetooth_power",
             "firewall_enable", "firewall_disable", "firewall_defaults", "firewall_read", "firewall_rule", "firewall_remove_rule",
             "printers_add", "printers_remove", "printers_test",
             "storage_mount", "storage_unmount", "storage_open", "storage_eject", "storage_unlock", "storage_lock", "storage_connect", "storage_disconnect", "storage_forget", "storage_login", "storage_restore", "wifi_setup", "printers_setup", "printers_discovery_on", "printers_discovery_off", "printers_look", "wifi_hidden", "bluetooth_pair", "display_keep", "display_back",
             "system_fix", "system_update", "system_update_system", "system_clean_packages",
             "passwords_unlock", "passwords_lock", "passwords_add", "passwords_copy", "passwords_rename",
             "passwords_change", "passwords_remove", "accounts_ai", "accounts_own_password", "accounts_add",
             "accounts_role", "accounts_disable", "accounts_enable", "accounts_remove", "accounts_password",
             "accounts_group_add", "accounts_group_remove", "accounts_member_add", "accounts_member_remove", "accounts_downloads",
             "clipboard_copy", "clipboard_remove", "clipboard_clear", "clipboard_restore", "home_clipboard",
             "files_job", "files_job_stop",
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


class Provider:
    """`spark-shell provide SECTION` as home runs it, one request at a time: with Provider(argv, env) as p,
    p.ask(method, params) answers that request, p.call(tool, **arguments) a tool's result, p.rows(section) the page
    read afresh."""
    def __init__(self, argv, env):
        self.consent = Consent()
        self.p = self.consent.spawn(argv, env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = 0
        self.ask('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'spark-dialog', 'version': '0'}})
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.flush()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.stdin.close()
        self.p.wait(timeout=30)
        self.p.stdout.close()
        self.consent.close()

    def ask(self, method, params=None):
        self.n += 1
        if method == 'tools/call' and params.get('name') in PROTECTED:
            self.consent.approve(self.n, params['name'], params.get('arguments', {}))
        self.p.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params or {}}) + '\n')
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise AssertionError('the provider ended')
            if json.loads(line).get('id') == self.n:
                return json.loads(line)

    def call(self, tool, /, **arguments):
        got = self.ask('tools/call', {'name': tool, 'arguments': arguments})
        return got.get('result', got)

    def rows(self, section):
        got = self.ask('resources/read', {'uri': 'spark-shell://%s/rows' % section})
        return json.loads(got['result']['contents'][0]['text'])['rows']


def home_call(step, i):
    """The call home makes for value I of a step, by component/dialog/src/model.rs's Step::call_at: the value's own
    tool, else the step's set with its key, the value sent as a number only when the step says number."""
    value = step['values'][i]
    if value.get('tool'):
        return value['tool']['name'], dict(value['tool'].get('arguments') or {})
    sent, arguments = value['sent'], dict(step['set'].get('arguments') or {})
    if step.get('number'):
        try:
            n = float(sent)
            sent = int(n) if n == int(n) and abs(n) < 1e15 else n
        except ValueError:
            pass
    arguments[step['key']] = sent
    return step['set']['name'], arguments


def walk_controls(test, provider, section, page=None, typed=None):
    """Every pick, amount, gauge and switch of PAGE (SECTION's rows when None, else the rows of the page the
    callable PAGE returns, read afresh each time) set as home sets it, from rows the provider emits now: a value
    beside the one in use through home_call, a switch flipped. TYPED maps the id of a typed row (a tool that asks one
    field) to the words typed in it, sent as text under that field as home sends them and read back as the row's
    first column. Each is read back from a fresh read of the page, on the row of the same id; a muted row's control
    must be refused and leave the row as it was. A control none of these reach fails the case. Returns the ids set."""
    read = page or (lambda: provider.rows(section))
    typed = typed or {}
    first = [r for r in read() if r.get('step') or r.get('switch') or r['id'] in typed]
    done, seen = [], [r['id'] for r in first if r.get('muted')] + [r['id'] for r in first if not r.get('muted')]   # the muted first, while the page is as it came
    test.assertTrue(seen, '%s: no control on the page' % section)
    for rid in seen:
        row = next((r for r in read() if r['id'] == rid), None)
        test.assertIsNotNone(row, '%s: %s left the page' % (section, rid))
        step, switch = row.get('step'), row.get('switch')
        if rid in typed:
            tool = row.get('tool') or {}
            test.assertEqual(len(tool.get('ask') or []), 1, '%s: %s asks no one field: %s' % (section, rid, row))
            name, arguments, want = tool['name'], dict(tool.get('arguments') or {}), typed[rid]
            arguments[tool['ask'][0]] = want
            look = lambda r: (r.get('columns') or [None])[0]
        elif switch:
            name, arguments, want = (switch['turn_off'] if switch['on'] else switch['turn_on'])['name'], \
                dict((switch['turn_off'] if switch['on'] else switch['turn_on']).get('arguments') or {}), not switch['on']
            look = lambda r: r['switch']['on']
        elif step and len(step.get('values') or []) == 1 and not step.get('set') and not step['values'][0].get('tool'):
            continue   # a pick of one, the only device there is: nothing to choose, and nothing it could send
        elif step and step.get('values') and (step.get('set') or any(v.get('tool') for v in step['values'])):
            at = step.get('at') or 0
            i = at + 1 if at + 1 < len(step['values']) else at - 1
            test.assertGreaterEqual(i, 0, '%s: %s has one value' % (section, rid))
            name, arguments = home_call(step, i)
            want, look = step['values'][i]['sent'], lambda r: r['step']['values'][r['step'].get('at') or 0]['sent']
        else:
            test.fail('%s: %s is a control the walk cannot set: %s' % (section, rid, row))
        said = provider.call(name, **arguments)
        refused = bool(said.get('isError') or 'error' in said)   # a tool's own refusal, or the call's arguments refused
        now = read()
        after = next((r for r in now if r['id'] == rid), None)
        test.assertIsNotNone(after, '%s: %s left the page after %s %s; it said %s, the page has %s' % (
            section, rid, name, arguments, said, [(r['id'], r.get('text'), r.get('columns')) for r in now][:6]))
        if row.get('muted'):
            test.assertTrue(refused, '%s: %s is muted, yet %s %s was taken: %s' % (section, rid, name, arguments, said))
            test.assertEqual(look(after), look(row), '%s: %s is muted, yet it changed' % (section, rid))
            continue
        test.assertFalse(refused, '%s: %s %s %s refused: %s' % (section, rid, name, arguments, said))
        test.assertEqual(look(after), want, '%s: %s after %s %s, read afresh: %s' % (section, rid, name, arguments, after))
        done.append(rid)
    return done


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
