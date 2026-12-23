#!/usr/bin/env python3
"""Read-only firewall observation, owned by one visible provider subscription.

The fixed root helper is authorized once. Its snapshots confer no mutation
authority. Expiry and failure remain visible until the person opens a new
observation; cache reads never start or authenticate another helper.
"""
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))

from spark_lang import tr
from firewall_client import observe
from firewall_nft import Refused
from wifi_session import request, serve_native


class Observation:
    def __init__(self):
        self.locator = uuid.uuid4().hex
        self.stopped = threading.Event()

    @property
    def alive(self):
        return not self.stopped.is_set()

    def disconnected(self, *_):
        self.stopped.set()

    def close(self):
        self.disconnected()


class Executor:
    def __init__(self, parent=None, folder=None):
        self.parent = os.getppid() if parent is None else parent
        self.folder = Path(folder) if folder is not None else None
        self.lifetime = Observation()
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.state, self.error, self.sampled = None, None, 0
        self.worker = threading.Thread(target=self.observe, daemon=True)
        self.worker.start()

    def check(self):
        if (not self.lifetime.alive or os.getppid() != self.parent
                or self.folder is not None and not self.folder.is_dir()):
            self.lifetime.close()
            raise Refused('firewall observation closed', 'cancelled')

    def publish(self, state):
        with self.lock:
            self.state, self.sampled = state, time.monotonic()
            self.ready.set()

    def observe(self):
        failure = {'status': 'unconfirmed', 'receipt': tr('firewall observation ended; close and reopen firewall to refresh')}
        try:
            observe(self.publish, self.check)
        except Refused as error:
            failure = {'status': error.status, 'receipt': str(error)}
        except (OSError, ValueError):
            pass
        finally:
            with self.lock:
                self.state = None
                self.error = failure
                self.ready.set()

    def dispatch(self, value, cancelled):
        if value != {'action': 'read'}:
            return {'status': 'failed', 'receipt': tr('firewall observation accepts only a status read')}
        if cancelled() or not self.lifetime.alive:
            return {'status': 'cancelled', 'receipt': tr('firewall status read cancelled')}
        with self.lock:
            if not self.ready.is_set():
                # Status reads never hold the provider while a person answers
                # native authentication. Unsubscribe can close it immediately.
                return {'status': 'pending', 'receipt': tr('complete native authorization to read firewall status')}
            if self.error is not None:
                return self.error
            if self.state is None or time.monotonic() - self.sampled > 10:
                return {'status': 'unconfirmed', 'receipt': tr('native firewall readback is delayed; current state is unconfirmed')}
            return self.state

    def close(self):
        self.lifetime.close()
        self.worker.join(timeout=3)


def main(argv):
    if len(argv) == 3 and argv[0] == 'serve' and int(argv[2]) == os.getppid():
        # Masks are inherited per thread: clear these before starting the
        # worker so its native authentication children can also terminate.
        # Ignored dispositions survive exec too. Until serve_native installs
        # graceful handlers, default shutdown must still end this process.
        for owned in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(owned, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM, signal.SIGHUP, signal.SIGINT})
        executor = Executor(int(argv[2]), argv[1])
        serve_native(executor, argv[1], int(argv[2]), 'firewall', observe_events=False)
        return 0
    if argv == ['read']:
        value = request(os.environ.get('SPARK_SHELL_FIREWALL_SESSION', ''), {'action': 'read'}, 'firewall')
        print(json.dumps(value))
        return 1 if value.get('status') in ('pending', 'failed', 'cancelled', 'unconfirmed') else 0
    raise ValueError('firewall observation needs its requesting provider')


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError):
        raise SystemExit(1) from None
