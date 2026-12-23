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

    def test_another_accounts_private_profile_does_not_keep_a_removed_vpns_files(self):
        import copy
        import vpn
        other = copy.deepcopy(self.native.entries[self.row['path']])
        other['settings']['connection'].update(uuid='99999999-1111-2222-3333-444444444444', permissions=['user:other:'])
        self.native.entries['/profile/other'] = other
        call = self.native.call
        def private(path, interface, method, *args):
            if path == '/profile/other' and method == 'GetSettings':
                raise vpn.Denied('the native VPN manager denied permission')
            return call(path, interface, method, *args)
        self.saved()
        with patch.object(self.native, 'call', private):
            vpn_assets.collect(self.root, self.native)
            self.assertTrue(self.credential.exists(), 'its own profile is still there')
            self.removed()
            vpn_assets.collect(self.root, self.native)
        self.assertFalse(self.folder.exists())


if __name__ == '__main__':
    unittest.main()
