#!/usr/bin/env python3
"""Passive owner evidence never becomes policy authority or starts a manager."""
import copy
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import firewall_owners as owners
from firewall_nft import Refused


class Evidence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.native = Mock()
        self.snapshot = {'other_tables': [], 'other_chains': []}

    def put(self, path, data):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data)
        return file

    def observe(self, reply=b'method return\n   boolean false\n'):
        with patch.object(owners, 'native_read', return_value=reply) as read:
            result = owners.evidence(self.native, self.snapshot, self.root)
        read.assert_called_once_with(self.native, ['firewalld-owner'])
        self.assertTrue(owners.valid(result))
        self.native.transaction.assert_not_called()
        return result

    def test_no_nft_rules_does_not_mean_no_legacy_filtering(self):
        self.put('proc/net/ip_tables_names', 'nat\nfilter\n')
        self.put('proc/net/ip6_tables_names', '')
        result = self.observe()
        self.assertEqual(result['legacy'], {'ipv4_filter_table': 'observed', 'ipv6_filter_table': 'not-observed'})
        self.assertEqual(result['firewalld']['service'], 'absent')
        self.assertEqual(result['ufw']['configured_enabled'], 'unknown')

    def test_multiple_managers_and_kernel_evidence_remain_separate(self):
        self.put('etc/firewalld/firewalld.conf', '# saved configuration\nFirewallBackend=iptables\n')
        self.put('etc/ufw/ufw.conf', 'ENABLED=yes\n')
        self.snapshot['other_tables'] = [{'family': 'inet', 'name': 'firewalld'}]
        self.snapshot['other_chains'] = [
            {'family': 'ip', 'table': 'filter', 'name': 'ufw-user-' + direction}
            for direction in ('input', 'output', 'forward')]
        self.snapshot['other_chains'].append({'family': 'ip6', 'table': 'filter', 'name': 'ufw6-user-input'})
        before = copy.deepcopy(self.snapshot)
        result = self.observe(b'method return\n   boolean true\n')
        self.assertEqual(result['firewalld'], {'service': 'present', 'configured_backend': 'iptables', 'nft_table': 'observed'})
        self.assertEqual(result['ufw'], {'configured_enabled': 'yes', 'ipv4_chains': 'complete', 'ipv6_chains': 'partial'})
        self.assertEqual(self.snapshot, before)
        self.assertEqual(result['legacy']['ipv4_filter_table'], 'unknown')

    def test_wrong_family_and_names_do_not_claim_a_manager(self):
        self.snapshot['other_tables'] = [{'family': 'bridge', 'name': 'firewalld'}]
        self.snapshot['other_chains'] = [{'family': 'ip', 'table': 'foreign', 'name': 'ufw-user-input'},
            {'family': 'ip6', 'table': 'filter', 'name': 'ufw-user-output'}]
        result = self.observe()
        self.assertEqual(result['firewalld']['nft_table'], 'not-observed')
        self.assertEqual(result['ufw']['ipv4_chains'], 'not-observed')
        self.assertEqual(result['ufw']['ipv6_chains'], 'not-observed')

    def test_unavailable_or_malformed_bus_is_unknown_but_cancellation_propagates(self):
        for value in (b'', b'boolean true\nboolean false\n', b'boolean invalid\n', b'\xff'):
            self.assertEqual(self.observe(value)['firewalld']['service'], 'unknown')
        with patch.object(owners, 'native_read', side_effect=Refused('unavailable')):
            self.assertEqual(owners.service(self.native), 'unknown')
            self.native.check.side_effect = Refused('cancelled', 'cancelled')
            with self.assertRaises(Refused) as result:
                owners.service(self.native)
            self.assertEqual(result.exception.status, 'cancelled')

    def test_native_service_restart_is_observed_without_a_cached_owner(self):
        with patch.object(owners, 'native_read', side_effect=[b'boolean true\n', b'boolean false\n', b'boolean true\n']):
            self.assertEqual([owners.service(self.native) for _ in range(3)], ['present', 'absent', 'present'])

    def test_untrusted_config_is_data_and_duplicates_or_private_links_are_unknown(self):
        file = self.put('etc/ufw/ufw.conf', 'ENABLED=$(touch never-run)\n')
        self.assertEqual(self.observe()['ufw']['configured_enabled'], 'unknown')
        file.write_text('ENABLED=yes\nENABLED=no\n')
        self.assertEqual(self.observe()['ufw']['configured_enabled'], 'unknown')
        file.unlink()
        target = self.put('other', 'ENABLED=yes\n')
        file.symlink_to(target)
        self.assertEqual(self.observe()['ufw']['configured_enabled'], 'unknown')
        self.assertEqual(target.read_text(), 'ENABLED=yes\n')

    def test_oversize_special_and_disappearing_files_are_unknown(self):
        file = self.put('bounded', 'x' * 65537)
        self.assertIsNone(owners.text(file))
        file.unlink(); os.mkfifo(file)
        self.assertIsNone(owners.text(file))  # O_NONBLOCK prevents waiting for a writer.
        file.unlink(); file.mkdir()
        self.assertIsNone(owners.text(file))
        file.rmdir()
        self.assertIsNone(owners.text(file))

    def test_replacement_and_in_place_edits_do_not_publish_a_mixed_config(self):
        file = self.put('config', 'ENABLED=yes\n')
        actual = os.read
        for replace in (True, False):
            file.write_text('ENABLED=yes\n')
            def read(descriptor, size):
                data = actual(descriptor, size)
                if replace:
                    other = self.put('replacement', 'ENABLED=no\n')
                    other.replace(file)
                else:
                    file.write_text('ENABLED=no\n')
                return data
            with patch.object(owners.os, 'read', side_effect=read):
                self.assertIsNone(owners.text(file))

    def test_fragmented_reads_require_eof_and_remain_cancellable(self):
        file = self.put('config', 'ENABLED=yes\nENABLED=no\n')
        tables = self.put('tables', 'nat\nmangle\nfilter\n')
        actual = os.read
        with patch.object(owners.os, 'read', side_effect=lambda descriptor, size: actual(descriptor, min(4, size))):
            self.assertEqual(owners.setting(file, 'ENABLED', ('yes', 'no')), 'unknown')
            self.assertEqual(owners.legacy(tables), 'observed')
            check = Mock(side_effect=[None, None, Refused('cancelled', 'cancelled')])
            with self.assertRaises(Refused) as result:
                owners.text(file, check=check)
            self.assertEqual(result.exception.status, 'cancelled')

    def test_public_contract_rejects_added_fields_and_wrong_types(self):
        result = self.observe()
        for value in (None, [], {}, dict(result, command='unsupported')):
            self.assertFalse(owners.valid(value))
        for field in ('service', 'configured_backend', 'nft_table'):
            bad = copy.deepcopy(result)
            for value in (True, None, {}, [], 'untrusted'):
                bad['firewalld'][field] = value
                self.assertFalse(owners.valid(bad))

    def test_native_fixture_rejects_shared_configuration_before_writing(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import firewall_owners_native as fixture
        private = ('/run', '/tmp', '/var', '/etc/firewalld', '/etc/ufw')
        for missing in (*private, '/tmp/native-config'):
            mounts = ''.join('1 0 0:1 / ' + name + ' rw - tmpfs tmpfs rw\n'
                             for name in private if name != missing)
            if missing != '/tmp/native-config':
                mounts += '2 0 0:2 / /tmp/native-config ro - ext4 /dev/fixture rw\n'
            with self.subTest(missing=missing), patch.object(fixture, 'fence'), \
                    patch.object(fixture, '__file__', '/tmp/repo/test/firewall_owners_native.py'), \
                    patch.object(fixture.os, 'readlink', return_value='private'), \
                    patch.object(Path, 'read_text', lambda path: mounts if str(path).endswith('mountinfo') else 'bwrap\n'), \
                    patch.object(fixture.shutil, 'copytree') as write:
                with self.assertRaisesRegex(RuntimeError, 'private namespaces'):
                    fixture.inside('parent-network', 'parent-pid')
                write.assert_not_called()

    def test_rows_label_nft_counts_and_keep_legacy_evidence_read_only(self):
        from firewall_transaction import POLICY_OFF
        self.put('proc/net/ip_tables_names', 'filter\n')
        target = 'firewall:' + 'a' * 64
        state = {'reference': target, 'status': 'unmanaged', 'scope': 'managed rules only',
                 'policy': POLICY_OFF, 'other_tables': 0, 'other_filter_hooks': 0,
                 'saved_policy': None, 'undo_policy': None, 'unresolved': None,
                 'native_owners': self.observe()}
        file = self.put('status.json', json.dumps(state))
        repo = Path(__file__).resolve().parents[1]
        script = '. "$REPO/src/firewall.sh"; provide_person_ok() { return 1; }; SCRUB_JQ=.; firewall_rows "$STATE"'
        result = subprocess.run(['sh', '-c', script], env=dict(os.environ, REPO=str(repo), STATE=str(file)),
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)['rows']
        self.assertIn('0 other nftables tables', rows[0]['columns'])
        by_id = {row['id']: row for row in rows}
        self.assertIn('IPv4 observed', by_id[target + ':legacy']['columns'])
        self.assertIn('IPv6 unknown', by_id[target + ':legacy']['columns'])
        for owner in ('firewalld', 'ufw', 'legacy'):
            row = by_id[target + ':' + owner]
            self.assertIsNone(row['tool'])
            self.assertEqual(row['more'], [])
        self.assertTrue(all(step['arguments']['target'] == target for step in rows[0]['more']))


if __name__ == '__main__':
    unittest.main()
