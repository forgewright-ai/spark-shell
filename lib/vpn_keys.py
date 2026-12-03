"""Fixed native WireGuard key operations over private, bounded pipes."""
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from vpn import Refused, public_key


def run(operation, secret='', check=lambda: None):
    if operation not in ('genkey', 'pubkey') or (operation == 'genkey' and secret):
        raise Refused('choose a supported WireGuard key operation')
    if operation == 'pubkey':
        public_key(secret)  # The same canonical 32-byte encoding, never echoed.
    check()
    process = subprocess.Popen([sys.executable, '-B', '-I', str(Path(__file__).resolve()),
        operation, str(os.getpid())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, close_fds=True,
        env={'PATH': os.defpath, 'HOME': '/', 'LANG': 'C.UTF-8'})
    data = bytearray()
    try:
        process.stdin.write((secret + '\n').encode('ascii') if secret else b'')
        process.stdin.close()
        end = time.monotonic() + 5
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                check()
                if time.monotonic() >= end:
                    raise Refused('the native WireGuard key operation timed out')
                if not selector.select(.05):
                    continue
                part = os.read(process.stdout.fileno(), 128)
                if not part:
                    break
                data.extend(part)
                if len(data) > 45:
                    raise Refused('the native WireGuard key operation failed')
        check()
        process.wait(timeout=max(.01, end - time.monotonic()))
        if process.returncode or len(data) != 45 or data[-1:] != b'\n':
            raise Refused('the native WireGuard key operation failed')
        return public_key(data[:-1].decode('ascii'))
    except Refused:
        raise
    except Exception:
        raise Refused('the native WireGuard key operation failed') from None
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        if not process.stdin.closed:
            process.stdin.close()
        data.clear()


def worker():
    import ctypes
    import resource
    import shutil
    import signal
    if len(sys.argv) != 3 or sys.argv[1] not in ('genkey', 'pubkey'):
        return 1
    parent = int(sys.argv[2])
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    # Both guards survive exec into the fixed, non-setuid native executable.
    if parent <= 1 or ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        return 1
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL, 5)
    executable = shutil.which('wg', path=os.defpath)
    if not executable:
        return 1
    os.execv(executable, [executable, sys.argv[1]])


if __name__ == '__main__':
    try:
        sys.exit(worker())
    except Exception:
        sys.exit(1)
