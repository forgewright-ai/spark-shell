#!/usr/bin/env python3
"""Native provider contracts in isolated homes; no desktop or personal data."""
import atexit
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import importlib.util
from itertools import product
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import socket
import queue
import threading
import time
import unittest
import uuid
from unittest.mock import patch
from types import SimpleNamespace


REPO = Path(__file__).resolve().parents[1]

# never the desktop's own notifications: an archive test's job once showed "notes.txt.gz is ready" on the owner's Mac
# (2026-12-15), as osascript needs no session. Stand-ins for it and notify-send lead PATH for every test, which copy
# os.environ; a class that reads what a job said puts its own nearer (ArchiveJobs)
_SUITE_NOTIFIER = tempfile.mkdtemp(prefix="provider-acceptance-notifier-")
for _name in ("notify-send", "osascript"):
    _stand_in = Path(_SUITE_NOTIFIER) / _name
    _stand_in.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/said.log"\n' % _SUITE_NOTIFIER)
    _stand_in.chmod(0o755)
# nor this machine's polkit: the firewall's read asks pkcheck first, and here it says no
(Path(_SUITE_NOTIFIER) / "pkcheck").write_text("#!/bin/sh\nexit 1\n")
(Path(_SUITE_NOTIFIER) / "pkcheck").chmod(0o755)
os.environ["PATH"] = _SUITE_NOTIFIER + os.pathsep + os.environ.get("PATH", "")
atexit.register(shutil.rmtree, _SUITE_NOTIFIER, True)
PROGRAM = REPO / "spark-shell"
sys.path.insert(0, str(REPO / "test"))   # explicit fixture imports also work under python -I


PAUSE = 'provide_wait "$1" "$_every"'   # the watcher's pause before its next look, as src/mcp.sh writes it


def paused(watch, step):
    """The watcher's loop with STEP in place of its pause, for a test that paces each look itself."""
    assert watch.count(PAUSE) == 1, "the watcher's pause is not written as these tests replace it"
    return watch.replace(PAUSE, step)


def rpc(number, method, **params):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


def call(number, tool_name, **arguments):
    return rpc(number, "tools/call", name=tool_name, arguments=arguments)


def shutdown_state(process):
    """Only this fixture's session, before forced cleanup destroys the evidence."""
    result = {'provider': process.pid, 'exit': process.poll(), 'processes': []}
    if sys.platform != 'linux':
        return result
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
            if int(fields[2]) != process.pid:
                continue
            owned = {'pid': int(entry.name), 'parent': int(fields[1]), 'state': fields[0],
                     'wait': (entry / 'wchan').read_text().strip(), 'fds': {}}
            for descriptor in (entry / 'fd').iterdir():
                try:
                    owned['fds'][descriptor.name] = os.readlink(descriptor)[:200]
                except OSError:
                    pass
            owned['signals'] = [line for line in (entry / 'status').read_text().splitlines()
                                if line.startswith(('SigBlk:', 'SigIgn:', 'SigCgt:', 'SigPnd:', 'ShdPnd:'))]
            result['processes'].append(owned)
        except (OSError, ValueError, IndexError):
            continue
    return result


