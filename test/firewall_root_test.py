#!/usr/bin/env python3
"""The fixed firewall permission boundary accepts no general root operation."""
from contextlib import nullcontext, redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import py_compile
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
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
    def test_observer_entry_exits_even_when_both_output_pipes_are_full(self):
        pipes = [os.pipe(), os.pipe()]
        process = None
        try:
            for _, writer in pipes:
                os.set_blocking(writer, False)
                while True:
                    try:
                        os.write(writer, b'x' * 8192)
                    except BlockingIOError:
                        break
                os.set_blocking(writer, True)
            code = '''from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import sys
sys.path.insert(0,sys.argv[1])
import firewall_root as root
root.HELPER=Path(root.__file__)
root.os.geteuid=lambda: 0
root.installation=lambda: None
root.machine_namespace=lambda: None
root.backend=lambda: (SimpleNamespace(administrator=lambda _: None,lifetime=lambda **_: nullcontext(),Cancelled=KeyboardInterrupt),object())
root.run=lambda *_: {'fixture':'bounded public status'}
root.sys.argv=['fixture','status','observe']
raise SystemExit(root.main())
'''
            process = subprocess.Popen([sys.executable, '-B', '-I', '-c', code, str(REPO / 'lib')],
                stdin=subprocess.DEVNULL, stdout=pipes[0][1], stderr=pipes[1][1])
            process.wait(timeout=5)
            self.assertIn(process.returncode, (1, 120))  # CPython may report its final nonblocking flush.
        finally:
            if process is not None and process.poll() is None:
                process.kill(); process.wait(timeout=3)
            for reader, writer in pipes:
                os.close(reader); os.close(writer)

    def test_observation_releases_each_read_and_has_no_change_authority(self):
        reader, writer = os.pipe()
        authorized = Mock()
        domain = object()
        try:
            with patch.object(root.sys, 'stdout', SimpleNamespace(fileno=lambda: writer)), \
                    patch.object(root, 'run', side_effect=[{'sample': 1}, {'sample': 2}]) as sample, \
                    patch.object(root.time, 'sleep', side_effect=[None, RuntimeError('fixture finished')]), \
                    self.assertRaisesRegex(RuntimeError, 'fixture finished'):
                root.observe(authorized, domain)
            self.assertEqual(sample.call_args_list, [unittest.mock.call(None, authorized, domain)] * 2)
            authorized.assert_not_called()
            os.close(writer); writer = None
            with os.fdopen(reader, 'rb') as stream:
                reader = None
                self.assertEqual([json.loads(line) for line in stream], [{'sample': 1}, {'sample': 2}])
        finally:
            if reader is not None: os.close(reader)
            if writer is not None: os.close(writer)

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

    def test_fixed_policy_never_retains_authentication_or_broadens_status(self):
        policy = ET.parse(REPO / 'template/usr/share/polkit-1/actions/ai.forgewright.spark-shell.firewall.policy').getroot()
        actions = policy.findall('action')
        self.assertEqual(len(actions), 2)
        for action, verb, defaults in zip(actions, ('status', 'change'),
                (['auth_self', 'auth_self', 'yes'], ['auth_admin'] * 3)):
            self.assertEqual(action.attrib['id'], 'ai.forgewright.spark-shell.firewall.' + verb)
            self.assertEqual([entry.text for entry in action.find('defaults')], defaults)
            annotations = {entry.attrib['key']: entry.text for entry in action.findall('annotate')}
            self.assertEqual(annotations, {'org.freedesktop.policykit.exec.path': str(root.HELPER),
                                          'org.freedesktop.policykit.exec.argv1': verb})
        self.assertEqual((REPO / 'lib/firewall_root.py').read_text().splitlines()[0], '#!/usr/bin/python3 -I')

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

    def test_fixed_source_loading_ignores_bytecode_and_inherited_modules(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for name in root.MODULES:
                source = path / (name + '.py')
                source.write_text("value = 'poison!'\n")
                before = source.stat().st_mtime_ns
                py_compile.compile(str(source), doraise=True)
                source.write_text("value = 'trusted'\n")
                os.utime(source, ns=(before, before))
            with patch.object(root, 'HELPER', path / 'firewall_root.py'), patch.object(root, 'trusted') as trusted, \
                    patch.dict(sys.modules, {name: SimpleNamespace(value='poison!') for name in root.MODULES}):
                permission, domain = root.backend()
                self.assertEqual((permission.value, domain.value), ('trusted', 'trusted'))
                self.assertTrue(all(sys.modules[name].value == 'trusted' for name in root.MODULES))
                self.assertEqual(trusted.call_count, len(root.MODULES))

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

    def test_the_helper_runs_only_as_installed_root_for_a_valid_caller(self):
        self.assertIn('use the installed native firewall permission helper', self.refused_main(euid=1000))
        for caller in ('01', '-1', '4294967296', '1 '):
            with self.subTest(caller=caller):
                self.assertIn('authentication caller is unavailable', self.refused_main(caller=caller))

    def test_role_denial_precedes_journal_and_native_access(self):
        permission = SimpleNamespace(administrator=Mock(side_effect=ValueError('private NSS data')),
            lifetime=lambda: nullcontext(), PermissionRefused=ValueError,
            Cancelled=type('Cancelled', (BaseException,), {}))
        code, output, error, run, _ = self.invoke(['change', json.dumps(request())], permission)
        self.assertEqual((code, output), (1, {'status': 'failed'}))
        self.assertNotIn('private NSS data', error)
        self.assertIn('administrator', error)
        run.assert_not_called()
        permission.administrator.assert_called_once_with(1001)

    def test_status_needs_no_administrator_role_and_change_rechecks_the_same_caller(self):
        code, output, _, run, permission = self.invoke(['status'])
        self.assertEqual((code, output), (0, {'status': 'verified'}))
        self.assertIsNone(run.call_args.args[0])
        permission.administrator.assert_not_called()
        _, _, _, run, permission = self.invoke(['change', json.dumps(request())])
        permission.administrator.assert_called_once_with(1001)
        run.call_args.args[1]()
        self.assertEqual([call.args for call in permission.administrator.call_args_list], [(1001,), (1001,)])

    def test_unexpected_errors_never_copy_native_or_caller_data(self):
        code, output, error, _, _ = self.invoke(['change', json.dumps(request())], outcome=RuntimeError('private native detail'))
        self.assertEqual((code, output), (1, {'status': 'unconfirmed', 'receipt': 'b' * 64}))
        self.assertNotIn('private native detail', error)

    def test_system_namespace_is_checked_for_both_network_and_user(self):
        for changed in ('net', 'user'):
            def metadata(path):
                return SimpleNamespace(st_dev=1, st_ino=2 if path == '/proc/self/ns/' + changed else 1)
            with self.subTest(changed=changed), patch.object(root.os, 'stat', side_effect=metadata), \
                    self.assertRaises(root.PermissionRefused):
                root.machine_namespace()


class Installation(unittest.TestCase):
    def setUp(self):
        # Exercise the shared installer through its real shell entry points.
        sys.path.insert(0, str(REPO / 'test'))
        import network_root_test
        self.fixture = network_root_test.Installation()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.script = self.fixture.script.replace('dhcpcd() { :; }', 'dhcpcd() { :; }\nnft() { exit 98; }')
        self.folder = self.fixture.root / 'usr/libexec/spark-shell/firewall'
        self.files = [self.folder / (name + '.py') for name in ('firewall_root', *root.MODULES)]
        self.files.append(self.fixture.root / 'usr/share/polkit-1/actions/ai.forgewright.spark-shell.firewall.policy')

    def call(self, action='firewall_permissions_apply', **env):
        self.fixture.call(action, **env)

    def test_install_does_not_activate_firewall_and_receipts_are_separate(self):
        self.call(NETWORK_DRY='yes')
        self.assertFalse(self.fixture.root.exists())
        self.call()
        self.assertTrue(all(path.exists() for path in self.files))
        self.assertEqual(stat.S_IMODE((self.folder / 'firewall_root.py').stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.folder / 'network_root.py').stat().st_mode), 0o644)
        self.assertFalse((self.fixture.root / 'var/lib/spark-shell/firewall').exists())
        self.call('network_permissions_apply')
        self.assertTrue((self.fixture.base / 'state/network.helper/network_root.py').exists())
        self.assertTrue((self.fixture.base / 'state/firewall.helper/network_root.py').exists())
        self.call('firewall_permissions_off')
        self.assertTrue(all(not path.exists() for path in self.files))
        self.assertTrue(all(path.exists() for path in self.fixture.files))

    def test_existing_native_policy_and_recovery_helpers_survive_desktop_removal(self):
        self.call()
        journal = self.fixture.root / 'var/lib/spark-shell/firewall'
        journal.mkdir(mode=0o700)
        (journal / 'state.json').write_text('native recovery record')
        self.call('firewall_permissions_off')
        self.assertTrue(all(path.exists() for path in self.files))
        self.assertEqual((journal / 'state.json').read_text(), 'native recovery record')

    def test_external_helper_edits_survive_install_and_removal(self):
        self.call()
        changed = self.folder / 'firewall_state.py'
        changed.write_text('external native edit')
        self.call()
        self.assertEqual(changed.read_text(), 'external native edit')
        self.call('firewall_permissions_off')
        self.assertEqual(changed.read_text(), 'external native edit')

    def test_interrupted_install_recognizes_only_the_recorded_bytes(self):
        self.call(NETWORK_INTERRUPT='firewall_state.py', expected=77)
        intent = self.fixture.base / 'state/firewall.helper/firewall_state.py.intent'
        self.assertTrue(intent.exists())
        self.call()
        self.assertFalse(intent.exists())
        self.assertTrue(all(path.exists() for path in self.files))


