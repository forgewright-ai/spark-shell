#!/usr/bin/env python3
"""Private firewall journal failures in temporary, unprivileged directories."""
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from firewall_journal import Journal, Refused, LIMIT


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / 'firewall'

    def journal(self, check=lambda: None):
        return Journal(self.directory, check)

    def test_committed_intent_survives_restart_and_is_private(self):
        with self.journal() as record:
            self.assertIsNone(record.read())
            record.save({'pending': {'revision': 'a' * 32}, 'status': 'prepared'})
        with self.journal() as record:
            self.assertEqual(record.read()['status'], 'prepared')
            record.save({'status': 'verified'})
        self.assertEqual(json.loads((self.directory / 'state.json').read_text()), {'status': 'verified'})
        self.assertEqual(self.directory.stat().st_mode & 0o777, 0o700)
        for path in self.directory.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_parent_directory_entry_is_durable_before_the_record_can_be_used(self):
        synced, sync = [], os.fsync
        def fsync(fd):
            info = os.fstat(fd)
            synced.append((info.st_dev, info.st_ino))
            sync(fd)
        with patch('firewall_journal.os.fsync', fsync), self.journal() as record:
            record.save({'status': 'prepared'})
        parent = self.directory.parent.stat()
        self.assertEqual(synced[0], (parent.st_dev, parent.st_ino))

    def test_a_fifo_cannot_block_validation_before_the_deadline(self):
        with self.journal():
            pass
        os.mkfifo(self.directory / 'state.json', 0o600)
        script = ('import sys; sys.path.insert(0,sys.argv[1]); from firewall_journal import Journal,Refused\n'
                  'try:\n with Journal(sys.argv[2],lambda:None): pass\n'
                  'except Refused: sys.exit(0)\n'
                  'sys.exit(1)\n')
        process = subprocess.Popen([sys.executable, '-I', '-c', script,
                                    str(Path(__file__).resolve().parents[1] / 'lib'), str(self.directory)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertEqual(process.wait(timeout=2), 0)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()

    def test_external_edit_during_commit_is_not_adopted_as_our_record(self):
        with self.journal() as record:
            record.save({'status': 'before'})
            sync = os.fsync
            def edited(fd):
                sync(fd)
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    (self.directory / 'state.json').write_text('{"status":"external"}')
            with patch('firewall_journal.os.fsync', edited), self.assertRaises(Refused) as caught:
                record.save({'status': 'after'})
            self.assertEqual(caught.exception.status, 'unconfirmed')
            with self.assertRaisesRegex(Refused, 'newer record'):
                record.save({'status': 'overwrite'})
            self.assertEqual(json.loads((self.directory / 'state.json').read_text()), {'status': 'external'})

    def test_external_file_edit_or_replacement_is_preserved(self):
        for replace in (False, True):
            with self.subTest(replace=replace), self.journal() as record:
                record.save({'status': 'before'})
                path = self.directory / 'state.json'
                if replace:
                    path.unlink()
                path.write_text('{"status":"external"}')
                path.chmod(0o600)
                with self.assertRaisesRegex(Refused, 'newer record'):
                    record.save({'status': 'overwrite'})
                self.assertEqual(json.loads(path.read_text()), {'status': 'external'})
                self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ['.lock', 'state.json'])

    def test_identical_replacement_does_not_renew_the_observed_file(self):
        with self.journal() as record:
            record.save({'status': 'before'})
            path = self.directory / 'state.json'
            replacement = self.directory / 'external'
            replacement.write_bytes(path.read_bytes())
            replacement.chmod(0o600)
            replacement.replace(path)
            with self.assertRaisesRegex(Refused, 'newer record'):
                record.save({'status': 'after'})

    def test_symlinks_and_hardlinks_cannot_redirect_the_fixed_record(self):
        victim = Path(self.temporary.name) / 'victim'
        victim.write_text('{"untouched":true}')
        victim.chmod(0o600)
        for linked in ('symbolic', 'hard'):
            with self.subTest(linked=linked), self.journal() as record:
                path = self.directory / 'state.json'
                if linked == 'symbolic':
                    path.symlink_to(victim)
                else:
                    os.link(victim, path)
                try:
                    with self.assertRaises((Refused, OSError)):
                        record.save({'overwrite': True})
                finally:
                    path.unlink()
                self.assertEqual(victim.read_text(), '{"untouched":true}')

    def test_exposed_permissions_and_replaced_directory_are_refused(self):
        self.directory.mkdir(mode=0o755)
        with self.assertRaises(Refused):
            with self.journal():
                self.fail('an exposed journal directory was accepted')
        self.directory.chmod(0o700)
        with self.journal() as record:
            record.save({'status': 'before'})
            path = self.directory / 'state.json'
            path.chmod(0o644)
            with self.assertRaises(Refused):
                record.read()
            path.chmod(0o600)
            self.directory.rename(self.directory.with_name('old'))
            self.directory.mkdir(mode=0o700)
            with self.assertRaises(Refused):
                record.save({'status': 'after'})
            self.assertEqual(list(self.directory.iterdir()), [])

    def test_invalid_and_oversized_records_are_preserved(self):
        with self.journal():
            pass
        path = self.directory / 'state.json'
        for data in (b'{', b'[]', b'{"x":1,"x":2}', b'{"x":NaN}', b'\xff', b'x' * (LIMIT + 1)):
            path.write_bytes(data)
            path.chmod(0o600)
            with self.subTest(data=data[:32]), self.assertRaises(Refused):
                with self.journal():
                    self.fail('invalid journal accepted')
            self.assertEqual(path.read_bytes(), data)

    def test_lock_wait_cancels_and_releases_descriptors(self):
        end = time.monotonic() + .05
        def check():
            if time.monotonic() >= end:
                raise Refused('cancelled', 'cancelled')
        with self.journal():
            waiting = self.journal(check)
            with self.assertRaisesRegex(Refused, 'cancelled'):
                with waiting:
                    self.fail('concurrent writer acquired the lock')
            self.assertIsNone(waiting.folder)
            self.assertIsNone(waiting.lock)
        with self.journal():
            pass

    def test_write_failure_preserves_the_previous_complete_record(self):
        with self.journal() as record:
            record.save({'status': 'before'})
            with patch('firewall_journal.os.write', side_effect=OSError('fixture write failure')):
                with self.assertRaises(OSError):
                    record.save({'status': 'after'})
            self.assertEqual(record.read(), {'status': 'before'})
            self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ['.lock', 'state.json'])

    def test_sigkill_at_commit_leaves_a_complete_recoverable_record(self):
        for after in (False, True):
            with self.journal() as record:
                record.save({'status': 'before'})
            child = os.fork()
            if child == 0:
                try:
                    replace = os.replace
                    def interrupted(*args, **kwargs):
                        if after:
                            replace(*args, **kwargs)
                        os.kill(os.getpid(), signal.SIGKILL)
                    with self.journal() as record, patch('firewall_journal.os.replace', interrupted):
                        record.save({'status': 'after'})
                finally:
                    os._exit(1)
            _, status = os.waitpid(child, 0)
            self.assertTrue(os.WIFSIGNALED(status))
            self.assertEqual(os.WTERMSIG(status), signal.SIGKILL)
            with self.journal() as record:
                self.assertEqual(record.read(), {'status': 'after' if after else 'before'})


if __name__ == '__main__':
    unittest.main()
