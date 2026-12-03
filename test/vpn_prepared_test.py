#!/usr/bin/env python3
"""Private VPN review binds immutable assets and a single native submission."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import vpn_prepared
from vpn import Refused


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
