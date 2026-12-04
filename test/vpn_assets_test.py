#!/usr/bin/env python3
"""Credential files outlive uncertainty, but not proven abandonment/removal."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO/'lib'), str(REPO/'test')]
from vpn_connections_test import NativeConnections
from vpn import Refused
import vpn_assets


class Assets(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'imports'
        self.native = NativeConnections()
        self.addCleanup(self.native.observer.close)
        self.folder, self.assets, self.fd = vpn_assets.allocate(self.root)
        self.addCleanup(self.unlock)
        self.credential = self.assets/'private-input'
        self.credential.write_text('synthetic-credential')
        self.credential.chmod(0o600)
        self.row = self.native.snapshot()[0]

    def unlock(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def saved(self):
        vpn_assets.state(self.folder, 'saved', self.row['uuid'], 'vpn-created:' + 'c'*32)
        self.unlock()

    def removed(self):
        del self.native.entries[self.row['path']]
        self.native.emit('Removed', path=self.row['path'])

    def test_active_preparation_is_preserved_and_abandoned_preparation_is_cleaned(self):
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())
        self.unlock()  # The kernel releases this same lock after process death.
        vpn_assets.collect(self.root, self.native)
        self.assertFalse(self.folder.exists())

    def test_lost_creation_acknowledgement_is_never_cleanup_authority(self):
        vpn_assets.state(self.folder, 'submitting', self.row['uuid'])
        self.unlock()
        self.removed()
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())

    def test_saved_credentials_are_cleaned_only_after_native_removal(self):
        self.saved()
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())
        self.removed()
        vpn_assets.collect(self.root, self.native)
        self.assertFalse(self.folder.exists())

    def test_another_native_profile_referencing_the_files_preserves_them(self):
        self.saved()
        self.removed()
        other = next(iter(self.native.entries.values()))['settings']
        other['vpn'] = {'data': {'ca': str(self.credential)}}
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())
        del other['vpn']
        vpn_assets.collect(self.root, self.native)
        self.assertFalse(self.folder.exists())

    def test_failed_readback_and_concurrent_changes_preserve_credentials(self):
        self.saved()
        self.removed()
        with patch.object(self.native, 'profile', side_effect=Refused('unavailable')):
            vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())
        profile = self.native.profile
        def changed(path):
            value = profile(path)
            self.native.entries[path]['version'] += 1
            return value
        with patch.object(self.native, 'profile', side_effect=changed):
            vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())

    def test_enterprise_certificate_references_preserve_imported_assets(self):
        self.saved()
        self.removed()
        other = next(iter(self.native.entries.values()))['settings']
        path = ('file://' + str(self.credential)).encode() + b'\0'
        for value in (path, list(path), b'file://invalid', 'unknown encoding'):
            with self.subTest(encoding=type(value).__name__):
                other['802-1x'] = {'phase2-ca-cert': value}
                vpn_assets.collect(self.root, self.native)
                self.assertTrue(self.credential.exists())
        other['802-1x'] = {'ca-cert': b'\x30synthetic-DER-blob'}
        vpn_assets.collect(self.root, self.native)
        self.assertFalse(self.folder.exists())

    def test_ownership_others_can_read_is_never_cleanup_authority(self):
        self.saved()
        (self.folder/'.state').chmod(0o644)
        self.removed()
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())

    def test_unknown_or_symlinked_ownership_is_never_removed(self):
        self.unlock()
        (self.folder/'.state').write_text('{}')
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())
        (self.folder/'.state').unlink()
        (self.folder/'.state').symlink_to(self.credential)
        vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())

    def test_reference_added_during_final_enumeration_is_preserved(self):
        self.saved()
        self.removed()
        call, enumerations = self.native.call, 0
        def changed(path, interface, method, *args):
            nonlocal enumerations
            result = call(path, interface, method, *args)
            if method == 'ListConnections':
                enumerations += 1
                if enumerations == 2:
                    other = next(iter(self.native.entries.values()))
                    other['settings']['vpn'] = {'data': {'ca': str(self.credential)}}
                    other['version'] += 1
            return result
        with patch.object(self.native, 'call', side_effect=changed):
            vpn_assets.collect(self.root, self.native)
        self.assertTrue(self.credential.exists())


if __name__ == '__main__':
    unittest.main()
