"""Linux exec lifetime proof for the fixed private WireGuard key helper."""
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time
from unittest.mock import patch


def exercise():
    library = str(Path(__file__).resolve().parents[1]/'lib')
    # Replace only exec's fixed native executable with a deliberately slow
    # fixture. Parent-death and alarm must survive exec, not just Python setup.
    code = ("import os,sys; sys.path.insert(0,sys.argv.pop(1)); import vpn_keys; "
        "original=os.execv; "
        "os.execv=lambda *_: original(sys.executable,[sys.executable,'-c',"
        "\"import time; print('ready',flush=True); time.sleep(30)\"]); "
        "sys.exit(vpn_keys.worker())")
    command = [sys.executable, '-B', '-I', '-c', code, library, 'genkey', str(os.getpid())]
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        assert select.select([child.stdout], [], [], 3)[0]
        assert child.stdout.readline() == b'ready\n'
        assert child.wait(timeout=7) == -signal.SIGALRM
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        child.stdout.close()
    driver_code = ("import json,os,subprocess,sys; command=json.load(sys.stdin); command[-1]=str(os.getpid()); "
        "child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL); "
        "assert child.stdout.readline()==b'ready\\n'; print(child.pid,flush=True); child.wait()")
    import json
    driver = subprocess.Popen([sys.executable, '-B', '-I', '-c', driver_code],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    child_fd = None
    try:
        driver.stdin.write(json.dumps(command).encode())
        driver.stdin.close()
        assert select.select([driver.stdout], [], [], 3)[0]
        pid = int(driver.stdout.readline())
        child_fd = os.pidfd_open(pid)
        driver.kill()
        driver.wait(timeout=3)
        end = time.monotonic() + 3
        while time.monotonic() < end:
            try:
                if (Path('/proc')/str(pid)/'stat').read_text().rsplit(')', 1)[1].split()[0] == 'Z':
                    break
            except (FileNotFoundError, ProcessLookupError):   # gone, or going as its stat is read (ESRCH, #436's run)
                break
            time.sleep(.02)
        else:
            raise AssertionError('native key generation survived its parent')
    finally:
        if child_fd is not None:
            try:
                signal.pidfd_send_signal(child_fd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.close(child_fd)
        if driver.poll() is None:
            driver.kill()
        driver.wait()
        driver.stdout.close()
        if not driver.stdin.closed:
            driver.stdin.close()
    sys.path.insert(0, library)
    import vpn_keys
    from vpn import Refused
    popen, started = subprocess.Popen, []
    def slow(*args, **kwargs):
        process = popen(command, **kwargs)
        started.append(process)
        return process
    def cancelled():
        if started:
            raise Refused('fixture cancellation', 'cancelled')
    with patch.object(vpn_keys.subprocess, 'Popen', slow):
        try:
            vpn_keys.run('genkey', check=cancelled)
        except Refused as exc:
            assert exc.status == 'cancelled'
        else:
            raise AssertionError('native key generation ignored cancellation')
    assert len(started) == 1 and started[0].poll() is not None


if __name__ == '__main__':
    exercise()
    print('native key helper: exec timeout, parent death and cancellation passed')
