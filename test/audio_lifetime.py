#!/usr/bin/env python3
"""Called by the audio proof inside its private native server environment."""
import gc
from pathlib import Path
import sys
import time
import weakref

if sys.platform != 'linux' or sys.flags.optimize:
    raise RuntimeError('native audio assertions require Linux and must remain enabled')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import sound_pipewire as adapter

for mode in ('normal', 'cancel', 'deadline'):
    for repeat in range(3):
        connection = adapter.Connection()
        observed = connection.observe()
        assert observed['nodes']
        glib = connection.glib
        if mode == 'cancel':
            connection.cancelled = lambda: True
        elif mode == 'deadline':
            connection.deadline = time.monotonic() - 1
        try:
            connection.sync()
        except adapter.Failed:
            assert mode != 'normal'
        else:
            assert mode == 'normal'
        connection.close()
        assert not connection.pending and not adapter._closing
        del connection
        gc.collect()
        for _ in range(5):
            glib.g_main_context_iteration(None, False)
        with adapter.Connection() as fresh:
            assert fresh.observe()['cookie'] == observed['cookie']


class CancelledConstruction(adapter.Connection):
    def async_call(self, finish, start):
        def started(callback, cancel):
            start(callback, cancel)
            self.cancelled = lambda: True
        return super().async_call(finish, started)


for repeat in range(3):
    try:
        CancelledConstruction()
    except adapter.Failed:
        pass
    else:
        raise AssertionError('constructor ignored cancellation')
    gc.collect()
    for _ in range(5):
        glib.g_main_context_iteration(None, False)
    with adapter.Connection() as fresh:
        assert fresh.observe()['nodes']

# A second interruption can arrive during cancellation cleanup. The native
# task must retain its C callback until completion, even after Python GC.
connection = adapter.Connection()
connection.cancelled = lambda: True
try:
    connection.sync()
except adapter.Failed:
    pass
callback = weakref.ref(connection.pending[-1]['callback'])
glib = connection.glib
native_iteration = glib.g_main_context_iteration
def interrupt(*args):
    raise KeyboardInterrupt()
glib.g_main_context_iteration = interrupt
try:
    try:
        connection.close()
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError('cleanup interruption was not exercised')
finally:
    glib.g_main_context_iteration = native_iteration
del connection
gc.collect()
assert callback() is not None and len(adapter._closing) == 1
for _ in range(5):
    native_iteration(None, False)
with adapter.Connection() as fresh:
    assert fresh.observe()['nodes']
assert not adapter._closing
print('PASS: native audio callbacks survive cancellation, deadlines, constructor failure and interrupted cleanup')