def home_state(home):
    """Every process whose HOME is this fixture's, with its command, what it waits in and what it holds open: a
    session that does not end is held by one of them, whatever group or session it went to."""
    found = []
    if sys.platform != 'linux':
        return found
    want = b'HOME=' + str(home).encode()
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if want not in (entry / 'environ').read_bytes().split(b'\0'):
                continue
            fields = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
            fds = {}
            for descriptor in (entry / 'fd').iterdir():
                try:
                    fds[descriptor.name] = os.readlink(descriptor)[-60:]
                except OSError:
                    pass
            found.append({'pid': int(entry.name), 'parent': int(fields[1]), 'state': fields[0], 'wait': (entry / 'wchan').read_text().strip(),
                          'command': (entry / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')[:120], 'fds': fds})
        except (OSError, ValueError, IndexError):
            continue
    return found


def session_within(argv, env, sent, seconds, home, what):
    """A session's output, or a failure that says what held it. At SECONDS the processes of HOME are listed before
    anything is ended; then the session's whole group is ended, and its pipes are waited on for five seconds and no
    more: a child that went to a session of its own (a job started apart) may still hold one, and a wait with no
    end there would take the record with it (red's finding on this record's first form)."""
    client = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        return client.communicate(sent, timeout=seconds)[0]
    except subprocess.TimeoutExpired:
        held = json.dumps(home_state(home))
        try:
            os.killpg(client.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            client.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        for pipe in (client.stdin, client.stdout, client.stderr):
            try:
                pipe.close()
            except OSError:
                pass
        raise AssertionError("a session did not end in %d seconds: %s; the processes of this home: %s" % (seconds, what, held)) from None


def title(name, key):
    """The name home says a bundled theme by (v0.172): its own family's title, its palette's own name, else its
    name's words with capitals. NAME as the curation lists it, KEY its folder."""
    family = REPO / "gallery/core" / key / "family.json"
    if family.exists() and json.loads(family.read_text()).get("id") == key:
        return json.loads(family.read_text())["title"]
    stock = REPO / "gallery/theme" / (name + ".env")
    if stock.exists():
        return stock.read_text().splitlines()[0][2:].split(" -- ")[0]
    return " ".join(word[:1].upper() + word[1:] for word in name.split("-"))


class Providers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="provider-acceptance-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        (self.home / "root/etc").mkdir(parents=True)
        self.env = os.environ.copy()
        self.env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / "config"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_DATA_HOME=str(self.home / "data"), XDG_CACHE_HOME=str(self.home / "cache"),
                        XDG_RUNTIME_DIR=str(self.home / "run"), SPARK_SHELL_NO_APPLY="1",
                        SPARK_SHELL_PTS_DIR=str(self.home / "ptys"), SPARK_SHELL_ROOT=str(self.home / "root"), TZ="UTC0")
        for key in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "SPARK_SHELL_AUTH_FD", "SPARK_BASE_URL", "SPARK_FORGE_TOKEN"):
            self.env.pop(key, None)
        # no way to root: on a machine whose sudo asks nothing, a theme step once wrote this home into its /etc/rc.local
        no_root = self.home / "no-root"
        no_root.mkdir()
        for name in ("sudo", "doas", "brew", "pkexec"):
            (no_root / name).write_text("#!/bin/sh\nexit 1\n")
            (no_root / name).chmod(0o755)
        self.env["PATH"] = str(no_root) + os.pathsep + self.env["PATH"]

    def provider(self, section, *requests, program=PROGRAM):
        packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"elicitation":{}}, clientInfo={"name":"test","version":"0"}),
                   {"jsonrpc":"2.0","method":"notifications/initialized"}] + list(requests)
        if any('result' in packet and str(packet.get('id', '')).startswith('ask-') for packet in packets):
            # A client answers only after receiving the server's question.
            process = subprocess.Popen(['sh', str(program), 'provide', section], env=self.env,
                text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            messages = queue.Queue()
            replies = {}
            reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
            reader.start()
            try:
                for packet in packets:
                    if 'result' in packet:
                        while packet['id'] not in replies:
                            reply = messages.get(timeout=10)
                            if 'id' in reply:
                                replies[reply['id']] = reply
                        self.assertEqual(replies[packet['id']]['method'], 'elicitation/create')
                    process.stdin.write(json.dumps(packet)+'\n'); process.stdin.flush()
                process.stdin.close()
                process.wait(timeout=20); reader.join(timeout=2)
                while not messages.empty():
                    reply = messages.get_nowait()
                    if 'id' in reply:
                        replies[reply['id']] = reply
                self.assertEqual(process.returncode, 0)
                return replies
            finally:
                if process.poll() is None:
                    process.terminate(); process.wait(timeout=15)
                process.stdin.close(); process.stdout.close()
        result = subprocess.run(["sh", str(program), "provide", section], env=self.env,
                                input="".join(json.dumps(p) + "\n" for p in packets),
                                text=True, capture_output=True, timeout=45)
        self.assertEqual(result.returncode, 0, "provider process failed")
        replies = {p["id"]: p for p in map(json.loads, result.stdout.splitlines()) if "id" in p}
        self.assertTrue(all(p["id"] in replies for p in requests if "method" in p), "provider missed a reply")
        return replies

    def curated(self, curation):
        """The program in a tree of links to the repository, its curation the test's own."""
        tree = self.home / "tree"
        core = tree / "gallery" / "core"
        core.mkdir(parents=True)
        for entry in REPO.iterdir():
            if entry.name == "spark-shell":
                shutil.copy2(entry, tree / entry.name)   # the program resolves a link to itself
            elif entry.name not in ("gallery", ".git"):
                (tree / entry.name).symlink_to(entry)
        for entry in (REPO / "gallery").iterdir():
            if entry.name != "core":
                (tree / "gallery" / entry.name).symlink_to(entry)
        for entry in (REPO / "gallery" / "core").iterdir():
            if entry.name != "curation.json":
                (core / entry.name).symlink_to(entry)
        (core / "curation.json").write_text(json.dumps(curation))
        return tree / "spark-shell"

    def rows(self, section):
        reply = self.provider(section, rpc(1, "resources/read", uri=f"spark-shell://{section}/rows"))
        return json.loads(reply[1]["result"]["contents"][0]["text"])["rows"]

    def test_vpn_mcp_contract_excludes_credentials_and_requires_human_authorization(self):
        self.env['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=' + str(self.home/'no-native-bus')
        profile = 'vpn:' + 'a'*32 + ':' + 'b'*64
        replies = self.provider('vpn', rpc(1, 'tools/list'),
            rpc(2, 'resources/read', uri='spark-shell://vpn/rows'),
            call(3, 'vpn_connect', profile=profile), call(4, 'vpn_disconnect', profile=profile),
            call(5, 'vpn_remove', profile=profile), call(6, 'vpn_dns', profile=profile, family='ipv4', servers='auto'),
            call(7, 'vpn_restore', receipt='vpn-connection:' + 'c'*32),
            rpc(8, 'resources/read', uri='spark-shell://vpn/rows/prepared/vpn-prepared:' + 'a'*32 + ':' + 'b'*32),
            rpc(9, 'resources/templates/list'), call(10, 'vpn_connect_saved', profile=profile))
        tools = {tool['name']: tool for tool in replies[1]['result']['tools']}
        self.assertEqual(set(tools), {'vpn_connect', 'vpn_disconnect', 'vpn_remove', 'vpn_restore',
                                     'vpn_wireguard_endpoint', 'vpn_openvpn_endpoint', 'vpn_dns',
                                     'vpn_address', 'vpn_route', 'vpn_routing', 'vpn_wireguard_routes'})
        for tool in tools.values():
            self.assertTrue(tool['_meta']['spark-shell/approval'])
            self.assertFalse(tool['inputSchema']['additionalProperties'])
            self.assertFalse({'password', 'private-key', 'preshared-key', 'token'} & set(tool['inputSchema']['properties']))
        self.assertEqual(tools['vpn_openvpn_endpoint']['inputSchema']['properties']['port']['type'], 'integer')
        rows = json.loads(replies[2]['result']['contents'][0]['text'])['rows']
        self.assertTrue(all(row.get('tool') is None for row in rows))
        for number in range(3, 8):
            self.assertIn('human authorization', replies[number]['error']['message'])
        self.assertIn('human-only', replies[8]['error']['message'])
        self.assertFalse(any('prepared' in entry['uriTemplate'] for entry in replies[9]['result']['resourceTemplates']))
        self.assertIn('human authorization', replies[10]['error']['message'])

    def test_firewall_mcp_contract_requires_exact_human_authorization(self):
        target = 'firewall:' + 'a' * 64
        requests = [rpc(1, 'tools/list'), rpc(2, 'resources/read', uri='spark-shell://firewall/rows')]
        requests.extend(call(index, name, target=target) for index, name in enumerate(
            ('firewall_enable', 'firewall_disable', 'firewall_confirm', 'firewall_cancel', 'firewall_undo', 'firewall_adopt'), 3))
        replies = self.provider('firewall', *requests)
        tools = {tool['name']: tool for tool in replies[1]['result']['tools']}
        self.assertEqual(set(tools), {'firewall_enable', 'firewall_disable', 'firewall_defaults',
                                     'firewall_rule', 'firewall_remove_rule', 'firewall_cancel', 'firewall_undo'})
        for tool in tools.values():
            self.assertTrue(tool['_meta']['spark-shell/approval'])
            self.assertFalse(tool['inputSchema']['additionalProperties'])
            self.assertEqual(tool['inputSchema']['properties']['target']['pattern'], '^firewall:[0-9a-f]{64}$')
            self.assertFalse({'command', 'path', 'password', 'private_key'} & set(tool['inputSchema']['properties']))
        self.assertEqual(tools['firewall_rule']['inputSchema']['properties']['port']['type'], 'integer')
        rows = json.loads(replies[2]['result']['contents'][0]['text'])['rows']
        # a test has no way to the firewall, and its page offers no step. Root is the exception, on a machine where
        # `on desktop` put the helper: the page read is then that machine's own (it failed there, as root)
        if os.geteuid() or not Path('/usr/libexec/spark-shell/firewall/firewall_root.py').exists():
            self.assertTrue(all(row.get('tool') is None and not row.get('more') for row in rows))
        for index in range(3, 8):
            self.assertIn('human authorization', replies[index]['error']['message'])

        self.assertIn('human authorization', replies[8]['error']['message'])

    def test_device_worker_closes_its_prompt_without_a_process_tree(self):
        # A provider deadline can only signal the worker when the kernel
        # exposes no /proc/PID/task/TID/children. Its terminal must end too.
        terminal = self.home / "no-root/foot"
        terminal.write_text("""#!/bin/sh
trap 'touch "$HOME/closed"; exit 1' TERM
touch "$HOME/prompt"
while :; do sleep 1; done
""")
        terminal.chmod(0o755)
        worker = subprocess.Popen(["sh", "-c", '. "$REPO/src/terminal.sh"; term_device_sudo colors.nord example'],
                                  env=dict(self.env, REPO=str(REPO)), start_new_session=True)
        try:
            end = time.monotonic() + 10
            while not (self.home / "prompt").exists() and worker.poll() is None and time.monotonic() < end:
                time.sleep(.02)
            self.assertTrue((self.home / "prompt").exists())
            worker.terminate()
            self.assertNotEqual(worker.wait(timeout=5), 0)
            end = time.monotonic() + 5
            while not (self.home / "closed").exists() and time.monotonic() < end:
                time.sleep(.02)
            self.assertTrue((self.home / "closed").exists())
        finally:
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            worker.wait()

    def test_device_choices_stage_without_mutating_the_desktop(self):
        import hashlib
        config = self.home / "config/spark-shell/config"
        config.parent.mkdir(parents=True)
        original = "THEME=solarized-light\nDISPLAY_SAVER=art\n"
        config.write_text(original)
        state = self.home / "root/etc/spark-shell/login/appearance"
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"test","version":"0"})
        packets = [init, {"jsonrpc":"2.0","method":"notifications/initialized"}]
        for i, name in enumerate(("device","device/colors","device/theme","colors/from"),1):
            packets.append(rpc(i, "resources/read", uri="spark-shell://theme/rows/"+name))
        packets.append(rpc(5, "tools/call", name="theme_device",
                           arguments={"name":"colors.nord","expected":hashlib.sha256(b"").hexdigest()}))
        result = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "theme"], env=self.env,
                                input="".join(json.dumps(p)+"\n" for p in packets), text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        replies = {msg["id"]:msg for msg in map(json.loads,result.stdout.splitlines()) if "id" in msg}
        def rows(i):
            self.assertIn("result", replies[i], replies[i])
            return json.loads(replies[i]["result"]["contents"][0]["text"])["rows"]
        # one flat list (group five): none, the theme's own, then the approved palettes; the lists it opened are gone
        self.assertEqual([r["text"] for r in rows(1)][:2], ["none","theme's own"])
        self.assertEqual(rows(1)[0]["sign"],"check")
        own = rows(1)[1]   # the theme worn: one step, no second list
        self.assertNotIn("children", own)
        self.assertEqual(own["sign"], "blank")
        self.assertEqual(own["columns"], ["solarized-light"])
        self.assertEqual(own["page"], "spark-shell://theme/device/own.solarized-light")
        self.assertEqual(own["tool"], {"name":"theme_device","arguments":{"name":"own.solarized-light","expected":hashlib.sha256(b"").hexdigest()}})
        choices = rows(1)[2:]
        self.assertEqual(len(choices),16)
        self.assertTrue(all(r["tool"]["name"]=="theme_device" and r["group"]=="colors" for r in choices))
        self.assertIn("colors.nord", [r["tool"]["arguments"]["name"] for r in choices])
        self.assertIn("error", replies[2])
        self.assertIn("error", replies[3])
        self.assertTrue(all(r["tool"]["name"]=="theme_colors" for r in rows(4)))
        self.assertIn("result", replies[5], replies[5])
        self.assertTrue(replies[5]["result"]["isError"])
        self.assertIn("on login", str(replies[5]))
        self.assertFalse(state.exists())
        self.assertEqual(config.read_text(),original)

    def device_rows(self, *calls):
        packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"test","version":"0"}),
                   {"jsonrpc":"2.0","method":"notifications/initialized"}, rpc(1, "resources/read", uri="spark-shell://theme/rows/device"), *calls]
        result = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "theme"], env=self.env,
                                input="".join(json.dumps(p)+"\n" for p in packets), text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        replies = {m["id"]: m for m in map(json.loads, result.stdout.splitlines()) if "id" in m}
        return json.loads(replies[1]["result"]["contents"][0]["text"])["rows"], replies

    def test_device_theme_own_is_the_worn_theme_in_one_step(self):
        import hashlib
        config = self.home / "config/spark-shell/config"
        mine = self.home / "config/spark-shell/themes/mine"
        mine.mkdir(parents=True)
        (mine / "palette.env").write_text((REPO / "gallery/theme/nord.env").read_text())
        (mine / "look.env").write_text("FORMAT=2\nPICTURE=mine.png\n")
        shutil.copy(REPO / "gallery/wallpaper/orbit.png", mine / "mine.png")
        empty = hashlib.sha256(b"").hexdigest()
        # a shipped theme, a core one, a cinematic work (a JPEG: its colors), a work with a PNG, a person's own theme
        for worn, stored in (("solarized-light", "own.solarized-light"), ("core-dracula", "own.core-dracula"),
                             ("atlas-awakening", "own.atlas-awakening"), ("nightswim", "own.nightswim"), ("mine", "own.mine")):
            config.write_text(f"THEME={worn}\n")
            own = self.device_rows()[0][1]
            self.assertEqual(own["text"], "theme's own")
            self.assertNotIn("children", own, worn)   # no list behind it
            self.assertNotEqual(own["sign"], "opens", worn)   # no >
            self.assertEqual(own["columns"], [stored.split(".")[1]])
            self.assertEqual(own["page"], "spark-shell://theme/device/" + stored)
            self.assertEqual(own["tool"], {"name":"theme_device","arguments":{"name":stored,"expected":empty}})
        config.write_text("THEME=none\n")   # no theme worn: the row says why it cannot act, as a muted row does
        own = self.device_rows()[0][1]
        self.assertEqual((own.get("muted"), own["columns"], own.get("tool")), (True, ["wear a theme first"], None))
        rows, replies = self.device_rows(rpc(2, "resources/read", uri="spark-shell://theme/rows/device/theme"))
        self.assertIn("error", replies[2])   # the list that row opened is gone
        # a machine set to a reviewed work by v0.235 (theme.KEY): its row stays checked, and picking it sets own.NAME
        machine = self.home / "root/etc/spark-shell/login"
        machine.mkdir(parents=True)
        shutil.copy(REPO / "template/login/apply.py", machine / "apply.py")
        picture = (REPO / "gallery/wallpaper/fjord.png").read_bytes()
        sha = hashlib.sha256(picture).hexdigest()
        (machine / f"{sha}.png").write_bytes(picture)
        colors = "2e3440 d8dee9 88c0d0 4c566a bf616a a3be8c ebcb8b 3d434f 4c525e 4f626f aeb5c2"
        (machine / "appearance").write_text(f"theme.nord {colors} {sha}\n")
        config.write_text("THEME=dracula\n")   # worn later: the machine keeps nord until the row is picked again
        own = self.device_rows()[0][1]
        self.assertEqual((own["sign"], own["columns"], own["tool"]["arguments"]["name"]), ("check", ["nord"], "own.dracula"))

    def test_device_refuses_a_person_who_is_not_an_administrator(self):
        import hashlib
        (self.home / "config/spark-shell").mkdir(parents=True)
        (self.home / "config/spark-shell/config").write_text("THEME=nord\n")
        greetd = self.home / "root/etc/greetd/config.toml"
        greetd.parent.mkdir(parents=True)
        greetd.write_text("# rendered by spark-shell from templates/login/config.toml\n")
        machine = self.home / "root/etc/spark-shell/login"
        machine.mkdir(parents=True)
        shutil.copy(REPO / "template/login/apply.py", machine / "apply.py")
        stub = self.home / "no-root/id"
        stub.write_text(f"#!/bin/sh\ncase $1 in -u) echo 1000 ;; -nG|-Gn) echo people ;; *) exec {shutil.which('id')} \"$@\" ;; esac\n")
        stub.chmod(0o755)
        before = sorted(p.name for p in machine.iterdir())
        _, replies = self.device_rows(rpc(2, "tools/call", name="theme_device",
                                          arguments={"name":"own.nord","expected":hashlib.sha256(b"").hexdigest()}))
        self.assertTrue(replies[2]["result"]["isError"])
        self.assertIn("only an administrator can change the login screen", str(replies[2]))
        self.assertEqual(sorted(p.name for p in machine.iterdir()), before)   # nothing written

    def test_desktop_apply_has_a_receipt_and_never_changes_the_device(self):
        config = self.home / "config/spark-shell/config"
        config.parent.mkdir(parents=True)
        config.write_text("THEME=nord\nDESKTOP=none\n")
        machine = self.home / "root/etc/spark-shell/login/appearance"
        machine.parent.mkdir(parents=True)
        machine.write_text("previous machine selection\n")
        page = "spark-shell://theme/rows/gallery/tokyonight-night"
        packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"test","version":"0"}),
                   {"jsonrpc":"2.0","method":"notifications/initialized"},
                   rpc(1, "resources/read", uri=page),
                   rpc(2, "tools/call", name="theme_palette", arguments={"name":"tokyonight-night"}),
                   rpc(3, "resources/read", uri=page)]
        proc = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "theme"],
                              input="".join(json.dumps(m)+"\n" for m in packets), text=True, capture_output=True, env=self.env, timeout=90)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        replies = {m["id"]:m["result"] for m in map(json.loads, proc.stdout.splitlines()) if "id" in m}
        def action(i):
            return json.loads(replies[i]["contents"][0]["text"])["rows"][0]
        self.assertFalse(action(1)["quiet"])   # the in-place setter would suppress the receipt
        self.assertEqual(replies[2]["structuredContent"]["receipt"], "desktop updated. system unchanged")
        # worn now, the page has no apply (group five): its first row is the terminal palette, its kind says in use
        self.assertEqual(action(3)["id"], "theme:terminal-palette")
        self.assertTrue(action(3)["line"].endswith("in use"))
        self.assertIn("THEME=tokyonight-night", config.read_text().splitlines())
        self.assertEqual(machine.read_text(), "previous machine selection\n")

    def test_device_action_never_available_to_an_agent(self):
        replies = self.provider("theme", rpc(1, "tools/list"),
                                rpc(2, "tools/call", name="theme_device", arguments={"name":"none", "expected":"x"}),
                                rpc(3, "resources/read", uri="spark-shell://theme/rows/device"))
        self.assertNotIn("theme_device", [tool["name"] for tool in replies[1]["result"]["tools"]])
        self.assertEqual(replies[2]["error"]["code"], -32602)
        self.assertEqual(replies[3]["error"]["code"], -32002)
        self.assertFalse((self.home / "root/etc/spark-shell/login/appearance").exists())

    def test_bundled_theme_gallery_opens_curated_rooms_and_applies_only_on_request(self):
        cfgdir = self.home / "config/spark-shell"
        cfgdir.mkdir(parents=True)
        config = cfgdir / "config"
        before = "THEME=nord\nDESKTOP=sway\nWALLPAPER=fjord\n"
        config.write_text(before)
        base = "spark-shell://theme/rows/gallery"
        curation = json.loads((REPO / "gallery/core/curation.json").read_text())
        sections = curation["sections"]
        dispositions = curation.get("dispositions", {})
        on_view = lambda name: dispositions.get(name, {}).get("status", "exhibited") == "exhibited"
        names = [line.split("\t") for line in (REPO / "gallery/core/themes.tsv").read_text().splitlines()]
        ids = {parts[0]: parts[-1] for parts in names}
        works = [name for section in sections for name in section["works"]]
        shows = [name for e in curation.get("exhibitions", []) if e["status"] == "open" for name in e["works"]]
        self.assertEqual(len(works), 34)
        self.assertEqual(set(works) | set(shows), set(ids), "every work hangs in a section or an open exhibition")
        self.assertEqual(len(works), len(set(works)))
        requests = [rpc(1, "resources/read", uri=base)]
        requests += [rpc(i, "resources/read", uri=base + "/collection/permanent/" + section["id"])
                     for i, section in enumerate(sections, 2)]
        requests += [rpc(i, "resources/read", uri=base + "/" + key)
                     for i, key in enumerate(ids.values(), 2 + len(sections))]
        replies = self.provider("theme", *requests)
        rendered = [json.loads(replies[q["id"]]["result"]["contents"][0]["text"]) for q in requests]
        gallery = rendered[0]
        rooms = rendered[1:1+len(sections)]
        cards = rendered[1+len(sections):]
        self.assertEqual((gallery["title"], gallery["state"]), ("the gallery", "34 works in 5 sections, 1 exhibition"))
        # one list of works under their collections' headings (#a6-home-redesign, line 144): the exhibitions first, a
        # work once, under the first that holds it; no row applies anything
        heads = list(dict.fromkeys(r.get("group") for r in gallery["rows"]))
        self.assertEqual(heads, ["exhibitions"] + [e["title"] for e in curation["exhibitions"] if e["status"] == "open"]
                         + [section["title"] for section in sections])
        self.assertEqual([r["text"] for r in gallery["rows"] if r.get("group") == "exhibitions"], ["online"])
        self.assertEqual(len([r for r in gallery["rows"] if r["id"].startswith("theme:entry:")]), len(ids))
        self.assertTrue(all(not r.get("tool") and not r.get("look") for r in gallery["rows"]))
        for section, room in zip(sections, rooms):
            self.assertEqual(room["title"], section["title"])
            self.assertEqual(room["state"], section["description"])
            order = [w for w in section["works"] if on_view(w)] + [w for w in section["works"] if not on_view(w)]
            self.assertEqual([r["id"] for r in room["rows"]], ["theme:entry:" + ids[name] for name in order], "on view first, then supporting")
            self.assertEqual([r["text"] for r in room["rows"]], [title(name, ids[name]) for name in order], "each said by its title")
            self.assertEqual([r["children"] for r in room["rows"]], [base + "/" + ids[name] for name in order])
            split = 0 < sum(map(on_view, section["works"])) < len(section["works"])
            self.assertTrue(all(r.get("group") == (("on view" if on_view(name) else "supporting") if split else None)
                                for name, r in zip(order, room["rows"])))
            self.assertFalse([k for r in room["rows"] for k in r if k.startswith("_")], "no key of the provider's own reaches the dialog")
            self.assertTrue(all(r.get("line") for r in room["rows"]), "each work says its medium and variant")
        self.assertEqual([[r["line"].split(" \u00b7 ")[1] for r in room["rows"]] for room in rooms[:2]], [["dark"] * 8, ["light"] * 8],
                         "the first two sections are a pair: eight dark works, eight light")
        for parts, card in zip(names, cards):
            self.assertEqual(card["title"], title(parts[0], parts[-1]))
            if parts[-1] == "nord":   # the theme worn has no apply (group five): its poster is the terminal palette's row
                self.assertEqual(card["rows"][0]["id"], "theme:terminal-palette")
                self.assertFalse([r for r in card["rows"] if r["id"].startswith("theme:apply:")])
                continue
            self.assertEqual(card["rows"][0]["tool"],
                             {"name": "theme_palette", "arguments": {"name": parts[-1]}})
        invalid = self.provider("theme", rpc(1, "resources/read", uri=base + "/collection/permanent/missing"))
        self.assertIn("error", invalid[1])
        self.assertEqual(config.read_text(), before)
        self.assertFalse((cfgdir / "themes").exists())
        result = self.provider("theme", call(1, "theme_palette", name="ring-shadow"))[1]["result"]
        self.assertFalse(result["isError"], result)
        for setting in ("THEME=ring-shadow", "WALLPAPER=orbit", "GLYPH_FAMILY=banner"):
            self.assertIn(setting, config.read_text().splitlines())
        # moving or still stays the person's: a theme never turns it on (v0.174.1)
        self.assertNotIn("WALLPAPER_MOTION=on", config.read_text().splitlines())

    def test_theme_wallpapers_are_read_only_and_settings_keep_their_controls(self):
        cfg = self.home / "config/spark-shell/config"
        cfg.parent.mkdir(parents=True)
        before = "THEME=nord\nWALLPAPER=fjord\nDESKTOP=sway\nDIALOG_ANIMATION=none\n"
        cfg.write_text(before)
        base = "spark-shell://theme/"
        paths = ("rows", "rows/settings/type", "rows/gallery", "rows/gallery/nightswim",
                 "preview/nord", "preview/nightswim", "preview/nord?full=1", "current-wallpaper")
        calls = [rpc(i, "resources/read", uri=base + path) for i, path in enumerate(paths, 1)]
        replies = self.provider("theme", *calls)
        root, section, gallery, detail, nord, photo, full, current = [
            json.loads(replies[q["id"]]["result"]["contents"][0]["text"]) for q in calls]
        groups = [r["text"] for r in root["rows"] if r["id"].startswith("theme:settings:")]
        self.assertIn("fonts and icons", groups)
        self.assertIn("your themes", groups)
        self.assertEqual(section["title"], "fonts and icons")
        self.assertEqual(next(r["step"]["set"]["name"] for r in section["rows"] if r["id"] == "theme:row:icon-set"), "theme_family")
        self.assertEqual(gallery["rows"][0]["id"], "theme:room:online", "exhibitions online first")
        gallery["rows"] = gallery["rows"][1:]
        # one list of works under their collections (#a6-home-redesign, line 144): Cinematic Worlds and five sections
        self.assertEqual(len({r["group"] for r in gallery["rows"]}), 6, "five sections and Cinematic Worlds")
        self.assertEqual(len({r["id"] for r in gallery["rows"]}), len(gallery["rows"]), "a work once")
        self.assertTrue(all(r["page"].startswith(base + "preview/") for r in gallery["rows"]))
        self.assertEqual(detail["rows"][0]["page"], base+"preview/nightswim")
        self.assertEqual(nord["facts"], ["fjord", "Nord"])
        self.assertEqual(photo["facts"], ["nightswim.png", "Nightswim (from wallpaper)"])
        if sys.platform != "darwin":
            self.assertEqual(current["facts"], ["fjord", "Nord"])
        self.assertTrue(full["full"])
        for preview in (nord, photo, full):
            self.assertEqual(Path(preview["picture"]).read_bytes()[:8], bytes.fromhex("89504e470d0a1a0a"))
        bad = self.provider("theme", rpc(1, "resources/read", uri=base+"preview/../nord"))
        self.assertIn("error", bad[1])
        self.assertEqual(cfg.read_text(), before)

    def test_thumbnail_maker_finishes_after_provider_scratch_is_removed(self):
        provider = self.home / "provider"
        provider.mkdir()
        fifo = provider / "in"
        os.mkfifo(fifo)
        script = '''set -e
. "$REPO/src/core.sh"
. "$REPO/src/console.sh"
. "$REPO/src/store.sh"
. "$REPO/src/mcp.sh"
. "$REPO/src/rows.sh"
wall_thumbs() {
    : > "$HOME/ready"
    while [ ! -e "$HOME/go" ]; do sleep .01; done
    [ ! -d "$PROVIDER" ] || exit 1
    if ( : >&5 ) 2>/dev/null; then exit 2; fi
    provide_thumb_said 1
    provide_thumb_said 7
    echo 8 > "$TMP/thumbs.made"
}
exec 5<> "$TMP/in"
provide_wall_thumbs
wait $!
'''
        cache = self.home / "thumbs"
        cache.mkdir()
        unrelated = self.home / "unrelated"
        unrelated.write_text("keep this file\\n" * 100000)
        (cache / ".revision").symlink_to(unrelated)
        revisions = []
        for run in range(2):
            if run:
                provider.mkdir(); os.mkfifo(fifo)
                (self.home / "ready").unlink(); (self.home / "go").unlink()
            process = subprocess.Popen(["sh", "-c", script], env=dict(self.env,
                REPO=str(REPO), TMP=str(provider), PROVIDER=str(provider),
                THUMB_DIR=str(cache), STATE_DIR=str(self.home / "state"), PLOCK=str(provider / "in.lock")),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                end = time.monotonic() + 5
                while not (self.home / "ready").exists():
                    self.assertIsNone(process.poll())
                    self.assertLess(time.monotonic(), end)
                    time.sleep(.01)
                fifo.unlink(); provider.rmdir()  # the original cleanup race, at its exact boundary
                (self.home / "go").touch()
                out, err = process.communicate(timeout=5)
                self.assertEqual(process.returncode, 0, out + err)
                self.assertFalse(provider.exists())
                self.assertFalse((cache / ".making").exists())
                self.assertFalse((cache / ".revision").is_symlink())
                self.assertEqual(unrelated.read_text(), "keep this file\\n" * 100000)
                revision = (cache / ".revision").read_text()
                self.assertLess(len(revision), 128)
                self.assertTrue(revision.endswith(" 8\n"), revision)
                revisions.append(revision)
            finally:
                if process.poll() is None:
                    process.kill(); process.communicate(timeout=5)
                process.stdout.close(); process.stderr.close()
        self.assertNotEqual(*revisions, "equal counts from different makers still refresh")

    def test_thumbnail_progress_survives_late_subscribe_and_delivery_races(self):
        # Exercise the real dispatcher/watcher with rendering held at exact
        # boundaries. A picture finishing during a read is newer than that view.
        for page, during_read in (("", False), ("/wallpapers", True)):
            with self.subTest(page=page), tempfile.TemporaryDirectory(dir=self.home) as folder:
                root = Path(folder)
                tree = root / "tree"
                tree.mkdir()
                for entry in REPO.iterdir():
                    if entry.name == "spark-shell": shutil.copy2(entry, tree / entry.name)
                    elif entry.name == "src": shutil.copytree(entry, tree / entry.name)
                    elif entry.name != ".git": (tree / entry.name).symlink_to(entry)
                source = tree / "src/mcp.sh"
                code = source.read_text()
                start, end = code.index("provide_watch() {"), code.index("provide_watch_check() {")
                watch = paused(code[start:end], "thumbnail_poll")
                barrier = '''thumbnail_poll() {
    _poll=$((${_poll:-0} + 1)); : > "$HOME/ready.$_poll"
    while [ ! -f "$HOME/go.$_poll" ]; do sleep .01; done
}
'''
                source.write_text(code[:start] + barrier + watch + code[end:])
                source = tree / "src/rows.sh"
                code = source.read_text().replace("provide_rows() {", "provide_rows() {\n    thumbnail_view; return\n", 1)
                code = code.replace("provide_wall_rows() {", "provide_wall_rows() {\n    thumbnail_view; return\n", 1)
                source.write_text('''thumbnail_view() {
    if [ -f "$HOME/next-revision" ]; then mv "$HOME/next-revision" "$THUMB_DIR/.revision"; fi
    printf '%s\\n' '{"title":"theme","state":"","rows":[],"short":[]}'
}
''' + code)
                cache = root / "state/spark-shell/thumbs"
                cache.mkdir(parents=True)
                marker = cache / ".revision"
                marker.write_text("maker-A 1\n")
                env = dict(self.env, HOME=str(root), XDG_STATE_HOME=str(root / "state"))
                process = subprocess.Popen([str(tree / "spark-shell"), "provide", "theme"], env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                messages = queue.Queue()
                reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
                reader.start()
                uri = "spark-shell://theme/rows"
                def request(number, method, **params):
                    process.stdin.write(json.dumps(rpc(number, method, **params)) + "\n"); process.stdin.flush()
                    reply = messages.get(timeout=10)
                    self.assertEqual(reply.get("id"), number, reply)
                    self.assertNotIn("error", reply)
                def notified():
                    reply = messages.get(timeout=1)
                    self.assertEqual(reply.get("method"), "notifications/resources/updated", reply)
                    self.assertEqual(reply["params"]["uri"], uri)
                def wait_poll(number):
                    end = time.monotonic() + 10
                    while not (root / ("ready." + str(number))).exists():
                        self.assertLess(time.monotonic(), end)
                        time.sleep(.01)
                def poll(number):
                    (root / ("go." + str(number))).touch()
                    wait_poll(number + 1)
                try:
                    request(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"test","version":"1"})
                    process.stdin.write(json.dumps({"jsonrpc":"2.0","method":"notifications/initialized"}) + "\n"); process.stdin.flush()
                    if page: request(11, "resources/read", uri=uri)
                    if during_read: (root / "next-revision").write_text("maker-A 7\n")
                    request(1, "resources/read", uri=uri + page)
                    if not during_read: marker.write_text("maker-A 7\n")
                    request(2, "resources/subscribe", uri=uri)
                    notified()  # ack first, refresh immediately even before the first watcher poll
                    request(3, "resources/subscribe", uri=uri)
                    wait_poll(1)
                    marker.write_text("maker-B 7\n")
                    poll(1); notified()  # equal counts, new maker
                    (root / "next-revision").write_text("maker-B 13\n")
                    request(4, "resources/read", uri=uri + page)
                    request(5, "ping")  # delivered baseline committed
                    poll(2); notified()  # a completion during rendering was not acknowledged by the read
                    request(6, "resources/read", uri=uri + page)
                    request(7, "ping")
                    poll(3)
                    request(8, "ping")  # no repeated notification once the latest revision was delivered
                    request(9, "resources/unsubscribe", uri=uri)
                    marker.write_text("maker-C 1\n")
                    request(10, "ping")
                    process.stdin.close()
                    self.assertEqual(process.wait(timeout=10), 0)
                finally:
                    if process.poll() is None: process.terminate(); process.wait(timeout=15)
                    reader.join(timeout=2)
                    process.stdin.close(); process.stdout.close()

    def test_terminal_palette_copies_colors_and_exports_without_applying(self):
        cfg = self.home / "config/spark-shell/config"
        cfg.parent.mkdir(parents=True)
        before = "THEME=nord\nDESKTOP=sway\n"
        cfg.write_text(before)
        tools = self.home / "bin"
        tools.mkdir()
        for name, body in (("wl-copy", 'cat > "$HOME/clipboard"'), ("pbcopy", 'cat > "$HOME/clipboard"'),
                           ("xdg-user-dir", 'printf "%s\\n" "$HOME/files"')):
            exe = tools / name
            exe.write_text("#!/bin/sh\n" + body + "\n")
            exe.chmod(0o700)
        self.env["PATH"] = str(tools) + os.pathsep + self.env["PATH"]
        theme = "amber-drizzle"
        uri = "spark-shell://theme/rows/"
        req = [rpc(1, "resources/read", uri=uri+"gallery/"+theme),
               rpc(2, "resources/read", uri=uri+"palette/"+theme),
               rpc(3, "resources/read", uri=uri+"exports/"+theme),
               call(4, "theme_copy_color", name=theme, key="ANSI_15"),
               call(5, "theme_export_palette", name=theme, format="kitty")]
        reply = self.provider("theme", *req)
        detail, colors, formats = [json.loads(reply[i]["result"]["contents"][0]["text"])["rows"] for i in (1, 2, 3)]
        self.assertEqual(detail[1]["children"], req[1]["params"]["uri"])
        self.assertEqual(detail[1]["columns"], ["custom"])   # its colors handpicked: the terminal palette says where they come from (group five)
        # no reference row: export first, its five formats in its own steps as the exports page lists them (group five)
        self.assertEqual([c["arguments"] for c in colors[0]["more"]], [r["tool"]["arguments"] for r in formats])
        self.assertEqual([c["said"] for c in colors[0]["more"]], [r["text"] for r in formats])
        self.assertEqual(len(colors[1:]), 20)
        self.assertEqual([r["swatch"] for r in colors[1:]], [r["columns"][0] for r in colors[1:]])
        self.assertEqual((self.home/"clipboard").read_text(), colors[-1]["swatch"])
        self.assertEqual([r["tool"]["arguments"]["format"] for r in formats], ["env","foot","kitty","ghostty","alacritty"])
        self.assertFalse(reply[5]["result"]["isError"])
        destination = self.home/"files/amber-drizzle.kitty.conf"
        exported = subprocess.check_output([PROGRAM, "theme", "export", theme, "kitty"], env=self.env, text=True)
        self.assertEqual(destination.read_text(), exported)
        self.assertIn("color15 " + colors[-1]["swatch"], exported)
        destination.write_text("my file")
        self.provider("theme", req[-1])
        self.assertEqual(destination.read_text(), "my file")
        self.assertEqual((destination.parent/"amber-drizzle-2.kitty.conf").read_text(), exported)
        self.assertEqual(cfg.read_text(), before)
        self.assertNotEqual(subprocess.run([PROGRAM, "theme", "export", "../nord", "env"], env=self.env, capture_output=True).returncode, 0)
        def reference(name):
            return subprocess.check_output([PROGRAM, "theme", "export", name], env=self.env, text=True).splitlines()[0]
        self.assertEqual(reference("catppuccin-mocha"), "# Palette reference: Catppuccin Mocha")
        self.assertEqual(reference("core-dracula"), "# Palette reference: Dracula")
        personal = cfg.parent/"themes/my-dracula"
        personal.mkdir(parents=True)
        (personal/"look.env").write_text("FORMAT=2\nPALETTE=dracula\n")
        palette = (REPO/"gallery/theme/dracula.env").read_text()
        (personal/"palette.env").write_text(palette)
        self.assertEqual(reference("my-dracula"), "# Palette reference: Dracula")
        (personal/"palette.env").write_text(palette.replace("#282a36", "#282a37"))
        self.assertEqual(reference("my-dracula"), "# Palette reference: my-dracula (based on Dracula)")

    def test_exhibitions_variants_and_compositions_are_looked_at_and_change_nothing(self):
        cfgdir = self.home / "config/spark-shell"
        cfgdir.mkdir(parents=True)
        config = cfgdir / "config"
        before = "THEME=nord\nDESKTOP=sway\n"
        config.write_text(before)
        base = "spark-shell://theme/rows/gallery"
        text = lambda reply: json.loads(reply["result"]["contents"][0]["text"])
        curation = json.loads((REPO / "gallery/core/curation.json").read_text())
        pending = [e["id"] for e in curation.get("exhibitions", []) if e["status"] != "open"]
        opened = [e["title"] for e in curation.get("exhibitions", []) if e["status"] == "open"]
        replies = self.provider("theme", rpc(1, "resources/read", uri=base),
                                *[rpc(i, "resources/read", uri=base + "/collection/exhibition/" + e) for i, e in enumerate(pending, 2)])
        heads = list(dict.fromkeys(r.get("group") for r in text(replies[1])["rows"]))
        self.assertEqual([h for h in heads if h == "exhibitions" or h in opened + [e["title"] for e in curation.get("exhibitions", [])]],
                         ["exhibitions"] + opened, "no exhibition before it opens")
        self.assertTrue(all("error" in replies[i] for i in range(2, 2 + len(pending))))
        # Cinematic Worlds, open: each work's portrait drawn for a portrait screen and its panels for two; Atlas Awakening has
        # loops of its own, The Sounding Gate a still and its own opening and closing, Mars Conquest and The Pilgrim's Vow both,
        # The Late Edition its opening and closing and a still first
        works = [("atlas-awakening", "Atlas Awakening", "moves with moving wallpaper on", "atlas"),
                 ("the-sounding-gate", "The Sounding Gate", "still", "own"),
                 ("mars-conquest", "Mars Conquest", "moves with moving wallpaper on", "own"),
                 ("the-pilgrims-vow", "The Pilgrim's Vow", "moves with moving wallpaper on", "own"),
                 ("the-late-edition", "The Late Edition", "still", "own")]   # its loop is the second landscape's alone
        looked = lambda i, name: [rpc(i, "resources/read", uri=base + "/" + name),
                                  rpc(i + 1, "resources/read", uri="spark-shell://theme/preview/" + name + "/portrait"),
                                  rpc(i + 2, "resources/read", uri="spark-shell://theme/preview/" + name + "/panels-2")]
        replies = self.provider("theme", rpc(1, "resources/read", uri=base + "/collection/exhibition/cinematic-worlds"),
                                *[q for i, work in enumerate(works) for q in looked(2 + 3 * i, work[0])])
        self.assertEqual([(r["id"], r["text"], r["line"]) for r in text(replies[1])["rows"]],
                         [("theme:entry:" + work[0], work[1], "cinematic illustration \u00b7 dark") for work in works], "each by its title")
        for i, (_, work_title, _moves, opens) in enumerate(works):
            detail, portrait, panels = [text(replies[2 + 3 * i + n]) for n in range(3)]
            facts = {r["id"]: (r.get("columns") or [None])[0] for r in detail["rows"]}
            # the page says what it is on its poster (apply's line), and what it includes where it sets it; its wallpaper is a
            # link by its role (none on a Mac, which has no desktop), the dialog's motion its own
            wall = None if sys.platform == "darwin" else "landscape 1"
            self.assertEqual((detail["title"], detail["rows"][0]["line"], facts.get("theme:compositions"), facts["theme:detail:motion"]),
                             (work_title, "cinematic illustration \u00b7 dark", wall, "its own" if opens == "own" else opens))
            self.assertFalse([r for r in detail["rows"] if (r.get("columns") or [""])[0] == "keep current"], "nothing a theme leaves alone is listed")
            self.assertEqual((portrait["facts"][0], panels["facts"][0]), ("its own portrait", "2 panels, left to right"))
        # an open exhibition, a supporting work and a section's lead, from a curation of the test's own
        curation["exhibitions"] = [{"id": "study", "title": "Study", "note": "A test exhibition.", "status": "open",
                                    "works": ["nord", "absent", "dracula"]}]
        curation["dispositions"] = {"dracula": {"status": "supporting", "reason": "a test"}}
        section = next(s for s in curation["sections"] if "dracula" in s["works"])
        section["lead"] = "nord"
        program = self.curated(curation)
        replies = self.provider("theme", rpc(1, "resources/read", uri=base),
                                rpc(2, "resources/read", uri=base + "/collection/exhibition/study"),
                                rpc(3, "resources/read", uri=base + "/collection/permanent/" + section["id"]), program=program)
        home, show, room = text(replies[1]), text(replies[2]), text(replies[3])
        self.assertEqual(home["state"], "34 works in 5 sections, 1 exhibition")
        # the gallery lists the works under their collections' headings, the exhibition first (line 144)
        self.assertEqual([r["text"] for r in home["rows"] if r["group"] == "Study"], ["Nord", "Dracula"])
        self.assertEqual(next(r for r in home["rows"] if r["group"] == "Study")["page"], "spark-shell://theme/preview/nord")
        self.assertNotIn("Nord", [r["text"] for r in home["rows"] if r["group"] == section["title"]], "a work once")
        self.assertEqual([(r["text"], r["group"]) for r in show["rows"]], [("Nord", "on view"), ("Dracula", "supporting")])
        self.assertEqual(room["rows"][-1]["text"], "Dracula")
        self.assertEqual(room["rows"][-1]["group"], "supporting")
        # a work's details: its family, its other variant as a link, its wallpaper per screen; nothing applied
        replies = self.provider("theme", rpc(1, "resources/read", uri=base + "/core-tokyonight-day"),
                                rpc(2, "resources/read", uri=base + "/core-tokyonight-day/art"),
                                rpc(3, "resources/read", uri="spark-shell://theme/preview/core-tokyonight-day/portrait"),
                                rpc(4, "resources/read", uri="spark-shell://theme/preview/core-tokyonight-day/panels-3"),
                                rpc(5, "resources/read", uri=base + "/../nord/art"))
        detail, art, portrait = text(replies[1]), text(replies[2]), text(replies[3])
        self.assertEqual((detail["title"], detail["rows"][0]["line"]), ("Tokyo Night, day style", "vector \u00b7 light"))
        other = next(r for r in detail["rows"] if r["id"] == "theme:variant:dark")
        self.assertEqual((other["children"], other["columns"], other.get("tool")), (base + "/tokyonight-night", ["Tokyo Night, night style"], None))
        compositions = [r for r in detail["rows"] if r["id"] == "theme:compositions"]
        if sys.platform == "darwin":   # no desktop on a Mac: no screens to compose
            self.assertEqual(compositions, [])
        else:
            self.assertEqual(compositions[0]["children"], base + "/core-tokyonight-day/art")
        # every theme is three pictures (the owner's rule): the drawing's own portrait and its second landscape
        self.assertEqual([r["id"] for r in art["rows"]], ["theme:art:landscape", "theme:art:portrait", "theme:art:panels-2"])
        self.assertEqual([(r["text"], r.get("columns")) for r in art["rows"]],
                         [("landscape screen", None), ("portrait screen", None), ("two screens", None)])   # no values or chips (group five)
        self.assertTrue(all(not r.get("tool") and not r.get("look") and r["page"].startswith("spark-shell://theme/preview/core-tokyonight-day")
                            for r in art["rows"]))
        self.assertEqual(portrait["facts"][0], "the illustration drawn for a portrait screen")
        self.assertIn("error", replies[4], "no panels for three screens are claimed for a work that has two landscapes")
        self.assertIn("error", replies[5])
        self.assertEqual(config.read_text(), before)
        self.assertFalse((cfgdir / "themes").exists())

    def test_preview_install_and_personal_theme_take_precedence(self):
        cfgdir = self.home / "config/spark-shell"
        themes = cfgdir / "themes"
        themes.mkdir(parents=True)
        colors = REPO / "gallery/theme/dracula.env"
        for name, anim in (("first-dracula", "sun"), ("ring-shadow", "flight")):
            folder = themes / name
            folder.mkdir()
            shutil.copyfile(colors, folder / "palette.env")
            (folder / "look.env").write_text(f"FORMAT=2\nPALETTE=dracula\nANIMATION={anim}\n")
        (cfgdir / "galleries").mkdir()
        (cfgdir / "galleries/first-gallery.list").write_text("first-dracula\nring-shadow\n")
        (cfgdir / "config").write_text("THEME=first-dracula\nDESKTOP=sway\n")
        base = "spark-shell://theme/rows/gallery"
        reads = [rpc(i, "resources/read", uri=base + tail)
                 for i, tail in enumerate(("", "/collection/permanent/chromatic-nocturnes",
                                           "/first-dracula", "/ring-shadow"), 1)]
        replies = self.provider("theme", *reads)
        gallery, room, dracula, ring = [
            json.loads(replies[i]["result"]["contents"][0]["text"]) for i in range(1, 5)]
        self.assertEqual(len({r.get("group") for r in gallery["rows"]}), 7, "exhibitions online, Cinematic Worlds, five sections")
        self.assertEqual(room["title"], "Chromatic Nocturnes")
        selected = next(r for r in room["rows"] if r["sign"] == "dot")   # the theme worn carries the dot (group five)
        self.assertEqual((selected["text"], selected["children"]), ("dracula", base + "/first-dracula"))
        for card, expected in ((dracula, "sun"), (ring, "flight")):
            motion = next(r for r in card["rows"] if r["id"] == "theme:detail:motion")
            self.assertEqual(motion["columns"], [expected])

    def test_app_rows_share_order_and_refresh_after_external_catalog_changes(self):
        from mcp_client import session
        entries = self.home / 'data/applications'
        entries.mkdir(parents=True)
        self.env['XDG_DATA_DIRS'] = str(self.home / 'empty-system-data')
        def desktop(name):
            (entries / (name+'.desktop')).write_text(
                '[Desktop Entry]\nType=Application\nName='+name+'\nExec='+name+'\nCategories=Utility;\n')
        for name in ('arc1a', 'arc1b', 'arc1c', 'arc1d'):
            desktop(name)
        process = subprocess.Popen(['sh', str(PROGRAM), 'provide', 'apps'], env=self.env,
            text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        messages = queue.Queue()
        reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
        reader.start()
        try:
            process.stdin.write(session()); process.stdin.flush()
            self.assertEqual(messages.get(timeout=10)['id'], 0)
            for number, expected in ((1, ['arc1a', 'arc1b', 'arc1c', 'arc1d']),
                                     (2, ['arc1b', 'arc1c', 'arc1d', 'arc1e'])):
                process.stdin.write(json.dumps(rpc(number, 'resources/read', uri='spark-shell://apps/rows'))+'\n')
                process.stdin.flush()
                reply = messages.get(timeout=10)
                self.assertEqual(reply['id'], number)
                rows = json.loads(reply['result']['contents'][0]['text'])
                apps = [row for row in rows['rows'] if row['id'].startswith('apps:open ')]
                self.assertEqual([row['text'] for row in apps], expected)
                self.assertEqual([row['id'] for row in apps if row['id'] in rows['short']],
                                 [row['id'] for row in apps[:3]])
                if number == 1:
                    (entries / 'arc1a.desktop').unlink()
                    desktop('arc1e')
            process.stdin.close()
            self.assertEqual(process.wait(timeout=10), 0)
        finally:
            if process.poll() is None:
                process.terminate(); process.wait(timeout=15)
            reader.join(timeout=2)
            process.stdin.close(); process.stdout.close()

    def test_notes_are_named_by_their_path_under_the_notes_folder(self):
        # a note's title is its file name (#a5-notes-on-files): rows, the terminal and NAME: TEXT all name it so
        notes = self.home / "notes"
        notes.mkdir()
        for name in ("first.md", "second.md"):
            (notes / name).write_text("# Fixture\n" + name + "\n")
        rows = [r for r in self.rows("notes") if r.get("tool") and r["tool"]["name"] == "notes_open"]
        self.assertEqual({r["text"] for r in rows}, {"first.md", "second.md"})
        self.assertEqual({r["tool"]["arguments"]["name"] for r in rows}, {"first.md", "second.md"})
        before = {p.name: p.read_bytes() for p in notes.iterdir()}
        cli = subprocess.run(["sh", str(PROGRAM), "notes", "missing"], env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(cli.returncode, 1)
        self.assertIn("no note is called missing", cli.stdout)
        self.assertEqual(before, {p.name: p.read_bytes() for p in notes.iterdir()})
        result = self.provider("notes", call(1, "notes_add", text="second.md: chosen"))
        self.assertFalse(result[1]["result"]["isError"])
        self.assertEqual(result[1]["result"]["structuredContent"]["effect"]["id"], "second.md")
        result = self.provider("notes", call(1, "notes_add", text="second: again"))
        self.assertFalse(result[1]["result"]["isError"])
        self.assertEqual((notes / "first.md").read_bytes(), before["first.md"])
        self.assertTrue((notes / "second.md").read_text().endswith("- chosen\n- again\n"))
        # a hidden note, a folder, a link and a path out are never written through
        (notes / ".hidden.md").write_text("# Hidden\n")
        (notes / "directory.md").mkdir()
        (self.home / "outside.md").write_text("# Outside\n")
        (notes / "link.md").symlink_to(self.home / "outside.md")
        for name in (".hidden.md", "../outside.md"):
            result = self.provider("notes", call(1, "notes_add", text=name + ": refused"))
            self.assertTrue(result[1]["result"]["isError"], name)
        for name in (".hidden.md", "directory.md", "link.md", "../outside.md"):
            result = self.provider("notes", call(1, "notes_append", name=name, text="refused"))
            self.assertTrue(result[1]["result"]["isError"], name)
        self.assertEqual((notes / ".hidden.md").read_text(), "# Hidden\n")
        self.assertEqual((self.home / "outside.md").read_text(), "# Outside\n")

    def test_mcp_reused_ids_execute_only_once_and_fractional_ids_do_not_execute(self):
        notes = self.home / "notes"
        notes.mkdir()
        path = notes / "fixture.md"
        path.write_text("# Fixture\n")
        packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"fixture","version":"0"}),
                   {"jsonrpc":"2.0", "method":"notifications/initialized"},
                   call(1.0, "notes_append", name=path.name, text="first"),
                   call(1, "notes_append", name=path.name, text="duplicate"),
                   call(2.5, "notes_append", name=path.name, text="fractional"),
                   call(9007199254740992, "notes_append", name=path.name, text="inexact")]
        result = subprocess.run([str(PROGRAM), "provide", "notes"], env=self.env,
                                input="".join(json.dumps(p)+"\n" for p in packets), text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        first = [r for r in replies if r.get("id") == 1]
        self.assertEqual(len(first), 2)
        self.assertFalse(first[0]["result"]["isError"])
        self.assertEqual(first[1]["error"]["code"], -32600)
        self.assertEqual(sum("error" in r for r in replies), 3)
        self.assertEqual(path.read_text().count("first"), 1)
        self.assertNotIn("duplicate", path.read_text())
        self.assertNotIn("fractional", path.read_text())
        self.assertNotIn("inexact", path.read_text())

    def files_session(self, *calls):
        """The files provider on this test's home, its root the home itself: each answer by its id."""
        root = self.home.resolve()
        self.env["SPARK_SHELL_NO_UDISKS"] = "1"
        self.env["SPARK_SHELL_NO_GIO"] = "1"
        roots = {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}}
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name": "test", "version": "0"})
        packets = [init, {"jsonrpc": "2.0", "method": "notifications/initialized"}, roots] + list(calls)
        result = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "files"], env=self.env,
                                input="".join(json.dumps(p) + "\n" for p in packets), text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        return {p["id"]: p for p in map(json.loads, result.stdout.splitlines()) if "id" in p and p["id"] != "roots"}

    def files_rows(self, uri):
        reply = self.files_session(rpc(1, "resources/read", uri=uri))[1]
        return json.loads(reply["result"]["contents"][0]["text"])

    def shims_old(self):
        """The test home's own shims (no-root) made a year old: not among the recent files."""
        old = time.time() - 400 * 86400
        for f in (self.home / "no-root").iterdir():
            os.utime(f, (old, old), follow_symlinks=False)

    def home_uri(self):
        import base64
        return "spark-shell://files/rows/" + base64.urlsafe_b64encode(str(self.home.resolve()).encode()).decode().rstrip("=")

    def test_folder_rows_carry_the_directory_timestamp_without_rounding(self):
        import base64
        folder = self.home / "sample"
        folder.mkdir()
        ns = 1700000000123456789
        os.utime(folder, ns=(ns, ns))
        uri = "spark-shell://files/rows/" + base64.urlsafe_b64encode(str(folder.resolve()).encode()).decode().rstrip("=")
        before = folder.stat().st_mtime_ns
        # Change the directory after find emits its listing, before the provider replies.
        self.env.update(REAL_FIND=shutil.which("find"), SAMPLE=str(folder.resolve()))
        shim = self.home / "no-root/find"
        shim.write_text("""#!/bin/sh
"$REAL_FIND" "$@" || exit 1
if [ "$1" = "$SAMPLE" ]; then touch "$SAMPLE/late.txt"; fi
""")
        shim.chmod(0o755)
        self.assertEqual(self.files_rows(uri)["mtime_ns"], str(before))
        self.assertNotEqual(folder.stat().st_mtime_ns, before)
        self.assertNotIn("mtime_ns", self.files_rows("spark-shell://files/rows"))

    def test_recent_is_one_row_on_files_home_with_its_count_and_the_trash_stays_in_view(self):
        """#a4-recent-folder: eight recent files and none. Home holds one recent row, first, with how many it holds, and
        the trash row with it; recent's own page lists them newest first, each with its folder, in no group."""
        old = time.time() - 400 * 86400
        self.shims_old()
        for n in range(8):
            f = self.home / ("docs%d" % (n % 3)) / ("f%d.txt" % n)
            f.parent.mkdir(exist_ok=True)
            f.write_text("x")
            os.utime(f, (time.time() - n * 60, time.time() - n * 60))   # f0 newest
        home = self.files_rows(self.home_uri())
        ids = [r["id"] for r in home["rows"]]
        self.assertEqual(home["rows"][0]["id"], "files:recent")
        self.assertEqual((home["rows"][0]["text"], home["rows"][0]["columns"][0]), ("recent", "8 files"))
        self.assertIn("files:trash", ids)
        self.assertFalse(any(r.get("group") == "recent" for r in home["rows"]), "the files themselves are on recent's page")
        page = self.files_rows("spark-shell://files/rows/recent")
        self.assertEqual(page["title"], "recent")
        self.assertEqual([r["text"] for r in page["rows"]], ["f%d.txt" % n for n in range(8)], "newest first")
        self.assertEqual([r["columns"][-1] for r in page["rows"]], ["docs%d" % (n % 3) for n in range(8)], "each with its folder")
        self.assertTrue(all("group" not in r and r.get("kind") == "file" for r in page["rows"]), "rows a selection takes")
        for f in self.home.rglob("f*.txt"):
            os.utime(f, (old, old))
        home = self.files_rows(self.home_uri())
        self.assertEqual((home["rows"][0]["id"], home["rows"][0]["columns"][0]), ("files:recent", "0 files"), "with none the row stays")
        self.assertIn("files:trash", [r["id"] for r in home["rows"]])
        page = self.files_rows("spark-shell://files/rows/recent")
        self.assertEqual([(r["id"], r["text"]) for r in page["rows"]], [("files:total", "nothing recent yet")])

    def test_a_repositorys_own_data_shows_in_neither_recent_nor_find(self):
        """#a4-recent-folder: a bare repository and a working one; nothing of either's data folder shows in recent or in
        find, told by what is in the folder (HEAD, objects, refs), never by its name. A folder merely named objects, with
        no HEAD beside it, still shows."""
        self.shims_old()
        bare = self.home / "proj.git"
        for d in ("objects/ab", "refs/heads", "hooks", "info", "logs"):
            (bare / d).mkdir(parents=True)
        (bare / "HEAD").write_text("ref: refs/heads/main\n")
        (bare / "config").write_text("[core]\n")
        (bare / "objects/ab/cdef01").write_text("blob")
        (bare / "refs/heads/main").write_text("0" * 40)
        (bare / "hooks/pre-commit").write_text("#!/bin/sh\n")
        work = self.home / "work"
        (work / ".git/objects/12").mkdir(parents=True)
        (work / ".git/refs").mkdir()
        (work / ".git/HEAD").write_text("ref: refs/heads/main\n")
        (work / ".git/objects/12/3456").write_text("blob")
        (work / "main.c").write_text("int main(void) { return 0; }\n")
        named = self.home / "store/objects"   # not data: that is this test's XDG_DATA_HOME, private to every walk
        named.mkdir(parents=True)
        (named / "x.txt").write_text("x")
        page = self.files_rows("spark-shell://files/rows/recent")
        shown = sorted(r["text"] for r in page["rows"])
        self.assertEqual(shown, ["main.c", "x.txt"], "no file of a repository's data; a folder named objects stays")
        found = self.files_session(call(1, "files_find", words="main"), call(2, "files_find", words="cdef01"), call(3, "files_find", words="x.txt"))
        uri = found[1]["result"]["structuredContent"]["open"]
        texts = sorted(r["text"] for r in self.files_rows(uri)["rows"] if r["id"] != "files:total")
        self.assertEqual(texts, ["main.c"], "refs/heads/main is a repository's: find skips it")
        self.assertEqual(found[2]["result"]["structuredContent"]["receipt"], "nothing under your home is named cdef01")
        self.assertIn("open", found[3]["result"]["structuredContent"], "x.txt under a folder named objects is found")

    def test_recent_lists_within_the_walks_time_cap_in_a_home_of_many_folders(self):
        """#a4-recent-folder: a home of 600 folders, each with a file; recent still answers in the walk's own time."""
        for n in range(600):
            d = self.home / ("folder%03d" % n)
            d.mkdir()
            (d / "file.txt").write_text("x")
        start = time.monotonic()
        page = self.files_rows("spark-shell://files/rows/recent")
        took = time.monotonic() - start
        self.assertEqual(len(page["rows"]), 8, "FILES_RECENT_MAX of them")
        self.assertLess(took, 4 + 6, "the walk's four seconds and the provider's start")

    def test_a_file_gone_from_the_trash_is_cancelled_and_a_taken_place_fails(self):
        """#a4-trash-select: a selection's restore or purge of a file the trash holds no longer did nothing, so it is
        cancelled, which the dialog counts as skipped; a restore whose place is taken is refused, and the file stays."""
        home = self.home
        (home / "a.txt").write_text("a\n")
        root = home.resolve()
        self.env["SPARK_SHELL_NO_UDISKS"] = "1"
        self.env["SPARK_SHELL_NO_GIO"] = "1"
        roots = {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}}
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name":"test","version":"0"})
        initialized = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        def session(*calls):
            packets = [init, initialized, roots] + list(calls)
            result = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "files"], env=self.env,
                                    input="".join(json.dumps(p) + "\n" for p in packets), text=True, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr)
            return {p["id"]: p for p in map(json.loads, result.stdout.splitlines()) if "id" in p and p["id"] != "roots"}
        replies = session(call(1, "files_trash", path=str(root / "a.txt")))
        self.assertFalse(replies[1]["result"]["isError"])
        (root / "a.txt").write_text("a new one\n")   # its place is taken meanwhile
        replies = session(call(2, "files_restore", path=str(root / "a.txt")),
                          call(3, "files_restore", path=str(root / "never.txt")),
                          call(4, "files_purge", path=str(root / "never.txt")))
        taken, gone, gone_purge = (replies[n]["result"] for n in (2, 3, 4))
        self.assertEqual((taken["isError"], taken["structuredContent"]["status"]), (True, "failed"))
        self.assertEqual(taken["structuredContent"]["receipt"], "files: a.txt already exists")
        self.assertEqual((root / "a.txt").read_text(), "a new one\n", "the file in its place stays")
        trash = Path(self.env["XDG_DATA_HOME"]) / "Trash"
        self.assertTrue((trash / "files" / "a.txt").exists(), "the trashed one stays in the trash")
        for r in (gone, gone_purge):
            self.assertEqual((r["isError"], r["structuredContent"]["status"]), (True, "cancelled"))
            self.assertEqual(r["structuredContent"]["receipt"], "files: the trash holds nothing from never.txt")

    def test_files_rename_move_copy_trash_and_restore_on_a_fixture_home(self):
        home = self.home   # the root is the home itself: its trash is the home's (a folder under it would be a drive's)
        (home / "docs").mkdir(parents=True)
        (home / "notes.md").write_text("hello\n")
        root = home.resolve()
        self.env["SPARK_SHELL_NO_UDISKS"] = "1"
        self.env["SPARK_SHELL_NO_GIO"] = "1"
        roots = {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}}
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name":"test","version":"0"})
        initialized = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        def session(*calls):
            packets = [init, initialized, roots] + list(calls)
            result = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "files"], env=self.env,
                                    input="".join(json.dumps(p) + "\n" for p in packets), text=True, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr)
            return {p["id"]: p for p in map(json.loads, result.stdout.splitlines()) if "id" in p and p["id"] != "roots"}
        replies = session(call(1, "files_rename", path=str(root / "notes.md"), name="Notes 2026.md"),
                          call(2, "files_move", path=str(root / "Notes 2026.md"), to=str(root / "docs")),
                          call(3, "files_copy", path=str(root / "docs" / "Notes 2026.md"), to=str(root)),
                          call(4, "files_trash", path=str(root / "Notes 2026.md")))
        done = lambda n: replies[n]["result"]["structuredContent"]
        for number in (1, 2):
            self.assertRegex(done(number)["undo"]["arguments"].pop("expected"), r"^[0-9a-f]{64}$")
        self.assertEqual(done(1)["undo"], {"name": "files_rename", "arguments": {"path": str(root / "Notes 2026.md"), "name": "notes.md"}})
        self.assertEqual(done(2)["undo"], {"name": "files_move", "arguments": {"path": str(root / "docs" / "Notes 2026.md"), "to": str(root)}})
        self.assertEqual(done(3)["undo"]["name"], "files_trash")
        self.assertEqual((root / "docs" / "Notes 2026.md").read_text(), "hello\n")
        self.assertEqual(done(4)["undo"], {"name": "files_restore", "arguments": {"path": str(root / "Notes 2026.md"), "item":"Notes 2026.md"}})
        trash = Path(self.env["XDG_DATA_HOME"]) / "Trash"
        self.assertFalse((root / "Notes 2026.md").exists(), "the copy went to the trash")
        self.assertEqual(sorted(p.name for p in (trash / "info").iterdir()), ["Notes 2026.md.trashinfo"])
        self.assertIn("Path=" + str(root).replace(" ", "%20") + "/Notes%202026.md", (trash / "info" / "Notes 2026.md.trashinfo").read_text())
        self.assertEqual((trash / "files" / "Notes 2026.md").read_text(), "hello\n")
        replies = session(call(5, "files_restore", path=str(root / "Notes 2026.md")),
                          call(6, "files_new_folder", path=str(root), name="new one"),
                          call(7, "files_trash", path=str(root)),
                          call(8, "files_rename", path=str(root / "docs"), name="../escape"))
        self.assertEqual(done(5)["receipt"], "Notes 2026.md is back")
        self.assertEqual((root / "Notes 2026.md").read_text(), "hello\n")
        self.assertFalse((trash / "files" / "Notes 2026.md").exists())
        self.assertFalse((trash / "info" / "Notes 2026.md.trashinfo").exists())
        self.assertTrue((root / "new one").is_dir())
        self.assertEqual(done(6)["undo"]["name"], "files_trash")
        self.assertTrue(replies[7]["result"]["isError"], "the home itself is never trashed")
        self.assertIn("error", replies[8], "a name with a slash never passes the schema")
        self.assertTrue((root / "docs").is_dir())

        # Undo is tied to the observed version, including descendants of a folder.
        folder_undo = done(6)["undo"]
        (root / "new one" / "external.md").write_text("keep this")
        result = session(call(9, folder_undo["name"], **folder_undo["arguments"]))[9]["result"]
        self.assertTrue(result["isError"])
        self.assertEqual((root / "new one" / "external.md").read_text(), "keep this")
        copied = session(call(10, "files_copy", path=str(root / "Notes 2026.md"), to=str(root / "new one")))[10]["result"]
        inverse = copied["structuredContent"]["undo"]
        target = Path(inverse["arguments"]["path"])
        target.write_text("later edits")
        result = session(call(11, inverse["name"], **inverse["arguments"]))[11]["result"]
        self.assertTrue(result["isError"])
        self.assertEqual(target.read_text(), "later edits")
        clean = session(call(12, "files_new_folder", path=str(root), name="untouched"))[12]["result"]["structuredContent"]["undo"]
        result = session(call(13, clean["name"], **clean["arguments"]))[13]["result"]
        self.assertFalse(result["isError"], result)
        self.assertFalse((root / "untouched").exists())

    def test_files_extract_and_compress_with_their_undo_on_a_fixture_home(self):
        import zipfile
        home = self.home
        (home / "downloads/photos-2026").mkdir(parents=True)
        (home / "pictures").mkdir()
        (home / "downloads/photos-2026/a.jpg").write_bytes(b"x")
        (home / "downloads/readme.txt").write_text("hi\n")
        with zipfile.ZipFile(home / "downloads/trip-photos.zip", "w") as z:
            for i in range(1, 13):
                z.writestr("day-%02d.jpg" % i, b"j" * (1000 + i))
            z.writestr("notes.txt", "n" * 560)
        tar_of(home / "undated.tar", [("a.txt", b"a"), ("b.txt", b"b")], "w")   # members at 1970: no day to say
        root = home.resolve()
        d = root / "downloads"
        self.env["SPARK_SHELL_NO_UDISKS"] = "1"
        self.env["SPARK_SHELL_NO_GIO"] = "1"
        roots = {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}}
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name": "test", "version": "0"})

        def session(*calls):
            packets = [init, {"jsonrpc": "2.0", "method": "notifications/initialized"}, roots] + list(calls)
            result = subprocess.run([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "files"], env=self.env,
                                    input="".join(json.dumps(p) + "\n" for p in packets), text=True, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            return {p["id"]: p for p in map(json.loads, result.stdout.splitlines()) if "id" in p and p["id"] != "roots"}

        def b64(path):
            import base64
            return base64.b64encode(str(path).encode()).decode().rstrip("=").replace("+", "-").replace("/", "_")

        replies = session(rpc(1, "resources/read", uri="spark-shell://files/rows/" + b64(d)),
                          rpc(2, "resources/read", uri="spark-shell://files/preview/" + b64(d / "trip-photos.zip")),
                          rpc(10, "resources/read", uri="spark-shell://files/preview/" + b64(root / "undated.tar")))
        rows = json.loads(replies[1]["result"]["contents"][0]["text"])
        kinds = {k: (v.get("tool", {}).get("name"), [m["name"] for m in v["more"]]) for k, v in rows["kinds"].items()}
        # a file's steps less compress, whatever this system adds (a Mac reveals in Finder)
        self.assertEqual(kinds["archive"], ("files_extract", kinds["file"][1][:-1]), "an archive extracts on Enter and has no compress")
        self.assertIn("files_trash", kinds["archive"][1])
        self.assertEqual(kinds["file"][1][-1], "files_compress", "compress is a file's last step")
        self.assertEqual(kinds["dir"][1][-1], "files_compress", "and a folder's")
        self.assertEqual({r["text"]: r.get("kind") for r in rows["rows"] if r.get("kind")}, {"photos-2026": "dir", "readme.txt": "file", "trip-photos.zip": "archive"})
        page = json.loads(replies[2]["result"]["contents"][0]["text"])
        self.assertEqual(page["lines"][:2], ["trip-photos.zip", "archive · 13 files · 12 KB unpacked"], page)
        self.assertEqual(page["facts"], ["13 files", "12 KB unpacked"], "the full screen's kind line says what it holds")
        self.assertIn("pictures    12 files, 11 KB", page["lines"])
        undated = json.loads(replies[10]["result"]["contents"][0]["text"])["lines"]
        self.assertEqual((undated[1], "newest" in undated), ("archive · 2 files · 2 B unpacked", False), "files with no day are not the newest")

        replies = session(call(3, "files_extract", path=str(d / "trip-photos.zip")),
                          call(4, "files_compress", path=str(d / "photos-2026"), **{"with": [str(d / "readme.txt")]}),
                          call(5, "files_extract", path=str(d / "trip-photos.zip"), to=str(root / "pictures")),
                          call(6, "files_compress", path=str(d / "photos-2026"), to=str(d / "photos-2026")),
                          call(7, "files_compress", path=str(d / "photos-2026"), **{"with": [str(root / "pictures")]}))
        done = lambda n: replies[n]["result"]["structuredContent"]
        # each starts a job and answers at once (#a4-archive-jobs): the job's row is lit
        self.assertEqual(done(3)["receipt"], "trip-photos.zip is being extracted")
        self.assertRegex(done(3)["lit"], r"^files:job:[0-9a-f]{16}$")
        self.assertNotIn("undo", done(3), "the undo comes with the finished row")
        self.assertEqual(done(4)["receipt"], "downloads.zip is being compressed")
        self.assertTrue(replies[6]["result"]["isError"], "a zip never goes inside what it holds")
        self.assertTrue(replies[7]["result"]["isError"], "compress takes one folder's items")

        def page(folder, told=True):   # the dialog's read asks for the receipt; any other reader's is a plain read (red, #175)
            got = session(rpc(11, "resources/read", uri="spark-shell://files/rows/" + b64(folder), **({"_meta": {"told": True}} if told else {})))
            return json.loads(got[11]["result"]["contents"][0]["text"])
        jobs_dir = Path(self.env["XDG_RUNTIME_DIR"]) / "spark-shell/jobs"
        end = time.monotonic() + 30
        while any(json.loads(p.read_text())["state"] in ("waiting", "running") for p in jobs_dir.glob("*.json")) and time.monotonic() < end:
            time.sleep(0.2)
        # ended, a job has no row on any page; its folder's next read says it once, as copy and move say theirs (correction 8)
        self.assertEqual([r for r in page(root)["rows"] if r.get("group") == "jobs"], [], "nothing of a job on the roots' page")
        # a plain read, as spark or any other MCP client makes it, takes nothing: the receipt waits for the dialog
        self.assertEqual([page(d, told=False).get("told"), page(d, told=False).get("told")], [None, None], "a plain read takes no receipt")
        told = [page(d).get("told"), page(d).get("told"), page(d).get("told")]
        self.assertEqual(sorted(t["receipt"] for t in told[:2]), ["downloads.zip compressed to downloads.zip", "trip-photos.zip extracted to trip-photos"])
        self.assertIsNone(told[2], "each once")
        self.assertEqual(page(root / "pictures").get("told", {}).get("receipt"), "trip-photos.zip extracted to trip-photos")
        self.assertEqual([r for r in page(d)["rows"] if r.get("group") == "jobs"], [], "and no row of it is left")
        self.assertEqual(sorted(p.name for p in (d / "trip-photos").iterdir())[:2], ["day-01.jpg", "day-02.jpg"])
        with zipfile.ZipFile(d / "downloads.zip") as z:
            self.assertEqual(sorted(z.namelist()), ["photos-2026/", "photos-2026/a.jpg", "readme.txt"])
        self.assertTrue((root / "pictures/trip-photos/day-01.jpg").exists())
        by = {t["receipt"]: t for t in told[:2]}
        undo = by["trip-photos.zip extracted to trip-photos"]["undo"]
        self.assertEqual((undo["name"], undo["arguments"]["path"]), ("files_trash", str(d / "trip-photos")))
        self.assertEqual(session(call(8, undo["name"], **undo["arguments"]))[8]["result"]["structuredContent"]["receipt"], "trip-photos is in the trash")
        self.assertFalse((d / "trip-photos").exists())
        undo = by["downloads.zip compressed to downloads.zip"]["undo"]
        session(call(9, undo["name"], **undo["arguments"]))
        self.assertFalse((d / "downloads.zip").exists(), "undo trashes the zip")
        self.assertEqual(list(jobs_dir.glob("*.json")), [], "each record taken once and gone")

    def test_a_session_that_does_not_end_says_what_held_it_within_seconds(self):
        """The record of a session that hangs: a stand-in whose child went to a session of its own and holds the
        session's pipes, as a job started apart would. The failure comes within seconds, not when the pipes end."""
        pid_file = self.home / "held.pid"
        stand_in = ("import os, sys, time\n"
                    "if os.fork() == 0:\n"
                    "    os.setsid()\n"
                    "    open(sys.argv[1], 'w').write(str(os.getpid()))\n"
                    "    time.sleep(120)\n"
                    "time.sleep(120)\n")
        started = time.monotonic()
        try:
            with self.assertRaises(AssertionError) as caught:
                session_within([sys.executable, "-c", stand_in, str(pid_file)], dict(self.env, HOME=str(self.home)), "", 1, self.home, "a stand-in")
            took = time.monotonic() - started
            self.assertLess(took, 12, "the failure waits for no pipe")
            self.assertIn("a session did not end in 1 seconds: a stand-in", str(caught.exception))
            if sys.platform == "linux":
                self.assertIn(pid_file.read_text(), str(caught.exception), "the child that holds the pipes is listed")
            print("  ok   a session that does not end says what held it: %.1f s, its pipes still held by a child apart" % took, file=sys.stderr)
        finally:
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text()), signal.SIGKILL)
                except (OSError, ValueError):
                    pass

    def test_an_extract_starts_apart_and_the_page_answers_beside_its_live_job_as_fast_as_alone(self):
        """An extract starts apart (its call returns while the job cannot run yet), the page answers beside its live job
        about as fast as alone, and the job then runs to its end. Bounded by this runner's own read, the median of three
        alone, never a fixed second: a slow runner is slow at every read (red's rule, after a macOS runner's 1.08 s)."""
        import base64
        import fcntl
        import gzip
        d = self.home / "downloads"
        d.mkdir()
        with gzip.open(d / "disk.img.gz", "wb", compresslevel=1) as f:
            for _ in range(64):
                f.write(bytes(1 << 20))   # 64 MB unpacked: the queue's lock, not the size, holds the job back while the page
                # is read; a gigabyte's writes held a read of the page 60 s on the reference machine, the job in the
                # kernel's write throttling (rq_qos_wait) beside other sessions' disk (2026-12-18)
        (self.home / "run").mkdir(mode=0o700)
        root = self.home.resolve()
        roots = {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}}
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name": "test", "version": "0"})
        self.env["SPARK_SHELL_NO_UDISKS"] = "1"
        self.env["SPARK_SHELL_NO_GIO"] = "1"

        def session(*calls):
            packets = [init, {"jsonrpc": "2.0", "method": "notifications/initialized"}, roots] + list(calls)
            started = time.monotonic()
            # which session it was and what held it, before the cleanup takes the evidence: a session did not end in
            # 60 s once on the reference machine (2026-12-12), and the line said neither
            out = session_within([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(PROGRAM), "provide", "files"], self.env,
                                 "".join(json.dumps(p) + "\n" for p in packets), 60, self.home,
                                 "provide files, %s" % [(c.get("method"), (c.get("params") or {}).get("name")) for c in calls])
            return {p["id"]: p for p in map(json.loads, out.splitlines()) if "id" in p and p["id"] != "roots"}, time.monotonic() - started
        uri = "spark-shell://files/rows/" + base64.b64encode(str(root / "downloads").encode()).decode().rstrip("=").replace("+", "-").replace("/", "_")

        def row(replies, n, job):
            return [r for r in json.loads(replies[n]["result"]["contents"][0]["text"])["rows"] if r["id"] == "files:job:" + job][0]
        alone = sorted(session(rpc(1, "resources/read", uri=uri))[1] for _ in range(3))[1]   # a read with no job: the median of three
        # a job that cannot end while the page is read, however fast this runner unpacks (a macOS runner unpacked the
        # gigabyte before the read): the queue held here, the job live behind it, then let go
        jobs = self.home / "run/spark-shell/jobs"
        jobs.mkdir(parents=True, mode=0o700)
        held = os.open(jobs / "run.lock", os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(held, fcntl.LOCK_EX)
        started, start = session(call(2, "files_extract", path=str(root / "downloads/disk.img.gz")))
        job = started[2]["result"]["structuredContent"]["lit"][len("files:job:"):]
        # beside its job read as alone is: the median of three. One read beside took 9.2 s against 1.9 s alone once on
        # the reference machine under other sessions' load (2026-12-16), and a single read was the whole measure
        reads = [session(rpc(3, "resources/read", uri=uri)) for _ in range(3)]
        beside = sorted(t for _, t in reads)[1]
        for replies, _ in reads:
            self.assertIn("watch", row(replies, 3, job), "the job goes on as the page answers")
        self.assertLess(start, alone + 1.0, "the start returns while its job cannot run: apart, a second past a read at most")
        self.assertLess(beside, alone * 1.5 + 0.25, "the page answers beside its live job about as fast as alone (the three beside: %s, load %s)"
                        % (", ".join("%.2f" % t for _, t in reads), " ".join("%.1f" % x for x in os.getloadavg())))
        print("  ok   an extract starts apart and the page answers beside it: alone %.2f s, beside %.2f s, start %.2f s" % (alone, beside, start),
              file=sys.stderr)
        fcntl.flock(held, fcntl.LOCK_UN)
        os.close(held)
        self.assertEqual(jobs.stat().st_mode & 0o777, 0o700)
        end = time.monotonic() + 60
        def shown(replies, n, job):   # its row, while it waits or runs; an ended job has none
            return any(r["id"] == "files:job:" + job for r in json.loads(replies[n]["result"]["contents"][0]["text"])["rows"])
        while shown(session(rpc(4, "resources/read", uri=uri))[0], 4, job) and time.monotonic() < end:
            time.sleep(0.2)
        # let go, it runs to its end: the whole archive unpacked, not only a start that returned
        self.assertEqual((d / "disk.img").stat().st_size, 64 << 20, "the job ran to its end once the queue was free")
        # the plain reads above took nothing: the dialog's read shows its receipt (red, #175)
        told = json.loads(session(rpc(9, "resources/read", uri=uri, _meta={"told": True}))[0][9]["result"]["contents"][0]["text"]).get("told", {})
        self.assertEqual(told.get("receipt"), "disk.img.gz extracted to disk.img")
        (d / "disk.img").unlink()
        # a job held behind another (the queue taken here): stopped by its row's step, and nothing written
        queue = os.open(jobs / "run.lock", os.O_RDWR)
        self.addCleanup(os.close, queue)
        fcntl.flock(queue, fcntl.LOCK_EX)
        replies, _ = session(call(5, "files_extract", path=str(root / "downloads/disk.img.gz")))
        job = replies[5]["result"]["structuredContent"]["lit"][len("files:job:"):]
        time.sleep(0.5)
        replies, _ = session(rpc(6, "resources/read", uri=uri), call(7, "files_job_stop", id=job), rpc(8, "resources/read", uri=uri, _meta={"told": True}))
        self.assertEqual(row(replies, 6, job)["columns"], ["waiting"])
        ids = [r["id"] for r in json.loads(replies[6]["result"]["contents"][0]["text"])["rows"]]
        self.assertEqual(ids[:2], ["files:up", "files:job:" + job], ".. first, the job right under it: nothing moves (red, #175)")
        self.assertEqual(replies[7]["result"]["structuredContent"]["receipt"], "stopped")
        page = json.loads(replies[8]["result"]["contents"][0]["text"])
        self.assertEqual([r for r in page["rows"] if r["id"] == "files:job:" + job], [], "stopped, its row is gone")
        self.assertEqual(page.get("told", {}).get("receipt"), "disk.img.gz was stopped")
        self.assertNotIn("undo", page["told"], "nothing made, nothing to undo")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["disk.img.gz"], "nothing half written")
        bad, _ = session(call(9, "files_job_stop", id="../x"), call(10, "files_job", id="0" * 15))
        self.assertTrue(bad[9]["result"]["isError"] and bad[10]["result"]["isError"])

    def test_while_a_large_extract_writes_the_page_answers_within_a_second(self):
        """#a4-archive-jobs: a job really writing, its source slowed so a fast runner cannot end it first (the archive
        engine's own slowed form, as ArchiveJobs uses), and a page read beside it costs a second at most."""
        import base64
        import gzip
        d = self.home / "downloads"
        d.mkdir()
        with gzip.open(d / "big.txt.gz", "wb", compresslevel=1) as f:
            f.write(b"x" * (64 << 20))   # 1024 slowed chunks, ten seconds at least: the job writes through three reads
        (self.home / "run").mkdir(mode=0o700)
        jobs = self.home / "run/spark-shell/jobs"
        jobs.mkdir(parents=True, mode=0o700)
        root = self.home.resolve()
        roots = {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}}
        init = rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name": "test", "version": "0"})
        self.env["SPARK_SHELL_NO_UDISKS"] = "1"
        self.env["SPARK_SHELL_NO_GIO"] = "1"
        uri = "spark-shell://files/rows/" + base64.b64encode(str(root / "downloads").encode()).decode().rstrip("=").replace("+", "-").replace("/", "_")

        def read():
            packets = [init, {"jsonrpc": "2.0", "method": "notifications/initialized"}, roots, rpc(1, "resources/read", uri=uri)]
            started = time.monotonic()
            got = subprocess.run(["sh", str(PROGRAM), "provide", "files"], env=self.env, input="".join(json.dumps(p) + "\n" for p in packets),
                                 text=True, capture_output=True, timeout=60)
            reply = next(p for p in map(json.loads, got.stdout.splitlines()) if p.get("id") == 1)
            return json.loads(reply["result"]["contents"][0]["text"])["rows"], time.monotonic() - started
        # each side the median of three reads, as its sibling (#297): one read beside the job took 1.37 s past one alone
        # under another session's load on the reference machine (2026-12-17), a single read being the whole measure
        alone = sorted(read()[1] for _ in range(3))[1]   # what a read costs here with no job
        job = subprocess.run([sys.executable, "-I", str(REPO / "lib/archive_job.py"), "new", str(jobs), "extract", "big.txt.gz", str(root / "downloads")],
                             capture_output=True, text=True, check=True).stdout.strip()
        proc = subprocess.Popen([sys.executable, "-I", "-c", ArchiveJobs.SLOW, str(REPO / "lib"), "run", str(jobs), job, "extract",
                                 str(d / "big.txt.gz"), str(d)], start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env)
        self.addCleanup(lambda: proc.poll() is not None or (os.killpg(proc.pid, signal.SIGKILL), proc.wait()))
        end = time.monotonic() + 20
        while time.monotonic() < end and json.loads((jobs / (job + ".json")).read_text()).get("done", 0) == 0:
            time.sleep(0.05)
        reads = [read() for _ in range(3)]
        rows, took = reads[-1][0], sorted(t for _, t in reads)[1]
        row = next(r for r in rows if r["id"] == "files:job:" + job)
        after = json.loads((jobs / (job + ".json")).read_text())
        self.assertEqual(after["state"], "running", "still writing after the read")
        self.assertIn("watch", row)
        self.assertRegex(row["columns"][0], r" so far$", "bytes moving, its size known only as it writes")
        self.assertLess(took - alone, 1.0, "a read beside a job writing costs a second at most past one alone (beside %s, alone %.2f, load %s)"
                        % (", ".join("%.2f" % t for _, t in reads), alone, " ".join("%.1f" % x for x in os.getloadavg())))
        # stopped from a shell of another zone and language than the job's: its start reads the same (the Mac reads it with ps)
        stop_env = {**os.environ, "TZ": "Pacific/Kiritimati", "LC_ALL": "pt_BR.UTF-8"}
        said = subprocess.run([sys.executable, "-I", str(REPO / "lib/archive_job.py"), "stop", str(jobs), job], capture_output=True, text=True,
                              timeout=30, env=stop_env)
        self.assertEqual(json.loads(said.stdout)["state"], "stopped", said.stdout + said.stderr)
        self.assertIsNotNone(proc.poll(), "the job ended")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["big.txt.gz"])

    @unittest.skipUnless(sys.platform == "darwin", "a Linux provider makes its runtime folder: the Mac has none")
    def test_with_no_runtime_folder_a_job_keeps_its_record_in_the_state_folder(self):
        import gzip
        (self.home / "downloads").mkdir()
        with gzip.open(self.home / "downloads/notes.txt.gz", "wb") as f:
            f.write(b"n" * 1000)
        self.env.pop("XDG_RUNTIME_DIR")   # as on the Mac: none
        root = self.home.resolve()
        packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={"roots": {}}, clientInfo={"name": "test", "version": "0"}),
                   {"jsonrpc": "2.0", "method": "notifications/initialized"},
                   {"jsonrpc": "2.0", "id": "roots", "result": {"roots": [{"uri": "file://" + str(root)}]}},
                   call(1, "files_extract", path=str(root / "downloads/notes.txt.gz"))]
        got = subprocess.run(["sh", str(PROGRAM), "provide", "files"], env=self.env, input="".join(json.dumps(p) + "\n" for p in packets),
                             text=True, capture_output=True, timeout=60)
        self.assertIn('"is being extracted', got.stdout.replace("notes.txt.gz ", '"'))
        jobs = self.home / "state/spark-shell/jobs"
        self.assertEqual(jobs.stat().st_mode & 0o777, 0o700)
        records = list(jobs.glob("*.json"))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].stat().st_mode & 0o777, 0o600)
        end = time.monotonic() + 20
        while json.loads(records[0].read_text())["state"] != "done" and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual(json.loads(records[0].read_text())["state"], "done")
        self.assertEqual((self.home / "downloads/notes.txt").read_bytes(), b"n" * 1000)

    def test_duplicate_reminders_done_undo_and_snooze_use_the_returned_uid(self):
        # Force equal second-resolution metadata, so a same-size reschedule
        # must invalidate the earlier lookup before reporting native evidence.
        bindir = self.home / "bin"
        bindir.mkdir()
        fixture = bindir / "stat"
        fixture.write_text("#!" + sys.executable + "\n" + '''import os,pathlib,sys
a=sys.argv[1:]
if len(a)>2 and a[1] in ('%n %s %Y','%N %z %m'):
 for x in a[2:]:
  p=pathlib.Path(x)
  if p.is_file(): print(str(p)+' '+str(p.stat().st_size)+' 0')
else: os.execv(''' + repr(shutil.which("stat")) + ''', ['stat']+a)
''')
        fixture.chmod(0o755)
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        result = self.provider("reminders",
                               call(1, "reminders_add", words="2099-01-01 10:00 Fixture"),
                               call(2, "reminders_add", words="2099-01-02 10:00 Fixture"))
        identities = [result[n]["result"]["structuredContent"]["effect"]["id"] for n in (1, 2)]
        self.assertEqual(len(set(identities)), 2)
        for identity in identities:
            self.assertTrue(identity.startswith("spark-shell-"))
            opaque = uuid.UUID(identity.removeprefix("spark-shell-"))
            self.assertEqual(opaque.version, 4)
            self.assertEqual(identity, "spark-shell-" + str(opaque), "new identities must contain only a random UUID, never a hostname")
        calendar = self.home / "calendar"
        files = {uid: next(p for p in calendar.glob("*.ics") if "UID:" + uid in p.read_text()) for uid in identities}
        before = {p.name: p.read_bytes() for p in files.values()}
        # done is the row's Enter or one of its steps, once (the third walk: it was both)
        choices = [c["arguments"]["name"] for r in self.rows("reminders") for c in r["more"] + [r.get("tool") or {}] if c.get("name") == "reminders_done"]
        self.assertEqual(len(choices), len(set(choices)), "done once a reminder")
        self.assertEqual(set(choices), set(identities), "future reminders must have exact actions")
        result = self.provider("reminders", call(1, "reminders_done", name="Fixture"))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in calendar.glob("*.ics")})
        result = self.provider("reminders", call(1, "reminders_done", name=identities[1]))
        completed = result[1]["result"]["structuredContent"]
        self.assertEqual(completed["effect"]["id"], identities[1])
        self.assertEqual(completed["effect"]["operation"], "done")
        self.assertEqual(completed["undo"]["arguments"]["name"], identities[1])
        self.assertFalse(files[identities[1]].exists())
        self.assertEqual(files[identities[0]].read_bytes(), before[files[identities[0]].name])

        result = self.provider("reminders", call(1, "reminders_restore", name=identities[1]))
        restored = result[1]["result"]["structuredContent"]["effect"]
        self.assertEqual((restored["id"], restored["operation"]), (identities[1], "restored"))
        self.assertEqual(files[identities[1]].read_bytes(), before[files[identities[1]].name])
        started = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        result = self.provider("reminders", call(1, "reminders_snooze", name=identities[1]))
        ended = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        moved = result[1]["result"]["structuredContent"]["effect"]
        self.assertEqual((moved["id"], moved["operation"]), (identities[1], "rescheduled"))
        due = dt.datetime.strptime(moved["localTime"], "%Y-%m-%d %H:%M")
        self.assertLessEqual((started + dt.timedelta(minutes=10)).replace(second=0, microsecond=0), due)
        self.assertLessEqual(due, (ended + dt.timedelta(minutes=10)).replace(second=0, microsecond=0))
        self.assertIn("DTSTART:" + due.strftime("%Y%m%dT%H%M00"), files[identities[1]].read_text())
        self.assertEqual(files[identities[0]].read_bytes(), before[files[identities[0]].name])

        # Two completed events with the same title never restore whichever
        # happened to sort first; the returned UID is the undo identity.
        result = self.provider("reminders", *(call(n + 1, "reminders_done", name=uid) for n, uid in enumerate(identities)))
        self.assertTrue(all(not result[n]["result"]["isError"] for n in (1, 2)))
        done = calendar / "done"
        completed_bytes = {p.name: p.read_bytes() for p in done.glob("*.ics")}
        result = self.provider("reminders", call(1, "reminders_restore", name="Fixture"))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertEqual(completed_bytes, {p.name: p.read_bytes() for p in done.glob("*.ics")})
        result = self.provider("reminders", call(1, "reminders_restore", name=identities[0]))
        self.assertEqual(result[1]["result"]["structuredContent"]["effect"]["id"], identities[0])
        self.assertEqual(files[identities[0]].read_bytes(), before[files[identities[0]].name])
        self.assertTrue((done / files[identities[1]].name).exists())

    def test_typed_note_append_preserves_payload_and_only_exact_existing_file(self):
        notes = self.home / "notes"
        notes.mkdir()
        original = b"# Fixture\nExisting body.\n"
        for filename in ("first.md", "second.md"):
            (notes / filename).write_bytes(original)
        rows = self.rows("notes")
        # append is the model's own tool: no row and no action of a row offers it; a note's steps are files' (#a5-notes-on-files)
        self.assertFalse([r for r in rows if r.get("tool") and r["tool"]["name"] == "notes_append"])
        steps = {r["tool"]["arguments"]["name"]: [m["name"] for m in r.get("more", [])] for r in rows if r.get("tool") and r["tool"]["name"] == "notes_open"}
        self.assertEqual(steps, {"first.md": [], "second.md": []})
        tools = self.provider("notes", rpc(1, "tools/list"))[1]["result"]["tools"]
        typed = next(t for t in tools if t["name"] == "notes_append")
        self.assertEqual(typed["inputSchema"]["required"], ["name", "text"])
        self.assertEqual(typed["inputSchema"]["properties"]["text"]["contentMediaType"], "text/plain")
        marker = self.home / "must-not-run"
        payload = '  Preserve  spaces\tand "quotes"; colon: value\\path\r\n$(touch ' + str(marker) + ')\n\n'
        result = self.provider("notes", call(1, "notes_append", name="second.md", text=payload))
        self.assertFalse(result[1]["result"]["isError"])
        self.assertEqual(result[1]["result"]["structuredContent"]["effect"],
                         {"kind":"note", "operation":"appended", "id":"second.md", "title":"second.md"})
        self.assertNotIn("Preserve", json.dumps(result))
        self.assertEqual((notes / "second.md").read_bytes(), original + b"- " + payload.encode() + b"\n")
        self.assertEqual((notes / "first.md").read_bytes(), original)
        self.assertFalse(marker.exists())
        before = {p.name: p.read_bytes() for p in notes.iterdir()}
        for name in ("Fixture", "missing.md", "first"):
            result = self.provider("notes", call(1, "notes_append", name=name, text="Refused body"))
            self.assertTrue(result[1]["result"]["isError"])
        for invalid in ("", "\x1bclear", "\x00", "x" * 16385):
            result = self.provider("notes", call(1, "notes_append", name="second.md", text=invalid))
            self.assertEqual(result[1]["error"]["code"], -32602)
        self.assertEqual(before, {p.name: p.read_bytes() for p in notes.iterdir()})
        (notes / "second.md").unlink()
        result = self.provider("notes", call(1, "notes_append", name="second.md", text="Stale body"))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertEqual({p.name: p.read_bytes() for p in notes.iterdir()}, {"first.md":original})

    def test_note_append_partial_payload_failure_never_reports_success(self):
        notes = self.home / "notes"
        notes.mkdir()
        original = b"# Fixture\nExisting body.\n"
        for filename in ("first.md", "second.md"):
            (notes / filename).write_bytes(original)
        bindir = self.home / "bin"
        bindir.mkdir()
        marker = self.home / "append-read-failed"
        fixture = bindir / "cat"
        fixture.write_text("#!" + sys.executable + "\n" + '''import os,pathlib,sys
a=sys.argv[1:]
if len(a)==1 and pathlib.Path(a[0]).name=='note.append':
 pathlib.Path(''' + repr(str(marker)) + ''').write_text('injected')
 os.write(1,pathlib.Path(a[0]).read_bytes()[:7])
 sys.exit(1)
os.execv(''' + repr(shutil.which("cat")) + ''', ['cat']+a)
''')
        fixture.chmod(0o755)
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        payload = "Private full payload must never appear in the failure receipt."
        result = self.provider("notes", call(1, "notes_append", name="second.md", text=payload))[1]["result"]
        self.assertTrue(marker.exists(), "the payload copy fault must actually execute")
        self.assertEqual((notes / "second.md").read_bytes(), original, "failed staging leaves the whole original intact")
        self.assertNotIn(payload.encode(), (notes / "second.md").read_bytes())
        self.assertEqual((notes / "first.md").read_bytes(), original, "a partial write must not touch another note")
        self.assertTrue(result["isError"], "a partial payload copy must never report success")
        self.assertNotIn("effect", result.get("structuredContent", {}))
        self.assertIn("nothing was written", json.dumps(result))
        self.assertNotIn(payload, json.dumps(result))

    def test_missing_zone_file_accepts_only_native_utc_without_dst(self):
        spec = importlib.util.spec_from_file_location("reminders", REPO / "lib/reminders.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        with patch.dict(os.environ, {}, clear=True), patch.object(helper.Path, "open", side_effect=FileNotFoundError):
            for names in (("UTC", "UTC"), ("GMT", "GMT")):
                with patch.object(helper, "time", SimpleNamespace(timezone=0, altzone=0, daylight=0, tzname=names)):
                    self.assertEqual(helper.problem("209901011000"), "")
                    self.assertEqual(helper.local_zone().utcoffset(None), dt.timedelta(0))
            for settings in ({"timezone":21600, "altzone":18000, "daylight":1, "tzname":("CST","CDT")},
                             {"timezone":0, "altzone":-3600, "daylight":1, "tzname":("GMT","BST")},
                             {"timezone":0, "altzone":0, "daylight":0, "tzname":("unknown","unknown")}):
                with patch.object(helper, "time", SimpleNamespace(**settings)):
                    self.assertIn("could not be verified", helper.problem("209901011000"))
        with patch.dict(os.environ, {}, clear=True), patch.object(helper.Path, "open", side_effect=PermissionError), \
                patch.object(helper, "time", SimpleNamespace(timezone=0, altzone=0, daylight=0, tzname=("UTC","UTC"))):
            self.assertIn("could not be verified", helper.problem("209901011000"))

    def test_legacy_reminder_uid_stays_exact_through_done_restore_and_snooze(self):
        calendar = self.home / "calendar"
        calendar.mkdir()
        identity = "spark-shell-fixture@legacy-host"
        event = calendar / "legacy.ics"
        original = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:" + identity +
                    "\r\nDTSTART:20990101T100000\r\nSUMMARY:Legacy fixture\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n").encode()
        event.write_bytes(original)
        for tool, operation in (("reminders_done", "done"), ("reminders_restore", "restored"), ("reminders_snooze", "rescheduled")):
            result = self.provider("reminders", call(1, tool, name=identity))
            effect = result[1]["result"]["structuredContent"]["effect"]
            self.assertEqual((effect["id"], effect["operation"]), (identity, operation))
            if operation == "done":
                self.assertFalse(event.exists())
                self.assertEqual((calendar / "done" / event.name).read_bytes(), original)
            elif operation == "restored":
                self.assertEqual(event.read_bytes(), original)
        self.assertIn("UID:" + identity + "\n", event.read_text())
        self.assertNotIn("DTSTART:20990101T100000", event.read_text())

    def test_reminder_time_verifier_failure_never_writes(self):
        bindir = self.home / "bin"
        bindir.mkdir()
        # A broken/missing Python helper cannot be mistaken for verification.
        executable = bindir / "python3"
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        words = "2099-01-01 10:00 Fixture"
        result = self.provider("reminders", call(2, "reminders_add", words=words))
        self.assertTrue(result[2]["result"]["isError"])
        self.assertFalse(list((self.home / "calendar").glob("*.ics")))

        executable.write_text("#!" + sys.executable + "\n" + '''import os,sys
if sys.argv[-1] == '--uid': print('fixture-host')
else: os.execv(sys.executable, [sys.executable]+sys.argv[1:])
''')
        result = self.provider("reminders", call(1, "reminders_add", words=words))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertIn("identity", result[1]["result"]["content"][0]["text"])
        self.assertFalse(list((self.home / "calendar").glob("*.ics")))

    def test_local_time_gaps_folds_and_zone_suffixes_ask_without_writing(self):
        self.env["TZ"] = "America/Chicago"
        year = max(2099, dt.datetime.now().year + 1)
        sunday = lambda month: 1 + (6 - dt.date(year, month, 1).weekday()) % 7
        words = [f"{year}-03-{sunday(3) + 7:02d} 02:30 gap fixture",
                 f"{year}-11-{sunday(11):02d} 01:30 fold fixture",
                 f"{year}-01-10 10:00 UTC zone fixture"]
        for text in words:
            result = self.provider("reminders", call(2, "reminders_add", words=text))
            self.assertTrue(result[2]["result"]["isError"], text)
            self.assertNotIn("ask-2", result, "a time that exists but cannot be kept is refused with its reason, not asked for")
            self.assertFalse(list((self.home / "calendar").glob("*.ics")))
        result = self.provider("reminders", call(1, "reminders_add", words=f"{year}-01-10 10:00 valid fixture"))
        self.assertFalse(result[1]["result"]["isError"])
        self.assertEqual(len(list((self.home / "calendar").glob("*.ics"))), 1)

    def test_spoken_reminder_timing_preserves_requested_time_and_title(self):
        tomorrow = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).strftime("%Y-%m-%d")
        for phrase, minute in (("tomorrow at 10:00 to review the checklist", "10:00"), ("Remind me tomorrow at 10:30 to review the checklist", "10:30")):
            result = self.provider("reminders", call(1, "reminders_add", words=phrase))
            effect = result[1]["result"]["structuredContent"]["effect"]
            self.assertEqual((effect["localTime"], effect["title"]), (f"{tomorrow} {minute}", "review the checklist"), phrase)
        saved = [p.read_text() for p in (self.home / "calendar").glob("*.ics")]
        self.assertEqual(len(saved), 2)
        for text in saved:
            self.assertIn("DTSTART:" + tomorrow.replace("-", "") + "T10", text)
            self.assertIn("SUMMARY:review the checklist\n", text)
        # the same words at the same minute again: refused with the one that exists, so a retry makes no second (#111)
        result = self.provider("reminders", call(2, "reminders_add", words="tomorrow at 10:00 to review the checklist"))
        self.assertTrue(result[2]["result"]["isError"])
        self.assertEqual(result[2]["result"]["content"][0]["text"], "tomorrow 10:00 review the checklist is a reminder already")
        self.assertEqual(len(list((self.home / "calendar").glob("*.ics"))), 2)
        # words with no time: one question over the wire (elicitation, the field when); cancelled, nothing is written
        answer = {"jsonrpc": "2.0", "id": "ask-3", "result": {"action": "cancel"}}
        result = self.provider("reminders", call(3, "reminders_add", words="Remind me to review the checklist"), answer)
        self.assertEqual(result["ask-3"]["method"], "elicitation/create")
        self.assertEqual(result["ask-3"]["params"]["message"], "When")
        self.assertEqual(result["ask-3"]["params"]["requestedSchema"]["required"], ["when"])
        self.assertTrue(result[3]["result"]["isError"])
        self.assertEqual(result[3]["result"]["content"][0]["text"], "not done: no time given")
        self.assertEqual(len(list((self.home / "calendar").glob("*.ics"))), 2)
        # answered, the time goes in front and the title is what the person asked to be reminded of
        answer = {"jsonrpc": "2.0", "id": "ask-4", "result": {"action": "accept", "content": {"when": "tomorrow 10:45"}}}
        result = self.provider("reminders", call(4, "reminders_add", words="Remind me to review the checklist"), answer)
        effect = result[4]["result"]["structuredContent"]["effect"]
        self.assertEqual((effect["localTime"], effect["title"]), (f"{tomorrow} 10:45", "review the checklist"))
        self.assertEqual(len(list((self.home / "calendar").glob("*.ics"))), 3)

    def desktop_fixture(self):
        bindir = self.home / "bin"
        bindir.mkdir()
        (bindir / "uname").write_text("#!/bin/sh\ncase $1 in -m) echo x86_64 ;; *) echo Linux ;; esac\n")
        (bindir / "uname").chmod(0o755)
        self.env.update(PATH=str(bindir) + os.pathsep + self.env["PATH"], SWAYSOCK=str(self.home / "sway.sock"))
        config = self.home / "config" / "spark-shell"
        config.mkdir(parents=True)
        (config / "config").write_text("DESKTOP=sway\nTHEME=none\n")
        return bindir

    def sound_fixture(self):
        bindir = self.desktop_fixture()
        fixture = bindir / "wpctl"
        fixture.write_text("#!" + sys.executable + "\n" + '''import json,os,pathlib,sys
p=pathlib.Path(os.environ['HOME'])/'sound.json'; s=json.loads(p.read_text()); a=sys.argv[1:]
if a[0]=='status': print('Sinks:\\n * 10. Fixture speaker [vol: 0.70]\\nSources:\\n * 20. Fixture mic [vol: 0.70]\\nStreams:')
elif a[0]=='inspect':
 if s.get('serial',a[1]): print('object.serial = \"'+str(s.get('serial',a[1]))+'\"')
elif a[0]=='get-volume': print('Volume: '+str(s['level']/100)+(' [MUTED]' if s['muted'] else ''))
elif a[0] in ('set-volume','set-mute'):
 if s.get('fail'): sys.exit(1)
 if s.get('noop'): sys.exit(0)
 s['lastTarget']=a[-2]
 if a[0]=='set-volume': s['level']=int(a[-1].rstrip('%'))-s.get('round',0)
 else: s['muted']=a[-1]=='1'
 p.write_text(json.dumps(s))
else: sys.exit(1)
''')
        fixture.chmod(0o755)
        state = self.home / "sound.json"
        state.write_text(json.dumps({"level":70, "muted":False}))
        return state

    def test_audio_selection_rejects_ambiguity_noop_and_external_undo(self):
        bins = self.desktop_fixture()
        state = self.home / "selection.json"
        state.write_text(json.dumps({"default":"10"}))
        program = bins / "wpctl"
        program.write_text("#!" + sys.executable + "\n" + """import json,os,pathlib,sys
p=pathlib.Path(os.environ['HOME'])/'selection.json'; s=json.loads(p.read_text()); a=sys.argv[1:]
if a[0]=='status':
 print('Sinks:')
 for i,n in [('10','Speaker'),('11','USB Headset'),('12','USB Headset')]:
  print((' * ' if i==s['default'] else '   ')+i+'. '+n+' [vol: 0.70]')
 print('Sources:\\nStreams:')
elif a[0]=='inspect': print('object.serial = "'+a[1]+'00"')
elif a[0]=='set-default':
 if not s.get('noop'): s['default']=a[1]; p.write_text(json.dumps(s))
elif a[0]=='get-volume': print('Volume: 0.70')
else: sys.exit(1)
""")
        program.chmod(0o700)
        result = self.provider("output", call(1, "output_use", name="USB Headset"))
        self.assertTrue(result[1].get("error") or result[1]["result"]["isError"])
        self.assertEqual(json.loads(state.read_text())["default"], "10")
        changed = self.provider("output", call(1, "output_use", name="id:11"))[1]["result"]
        self.assertFalse(changed.get("isError"), changed)
        self.assertEqual(json.loads(state.read_text())["default"], "11")
        undo = changed["structuredContent"]["undo"]
        restored = self.provider("output", call(1, undo["name"], **undo["arguments"]))[1]["result"]
        self.assertFalse(restored.get("isError"), restored)
        self.assertEqual(json.loads(state.read_text())["default"], "10")
        state.write_text(json.dumps({"default":"12"}))
        refused = self.provider("output", call(1, undo["name"], **undo["arguments"]))[1]["result"]
        self.assertTrue(refused["isError"])
        self.assertEqual(json.loads(state.read_text())["default"], "12")
        state.write_text(json.dumps({"default":"10", "noop":True}))
        result = self.provider("output", call(1, "output_use", name="id:11"))[1]["result"]
        self.assertTrue(result["isError"])

    def test_sound_reports_native_state_and_backend_failure(self):
        state = self.sound_fixture()
        result = self.provider("output", call(1, "output_volume", volume=30), call(2, "output_mute"))
        first, second = [result[n]["result"]["structuredContent"] for n in (1, 2)]
        self.assertEqual(first["effect"]["level"], 30)
        self.assertEqual(first["undo"]["name"], "output_restore")
        self.assertTrue(second["effect"]["muted"])
        state.write_text(json.dumps({"level":30, "muted":True, "fail":True}))
        result = self.provider("output", call(1, "output_volume", volume=50))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertEqual(json.loads(state.read_text())["level"], 30)
        state.write_text(json.dumps({"level":30, "muted":False, "noop":True}))
        result = self.provider("output", call(1, "output_volume", volume=50))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertIn("volume is 30%", result[1]["result"]["content"][0]["text"])
        self.assertEqual(json.loads(state.read_text())["level"], 30)
        state.write_text(json.dumps({"level":30, "muted":False, "round":1}))
        result = self.provider("output", call(1, "output_volume", volume=50))
        self.assertEqual(result[1]["result"]["structuredContent"]["effect"]["level"], 49)
        self.assertIn("49%", result[1]["result"]["structuredContent"]["receipt"])

    def test_sound_relative_change_uses_native_level_and_exact_undo(self):
        state = self.sound_fixture()
        tools = self.provider("output", rpc(1, "tools/list"))[1]["result"]["tools"]
        relative = next(t for t in tools if t["name"] == "output_adjust")
        self.assertEqual(relative["inputSchema"]["properties"]["delta"], {"type":"integer", "minimum":-100, "maximum":100})
        self.assertFalse(relative["annotations"]["idempotentHint"])
        result = self.provider("output", call(1, "output_adjust", delta=-20))
        content = result[1]["result"]["structuredContent"]
        self.assertEqual(content["effect"]["level"], 50)
        self.assertEqual(json.loads(state.read_text())["level"], 50)
        self.assertEqual(content["undo"]["name"], "output_restore")
        undo = content["undo"]
        self.provider("output", call(1, undo["name"], **undo["arguments"]))
        self.assertEqual(json.loads(state.read_text())["level"], 70)
        # Another client changed the volume; the next change reads it afresh.
        state.write_text(json.dumps({"level":35, "muted":False}))
        result = self.provider("output", call(1, "output_adjust", delta=10))
        self.assertEqual(result[1]["result"]["structuredContent"]["effect"]["level"], 45)
        result = self.provider("microphone", call(1, "microphone_adjust", delta=-20))
        self.assertEqual(result[1]["result"]["structuredContent"]["effect"]["level"], 25)
        self.assertEqual(json.loads(state.read_text())["lastTarget"], "20")
        for invalid in (101, -101, 1.5, "-20"):
            result = self.provider("output", call(1, "output_adjust", delta=invalid))
            self.assertEqual(result[1]["error"]["code"], -32602)
        self.assertEqual(json.loads(state.read_text())["level"], 25)
        result = self.provider("output", call(1, "output_adjust", delta=-100), call(2, "output_adjust", delta=100))
        self.assertEqual([result[n]["result"]["structuredContent"]["effect"]["level"] for n in (1, 2)], [0, 100])
        state.write_text(json.dumps({"level":70, "muted":False, "noop":True}))
        result = self.provider("output", call(1, "output_adjust", delta=-20))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertEqual(json.loads(state.read_text())["level"], 70)
        state.write_text(json.dumps({"level":70, "muted":False}))
        cli = subprocess.run(["sh", str(PROGRAM), "panel", "output", "adjust", "-20"], env=self.env,
                             text=True, capture_output=True, timeout=15)
        self.assertEqual((cli.returncode, cli.stdout.strip()), (0, "output volume 50%"))
        cli = subprocess.run(["sh", str(PROGRAM), "panel", "undo", "all"], env=self.env,
                             text=True, capture_output=True, timeout=15)
        self.assertEqual(cli.returncode, 0)
        self.assertEqual(json.loads(state.read_text())["level"], 70)

    def test_windows_use_container_ids_and_confirm_native_outcomes(self):
        bindir = self.desktop_fixture()
        fixture = bindir / "swaymsg"
        fixture.write_text("#!" + sys.executable + "\n" + '''import json,os,pathlib,re,sys
p=pathlib.Path(os.environ['HOME'])/'windows.json'; s=json.loads(p.read_text()); a=sys.argv[1:]
if a==['-t','get_tree']: print(json.dumps({'type':'root','nodes':[{'type':'output','name':'DP-1','nodes':[{'type':'workspace','name':'1','num':1,'focused':True,'nodes':s['nodes']}]}]}))
elif a==['-t','get_version']: print('{}')
elif a and a[0]=='--':
 m=re.fullmatch(r'\\[con_id=(\\d+)\\] (kill|focus)',a[1])
 if not m: print('[{"success":true}]'); sys.exit(0)
 if not s.get('decline'):
  if m[2]=='kill': s['nodes']=[n for n in s['nodes'] if n['id']!=int(m[1])]
  else:
   for n in s['nodes']: n['focused']=n['id']==int(m[1])
  p.write_text(json.dumps(s))
 print('[{"success":true}]')
else: print('[]')
''')
        fixture.chmod(0o755)
        state = self.home / "windows.json"
        state.write_text(json.dumps({"nodes":[{"id":i,"pid":i,"type":"con","app_id":"fixture","name":"Same title","focused":False} for i in (101,102)]}))
        # one row a window, close behind it by the same container ID (#144)
        rows = [r for r in self.rows("window") if r["tool"] and r["tool"]["name"] == "window_focus"]
        self.assertEqual({r["tool"]["arguments"]["name"] for r in rows}, {"101", "102"})
        self.assertEqual([[m["name"], m["arguments"]["name"]] for r in rows for m in r["more"] if m["name"] == "window_close"], [["window_close", r["tool"]["arguments"]["name"]] for r in rows])
        self.assertFalse([r for r in self.rows("window") if r["tool"] and r["tool"]["name"] == "window_close"])
        result = self.provider("window", call(1,"window_close",name="fixture"), call(2,"window_focus",name="102"))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertEqual(result[2]["result"]["structuredContent"]["effect"]["id"], "102")
        self.assertTrue(next(n for n in json.loads(state.read_text())["nodes"] if n["id"]==102)["focused"])
        data=json.loads(state.read_text()); data["decline"]=True; state.write_text(json.dumps(data))
        result=self.provider("window",call(1,"window_close",name="102"))
        self.assertTrue(result[1]["result"]["isError"])
        data["decline"]=False; state.write_text(json.dumps(data))
        result=self.provider("window",call(1,"window_close",name="102"),call(2,"window_close",name="102"))
        self.assertFalse(result[1]["result"]["isError"])
        self.assertTrue(result[2]["result"]["isError"])
        self.assertEqual([n["id"] for n in json.loads(state.read_text())["nodes"]],[101])
        cli = subprocess.run(["sh", str(PROGRAM), "panel", "window", "close", "missing"], env=self.env,
                             text=True, capture_output=True, timeout=15)
        self.assertEqual(cli.returncode, 1)
        self.assertIn("no unique window", cli.stdout)

    def test_layout_without_a_window_is_not_reported_as_opened(self):
        bindir = self.desktop_fixture()
        layouts = self.home / "config" / "spark-shell" / "layouts"
        layouts.mkdir()
        (layouts / "fixture").write_text(json.dumps({"words":"fixture-app", "main":{"app":"fixture-app"}, "side":[]}))
        apps = self.home / "data" / "applications"
        apps.mkdir(parents=True)
        (apps / "fixture-app.desktop").write_text("[Desktop Entry]\nType=Application\nName=fixture-app\nExec=fixture-app\n")
        (bindir / "fixture-app").write_text("#!/bin/sh\nexit 1\n")
        (bindir / "fixture-app").chmod(0o755)
        (bindir / "pgrep").write_text("#!/bin/sh\nexit 1\n")
        (bindir / "pgrep").chmod(0o755)
        fixture = bindir / "swaymsg"
        fixture.write_text("#!/bin/sh\n" + '''case "$*" in
  '-t get_version') echo '{}' ;;
  '-t get_tree') echo '{"type":"root","nodes":[{"type":"workspace","num":1,"nodes":[]}]}' ;;
  '-t get_outputs') echo '[{"name":"HEADLESS-1","active":true,"rect":{"width":1920,"height":1080,"x":0}}]' ;;
  '-t get_workspaces') echo '[]' ;;
  *) echo '[{"success":true}]' ;;
esac
''')
        fixture.chmod(0o755)
        self.env["XDG_DATA_DIRS"] = str(self.home / "empty-data")
        result = self.provider("layout", call(1, "layout_open", name="fixture"))
        self.assertTrue(result[1]["result"]["isError"])
        self.assertNotIn("opened", result[1]["result"].get("structuredContent", {}))
        self.assertIn("no window", result[1]["result"]["content"][0]["text"])


