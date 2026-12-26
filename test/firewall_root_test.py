#!/usr/bin/env python3
"""The fixed firewall permission boundary accepts no general root operation."""
from contextlib import ExitStack, nullcontext, redirect_stdout, redirect_stderr
import copy
import io
import json
import os
from pathlib import Path
import py_compile
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
import firewall_root as root
from firewall_nft import Refused
from firewall_transaction import POLICY_OFF


def request(**changes):
    return dict({'action': 'apply', 'reference': 'firewall:' + 'a' * 64,
                 'receipt': 'b' * 64, 'policy': POLICY_OFF, 'seconds': 30}, **changes)


class Boundary(unittest.TestCase):
    def test_observation_bounds_snapshots_and_a_consumer_that_stops_reading(self):
        for size, message in ((70000, 'snapshot exceeds'), (60000, 'consumer stopped')):
            reader, writer = os.pipe()
            started = time.monotonic()
            try:
                with patch.object(root.sys, 'stdout', SimpleNamespace(fileno=lambda: writer)), \
                        patch.object(root, 'run', return_value={'fixture': 'x' * size}), \
                        patch.object(root.time, 'sleep'), self.assertRaisesRegex(root.PermissionRefused, message):
                    root.observe(Mock(), object())
                self.assertLess(time.monotonic() - started, 4)
            finally:
                os.close(reader); os.close(writer)

    def test_status_is_a_separate_exact_read_operation(self):
        self.assertIsNone(root.arguments(['status']))
        self.assertIsNone(root.arguments(['status', 'observe']))
        for args in ([], ['status', '{}'], ['status', 'change'], ['status '], ['--status'],
                     ['status', 'observe', '{}'], ['status', 'observe', 'change'], ['status', 'observe', '600'],
                     ['change'], ['change', '{}', '{}'], ['change', 'x' * 65537]):
            with self.subTest(args=args[:1]), self.assertRaises(root.PermissionRefused):
                root.arguments(args)

    def test_only_complete_public_fixed_changes_are_accepted(self):
        for action in ('apply', 'confirm', 'cancel', 'undo', 'reconcile', 'adopt'):
            value = request(action=action, policy=POLICY_OFF if action == 'apply' else None)
            self.assertEqual(root.arguments(['change', json.dumps(value)]), value)
        for value in (request(action='exec'), request(policy={'command': 'whoami'}),
                      request(reference='firewall:label'), request(receipt='a' * 63),
                      request(seconds=True), request(action='confirm'),
                      request(action='cancel', policy=None, seconds=31),
                      dict(request(), path='/etc/nftables.conf'), dict(request(), password='private')):
            with self.subTest(keys=list(value)), self.assertRaises((root.PermissionRefused, Refused)):
                root.arguments(['change', json.dumps(value)])
        for value in ('{"action":1,"action":2}', 'NaN', '[', '[' * 2000):
            with self.assertRaises(root.PermissionRefused):
                root.arguments(['change', value])

    def test_bootstrap_refuses_links_writable_ancestors_and_foreign_owners(self):
        target = root.HELPER
        for where in (target, target.parent, target.parent.parent, Path('/usr')):
            for kind in ('link', 'writable', 'owner', 'hardlink'):
                if kind == 'hardlink' and where != target:
                    continue
                def metadata(path):
                    result = SimpleNamespace(st_mode=(stat.S_IFREG | 0o755) if path == target else (stat.S_IFDIR | 0o755),
                                             st_uid=0, st_nlink=1)
                    if path == where:
                        if kind == 'link': result.st_mode = stat.S_IFLNK | 0o777
                        elif kind == 'writable': result.st_mode |= 0o020
                        elif kind == 'owner': result.st_uid = 1001
                        else: result.st_nlink = 2
                    return result
                with self.subTest(where=where, kind=kind), patch.object(Path, 'lstat', metadata), \
                        self.assertRaises(root.PermissionRefused):
                    root.trusted(target)

    def invoke(self, args, permission=None, outcome=None):
        permission = permission or SimpleNamespace(administrator=Mock(), lifetime=lambda: nullcontext(),
            PermissionRefused=ValueError, Cancelled=type('Cancelled', (BaseException,), {}))
        out, err = io.StringIO(), io.StringIO()
        with patch.object(root, '__file__', str(root.HELPER)), patch.object(root, 'installation'), \
                patch.object(root.os, 'geteuid', return_value=0), patch.object(root.sys, 'flags', SimpleNamespace(isolated=True)), \
                patch.object(root.sys, 'dont_write_bytecode', False), patch.object(root.sys, 'argv', ['helper', *args]), \
                patch.object(root, 'machine_namespace'), patch.object(root, 'backend', return_value=(permission, SimpleNamespace(Refused=Refused))), \
                patch.object(root, 'run', side_effect=outcome, return_value={'status': 'verified'}) as run, \
                patch.dict(os.environ, PKEXEC_UID='1001', SUDO_UID='1002', PYTHONPATH='/untrusted'), \
                redirect_stdout(out), redirect_stderr(err):
            code = root.main()
            self.assertEqual(set(os.environ), {'PATH', 'LC_ALL'})
        return code, json.loads(out.getvalue()), err.getvalue(), run, permission

    def test_relative_unexecutable_or_oversized_helpers_are_refused(self):
        with self.assertRaisesRegex(root.PermissionRefused, 'fixed installation path'):
            root.trusted('lib/firewall_root.py')
        with tempfile.TemporaryDirectory() as directory:
            helper = Path(directory)/'helper'
            helper.write_text('')
            helper.chmod(0o644)
            with patch.object(root, 'HELPER', helper), patch.object(root, 'trusted'):
                with self.assertRaisesRegex(root.PermissionRefused, 'not executable'):
                    root.installation()
                (Path(directory)/(root.MODULES[0] + '.py')).write_bytes(b'#' * (1024 * 1024 + 1))
                with patch.dict(sys.modules), self.assertRaisesRegex(root.PermissionRefused, 'exceeds its supported size'):
                    root.backend()

    def refused_main(self, euid=0, caller='1001'):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(root, '__file__', str(root.HELPER)), patch.object(root, 'installation'), \
                patch.object(root.os, 'geteuid', return_value=euid), patch.object(root.sys, 'flags', SimpleNamespace(isolated=True)), \
                patch.object(root.sys, 'argv', ['helper', 'status']), \
                patch.object(root, 'machine_namespace', side_effect=AssertionError('helper started')), \
                patch.dict(os.environ, PKEXEC_UID=caller), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(root.main(), 1)
        return err.getvalue()

    def test_the_callers_umask_never_reaches_root_files(self):
        masks = []
        def outcome(*_):
            masks.append(os.umask(0o077))
            os.umask(masks[-1])
            return {'status': 'verified'}
        previous = os.umask(0o277)
        try:
            code = self.invoke(['status'], outcome=outcome)[0]
        finally:
            os.umask(previous)
        self.assertEqual((code, masks), (0, [0o077]))

    def test_the_helper_runs_only_as_installed_root_for_a_valid_caller(self):
        self.assertIn('use the installed native firewall permission helper', self.refused_main(euid=1000))
        for caller in ('01', '-1', '4294967296', '1 '):
            with self.subTest(caller=caller):
                self.assertIn('authentication caller is unavailable', self.refused_main(caller=caller))

    def test_system_namespace_is_checked_for_both_network_and_user(self):
        for changed in ('net', 'user'):
            def metadata(path):
                return SimpleNamespace(st_dev=1, st_ino=2 if path == '/proc/self/ns/' + changed else 1)
            with self.subTest(changed=changed), patch.object(root.os, 'stat', side_effect=metadata), \
                    self.assertRaises(root.PermissionRefused):
                root.machine_namespace()


