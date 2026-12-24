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
            (Path(directory)/'spark_lang.py').write_bytes(Path('lib/spark_lang.py').read_bytes())   # loaded first, as installed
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
. "$REPO/src/lang.sh"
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


if __name__ == '__main__':
    unittest.main()
