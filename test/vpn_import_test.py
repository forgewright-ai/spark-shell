#!/usr/bin/env python3
"""Untrusted VPN import sources cannot change identity or smuggle hooks."""
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import vpn_import
from vpn_import import MAX_SOURCE, Refused, identity, preflight, read_source, stage, openvpn_words


class ImportBoundary(unittest.TestCase):
    def test_native_ignored_wireguard_hooks_and_unknown_options_are_refused_whole(self):
        for directive in ('PreUp', 'PostUp', 'PreDown', 'PostDown', 'SaveConfig', 'Unknown'):
            source = ('[Interface]\nPrivateKey=private-input\n' + directive + '=private-input\n').encode()
            with self.assertRaises(Refused) as caught:
                preflight('wireguard', source)
            self.assertNotIn('private-input', str(caught.exception))
        self.assertEqual(preflight('wireguard', b'[Interface]\nPrivateKey=private-input\n[Peer]\nPublicKey=public\n[Peer]\nPublicKey=another\n'), [])

    def test_openvpn_hooks_includes_plugins_and_output_files_are_refused(self):
        for directive in ('up', 'down', 'route-up', 'tls-verify', 'plugin', 'config', 'management',
                          'log', 'log-append', 'status', 'writepid', 'script-security', 'cd', 'daemon'):
            for prefix in ('', '--'):
                with self.assertRaises(Refused) as caught:
                    preflight('openvpn', ('client\n' + prefix + directive + ' private-input\n').encode())
                self.assertNotIn('private-input', str(caught.exception))

    def test_inline_material_is_private_data_and_never_a_directive(self):
        source = b'client\n<key>\nprivate-input\nup private-input\n</key>\nremote vpn.example 1194\n'
        self.assertEqual(preflight('openvpn', source), [])
        for source in (b'<key>\nprivate-input', b'<key>\n<ca>\n', b'<connection>\n', b'</key>\n'):
            with self.assertRaises(Refused) as caught:
                preflight('openvpn', source)
            self.assertNotIn('private-input', str(caught.exception))

    def test_external_assets_are_listed_for_private_authorization(self):
        self.assertEqual(preflight('openvpn', b'client\nca "trusted root.pem"\nkey client.key\ncert client.crt\n'),
                         ['trusted root.pem', 'client.key', 'client.crt'])
        self.assertEqual(preflight('openvpn', b'http-proxy proxy.example 8080 "proxy login"\nsocks-proxy proxy.example 1080 auto\n'), ['proxy login'])
        with self.assertRaises(Refused):
            preflight('openvpn', b'client\nauth-user-pass credentials.txt\n')

    def test_shell_and_native_quoting_cannot_hide_asset_reads(self):
        for line in ("'http-proxy'-retry 8080 /outside/credential-file", 'ca" cert" /outside/file',
                     'http-proxy proxy.example 8080 "credential"suffix'):
            with self.assertRaises(Refused):
                preflight('openvpn', line.encode())
        self.assertEqual(openvpn_words('ca "my\\ file.pem" # comment'), ['ca', 'my file.pem'])
        self.assertEqual(openvpn_words("ca 'my\\file.pem'; comment"), ['ca', 'my\\file.pem'])
        self.assertEqual(openvpn_words('ca file#part.pem'), ['ca', 'file#part.pem'])
        with self.assertRaises(Refused):
            preflight('openvpn', 'client\u2028up /outside/file'.encode())

    def test_bounds_controls_and_malformed_text_do_not_echo_input(self):
        for data in (b'', b'private-input\0', b'\xff', b'x'*(MAX_SOURCE+1), b'x'*8193, b'ca "private-input'):
            with self.assertRaises(Refused) as caught:
                preflight('openvpn', data)
            self.assertNotIn('private-input', str(caught.exception))

    def test_selected_file_is_revalidated_and_special_files_never_block(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'profile.conf'
            path.write_bytes(b'[Interface]\nPrivateKey=private-input\n')
            selected = identity(path.stat())
            self.assertEqual(read_source(path, selected), path.read_bytes())
            old = Path(directory)/'old'
            path.rename(old)
            path.write_bytes(old.read_bytes())
            with self.assertRaises(Refused):
                read_source(path, selected)
            path.unlink()
            path.symlink_to(old)
            with self.assertRaises(Refused):
                read_source(path, selected)
            path.unlink()
            os.mkfifo(path)
            with self.assertRaises(Refused):
                read_source(path, selected)

    def test_staging_keeps_selected_bytes_and_rewrites_only_asset_references(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            private = root/'private'
            private.mkdir(mode=0o700)
            asset = root/'trusted root.pem'
            asset.write_bytes(b'private-input')
            source = root/'profile.ovpn'
            source.write_text('client\nca "trusted root.pem"\n<key>\nprivate-input\n</key>\n')
            staged = stage('openvpn', source, identity(source.stat()), private)
            original = staged.read_bytes()
            asset.write_bytes(b'changed')
            source.write_text('up /untrusted\n')
            self.assertEqual(staged.read_bytes(), original)
            self.assertEqual((private/'asset-0').read_bytes(), b'private-input')
            self.assertIn(b'<key>\nprivate-input\n</key>', original)
            self.assertEqual(preflight('openvpn', original), [str(private.resolve()/'asset-0')])
            for path in private.iterdir():
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(Refused):
                stage('openvpn', staged, identity(staged.stat()), private)

    def test_missing_symlink_or_excessive_assets_refuse_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            private = root/'private'
            private.mkdir(mode=0o700)
            source = root/'profile.ovpn'
            source.write_text('client\nca absent.pem\n')
            for symlink in (False, True):
                if symlink:
                    (root/'absent.pem').symlink_to(source)
                with self.assertRaises(Refused) as caught:
                    stage('openvpn', source, identity(source.stat()), private)
                self.assertNotIn('absent.pem', str(caught.exception))
                self.assertFalse(list(private.iterdir()))
            with self.assertRaises(Refused):
                preflight('openvpn', b'ca some.pem\n' * 33)

    def test_staging_cancellation_writes_nothing_before_copying_finishes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            private = root/'private'
            private.mkdir(mode=0o700)
            source = root/'profile.conf'
            source.write_text('[Interface]\nPrivateKey=private-input\n')
            def cancel():
                raise Refused('cancelled')
            with self.assertRaisesRegex(Refused, 'cancelled'):
                stage('wireguard', source, identity(source.stat()), private, cancel)
            self.assertFalse(list(private.iterdir()))


class Workspace(unittest.TestCase):
    """Staging and parsing use only a fresh private workspace and the files a person authorized."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.private = self.root/'private'
        self.private.mkdir(mode=0o700)
        self.source = self.root/'profile.conf'
        self.source.write_text('[Interface]\nPrivateKey=private-input\n')

    def test_inline_blocks_cannot_nest_a_directive(self):
        with self.assertRaisesRegex(Refused, 'invalid inline credential block'):
            preflight('openvpn', b'<key>\n<ca>\nprivate-input\n</key>\n')

    def test_a_credential_option_needs_a_real_file_reference(self):
        for source in (b'ca\n', b'ca [inline]\n'):
            with self.subTest(source=source), self.assertRaisesRegex(Refused, 'invalid credential file reference'):
                preflight('openvpn', source)

    def test_a_shared_or_used_workspace_is_never_staged_into(self):
        self.private.chmod(0o755)
        with self.assertRaisesRegex(Refused, 'workspace is unavailable'):
            stage('wireguard', self.source, identity(self.source.stat()), self.private)
        self.assertEqual(list(self.private.iterdir()), [])
        self.private.chmod(0o700)
        (self.private/'other').write_text('kept')
        with self.assertRaisesRegex(Refused, 'new empty private workspace'):
            stage('wireguard', self.source, identity(self.source.stat()), self.private)
        self.assertEqual([path.name for path in self.private.iterdir()], ['other'])

    def native(self, home=None, permission=True, during=lambda: None):
        setting = SimpleNamespace(props=SimpleNamespace(), get_num_permissions=lambda: 0,
                                  add_permission=lambda *_: permission)
        connection = SimpleNamespace(get_setting_connection=lambda: setting, normalize=lambda: None, verify=during)
        home = str(self.private if home is None else home)
        glib = SimpleNamespace(get_home_dir=lambda: home, get_user_data_dir=lambda: home,
                               get_user_config_dir=lambda: home, get_user_cache_dir=lambda: home)
        gi, repository = ModuleType('gi'), ModuleType('gi.repository')
        gi.require_version = lambda *_: None
        repository.GLib, repository.NM = glib, SimpleNamespace(conn_wireguard_import=lambda _: connection)
        gi.repository = repository
        return patch.dict(sys.modules, {'gi': gi, 'gi.repository': repository})

    def staged(self):
        return stage('wireguard', self.source, identity(self.source.stat()), self.private)

    def test_the_parser_reads_only_files_inside_the_workspace(self):
        with self.native():
            self.assertTrue(vpn_import.parse_native('wireguard', self.staged(), 'Office', self.private))
            with self.assertRaisesRegex(Refused, 'workspace is unavailable'):
                vpn_import.parse_native('wireguard', self.source, 'Office', self.private)
        (self.root/'outside.pem').write_text('private-input')
        profile = self.private/'profile.ovpn'
        profile.write_text('client\nca ../outside.pem\n')
        with self.native(), self.assertRaisesRegex(Refused, 'authorize VPN credential files'):
            vpn_import.parse_native('openvpn', profile, 'Office', self.private)

    def test_the_parser_refuses_a_shared_home_a_failed_permission_or_a_changed_file(self):
        staged = self.staged()
        with self.native(home=self.root), self.assertRaisesRegex(Refused, 'own private process environment'):
            vpn_import.parse_native('wireguard', staged, 'Office', self.private)
        with self.native(permission=False), self.assertRaisesRegex(Refused, 'account permission could not be set'):
            vpn_import.parse_native('wireguard', staged, 'Office', self.private)
        with self.native(during=lambda: staged.write_text('[Interface]\nPrivateKey=other-input-longer\n')), \
                self.assertRaisesRegex(Refused, 'changed during parsing'):
            vpn_import.parse_native('wireguard', staged, 'Office', self.private)

    def test_an_oversized_import_request_never_starts_the_importer(self):
        with patch('subprocess.Popen', side_effect=AssertionError('importer started')), \
                self.assertRaisesRegex(Refused, 'request is too large'):
            vpn_import.prepare('wireguard', self.private/('x' * 5000), 'Office', self.private)


if __name__ == '__main__':
    unittest.main()