class StatusNeverWrites(unittest.TestCase):
    def test_status_leaves_an_interrupted_change_for_the_next_authorized_change(self):
        import firewall_client
        import firewall_state as state
        from firewall_journal import Journal
        from firewall_transaction import specification
        sys.path.insert(0, str(REPO / 'test'))
        from firewall_state_test import observation
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory())) / 'firewall'
        spec = specification(POLICY_OFF, dict(POLICY_OFF, enabled=True))
        initial, trial = observation(), observation(spec, active=True, generation=11)
        confirmed = observation(spec, generation=12, confirmed=True)
        for fixture in (initial, trial, confirmed):
            fixture['snapshot'].update(other_tables=[], other_chains=[])
        # The interrupted apply reached the kernel; its completion write did not.
        with Journal(directory, lambda: None) as journal:
            journal.save(state.record({'version': 1, 'current': None, 'last': None, 'pending': {
                'action': 'apply', 'spec': spec, 'confirmed': False, 'before': initial['binding'],
                'receipt': 'b' * 64, 'anchor': None}}))
        world = {'now': trial}
        native, authorized, module = Mock(), Mock(), MagicMock()
        module.__enter__.return_value = module
        native.transaction.side_effect = lambda *_: world.update(now=confirmed)
        owners = {'firewalld': {'service': 'unknown', 'configured_backend': 'unknown', 'nft_table': 'not-observed'},
                  'ufw': {'configured_enabled': 'unknown', 'ipv4_chains': 'not-observed', 'ipv6_chains': 'not-observed'},
                  'legacy': {'ipv4_filter_table': 'unknown', 'ipv6_filter_table': 'unknown'}}
        for context in (patch.object(root, 'DIRECTORY', directory), patch.object(root, 'trusted'),
                        patch('firewall_nft.Nft', return_value=native), patch('firewall_identity.Module', return_value=module),
                        patch('firewall_owners.evidence', return_value=owners),
                        patch.object(state.Firewall, 'observed', lambda *_, **__: copy.deepcopy(world['now'])),
                        patch.object(state, 'confirmation', return_value=['compiled']), patch.object(state, 'revalidate')):
            stack.enter_context(context)
        def files():
            return {path.name: (path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns) for path in directory.iterdir()}
        before = files()
        status = firewall_client.state(root.run(None, authorized, state))
        self.assertEqual(files(), before, 'status wrote the root journal')
        native.transaction.assert_not_called()
        authorized.assert_not_called()
        self.assertEqual((status['status'], status['interrupted']), ('trial', 'b' * 64))
        self.assertEqual(root.run(None, authorized, state), status)
        self.assertEqual(files(), before)
        # The next authorized change records the interrupted outcome with its own.
        request = {'action': 'confirm', 'reference': status['reference'], 'receipt': 'c' * 64, 'policy': None, 'seconds': 30}
        self.assertEqual(root.run(request, authorized, state), {'receipt': 'c' * 64, 'status': 'confirmed'})
        authorized.assert_called()
        native.transaction.assert_called_once()
        durable = json.loads((directory / 'state.json').read_text())
        self.assertIsNone(durable['pending'])
        self.assertEqual((durable['current']['receipt'], durable['current']['confirmed']), ('c' * 64, True))
        after = firewall_client.state(root.run(None, authorized, state))
        self.assertEqual((after['status'], after['interrupted']), ('confirmed', None))
        # A first status read creates no journal folder, lock or record.
        world['now'] = initial
        with patch.object(root, 'DIRECTORY', directory.with_name('fresh')):
            self.assertEqual(root.run(None, authorized, state)['status'], 'unmanaged')
        self.assertFalse(directory.with_name('fresh').exists())


