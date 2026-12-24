#!/usr/bin/env python3
"""The tree's code beside the root helpers an updated machine has. `spark-shell update` installs no root file (it ends
in `on terminal --yes`), so after it the new code meets the helper files the last release's `on desktop` put under
/usr/libexec. Each helper's own check, installation(), must accept that set.

The set is read from the newest release tag here, its src/devices.sh; CI fetches that tag (ci.yml, lint). With no tag
the cases skip, and in CI they fail."""
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
FIX = ('%s: the tree refuses the helper files %s installs (%s). `spark-shell update` installs no root file, so an updated '
       'machine loses this helper until `on desktop` runs again. Add a migration step to update, and teach this test of it, '
       'or need no new file.')


def git(*words):
    return subprocess.run(['git', '-C', str(REPO), *words], capture_output=True, text=True)


def newest():
    tags = [t for t in git('tag', '--list', 'v*').stdout.split() if re.fullmatch(r'v\d+(\.\d+){1,2}', t)]
    return max(tags, key=lambda t: tuple(map(int, t[1:].split('.'))), default=None)


def installed(devices, domain):
    """The files DOMAIN's list in the text DEVICES installs, as that release's own shell function prints them."""
    said = subprocess.run(['sh', '-eu', '-c', devices + '\n%s_permission_files\n' % domain], capture_output=True, text=True)
    if said.returncode:
        raise AssertionError('%s_permission_files did not run: %s' % (domain, said.stderr.strip()))
    return [line.split(' ')[1] for line in said.stdout.splitlines()]


def refusal(domain, files):
    """What the tree's DOMAIN_root.installation() says of a root that holds FILES alone: None when it accepts them.
    Only root's ownership is let go, which a test cannot give: every path must still be a plain file."""
    spec = importlib.util.spec_from_file_location(domain + '_root_under_test', REPO / 'lib' / (domain + '_root.py'))
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)

    def trusted(path, directory=False):
        if not (Path(path).is_dir() if directory else Path(path).is_file()):
            raise FileNotFoundError(2, 'No such file or directory', str(path))

    with tempfile.TemporaryDirectory() as folder:
        for name in files:
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('')
            path.chmod(0o755 if path.name == domain + '_root.py' else 0o644)
        home = Path(folder) / str(helper.HELPER).lstrip('/')
        with mock.patch.object(helper, 'trusted', trusted), mock.patch.object(helper, 'HELPER', home):
            try:
                # network_root binds its path as a default when it is defined, firewall_root reads HELPER as it runs
                helper.installation(home) if domain == 'network' else helper.installation()
            except (OSError, ValueError) as error:
                return '%s: %s' % (type(error).__name__, str(error).replace(folder, ''))
    return None


class Updated(unittest.TestCase):
    def accepts(self, domain):
        tag = newest()
        if tag is None:
            if os.environ.get('CI'):
                self.fail('no release tag in this clone: ci.yml fetches the newest before this test')
            self.skipTest('no release tag in this clone')
        shown = git('show', tag + ':src/devices.sh')
        self.assertEqual(shown.returncode, 0, shown.stderr)
        files = installed(shown.stdout, domain)
        self.assertGreater(len(files), 2, files)
        said = refusal(domain, files)
        self.assertIsNone(said, FIX % (domain, tag, said))

    def test_the_network_helper_of_the_last_release_is_accepted(self):
        self.accepts('network')

    def test_the_firewall_helper_of_the_last_release_is_accepted(self):
        self.accepts('firewall')


class Caught(unittest.TestCase):
    """The check itself: the tree's own list is accepted, and one file short of it is refused by name."""
    def test_a_file_the_release_does_not_install_is_refused(self):
        devices = (REPO / 'src/devices.sh').read_text()
        for domain in ('network', 'firewall'):
            files = installed(devices, domain)
            self.assertIsNone(refusal(domain, files))
            for gone in (f for f in files if f.endswith('.py')):
                with self.subTest(domain=domain, gone=gone):
                    said = refusal(domain, [f for f in files if f != gone])
                    self.assertIsNotNone(said)
                    self.assertIn(Path(gone).name, said)


if __name__ == '__main__':
    unittest.main()
