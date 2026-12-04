#!/usr/bin/env python3
"""The fixed network permission boundary; no root or system changes."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import ast
import io
import json
import os
from pathlib import Path
import py_compile
import signal
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
import network_root as native
import network


class Boundary(unittest.TestCase):
    def test_only_fixed_operations_with_a_recovery_receipt_are_accepted(self):
        receipt = 'a' * 64
        target = 'net:eth0:' + 'b' * 64
        for action, values in [('auto', []), ('address', ['192.0.2.8/24', 'none']), ('dns', ['192.0.2.53'])]:
            self.assertEqual(native.arguments(['--receipt', receipt, action, target, *values]),
                             (action, target, values, False, receipt))
        self.assertEqual(native.arguments(['--check', 'restore', receipt]), ('restore', receipt, [], True, None))
        for args in (['auto', target], ['--receipt', '../record', 'auto', target],
                     ['--receipt', receipt, 'exec', '/bin/sh'], ['--receipt', receipt, 'auto', target, 'extra'],
                     ['--receipt', receipt, 'dns', target, '192.0.2.53\ncommand'],
                     ['--receipt', receipt, 'restore', '/etc/passwd'],
                     ['--check', '--receipt', receipt, 'auto', target]):
            with self.subTest(args=args), self.assertRaises(native.PermissionRefused):
                native.arguments(args)

    def test_imports_require_root_owned_regular_files_and_safe_ancestors(self):
        target = Path('/usr/libexec/spark-shell/network/dhcp.py')
        def info(path):
            return SimpleNamespace(st_uid=0, st_nlink=1, st_mode=(stat.S_IFREG | 0o644) if path == target else stat.S_IFDIR | 0o755)
        with patch.object(Path, 'lstat', info):
            native.trusted(target)
        for where in (target, target.parent, target.parents[2]):
            for kind in ('writable', 'foreign', 'link', 'hardlink'):
                if kind == 'hardlink' and where != target:
                    continue
                def unsafe(path):
                    result = info(path)
                    if path == where:
                        if kind == 'writable': result.st_mode |= 0o020
                        elif kind == 'foreign': result.st_uid = 1000
                        elif kind == 'link': result.st_mode = stat.S_IFLNK | 0o777
                        else: result.st_nlink = 2
                    return result
                with self.subTest(where=where, kind=kind), patch.object(Path, 'lstat', unsafe), self.assertRaises(native.PermissionRefused):
                    native.trusted(target)

    def test_policy_authenticates_each_fixed_operation_without_retention(self):
        policy = ET.parse(REPO / 'template/usr/share/polkit-1/actions/ai.forgewright.spark-shell.network.policy').getroot()
        actions = policy.findall('action')
        self.assertEqual(len(actions), 1)
        self.assertEqual([entry.text for entry in actions[0].find('defaults')], ['auth_admin'] * 3)
        self.assertEqual(actions[0].find('annotate').text, str(native.HELPER))
        self.assertEqual((REPO / 'lib/network_root.py').read_text().splitlines()[0], '#!/usr/bin/python3 -I')

    def test_backend_ignores_bytecode_and_preloaded_or_search_path_modules(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '__pycache__').mkdir()
            for name in ('network', 'dhcp'):
                source = root / (name + '.py')
                source.write_text("value = 'poison!'\n")
                modified = source.stat().st_mtime_ns
                cached = Path(py_compile.compile(str(source), doraise=True))
                cached.chmod(0o666)
                source.write_text("value = 'trusted'\n")
                os.utime(source, ns=(modified, modified))
            # Also exercise a linked cache and an earlier search path/module.
            for linked in (False, True):
                if linked:
                    (root / '__pycache__').rename(root / 'outside')
                    (root / '__pycache__').symlink_to(root / 'outside', target_is_directory=True)
                with self.subTest(linked=linked), patch.object(native, 'HELPER', root / 'network_root.py'), \
                        patch.object(native, 'trusted') as validate, patch.object(sys, 'path', [str(root), *sys.path]), \
                        patch.dict(sys.modules, network=SimpleNamespace(value='poison!'), dhcp=SimpleNamespace(value='poison!')):
                    loaded = native.backend()
                    self.assertEqual(loaded.value, 'trusted')
                    self.assertEqual(sys.modules['network'].value, 'trusted')
                    self.assertEqual([call.args[0] for call in validate.call_args_list], [root / 'network.py', root / 'dhcp.py'])

    def test_native_caller_uid_is_not_taken_from_a_caller_supplied_sudo_variable(self):
        output, errors, seen = io.StringIO(), io.StringIO(), []
        fake = SimpleNamespace(run=lambda *args, **kwargs: seen.append((args, kwargs)) or {'receipt': 'confirmed'})
        with patch.object(native, '__file__', str(native.HELPER)), patch.object(native, 'installation'), \
                patch.object(native.os, 'geteuid', return_value=0), patch.object(native.sys, 'flags', SimpleNamespace(isolated=True)), \
                patch.object(native.sys, 'path', list(sys.path)), patch.object(native.sys, 'dont_write_bytecode', False), \
                patch.object(native.sys, 'argv', ['helper', '--receipt', 'a' * 64, 'auto', 'net:eth0:' + 'b' * 64]), \
                patch.object(native, 'lifetime', return_value=nullcontext()), patch.object(native, 'backend', return_value=fake), \
                patch.object(native, 'administrator') as role, \
                patch.dict(os.environ, PKEXEC_UID='1001', SUDO_UID='1002', PYTHONPATH='/untrusted'), \
                redirect_stdout(output), redirect_stderr(errors):
            self.assertEqual(native.main(), 0)
            self.assertEqual(set(os.environ), {'PATH', 'LC_ALL'})
        self.assertEqual(seen[0][1]['caller_uid'], 1001)
        role.assert_called_once_with(1001)
        self.assertTrue(callable(seen[0][1]['authorized']))
        self.assertEqual(json.loads(output.getvalue()), {'receipt': 'confirmed'})
        self.assertEqual(errors.getvalue(), '')

    def test_native_administrator_role_is_the_callers_current_distribution_group(self):
        account = SimpleNamespace(pw_name='fixture', pw_gid=1001, pw_uid=1001)
        for family, group in (('debian', 'sudo'), ('void', 'wheel'), ('arch', 'wheel'), ('fedora', 'wheel'), ('opensuse', 'wheel')):
            with self.subTest(family=family), patch.object(native.platform, 'freedesktop_os_release', return_value={'ID': family}), \
                    patch.object(native.pwd, 'getpwuid', return_value=account), patch.object(native.pwd, 'getpwnam', return_value=account), \
                    patch.object(native.grp, 'getgrnam', return_value=SimpleNamespace(gr_name=group, gr_gid=77)) as read_group, \
                    patch.object(native.os, 'getgrouplist', return_value=[1001, 77]) as groups:
                native.administrator(1001)
                self.assertEqual([call.args for call in read_group.call_args_list], [(group,), (group,)])
                groups.return_value = [1001]
                with self.assertRaises(native.PermissionRefused):
                    native.administrator(1001)
                groups.return_value = [1001, 77]
                with patch.object(native.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=1002, pw_name='fixture', pw_gid=1001)), self.assertRaises(native.PermissionRefused):
                    native.administrator(1001)

    def test_primary_group_demotion_or_admin_group_replacement_during_role_read_is_refused(self):
        before = SimpleNamespace(pw_name='fixture', pw_uid=1001, pw_gid=77)
        for changed in ('account', 'group'):
            after = SimpleNamespace(pw_name='fixture', pw_uid=1001, pw_gid=1001) if changed == 'account' else before
            groups = [SimpleNamespace(gr_name='wheel', gr_gid=77),
                      SimpleNamespace(gr_name='wheel', gr_gid=78 if changed == 'group' else 77)]
            with self.subTest(changed=changed), patch.object(native.platform, 'freedesktop_os_release', return_value={'ID': 'void'}), \
                    patch.object(native.pwd, 'getpwuid', return_value=before), patch.object(native.pwd, 'getpwnam', return_value=after), \
                    patch.object(native.grp, 'getgrnam', side_effect=groups), \
                    patch.object(native.os, 'getgrouplist', return_value=[77, 1001]), self.assertRaises(native.PermissionRefused):
                native.administrator(1001)

    def test_authenticated_standard_caller_is_denied_before_backend_or_private_receipt(self):
        with patch.object(native, '__file__', str(native.HELPER)), patch.object(native, 'installation'), \
                patch.object(native.os, 'geteuid', return_value=0), patch.object(native.sys, 'flags', SimpleNamespace(isolated=True)), \
                patch.object(native.sys, 'dont_write_bytecode', False), \
                patch.object(native.sys, 'argv', ['helper', '--check', 'restore', 'a' * 64]), \
                patch.object(native, 'lifetime', return_value=nullcontext()), patch.object(native, 'backend') as backend, \
                patch.object(native, 'administrator', side_effect=native.PermissionRefused('administrator role required')) as role, \
                patch.dict(os.environ, PKEXEC_UID='1001'), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(native.main(), 1)
            role.assert_called_once_with(1001)
            backend.assert_not_called()

    def test_disposable_authentication_fences_survive_optimized_compilation(self):
        source = ast.parse((REPO / 'test/network_auth_native.py').read_text())
        main = next(node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
        code = compile(ast.Module(body=[main], type_ignores=[]), 'native-authentication-fence', 'exec', optimize=2)
        for changes in ({'approval': '0'}, {'euid': 1000}, {'product': 'physical desktop'}, {'uid': '0'}, {'optimize': 2}):
            values = {'approval': '1', 'euid': 0, 'product': 'QEMU', 'uid': '1000', 'optimize': 0} | changes
            boundary = Mock()
            namespace = {'os': SimpleNamespace(environ={'SPARK_SHELL_DISPOSABLE_VM': values['approval'], 'SUDO_UID': values['uid']},
                            geteuid=lambda: values['euid']),
                         'sys': SimpleNamespace(flags=SimpleNamespace(optimize=values['optimize'])),
                         'Path': lambda _: SimpleNamespace(read_text=lambda: values['product']),
                         'pwd': Mock(), 'network_root': boundary}
            exec(code, namespace)
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                namespace['main']()
            boundary.installation.assert_not_called()


class Trust(unittest.TestCase):
    """The root helper refuses callers, roles, paths and code it cannot trust."""
    def test_an_invalid_caller_or_unknown_distribution_has_no_administrator_role(self):
        for uid in (-1, 2 ** 32, '1000', True):
            with self.subTest(uid=uid), self.assertRaisesRegex(native.PermissionRefused, 'caller is unavailable'):
                native.administrator(uid)
        with patch.object(native.platform, 'freedesktop_os_release', return_value={'ID': 'unknown'}), \
                self.assertRaisesRegex(native.PermissionRefused, 'distribution administrator role is unavailable'):
            native.administrator(1000)

    def test_relative_or_private_helper_paths_are_refused(self):
        with self.assertRaisesRegex(native.PermissionRefused, 'absolute installation path'):
            native.trusted('lib/dhcp.py')
        target = Path('/usr/libexec/spark-shell/network/dhcp.py')
        def info(path):
            mode = (stat.S_IFREG | 0o644) if path == target else stat.S_IFDIR | (0o750 if path == target.parent else 0o755)
            return SimpleNamespace(st_uid=0, st_nlink=1, st_mode=mode)
        with patch.object(Path, 'lstat', info), self.assertRaisesRegex(native.PermissionRefused, 'not accessible to all'):
            native.trusted(target)

    def test_a_dangling_link_in_an_install_path_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            link = Path(directory)/'link'
            link.symlink_to(Path(directory)/'missing')
            with self.assertRaisesRegex(native.PermissionRefused, 'installation path is unavailable'):
                native.destination(link/'sub'/'network.py')

    def test_an_unexecutable_or_oversized_helper_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            helper = Path(directory)/'helper'
            helper.write_text('')
            helper.chmod(0o644)
            with patch.object(native, 'trusted'), self.assertRaisesRegex(native.PermissionRefused, 'not executable'):
                native.installation(helper)
            (Path(directory)/'network.py').write_bytes(b'#' * (1024 * 1024 + 1))
            with patch.object(native, 'HELPER', helper), patch.object(native, 'trusted'), patch.dict(sys.modules), \
                    self.assertRaisesRegex(native.PermissionRefused, 'needs administrator review'):
                native.backend()

    def test_a_helper_without_a_requesting_host_stops(self):
        with tempfile.TemporaryFile() as stream, \
                self.assertRaisesRegex(native.PermissionRefused, 'needs a requesting host'):
            with native.lifetime(stream.fileno()):
                self.fail('the helper ran without its host')

    def main(self, euid=0, caller='1001'):
        output, errors = io.StringIO(), io.StringIO()
        with patch.object(native, '__file__', str(native.HELPER)), \
                patch.object(native, 'installation', side_effect=AssertionError('installation read')) if euid else \
                patch.object(native, 'installation'), \
                patch.object(native.os, 'geteuid', return_value=euid), patch.object(native.sys, 'flags', SimpleNamespace(isolated=True)), \
                patch.object(native.sys, 'argv', ['helper', '--receipt', 'a' * 64, 'auto', 'net:eth0:' + 'b' * 64]), \
                patch.object(native, 'lifetime', side_effect=AssertionError('helper started')), \
                patch.dict(os.environ, PKEXEC_UID=caller), redirect_stdout(output), redirect_stderr(errors):
            self.assertEqual(native.main(), 1)
        return errors.getvalue()

    def test_the_helper_runs_only_as_installed_root_for_a_valid_caller(self):
        self.assertIn('use the installed native network permission helper', self.main(euid=1000))
        for caller in ('01', '-1', '4294967296', '1 '):
            with self.subTest(caller=caller):
                self.assertIn('authentication caller is unavailable', self.main(caller=caller))


class Installation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root = self.base / 'root'
        self.files = [self.root / 'usr/libexec/spark-shell/network' / name for name in native.MODULES]
        self.files.append(self.root / 'usr/share/polkit-1/actions/ai.forgewright.spark-shell.network.policy')
        self.script = '''set -eu
OS=Linux; ROOT=$NETWORK_TMP/root; TMP=$NETWORK_TMP; STATE_DIR=$NETWORK_TMP/state; REPO=$NETWORK_REPO
. "$REPO/src/devices.sh"
dhcpcd() { :; }
pkexec() { :; }
need() { [ "${NETWORK_DRY:-}" != yes ]; }
seat_root() {
    if [ "${NETWORK_CONCURRENT:-}" = yes ]; then printf 'native edit\n' > "$ROOT/usr/libexec/spark-shell/network/dhcp.py"; fi
    NETWORK_AUTHORIZED=yes
}
row() { :; }
ok() { :; }
mkdir_private() { mkdir -p "$1"; }
sha256_of() {
    if [ "${NETWORK_EDIT_BEFORE_INTENT:-}" = yes ] && [ "${NETWORK_AUTHORIZED:-}" = yes ] && [ "$1" = "$REPO/lib/dhcp.py" ]; then
        printf 'external before intent\n' > "$ROOT/usr/libexec/spark-shell/network/dhcp.py"
    fi
    python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
}
network_permission_safe() { python3 -c 'from pathlib import Path; import sys; p=Path(sys.argv[1]); sys.exit(any(x.is_symlink() for x in (p,*p.parents)))' "$1"; }
root_swap() {
    case $2 in "$ROOT"/*) ;; *) exit 99 ;; esac
    mkdir -p "$(dirname "$2")"; cp "$1" "$2"; chmod "$3" "$2"
    [ "${NETWORK_INTERRUPT:-}" != "${2##*/}" ] || exit 77
}
root_do() { case $* in *"$ROOT"*) "$@" ;; *) exit 99 ;; esac; }
"$1"
'''

    def call(self, action='network_permissions_apply', expected=0, **env):
        result = subprocess.run(['sh', '-c', self.script, 'fixture', action], capture_output=True, text=True, timeout=10,
            env={**os.environ, 'NETWORK_TMP': str(self.base), 'NETWORK_REPO': str(REPO), **env})
        self.assertEqual(result.returncode, expected, result.stderr)

    def test_first_install_dry_run_writes_neither_helpers_nor_receipts(self):
        self.call(NETWORK_DRY='yes')
        self.assertFalse(self.root.exists())
        self.assertFalse((self.base / 'state').exists())

    def test_install_reinstall_and_remove_only_owned_files(self):
        self.call()
        before = [path.read_bytes() for path in self.files]
        self.assertEqual(self.files[0].stat().st_mode & 0o777, 0o755)
        self.call()
        self.assertEqual([path.read_bytes() for path in self.files], before)
        self.call('network_permissions_off')
        self.assertFalse(any(path.exists() for path in self.files))

    def test_restrictive_umask_uses_public_new_directories_with_production_swap(self):
        source = (REPO / 'src/console.sh').read_text()
        swap = source[source.index('root_swap() {'):source.index('root_read() {')]
        self.script = self.script.replace('\n"$1"\n', '\n' + swap + '\numask 077\n"$1"\n')
        self.script = self.script.replace('root_do() {', 'root_bytes() { root_do tee "$2" < "$1" >/dev/null; }\nroot_do() {')
        self.call()
        for path in self.files:
            self.assertTrue(path.is_file())
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / 'usr/libexec/spark-shell').stat().st_mode & 0o777, 0o755)

    def test_existing_directory_permissions_are_preserved(self):
        self.call()
        directory = self.files[0].parent
        directory.chmod(0o750)
        self.files[-1].unlink()
        self.call()
        self.assertEqual(directory.stat().st_mode & 0o777, 0o750)

    def test_external_edits_and_unrecorded_files_survive(self):
        self.call()
        self.files[-1].write_text('native policy\n')
        for action in ('network_permissions_apply', 'network_permissions_off'):
            self.call(action)
            self.assertEqual(self.files[-1].read_text(), 'native policy\n')
        # An unrecorded pre-existing helper does not become ours on reinstall.
        self.files[0].write_text('native helper\n')
        self.call()
        self.assertEqual(self.files[0].read_text(), 'native helper\n')

    def test_changes_during_authorization_are_preserved(self):
        self.call()
        # Missing one installed file makes the explicit install need work.
        self.files[-1].unlink()
        self.call(NETWORK_CONCURRENT='yes')
        self.assertEqual((self.root / 'usr/libexec/spark-shell/network/dhcp.py').read_text(), 'native edit\n')
        self.assertFalse(self.files[-1].exists())

    def test_symlink_replacement_is_never_followed_on_update_or_removal(self):
        self.call()
        external = self.base / 'native'
        external.write_text('native owner\n')
        self.files[0].unlink()
        self.files[0].symlink_to(external)
        for action in ('network_permissions_apply', 'network_permissions_off'):
            self.call(action)
            self.assertTrue(self.files[0].is_symlink())
            self.assertEqual(external.read_text(), 'native owner\n')

    def test_interrupted_install_can_retry_or_remove_without_adopting_external_edits(self):
        for interrupted in ('dhcp.py', 'network_root.py', self.files[-1].name):
            for action in ('network_permissions_apply', 'network_permissions_off'):
                with self.subTest(interrupted=interrupted, action=action):
                    self.call(expected=77, NETWORK_INTERRUPT=interrupted)
                    record = self.base / 'state/network.helper' / interrupted
                    self.assertTrue(record.with_name(interrupted + '.intent').exists())
                    self.call(action)
                    self.assertFalse(record.with_name(interrupted + '.intent').exists())
                    self.assertEqual(all(path.exists() for path in self.files), action == 'network_permissions_apply')
                    self.call('network_permissions_off')
        self.call(expected=77, NETWORK_INTERRUPT='dhcp.py')
        native_file = self.root / 'usr/libexec/spark-shell/network/dhcp.py'
        native_file.write_text('a later native edit\n')
        self.call()
        self.call('network_permissions_off')
        self.assertEqual(native_file.read_text(), 'a later native edit\n')

    def test_edit_between_ownership_check_and_intent_never_becomes_owned(self):
        self.call()
        self.files[-1].unlink()
        self.call(NETWORK_EDIT_BEFORE_INTENT='yes')
        changed = self.root / 'usr/libexec/spark-shell/network/dhcp.py'
        self.assertEqual(changed.read_text(), 'external before intent\n')
        self.call('network_permissions_off')
        self.assertEqual(changed.read_text(), 'external before intent\n')


class Lifetime(unittest.TestCase):
    def test_pipe_loss_unexpected_input_and_deadline_stop_the_helper(self):
        script = ('import sys,time,signal; sys.path.insert(0,sys.argv[1]); import network_root as n\n'
                  'signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM,signal.SIGTERM} if sys.argv[3] == "blocked" else set())\n'
                  'original = signal.pthread_sigmask(signal.SIG_BLOCK, set())\n'
                  'try:\n'
                  ' with n.lifetime(seconds=float(sys.argv[2])):\n'
                  '  print("ready",flush=True)\n'
                  '  while True: time.sleep(.01)\n'
                  'except n.Cancelled: print("stopped",flush=True)\n'
                  'assert signal.pthread_sigmask(signal.SIG_BLOCK, set()) == original\n')
        for reason, mask in ((reason, mask) for reason in ('closed', 'input', 'deadline', 'term') for mask in ('normal', 'blocked')):
            with self.subTest(reason=reason, mask=mask):
                process = subprocess.Popen([sys.executable, '-I', '-c', script, str(REPO / 'lib'), '.3' if reason == 'deadline' else '5', mask],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    self.assertEqual(process.stdout.readline().strip(), 'ready')
                    if reason == 'closed':
                        process.stdin.close(); process.stdin = None
                    elif reason == 'input':
                        process.stdin.write('unexpected\n'); process.stdin.flush()
                    elif reason == 'term':
                        os.kill(process.pid, signal.SIGTERM)
                    process.wait(timeout=2)
                    self.assertEqual(process.stdout.read().strip(), 'stopped')
                    self.assertEqual(process.returncode, 0, process.stderr.read())
                finally:
                    if process.poll() is None: process.kill(); process.wait()
                    if process.stdin: process.stdin.close()
                    process.stdout.close(); process.stderr.close()


class Invocation(unittest.TestCase):
    def fake_process(self):
        process = Mock(returncode=0)
        process.stdout.read.return_value = '{"receipt":"confirmed"}'
        process.stderr.read.return_value = ''
        process.poll.return_value = 0
        return process

    def test_mutations_invoke_only_the_installed_helper(self):
        process = self.fake_process()
        with patch.object(native, 'installation') as installed, patch.object(network.os, 'geteuid', return_value=1000), \
                patch.object(network.subprocess, 'Popen', return_value=process) as launch:
            answer = network.privileged_dhcp(['--receipt', 'a' * 64], 'auto', 'net:eth0:' + 'b' * 64, [])
        installed.assert_called_once_with()
        argv = launch.call_args.args[0]
        self.assertEqual(argv[:3], ['pkexec', '--disable-internal-agent', str(native.HELPER)])
        self.assertNotIn(str(REPO), ' '.join(argv))
        self.assertEqual(answer.returncode, 0)
        process.stdin.close.assert_called_once()

    def test_cancellation_closes_the_lifetime_pipe_even_after_elevation(self):
        process = self.fake_process()
        process.wait.side_effect = [subprocess.TimeoutExpired('helper', 50), None]
        process.poll.return_value = None
        process.terminate.side_effect = PermissionError()
        with patch.object(native, 'installation'), patch.object(network.subprocess, 'Popen', return_value=process), \
                self.assertRaises(subprocess.TimeoutExpired):
            network.privileged_dhcp(['--receipt', 'a' * 64], 'auto', 'net:eth0:' + 'b' * 64, [])
        process.stdin.close.assert_called_once()
        process.stdout.close.assert_called_once()
        process.stderr.close.assert_called_once()

    def test_native_authentication_dismissal_and_denial_are_distinct(self):
        for code, status in ((126, 'cancelled'), (127, 'failed')):
            process = self.fake_process()
            process.returncode = code
            process.stdout.read.return_value = ''
            with self.subTest(code=code), patch.object(native, 'installation'), \
                    patch.object(network, 'terminal_authentication', return_value=nullcontext()), \
                    patch.object(network.subprocess, 'Popen', return_value=process):
                answer = network.privileged_dhcp(['--check'], 'restore', 'a' * 64, [])
            self.assertEqual(json.loads(answer.stdout), {'status': status})

    def test_private_restore_preflight_requires_native_receipt_and_current_authorization(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / 'network'
            token = 'a' * 64
            network.save(state, token, {'backend': 'dhcpcd'})
            for reason in ('missing native receipt', 'different caller UID', 'replaced native target', 'native authorization denied'):
                result = subprocess.CompletedProcess([], 1, '{"status":"failed"}', reason)
                with self.subTest(reason=reason), patch.object(network, 'privileged_dhcp', return_value=result) as helper, \
                        patch.object(native, 'installation'), \
                        patch('dhcp.query', return_value=(123, '10.3.2')), \
                        self.assertRaisesRegex(network.Refused, reason):
                    network.run(state, 'restore', token, [], check=True)
                helper.assert_called_once_with(['--check'], 'restore', token, [])
            self.assertEqual(list(state.glob('*.json')), [state / (token + '.json')])

    def test_isolated_cli_finds_its_permission_boundary_without_pythonpath(self):
        # On a workstation without this Linux helper, the real isolated CLI
        # must refuse the missing installation rather than fail to import it.
        if native.HELPER.exists():
            self.skipTest('native installation is exercised by the VM proof')
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / 'network'
            token = 'a' * 64
            network.save(state, token, {'backend': 'dhcpcd'})
            result = subprocess.run([sys.executable, '-I', str(REPO / 'lib/network.py'),
                '--state', str(state), '--check', 'restore', token], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout), {'status': 'failed'})
            self.assertIn('install the native network permission helper', result.stderr)
            self.assertNotIn('Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()