class PlanHandling(unittest.TestCase):
    """The terminal caller holds a whole proposal before any execution."""

    def native_plan(self, steps, words, duplicate=False, stale=False, empty=False):
        vpn = 'vpn:' + 'a' * 32 + ':' + 'b' * 64
        policy, rule = 'firewall:' + 'c' * 64, 'd' * 32
        with tempfile.TemporaryDirectory(prefix='native-plan-') as directory:
            home = Path(directory)
            (home/'reply.json').write_text(json.dumps({'steps': steps}))
            model = home/'model'
            model.write_text('#!/bin/sh\ncat "$HOME/reply.json"\n')
            model.chmod(0o700)
            # Real public contracts, simulated native readback. No authority
            # endpoint, agent or mutation backend exists in this fixture.
            native = home/'native.py'
            native.write_text('''import json,os,sys
from pathlib import Path
sys.path.insert(0,os.environ['REAL_REPO']+'/lib')
value=json.load(sys.stdin)
if sys.argv[1]=='vpn':
 assert set(value)=={'action','target','value'} and value['action']=='check' and value['target'] is None
 tool,args=value['value']['name'],value['value']['arguments']
 from vpn_contract import normalize
else:
 assert sys.argv[1]=='check'
 tool,args=sys.argv[2],value
 from firewall_contract import normalize
normalize(tool,args)
with (Path(os.environ['HOME'])/'checks').open('a') as log: log.write(json.dumps({'name':tool,'arguments':args})+'\\n')
if os.environ['EMPTY_PREFLIGHT']=='1': sys.exit(0)
print(json.dumps({'status':'failed','receipt':'native selection is stale'} if os.environ['STALE']=='1' and tool.startswith('firewall_') else {'valid':True}))
''')
            (home/'lib').mkdir()
            (home/'lib/firewall_service.py').symlink_to(native)
            for name in ('vpn_contract.py', 'firewall_contract.py'):
                (home/'lib'/name).symlink_to(REPO/'lib'/name)
            env = dict(os.environ, HOME=str(home), REAL_REPO=str(REPO), VPN=vpn, POLICY=policy, RULE=rule,
                       WORDS=words, DUPLICATE=str(int(duplicate)), STALE=str(int(stale)), EMPTY_PREFLIGHT=str(int(empty)))
            script = r'''
set -eu
. "$REAL_REPO/src/rows.sh"
. "$REAL_REPO/src/ask.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
TMP=$HOME; REPO=$HOME; spark=$HOME/model; OS=Linux; US=$(printf '\037'); TAB=$(printf '\t'); PANEL_CROSS='!'
scrub_text() { cat; }
cut_chars() { cut -c "1-$1"; }
panel_facts() { :; }
accounts_ai() { echo act; }
provide_person_ok() { return 1; }
wifi_session_refresh() { :; }
vpn_session_refresh() { echo refreshed > "$HOME/observer"; }
vpn_request() { python3 -B -I "$HOME/native.py" vpn; }
panel_brief_sections() { echo 'vpn firewall'; }
PROVIDE_TOOLS='vpn_dns firewall_rule firewall_remove_rule'
want_name_rows() {
    printf 'vpn_dns\t%s\tOffice\tprofile\n' "$VPN"
    [ "$DUPLICATE" != 1 ] || printf 'vpn_dns\t%s\toffice\tprofile\n' "vpn:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
    for tool in firewall_rule firewall_remove_rule; do
        printf '%s\t%s\tmanaged firewall\ttarget\n' "$tool" "$POLICY"
        printf '%s\t%s\tinput accept tcp / port 22\trule\t%s\n' "$tool" "$RULE" "$POLICY"
        [ "$DUPLICATE" != 1 ] || printf '%s\t%s\tinput accept tcp / port 22\trule\t%s\n' "$tool" eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee "$POLICY"
    done
    printf 'firewall_rule\tnew\tadd rule\trule\t%s\n' "$POLICY"
}
: > "$TMP/plan"
want_steps "$WORDS"
cat "$TMP/plan"
'''
            result = subprocess.run(['sh', '-c', script], env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((home/'observer').exists())
            checked = [json.loads(line) for line in (home/'checks').read_text().splitlines()] if (home/'checks').exists() else []
            return [row.split('\x1f') for row in result.stdout.splitlines()], checked

    def test_native_terminal_preflight_preserves_complete_arguments(self):
        vpn = 'vpn:' + 'a' * 32 + ':' + 'b' * 64
        policy, rule = 'firewall:' + 'c' * 64, 'd' * 32
        steps = [dict(name='vpn_dns', arguments=dict(profile=vpn, family='ipv6', servers='2001:db8::53')),
                 dict(name='firewall_rule', arguments=dict(target=policy, rule=rule, direction='input',
                     verdict='accept', protocol='tcp', port=22, interface='--yes'))]
        plan, checks = self.native_plan(steps, 'change ' + vpn + ' and firewall rule ' + rule)
        self.assertEqual(checks, steps)
        self.assertEqual([row[0] for row in plan], ['step', 'step'])
        self.assertEqual([json.loads(row[6]) for row in plan], [step['arguments'] for step in steps])

    def test_a_stale_native_step_holds_the_entire_terminal_plan(self):
        steps = [dict(name='vpn_dns', arguments=dict(profile='vpn:' + 'a'*32 + ':' + 'b'*64, family='ipv4', servers='auto')),
                 dict(name='firewall_remove_rule', arguments=dict(target='firewall:' + 'c'*64, rule='d'*32))]
        plan, checks = self.native_plan(steps, 'remove firewall rule ' + 'd'*32, stale=True)
        self.assertEqual(checks, steps)
        self.assertFalse(any(row[0] == 'step' for row in plan))
        self.assertIn('native selection is stale', str(plan))

    def test_missing_native_preflight_readback_has_an_explicit_refusal(self):
        step = dict(name='firewall_remove_rule', arguments=dict(target='firewall:' + 'c'*64, rule='d'*32))
        plan, _ = self.native_plan([step], 'remove firewall rule ' + 'd'*32, empty=True)
        self.assertFalse(any(row[0] == 'step' for row in plan))
        self.assertIn('native proposal could not be validated', str(plan))

    def test_duplicate_native_labels_cannot_choose_a_profile_or_firewall_rule(self):
        for step, words, expected in (
            (dict(name='vpn_dns', arguments=dict(profile='vpn:' + 'a'*32 + ':' + 'b'*64, family='ipv4', servers='auto')),
             'change office DNS', 'which vpn profile'),
            (dict(name='firewall_remove_rule', arguments=dict(target='firewall:' + 'c'*64, rule='d'*32)),
             'remove firewall input accept tcp port 22', 'which firewall rule')):
            with self.subTest(tool=step['name']):
                plan, checks = self.native_plan([step], words, duplicate=True)
                self.assertEqual(checks, [step])
                self.assertFalse(any(row[0] == 'step' for row in plan))
                self.assertIn(expected, str(plan))

    def test_a_native_looking_rule_label_cannot_redirect_an_explicit_selection_to_new(self):
        step = dict(name='firewall_rule', arguments=dict(target='firewall:' + 'c'*64, rule='new', direction='input',
                    verdict='accept', protocol='tcp', port=22, interface=''))
        plan, _ = self.native_plan([step], 'change firewall rule ' + 'f'*32)
        self.assertFalse(any(row[0] == 'step' for row in plan))
        self.assertIn('which firewall rule', str(plan))

    def test_new_firewall_rule_keeps_its_complete_predicates_without_selecting_an_existing_rule(self):
        step = dict(name='firewall_rule', arguments=dict(target='firewall:' + 'c'*64, rule='new', direction='input',
                    verdict='accept', protocol='tcp', port=22, interface=''))
        plan, checked = self.native_plan([step], 'allow firewall tcp port 22', duplicate=True)
        self.assertEqual(checked, [step])
        self.assertEqual([row[0] for row in plan], ['step'])
        self.assertEqual(json.loads(plan[0][6]), step['arguments'])

    def test_unsolicited_firewall_proposal_never_prompts_for_native_preflight(self):
        step = dict(name='firewall_remove_rule', arguments=dict(target='firewall:' + 'c'*64, rule='d'*32))
        plan, checks = self.native_plan([step], 'change the volume')
        self.assertEqual(checks, [])
        self.assertFalse(any(row[0] == 'step' for row in plan))
        self.assertIn('open firewall status', str(plan))

    def plan(self, reply, known_refused=False, use_entry=False, words="the synthetic request"):
        with tempfile.TemporaryDirectory(prefix="plan-handling-") as directory:
            home = Path(directory)
            (home / "reply.json").write_text(json.dumps(reply))
            model = home / "model"
            model.write_text('#!/bin/sh\ncase $1 in help) echo " spark steps <words>" ;; *) cat "$HOME/reply.json" ;; esac\n')
            model.chmod(0o700)
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"),
                       XDG_STATE_HOME=str(home / "state"), XDG_DATA_HOME=str(home / "data"),
                       XDG_CACHE_HOME=str(home / "cache"), KNOWN_REFUSED=str(int(known_refused)), USE_ENTRY=str(int(use_entry)), REQUEST_WORDS=words)
            script = r'''
set -eu
. "$1/src/ask.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
TMP=$HOME; spark=$HOME/model; TAB=$(printf '\t'); PANEL_CROSS='!'
scrub_text() { cat; }
cut_chars() { cut -c "1-$1"; }
panel_facts() { echo 'synthetic desktop'; }
action_tool() { return 1; }
want_tools() { printf '%s\n' '{"tools":[{"name":"microphone_mute"},{"name":"output_volume","inputSchema":{"properties":{"entry":{"type":"string","format":"password"},"alternative":{"type":"string","anyOf":[{"type":"string","format":"password"}]}}}},{"name":"output_use"},{"name":"microphone_use"},{"name":"apps_open"},{"name":"window_focus"}]}'; }
tool_args_bad() { :; }
want_name_rows() { printf 'output_use\tUSB Headset A\noutput_use\tUSB Headset B\nmicrophone_use\tUSB Mic A\nmicrophone_use\tUSB Mic B\napps_open\tEditor A\napps_open\tEditor B\nwindow_focus\t101\tEditor\nwindow_focus\t202\tEditor\n'; }
spark_bin() { echo "$HOME/model"; }
accounts_ai() { echo act; }
want_names_app() { echo 'Editor A'; }
layout_words_full() { echo false; }
layout_words_ws() { :; }
SND=fixture

tool_spec() {
    _te=''; _tp=''
    case $1 in
        microphone_mute) _ts=microphone; _ta=mute ;;
        output_volume) _ts=output; _ta=volume; _tp=volume ;;
        output_use) _ts=output; _ta=use; _tp=name ;;
        microphone_use) _ts=microphone; _ta=use; _tp=name ;;
        apps_open) _ts=apps; _ta=open; _tp=name ;;
        window_focus) _ts=window; _ta=focus; _tp=name ;;
        *) return 1 ;;
    esac
}
panel_gate() {
    if [ "$KNOWN_REFUSED" = 1 ] && [ "$1:$2" = output:use ]; then echo 'output is owned by the sound configuration'; return 1; fi
    case $1:$2 in
        microphone:use) case $3 in 'USB Mic A'|'USB Mic B') printf '%s\n' "$3" ;; *) echo 'target is not in the list'; return 1 ;; esac ;;
        apps:open) case $3 in 'Editor A'|'Editor B') printf '%s\n' "$3" ;; *) echo 'target is not in the list'; return 1 ;; esac ;;
        window:focus) case $3 in 101|202) printf '%s\n' "$3" ;; *) echo 'target is not in the list'; return 1 ;; esac ;;
        output:use) case ${3:-} in 'USB Headset A'|'USB Headset B') printf '%s\n' "$3" ;; *) echo 'target is not in the list'; return 1 ;; esac ;;
        output:volume) case ${3:-} in 20) echo 20 ;; *) echo 'volume is outside its range'; return 1 ;; esac ;;
        microphone:mute) echo '' ;;
    esac
}
: > "$TMP/plan"
if [ "$USE_ENTRY" = 1 ]; then want_plan 'open Editor A and mute the microphone'; else want_steps "$REQUEST_WORDS"; fi
cat "$TMP/plan"
'''
            result = subprocess.run(["sh", "-c", script, "plan-test", str(REPO)], env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            return [line.split("\x1f") for line in result.stdout.splitlines()]

    def test_model_credentials_refuse_the_whole_plan_without_echoing_them(self):
        for field in ('password', 'passphrase', 'psk', 'token', 'secret', 'pin', 'code', 'entry', 'alternative'):
            with self.subTest(field=field):
                reply = dict(answer='synthetic-sensitive-value', refused=['synthetic-sensitive-value'], steps=[
                    dict(name='microphone_mute', arguments={}),
                    dict(name='output_volume', arguments={'volume': 20, field: 'synthetic-sensitive-value'},
                         line='synthetic-sensitive-value')])
                plan = self.plan(reply)
                self.assertEqual([row[0] for row in plan], ['no'])
                self.assertIn('secure input', str(plan))
                self.assertNotIn('synthetic-sensitive-value', str(plan))

    def test_nested_model_credentials_are_not_displayed_before_argument_validation(self):
        for value in ({'password': 'synthetic-sensitive-value'}, [{'entry': {'token': 'synthetic-sensitive-value'}}],
                      '{"password":"synthetic-sensitive-value"}'):
            reply = dict(refused=['synthetic-sensitive-value'], steps=[
                dict(name='output_volume', arguments={'volume': 20, 'options': value})])
            plan = self.plan(reply)
            self.assertIn('secure input', str(plan))
            self.assertNotIn('synthetic-sensitive-value', str(plan))

    def test_target_facts_keep_active_devices_and_window_labels(self):
        with tempfile.TemporaryDirectory(prefix="target-facts-") as directory:
            script = r"""
set -eu
. "$1/src/rows.sh"
. "$1/src/ask.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
TMP=$2; TAB=$(printf '\t'); PANEL_DOT=dot; PANEL_RING=ring
panel_brief_sections() { printf 'output\nmicrophone\nwindow\napps\n'; }
panel_apps_known() { echo 'Editor App'; }
snd_choices() {
    case $1 in
        output) printf 'USB Headset A\t1\tid:10\nUSB Headset B\t0\tid:11\n' ;;
        microphone) printf 'Desk Mic A\t1\tid:20\nDesk Mic B\t0\tid:21\n' ;;
    esac
}
panel_rows() {
    case $1 in
        output) printf 'dot\tUSB Headset A\tshow\nring\tUSB Headset B\tuse USB Headset B\n-\tmute\tmute\n' ;;
        microphone) printf 'dot\tDesk Mic A\tshow\nring\tDesk Mic B\tuse Desk Mic B\n' ;;
        window) printf -- '-\tEditor One\tfocus 101\t1|Project Notes\n-\tclose Editor One\tclose 101\n' ;;
    esac
}
want_name_rows > "$TMP/want.names"
cat "$TMP/want.names"
want_names
"""
            result = subprocess.run(["sh", "-c", script, "target-facts", str(REPO), directory],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            for row in ("output_use\tid:10\tUSB Headset A", "output_use\tid:11\tUSB Headset B", "microphone_use\tid:20\tDesk Mic A", "microphone_use\tid:21\tDesk Mic B",
                        "window_focus\t101\tEditor One", "window_move\t101\tEditor One", "window_place\t101\tEditor One",
                        "window_close\t101\tEditor One", "apps_open\tEditor App"):
                self.assertIn(row, result.stdout)
            self.assertIn("window_focus: Editor One / Project Notes (name: 101)", result.stdout)

    def test_a_refused_part_leaves_no_terminal_action(self):
        reply = {"answer": "", "steps": [{"name": "microphone_mute", "arguments": {}}],
                 "refused": ["volume change unavailable"]}
        rows = self.plan(reply)
        self.assertFalse(any(row[0] == "step" for row in rows), rows)
        self.assertTrue(any("volume change unavailable" in str(row) for row in rows), rows)

    def test_connected_workstation_targets_keep_long_ids_labels_and_argument_keys(self):
        with tempfile.TemporaryDirectory(prefix="native-target-facts-") as directory:
            first = "wifi-ap:" + "a" * 32 + ":" + "b" * 64
            second = "wifi-ap:" + "a" * 32 + ":" + "c" * 64
            drive, bluetooth, adapter = "storage:" + "d" * 64, "bt:" + "e" * 64, "bt-adapter:" + "f" * 64
            network = "net:eth0:" + "1" * 64
            vpn = "vpn:" + "a" * 32 + ":" + "d" * 64
            firewall = "firewall:" + "f" * 64
            env = dict(os.environ, VPN=vpn, FIREWALL=firewall, FIRST=first, SECOND=second, DRIVE=drive, BLUETOOTH=bluetooth, ADAPTER=adapter, NETWORK=network)
            script = r'''
set -eu
. "$1/src/rows.sh"
. "$1/src/ask.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
TMP=$2; TAB=$(printf '\t')
panel_brief_sections() { printf 'wifi\nbluetooth\nstorage\nwired\nvpn\nfirewall\n'; }
bar_wired() { echo eth0; }
bar_wireless() { :; }
panel_rows() {
    case $1 in
        wifi) printf -- '-\tCafe\tconnect %s\tnearby|02:00:00:00:00:01\n-\tcafe\tconnect %s\tnearby|02:00:00:00:00:02\n' "$FIRST" "$SECOND" ;;
        bluetooth) printf -- '-\tHeadset\tconnect %s\tUSB adapter\n-\tturn off\tpower off adapter=%s\tUSB adapter\n' "$BLUETOOTH" "$ADAPTER" ;;
        storage) printf -- '-\tDocuments\tmount %s\n' "$DRIVE" ;;
    esac
}
provide_network_rows() { jq -cn --arg id "$NETWORK" '{rows:[{tool:{name:"wired_auto",arguments:{device:$id}}}]}'; }
provide_vpn_rows() { jq -cn --arg id "$VPN" '{rows:[{text:"Office",columns:["wireguard"],tool:{name:"vpn_connect",arguments:{profile:$id}},more:[{name:"vpn_dns",arguments:{profile:$id}}]}]}'; }
provide_firewall_rows() { echo status >> "$TMP/firewall.reads"; jq -cn --arg id "$FIREWALL" '{rows:[{text:"input accept tcp",columns:["port 22"],tool:{name:"firewall_rule",arguments:{target:$id,rule:"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}},more:[{name:"firewall_confirm",arguments:{target:$id}},{name:"firewall_remove_rule",arguments:{target:$id,rule:"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}]}]}'; }
want_name_rows 'change the volume' > "$TMP/unrelated.names"
[ ! -f "$TMP/firewall.reads" ]
want_name_rows firewall > "$TMP/want.names"
[ "$(cat "$TMP/firewall.reads")" = status ]
cat "$TMP/want.names"
want_names
printf '\n'
want_target_question wifi connect "$FIRST" 'connect Cafe'
if want_target_question wifi connect "$FIRST" "connect $FIRST"; then exit 9; fi
# A native-looking discovery label cannot redirect an explicit stale ID,
# even when the model has already substituted the current ID.
printf 'wifi_connect\t%s\t%s\tname\n' "$FIRST" "$SECOND" > "$TMP/want.names"
want_target_question wifi connect "$FIRST" "connect $SECOND"
for action in connect disconnect remove dns wireguard-endpoint openvpn-endpoint; do
    tool=$(printf '%s' "$action" | tr - _)
    printf 'vpn_%s\t%s\tOffice\tprofile\nvpn_%s\t%s\toffice\tprofile\n' "$tool" "$VPN" "$tool" "${VPN}f" > "$TMP/want.names"
    want_target_question vpn "$action" "$VPN" 'use office'
    if want_target_question vpn "$action" "$VPN" "use $VPN"; then exit 9; fi
    want_target_question vpn "$action" "$VPN" "use ${VPN}f"
    want_target_question vpn "$action" 'missing' 'use office'
    printf 'vpn_%s\t%s\t%s\tprofile\n' "$tool" "$VPN" "${VPN}f" > "$TMP/want.names"
    want_target_question vpn "$action" "$VPN" "use ${VPN}f"
done
'''
            result = subprocess.run(["sh", "-c", script, "native-target-facts", str(REPO), directory],
                                    env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            for row in ("wifi_connect\t" + first + "\tCafe / 02:00:00:00:00:01\tname",
                        "wifi_connect\t" + second + "\tcafe / 02:00:00:00:00:02\tname",
                        "bluetooth_connect\t" + bluetooth + "\tHeadset / USB adapter\tname",
                        "bluetooth_power\t" + adapter + "\tUSB adapter\tadapter",
                        "storage_mount\t" + drive + "\tDocuments\tname",
                        "wired_auto\t" + network + "\teth0 IPv4\tdevice",
                        "firewall_rule\t" + firewall + "\tinput accept tcp / port 22\ttarget",
                        "firewall_rule\t" + "a" * 32 + "\tinput accept tcp / port 22\trule\t" + firewall,
                        "vpn_connect\t" + vpn + "\tOffice / wireguard\tprofile",
                        "vpn_dns\t" + vpn + "\tOffice / wireguard\tprofile"):
                self.assertIn(row, result.stdout)
            self.assertIn("eth0 IPv4 (device: " + network + ")", result.stdout)
            self.assertIn("USB adapter (adapter: " + adapter + ")", result.stdout)
            self.assertIn("which network do you mean?", result.stdout)
            self.assertNotIn("firewall_confirm", result.stdout)

    def test_context_keeps_complete_target_groups_with_explicit_omissions(self):
        with tempfile.TemporaryDirectory(prefix="target-context-") as directory:
            home = Path(directory)
            ids = ["wifi-ap:" + "a" * 32 + ":" + c * 64 for c in "bc"]
            rows = ["notes_open\tnote%d.md\tLong unrelated note %s" % (i, "x" * 120) for i in range(30)]
            rows += ["wifi_connect\t" + ident + "\tCafe\tname" for ident in ids]
            (home / "want.names").write_text("\n".join(rows) + "\n")
            script = r'''
set -eu
. "$1/src/ask.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
TMP=$2
panel_facts() { echo "synthetic desktop"; }
cut_chars() { cut -c "1-$1"; }
want_context "$3"
'''
            for words in ["connect Cafe", "connect Cafe " + "x" * 1300, "connect Cafe " + "x" * 1800, "x" * 2000]:
                result = subprocess.run(["sh", "-c", script, "context", str(REPO), directory, words],
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                context = result.stdout.rstrip("\n")
                self.assertLessEqual(len(context) + len(words), 2000)
                count = sum(ident in context for ident in ids)
                self.assertIn(count, (0, 2), context)
                if words == "connect Cafe":
                    self.assertEqual(count, 2, "the named targets take priority over unrelated observations")
                    self.assertIn("omitted", context)
                if count == 0:
                    self.assertNotIn("wifi-ap:", context, "no incomplete native identifier")

    def test_an_unresolved_target_keeps_the_whole_terminal_plan(self):
        reply = {"answer": "", "steps": [{"name": "microphone_mute", "arguments": {}},
                 {"name": "output_use", "arguments": {"name": "USB Headset"}}], "refused": []}
        rows = self.plan(reply)
        self.assertFalse(any(row[0] == "step" for row in rows), rows)
        self.assertTrue(any("which output" in str(row) and "USB Headset A" in str(row)
                            and "USB Headset B" in str(row) for row in rows), rows)

    def test_a_valid_model_name_does_not_settle_an_ambiguous_request(self):
        for tool, name, words, explicit, noun in (
                ("output_use", "USB Headset A", "switch to the USB headset", "use USB Headset A", "output"),
                ("microphone_use", "USB Mic A", "use the USB mic", "use USB Mic A", "microphone"),
                ("apps_open", "Editor A", "open Editor", "open Editor A", "app"),
                ("window_focus", "101", "focus Editor", "focus 101", "window")):
            with self.subTest(tool=tool):
                reply = {"answer":"", "steps":[{"name":"microphone_mute", "arguments":{}},
                         {"name":tool, "arguments":{"name":name}}], "refused":[]}
                rows = self.plan(reply, words="mute the microphone and " + words)
                self.assertFalse(any(row[0] == "step" for row in rows), rows)
                self.assertTrue(any("which " + noun in str(row) for row in rows), rows)
                rows = self.plan(reply, words="mute the microphone and " + explicit)
                self.assertEqual(sum(row[0] == "step" for row in rows), 2, rows)

    def test_every_target_domain_offers_current_choices(self):
        for tool, name, noun, choices in (("microphone_use", "USB Mic", "microphone", ("USB Mic A", "USB Mic B")),
                                          ("apps_open", "Editor", "app", ("Editor A", "Editor B")),
                                          ("window_focus", "Editor", "window", ("Editor (101)", "Editor (202)"))):
            with self.subTest(tool=tool):
                rows = self.plan({"answer":"", "steps":[{"name":"microphone_mute", "arguments":{}},
                                  {"name":tool, "arguments":{"name":name}}], "refused":[]})
                self.assertFalse(any(row[0] == "step" for row in rows), rows)
                self.assertTrue(any("which " + noun in str(row) and all(c in str(row) for c in choices) for row in rows), rows)

    def test_known_target_keeps_the_real_failure_reason(self):
        rows = self.plan({"answer":"", "steps":[{"name":"output_use", "arguments":{"name":"USB Headset A"}}], "refused":[]}, known_refused=True)
        self.assertTrue(any("owned by the sound configuration" in str(row) for row in rows), rows)
        self.assertNotIn("which", str(rows))

    def test_an_app_in_a_compound_request_does_not_bypass_the_planner(self):
        rows = self.plan({"answer":"which Editor?", "steps":[], "refused":[]}, use_entry=True)
        self.assertEqual(rows, [["say", "which Editor?"]])

    def test_a_complete_terminal_plan_keeps_both_changes(self):
        reply = {"answer": "", "steps": [{"name": "microphone_mute", "arguments": {}},
                 {"name": "output_volume", "arguments": {"volume": 20}}], "refused": []}
        self.assertEqual([row[:3] for row in self.plan(reply)], [["step", "microphone", "mute"], ["step", "output", "volume"]])

    def test_a_clarification_cannot_accompany_a_terminal_action(self):
        reply = {"answer": "which output?", "steps": [{"name": "microphone_mute", "arguments": {}}], "refused": []}
        self.assertFalse(any(row[0] == "step" for row in self.plan(reply)))



class Foundation(unittest.TestCase):
    provider = Providers.provider

    @unittest.skipUnless(sys.platform.startswith('linux'), 'polkit and its pkcheck are Linux: the firewall is read there alone')
    def test_firewall_subscription_owns_one_bounded_reader_and_never_reauthenticates(self):
        tree = self.home / 'observer-tree'
        tree.mkdir()
        for entry in REPO.iterdir():
            if entry.name == 'spark-shell':
                shutil.copy2(entry, tree / entry.name)
            elif entry.name not in ('.git', 'lib'):
                (tree / entry.name).symlink_to(entry)
        (tree / 'lib').mkdir()
        for entry in (REPO / 'lib').iterdir():
            if entry.name not in ('firewall_session.py', 'firewall_service.py'):
                (tree / 'lib' / entry.name).symlink_to(entry)
        # Only the native permission boundary is simulated. Provider ingress,
        # subscription ownership, session socket and cache are production code.
        (tree / 'lib/firewall_session.py').write_text('''import os, sys, time
from pathlib import Path
import signal
import subprocess
for owned in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT): signal.signal(owned, signal.SIG_IGN)
signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGHUP, signal.SIGINT})
sys.path.insert(0, os.environ['OBSERVER_LIB'])
import firewall_session as session
def event(value):
    with open(os.environ['OBSERVER_EVENTS'], 'a') as output: output.write(value + '\\n')
def observe(publish, check):
    event('authorized')
    try:
        assert not signal.pthread_sigmask(signal.SIG_BLOCK, set()) & {signal.SIGTERM, signal.SIGHUP, signal.SIGINT}
        subprocess.run([sys.executable, '-I', '-c', 'import signal; assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL'], check=True)
        while Path(os.environ['OBSERVER_WAIT']).exists():
            check(); time.sleep(.03)
        while not Path(os.environ['OBSERVER_END']).exists():
            check()
            publish({'status':'unmanaged','reference':'firewall:'+'a'*64,'policy':{'enabled':False,'inbound':'accept','outbound':'accept','rules':[]},
                'receipt':None,'unresolved':None,'retired':None,'undo_policy':None,'saved_policy':None,'trial_remaining_ms':0,
                'other_tables':0,'other_filter_hooks':0,'scope':'fixture native status',
                'native_owners':{'firewalld':{},'ufw':{},'legacy':{}}})
            time.sleep(.03)
    finally: event('closed')
session.observe = observe
sys.exit(session.main(sys.argv[1:]))
''')
        (tree / 'lib/firewall_service.py').write_text('''import os
with open(os.environ['OBSERVER_EVENTS'], 'a') as output: output.write('unexpected authentication\\n')
raise SystemExit(1)
''')
        events, ended, held = self.home / 'observer.events', self.home / 'observer.end', self.home / 'observer.wait'
        held.touch()
        # polkit's answer with no prompt is yes here: pkcheck is a stand-in, never this machine's
        bins = self.home / 'observer-bin'
        bins.mkdir()
        (bins / 'pkcheck').write_text('#!/bin/sh\nexit 0\n')
        (bins / 'pkcheck').chmod(0o755)
        env = {**self.env, 'PATH': str(bins) + ':' + self.env['PATH'], 'OBSERVER_LIB': str(REPO / 'lib'), 'OBSERVER_EVENTS': str(events),
               'OBSERVER_END': str(ended), 'OBSERVER_WAIT': str(held), 'SPARK_SHELL_PROVIDE_POLL': '.05'}
        def start():
            process = subprocess.Popen(['sh', str(tree / 'spark-shell'), 'provide', 'firewall'],
                env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            messages = queue.Queue()
            reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
            reader.start()
            sequence = 0
            def send(method, **params):
                nonlocal sequence
                sequence += 1
                process.stdin.write(json.dumps(rpc(sequence, method, **params)) + '\n'); process.stdin.flush()
                end = time.monotonic() + 10
                while time.monotonic() < end:
                    value = messages.get(timeout=10)
                    if value.get('id') == sequence:
                        self.assertNotIn('error', value)
                        return value['result']
                self.fail('provider did not answer')
            send('initialize', protocolVersion='2025-06-18', capabilities={}, clientInfo={'name':'test','version':'0'})
            process.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n'); process.stdin.flush()
            return process, reader, send
        def history():
            return events.read_text().splitlines() if events.exists() else []
        def state(send):
            return json.loads(send('resources/read', **uri)['contents'][0]['text'])['state']
        def stop(process, reader):
            if process.poll() is None:
                process.terminate(); process.wait(timeout=10)
            process.stdin.close(); reader.join(timeout=3); process.stdout.close()
        uri = {'uri': 'spark-shell://firewall/rows'}
        process, reader, send = start()
        try:
            send('tools/list'); send('resources/list')
            self.assertEqual(history(), [], 'discovery cannot authenticate')
            send('resources/subscribe', **uri)
            send('resources/subscribe', **uri)
            started = time.monotonic()
            for _ in range(3):
                self.assertEqual(state(send), 'loading\u2026')   # polkit allowed the read with no prompt
            send('resources/unsubscribe', **uri)
            self.assertLess(time.monotonic() - started, 3, 'closing a view must not wait for native credentials')
            self.assertEqual(history(), ['authorized', 'closed'])
            held.unlink()
            send('resources/subscribe', **uri)
            send('resources/subscribe', **uri)
            for _ in range(3):
                self.assertEqual(state(send), 'off')
            self.assertEqual(history(), ['authorized', 'closed', 'authorized'])
            ended.touch()
            limit = time.monotonic() + 3
            while history().count('closed') < 2 and time.monotonic() < limit:
                time.sleep(.03)
            # an ended read stays so until the person's Enter: the last known state, and no new reader
            for _ in range(3):
                self.assertEqual(state(send), 'off, just now')
            send('resources/unsubscribe', **uri)
            ended.unlink()
            send('resources/subscribe', **uri)
            self.assertEqual(state(send), 'off, just now')
            send('resources/unsubscribe', **uri)
            self.assertEqual(history(), ['authorized', 'closed'] * 2, 'an ended read cannot reauthenticate')
        finally:
            stop(process, reader)
        # a new view's reader, and the provider's death closes it
        process, reader, send = start()
        try:
            send('resources/subscribe', **uri)
            self.assertEqual(state(send), 'off')
            process.kill(); process.wait(timeout=5)
            limit = time.monotonic() + 5
            while history() != ['authorized', 'closed'] * 3 and time.monotonic() < limit:
                time.sleep(.05)
            self.assertEqual(history(), ['authorized', 'closed'] * 3, 'provider death closes the native reader')
        finally:
            stop(process, reader)

    def test_home_vpn_discovery_does_not_depend_on_wired_carrier_or_wifi(self):
        script = """ . "$REPO/src/bar.sh"
. "$REPO/src/panel.sh"
. "$REPO/src/semantic.sh"
. "$REPO/src/ask.sh"
dialog_sections
echo legacy
panel_sections
echo planner
panel_brief_sections
"""
        # A restricted PATH makes the absent case independent of the test host.
        tools = self.home / 'tools'
        tools.mkdir()
        for name in ('basename', 'cat', 'dirname', 'grep', 'ls', 'paste'):
            (tools / name).symlink_to(shutil.which(name))
        manager = tools / 'nmcli'
        for wired, wireless in ((True, False), (False, True), (True, True), (False, False)):
            root = self.home / f'sys-{wired}-{wireless}'
            net = root / 'class/net'
            if wireless:
                (net / 'wlan0/wireless').mkdir(parents=True)
            if wired:
                (net / 'eth0/device').mkdir(parents=True)
                (net / 'eth0/type').write_text('1\n')
            for carrier in (('0', '1') if wired else ('',)):
                if wired:
                    (net / 'eth0/carrier').write_text(carrier)
                for nm, lang in product(('missing', 'stopped', 'running'), ('en', 'es', 'pt_BR')):
                    with self.subTest(wired=wired, wireless=wireless, carrier=carrier, nm=nm, lang=lang):
                        manager.unlink(missing_ok=True)
                        if nm != 'missing':
                            # Terse output is untranslated. nmcli exits 8 without a daemon.
                            manager.write_text("""#!/bin/sh
[ "$*" = "-t -f RUNNING general" ] || exit 2
[ "$MANAGER" = running ] || exit 8
echo running
""")
                            manager.chmod(0o755)
                        out = subprocess.run(['sh', '-c', script], executable='/bin/sh',
                            env={**self.env, 'REPO': str(REPO), 'SPARK_SHELL_SYS': str(root), 'OS': 'Linux',
                                 'STATE_DIR': str(self.home), 'DESKTOP': 'sway', 'PATH': str(tools),
                                 'MANAGER': nm, 'LANGUAGE': lang, 'LANG_UI': lang},
                            check=True, capture_output=True, text=True, timeout=5)
                        home, rest = out.stdout.split('legacy\n')
                        panel, planner = rest.split('planner\n')
                        self.assertEqual(home.splitlines().count('vpn'), int(nm == 'running'))
                        self.assertEqual('wired' in home.splitlines(), wired)
                        self.assertEqual('wifi' in home.splitlines(), wireless)
                        for other in (panel, planner):
                            self.assertEqual('vpn' in other.splitlines(), nm == 'running')

    def test_connected_settings_start_without_sway_and_terminal_entry_keeps_native_forms(self):
        script = '''. "$REPO/src/panel.sh"
. "$REPO/src/sections.sh"
. "$REPO/src/home.sh"
. "$REPO/src/semantic.sh"
panel_blocks_here() { :; }
config_load() { :; }; theme_load() { :; }; pm_detect() { :; }; snd_tool() { :; }
cmd_dialog() { printf 'native:%s\\n' "$1"; }
refuse_in() { exit 3; }
if [ "$1" = sections ]; then dialog_sections
else shift; cmd_panel "$@"; fi
'''
        managers = {}
        for name, answer in (('running', 'echo running'), ('stopped', 'echo "Error: NetworkManager is not running." >&2; exit 8')):
            managers[name] = self.home / ('manager-' + name)
            managers[name].mkdir()
            (managers[name] / 'nmcli').write_text('#!/bin/sh\n' + answer + '\n')
            (managers[name] / 'nmcli').chmod(0o755)
        def run(*arguments, os_name='Linux', manager='running'):
            return subprocess.run(['sh', '-c', script, 'fixture', *arguments],
                env={**self.env, 'REPO': str(REPO), 'STATE_DIR': str(self.home / 'state'),
                     'TMP': str(self.home), 'OS': os_name, 'DESKTOP': 'other', 'AI_ACCESS': 'off',
                     'PATH': str(managers[manager]) + ':' + self.env['PATH']},
                capture_output=True, text=True, timeout=5)
        linux = run('sections')
        self.assertEqual(linux.returncode, 0, linux.stderr)
        elsewhere = run('sections', manager='stopped').stdout.splitlines()
        self.assertNotIn('vpn', elsewhere)
        self.assertIn('firewall', elsewhere)
        for section in ('vpn', 'firewall'):
            self.assertIn(section, linux.stdout.splitlines())
            self.assertNotIn(section, run('sections', os_name='Darwin').stdout.splitlines())
            for suffix in ((), ('open',)):
                opened = run('panel', section, *suffix)
                self.assertEqual((opened.returncode, opened.stdout), (0, 'native:' + section + '\n'))
            # A stale one-shot target is never silently replaced by opening a form.
            self.assertEqual(run('panel', section, 'connect', 'old-target').returncode, 3)

    def test_legacy_native_handoff_preserves_the_dialog_opened_app_outcome(self):
        fixture = self.home / 'handoff'
        fixture.mkdir()
        evidence = fixture / 'events'
        dialog = fixture / 'dialog'
        dialog.write_text('#!/bin/sh\nprintf "opened-native-app\\n" >> "$EVIDENCE"\nexit 3\n')
        dialog.chmod(0o755)
        stubs = fixture / 'stubs'
        stubs.write_text('''. "$SOURCE/src/core.sh"
. "$SOURCE/src/home.sh"
. "$SOURCE/src/semantic.sh"
OS=Linux; PANEL_IN=2; PULSE_W=2; BAR_FULL=fixture
PANEL_MARK=''; PANEL_UNMARK=''; PANEL_PROMPT=''; PANEL_SEP=''; PANEL_TICK=''; PANEL_CROSS=''
DIALOG_ATTACH=no; DIALOG_ATTACH_TYPES=''; DIALOG_MODEL=no; DIALOG_TALK=no
config_load() { :; }; pm_detect() { :; }; theme_load() { :; }; snd_tool() { :; }
wifi_session_refresh() { :; }; wifi_session_stop() { :; }
panel_colors() { :; }; panel_own_window() { return 0; }
panel_full_aside() { FULL_ID=42; printf '42\\n' > "$TMP/full.aside"; printf 'aside\\n' >> "$EVIDENCE"; }
wm_on() { printf '%s %s\\n' "$1" "$2" >> "$EVIDENCE"; }
panel_paint() { :; }; panel_glance() { echo fixture; }; panel_fzf_head() { return 1; }
panel_indent() { cat; }; panel_warm() { :; }; panel_stream_live() { :; }
panel_tick_start() { :; }; panel_tick_stop() { :; }; panel_pulse_kill() { :; }
panel_fzf() { printf '\\n-\\tvpn open\\n'; }
panel_section_ok() { return 0; }; dialog_sections() { echo vpn; }
accounts_ai() { echo off; }; spark_bin() { :; }; dialog_transitions() { :; }
semantic_why() { echo unavailable; }; wm_session() { return 1; }; desktop_wanted() { return 1; }
''')
        # The fresh process still uses real cmd_dialog and panel_full_back; only
        # its compositor, executable and discovery are fixture-owned.
        wrapper = fixture / 'spark-shell'
        wrapper.write_text('''#!/bin/sh
[ "$1" = dialog ] && [ "$2" = vpn ] || exit 91
[ -z "${SPARK_SHELL_ASIDE:-}" ] || exit 92
. "$FIXTURE/stubs"
trap 'rm -rf "$TMP"' EXIT
cmd_dialog "$2"
''')
        wrapper.chmod(0o755)
        result = subprocess.run(['sh', '-c', '. "$FIXTURE/stubs"; panel_loop glance'],
            env={**self.env, 'REPO': str(fixture), 'SOURCE': str(REPO), 'FIXTURE': str(fixture),
                 'TMPDIR': str(self.home), 'EVIDENCE': str(evidence), 'SPARK_SHELL_DIALOG': str(dialog)},
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(evidence.read_text().splitlines(),
            ['aside', 'con_id=42 fullscreen enable', 'aside', 'opened-native-app'])

    @classmethod
    def setUpClass(cls):
        # Containers need not have an init that reaps orphans. Act as that
        # reaper for this fixture, as the native desktop proofs already do.
        cls.init = None
        if sys.platform.startswith('linux'):
            import ctypes
            cls.init = ctypes.CDLL(None, use_errno=True)
            cls.was_reaper = ctypes.c_int()
            if cls.init.prctl(37, ctypes.byref(cls.was_reaper), 0, 0, 0) or cls.init.prctl(36, 1, 0, 0, 0):
                raise OSError(ctypes.get_errno(), 'cannot reap the fixture orphans')

    @classmethod
    def tearDownClass(cls):
        if cls.init is not None:
            cls.init.prctl(36, cls.was_reaper.value, 0, 0, 0)

    def setUp(self):
        Providers.setUp(self)
        self.addCleanup(self.reap_orphans)

    @staticmethod
    def reap_orphans():
        # Direct subprocesses have been waited by each test before cleanup.
        try:
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            pass

    def assert_stopped(self, pid):
        end = time.monotonic()+3
        while time.monotonic()<end:
            try:
                os.waitpid(pid, os.WNOHANG)   # only this adopted native worker
            except ChildProcessError:
                pass
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(.02)
        self.fail('cancelled native worker survived: %s' % pid)

    def without_process_tools(self):
        if sys.platform.startswith('linux'):
            # Fedora's minimal image has neither tool. Cancellation must use
            # the kernel's process tree, not silently leave descendants alive.
            for name in ('pgrep', 'ps'):
                path = self.home / 'no-root' / name
                path.write_text('#!/bin/sh\nexit 127\n')
                path.chmod(0o700)

    def test_undo_journals_never_grant_authority_and_validate_the_whole_plan(self):
        notes = self.home / "notes"
        notes.mkdir()
        note = notes / "fixture.md"
        note.write_text("# Original\n")
        journal = self.home / "state/spark-shell/panel/undo"
        journal.parent.mkdir(parents=True)
        valid = '@tool\t'+json.dumps({'name':'notes_append','arguments':{'name':'fixture.md','text':'Changed'}})+'\tundo\n'
        for invalid in ('system\tupdate\tforged\n',
                        '@tool\t'+json.dumps({'name':'system_update','arguments':{}})+'\tforged\n',
                        '@tool\t'+json.dumps({'name':'output_volume','arguments':{'volume':'wrong'}})+'\tinvalid\n'):
            with self.subTest(entry=invalid):
                journal.write_text(valid+invalid)
                reply = self.provider('undo',call(1,'undo_all'))[1]['result']
                self.assertTrue(reply['isError'],reply)
                self.assertEqual(note.read_text(),'# Original\n')
                self.assertEqual(journal.read_text(),valid+invalid)
        journal.write_text(valid)
        reply = self.provider('undo',call(1,'undo_all'))[1]['result']
        self.assertFalse(reply['isError'],reply)
        self.assertEqual(note.read_text(),'# Original\n- Changed\n')

    def test_client_roots_cannot_expose_hidden_state_or_host_code(self):
        self.env['SPARK_SHELL_NO_UDISKS']='1'
        paths = [self.home/'.ssh', self.home/'state', self.home/'config', self.home/'data', self.home/'cache']
        for path in paths:
            path.mkdir(exist_ok=True)
            (path/'private.txt').write_text('synthetic private fixture\n')
        public = self.home/'public.txt'
        public.write_text('ordinary document\n')
        roots = [str(p.resolve()) for p in [self.home,*paths,REPO]]
        packets = [rpc(0,'initialize',protocolVersion='2025-06-18',capabilities={'roots':{}},clientInfo={'name':'spark-dialog','version':'0'}),
                   {'jsonrpc':'2.0','method':'notifications/initialized'},
                   {'jsonrpc':'2.0','id':'roots','result':{'roots':[{'uri':'file://'+p} for p in roots]}}]
        packets += [call(i+1,'files_show',path=str((path/'private.txt').resolve())) for i,path in enumerate(paths)]
        packets += [call(6,'files_show',path=str(REPO/'src/mcp.sh')),call(7,'files_move',path=str(public.resolve()),to=str(paths[1].resolve())),
                    call(8,'files_show',path=str(public.resolve()))]
        result = subprocess.run([str(PROGRAM),'provide','files'],env=self.env,input=''.join(json.dumps(p)+'\n' for p in packets),text=True,capture_output=True,timeout=20)
        replies = {p['id']:p for p in map(json.loads,result.stdout.splitlines()) if 'result' in p}
        self.assertTrue(all(replies[i]['result']['isError'] for i in range(1,8)),replies)
        self.assertFalse(replies[8]['result']['isError'],replies[8])
        self.assertNotIn('synthetic private fixture',result.stdout)
        self.assertTrue(public.exists())

    def test_incomplete_file_boundaries_refuse_access_and_leave_no_cache(self):
        script = '''
REPO=$1; TMP=$HOME
. "$REPO/src/files.sh"
files_private_paths_now() { printf '%s\\n' "$REPO"; return 1; }
if files_public_path "$HOME/private.txt"; then exit 1; fi
[ ! -e "$TMP/files.private" ]
'''
        result = subprocess.run(['sh','-c',script,'sh',str(REPO)],env=self.env,capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_recursive_mutations_cannot_relocate_private_subtrees(self):
        self.env['SPARK_SHELL_NO_UDISKS'] = '1'
        bundle = self.home.resolve() / 'bundle'
        config = bundle / 'config'
        config.mkdir(parents=True)
        self.env['XDG_CONFIG_HOME'] = str(config)
        (config / 'private.txt').write_text('synthetic private fixture\n')
        destination = self.home.resolve() / 'copies'
        destination.mkdir()
        incoming = self.home.resolve() / 'incoming/bundle'
        incoming.mkdir(parents=True)
        (incoming / 'public.txt').write_text('ordinary document\n')
        packets = [rpc(0,'initialize',protocolVersion='2025-06-18',capabilities={'roots':{}},clientInfo={'name':'test','version':'0'}),
                   {'jsonrpc':'2.0','method':'notifications/initialized'},
                   {'jsonrpc':'2.0','id':'roots','result':{'roots':[{'uri':self.home.as_uri()}]}}]
        packets += [call(1,'files_copy',path=str(bundle),to=str(destination)),
                    call(2,'files_move',path=str(bundle),to=str(destination)),
                    call(3,'files_rename',path=str(bundle),name='renamed'),
                    call(4,'files_trash',path=str(bundle)),
                    call(5,'files_copy',path=str(incoming),to=str(self.home.resolve()),there='replace'),
                    call(6,'files_copy',path=str(incoming),to=str(destination))]
        result = subprocess.run([str(PROGRAM),'provide','files'],env=self.env,
            input=''.join(json.dumps(p)+'\n' for p in packets),text=True,capture_output=True,timeout=30)
        replies = {p['id']:p['result'] for p in map(json.loads,result.stdout.splitlines()) if 'result' in p}
        self.assertTrue(all(replies[i]['isError'] for i in range(1,6)), replies)
        self.assertFalse(replies[6]['isError'], replies)
        self.assertTrue((config/'private.txt').is_file())
        self.assertFalse((destination/'bundle/config').exists())
        self.assertNotIn('synthetic private fixture',result.stdout)

    def test_legacy_planner_cannot_reach_native_only_operations(self):
        script = r'''set -eu
. "$1/src/ask.sh"
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
TMP=$HOME; TAB=$(printf '\t'); PANEL_CROSS='!'; PANEL_GO='>'; PANEL_TICK='+'; WANT_Q=''
scrub_text() { cat; }
action_tool() { _tool=system_update; }
tool_spec() { _th=p; }
panel_gate() { echo allowed; }
panel_act() { touch "$HOME/executed"; }
step_risky() { return 1; }
accounts_ai() { echo act; }
: > "$TMP/plan"
want_step system update ''
cat "$TMP/plan"
: > "$TMP/plan"
want_put step system update '' ''
want_run
'''
        result = subprocess.run(["sh", "-c", script, "fixture", str(REPO)], env=self.env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires the native human interface", result.stdout)
        self.assertFalse((self.home / "executed").exists())

    def test_alsa_rejection_restores_existing_bytes_and_preserves_external_changes(self):
        config = self.home / ".config/alsa/asoundrc"
        config.parent.mkdir(parents=True)
        previous = "# rendered by spark-shell\ndefaults.pcm.!card Previous\n"
        mixer = self.home / "no-root/amixer"
        harness = '''set -eu
TMP=$HOME SPARK_CONFIG_DIR=$HOME
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
. "$1/src/store.sh"
. "$1/src/sound.sh"
al_cards() { printf '1\tFixture\n'; }
al_theirs() { return 1; }
al_write 1
'''
        for change in (False, True):
            with self.subTest(external_change=change):
                config.write_text(previous)
                mixer.write_text("#!/bin/sh\n" + (
                    'printf "external change\\n" > "$HOME/.config/alsa/asoundrc"\n' if change else "") + "exit 1\n")
                mixer.chmod(0o700)
                result = subprocess.run(["sh", "-c", harness, "fixture", str(REPO)], env=self.env,
                                        text=True, capture_output=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(config.read_text(), "external change\n" if change else previous)
                self.assertIn("recovery could not be confirmed" if change else "ALSA refused the file", result.stdout)
                self.assertFalse(list(config.parent.glob(".asoundrc.new.*")))

    def want(self, steps, words="append the supplied text", json_only=False):
        model = self.home / "no-root/spark"
        model.write_text("#!/usr/bin/env python3\nimport json, os, sys\nfrom pathlib import Path\np=Path(os.environ['HOME'])\nif sys.argv[1]=='help': print(' spark steps <words>')\nelse:\n (p/'request.json').write_text(json.dumps(sys.argv[1:]))\n print((p/'reply.json').read_text())\n")
        model.chmod(0o700)
        (self.home / "reply.json").write_text(json.dumps({"steps":steps,"answer":"","refused":[]}))
        return subprocess.run([str(PROGRAM), "want", *(["--json"] if json_only else []), words], env=self.env,
                              text=True, capture_output=True, timeout=45)

    def test_terminal_preserves_typed_note_arguments_and_native_results(self):
        notes = self.home / "notes"
        notes.mkdir()
        path = notes / "sample.md"
        path.write_text("# Original\n")
        text = 'two  spaces\nnext\tline "quoted" \u00e7\n'
        title = 'New Title: "literal" \u00e9'
        steps = [{"name":"notes_append","arguments":{"name":path.name,"text":text}},
                 {"name":"notes_append","arguments":{"name":path.name,"text":title}}]
        plan = self.want(steps, json_only=True)
        self.assertEqual(plan.returncode, 0, plan.stderr + plan.stdout)
        self.assertEqual([s["arguments"] for s in json.loads(plan.stdout)["steps"]], [s["arguments"] for s in steps])
        self.assertEqual(path.read_text(), "# Original\n")
        result = self.want(steps)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(path.read_text(), "# Original\n- " + text + "\n- " + title + "\n")

    def test_terminal_validates_every_argument_before_any_action(self):
        notes = self.home / "notes"
        notes.mkdir()
        path = notes / "sample.md"
        path.write_text("# Original\n")
        result = self.want([{"name":"notes_append","arguments":{"name":path.name,"text":"first"}},
                            {"name":"notes_append","arguments":{"name":path.name,"text":17}}])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(path.read_text(), "# Original\n")

    def test_terminal_reports_partial_completion_and_stops_after_failure(self):
        notes = self.home / "notes"
        notes.mkdir()
        path = notes / "sample.md"
        path.write_text("# Original\n")
        state = self.sound_fixture()
        state.write_text(json.dumps({"level":70,"muted":False,"fail":True}))
        result = self.want([{"name":"notes_append","arguments":{"name":path.name,"text":"first"}},
                            {"name":"output_volume","arguments":{"volume":30}},
                            {"name":"notes_append","arguments":{"name":path.name,"text":"last"}}])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("partially completed: 1", result.stdout)
        self.assertEqual(path.read_text(), "# Original\n- first\n")

    def test_terminal_termination_reaps_its_running_domain_operation(self):
        self.without_process_tools()
        state = self.sound_fixture()
        fixture = self.home / "bin/wpctl"
        code = fixture.read_text().replace("import json,os,pathlib,sys", "import json,os,pathlib,sys,time")
        code = code.replace(" if s.get('fail'): sys.exit(1)", " if s.get('hold'):\n  (p.parent/'worker.pid').write_text(str(os.getpid()))\n  time.sleep(30)\n if s.get('fail'): sys.exit(1)")
        fixture.write_text(code)
        state.write_text(json.dumps({"level":70,"muted":False,"hold":True}))
        self.want([{"name":"output_volume","arguments":{"volume":30}}], json_only=True)
        journal = self.home / "state/spark-shell/panel/undo"
        journal.parent.mkdir(parents=True, exist_ok=True)
        marker = self.home / "worker.pid"
        for argv in (["want","set output volume to 30 percent"], ["panel","undo","all"]):
            marker.unlink(missing_ok=True)
            journal.write_text('@tool\t'+json.dumps({'name':'output_volume','arguments':{'volume':30}})+'\tundo\n')
            process = subprocess.Popen([str(PROGRAM),*argv], env=self.env,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                end = time.monotonic()+15
                while not marker.exists() and time.monotonic()<end:
                    time.sleep(.02)
                self.assertTrue(marker.exists(), "the native mutation started")
                process.terminate()
                out, err = process.communicate(timeout=10)
                self.assertNotEqual(process.returncode, 0, out+err)
                self.assertEqual(json.loads(state.read_text())["level"],70)
                self.assert_stopped(int(marker.read_text()))
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.communicate(timeout=10)
                process.stdout.close()
                process.stderr.close()

    def test_terminal_request_has_priority_over_optional_context(self):
        words = "please inspect " + "a" * 1900
        result = self.want([], words)
        args = json.loads((self.home / "request.json").read_text())
        self.assertEqual(args[-1], words)
        self.assertLessEqual(len(args[args.index("--about") + 1]) + len(words), 2000)

    def test_inline_rows_do_not_trigger_a_second_subscription_refresh(self):
        # EOF immediately after tools/call never proves that a watcher polled.
        # Hold real note operations at delivery and the watcher at sampling;
        # a FIFO completion message orders every observed notification.
        for scenario in ('after_delivery', 'held_render', 'queued_poke', 'coalesced_change', 'new_delivery', 'resubscribe'):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory(dir=self.home) as folder:
                root = Path(folder)
                tree = root / 'tree'
                tree.mkdir()
                for entry in REPO.iterdir():
                    if entry.name == 'spark-shell':
                        shutil.copy2(entry, tree / entry.name)
                    elif entry.name == 'src':
                        shutil.copytree(entry, tree / entry.name)
                    elif entry.name != '.git':
                        (tree / entry.name).symlink_to(entry)
                source = tree / 'src/mcp.sh'
                code = source.read_text()
                start, end = code.index('provide_watch() {'), code.index('provide_watch_check() {')
                watch = paused(code[start:end], '''
        _poll=$((${_poll:-0} + 1)); _prefix=poll; [ "$WATCH_KEY" = 1 ] || _prefix=resubpoll
        fixture_wait "$_prefix.$_poll"
''')
                watch = watch.replace('        # No delivered baseline', '''
        [ ! -f "$HOME/hold-render" ] || { rm "$HOME/hold-render"; fixture_wait render; }
        # No delivered baseline''')
                watch = watch.replace('    done\n}', '''        fifo_put "fixture_poll_done $WATCH_KEY $_poll"
    done
}''', 1)
                barrier = '''fixture_wait() {
    : > "$HOME/ready.$1"
    while [ ! -f "$HOME/go.$1" ]; do sleep 0.01; done
}
'''
                code = code[:start] + barrier + watch + code[end:]
                code = code.replace('    _seen_file=$TMP/rows.seen', '''    if [ -f "$HOME/hold-inline" ] && [ -n "${PROVIDE_RESULT_FILE:-}" ]; then
        rm "$HOME/hold-inline"; fixture_wait inline
    fi
    _seen_file=$TMP/rows.seen''', 1)
                code = code.replace('            eof) INPUT_ENDED=1 ;;', '''            "fixture_poll_done "*) _fixture_poll=${_msg#fixture_poll_done }; rpc_note fixture/poll_done "{\\"watch\\":${_fixture_poll% *},\\"poll\\":${_fixture_poll#* }}" ;;
            eof) INPUT_ENDED=1 ;;''', 1)
                code = code.replace('    elif [ "${_method:-}" = resources/read ]; then rpc_error "$_special_id"', '''        [ ! -f "$HOME/hold-delivery" ] || { rm "$HOME/hold-delivery"; fixture_wait delivery; }
    elif [ "${_method:-}" = resources/read ]; then rpc_error "$_special_id"''', 1)
                code = code.replace('    if [ "$2" = resources/unsubscribe ]; then', '''    if [ "$2" = resources/unsubscribe ]; then
        [ ! -f "$HOME/hold-unsubscribe" ] || { rm "$HOME/hold-unsubscribe"; fixture_wait unsubscribe; }
''', 1)
                code = code.replace('    [ -z "$_thumb_notify" ] || provide_poked "$3"', '''    [ "$2" != resources/subscribe ] || [ ! -f "$HOME/hold-resubscribe" ] || { rm "$HOME/hold-resubscribe"; fixture_wait resubscribe; }
    [ -z "$_thumb_notify" ] || provide_poked "$3"''', 1)
                source.write_text(code)
                env = dict(self.env, HOME=str(root))
                for name in ('CONFIG', 'STATE', 'DATA', 'CACHE'):
                    env['XDG_' + name + '_HOME'] = str(root / name.lower())
                process = subprocess.Popen([str(tree / 'spark-shell'), 'provide', 'notes'], env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                messages = queue.Queue()
                reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
                reader.start()
                replies = []
                uri = 'spark-shell://notes/rows'

                def send(packet):
                    process.stdin.write(json.dumps(packet) + '\n'); process.stdin.flush()

                def receive(predicate):
                    deadline = time.monotonic() + 15
                    while True:
                        try:
                            reply = messages.get(timeout=max(.01, deadline - time.monotonic()))
                        except queue.Empty:
                            self.fail('provider did not reach the protocol barrier: ' + scenario)
                        replies.append(reply)  # no discarded frames when counting zero or one
                        if predicate(reply):
                            return reply
                        self.assertLess(time.monotonic(), deadline)

                def request(number, method, **params):
                    send(rpc(number, method, **params))
                    reply = receive(lambda item: item.get('id') == number)
                    self.assertNotIn('error', reply)
                    return reply['result']

                def wait(name):
                    deadline = time.monotonic() + 15
                    while not (root / ('ready.' + name)).exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertTrue((root / ('ready.' + name)).exists(), name)

                def release(name):
                    wait(name)
                    (root / ('go.' + name)).touch()

                def completed(number, subscription=1):
                    predicate = lambda item: item.get('method') == 'fixture/poll_done' and item['params'] == {'watch':subscription, 'poll':number}
                    if not any(predicate(item) for item in replies):
                        receive(predicate)

                def notifications():
                    return [item['params']['uri'] for item in replies
                            if item.get('method') == 'notifications/resources/updated']

                try:
                    request(0, 'initialize', protocolVersion='2025-06-18', capabilities={}, clientInfo={'name':'fixture','version':'1'})
                    send({'jsonrpc':'2.0','method':'notifications/initialized'})
                    request(1, 'resources/read', uri=uri)
                    request(2, 'resources/subscribe', uri=uri)
                    wait('poll.1')
                    if scenario != 'after_delivery':
                        (root / 'hold-inline').touch()
                    if scenario == 'held_render':
                        (root / 'hold-render').touch()
                    if scenario == 'new_delivery':
                        (root / 'hold-delivery').touch()
                    send(call(3, 'notes_add', text='inline row fixture'))
                    if scenario != 'after_delivery':
                        wait('inline')
                        release('poll.1')
                        wait('render' if scenario == 'held_render' else 'poll.2')
                        if scenario == 'coalesced_change':
                            (root / 'notes/external.md').write_text('external change\n')
                            release('poll.2'); wait('poll.3')
                        release('inline')
                    result = receive(lambda item: item.get('id') == 3)['result']
                    self.assertFalse(result['isError'], result)
                    self.assertTrue(any(row['id'] == 'notes:open inline row fixture.md'
                        for row in result['structuredContent']['rows']['rows']))
                    if scenario == 'new_delivery':
                        wait('delivery')
                        (root / 'notes/external.md').write_text('external change\n')
                        release('poll.2'); wait('poll.3')
                        release('delivery')
                    request(4, 'ping')  # baseline promotion follows the result write
                    if scenario == 'held_render':
                        release('render')
                    elif scenario == 'after_delivery':
                        release('poll.1')
                    completed(1)
                    if scenario in ('coalesced_change', 'new_delivery'):
                        completed(2)
                    self.assertEqual(notifications(), [], scenario)
                    next_poll = 3 if scenario in ('coalesced_change', 'new_delivery') else 2
                    if scenario not in ('coalesced_change', 'new_delivery'):
                        (root / 'notes/external.md').write_text('external change\n')
                    release('poll.' + str(next_poll)); completed(next_poll)
                    self.assertEqual(notifications(), [uri])
                    readback = request(5, 'resources/read', uri=uri)
                    self.assertTrue(any(row['id'] == 'notes:open external.md'
                        for row in json.loads(readback['contents'][0]['text'])['rows']))
                    request(7, 'ping')
                    release('poll.' + str(next_poll + 1)); completed(next_poll + 1)
                    self.assertEqual(notifications(), [uri], 'unchanged state must not refresh again')
                    if scenario == 'resubscribe':
                        (root / 'hold-unsubscribe').touch()
                        (root / 'hold-resubscribe').touch()
                        # Queue the replacement subscription before letting the
                        # old watcher publish; no new rows are delivered.
                        send(rpc(6, 'resources/unsubscribe', uri=uri))
                        send(rpc(8, 'resources/subscribe', uri=uri))
                        wait('unsubscribe')
                        (root / 'notes/resubscribed.md').write_text('new subscription\n')
                        release('poll.' + str(next_poll + 2)); wait('poll.' + str(next_poll + 3))
                        release('unsubscribe')
                        receive(lambda item: item.get('id') == 8)
                        wait('resubscribe')
                        release('resubpoll.1'); wait('resubpoll.2')
                        release('resubscribe')
                        completed(1, subscription=2)
                        self.assertEqual(notifications(), [uri, uri], 'the retired subscription must not notify or clear the replacement wake')
                        request(9, 'resources/unsubscribe', uri=uri)
                    else:
                        request(6, 'resources/unsubscribe', uri=uri)
                    process.stdin.close()
                    self.assertEqual(process.wait(timeout=10), 0)
                finally:
                    if process.poll() is None:
                        process.terminate(); process.wait(timeout=15)
                    reader.join(timeout=2)
                    process.stdin.close(); process.stdout.close()

    def test_subscriptions_keep_changes_after_ack_and_each_delivery(self):
        # Hold the watcher before its first probe and at every poll. The
        # client can then change state in the exact scheduling gaps that
        # previously lost a notification, without depending on a slow CI host.
        for section, page in (("notes", ""), ("system", "/running")):
            for scenario in ("startup", "startup_without_read", "revert", "same_delivery"):
                with self.subTest(section=section, scenario=scenario), tempfile.TemporaryDirectory(dir=self.home) as folder:
                    root = Path(folder)
                    tree = root / "tree"
                    tree.mkdir()
                    for entry in REPO.iterdir():
                        if entry.name == "spark-shell":
                            shutil.copy2(entry, tree / entry.name)
                        elif entry.name == "src":
                            shutil.copytree(entry, tree / entry.name)
                        elif entry.name != ".git":
                            (tree / entry.name).symlink_to(entry)
                    source = tree / "src/mcp.sh"
                    code = source.read_text()
                    start, end = code.index("provide_watch() {"), code.index("provide_watch_check() {")
                    watch = paused(code[start:end], 'subscription_poll_wait')
                    watch = watch.replace("provide_watch() {", "provide_watch() {\n    _poll=0; subscription_poll_wait\n", 1)
                    barrier = '''subscription_poll_wait() {
    _poll=$((_poll + 1)); : > "$HOME/ready.$_poll"
    while [ ! -f "$HOME/go.$_poll" ]; do sleep 0.01; done
}
'''
                    source.write_text(code[:start] + barrier + watch + code[end:])
                    for name, function in (("rows.sh", "provide_rows"), ("system.sh", "provide_system_page")):
                        path = tree / "src" / name
                        path.write_text(path.read_text().replace(function + "() {",
                            function + '() {\n    cat "$HOME/snapshot.json"; return\n', 1))
                    state = root / "snapshot.json"
                    def change(value):
                        state.write_text(json.dumps({"title":section,"state":value,"rows":[],"short":[]}))
                    change("A")
                    env = dict(self.env, HOME=str(root))
                    process = subprocess.Popen([str(tree / "spark-shell"), "provide", section], env=env,
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                    messages = queue.Queue()
                    reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
                    reader.start()
                    uri = "spark-shell://" + section + "/rows" + page
                    def send(packet):
                        process.stdin.write(json.dumps(packet) + "\n"); process.stdin.flush()
                    def receive(predicate):
                        end = time.monotonic() + 10
                        while True:
                            try:
                                reply = messages.get(timeout=max(.01, end - time.monotonic()))
                            except queue.Empty:
                                self.fail("provider did not send the expected reply or resource notification")
                            if predicate(reply):
                                return reply
                            self.assertLess(time.monotonic(), end, "expected protocol reply")
                    def request(number, method, **params):
                        send(rpc(number, method, **params))
                        reply = receive(lambda item: item.get("id") == number)
                        self.assertNotIn("error", reply)
                        return reply["result"]
                    def wait_poll(number):
                        end = time.monotonic() + 10
                        while not (root / ("ready." + str(number))).exists() and time.monotonic() < end:
                            time.sleep(.01)
                        self.assertTrue((root / ("ready." + str(number))).exists(), "watcher reached its barrier")
                    def poll(number):
                        wait_poll(number)
                        (root / ("go." + str(number))).touch()
                    def notified():
                        reply = receive(lambda item: item.get("method") == "notifications/resources/updated")
                        self.assertEqual(reply["params"]["uri"], uri)
                    try:
                        request(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"fixture","version":"1"})
                        send({"jsonrpc":"2.0","method":"notifications/initialized"})
                        if scenario != "startup_without_read":
                            request(1, "resources/read", uri=uri)
                        request(2, "resources/subscribe", uri=uri)
                        request(3, "resources/subscribe", uri=uri)  # idempotent
                        if scenario.startswith("startup"):
                            change("B")
                            poll(1); poll(2); notified()
                        else:
                            poll(1); poll(2); wait_poll(3)
                            change("B")
                            if scenario == "revert":
                                request(4, "resources/read", uri=uri)
                                request(6, "ping")  # the dispatcher has committed the delivered baseline
                                change("A")
                                poll(3); notified()
                            else:
                                poll(3); notified(); wait_poll(4)
                                change("A")
                                request(4, "resources/read", uri=uri)  # same bytes, a new delivery
                                request(6, "ping")  # a reply can precede its baseline promotion by one poll
                                change("B")
                                poll(4); notified()
                        request(5, "resources/unsubscribe", uri=uri)
                        process.stdin.close()
                        self.assertEqual(process.wait(timeout=10), 0)
                    finally:
                        if process.poll() is None:
                            process.terminate(); process.wait(timeout=15)
                        reader.join(timeout=2)
                        process.stdin.close(); process.stdout.close()

    def test_mutation_rows_and_later_calls_share_fresh_configuration(self):
        replies = self.provider('bar', call(1, 'bar_size', size='14'),
            rpc(2, 'resources/read', uri='spark-shell://bar/rows'),
            call(3, 'bar_size', size='15'),
            rpc(4, 'resources/read', uri='spark-shell://bar/rows'))
        for number, size in ((1, '14'), (3, '15')):
            result = replies[number]['result']
            self.assertFalse(result['isError'], result)
            rows = result['structuredContent']['rows']
            readback = json.loads(replies[number+1]['result']['contents'][0]['text'])
            for page in (rows, readback):
                step = next(row['step'] for row in page['rows'] if row['id'] == 'bar:row:size')
                self.assertEqual(step['values'][step['at']]['sent'], size)
        self.assertEqual(replies[3]['result']['structuredContent']['undo']['arguments']['size'], '14')

    def test_labels_grant_no_authority(self):
        for label in ("spark-dialog", "spark", "", "spark-dialog!!"):
            packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":label,"version":"0"}),
                       {"jsonrpc":"2.0","method":"notifications/initialized"},
                       rpc(1, "tools/list"), call(2, "system_update")]
            result = subprocess.run([str(PROGRAM), "provide", "system"], env=self.env,
                                    input="".join(json.dumps(p)+"\n" for p in packets), text=True, capture_output=True, timeout=15)
            replies = {p["id"]:p for p in map(json.loads,result.stdout.splitlines()) if "id" in p}
            self.assertNotIn("system_update", [t["name"] for t in replies[1]["result"]["tools"]])
            self.assertIn("authorization", replies[2]["error"]["message"])

    def test_protocol_rejects_reinitialization_and_invalid_envelopes(self):
        result = self.provider("notes", rpc(1,"initialize",protocolVersion="2025-06-18",capabilities={}),
                               rpc(2,"tools/call",name="notes_add",arguments=[]),
                               rpc(3,"tools/call",name="notes_add",arguments={"text":"never"},_meta={"progressToken":{}}))
        for number in (1,2,3):
            self.assertIn("error",result[number])
        self.assertFalse((self.home / "notes").exists())

    desktop_fixture = Providers.desktop_fixture
    sound_fixture = Providers.sound_fixture

    def test_authorization_grants_are_exact_single_use_and_keep_future_grants(self):
        spec = importlib.util.spec_from_file_location("authorization", REPO / "lib/authorization.py")
        authorization = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(authorization)
        self.assertFalse(authorization.same({"value":True}, {"value":1}))
        self.assertTrue(authorization.same({"value":1.0}, {"value":1}))
        host, peer = socket.socketpair()
        self.addCleanup(host.close)
        self.addCleanup(peer.close)
        first = {"id":1,"name":"display_keep","arguments":{"screen":"DP-1"}}
        later = {"id":3,"name":"display_keep","arguments":{"screen":"DP-2"}}
        host.sendall((json.dumps(first)+"\n"+json.dumps(later)+"\n").encode())
        self.assertTrue(authorization.check(peer, first))
        self.assertFalse(authorization.check(peer, first), "a grant cannot be replayed or consume the future grant")
        self.assertFalse(authorization.check(peer, dict(later, arguments={"screen":"DP-1"})))
        host.sendall((json.dumps(later)+"\n").encode())
        self.assertTrue(authorization.check(peer, later))
        host.sendall((json.dumps(first)+"\n"+json.dumps(later)+"\n").encode())
        self.assertTrue(authorization.check(peer, later), "a cancelled earlier request leaves no permanent blockage")

    def test_terminal_authorization_reads_a_real_tty_and_cancels_without_execution(self):
        import select
        script = '''import fcntl, json, os, sys, termios
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import authorization
os.setsid(); fcntl.ioctl(int(sys.argv[2]), termios.TIOCSCTTY, 0)
def execute(section, request):
    Path(sys.argv[3]).write_text(json.dumps(request))
    return {"status": "succeeded"}
authorization._native_call = execute
# the reply is written aside and renamed into place: the test waits for the name, and once read a file the child had
# made and not yet written (an empty reply, macOS, 2026-12-15)
Path(sys.argv[4] + ".new").write_text(json.dumps(authorization.human_call("storage", {"name": "storage_mount", "arguments": {"name": "fs:exact"}})))
os.replace(sys.argv[4] + ".new", sys.argv[4])
'''
        for answer in (b"no\n", b"yes\n", b"\x03"):
            with self.subTest(answer=answer):
                marker = self.home / "executed"
                marker.unlink(missing_ok=True)
                reply = self.home / "authorization-result"
                reply.unlink(missing_ok=True)
                master, slave = os.openpty()
                child = subprocess.Popen([sys.executable, "-I", "-c", script, str(REPO / "lib"), str(slave), str(marker), str(reply)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(slave,), env=self.env)
                os.close(slave)
                try:
                    self.assertTrue(select.select([master], [], [], 5)[0], "the native confirmation must be visible")
                    prompt = os.read(master, 4096)
                    self.assertIn(b'"name": "fs:exact"', prompt)
                    os.write(master, answer)
                    deadline = time.monotonic() + 5
                    seen = b""
                    while not reply.exists() and time.monotonic() < deadline:
                        if select.select([master], [], [], .05)[0]:
                            try:
                                seen += os.read(master, 4096)
                            except OSError:
                                break
                    if not reply.exists():
                        # one miss on a loaded Mac (2026-12-14) said nothing more: what the child was doing says which
                        # side lost the answer, the line discipline, the signal or the write
                        state = child.poll()
                        said = child.stderr.read().decode(errors="replace")[-600:] if state is not None else "(still running)"
                        self.fail("the consent must finish: child %s, the terminal after the answer %r, its stderr %s"
                                  % ("exited " + str(state) if state is not None else "still running", seen[-200:], said))
                    result = json.loads(reply.read_text())
                    self.assertEqual(marker.exists(), answer == b"yes\n")
                    if answer != b"yes\n":
                        self.assertEqual(result["structuredContent"]["status"], "cancelled")
                finally:
                    os.close(master)
                    if child.poll() is None:
                        child.kill()
                    child.wait(timeout=5)
                    child.stdout.close(); child.stderr.close()

    def test_native_channel_authorizes_only_the_matching_protected_request(self):
        from mcp_client import Consent
        consent = Consent()
        self.addCleanup(consent.close)
        consent.approve(2, "display_keep", {"screen":"DP-2","trial":"0"*16})
        consent.approve(3, "display_keep", {"screen":"DP-1","trial":"0"*16})
        packets = [rpc(0,"initialize",protocolVersion="2025-06-18",capabilities={},clientInfo={"name":"untrusted-label","version":"0"}),
                   {"jsonrpc":"2.0","method":"notifications/initialized"},
                   call(1,"display_keep",screen="DP-1",trial="0"*16), call(2,"display_keep",screen="DP-1",trial="0"*16),
                   call(3,"display_keep",screen="DP-1",trial="0"*16), call(3,"display_keep",screen="DP-1",trial="0"*16), call(4,"display_keep",screen="DP-1",trial="0"*16)]
        process = consent.spawn([str(PROGRAM),"provide","display"], self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out, err = process.communicate("".join(json.dumps(p)+"\n" for p in packets), timeout=20)
        self.assertEqual(process.returncode,0,err)
        replies = [json.loads(line) for line in out.splitlines()]
        self.assertIn("authorization", replies[1]["error"]["message"])
        self.assertIn("authorization", replies[2]["error"]["message"])
        self.assertIn("result", replies[3], "authorization passed; the domain still refuses an absent display trial")
        self.assertIn("reused", replies[4]["error"]["message"])
        self.assertIn("authorization", replies[5]["error"]["message"])

    def test_sound_undo_preserves_a_later_level_and_independent_mute(self):
        state = self.sound_fixture()
        changed = self.provider("output",call(1,"output_volume",volume=30))[1]["result"]["structuredContent"]
        self.provider("output",call(1,"output_mute"))
        undone = self.provider("output",call(1, changed["undo"]["name"], **changed["undo"]["arguments"]))[1]["result"]
        self.assertFalse(undone["isError"],undone)
        self.assertEqual((json.loads(state.read_text())["level"],json.loads(state.read_text())["muted"]),(70,True))
        changed = self.provider("output",call(1,"output_volume",volume=30))[1]["result"]["structuredContent"]
        before = dict(json.loads(state.read_text()),level=55)
        state.write_text(json.dumps(before))
        refused = self.provider("output",call(1, changed["undo"]["name"], **changed["undo"]["arguments"]))[1]["result"]
        self.assertTrue(refused["isError"])
        self.assertEqual(json.loads(state.read_text()),before)

    def test_audio_identity_requires_the_serial_and_refuses_a_recycled_id(self):
        state = self.sound_fixture()
        reply = self.provider("output", call(1, "output_volume", volume=30))[1]["result"]
        undo = reply["structuredContent"]["undo"]
        current = json.loads(state.read_text())
        current["serial"] = "999"
        state.write_text(json.dumps(current))
        result = self.provider("output", call(2, undo["name"], **undo["arguments"]))[2]["result"]
        self.assertTrue(result["isError"])
        self.assertEqual(json.loads(state.read_text())["level"], 30)
        current["serial"] = ""
        state.write_text(json.dumps(current))
        result = self.provider("output", call(3, "output_volume", volume=50))[3]["result"]
        self.assertTrue(result["isError"])
        self.assertEqual(json.loads(state.read_text())["level"], 30)

    def test_concurrent_audio_adjustments_and_note_appends_keep_both_changes(self):
        state = self.sound_fixture()
        notes = self.home / "notes"
        notes.mkdir()
        path = notes / "sample.md"
        path.write_text("# Original\n")
        with ThreadPoolExecutor(max_workers=2) as pool:
            audio = list(pool.map(lambda _: self.provider("output", call(1, "output_adjust", delta=5)), range(2)))
            texts = ["first  text\nwith a line", "second\ttext"]
            appended = list(pool.map(lambda text: self.provider("notes", call(1, "notes_append", name=path.name, text=text)), texts))
        for result in audio + appended:
            self.assertFalse(result[1]["result"]["isError"], result)
        self.assertEqual(json.loads(state.read_text())["level"], 80)
        self.assertTrue(path.read_text().startswith("# Original\n"))
        for text in texts:
            self.assertEqual(path.read_text().count("- " + text + "\n"), 1)

    def test_brightness_reads_back_and_guards_undo_against_external_changes(self):
        bins = self.desktop_fixture()
        native = self.home / "sys"
        (native / "class/backlight/panel").mkdir(parents=True)
        self.env["SPARK_SHELL_SYS"] = str(native)
        level = self.home / "brightness"
        level.write_text("47")
        fixture = bins / "brightnessctl"
        fixture.write_text("#!" + sys.executable + "\n" + '''import os,sys
from pathlib import Path
p=Path(os.environ['HOME'])
if sys.argv[-1]=='info': print('panel,backlight,120,'+(p/'brightness').read_text().strip()+'%,255')
elif 'set' in sys.argv and not (p/'noop').exists(): (p/'brightness').write_text(sys.argv[-1].rstrip('%'))
''')
        fixture.chmod(0o700)
        changed = self.provider("display", call(1, "display_brightness", level="60"))[1]["result"]
        self.assertFalse(changed["isError"], changed)
        self.assertEqual(level.read_text(), "60")
        undo = changed["structuredContent"]["undo"]
        restored = self.provider("display", call(1, undo["name"], **undo["arguments"]))[1]["result"]
        self.assertFalse(restored["isError"], restored)
        self.assertEqual(level.read_text(), "47")
        changed = self.provider("display", call(1, "display_brightness", level="80"))[1]["result"]
        level.write_text("55")
        undo = changed["structuredContent"]["undo"]
        refused = self.provider("display", call(1, undo["name"], **undo["arguments"]))[1]["result"]
        self.assertTrue(refused["isError"], refused)
        self.assertEqual(level.read_text(), "55")
        (self.home / "noop").touch()
        refused = self.provider("display", call(1, "display_brightness", level="20"))[1]["result"]
        self.assertTrue(refused["isError"], refused)
        self.assertEqual(refused["structuredContent"]["status"], "unconfirmed")
        self.assertEqual(level.read_text(), "55")

    def test_terminal_execution_failure_stops_the_remaining_plan(self):
        state = self.sound_fixture()
        state.write_text(json.dumps({"level":70,"muted":False,"fail":True}))
        notes = self.home / "notes"
        notes.mkdir()
        path = notes / "sample.md"
        path.write_text("# Original\n")
        result = self.want([{"name":"output_volume","arguments":{"volume":30}},
                            {"name":"notes_append","arguments":{"name":"sample.md","text":"must not run"}}])
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertEqual(path.read_text(),"# Original\n")
        self.assertIn("not run",result.stdout)

    def test_bounded_protocol_input_recovers_and_enforces_ready_state(self):
        packets = [rpc(1,"tools/list"), rpc(2,"initialize",protocolVersion="future-version",capabilities={},clientInfo={"name":"test","version":"0"}),
                   rpc(3,"tools/list"), {"jsonrpc":"2.0","method":"notifications/initialized"}, rpc(4,"tools/list")]
        wire = "x" * (1024 * 1024) + "\n" + "".join(json.dumps(p)+"\n" for p in packets)
        result = subprocess.run([str(PROGRAM),"provide","output"],env=self.env,input=wire,text=True,capture_output=True,timeout=20)
        replies = {p.get("id"):p for p in map(json.loads,result.stdout.splitlines())}
        self.assertEqual(replies[None]["error"]["code"],-32600)
        self.assertIn("error",replies[1])
        self.assertEqual(replies[2]["result"]["protocolVersion"],"2025-06-18")
        self.assertIn("error",replies[3])
        self.assertIn("tools",replies[4]["result"])


    def test_invalid_unicode_and_resource_uris_leave_the_session_usable(self):
        packets = [rpc(0,"initialize",protocolVersion="2025-06-18",capabilities={},clientInfo={"name":"test","version":"0"}),
                   {"jsonrpc":"2.0","method":"notifications/initialized"}, rpc("\ud800","ping"),
                   call(1,"notes_add",text="\ud800"), rpc(1,"ping"), rpc("caf\u00e9","ping"),
                   rpc(2,"resources/read",uri="spark-shell://notes/rows\u0000"),
                   rpc(3,"resources/read",uri="spark-shell://notes/rows")]
        result = subprocess.run([str(PROGRAM),"provide","notes"],env=self.env,
                                input="".join(json.dumps(p)+"\n" for p in packets),text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        frames = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(sum(p.get('error',{}).get('code') == -32700 for p in frames),2,frames)
        replies = {p['id']:p for p in frames}
        self.assertEqual(replies[1]['result'],{})
        self.assertEqual(replies['caf\u00e9']['result'],{})
        self.assertEqual(replies[2]['error']['code'],-32602)
        self.assertIn('contents',replies[3]['result'])
        self.assertFalse(list((self.home/'notes').glob('*.md')))

    def test_only_a_notification_can_cancel_a_request(self):
        spec = importlib.util.spec_from_file_location("mcp_input", REPO / "lib/mcp_input.py")
        framing = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(framing)
        messages = []
        seen = {}
        outbox = SimpleNamespace(put=messages.append)
        for packet in (call(1,'notes_new'), rpc(2,'notifications/cancelled',requestId=1)):
            framing.dispatch(str(self.home),json.dumps(packet).encode(),seen,outbox)
        self.assertFalse(list(self.home.glob('cancel.*')))
        self.assertTrue(messages[-1].startswith(b'in '),messages)
        packet = {'jsonrpc':'2.0','method':'notifications/cancelled','params':{'requestId':1}}
        framing.dispatch(str(self.home),json.dumps(packet).encode(),seen,outbox)
        self.assertEqual(messages[-1],b'cancel 1')
        self.assertTrue((self.home/'cancel.1').exists())

    @staticmethod
    def children_matching(pid, command):
        if sys.platform.startswith('linux'):
            # Minimal distribution images have no ps or procps.
            children = Path(f'/proc/{pid}/task/{pid}/children').read_text().split()
            matches = []
            for child in children:
                try:
                    args = Path(f'/proc/{child}/cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
                    if command in args:
                        matches.append(int(child))
                except (FileNotFoundError, ProcessLookupError):
                    pass   # a short-lived sibling may have ended
            return matches
        children = subprocess.check_output(['ps', '-eo', 'pid=,ppid=,args='], text=True)
        return [int(parts[0]) for line in children.splitlines()
                if len(parts := line.split(None, 2)) == 3 and parts[1] == str(pid) and command in parts[2]]

    def test_child_discovery_survives_native_process_exit(self):
        with patch('sys.platform', 'linux'), patch.object(Path, 'read_text', return_value='11 12 13'):
            with patch.object(Path, 'read_bytes', side_effect=[FileNotFoundError(), ProcessLookupError(), b'python3\0lib/mcp_input.py\0']):
                self.assertEqual(self.children_matching(10, 'lib/mcp_input.py'), [13])
            with patch.object(Path, 'read_bytes', side_effect=PermissionError()):
                with self.assertRaises(PermissionError):
                    self.children_matching(10, 'lib/mcp_input.py')

    def test_a_killed_input_reader_closes_subscriptions_and_the_provider(self):
        self.without_process_tools()
        env = dict(self.env, SPARK_SHELL_PROVIDE_POLL="0.1")
        process = subprocess.Popen([str(PROGRAM), "provide", "notes"], env=env,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        try:
            packets = [rpc(0, "initialize", protocolVersion="2025-06-18", capabilities={},
                           clientInfo={"name":"test", "version":"0"}),
                       {"jsonrpc":"2.0", "method":"notifications/initialized"},
                       rpc(1, "resources/subscribe", uri="spark-shell://notes/rows")]
            process.stdin.write("".join(json.dumps(p) + "\n" for p in packets))
            process.stdin.flush()
            self.assertEqual(json.loads(process.stdout.readline())["id"], 0)
            self.assertEqual(json.loads(process.stdout.readline())["id"], 1)
            readers = self.children_matching(process.pid, 'lib/mcp_input.py')
            self.assertEqual(len(readers), 1)
            os.kill(readers[0], signal.SIGKILL)
            self.assertEqual(process.wait(timeout=8), 0)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            process.stdin.close()
            process.stdout.close()
            process.stderr.close()

    def test_resource_reads_can_be_cancelled_and_time_out_with_protocol_errors(self):
        self.without_process_tools()
        notes = self.home / "notes"
        notes.mkdir()
        (notes / "sample.md").write_text("# Sample\n")
        probe = self.home / "no-root/stat"
        probe.write_text("#!/usr/bin/env python3\nimport os,sys,time\nfrom pathlib import Path\n"
                         "with open(os.environ['HOME']+'/stat.calls','a') as f: f.write(' '.join(sys.argv[1:])+'\\n')\n"
                         "if sys.argv[-1].endswith('/sample.md') and Path(os.environ['HOME']+'/hold-read').exists():\n"
                         " Path(os.environ['HOME']+'/read.pid').write_text(str(os.getpid()))\n time.sleep(30)\n"
                         "os.execv("+repr(shutil.which('stat'))+",sys.argv)\n")
        probe.chmod(0o700)
        # Where sh's read can end its own wait and say so (bash from 4 on; not dash, not macOS's bash 3.2) a suspended
        # clock is one more stop: the call still times out. Without it the provider waited on that clock for good, and
        # a TERM that landed as the read began was run only when the read returned (the 'shutdown' case, now and then).
        bounded = subprocess.run(['sh', '-c', '[ "${BASH_VERSINFO:-0}" -ge 4 ]']).returncode == 0
        for stop in ('cancel', 'timeout', 'ticker') + (('suspended',) if bounded else ()) + ('shutdown',):
            with self.subTest(stop=stop):
                marker = self.home / "read.pid"
                marker.unlink(missing_ok=True)
                (self.home / "hold-read").unlink(missing_ok=True)
                (self.home / "stat.calls").unlink(missing_ok=True)
                # The provider's clock counts whole seconds from the read's start, so 2 leaves the read one to two
                # seconds to reach the held stat. Only the stops that are about that clock get it: on a loaded machine
                # a cancel's or a killed ticker's read was timed out before it reached the hold (#329).
                timed = stop in ('timeout', 'suspended')
                process = subprocess.Popen([str(PROGRAM),"provide","notes"],env=dict(self.env,SPARK_SHELL_CALL_TIMEOUT="2" if timed else "120"),
                                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
                try:
                    process.stdin.write(json.dumps(rpc(0,"initialize",protocolVersion="2025-06-18",capabilities={},clientInfo={"name":"test","version":"0"}))+"\n")
                    process.stdin.flush()
                    self.assertEqual(json.loads(process.stdout.readline())['id'],0)
                    (self.home / "hold-read").touch()
                    packets = [{"jsonrpc":"2.0","method":"notifications/initialized"},
                               rpc(1,"resources/read",uri="spark-shell://notes/rows")]
                    process.stdin.write("".join(json.dumps(p)+"\n" for p in packets)); process.stdin.flush()
                    end = time.monotonic()+10
                    while not marker.exists() and time.monotonic()<end:
                        time.sleep(.02)
                    if not marker.exists():
                        # what the read did instead: its reply ("timed out" is the clock before the hold), and every stat it ran
                        try:
                            out, err = process.communicate("", timeout=10)
                        except subprocess.TimeoutExpired:
                            out, err = "", "the provider did not end at its input's end"
                        calls = (self.home / "stat.calls").read_text() if (self.home / "stat.calls").exists() else ""
                        self.fail("the read never reached the held stat: replies %r, stat runs %r, stderr %r" % (out[-800:], calls[-800:], err[-800:]))
                    tickers = self.children_matching(process.pid, 'lib/mcp_input.py --ticks')
                    self.assertEqual(len(tickers), 1)
                    if stop == 'ticker':
                        os.kill(tickers[0], signal.SIGKILL)
                    if stop == 'suspended':
                        os.kill(tickers[0], signal.SIGSTOP)
                    if stop == 'shutdown':
                        # Even a suspended clock must not hold provider exit
                        # open while its worker and subscriptions are reaped.
                        os.kill(tickers[0], signal.SIGSTOP)
                        process.terminate()
                        try:
                            process.communicate(timeout=5)
                        except subprocess.TimeoutExpired:
                            self.fail('provider shutdown exceeded five seconds: ' + json.dumps(shutdown_state(process)))
                        self.assertNotEqual(process.returncode, 0)
                        self.assert_stopped(int(marker.read_text()))
                        self.assert_stopped(tickers[0])
                        continue
                    tail = ([{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}] if stop == 'cancel' else []) + [rpc(2,"ping")]
                    out, err = process.communicate("".join(json.dumps(p)+"\n" for p in tail),timeout=10)
                    self.assertEqual(process.returncode,0,err)
                    replies = {p['id']:p for p in map(json.loads,out.splitlines()) if 'id' in p}
                    self.assertIn(2,replies)
                    if stop == 'cancel': self.assertNotIn(1,replies)
                    elif stop == 'ticker': self.assertIn('monitor stopped',replies[1]['error']['message'])
                    else: self.assertIn('timed out',replies[1]['error']['message'])
                    self.assert_stopped(int(marker.read_text()))
                    self.assert_stopped(tickers[0])
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid,signal.SIGKILL)
                        process.communicate(timeout=10)
                    process.stdin.close(); process.stdout.close(); process.stderr.close()

    def test_completed_calls_reap_the_clock_before_the_next_request(self):
        from mcp_client import session
        process = subprocess.Popen([str(PROGRAM), 'provide', 'notes'], env=self.env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        messages = queue.Queue()
        reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
        reader.start()
        try:
            process.stdin.write(session()); process.stdin.flush()
            self.assertEqual(messages.get(timeout=10)['id'], 0)
            for number in (1, 2):
                process.stdin.write(json.dumps(call(number, 'notes_add', text='clock fixture '+str(number)))+'\n')
                process.stdin.flush()
                reply = messages.get(timeout=10)
                self.assertEqual(reply['id'], number)
                self.assertFalse(reply['result']['isError'], reply)
                self.assertIsNone(process.poll())
                self.assertEqual(self.children_matching(process.pid, 'lib/mcp_input.py --ticks'), [])
            process.stdin.close()
            self.assertEqual(process.wait(timeout=10), 0)
        finally:
            if process.poll() is None:
                process.terminate(); process.wait(timeout=15)
            reader.join(timeout=2)
            process.stdin.close(); process.stdout.close()

    @unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('strace'), 'Linux strace process budget')
    def test_monitor_process_cost_does_not_grow_with_worker_latency(self):
        script = '''set -eu
REPO=$1; TMP=$2; PROVIDE_SECTIONS=notes
. "$REPO/src/mcp.sh"
provide_python_ok() { return 0; }
mkfifo "$TMP/call.ticks"
sec=notes; _tok=''; _call_key=1; _method=resources/read
( sleep "$3"; echo 0 > "$TMP/call.rc" ) & _w=$!
provide_wait_call 1
'''
        counts = []
        for number, delay in enumerate(('.05', '.85')):
            folder = self.home / ('monitor-'+str(number))
            folder.mkdir()
            trace = folder / 'trace'
            got = subprocess.run(['strace', '-f', '-e', 'trace=process', '-o', str(trace),
                'sh', '-c', script, 'monitor', str(REPO), str(folder), delay],
                env=self.env, capture_output=True, text=True, timeout=15)
            self.assertEqual(got.returncode, 0, got.stderr)
            raw = trace.read_text()
            counts.append(sum(raw.count(name+'(') for name in ('execve', 'clone', 'clone3', 'fork')))
        # A very short worker can finish before its clock execs. It must not
        # take more processes merely because a slower worker needs more polls.
        self.assertLessEqual(counts[1], counts[0]+1, counts)

    def test_a_question_published_while_the_last_one_is_sent_is_sent_too(self):
        # the second stands in place the moment the first is on its way: between its read and its removal
        script = '''set -eu
REPO=$1; TMP=$2; PROVIDE_SECTIONS=notes
. "$REPO/src/mcp.sh"
provide_python_ok() { return 1; }
rpc_send() {
    printf '%s\\n' "$1" >> "$TMP/sent"
    [ "$1" != first ] || { echo second > "$TMP/$ASK.new"; mv "$TMP/$ASK.new" "$TMP/$ASK"; }
}
sec=notes; _tok=''; _call_key=1; _method=tools/call
echo first > "$TMP/$ASK"
( i=0; while [ "$i" -lt 100 ] && ! grep -qx second "$TMP/sent" 2>/dev/null; do sleep .05; i=$((i + 1)); done; echo 0 > "$TMP/call.rc" ) & _w=$!
provide_wait_call 1
'''
        for name in ('bt.ask', 'call.ask'):
            with self.subTest(question=name):
                folder = self.home / ('gap-' + name)
                folder.mkdir()
                got = subprocess.run(['sh', '-c', script, 'monitor', str(REPO), str(folder)], env={**self.env, 'ASK': name},
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(got.returncode, 0, got.stderr)
                self.assertEqual((folder / 'sent').read_text().split(), ['first', 'second'])
                self.assertEqual([p.name for p in folder.iterdir() if '.ask' in p.name], [])

    def test_clock_cleanup_does_not_depend_on_signal_handlers(self):
        script = '''set -eu
REPO=$1; TMP=$2; PROVIDE_SECTIONS=notes
. "$REPO/src/mcp.sh"
mkfifo "$TMP/call.ticks"
( trap '' TERM; exec python3 -I -S "$REPO/lib/mcp_input.py" --ticks ) > "$TMP/call.ticks" & CALL_TICKER=$!
echo "$CALL_TICKER" > "$TMP/clock.pid"
exec 7<"$TMP/call.ticks"
IFS= read -r tick <&7
provide_stop_ticks
'''
        process = subprocess.Popen(['sh', '-c', script, 'monitor', str(REPO), str(self.home)],
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 0, err)
            self.assert_stopped(int((self.home / 'clock.pid').read_text()))
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate(timeout=10)
            process.stdout.close(); process.stderr.close()

        # A resource refusal can finish before the clock has finished starting.
        requests = [rpc(number, 'resources/read', uri='spark-shell://theme/rows/colors')
                    for number in range(1, 21)]
        replies = self.provider('theme', *requests)
        self.assertTrue(all(replies[request['id']]['error']['code'] == -32002 for request in requests))

    def test_portable_reader_requires_exact_request_and_cancellation_ids(self):
        script = '''set -e
REPO=$1; TMP=$HOME
. "$REPO/src/dialog.sh"
. "$REPO/src/mcp.sh"
provide_input_put() { printf '%s\\n' "$1"; }
while IFS= read -r line; do provide_input_portable_line "$line"; done
'''
        invalid = [1.25, True, None, {}, 9007199254740992]
        packets = [call(1,"notes_add",text="one")]
        packets += [rpc(99,"notifications/cancelled",requestId=1)]
        packets += [{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":value}} for value in invalid]
        packets += [call(value,"notes_add",text="invalid") for value in invalid]
        packets += [{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1.0}}]
        result = subprocess.run(["sh","-c",script,"fixture",str(REPO)],env=self.env,
                                input="".join(json.dumps(p)+"\n" for p in packets),text=True,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        lines = result.stdout.splitlines()
        self.assertTrue(lines[0].startswith("call "),lines)
        self.assertTrue(all(line.startswith("in ") for line in lines[1:-1]),lines)
        self.assertEqual(lines[-1],"cancel "+lines[0].split()[1])
        self.assertEqual(len(list(self.home.glob("pending.*"))),1)

    def test_an_interrupted_input_lock_clearer_is_recovered(self):
        spec = importlib.util.spec_from_file_location("mcp_input", REPO / "lib/mcp_input.py")
        framing = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(framing)
        lock = self.home / "in.lock"
        clearing = self.home / "in.lock.clear"
        lock.write_text("4194311\n\n")
        clearing.write_text("4194311\n\n")
        framing.clear_stale(str(lock))
        self.assertFalse(lock.exists())
        self.assertFalse(clearing.exists())

    def test_input_queue_is_bounded_and_consumed_space_is_reused(self):
        spec = importlib.util.spec_from_file_location('mcp_input', REPO / 'lib/mcp_input.py')
        framing = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(framing)
        release = threading.Event()
        with patch.object(framing, 'write_fifo', side_effect=lambda *_: release.wait()):
            outbox = framing.Outbox(str(self.home))
            try:
                for _ in range(512):
                    outbox.put(b'in {}')
                with self.assertRaises(OSError):
                    outbox.put(b'in {}')
                self.assertEqual(outbox.bytes, 2 * 1024 * 1024)
                self.assertFalse(list(self.home.glob('input.*')), 'no input or credentials persisted')
                release.set(); outbox.queue.join()
                outbox.put(b'in {}'); outbox.queue.join()
                self.assertEqual(outbox.bytes, 0)
            finally:
                release.set(); outbox.finish()

    def test_queued_input_does_not_delay_cancellation_and_preflight_is_timed(self):
        state = self.sound_fixture()
        fixture = self.home / 'bin/wpctl'
        code = fixture.read_text().replace('import json,os,pathlib,sys', 'import json,os,pathlib,sys,time')
        code = code.replace("if a[0]=='status':", "if (s.get('probe') and a[0]=='get-volume') or (not s.get('probe') and a[0]=='set-volume'):\n (p.parent/'probe.pid').write_text(str(os.getpid()))\n time.sleep(8)\nif a[0]=='status':")
        fixture.write_text(code)
        marker = self.home / 'probe.pid'
        for portable, probe in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(portable=portable, probe=probe):
                marker.unlink(missing_ok=True)
                state.write_text(json.dumps({'level':70,'muted':False,'probe':False}))
                wrapper = self.home / 'bin/python3'
                if portable:
                    wrapper.write_text('#!/bin/sh\ncase "$*" in *authorization.py*available*) exit 1;; esac\nexec ' + sys.executable + ' "$@"\n')
                    wrapper.chmod(0o700)
                else:
                    wrapper.unlink(missing_ok=True)
                process = subprocess.Popen([str(PROGRAM),'provide','output'], env=dict(self.env,SPARK_SHELL_CALL_TIMEOUT='2' if probe else '10'),
                    text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                messages = queue.Queue()
                reader = threading.Thread(target=lambda: [messages.put(json.loads(line)) for line in process.stdout], daemon=True)
                reader.start()
                def send(packet):
                    process.stdin.write(json.dumps(packet)+'\n'); process.stdin.flush()
                try:
                    send(rpc(0,'initialize',protocolVersion='2025-06-18',capabilities={},clientInfo={'name':'test','version':'0'}))
                    self.assertEqual(messages.get(timeout=10)['id'], 0)
                    state.write_text(json.dumps({'level':70,'muted':False,'probe':probe}))
                    send({'jsonrpc':'2.0','method':'notifications/initialized'})
                    send(call(1,'output_volume',volume=30))
                    until = time.monotonic()+5
                    while not marker.exists() and time.monotonic()<until:
                        time.sleep(.02)
                    self.assertTrue(marker.exists())
                    if probe:
                        result = messages.get(timeout=5)
                        self.assertEqual(result['result']['structuredContent']['status'],'unconfirmed')
                    else:
                        queued = rpc(2,'resources/read',uri='spark-shell://output/rows')
                        queued['params']['_meta'] = {'padding':'x'*60000}
                        send(queued)
                        send({'jsonrpc':'2.0','method':'notifications/cancelled','params':{'requestId':1}})
                        result = messages.get(timeout=5)
                        self.assertEqual(result['id'],2,'the cancelled call cannot finish before the queued read')
                    self.assertEqual(json.loads(state.read_text())['level'],70)
                    self.assert_stopped(int(marker.read_text()))
                finally:
                    process.stdin.close(); process.wait(timeout=15); reader.join(timeout=2)
                    process.stdout.close(); process.stderr.close()

    def test_memory_field_split_preserves_literals_empty_fields_and_shell_options(self):
        values = ['request', '"literal *?[a-z] id"', '',
                  json.dumps({'password': 'synthetic-secret ' + '*?[]\\$(touch should-not-execute)' * 1000}), '']
        for setting in ('unset IFS', 'IFS=,' ):
            for glob in ('set -f', 'set +f'):
                with self.subTest(setting=setting, glob=glob):
                    script = '''NL='
'
PROVIDE_SECTIONS=''
. "$1/src/mcp.sh"
saved=$1
SETTING
GLOB
before_ifs=${IFS-}; before_set=${IFS+x}; before_flags=$-
_parts=$(cat)
provide_fields 5 || exit 10
[ "$1" = "$saved" ] && [ "${IFS-}" = "$before_ifs" ] && [ "${IFS+x}" = "$before_set" ] && [ "$-" = "$before_flags" ] || exit 11
printf '%s\\0' "$_field1" "$_field2" "$_field3" "$_field4" "$_field5"
'''.replace('SETTING', setting).replace('GLOB', glob)
                    result = subprocess.run(['sh', '-c', script, 'memory-fields', str(REPO)], cwd=self.home,
                        env=self.env, input='\n'.join('.' + value for value in values).encode(), capture_output=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.split(b'\0')[:-1], [value.encode() for value in values])
                    self.assertFalse((self.home / 'should-not-execute').exists())

    def test_cancel_and_timeout_stop_the_worker_and_leave_an_unconfirmed_receipt(self):
        self.without_process_tools()
        started = 1.0   # seconds from the call to the native worker, as the cancelled call measures it here
        for cancel in (True, False):
            with self.subTest(cancel=cancel):
                if not (self.home / "sound.json").exists():
                    state = self.sound_fixture()
                    fixture = self.home / "bin/wpctl"
                    code = fixture.read_text().replace("import json,os,pathlib,sys", "import json,os,pathlib,sys,time")
                    code = code.replace(" if s.get('fail'): sys.exit(1)", " if s.get('hold'):\n  (p.parent/'worker.pid').write_text(str(os.getpid()))\n  time.sleep(60)\n if s.get('fail'): sys.exit(1)")
                    fixture.write_text(code)
                state.write_text(json.dumps({"level":70,"muted":False,"hold":True}))
                marker = self.home / "worker.pid"
                marker.unlink(missing_ok=True)
                # Cancellation is sent after the native worker starts. A short
                # timeout must not win that separate test before cancel arrives.
                # The timed out call has room for the worker's start: a fixed 2 s ended it before that on a slow
                # runner (CI job 160186052803, 2026-12-25)
                env = dict(self.env, SPARK_SHELL_CALL_TIMEOUT="30" if cancel else str(min(20, max(2, int(started * 4) + 1))))
                process = subprocess.Popen([str(PROGRAM),"provide","output"],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                messages = queue.Queue()
                def receive():
                    for line in process.stdout:
                        messages.put(json.loads(line))
                reader = threading.Thread(target=receive,daemon=True)
                reader.start()
                def send(packet):
                    process.stdin.write(json.dumps(packet)+"\n")
                    process.stdin.flush()
                try:
                    send(rpc(0,"initialize",protocolVersion="2025-06-18",capabilities={},clientInfo={"name":"test","version":"0"}))
                    self.assertEqual(messages.get(timeout=10)["id"],0)
                    send({"jsonrpc":"2.0","method":"notifications/initialized"})
                    called_at = time.monotonic()
                    send(call(1.0,"output_volume",volume=30))
                    end = time.monotonic()+30
                    while not marker.exists() and time.monotonic()<end:
                        time.sleep(0.02)
                    self.assertTrue(marker.exists(),"the native mutation started, call limit %s s, the first took %.1f s" % (env["SPARK_SHELL_CALL_TIMEOUT"], started))
                    worker_at = time.monotonic()
                    started = worker_at - called_at if cancel else started
                    if cancel:
                        cancelled_at = time.monotonic()
                        send({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}})
                        send(rpc(2,"ping"))
                        result = messages.get(timeout=10)
                        self.assertEqual(result.get("id"),2, {'reply': result, 'worker_seconds': worker_at - called_at,
                            'cancel_seconds': cancelled_at - called_at, 'reply_seconds': time.monotonic() - called_at})
                    else:
                        result = messages.get(timeout=30)
                        self.assertEqual(result["result"]["structuredContent"]["status"],"unconfirmed")
                    self.assertEqual(json.loads(state.read_text())["level"],70)
                    self.assert_stopped(int(marker.read_text()))
                    records = list((self.home / "state/spark-shell/operations").glob("*.json"))
                    self.assertTrue(records)
                    self.assertTrue(any(json.loads(p.read_text())["status"]=="unconfirmed" for p in records))
                finally:
                    process.stdin.close()
                    process.wait(timeout=15)
                    reader.join(timeout=2)
                    process.stdout.close()
                    process.stderr.close()


def archive_engine():
    spec = importlib.util.spec_from_file_location("archive", REPO / "lib/archive.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def zip_of(path, entries, password=False):
    """A zip of (name, bytes) entries, a link as (name, ('link', target)); password sets the encrypted flag."""
    import zipfile
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            if isinstance(data, tuple):
                info = zipfile.ZipInfo(name)
                info.external_attr = 0o120777 << 16
                info.create_system = 3
                z.writestr(info, data[1])
            else:
                z.writestr(name, data)
    if password:
        raw = bytearray(Path(path).read_bytes())
        for signature, at in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            i = 0
            while (i := raw.find(signature, i)) >= 0:
                raw[i + at] |= 1
                i += 4
        Path(path).write_bytes(bytes(raw))


def tar_of(path, entries, mode="w:gz"):
    """A tar of (name, bytes) entries: None a folder, ('link', target) a link, ('hard', member) a hard link."""
    import io
    import tarfile
    with tarfile.open(path, mode) as t:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            if isinstance(data, tuple):
                info.type = tarfile.SYMTYPE if data[0] == "link" else tarfile.LNKTYPE
                info.linkname = data[1]
                t.addfile(info)
            elif data is None:
                info.type = tarfile.DIRTYPE
                t.addfile(info)
            else:
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))


class Archives(unittest.TestCase):
    """lib/archive.py: an archive's members read, extracted beside it under a free name, files compressed to a zip;
    an untrusted archive refused whole, nothing made, when a member leaves the folder, a link points out, it has a
    password or it unpacks far past its size."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="archives-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def run_engine(self, *args):
        result = subprocess.run([sys.executable, "-I", str(REPO / "lib/archive.py"), *map(str, args)], capture_output=True, text=True, timeout=60)
        return result.returncode, (json.loads(result.stdout) if result.returncode == 0 else result.stderr.strip())

    def folder(self, name):
        d = self.root / name
        d.mkdir()
        return d

    def test_several_files_land_in_a_folder_named_after_the_archive_and_a_taken_name_gets_a_number(self):
        d = self.folder("several")
        zip_of(d / "trip-photos.zip", [("day-01.jpg", b"a" * 100), ("day-02.jpg", b"b" * 50), ("notes.txt", b"hi")])
        code, out = self.run_engine("extract", d / "trip-photos.zip", d)
        self.assertEqual((code, out["made"]), (0, str(d / "trip-photos")), out)
        self.assertEqual(sorted(p.name for p in (d / "trip-photos").iterdir()), ["day-01.jpg", "day-02.jpg", "notes.txt"])
        code, out = self.run_engine("extract", d / "trip-photos.zip", d)
        self.assertEqual(out["made"], str(d / "trip-photos 2"), "a name taken gets ' 2', as copy does")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["trip-photos", "trip-photos 2", "trip-photos.zip"], "no work folder is left")
        code, out = self.run_engine("list", d / "trip-photos.zip")
        self.assertEqual((out["files"], out["folders"], out["size"]), (3, 0, 152))
        self.assertEqual(sorted(m[0] for m in out["members"]), ["day-01.jpg", "day-02.jpg", "notes.txt"])

    def test_one_folder_at_the_top_and_a_file_compressed_alone_land_as_they_are(self):
        import gzip
        d = self.folder("top")
        tar_of(d / "spark-shell-0.190.tar.gz", [("spark-shell-0.190", None), ("spark-shell-0.190/README.md", b"# hi"), ("spark-shell-0.190/src/a.sh", b"echo")])
        code, out = self.run_engine("extract", d / "spark-shell-0.190.tar.gz", d)
        self.assertEqual(out["made"], str(d / "spark-shell-0.190"), out)
        self.assertEqual((d / "spark-shell-0.190/src/a.sh").read_text(), "echo")
        code, out = self.run_engine("list", d / "spark-shell-0.190.tar.gz")
        self.assertEqual((out["files"], out["folders"]), (2, 2))
        with gzip.open(d / "notes.txt.gz", "wb") as f:
            f.write(b"hello\n" * 10)
        self.assertEqual(self.run_engine("extract", d / "notes.txt.gz", d)[1]["made"], str(d / "notes.txt"))
        self.assertEqual(self.run_engine("extract", d / "notes.txt.gz", d)[1]["made"], str(d / "notes 2.txt"))
        self.assertEqual((d / "notes 2.txt").read_text(), "hello\n" * 10)

    def test_an_unsafe_archive_is_refused_whole_and_nothing_is_made(self):
        for name, entries, kind, why in [
            ("absolute", [("/etc/evil", b"x")], "tar", "an absolute path"),
            ("dotdot", [("a/../../evil", b"x")], "zip", "leaves its folder"),
            ("dotdot-tar", [("../evil", b"x")], "tar", "leaves its folder"),
            ("link-out", [("l", ("link", "../../etc/passwd"))], "tar", "outside its folder"),
            ("link-absolute", [("l", ("link", "/etc/passwd"))], "zip", "outside its folder"),
            # each link inside alone, out once followed through the other: judged as they stand on the disk
            ("link-chain", [("x/y/d", ("link", "../..")), ("l2", ("link", "x/y/d/../z")), ("f", b"1")], "tar", "outside its folder"),
            ("under-a-link", [("d", ("link", "sub")), ("sub", None), ("d/f", b"x")], "tar", "not a folder"),
            # one folder at the top lands as it is: its links are judged in it, not in the folder around it
            ("lone-folder-up", [("a", None), ("a/up", ("link", "..")), ("a/peek", ("link", "../secret.txt"))], "tar", "outside its folder"),
            ("lone-link", [("notes.txt", ("link", "secret.txt"))], "tar", "outside its folder"),
            ("windows-absolute", [("C:\\evil.txt", b"x")], "zip", "an absolute path"),
            ("backslash-up", [("a\\..\\..\\evil", b"x")], "zip", "leaves its folder"),
            ("control", [("a\nb", b"x")], "zip", "control character"),
        ]:
            with self.subTest(name):
                d = self.folder(name)
                archive = d / ("x.zip" if kind == "zip" else "x.tar.gz")
                (zip_of if kind == "zip" else tar_of)(archive, entries)
                code, out = self.run_engine("extract", archive, d)
                self.assertEqual(code, 1, out)
                self.assertIn(why, out)
                self.assertEqual([p.name for p in d.iterdir()], [archive.name], "nothing made, no work folder left")

    def test_a_password_and_a_bomb_are_refused(self):
        d = self.folder("password")
        zip_of(d / "secret.zip", [("a.txt", b"x")], password=True)
        for verb in ("extract", "list"):
            code, out = self.run_engine(verb, d / "secret.zip", *([d] if verb == "extract" else []))
            self.assertEqual(code, 1)
            self.assertIn("password", out)
        self.assertEqual([p.name for p in d.iterdir()], ["secret.zip"])
        engine = archive_engine()
        engine.BOMB_FLOOR = 1 << 20
        d = self.folder("bomb")
        zip_of(d / "bomb.zip", [("zeros", b"\0" * (2 << 20))])
        with self.assertRaises(engine.Refused) as refused:
            engine.extract(str(d / "bomb.zip"), str(d))
        self.assertIn("zip bomb", refused.exception.args[0])
        # a file compressed alone declares no size: counted as it is written
        import gzip
        with gzip.open(d / "zeros.gz", "wb") as f:
            f.write(b"\0" * (3 << 20))
        with self.assertRaises(engine.Refused):
            engine.extract(str(d / "zeros.gz"), str(d))
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["bomb.zip", "zeros.gz"])

    def test_a_file_that_is_no_archive_never_reaches_bsdtar(self):
        """bsdtar reads an mtree manifest too, whose members are this computer's files by path: one named .7z, .rar or
        .zip, or packed in zstd, must not bring a private file into what is extracted."""
        d = self.folder("manifest")
        outside = self.root / "outside.txt"
        outside.write_text("PRIVATE-BYTES\n")
        manifest = ("#mtree\n./notes.txt type=file contents=%s\n" % outside).encode()

        def nothing_private(where):
            for p in where.rglob("*"):
                if p.is_file() and p != outside:
                    self.assertNotIn(b"PRIVATE-BYTES", p.read_bytes(), p)
        for name in ("photos.7z", "photos.rar", "photos.zip", "photos.bin"):
            with self.subTest(name):
                (d / name).write_bytes(manifest)
                for verb in ("list", "extract"):
                    code, out = self.run_engine(verb, d / name, *([d] if verb == "extract" else []))
                    self.assertEqual(code, 1, out)
                    self.assertIn("it is not an archive this computer reads", out)
                self.assertEqual([p.name for p in d.iterdir()], [name], "nothing made, no work folder left")
                (d / name).unlink()
        # a zip Python cannot unpack goes to bsdtar only when it begins as a zip: a manifest with a zip's end does not
        engine = archive_engine()
        zip_of(d / "tail.zip", [("a.txt", b"x")])
        (d / "tail.zip").write_bytes(manifest + (d / "tail.zip").read_bytes())
        with patch.object(engine, "zip_members", side_effect=NotImplementedError), self.assertRaises(engine.Refused) as refused:
            engine.extract(str(d / "tail.zip"), str(d))
        self.assertIn("not an archive", refused.exception.args[0])
        (d / "tail.zip").unlink()
        # packed in zstd: unpacked by Python or by a program that reads no format inside, never by bsdtar
        packed = d / "photos.tar.zst"
        try:
            from compression import zstd
            packed.write_bytes(zstd.compress(manifest))
        except ImportError:
            if not shutil.which("zstd"):
                return
            subprocess.run(["zstd", "-q", "-o", str(packed)], input=manifest, check=True)
        for here in (engine.zstd_here, lambda: False):
            with self.subTest(zstd_in_python=here is engine.zstd_here), patch.object(engine, "zstd_here", here):
                try:
                    engine.extract(str(packed), str(d))
                except (engine.Refused, tarfile.TarError):
                    pass
                nothing_private(d)

    def test_a_tar_in_zstd_is_read_without_python_s_zstd(self):
        if not shutil.which("zstd"):
            self.skipTest("no zstd program here")
        d = self.folder("zstd")
        tar_of(d / "pkg.tar", [("pkg", None), ("pkg/a.txt", b"hello")], "w")
        subprocess.run(["zstd", "-q", "--rm", str(d / "pkg.tar"), "-o", str(d / "pkg.tar.zst")], check=True)
        engine = archive_engine()
        with patch.object(engine, "zstd_here", lambda: False):
            self.assertIn(".tzst", engine.formats())
            self.assertEqual(engine.listing(str(d / "pkg.tar.zst"))["files"], 1)
            self.assertEqual(engine.extract(str(d / "pkg.tar.zst"), str(d))["made"], str(d / "pkg"))
        self.assertEqual((d / "pkg/a.txt").read_text(), "hello")

    def test_a_folder_the_archive_only_implies_is_made_as_any_new_folder(self):
        """A zip written file by file lists no folders: they land with the mode a new folder gets, not the work's 700."""
        d = self.folder("implied")
        zip_of(d / "proj.zip", [("proj/readme.txt", b"hi"), ("proj/src/deep/a.c", b"int")])
        zip_of(d / "two.zip", [("one/a.txt", b"a"), ("b.txt", b"b")])
        old = os.umask(0o022)
        try:
            self.assertEqual(self.run_engine("extract", d / "proj.zip", d)[1]["made"], str(d / "proj"))
            self.assertEqual(self.run_engine("extract", d / "two.zip", d)[1]["made"], str(d / "two"))
        finally:
            os.umask(old)
        for made in ("proj", "proj/src", "proj/src/deep", "two", "two/one"):
            self.assertEqual(oct((d / made).stat().st_mode & 0o777), oct(0o755), made)

    def test_a_long_name_in_another_script_is_extracted_and_compressed(self):
        """80 characters of three bytes each and .zip: a name a folder takes, and with our mark before it one it does
        not. The leftover's name is cut by bytes."""
        d = self.folder("long")
        name = "\u5199" * 80
        zip_of(d / (name + ".zip"), [("a.txt", b"x"), ("b.txt", b"y")])
        code, out = self.run_engine("extract", d / (name + ".zip"), d)
        self.assertEqual((code, out["made"]), (0, str(d / name)), out)
        code, out = self.run_engine("compress", d, name + " 2.zip", d / name)
        self.assertEqual((code, out["made"]), (0, str(d / (name + " 2.zip"))), out)
        self.assertFalse([p for p in d.iterdir() if p.name.startswith(".")], "no work file left")
        engine = archive_engine()
        self.assertEqual(engine.cut("a" * 300), "a" * 200)
        self.assertEqual(engine.cut("\u5199" * 80), "\u5199" * 66, "whole characters")

    def test_links_inside_stay_links_and_mac_forks_stay_out(self):
        d = self.folder("links")
        tar_of(d / "x.tar", [("pkg", None), ("pkg/a.txt", b"x"), ("pkg/l", ("link", "a.txt")), ("pkg/h", ("hard", "pkg/a.txt"))], "w")
        self.assertEqual(self.run_engine("extract", d / "x.tar", d)[0], 0)
        self.assertEqual(os.readlink(d / "pkg/l"), "a.txt")
        self.assertEqual((d / "pkg/h").read_text(), "x")
        zip_of(d / "photos.zip", [("photos/a.jpg", b"x"), ("__MACOSX/photos/._a.jpg", b"y")])
        self.assertEqual(self.run_engine("extract", d / "photos.zip", d)[1]["made"], str(d / "photos"))
        self.assertFalse((d / "__MACOSX").exists())
        zip_of(d / "dots.zip", [(".config/a", b"x")])
        self.assertEqual(self.run_engine("extract", d / "dots.zip", d)[1]["made"], str(d / "dots"), "a hidden top item goes in a folder")

    def test_compress_keeps_links_inside_leaves_out_the_rest_and_extracts_back(self):
        import zipfile
        d = self.folder("compress")
        (d / "photos-2026/sub").mkdir(parents=True)
        (d / "photos-2026/a.jpg").write_bytes(b"jpeg" * 100)
        (d / "photos-2026/sub/b.txt").write_text("text")
        os.symlink("/etc/passwd", d / "photos-2026/outside")
        os.symlink("sub/b.txt", d / "photos-2026/inside")
        os.symlink("../../notes.txt", d / "photos-2026/sub/up")
        os.mkfifo(d / "photos-2026/pipe")
        (d / "notes.txt").write_text("n")
        code, out = self.run_engine("compress", d, "photos-2026.zip", d / "photos-2026")
        self.assertEqual(out["made"], str(d / "photos-2026.zip"), out)
        with zipfile.ZipFile(out["made"]) as z:
            self.assertEqual(sorted(z.namelist()), ["photos-2026/", "photos-2026/a.jpg", "photos-2026/inside", "photos-2026/sub/", "photos-2026/sub/b.txt"])
            self.assertEqual(z.read("photos-2026/inside"), b"sub/b.txt")
        code, out = self.run_engine("compress", d, "compress.zip", d / "photos-2026", d / "notes.txt")
        self.assertEqual(out["made"], str(d / "compress.zip"))
        self.assertEqual(self.run_engine("compress", d, "compress.zip", d / "notes.txt")[1]["made"], str(d / "compress 2.zip"))
        self.assertFalse([p for p in d.iterdir() if p.name.startswith(".")], "no work file left")
        e = self.folder("back")
        self.assertEqual(self.run_engine("extract", d / "compress.zip", e)[1]["made"], str(e / "compress"))
        self.assertEqual(os.readlink(e / "compress/photos-2026/inside"), "sub/b.txt")
        self.assertEqual((e / "compress/notes.txt").read_text(), "n")

    # --- #a4-archives: room to write, no leftovers
    def engine(self):
        """lib/archive.py in this process, so a test can say what the disk has free."""
        spec = importlib.util.spec_from_file_location("archive_engine", REPO / "lib/archive.py")
        archive = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(archive)
        return archive

    def disk(self, archive, free):
        """statvfs as the engine reads it: FREE() bytes this user may write, and far more free to root."""
        def statvfs(_path):
            return SimpleNamespace(f_frsize=4096, f_bsize=4096, f_bavail=free() // 4096, f_bfree=(free() + (1 << 40)) // 4096)
        return patch.object(archive.os, "statvfs", statvfs)

    def stream(self, d, size):
        """notes.txt.gz: a file whose size is known only once it is written."""
        import gzip
        path = d / "notes.txt.gz"
        with gzip.open(path, "wb") as f:
            f.write(b"x" * size)
        return path

    def aged(self, path, days):
        when = time.time() - days * 86400
        os.utime(path, (when, when), follow_symlinks=False)

    def test_a_stream_that_runs_out_of_room_stops_and_leaves_nothing(self):
        archive = self.engine()
        d = self.folder("room")
        path = self.stream(d, 5 << 20)
        reads = []

        def free():   # room enough for the first look, then the disk fills
            reads.append(1)
            return (1 << 30) if len(reads) < 3 else archive.ROOM - 1
        with self.disk(archive, free), self.assertRaises(archive.Refused) as said:
            archive.extract(str(path), str(d))
        self.assertEqual(said.exception.args[0], "there is not enough room on the disk")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["notes.txt.gz"], "what was written is removed")

    def test_a_stream_stops_with_the_room_kept_still_free_as_the_disk_fills_by_what_it_writes(self):
        archive = self.engine()
        d = self.folder("fills")
        path = self.stream(d, 10 << 20)
        start = archive.ROOM + (7 << 19)   # three and a half megabytes past the room kept
        seen = []

        def free():   # the disk as it fills: what the job has written is no longer free
            written = sum(f.stat().st_size for f in d.rglob("*") if f.is_file() and f.name != "notes.txt.gz")
            seen.append(start - written)
            return seen[-1]
        with self.disk(archive, free), self.assertRaises(archive.Refused):
            archive.extract(str(path), str(d))
        self.assertGreaterEqual(min(seen), archive.ROOM, "never less than the room kept free")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["notes.txt.gz"])

    def test_compress_sweeps_before_it_looks_at_the_room(self):
        archive = self.engine()
        d = self.folder("short")
        old = d / ".spark-part.big.zip.cd34ef56"
        old.write_bytes(b"o" * 4096)
        self.aged(old, 2)
        (d / "a.txt").write_text("a")
        with self.disk(archive, lambda: 0 if old.exists() else archive.ROOM + (1 << 20)):
            archive.compress(str(d), "a.zip", [str(d / "a.txt")])
        self.assertFalse(old.exists())

    def test_the_room_kept_is_64_mb_of_what_this_user_may_write(self):
        archive = self.engine()
        d = self.folder("margin")
        path = self.stream(d, 1000)
        with self.disk(archive, lambda: archive.ROOM - 4096), self.assertRaises(archive.Refused):
            archive.extract(str(path), str(d))   # root's reserve is far larger, and counts for nothing
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["notes.txt.gz"])
        with self.disk(archive, lambda: archive.ROOM + (1 << 20)):
            self.assertEqual(archive.extract(str(path), str(d))["made"], str(d / "notes.txt"))

    def test_a_job_sweeps_its_folders_old_marked_leftovers_and_keeps_the_rest(self):
        archive = self.engine()
        d = self.folder("sweep")
        path = self.stream(d, 10)
        old_dir = d / ".spark-part.trip.zip.ab12cd34"
        old_dir.mkdir()
        (old_dir / "half.jpg").write_bytes(b"h")
        old_file = d / ".spark-part.photos.zip.ef56gh78"
        old_file.write_bytes(b"z")
        new_file = d / ".spark-part.other.zip.ij90kl12"
        new_file.write_bytes(b"n")
        held = d / ".spark-part.slow.zip.mn34op56"
        held.write_bytes(b"s")
        own_unmarked = d / ".notes.txt.gz.qr78st90.part"   # v0.194's leftover of this job's own archive
        own_unmarked.mkdir()
        persons = d / ".notes.abcd1234.part"   # the person's own, in a common pattern
        persons.write_text("mine")
        for item in (old_dir, old_file, held, own_unmarked, persons):
            self.aged(item, 2)
        import fcntl
        lock = os.open(held, os.O_RDONLY)
        self.addCleanup(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)   # a running job's
        archive.extract(str(path), str(d))
        self.assertEqual(sorted(p.name for p in d.iterdir()),
                         sorted([new_file.name, held.name, persons.name, "notes.txt", "notes.txt.gz"]))
        self.assertEqual(persons.read_text(), "mine")

    def test_compress_sweeps_too_and_a_link_named_like_a_leftover_goes_as_a_link(self):
        archive = self.engine()
        d = self.folder("links")
        keep = self.folder("elsewhere")
        target = keep / "precious.txt"
        target.write_text("keep me")
        link = d / ".spark-part.trip.zip.uv12wx34"
        link.symlink_to(keep)
        self.aged(link, 2)
        file_link = d / ".photos.zip.yz56ab78.part"
        file_link.symlink_to(target)
        self.aged(file_link, 2)
        (d / "a.txt").write_text("a")
        made = archive.compress(str(d), "photos.zip", [str(d / "a.txt")])["made"]
        self.assertFalse(os.path.lexists(link) or os.path.lexists(file_link), "both links removed")
        self.assertEqual(target.read_text(), "keep me", "what they point to is untouched")
        self.assertEqual(sorted(p.name for p in keep.iterdir()), ["precious.txt"])
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["a.txt", Path(made).name])

    def test_a_leftover_of_ours_is_named_with_the_mark_and_locked_while_its_job_runs(self):
        archive = self.engine()
        d = self.folder("marked")
        path = self.stream(d, 10)
        seen = []
        real = archive.write_file

        def watch(dest, *rest):
            import fcntl
            work = Path(dest).parent
            fd = os.open(work, os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            seen.append(work.name)
            return real(dest, *rest)
        with patch.object(archive, "write_file", watch):
            archive.extract(str(path), str(d))
        self.assertRegex(seen[0], r"^\.spark-part\.notes\.txt\.gz\.[a-z0-9_]{8}$")



class ArchiveJobs(unittest.TestCase):
    """lib/archive_job.py (#a4-archive-jobs): an extract or a compress apart from the files page, one at a time; how
    far it is; a stop that ends it and leaves nothing; an id that names nothing else; a pid signalled only while the
    job's lock is held and it started when the job did; the session's end; a notification when no one looked."""

    SLOW = ("import sys, time; sys.path.insert(0, sys.argv[1]); import archive; real = archive.room\n"
            "def room(folder):\n    time.sleep(0.01); return real(folder)\n"
            "archive.room = room; archive.CHUNK = 64 << 10\n"
            "import archive_job; sys.exit(archive_job.main(sys.argv[2:]))")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="jobs-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.jobs = self.root / "jobs"
        self.jobs.mkdir(mode=0o700)
        self.work = self.root / "work"
        self.work.mkdir()
        self.said = self.root / "notified"
        fake = self.root / "bin"
        fake.mkdir()
        for name in ("notify-send", "osascript"):   # never the desktop's own: what a job would show is written down
            (fake / name).write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\n' % self.said)
            (fake / name).chmod(0o755)
        self.env = {**os.environ, "PATH": "%s:%s" % (fake, os.environ.get("PATH", "")), "SPARK_LANG": "en"}
        self.env.pop("WAYLAND_DISPLAY", None)
        self.procs = []
        self.addCleanup(self.reap)

    def reap(self):
        for proc in self.procs:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                proc.wait()

    def cli(self, *args):
        got = subprocess.run([sys.executable, "-I", str(REPO / "lib/archive_job.py"), *map(str, args)], capture_output=True, text=True,
                             timeout=30, env=self.env)
        return got.returncode, (json.loads(got.stdout) if got.returncode == 0 and got.stdout.startswith(("{", "[")) else (got.stdout + got.stderr).strip())

    def keeping(self, script):
        """A keep whose command is SCRIPT, standing where spark-shell does: its folder, its process, its id."""
        folder = self.root / "exhibitions"
        (folder / "works" / "one").mkdir(parents=True)
        command = self.root / "command"
        command.write_text("cd '%s' || exit 1\n%s" % (folder, script))
        job = self.cli("new", self.jobs, "keep", "Dawn", folder)[1]
        proc = subprocess.Popen([sys.executable, "-I", str(REPO / "lib/archive_job.py"), "run", str(self.jobs), job, "keep", str(folder), "dawn",
                                 str(command), "one:100", "two:900"], env=self.env, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(proc)
        return folder, proc, job

    def test_a_keep_says_how_far_it_is_and_a_stop_ends_its_git_and_leaves_what_was_kept(self):
        folder, proc, job = self.keeping("mkdir -p .new/two .new/fetch.git; head -c 300 /dev/zero > .new/fetch.git/pack\n"
                                         "sh -c 'echo $$ > ../git.pid; while :; do mkdir -p .new; echo x > .new/more; sleep 0.02; done' >/dev/null 2>&1 &\nwait\n")
        until = time.monotonic() + 15
        rec = {}
        while time.monotonic() < until and rec.get("done") != 400:
            rec = self.cli("status", self.jobs, job)[1]
            time.sleep(0.1)
        self.assertEqual((rec["state"], rec["done"], rec["total"]), ("running", 400, 1000), "the work in place, and what came of the next")
        self.assertEqual(self.cli("stop", self.jobs, job)[1]["state"], "stopped")
        proc.wait(timeout=10)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["works"], "what it was writing is gone")
        self.assertTrue((folder / "works" / "one").is_dir())
        git = int((self.root / "git.pid").read_text())
        until = time.monotonic() + 5
        while not self.gone(git) and time.monotonic() < until:
            time.sleep(0.05)
        self.assertTrue(self.gone(git), "its git ended")
        print("  ok   a keep says how far it is; its stop ends its git and leaves what was kept", flush=True)

    def test_a_keep_refused_says_the_commands_own_reason(self):
        _, proc, job = self.keeping("echo 'keeping Dawn: 1 KB'; echo 'spark-shell theme: two was not kept: its sha256 differs' >&2; exit 1\n")
        proc.wait(timeout=15)
        rec = self.cli("status", self.jobs, job)[1]
        self.assertEqual((rec["state"], rec["why"].split("\t")[-1]), ("failed", "two was not kept: its sha256 differs"))
        print("  ok   a keep refused says the command's own reason", flush=True)

    def archive(self, size=24 << 20):
        import gzip
        path = self.work / "big.txt.gz"
        with gzip.open(path, "wb", compresslevel=1) as f:
            f.write(b"x" * size)
        return path

    def start(self, path):
        code, job = self.cli("new", self.jobs, "extract", path.name)
        self.assertEqual(code, 0, job)
        job = str(job)
        proc = subprocess.Popen([sys.executable, "-I", "-c", self.SLOW, str(REPO / "lib"), "run", str(self.jobs), job, "extract", str(path), str(self.work)],
                                env=self.env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(proc)
        return job, proc

    def until(self, job, states, seconds=60, look=True):
        """The record once the job is in one of STATES; a slow runner has a minute, and an end of another kind fails at
        once with the record, so a red says which it was."""
        end = time.monotonic() + seconds
        rec = {}
        while time.monotonic() < end:
            rec = self.cli("status", self.jobs, job)[1] if look else json.loads((self.jobs / (job + ".json")).read_text())
            if rec["state"] in states:
                return rec
            if rec["state"] in ("done", "failed", "stopped", "ended"):
                self.fail("job %s ended %s, not %s: %s" % (job, rec["state"], states, rec))
            time.sleep(0.1)
        self.fail("job %s never reached %s: %s" % (job, states, rec))

    @staticmethod
    def gone(pid):
        """A process ended: no more, a zombie no one reaped, or one being reaped, which Linux shows as X for an instant after
        Z (318 of 20682, 2026-12-27; read as alive it failed the two stops' case twice in CI, #547). Without /proc (the
        Mac), only no more."""
        try:
            with open("/proc/%d/stat" % pid) as f:
                return f.read().rsplit(") ", 1)[1].split()[0] in ("Z", "X", "x")
        except (FileNotFoundError, ProcessLookupError):   # gone, or going as its stat is read (ESRCH)
            return True
        except OSError:
            pass
        try:
            os.kill(pid, 0)
            return False
        except ProcessLookupError:
            return True

    def leftovers(self):
        return sorted(p.name for p in self.work.iterdir() if p.name != "big.txt.gz")

    def mid_write(self, test, size=24 << 20):
        """A job caught while it writes: running, and its work folder holding something. "Running" comes before the
        first file, and a fast runner may end the job first; either way the round proves nothing, so it is done again,
        more than ten times fails, and the ok line says how many (red's rule, after the void row's empty sweep)."""
        for redone in range(11):
            job, proc = self.start(self.archive(size))
            end = time.monotonic() + 20
            while time.monotonic() < end:
                rec = self.cli("status", self.jobs, job)[1]
                if rec.get("state") == "running" and self.leftovers():
                    print("  ok   %s: caught mid-write, %d redone" % (test, redone), file=sys.stderr)
                    return job, proc
                if rec.get("state") not in ("waiting", "running"):
                    break
                time.sleep(0.005)
            self.reap()   # it ended first, or never wrote in time: its files go, and it starts again
            for leftover in self.leftovers():
                shutil.rmtree(self.work / leftover, ignore_errors=True) if (self.work / leftover).is_dir() else (self.work / leftover).unlink()
            self.cli("claim", self.jobs, job)
        self.fail("more than ten jobs ended before they were seen writing: this runner cannot prove %s" % test)

    def test_progress_rises_and_ends_at_done_and_the_list_says_so(self):
        job, proc = self.start(self.archive())
        self.until(job, ("running",))
        seen = []
        while True:
            rec = self.cli("status", self.jobs, job)[1]
            seen.append(rec["done"])
            if rec["state"] == "done":
                break
            self.assertEqual(rec["state"], "running")
            time.sleep(0.2)
        self.assertEqual(seen, sorted(seen), "it only rises")
        self.assertTrue(any(0 < d < 24 << 20 for d in seen), seen)
        self.assertEqual((rec["made"], rec["done"]), (str(self.work / "big.txt"), 24 << 20))
        self.assertEqual([r["state"] for r in self.cli("list", self.jobs)[1]], ["done"])
        proc.wait(timeout=10)
        self.assertFalse(self.said.exists(), "looked at all along: no notification")

    def test_stop_ends_the_job_within_2_s_and_leaves_no_partial(self):
        job, proc = self.mid_write("a stop ends the job")
        started = time.monotonic()
        code, rec = self.cli("stop", self.jobs, job)
        self.assertLess(time.monotonic() - started, 2.5)
        self.assertEqual((code, rec["state"]), (0, "stopped"))
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(proc.wait(timeout=5), 0)
        self.assertEqual(self.cli("stop", self.jobs, job)[1]["state"], "stopped", "a stop after the end changes nothing")

    def test_an_id_that_names_a_path_or_is_not_ours_is_refused_before_any_file_is_opened(self):
        (self.jobs / "x.json").write_text("{}")
        target = self.root / "elsewhere.json"
        target.write_text('{"state": "done", "name": "secret"}')
        link = "0123456789abcdef"
        (self.jobs / (link + ".json")).symlink_to(target)
        for bad in ("../x", "012345678901234", link, "0123456789ABCDEF", "0123456789abcdef0"):
            for act in ("status", "stop", "claim"):
                code, said = self.cli(act, self.jobs, bad)
                self.assertEqual((code, said), (1, "no such job"), (act, bad))
        self.assertIn("secret", target.read_text(), "the link's target untouched")
        loose = self.root / "loose"
        loose.mkdir(mode=0o755)
        self.assertEqual(self.cli("list", loose), (1, "the jobs folder is not ours"))

    def test_a_job_found_by_its_held_lock_after_a_restart_and_a_dead_one_swept_with_nothing_signalled(self):
        job, proc = self.mid_write("a job found by its lock after a restart")
        self.assertEqual(self.cli("status", self.jobs, job)[1]["state"], "running", "a new process finds it by its lock")
        os.killpg(proc.pid, signal.SIGKILL)   # it dies while no provider runs
        proc.wait()
        self.assertTrue(self.leftovers())
        sleeper = subprocess.Popen(["sleep", "30"], start_new_session=True)
        self.procs.append(sleeper)
        pid_file = self.jobs / (job + ".pid")
        from importlib import util
        spec = util.spec_from_file_location("archive_job_t", REPO / "lib/archive_job.py")
        engine = util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        pid_file.write_text("%d\t%s\n" % (sleeper.pid, engine.born(sleeper.pid)))   # its pid now someone else's
        code, rec = self.cli("stop", self.jobs, job)
        self.assertEqual((code, rec["state"]), (0, "ended"))
        self.assertIsNone(sleeper.poll(), "a free lock: nothing signalled")
        self.assertEqual(self.leftovers(), [], "its partial swept")

    def test_a_reused_pid_is_not_taken_for_the_job(self):
        code, job = self.cli("new", self.jobs, "extract", "a.zip")
        import fcntl
        lock = os.open(self.jobs / (job + ".lock"), os.O_RDWR)
        self.addCleanup(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX)   # held, as a live job's is
        sleeper = subprocess.Popen(["sleep", "30"], start_new_session=True)
        self.procs.append(sleeper)
        (self.jobs / (job + ".pid")).write_text("%d\tan earlier start\n" % sleeper.pid)
        self.cli("stop", self.jobs, job)
        self.assertIsNone(sleeper.poll(), "the pid started later than the job: not the job's")

    def test_with_no_one_looking_one_notification_says_how_it_ended(self):
        socket_path = self.root / "wayland-9"
        socket_path.write_text("")
        self.env["WAYLAND_DISPLAY"] = str(socket_path)
        job, proc = self.start(self.archive(2 << 20))
        self.assertEqual(proc.wait(timeout=30), 0)
        self.assertEqual(self.said.read_text().count("\n"), 1)
        self.assertIn("big.txt.gz is ready", self.said.read_text())

    def test_a_failed_job_s_notification_says_why_with_its_values_filled_in(self):
        socket_path = self.root / "wayland-9"
        socket_path.write_text("")
        self.env["WAYLAND_DISPLAY"] = str(socket_path)
        unsafe = self.work / "unsafe.tar.gz"
        tar_of(unsafe, [("/etc/evil", b"x")])
        job, proc = self.start(unsafe)
        self.assertEqual(proc.wait(timeout=30), 0)
        said = self.said.read_text()
        self.assertIn("unsafe.tar.gz did not finish", said)
        self.assertIn("it holds /etc/evil, an absolute path", said)
        self.assertNotIn("%s", said)
        job, proc = self.start(self.work / "gone.zip")   # no refusal of ours: the system's own words
        self.assertEqual(proc.wait(timeout=30), 0)
        self.assertIn("No such file", self.said.read_text())
        self.assertNotIn("%s", self.said.read_text())

    def test_the_session_gone_stops_the_job_within_5_s_with_no_partial(self):
        socket_path = self.root / "wayland-9"
        socket_path.write_text("")
        self.env["WAYLAND_DISPLAY"] = str(socket_path)
        job, proc = self.start(self.archive(64 << 20))
        self.until(job, ("running",), look=False)
        socket_path.unlink()
        started = time.monotonic()
        proc.wait(timeout=8)
        self.assertLess(time.monotonic() - started, 5)
        rec = json.loads((self.jobs / (job + ".json")).read_text())
        self.assertEqual((rec["state"], rec["why"]), ("stopped", "the session ended"))
        self.assertEqual(self.leftovers(), [])
        self.assertFalse(self.said.exists(), "a logout says nothing")

    def test_a_second_job_waits_for_the_first_and_then_runs(self):
        first, p1 = self.start(self.archive())
        self.until(first, ("running",))
        other = self.work / "two.txt.gz"
        os.link(self.work / "big.txt.gz", other)
        code, second = self.cli("new", self.jobs, "extract", other.name)
        p2 = subprocess.Popen([sys.executable, "-I", "-c", self.SLOW, str(REPO / "lib"), "run", str(self.jobs), second, "extract", str(other), str(self.work)],
                              env=self.env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p2)
        time.sleep(0.5)
        self.assertEqual(self.cli("status", self.jobs, second)[1]["state"], "waiting")
        self.assertEqual(self.until(first, ("done",))["state"], "done")
        self.assertEqual(self.until(second, ("done",))["made"], str(self.work / "two.txt"))

    def test_a_look_at_a_job_as_it_starts_does_not_stop_its_start(self):
        """A look at a job (its status, the page's row) holds the job's lock for an instant, shared, to see whether it
        is held. A job that took its lock with one try and no wait gave up when a look landed on that instant: its
        start failed without a word, and ten seconds later its record read "ended without finishing" (the reference
        machine's gate, 2026-12-13: the job before "a second job waits" never reached running). Held here as a look
        holds it, for half a second: the job waits for it and runs to its end."""
        import fcntl
        path = self.archive(4 << 20)
        code, job = self.cli("new", self.jobs, "extract", path.name)
        self.assertEqual(code, 0, job)
        job = str(job)
        look = os.open(self.jobs / (job + ".lock"), os.O_RDONLY)
        fcntl.flock(look, fcntl.LOCK_SH)
        try:
            proc = subprocess.Popen([sys.executable, "-I", "-c", self.SLOW, str(REPO / "lib"), "run", str(self.jobs), job, "extract", str(path), str(self.work)],
                                    env=self.env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.procs.append(proc)
            time.sleep(0.5)
            self.assertIsNone(proc.poll(), "the job gave up its start while a look held its lock")
        finally:
            fcntl.flock(look, fcntl.LOCK_UN)
            os.close(look)
        self.assertEqual(self.until(job, ("done",))["state"], "done")

    def test_two_stops_back_to_back_still_leave_nothing_ten_times(self):
        """Two TERMs, as a logout sends them (the desktop's end and the job's own watch) or two presses of Enter: the
        second must not cut the first's cleanup short. Started as the product starts it, through apart."""
        import tarfile
        archive = self.work / "many.tar"
        with tarfile.open(archive, "w") as tar:   # many files: the cleanup of a work folder takes a while
            data = bytes(4 << 10)
            for n in range(20000):
                info = tarfile.TarInfo("many/f%05d.bin" % n)
                info.size = len(data)
                tar.addfile(info, __import__("io").BytesIO(data))
        from importlib import util
        spec = util.spec_from_file_location("archive_job_two", REPO / "lib/archive_job.py")
        engine = util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        start = ('REPO=%s; . "$REPO/src/core.sh"; apart nice -n 10 python3 -I "$REPO/lib/archive_job.py" run "$1" "$2" extract "$3" "$4"'
                 ' </dev/null >/dev/null 2>&1 &' % REPO)
        # a round counts only when the first stop finds the job still writing; one the job wins (a fast runner ends the
        # extract first) proves nothing, so it is done again, and more than ten of those fail the test (red's rule)
        counted, redone = 0, 0
        while counted < 10:
            round_ = counted
            code, job = self.cli("new", self.jobs, "extract", archive.name)
            subprocess.run(["sh", "-c", start, "sh", str(self.jobs), job, str(archive), str(self.work)], env=self.env, check=True, timeout=30)
            def written():   # the files in its marked work folder so far
                parts = [p for p in self.work.iterdir() if p.name.startswith(".spark-part.")]
                return sum(1 for p in parts for _ in (p / "many").glob("*")) if parts and (parts[0] / "many").is_dir() else 0
            end = time.monotonic() + 20
            while written() < 1500 and time.monotonic() < end:
                time.sleep(0.005)
            pid = int((self.jobs / (job + ".pid")).read_text().split("\t")[0])
            found = written()
            writing = 0 < found < 20000 and json.loads((self.jobs / (job + ".json")).read_text())["state"] == "running"
            if writing:
                os.killpg(pid, signal.SIGTERM)
                time.sleep(0.002 * (round_ + 1))   # the second lands as the first's cleanup runs: 2 to 20 ms after (two at once merge into one)
                try:
                    os.killpg(pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass   # it had ended already
            # ended as the product sees it: its lock free; and its process gone or a zombie, since a container's PID 1,
            # which the job goes to once its starter's shell exits, reaps nothing (ci-containers-reap-nothing)
            asked = time.monotonic()
            left = [written()]   # the files in its work folder, now and each 5 s: down it cleans up, up it is deaf, still it is held
            ended = lambda: engine.alive(str(self.jobs), job) is None and self.gone(pid)
            over = ended()
            while not over and time.monotonic() < asked + 30:
                if time.monotonic() > asked + 5 * len(left):
                    left.append(written())
                time.sleep(0.02)
                over = ended()
            if not over:
                # what it was doing: once in CI, 2026-12-26 (job 160788840766), and the line said none of this
                rec = json.loads((self.jobs / (job + ".json")).read_text())
                self.fail("round %d: the job is still running %.1f s after %s with %d files written; its record %s, %s of %s; files there right after, each 5 s and now %s; its lock %s; %s" % (
                    round_, time.monotonic() - asked, "two stops" if writing else "NO stop was sent (it was not mid-write)", found, rec["state"], rec.get("done"), rec.get("total"), left + [written()],
                    "held" if engine.held(str(self.jobs), job) else "free", self.doing(pid)))
            rec = json.loads((self.jobs / (job + ".json")).read_text())
            if rec["state"] == "done":   # the job won: its folder goes, and the round is done again
                redone += 1
                if redone > 10:
                    self.fail("more than ten rounds ended before the first stop: this runner cannot prove two stops")
                shutil.rmtree(self.work / "many", ignore_errors=True)
                continue
            self.assertEqual((round_, rec["state"]), (round_, "stopped"))
            self.assertEqual((round_, self.leftovers()), (round_, ["many.tar"]), "no partial left")
            counted += 1
        print("  ok   two stops back to back leave nothing: 10 rounds stopped mid-write, %d redone" % redone, file=sys.stderr)

    def test_a_held_lock_keeps_a_job_alive_and_an_unread_start_signals_nothing(self):
        """Red's rule: a held lock alone means alive (never marked ended, nothing swept); a signal needs the lock and a
        matching start. A start that cannot be read (ps failing under load on the Mac) stops nothing and says so."""
        job, proc = self.mid_write("a held lock keeps a job alive")
        partial = self.leftovers()
        self.assertTrue(partial, "it was writing")
        from importlib import util
        spec = util.spec_from_file_location("archive_job_held", REPO / "lib/archive_job.py")
        engine = util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        read_born = engine.born
        engine.born = lambda pid: ""   # the start cannot be read
        rec = engine.status(str(self.jobs), job)
        self.assertEqual(rec["state"], "running", "a held lock: alive, not ended")
        self.assertTrue(self.leftovers(), "and nothing swept")
        with self.assertRaises(engine.Refused) as said:
            engine.stop(str(self.jobs), job)
        self.assertEqual(str(said.exception), "could not stop it, try again")
        self.assertIsNone(proc.poll(), "no signal went")
        self.assertEqual(json.loads((self.jobs / (job + ".json")).read_text())["state"], "running")
        engine.born = read_born   # read again: the same stop works
        asked = time.monotonic()
        if engine.stop(str(self.jobs), job)["state"] != "stopped":
            # still held after STOP_WAIT: "stopped" a while later is a runner whose disk was slow, and is said; "done", or no
            # end, is a stop that was lost, and stays red (Arch, job 160387966623, 2026-12-25: the log could not tell)
            while engine.held(str(self.jobs), job) and time.monotonic() - asked < 30:
                time.sleep(0.05)
            state = json.loads((self.jobs / (job + ".json")).read_text())["state"]
            self.assertEqual(state, "stopped", "%.1f s after the stop: a stop that was lost, not a slow one" % (time.monotonic() - asked))
            print("  ok   a stop answered running: the job was slow to end, stopped %.1f s after" % (time.monotonic() - asked), file=sys.stderr)
        self.assertEqual(proc.wait(timeout=5), 0)
        self.assertEqual(self.leftovers(), [])

    # The job's own program with its handler called while an object is taken down: Python drops an error raised there, so the
    # stop's own error never comes (2 of 1600 on the box, 2026-12-25, a file object's end), and each write of the record slow
    DROPS = ("import sys, time, signal; sys.path.insert(0, sys.argv[1]); import archive, archive_job\n"
             "archive.CHUNK = 64 << 10; archive_job.TELL_EVERY = 0; writes = archive_job.write\n"
             "def write(*a):\n    time.sleep(0.02); writes(*a)\n"
             "archive_job.write = write; plain = signal.signal\n"
             "def dropping(do):\n"
             "    class Ends:\n"
             "        def __init__(self, *a): self.a = a\n"
             "        def __del__(self): do(*self.a)\n"
             "    def handler(*a): Ends(*a)\n"
             "    return handler\n"
             "signal.signal = lambda n, do: plain(n, dropping(do) if callable(do) and n == signal.SIGTERM else do)\n")

    @staticmethod
    def doing(pid):
        """What a process is at, from /proc: its state, where it sleeps, its processor time, its pending and caught signals,
        and the machine's load. Never its arguments. Without /proc, its state alone."""
        said = []
        for name, keep in (("status", ("State", "Threads", "SigPnd", "ShdPnd", "SigBlk", "SigCgt")), ("wchan", None), ("stat", None)):
            try:
                text = Path("/proc/%d/%s" % (pid, name)).read_text(errors="replace")
            except OSError:
                continue
            if keep:
                said += [" ".join(line.split()) for line in text.splitlines() if line.split(":")[0] in keep]
            elif name == "stat":
                said.append("cpu ticks %s+%s" % tuple(text.rsplit(") ", 1)[1].split()[11:13]))
            else:
                said.append("wchan %s" % text)
        if not said:
            said = ["ps " + subprocess.run(["ps", "-o", "stat=,time=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()]
        return ", ".join(said + ["load %.1f %.1f" % os.getloadavg()[:2]])

    def stopped(self, test, kind, name, args, folder, more="", ready=None):
        """A job of KIND stopped twice while it works: it ends stopped, and FOLDER holds what it held."""
        there = sorted(p.name for p in folder.iterdir())
        job = str(self.cli("new", self.jobs, kind, name)[1])
        proc = subprocess.Popen([sys.executable, "-I", "-c", self.DROPS + more + "sys.exit(archive_job.main(sys.argv[2:]))", str(REPO / "lib"), "run",
                                 str(self.jobs), job, kind, *map(str, args)], env=self.env, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(proc)
        record = lambda: json.loads((self.jobs / (job + ".json")).read_text())
        ready = ready or (lambda: sorted(p.name for p in folder.iterdir()) != there)
        end = time.monotonic() + 20
        while time.monotonic() < end and not (record()["state"] == "running" and ready()):
            time.sleep(0.005)
        self.assertEqual(record()["state"], "running", "it was at work")
        asked = time.monotonic()
        for _ in range(2):   # a person presses twice: the second does no harm
            self.cli("stop", self.jobs, job)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass
        self.assertEqual(record()["state"], "stopped", "%.1f s after the stop: it was lost" % (time.monotonic() - asked))
        self.assertEqual(sorted(p.name for p in folder.iterdir()), there, "nothing of it is left")
        print("  ok   %s: stopped %.1f s after" % (test, time.monotonic() - asked), file=sys.stderr)

    def test_a_stop_whose_error_python_drops_is_taken_by_an_extract(self):
        path = self.archive(8 << 20)
        self.stopped("a stop Python drops, an extract", "extract", path.name, (path, self.work), self.work)

    def test_a_stop_whose_error_python_drops_is_taken_by_a_compress(self):
        (self.root / "in.bin").write_bytes(os.urandom(8 << 20))
        self.stopped("a stop Python drops, a compress", "compress", "in.zip", (self.work, "in.zip", self.root / "in.bin"), self.work)

    def test_a_stop_whose_error_python_drops_is_taken_before_empty_files_are_put_in_place(self):
        """Files with nothing in them move no bytes, so no piece looks for the stop: the last look before the place does."""
        import io, tarfile
        path = self.work / "empty.tar"
        with tarfile.open(path, "w") as t:
            for k in range(300):
                t.addfile(tarfile.TarInfo("all/%d" % k), io.BytesIO())
        self.stopped("a stop Python drops, empty files", "extract", path.name, (path, self.work), self.work,
                     "wrote = archive.write_file\ndef write_file(*a):\n    time.sleep(0.005); return wrote(*a)\narchive.write_file = write_file\n")

    def test_a_stop_whose_error_python_drops_is_taken_by_a_keep(self):
        folder = self.root / "exhibitions"
        (folder / "works" / "one").mkdir(parents=True)
        command = self.root / "command"
        command.write_text("cd '%s' || exit 1\nmkdir .new; : > '%s'; sleep 60\n" % (folder, self.root / "begun"))
        self.stopped("a stop Python drops, a keep", "keep", "Dawn", (folder, "dawn", command, "one:100", "two:900"), folder,
                     ready=lambda: (self.root / "begun").exists())

    def test_a_stop_is_said_though_its_folder_cannot_be_listed_any_more(self):
        """The folder is swept once after a stop: one that cannot be read then must not take the record's "stopped" with it."""
        path = self.archive(8 << 20)
        self.stopped("a stop whose folder cannot be listed", "extract", path.name, (path, self.work), self.work,
                     "def sweep_partial(d, rec):\n    raise PermissionError(13, 'Permission denied', rec['where'])\narchive_job.sweep_partial = sweep_partial\n")

    def test_a_stop_right_after_the_work_folder_is_made_leaves_none(self):
        """The folder is there before the job has its name to remove it by: 37 of 1200 stops at that instant left one."""
        path = self.archive(8 << 20)
        self.DROPS = self.DROPS.replace("plain(n, dropping(do)", "plain(n, do")
        self.DROPS = self.DROPS.replace(" if callable(do) and n == signal.SIGTERM else do)", ")")
        self.stopped("a stop as the work folder is made", "extract", path.name, (path, self.work), self.work,
                     "make = archive.tempfile.mkdtemp\ndef mkdtemp(**k):\n    made = make(**k); time.sleep(1); return made\narchive.tempfile.mkdtemp = mkdtemp\n")

    def test_an_ended_job_is_claimed_once_and_a_running_one_is_not(self):
        job, proc = self.mid_write("a running job is not claimed")
        self.assertEqual(self.cli("claim", self.jobs, job), (1, "the job is still running"))
        self.until(job, ("done",))
        code, rec = self.cli("claim", self.jobs, job)
        self.assertEqual((code, rec["state"], rec["made"]), (0, "done", str(self.work / "big.txt")))
        self.assertEqual(self.cli("claim", self.jobs, job), (1, "no such job"), "once: the second finds nothing")
        self.assertEqual(self.cli("list", self.jobs), (0, []))
        self.assertEqual(sorted(p.name for p in self.jobs.iterdir()), ["run.lock"])

    def test_a_folders_read_claims_the_job_that_ended_writing_there_and_a_day_unshown_goes(self):
        job, proc = self.start(self.archive(1 << 20))
        self.until(job, ("done",), look=False)
        self.assertEqual(self.cli("claim-in", self.jobs, self.root / "elsewhere"), (0, {}), "another folder's read takes nothing")
        code, rec = self.cli("claim-in", self.jobs, self.work)
        self.assertEqual((code, rec["state"]), (0, "done"))
        self.assertEqual(self.cli("claim-in", self.jobs, self.work), (0, {}), "once")
        old, proc = self.start(self.archive(1 << 20))
        self.until(old, ("done",), look=False)
        stale = time.time() - 2 * 86400
        os.utime(self.jobs / (old + ".json"), (stale, stale))
        self.assertEqual(self.cli("list", self.jobs), (0, []), "a day unshown: it goes without being shown")
        self.assertFalse((self.jobs / (old + ".json")).exists())


if __name__ == "__main__":
    unittest.main()
