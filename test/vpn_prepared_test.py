#!/usr/bin/env python3
"""Private VPN review binds immutable assets and a single native submission."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import vpn_prepared
from vpn import Refused


class Manifest(unittest.TestCase):
    """Only the private workspace's own files, with private modes, are bound."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)/'import'
        self.folder.mkdir(mode=0o700)

    def file(self, name, mode=0o600):
        path = self.folder/name
        path.write_text('private-input')
        path.chmod(mode)
        return path

    def test_shared_or_linked_assets_are_refused(self):
        self.file('client.key')
        self.assertEqual(list(vpn_prepared.manifest(self.folder)), ['client.key'])
        self.file('ca.pem', 0o644)
        with self.assertRaisesRegex(Refused, 'asset changed'):
            vpn_prepared.manifest(self.folder)
        (self.folder/'ca.pem').unlink()
        (self.folder/'link.pem').symlink_to(self.folder/'client.key')
        with self.assertRaisesRegex(Refused, 'asset changed'):
            vpn_prepared.manifest(self.folder)

    def test_too_many_assets_are_refused(self):
        for number in range(129):
            self.file('asset-%d' % number)
        with self.assertRaisesRegex(Refused, 'too many assets'):
            vpn_prepared.manifest(self.folder)


class Prepared(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/'original.conf'
        self.source.write_text('[Interface]\nPrivateKey=private-input\n')
        self.native = SimpleNamespace(check=lambda: None)
        self.store = vpn_prepared.Imports(self.native, 'a'*32, self.root/'imports')
        self.addCleanup(self.store.close)
        self.values = {'protocol': 'wireguard', 'source': str(self.source), 'name': 'Office'}
        connection = SimpleNamespace(clear_secrets=lambda: None,
            get_uuid=lambda: '11111111-1111-4111-8111-111111111111',
            get_setting_ip4_config=lambda: None, get_setting_ip6_config=lambda: None,
            get_setting_by_name=lambda _: SimpleNamespace(get_private_key=lambda: None),
            to_dbus=lambda _: SimpleNamespace(unpack=lambda: {'connection': {'type': 'wireguard', 'id': 'Office'}}))
        fake_nm = SimpleNamespace(ConnectionSerializationFlags=SimpleNamespace(NO_SECRETS=1))
        for context in (patch.object(vpn_prepared, 'prepare', return_value=connection),
                        patch.dict(sys.modules, {'gi.repository': SimpleNamespace(NM=fake_nm)})):
            context.start()
            self.addCleanup(context.stop)

    def prepare(self):
        return self.store.prepare(self.values)['prepared']

    def test_review_never_exports_source_credentials_and_cancel_removes_draft(self):
        review = self.store.prepare(self.values)
        self.assertNotIn('private-input', json.dumps(review))
        self.assertNotIn(str(self.source), json.dumps(review))
        folder = next(iter(self.store.entries.values()))['folder']
        self.assertTrue(folder.exists())
        self.assertEqual(self.store.cancel(review['prepared'])['status'], 'succeeded')
        self.assertFalse(folder.exists())
        with self.assertRaises(Refused):
            self.store.commit(review['prepared'])

    def test_original_replacement_cannot_change_prepared_assets(self):
        reference = self.prepare()
        entry = next(iter(self.store.entries.values()))
        self.source.write_text('[Interface]\nPrivateKey=different-input\n')
        result = {'status': 'succeeded', 'recovery': 'vpn-created:' + 'c'*32}
        with patch.object(vpn_prepared, 'create', return_value=result) as create:
            self.assertEqual(self.store.commit(reference), result)
            create.assert_called_once_with(self.native, entry['connection'])
        self.assertTrue(entry['folder'].exists())  # Saved native profiles may reference these assets.
        self.assertFalse(self.store.entries)
        with self.assertRaises(Refused):
            self.store.commit(reference)

    def test_review_refresh_is_private_bound_and_does_not_mutate_the_draft(self):
        reference = self.prepare()
        self.assertEqual(self.store.pending(), [{'prepared': reference, 'name': 'Office', 'type': 'wireguard'}])
        review = self.store.show(reference)
        self.assertNotIn('private-input', json.dumps(review))
        self.assertNotIn(str(self.source), json.dumps(review))
        review['name'] = 'changed by the client'
        self.assertEqual(self.store.show(reference)['name'], 'Office')
        self.source.write_text('changed original')
        self.assertEqual(self.store.show(reference)['name'], 'Office')
        with self.assertRaises(Refused):
            self.store.show(reference.replace('a'*32, 'b'*32))
        self.store.cancel(reference)
        self.assertEqual(self.store.pending(), [])
        with self.assertRaises(Refused):
            self.store.show(reference)

    def test_review_refresh_refuses_changed_expired_or_submitted_drafts(self):
        for change in ('asset', 'expired', 'submitted'):
            reference = self.prepare()
            entry = next(iter(self.store.entries.values()))
            if change == 'asset':
                (entry['folder']/'profile.conf').write_text('changed private snapshot')
            elif change == 'expired':
                entry['expires'] = 0
            else:
                entry['attempted'] = True
            with self.assertRaises(Refused):
                self.store.show(reference)
            if change != 'asset':
                self.assertEqual(self.store.pending(), [])
            # Simulate a definite no-write outcome solely to clean this fixture.
            entry['attempted'] = False
            self.store.close()

    def test_review_resource_preserves_exact_save_and_cancel_identity(self):
        reference = self.prepare()
        value = self.store.show(reference)
        value.update(public_key='public fixture key', peers=[{'public_key': 'peer fixture key',
            'endpoint': 'vpn.example:51820', 'allowed_ips': ['198.18.0.0/24']}])
        for family in ('ipv4', 'ipv6'):
            value[family].update(addresses=['198.18.0.2/24'] if family == 'ipv4' else [], routes=[], dns=[],
                gateway='', allow_default_route=False, automatic_routes=True)
        review = self.root/'review.json'
        review.write_text(json.dumps(value))
        script = '''. "$REPO/src/vpn.sh"
provide_person_ok() { test "$HUMAN" = 1; }
vpn_request() { cat "$REVIEW"; }
SCRUB_JQ=.
provide_vpn_prepared "$REFERENCE"
'''
        env = dict(os.environ, REPO=str(Path(__file__).resolve().parents[1]), TMP=str(self.root),
                   REVIEW=str(review), REFERENCE=reference, HUMAN='1')
        result = subprocess.run(['sh'], input=script, env=env, text=True, capture_output=True, check=True)
        rows = json.loads(result.stdout)['rows']
        self.assertEqual([row['tool'] for row in rows if row['tool']], [
            {'name': 'vpn_import_create', 'arguments': {'prepared': reference}},
            {'name': 'vpn_import_cancel', 'arguments': {'prepared': reference}}])
        self.assertEqual(len({row['id'] for row in rows}), len(rows))
        self.assertIn('public fixture key', result.stdout)
        self.assertIn('198.18.0.2/24', result.stdout)
        review.write_text(json.dumps(self.store.show(reference)))
        incomplete = subprocess.run(['sh'], input=script, env=env, text=True, capture_output=True, check=True)
        missing = json.loads(incomplete.stdout)['rows']
        self.assertTrue(all(isinstance(value, str) for row in missing for value in row['columns']))
        self.assertTrue(any(row['text'] == 'public key' and row['columns'] == ['unavailable'] for row in missing))
        self.assertEqual([row['columns'] for row in missing if row['text'] in ('ipv4', 'ipv6')],
                         [['native configuration unavailable'], ['native configuration unavailable']])
        self.assertNotIn('no default route', incomplete.stdout)
        self.assertNotIn('explicit routes only', incomplete.stdout)
        refused = subprocess.run(['sh'], input=script, env={**env, 'HUMAN': '0'}, text=True, capture_output=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(refused.stdout, '')

    def test_changed_staged_asset_is_refused_before_creation(self):
        reference = self.prepare()
        entry = next(iter(self.store.entries.values()))
        (entry['folder']/'profile.conf').write_text('[Interface]\nPrivateKey=replaced\n')
        with patch.object(vpn_prepared, 'create') as create, self.assertRaises(Refused):
            self.store.commit(reference)
        create.assert_not_called()

    def test_unconfirmed_native_creation_retains_assets_but_cannot_repeat(self):
        reference = self.prepare()
        folder = next(iter(self.store.entries.values()))['folder']
        with patch.object(vpn_prepared, 'create', side_effect=Refused('lost reply', 'unconfirmed')):
            with self.assertRaises(Refused):
                self.store.commit(reference)
        with self.assertRaises(Refused):
            self.store.commit(reference)
        self.store.close()
        self.assertTrue(folder.exists())

    def test_native_denial_can_be_cancelled_without_retaining_unused_credentials(self):
        reference = self.prepare()
        folder = next(iter(self.store.entries.values()))['folder']
        with patch.object(vpn_prepared, 'create', side_effect=Refused('native permission denied')):
            with self.assertRaises(Refused):
                self.store.commit(reference)
        self.store.cancel(reference)
        self.assertFalse(folder.exists())

    def test_cancellation_after_creation_retains_recovery_and_assets(self):
        reference = self.prepare()
        folder = next(iter(self.store.entries.values()))['folder']
        result = {'status': 'succeeded', 'recovery': 'vpn-created:' + 'c'*32}
        def created(*args):
            self.native.check = lambda: (_ for _ in ()).throw(Refused('cancelled', 'cancelled'))
            return result
        with patch.object(vpn_prepared, 'create', side_effect=created), self.assertRaises(Refused) as caught:
            self.store.commit(reference)
        self.assertEqual(caught.exception.status, 'unconfirmed')
        self.assertEqual(caught.exception.recovery, result['recovery'])
        self.assertTrue(folder.exists())

    def test_asset_durability_failure_prevents_native_creation(self):
        reference = self.prepare()
        with patch.object(vpn_prepared.os, 'fsync', side_effect=OSError('fixture disk unavailable')):
            with patch.object(vpn_prepared, 'create') as create, self.assertRaises(Refused) as caught:
                self.store.commit(reference)
            create.assert_not_called()
            self.assertEqual(caught.exception.status, 'failed')
        self.store.cancel(reference)

    def test_assets_are_flushed_before_native_creation(self):
        import os
        import stat
        calls = []
        sync = os.fsync
        def synced(fd):
            info = os.fstat(fd)
            calls.append((info.st_dev, info.st_ino, stat.S_ISDIR(info.st_mode)))
            sync(fd)
        def created(*args):
            entry = next(iter(self.store.entries.values()))
            for directory in (entry['folder'], entry['owner'], self.store.folder, self.store.folder.parent):
                info = directory.stat()
                self.assertIn((info.st_dev, info.st_ino, True), calls)
            for path in entry['folder'].rglob('*'):
                if path.is_file():
                    info = path.stat()
                    at = calls.index((info.st_dev, info.st_ino, False))
                    self.assertTrue(any(item[2] for item in calls[at+1:]))
            return {'status': 'succeeded', 'recovery': 'vpn-created:' + 'c'*32}
        with patch.object(vpn_prepared.os, 'fsync', side_effect=synced), patch.object(vpn_prepared, 'create', side_effect=created):
            reference = self.prepare()
            self.store.commit(reference)

    def test_expiration_and_provider_replacement_refuse_old_references(self):
        reference = self.prepare()
        entry = next(iter(self.store.entries.values()))
        with self.assertRaises(Refused):
            self.store.commit(reference.replace('a'*32, 'b'*32))
        entry['expires'] = 0
        with self.assertRaises(Refused):
            self.store.commit(reference)
        self.assertFalse(entry['folder'].exists())

    def test_unknown_fields_and_asset_symlinks_are_refused(self):
        with self.assertRaises(Refused):
            self.store.prepare({**self.values, 'password': 'private-input'})
        reference = self.prepare()
        folder = next(iter(self.store.entries.values()))['folder']
        (folder/'other').symlink_to(self.source)
        with patch.object(vpn_prepared, 'create') as create, self.assertRaises(Refused):
            self.store.commit(reference)
        create.assert_not_called()


if __name__ == '__main__':
    unittest.main()
