#!/usr/bin/env python3
"""Fresh RPM dependency installation in an explicitly disposable VM container.

The container has no systemd PID 1. Native preset/enablement checks are real;
runtime inactivity must remain unconfirmed instead of reporting setup success.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]


def main():
    if (sys.flags.optimize or os.geteuid() != 0
            or os.environ.get('SPARK_SHELL_DISPOSABLE_VM') != '1'
            or os.environ.get('SPARK_SHELL_DISPOSABLE_CONTAINER') != '1'
            or not Path('/run/.containerenv').is_file()
            or not any(name in Path('/sys/class/dmi/id/product_name').read_text()
                       for name in ('QEMU', 'KVM', 'Standard PC'))
            or Path('/proc/1/comm').read_text().strip() == 'systemd'):
        raise RuntimeError('the package proof requires its explicitly disposable VM container')
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    family = release.get('ID', '').strip('"')
    if family not in ('fedora', 'opensuse-tumbleweed'):
        raise RuntimeError('this proof supports only the two RPM reference images')
    if subprocess.run(['rpm', '-q', 'nftables'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        raise RuntimeError('the package proof needs a fresh container without nftables')
    env = dict(os.environ, LC_ALL='C', REPO=str(REPO), ROOT='',
               MANAGER='dnf' if family == 'fedora' else 'zypper')

    def presets():
        return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                for parent in ('/etc', '/run', '/usr/local/lib', '/usr/lib')
                for path in Path(parent, 'systemd/system-preset').glob('*.preset') if path.is_file()}

    script = '. "$REPO/src/packages.sh"; PM=$MANAGER; as_root() { "$@"; }; '
    before = presets()
    with tempfile.TemporaryDirectory(prefix='firewall-install-') as folder:
        env['TMP'] = folder
        local = Path('/etc/systemd/system-preset/00-spark-fixture.preset')
        local.parent.mkdir(parents=True, exist_ok=True)
        with local.open('x') as stream:
            stream.write('enable nftables.service\n')
        try:
            denied = subprocess.run(['sh', '-c', script + 'pkg_install_on nftables'], env=env,
                                    capture_output=True, text=True, timeout=10)
            assert denied.returncode != 0 and 'would enable' in denied.stderr, denied.stderr
            absent = subprocess.run(['rpm', '-q', 'nftables'], capture_output=True, text=True, timeout=5)
            assert absent.returncode == 1, 'the enabling preset reached package installation'
        finally:
            if local.is_symlink() or local.read_text() != 'enable nftables.service\n':
                raise RuntimeError('preserve a concurrently changed fixture preset')
            local.unlink()
        assert presets() == before
        allowed = subprocess.run(['sh', '-c', script + 'pkg_firewall_preset_safe'], env=env,
                                 capture_output=True, text=True, timeout=10)
        assert allowed.returncode == 0, allowed.stderr
        result = subprocess.run(['sh', '-c', script + 'pkg_install_on nftables'], env=env,
                                capture_output=True, text=True, timeout=240)
        assert result.returncode != 0 and 'native service inactivity could not be verified' in result.stderr, result.stdout + result.stderr
        version = subprocess.check_output(['rpm', '-q', 'nftables'], text=True, timeout=5).strip()
        enabled = subprocess.run(['systemctl', '--root=/', 'is-enabled', 'nftables.service'],
                                 capture_output=True, text=True, timeout=5)
        assert enabled.returncode == 1 and enabled.stdout.strip() == 'disabled', enabled.stdout + enabled.stderr
        after = presets()
        assert all(after.get(path) == checksum for path, checksum in before.items()), 'native presets changed'
        print(json.dumps({'result': 'passed', 'simulated_native': True, 'package': version,
                          'runtime_inactivity': 'unconfirmed without systemd PID 1',
                          'checks': ['enabling native preset refuses before installation',
                                     'stock disabled preset permits the native package transaction',
                                     'installed native unit remains disabled', 'native presets preserved',
                                     'unavailable runtime readback prevents setup success']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
