#!/usr/bin/env python3
"""Bounded stdio framing and a transient clock for the shell MCP dispatcher.

This replaces its input reader, not the provider or its domain operations.
Cancellation and native Bluetooth answers must reach a running operation
while the dispatcher waits for that operation's result.
The clock mode emits only ticks; all operation policy stays in the dispatcher.
"""
import json
import math
import os
import sys
import time


def compact(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def valid_id(value):
    return type(value) is str or type(value) in (int, float) and abs(value) <= 9007199254740991 and value == int(value)


def read(path):
    with open(path, "rb") as stream:
        return stream.read()


def write(path, data=b""):
    with open(path, "wb") as stream:
        stream.write(data)


def ended(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    try:
        return read(f"/proc/{pid}/stat").rsplit(b") ", 1)[1][:1] in (b"Z", b"X")
    except (OSError, IndexError):
        return False


def clear_stale(lock):
    """Use the store's clearing lease; never unlink a newer owner's lock."""
    try:
        old = os.stat(lock)
        owner = read(lock).splitlines()
        stale = bool(owner and owner[0].isdigit() and ended(int(owner[0])))
        stale = stale or (not owner and time.time() - old.st_mtime > 1)
        if not stale:
            return
        clearing = lock + ".clear"
        try:
            previous = os.stat(clearing)
            clearer = read(clearing).splitlines()
            abandoned = (clearer and clearer[0].isdigit() and ended(int(clearer[0]))) or (not clearer and time.time() - previous.st_mtime > 60)
            if abandoned and previous == os.stat(clearing):
                os.unlink(clearing)
        except OSError:
            pass
        fd = os.open(lock + ".clear", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        return
    try:
        os.write(fd, f"{os.getpid()}\n\n".encode())
        time.sleep(0.1)
        current = os.stat(lock)
        if (old.st_ino, old.st_mtime_ns, old.st_size) == (current.st_ino, current.st_mtime_ns, current.st_size):
            os.unlink(lock)
    except OSError:
        pass
    finally:
        os.close(fd)
        os.unlink(lock + ".clear")


def write_fifo(folder, line):
    lock = folder + "/in.lock"
    deadline = time.monotonic() + 5
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            clear_stale(lock)
            if time.monotonic() >= deadline:
                raise TimeoutError("input writer did not release its lock")
            time.sleep(0.01)
    try:
        os.write(fd, f"{os.getpid()}\n\n".encode())
        # fd 5 is the dispatcher's existing FIFO, shared with its watchers.
        data = memoryview(line + b"\n")
        while data:
            data = data[os.write(5, data):]
    finally:
        os.close(fd)
        os.unlink(lock)


class Outbox:
    """A bounded writer in this reader process; credential bytes stay in memory."""
    def __init__(self, folder):
        import queue
        import threading
        self.folder = folder
        self.queue = queue.Queue()
        self.lock = threading.Lock()
        self.bytes = 0
        self.writer = threading.Thread(target=self.run, daemon=True)
        self.writer.start()

    def put(self, line):
        # Match the native host's 2 MiB outbox; also bound tiny-message count.
        charge = max(4096, len(line) + 1)
        with self.lock:
            if self.bytes + charge > 2 * 1024 * 1024:
                raise OSError("input queue is full")
            self.bytes += charge
        self.queue.put((line, charge))

    def run(self):
        try:
            while True:
                item = self.queue.get()
                if item is None:
                    self.queue.task_done()
                    return
                line, charge = item
                write_fifo(self.folder, line)
                with self.lock:
                    self.bytes -= charge
                self.queue.task_done()
        except (OSError, TimeoutError):
            stop_provider()
            os._exit(1)

    def finish(self):
        self.queue.put(None)
        self.writer.join()


def finite_number(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("number outside the finite range")
    return value


def dispatch(folder, raw, seen, outbox):
    try:
        message = json.loads(raw.decode("utf-8"), parse_float=finite_number, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        raw = compact(message)   # reject unpaired surrogates before registering an ID
    except (ValueError, RecursionError):
        outbox.put(b"in !")   # invalid bytes must not become valid after a shell drops NULs
        return
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        outbox.put(b"in " + raw)
        return
    method = message.get("method")
    if method is None and "id" in message:
        try:
            if compact(message["id"]) == read(folder + "/call.ask-id"):
                write(folder + "/call.answer.new", raw)
                os.replace(folder + "/call.answer.new", folder + "/call.answer")
                return
        except OSError:
            pass
    if isinstance(method, str) and "id" in message and valid_id(message["id"]):
        identity = compact(message["id"])
        if identity in seen:
            outbox.put(b"duplicate " + compact(message["id"]))
            return
        seen[identity] = str(len(seen) + 1)
    if method in ("tools/call", "resources/read") and valid_id(message.get("id")):
        token = seen[compact(message["id"])]
        write(folder + "/pending." + token, compact(message["id"]))
        outbox.put(b"call " + token.encode() + b" " + raw)
        return
    elif method == "notifications/cancelled" and "id" not in message:
        params = message.get("params")
        ident = params.get("requestId") if isinstance(params, dict) else None
        if valid_id(ident):
            token = seen.get(compact(ident))
            if token is None:
                return
            try:
                if read(folder + "/pending." + token) == compact(ident):
                    write(folder + "/cancel." + token)
                    try:
                        if json.loads(read(folder + "/bt.call-id")) == ident:
                            write(folder + "/bt.cancel")
                    except (OSError, ValueError):
                        pass
                    outbox.put(b"cancel " + token.encode())
                    return
            except OSError:
                pass
    elif method is None and isinstance(message.get("id"), str) and message["id"].startswith("bt-pair-"):
        import socket
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
                peer.settimeout(1)
                peer.connect(folder + "/bt.sock")
                peer.sendall(raw + b"\n")
            return
        except OSError:
            pass
    outbox.put(b"in " + raw)


def main():
    folder, limit = sys.argv[1], int(sys.argv[2])
    lifetime = watch_lifetime()
    seen = {}
    outbox = Outbox(folder)
    while True:
        raw = sys.stdin.buffer.readline(limit + 1)
        if not raw:
            break
        if len(raw) > limit:
            while raw and not raw.endswith(b"\n"):
                raw = sys.stdin.buffer.readline(limit + 1)
            outbox.put(b"oversize")
            continue
        dispatch(folder, raw.rstrip(b"\n"), seen, outbox)
    if os.path.exists(folder + "/bt.sock"):
        write(folder + "/bt.cancel")
    outbox.put(b"eof")
    outbox.finish()
    if lifetime:
        # Batch callers close request stdin before the approved operation
        # finishes. Keep its private supervisor-loss backstop until the
        # provider exits and reaps this existing reader.
        while os.getppid() == provider:
            time.sleep(.1)


def watch_lifetime():
    value = os.environ.get('SPARK_SHELL_LIFETIME_FD')
    if value is None:
        return False
    import fcntl
    import select
    import stat
    import threading
    fd = int(value)
    if (fd < 10 or not stat.S_ISFIFO(os.fstat(fd).st_mode)
            or fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY):
        raise ValueError('invalid native host lifetime channel')
    if select.select([fd], [], [], 0)[0]:
        raise OSError('native host supervisor ended before input')
    def watch():
        try:
            while os.getppid() == provider:
                if select.select([fd], [], [], .05)[0]:
                    stop_provider()
                    return
        except (OSError, ValueError):
            stop_provider()
    threading.Thread(target=watch, daemon=True).start()
    return True


def stop_provider():
    import signal
    # Watchers also hold the FIFO open. End the provider so its EXIT trap
    # reaps them when this reader cannot deliver input or EOF.
    if provider > 1 and os.getppid() == provider:
        try:
            os.kill(provider, signal.SIGTERM)
        except ProcessLookupError:
            pass


def ticks():
    """A call's private clock: one transient process, independent of worker duration."""
    try:
        while True:
            time.sleep(.1)
            os.write(1, b"\n")
    except BrokenPipeError:
        pass   # the parent closed its read end; no buffered output or descendants remain


if __name__ == "__main__":
    if sys.argv[1:] == ["--ticks"]:
        ticks()
        sys.exit(0)
    provider = os.getppid()
    try:
        main()
    except (OSError, ValueError, TimeoutError):
        stop_provider()
        sys.exit(1)
