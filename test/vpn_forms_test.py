#!/usr/bin/env python3
"""Private form boundaries reject injection before key generation or parsing."""
import base64
import io
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import subprocess
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import vpn_forms
import vpn_keys
from vpn_import import preflight
from vpn import Refused


class KeyHelper(unittest.TestCase):
    """A key is used only as exactly one clean line from a successful helper."""
    KEY = base64.b64encode(bytes(range(32))) + b'\n'

    def helper(self, output, code=0, close=True):
        read, write = os.pipe()
        os.write(write, output)
        if close:
            os.close(write)
        else:
            self.addCleanup(os.close, write)
        process = SimpleNamespace(stdin=io.BytesIO(), stdout=os.fdopen(read, 'rb'), returncode=code,
                                  poll=lambda: code, kill=lambda: None, wait=lambda timeout=None: code)
        return patch.object(vpn_keys.subprocess, 'Popen', return_value=process)

    def test_unsupported_operations_never_start_the_helper(self):
        with patch.object(vpn_keys.subprocess, 'Popen', side_effect=AssertionError('helper started')):
            for args in (('show',), ('genkey', 'secret')):
                with self.subTest(args=args), self.assertRaisesRegex(Refused, 'supported WireGuard key operation'):
                    vpn_keys.run(*args)

    def test_only_one_clean_key_line_from_a_successful_helper_is_used(self):
        with self.helper(self.KEY):
            self.assertTrue(vpn_keys.run('genkey'))
        for output, code in ((self.KEY, 1), (self.KEY[:-1] + b'x', 0), (self.KEY[:-2] + b'\n', 0)):
            with self.subTest(output=output, code=code), self.helper(output, code), \
                    self.assertRaisesRegex(Refused, 'key operation failed'):
                vpn_keys.run('genkey')

    def test_overlong_output_is_refused_without_waiting_for_the_helper(self):
        with self.helper(self.KEY + b'more', close=False), self.assertRaisesRegex(Refused, 'key operation failed'):
            vpn_keys.run('genkey')

    def test_a_key_must_be_text(self):
        for value in (None, 12345, b'x' * 44):
            with self.subTest(value=value), self.assertRaisesRegex(Refused, 'valid WireGuard key'):
                vpn_forms.key(value)

    def test_profile_references_must_be_exact(self):
        import vpn_contract
        for value in ('vpn:' + '0' * 32 + ':' + 'g' * 64, 'vpn:' + '0' * 32 + ':' + 'A' * 64):
            with self.subTest(value=value), self.assertRaisesRegex(Refused, 'select an exact native VPN profile'):
                vpn_contract.field_value(vpn_contract.PROFILE, value)


class Forms(unittest.TestCase):
    def setUp(self):
        self.key = base64.b64encode(bytes(range(32))).decode()
        self.wg = {'name': 'Office', 'host': '2001:db8::1', 'port': 51820,
            'address': '198.18.0.2/24,2001:db8:1::2/64', 'allowed_ips': '0.0.0.0/0,::/0',
            'peer': self.key, 'private_key': self.key, 'preshared_key': ''}
        self.ovpn = {'name': 'Office', 'host': 'vpn.example', 'port': 1194, 'transport': 'udp',
            'authentication': 'tls', 'username': '',
            'ca': '/fixture/ca cert.pem', 'certificate': '/fixture/cert.pem', 'private_key_file': '/fixture/key.pem'}

    def test_invalid_whole_form_never_generates_a_key(self):
        for change in ({'extra': 'hook'}, {'host': 'vpn.example\nup /hook'}, {'address': '::/64'},
                       {'address': 'fe80::2%eth0/64'},
                       {'allowed_ips': '198.51.100.2/24'}, {'port': True}, {'preshared_key': 'invalid'},
                       {'peer': 'invalid'}, {'name': 'bad\nname'}):
            with self.subTest(fields=list(change)), patch.object(vpn_keys, 'run') as run:
                with self.assertRaises(Refused):
                    vpn_forms.profile('wireguard', {**self.wg, 'private_key': '', **change})
                run.assert_not_called()

    def test_incomplete_or_conflicting_authentication_is_refused_before_parsing(self):
        for change in ({'authentication': 'unknown'}, {'authentication': 'unknown', 'username': 'user'},
                       {'username': 'unexpected'},
                       {'authentication': 'password-tls'}, {'authentication': 'password', 'username': 'user'},
                       {'authentication': 'password-tls', 'username': 'bad\nname'},
                       {'authentication': 'password-tls', 'username': 'user', 'private_key_file': ''}):
            with self.subTest(change=change), self.assertRaises(Refused):
                vpn_forms.profile('openvpn', {**self.ovpn, **change})

    def test_key_generation_has_no_user_input_or_credential_arguments(self):
        from vpn_contract import normalize, schema
        form = {**self.wg, 'private_key': ''}
        normalized = normalize('vpn_prepare_wireguard', form)
        self.assertEqual(normalized['value'], form)
        for field in ('private_key', 'preshared_key'):
            self.assertEqual(schema('vpn_prepare_wireguard')['properties'][field]['format'], 'password')
        with patch.object(vpn_keys, 'run', return_value=self.key) as run:
            vpn_forms.profile('wireguard', {**self.wg, 'private_key': ''})
            self.assertEqual(run.call_args.args, ('genkey',))
        for value in ('x', self.key + '\n', base64.b64encode(bytes(32)).decode()):
            with self.assertRaises(Refused) as caught:
                vpn_forms.profile('wireguard', {**self.wg, 'private_key': value})
            self.assertNotIn(value, str(caught.exception))


if __name__ == '__main__':
    unittest.main()
