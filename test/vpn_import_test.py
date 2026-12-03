#!/usr/bin/env python3
"""Untrusted VPN import sources cannot change identity or smuggle hooks."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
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


if __name__ == '__main__':
    unittest.main()
