#!/usr/bin/env python3
"""The tree's code beside the root helpers an updated machine has. `spark-shell update` installs no root file (it ends
in `on terminal --yes`), so after it the new code meets the helper files of the release where `on desktop` last ran,
however old. Each helper's own check, installation(), must accept that set.

The set is BASE's, read from its src/devices.sh; CI fetches that tag (ci.yml, lint). Not the newest release's: one
release could add a file to the install list and the next one need it, and each would pass against the one before.
With no tag the cases skip, and in CI they fail."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
BASE = 'v0.179'   # the first release with the helper files of today. It moves only when update gains a step that installs root files
FIX = ('%s: the tree refuses the helper files %s installs (%s). `spark-shell update` installs no root file, so an updated '
       'machine loses this helper until `on desktop` runs again. Need no new file; or give update a step that installs '
       'root files, and only then move BASE here and the tag ci.yml fetches.')


def git(*words):
    return subprocess.run(['git', '-C', str(REPO), *words], capture_output=True, text=True)


def installed(devices, domain):
    """The files DOMAIN's list in the text DEVICES installs, as that release's own shell function prints them."""
    said = subprocess.run(['sh', '-eu', '-c', devices + '\n%s_permission_files\n' % domain], capture_output=True, text=True)
    if said.returncode:
        raise AssertionError('%s_permission_files did not run: %s' % (domain, said.stderr.strip()))
    return [line.split(' ')[1] for line in said.stdout.splitlines()]


def refusal(domain, files, needs=()):
    """What the tree's DOMAIN_root.installation() says of a root that holds FILES alone: None when it accepts them.
    NEEDS: names its MODULES would have besides its own.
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
        with mock.patch.object(helper, 'trusted', trusted), mock.patch.object(helper, 'HELPER', home), \
                mock.patch.object(helper, 'MODULES', (*helper.MODULES, *needs)):
            try:
                # network_root binds its path as a default when it is defined, firewall_root reads HELPER as it runs
                helper.installation(home) if domain == 'network' else helper.installation()
            except (OSError, ValueError) as error:
                return '%s: %s' % (type(error).__name__, str(error).replace(folder, ''))
    return None


class Updated(unittest.TestCase):
    def base(self, domain):
        shown = git('show', BASE + ':src/devices.sh')
        if shown.returncode:
            if os.environ.get('CI'):
                self.fail('no tag %s in this clone: ci.yml fetches it before this test' % BASE)
            self.skipTest('no tag %s in this clone' % BASE)
        files = installed(shown.stdout, domain)
        self.assertGreater(len(files), 2, files)
        return files

    def accepts(self, domain):
        said = refusal(domain, self.base(domain))
        self.assertIsNone(said, FIX % (domain, BASE, said))

    def test_the_network_helper_of_the_base_is_accepted(self):
        self.accepts('network')

    def test_the_firewall_helper_of_the_base_is_accepted(self):
        self.accepts('firewall')

    def test_a_file_one_release_installs_and_the_next_needs_is_refused(self):
        """In the tree's install list and in MODULES, not in the base: a machine that ran `on desktop` since has it, one
        that only updated does not."""
        for domain, name, needs in (('network', 'newfile.py', 'newfile.py'), ('firewall', 'newfile.py', 'newfile')):
            with self.subTest(domain=domain):
                base = self.base(domain)
                now = [*installed((REPO / 'src/devices.sh').read_text(), domain), 'usr/libexec/spark-shell/%s/%s' % (domain, name)]
                self.assertIsNone(refusal(domain, now, (needs,)))
                said = refusal(domain, base, (needs,))
                self.assertIsNotNone(said)
                self.assertIn(name, said)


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