class FixtureCleanup(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(REPO / 'test'))
        import firewall_auth_native
        self.fixture = firewall_auth_native

    def test_credential_cleanup_attempts_every_independent_restore(self):
        account = SimpleNamespace(pw_name='fixture', pw_uid=1001)
        shadow = 'fixture:original-fixture-hash:123:0:99999:7:::\n'
        group = 'sudo:x:27:\n'
        def read(path):
            if str(path) == '/etc/shadow': return shadow
            if str(path) == '/etc/group': return group
            raise AssertionError('the fixture tried to read outside its isolated unit inputs')
        with patch.object(Path, 'read_text', read), \
                patch.object(self.fixture.platform, 'freedesktop_os_release', return_value={'ID': 'debian'}), \
                patch.object(self.fixture, 'quiet', side_effect=[None, None, OSError('restore failure'), None, None]) as run:
            with self.assertRaisesRegex(RuntimeError, 'all independent restorations'):
                with self.fixture.credential(account):
                    pass
        self.assertEqual([call.args[0][:2] for call in run.call_args_list],
            [['gpasswd', '-a'], ['chpasswd', '-c'], ['chpasswd', '-e'], ['chage', '-d'], ['gpasswd', '-d']])

    def test_file_cleanup_preserves_external_changes_and_restores_the_other_files(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ('one', 'two', 'three')]
            for path in paths:
                path.write_bytes(b'fixture')
                path.chmod(0o644)
            previous = {path: (b'original', 0o644, path.stat().st_gid) for path in paths}
            applied = {path: b'fixture' for path in paths}
            paths[1].write_bytes(b'external edit')
            with patch.object(self.fixture.firewall_root, 'trusted'), patch.object(self.fixture.os, 'fchown'):
                with self.assertRaisesRegex(RuntimeError, 'all independent restorations'):
                    self.fixture.restore_files(previous, applied, [])
            self.assertEqual([path.read_bytes() for path in paths], [b'original', b'external edit', b'original'])

    def test_failed_staging_does_not_truncate_an_installed_helper(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'helper'
            target.write_bytes(b'original')
            with patch.object(self.fixture.os, 'fchown'), patch.object(self.fixture.os, 'fchmod', side_effect=OSError('failed mode')):
                with self.assertRaises(OSError):
                    self.fixture.replace_bytes(target, b'fixture', 0o755)
            self.assertEqual(target.read_bytes(), b'original')
            self.assertEqual(list(Path(folder).iterdir()), [target])


if __name__ == '__main__':
    unittest.main()