class Installation(unittest.TestCase):
    def setUp(self):
        # Exercise the shared installer through its real shell entry points.
        sys.path.insert(0, str(REPO / 'test'))
        import network_root_test
        self.fixture = network_root_test.Installation()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.script = self.fixture.script.replace('dhcpcd() { :; }', 'dhcpcd() { :; }\nnft() { exit 98; }')
        # the status rule is rendered and written as the drives' rule is; the rows it says are kept to read
        self.fixture.script = self.fixture.script.replace('row() { :; }\nok() { :; }', '''row() { printf '%s %s %s\\n' "$1" "$2" "$3" >> "$TMP/rows.log"; }
ok() { printf 'ok %s %s\\n' "$1" "$2" >> "$TMP/rows.log"; }
chk() { printf '%s %s %s -- %s\\n' "$2" "$1" "$3" "${4:-}"; }
render_sed() { printf '%s\\n' "$1" > "$TMP/render.sed" && sed -f "$TMP/render.sed" "$2"; }
esc() { printf '%s' "$1"; }
root_try() { root_do mkdir -p "$(dirname "$2")" && cp "$1" "$2" && chmod "${3:-0644}" "$2"; }''')
        self.assertIn('render_sed()', self.fixture.script)
        # console.sh holds the look at a rule in a folder closed to other accounts; the stand-ins below come after it
        self.fixture.script = self.fixture.script.replace('. "$REPO/src/devices.sh"\n',
            'CONFIG_DIR=$NETWORK_TMP/config\n. "$REPO/src/console.sh"\n. "$REPO/src/devices.sh"\n. "$REPO/src/rows.sh"\n. "$REPO/src/firewall.sh"\nSCRUB_JQ=.\n')
        self.assertIn('. "$REPO/src/console.sh"', self.fixture.script)
        self.folder = self.fixture.root / 'usr/libexec/spark-shell/firewall'
        self.files = [self.folder / (name + '.py') for name in ('firewall_root', *root.MODULES)]
        self.files.append(self.fixture.root / 'usr/share/polkit-1/actions/ai.forgewright.spark-shell.firewall.policy')
        self.rule = self.fixture.root / 'etc/polkit-1/rules.d/50-spark-shell-firewall.rules'
        self.record = self.fixture.base / 'state/firewall.polkit'

    def call(self, action='firewall_permissions_apply', **env):
        self.fixture.call(action, **env)

    def said(self, action, *arguments, **env):
        result = subprocess.run(['sh', '-c', self.fixture.script.replace('"$1"\n', '"$@"\n'), 'fixture', action, *arguments],
            capture_output=True, text=True, timeout=10,
            env={**os.environ, 'NETWORK_TMP': str(self.fixture.base), 'NETWORK_REPO': str(REPO), **env})
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def rows(self):
        log = self.fixture.base / 'rows.log'
        text = log.read_text() if log.exists() else ''
        log.unlink(missing_ok=True)
        return text

    def test_no_logind_takes_a_rule_to_read_the_status_and_off_removes_it_by_its_record(self):
        # Void with seatd, the reference machine: polkit sees no active session, so the status read was refused and
        # the page was one line (v0.179 to v0.183). The rule lets the desktop's user read; a change still asks.
        self.assertEqual(self.said('firewall_setup_need'), "the firewall helper is missing or old")
        self.assertEqual(self.said('firewall_check'),
            "warn firewall the firewall is not set up: the firewall helper is missing or old -- spark-shell on desktop")
        self.call()
        self.assertTrue(all(path.is_file() for path in self.files))
        rule = self.rule.read_text()
        user = subprocess.check_output(['id', '-un'], text=True).strip()
        self.assertIn('subject.user == "' + user + '"', rule)
        self.assertIn('action.id == "ai.forgewright.spark-shell.firewall.status"', rule)
        self.assertNotIn('@', rule.replace('"' + user + '"', ''))
        self.assertEqual(rule.count('polkit.Result.YES'), 1, 'the status read alone')
        self.assertNotIn('firewall.change', rule)
        self.assertTrue(self.record.read_text().strip())
        self.assertIn("ok firewall you read the firewall's status without a password", self.rows())
        self.assertEqual(self.said('firewall_setup_need'), '')
        self.assertEqual(self.said('firewall_check'), 'ok firewall the firewall is read and changed through its helper --')
        # again: found as written, written by no one
        before = self.rule.stat().st_mtime_ns
        self.call()
        self.assertEqual(self.rule.stat().st_mtime_ns, before)
        # a rule the administrator changed is theirs: never written over, never removed
        self.rule.write_text(rule + '// mine\n')
        self.call()
        self.assertIn('// mine', self.rule.read_text())
        self.assertIn('todo firewall the native firewall policy rule changed; it is preserved', self.rows())
        self.call('firewall_permissions_off')
        self.assertTrue(self.rule.exists())
        self.rule.write_text(rule)
        self.call('firewall_permissions_off')
        self.assertFalse(self.rule.exists())
        self.assertFalse(self.record.exists())

    def test_off_takes_the_record_folder_and_a_later_off_asks_for_no_root(self):
        asked = 'need() { echo asked; }; seat_root() { echo root; }; '
        for domain in ('network', 'firewall'):
            with self.subTest(domain=domain):
                folder = self.fixture.base / 'state' / (domain + '.helper')
                self.call(domain + '_permissions_apply')
                self.assertTrue(any(folder.iterdir()))
                self.assertEqual(self.said('eval', asked + 'native_permissions_off ' + domain), 'asked\nroot')
                self.assertFalse(folder.exists(), 'the record folder goes with its last record')
                self.assertEqual(self.said('eval', asked + 'native_permissions_off ' + domain), '')
                folder.mkdir()   # the empty folder an off before this fix left
                self.assertEqual(self.said('eval', asked + 'native_permissions_off ' + domain), '')

    def test_logind_needs_no_rule_and_one_written_before_goes_when_logind_comes(self):
        self.call()
        self.assertTrue(self.rule.is_file())
        (self.fixture.root / 'run/systemd/seats').mkdir(parents=True)   # elogind installed since
        self.call()
        self.assertFalse(self.rule.exists())
        self.assertFalse(self.record.exists())
        self.assertEqual(self.said('firewall_setup_need'), '')
        self.call()
        self.assertFalse(self.rule.exists())

    def test_what_is_missing_is_said_once_with_the_way_to_set_it_up(self):
        self.assertEqual(self.said('firewall_setup_need'), "the firewall helper is missing or old")
        state = self.fixture.base / 'answer.json'
        # a helper that is not installed: the page offers the way, system's check, and says the reason whole
        state.write_text(json.dumps({'status': 'failed', 'receipt': 'install the native firewall permission helper with spark-shell on desktop'}))
        page = json.loads(self.said('firewall_unavailable', str(state)))
        self.assertEqual(page['state'], 'not set up')
        self.assertEqual([(row['id'], row.get('children')) for row in page['rows']],
            [('firewall:setup', 'spark-shell://system/rows/check'), ('firewall:unavailable', None)])
        self.assertEqual([row['text'] for row in page['rows']],
            ['set up the firewall', 'the firewall helper is missing or old'])
        # a helper that answered: what it waits for is the page, never the set-up row
        # a read polkit allowed with no prompt is loading; one the person's Enter asked for waits for authorization
        asked = self.fixture.base / 'firewall.asked'
        for status, words, by in (('pending', 'loading\u2026', False), ('pending', 'waiting for authorization', True),
                                  ('unconfirmed', 'going back not confirmed', False)):
            asked.write_text('') if by else asked.unlink(missing_ok=True)
            state.write_text(json.dumps({'status': status, 'receipt': 'r' * 500}))
            page = json.loads(self.said('firewall_unavailable', str(state), FIREWALL_TMP=str(self.fixture.base)))
            self.assertEqual((page['state'], len(page['rows'])), (words, 1))
        asked.unlink(missing_ok=True)
        # set up, and a read that failed: the reason is the row's own words, whole (it was a column cut short)
        self.call()
        reason = 'native firewall authentication was denied or no agent is available'
        state.write_text(json.dumps({'status': 'failed', 'receipt': reason}))
        page = json.loads(self.said('firewall_unavailable', str(state)))
        self.assertEqual((page['state'], [row['text'] for row in page['rows']]), ('not available', [reason]))

    def test_on_and_off_is_the_one_switch_every_page_has_and_a_trial_has_none(self):
        state = self.fixture.base / 'rows.json'
        policy = {'enabled': True, 'inbound': 'deny', 'outbound': 'accept', 'rules': []}
        page = {'reference': 'ref', 'status': 'confirmed', 'policy': policy, 'saved_policy': None, 'undo_policy': None, 'unresolved': None,
                'interrupted': None, 'native_owners': {}, 'other_tables': 0, 'other_filter_hooks': 0, 'trial_remaining_ms': 9000}
        target = {'target': 'ref'}
        for enabled in (True, False):
            state.write_text(json.dumps(dict(page, policy=dict(policy, enabled=enabled))))
            row = json.loads(self.said('firewall_rows', str(state)))['rows'][0]
            self.assertEqual((row['text'], row['tool'], row['columns'], row['switch']), ('firewall', None, [], {'on': enabled,
                'turn_on': {'name': 'firewall_enable', 'arguments': target}, 'turn_off': {'name': 'firewall_disable', 'arguments': target}}))
        state.write_text(json.dumps(dict(page, status='trial')))
        self.assertIsNone(json.loads(self.said('firewall_rows', str(state)))['rows'][0]['switch'], 'a trial is kept or returned, not flipped')

    def test_the_defaults_read_blocked_and_allowed_and_their_change_keeps_the_stored_words(self):
        # #395: the page says blocked and allowed; the defaults' change still carries drop and accept, the stored values
        state = self.fixture.base / 'rows.json'
        policy = {'enabled': True, 'inbound': 'drop', 'outbound': 'accept', 'rules': []}
        state.write_text(json.dumps({'reference': 'ref', 'status': 'confirmed', 'policy': policy, 'saved_policy': None, 'undo_policy': None,
            'unresolved': None, 'interrupted': None, 'native_owners': {}, 'other_tables': 0, 'other_filter_hooks': 0}))
        rows = json.loads(self.said('firewall_rows', str(state)))['rows']
        said = {row['id']: [row['step']['values'][row['step']['at']]['shown']] for row in rows if row['id'] in ('ref:inbound', 'ref:outbound')}
        self.assertEqual(said, {'ref:inbound': ['blocked'], 'ref:outbound': ['allowed']})
        inbound = next(row for row in rows if row['id'] == 'ref:inbound')['step']
        defaults = inbound['values'][inbound['at']]['tool']   # the value in use: the defaults as they are
        self.assertEqual((defaults['arguments']['inbound'], defaults['arguments']['outbound']), ('drop', 'accept'))

    def test_a_rule_reads_its_protocol_and_port_then_its_way_and_verdict_in_the_persons_words(self):
        # #395: "tcp 22" and "inbound · allowed · eth0", never "input accept tcp"; the rule's change keeps the stored words
        state = self.fixture.base / 'rows.json'
        rules = [{'id': 'a' * 32, 'direction': 'input', 'verdict': 'accept', 'protocol': 'tcp', 'port': 22, 'interface': 'eth0'},
                 {'id': 'b' * 32, 'direction': 'output', 'verdict': 'drop', 'protocol': 'udp', 'port': None, 'interface': None}]
        state.write_text(json.dumps({'reference': 'ref', 'status': 'confirmed', 'policy': {'enabled': True, 'inbound': 'drop', 'outbound': 'accept', 'rules': rules},
            'saved_policy': None, 'undo_policy': None, 'unresolved': None, 'interrupted': None, 'native_owners': {}, 'other_tables': 0, 'other_filter_hooks': 0}))
        for lang, want in (('en', [('tcp 22', ['inbound · allowed · eth0']), ('udp all ports', ['outbound · blocked'])]),
                           ('pt_BR', [('tcp 22', ['tráfego de entrada · permitido · eth0']), ('udp todas as portas', ['tráfego de saída · bloqueado'])]),
                           ('es', [('tcp 22', ['tráfico entrante · permitido · eth0']), ('udp todos los puertos', ['tráfico saliente · bloqueado'])])):
            rows = json.loads(self.said('eval', 'lang_init; firewall_rows ' + shlex.quote(str(state)), SPARK_LANG=lang))['rows']
            ruled = [row for row in rows if row['id'].startswith('ref:') and len(row['id']) == 36]
            self.assertEqual([(row['text'], row['columns']) for row in ruled], want, lang)
            self.assertEqual([row['tool']['arguments']['verdict'] for row in ruled], ['accept', 'drop'], 'the stored verdict goes to the change')


if __name__ == '__main__':
    unittest.main()
