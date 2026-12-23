#!/usr/bin/env python3
"""Wi-Fi selections belong to one continuously observed native bus session.

The provider owns the observer. No configuration is written by discovery, and
signal payloads containing native settings are never retained. Native dispatch
keeps the same compare-before-write boundary as the other domain adapters.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import stat
import struct
import threading
import time
import uuid
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
from spark_lang import tr  # noqa: E402


class SessionEnded(Exception):
    pass


class Lifetime:
    """Invalidate references on object reuse, monitoring loss and owner changes."""
    def __init__(self, native, locator):
        if not re.fullmatch(r"[0-9a-f]{32}", locator):
            raise ValueError("invalid Wi-Fi session locator")
        self.native, self.locator = native, locator
        self.label = getattr(native, "session_label", "Wi-Fi")
        self.prefix = getattr(native, "reference_prefix", "wifi")
        self.epoch = uuid.uuid4().hex
        self.generations = {}
        self.updates = {}
        self.revision = 0
        self.lock = threading.RLock()
        self.alive = True
        self.matches = []
        try:
            # Install lifecycle subscriptions before the caller's first snapshot.
            self.listen(self.owner_changed, "NameOwnerChanged", "org.freedesktop.DBus",
                        "org.freedesktop.DBus", arg0=native.service)
            self.listen(self.disconnected, "Disconnected", "org.freedesktop.DBus.Local", None)
            if native.manager == "wpa_cli":
                self.listen(self.changed, "NetworkAdded", "fi.w1.wpa_supplicant1.Interface", native.owner)
                self.listen(self.changed, "NetworkRemoved", "fi.w1.wpa_supplicant1.Interface", native.owner)
                self.listen(self.device_changed, "InterfaceRemoved", "fi.w1.wpa_supplicant1", native.owner)
                self.listen(self.changed, "BSSAdded", "fi.w1.wpa_supplicant1.Interface", native.owner)
                self.listen(self.changed, "BSSRemoved", "fi.w1.wpa_supplicant1.Interface", native.owner)
            elif native.manager == "iwctl":
                self.listen(self.interfaces_added, "InterfacesAdded", "org.freedesktop.DBus.ObjectManager", native.owner)
                self.listen(self.interfaces_removed, "InterfacesRemoved", "org.freedesktop.DBus.ObjectManager", native.owner)
                self.listen(self.known_updated, "PropertiesChanged", "org.freedesktop.DBus.Properties", native.owner,
                            arg0="net.connman.iwd.KnownNetwork", path_keyword="path")
            else:
                self.listen(self.changed, "NewConnection", "org.freedesktop.NetworkManager.Settings", native.owner)
                self.listen(self.connection_removed, "Removed", "org.freedesktop.NetworkManager.Settings.Connection",
                            native.owner, path_keyword="path")
                self.listen(self.device_changed, "DeviceRemoved", "org.freedesktop.NetworkManager", native.owner)
                if self.prefix == "wifi":  # a scan is no change to the VPN session that reuses this observer
                    self.listen(self.changed, "AccessPointAdded", "org.freedesktop.NetworkManager.Device.Wireless", native.owner)
                    self.listen(self.changed, "AccessPointRemoved", "org.freedesktop.NetworkManager.Device.Wireless", native.owner)
        except Exception:
            self.close()
            raise

    def listen(self, callback, member, interface, owner, **kwargs):
        self.matches.append(self.native.bus.add_signal_receiver(callback, signal_name=member,
                            dbus_interface=interface, bus_name=owner, **kwargs))

    def owner_changed(self, name, old, new):
        if str(name) == self.native.service and str(new) != self.native.owner:
            self.disconnected()

    def disconnected(self, *_):
        with self.lock:
            self.alive = False

    def changed(self, path, *_):
        # In particular, ignore NetworkAdded's properties: they may hold a key.
        with self.lock:
            path = str(path)
            if path not in self.generations and len(self.generations) >= 10000:
                # A bounded registry may expire every selection, never reuse one.
                self.epoch = uuid.uuid4().hex
                self.generations.clear()
                self.updates.clear()
            self.generations[path] = self.generations.get(path, 0) + 1
            self.revision += 1

    def device_changed(self, path, *_):
        if str(path) == getattr(self.native, "device_path", None):
            with self.lock:
                self.epoch = uuid.uuid4().hex
                self.generations.clear()
                self.updates.clear()
                self.revision += 1

    def connection_removed(self, *, path):
        self.changed(path)

    def interfaces_added(self, path, interfaces):
        if "net.connman.iwd.KnownNetwork" in interfaces or "net.connman.iwd.Network" in interfaces:
            self.changed(path)
        if "net.connman.iwd.Device" in interfaces:
            self.device_changed(path)

    def interfaces_removed(self, path, interfaces):
        if "net.connman.iwd.KnownNetwork" in interfaces or "net.connman.iwd.Network" in interfaces:
            self.changed(path)
        if "net.connman.iwd.Device" in interfaces:
            self.device_changed(path)

    def known_updated(self, interface, *_, path):
        # iwd reports a profile file another client replaced faster than its
        # own file watch as one update of the same object, not a remove and add.
        with self.lock:
            path = str(path)
            if path in self.generations or len(self.updates) < 10000:
                self.updates[path] = self.updates.get(path, 0) + 1
                self.revision += 1

    def updated(self, path):
        with self.lock:
            self.check()
            return self.updates.get(str(path), 0)

    def check(self):
        with self.lock:
            if not self.alive:
                raise SessionEnded(tr("%s monitoring ended; refresh the networks") % self.label)

    def reference(self, native_id, path):
        with self.lock:
            self.check()
            data = [self.epoch, self.generations.get(str(path), 0), native_id]
            digest = hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()
            return self.prefix + ":" + self.locator + ":" + digest

    def version(self, path=None):
        with self.lock:
            self.check()
            return self.epoch, self.revision if path is None else self.generations.get(str(path), 0)

    def close(self):
        self.disconnected()
        for match in self.matches:
            match.remove()
        self.matches.clear()


def endpoint(locator, domain="wifi"):
    if domain not in ("wifi", "vpn", "firewall"):
        raise SessionEnded("invalid native session domain")
    if not re.fullmatch(r"[0-9a-f]{32}", locator):
        raise SessionEnded("invalid Wi-Fi session reference")
    # The login's private runtime folder, where no other account can make this
    # folder first. /var/tmp only without one, or where its path would make the
    # socket's too long: Linux's limit is 108 bytes, macOS's 104.
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if runtime.startswith("/") and len(runtime.encode()) <= 40 and os.path.isdir(runtime):
        folder = Path(runtime) / ("spark-shell-" + domain)
    else:
        folder = Path("/var/tmp") / ("spark-shell-" + domain + "-" + str(os.getuid()))
    try:
        folder.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise SessionEnded("the private Wi-Fi runtime directory is unavailable")
    return folder / (locator + ".sock")


def receive(conn, limit):
    data = bytearray()
    while len(data) <= limit and not data.endswith(b"\n"):
        part = conn.recv(min(4096, limit + 1 - len(data)))
        if not part:
            raise SessionEnded("the Wi-Fi request ended")
        data.extend(part)
    if len(data) > limit:
        raise SessionEnded("the Wi-Fi request is too large")
    return json.loads(data)


def request(locator, value, domain="wifi"):
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(45)
            conn.connect(str(endpoint(locator, domain)))
            conn.sendall(json.dumps(value).encode() + b"\n")
            return receive(conn, 2 * 1024 * 1024)
    except (OSError, ValueError, SessionEnded):
        # a whole sentence each, as a catalog holds them
        return {"status": "unconfirmed", "receipt": {
            "vpn": tr("the VPN session ended; refresh its native state before retrying"),
            "firewall": tr("the firewall session ended; refresh its native state before retrying")}.get(
                domain, tr("the Wi-Fi session ended; refresh its native state before retrying"))}


class Executor:
    """One serialized native adapter; the event loop keeps observing during calls."""
    def __init__(self, native, lifetime):
        self.native, self.lifetime = native, lifetime
        native.observer = lifetime
        native.undoing = self.undoing
        self.cancelled = lambda: False
        self.deadline = float("inf")
        self.epoch = lifetime.epoch
        self.selection_required = True

    def check(self):
        self.lifetime.check()
        if self.epoch != self.lifetime.epoch:
            raise SessionEnded("the Wi-Fi interface changed; refresh the networks")
        if self.cancelled():
            raise SessionEnded("the Wi-Fi request was cancelled; refresh its observed state")
        if time.monotonic() >= self.deadline:
            raise SessionEnded("the Wi-Fi request timed out; refresh its observed state")

    def undoing(self, failed=False):
        """A request that was cancelled or ran out of time still puts back what it changed.

        Its handler calls this first: the calls that take a half-made change
        back are let through, for a few seconds and no more. One that FAILED
        late keeps the time it has left where that is more.
        """
        self.cancelled, self.deadline = (lambda: False), max(self.deadline if failed else 0, time.monotonic() + 8)

    def dispatch(self, value, cancelled):
        from wifi_profiles import Refused
        fields = {"manager", "device", "action", "target"}
        if isinstance(value, dict) and value.get("action") in ("join", "hidden"):
            fields.add("password")
            if value["action"] == "hidden":
                fields.add("network")
        if (not isinstance(value, dict) or set(value) != fields
            or value["manager"] != self.native.manager or value["device"] != self.native.device
            or value["action"] not in ("list", "around", "interface", "show", "connect", "disconnect", "forget", "join", "hidden", "restore", "show-recovery")):
            raise Refused("invalid Wi-Fi operation")
        action, target = value["action"], value["target"]
        recovery = action in ("restore", "show-recovery")
        if recovery and (not isinstance(target, str) or not re.fullmatch(r"wifi-join:[0-9a-f]{32}", target)):
            raise Refused("choose an exact Wi-Fi recovery receipt")
        if action not in ("list", "around", "interface") and not recovery and (not isinstance(target, str) or not re.fullmatch(
                r"wifi(?:-ap|-device)?:" + self.lifetime.locator + r":[0-9a-f]{64}", target)):
            raise Refused("select a profile from this live Wi-Fi session")
        if action in ("list", "around", "interface") and target is not None:
            raise Refused("profile discovery takes no target")
        self.cancelled, self.deadline, self.epoch = cancelled, time.monotonic() + 35, self.lifetime.epoch
        self.selection_required = action not in ("join", "hidden") and not recovery
        try:
            self.check()
            if action in ("join", "hidden"):
                import wifi_join
                password = value.pop("password")
                if not isinstance(password, str) or len(password.encode("utf-8")) > 1024:
                    raise Refused("the Wi-Fi credential is invalid")
                result = wifi_join.connect(self.native, wifi_join.receipts(), target, password,
                                           value["network"] if action == "hidden" else None)
                result["undo"] = "wifi-join:" + result["undo"]
            elif recovery:
                import wifi_join
                token = target.removeprefix("wifi-join:")
                record = wifi_join.load(wifi_join.receipts(), token)
                if action == "show-recovery":
                    wifi_join.bind(self.native, record["device"])
                    result = {"id": target, "phase": record["phase"], "device": record["device"]["interface"]}
                else:
                    result = wifi_join.recover(self.native, wifi_join.receipts(), token, record)
            else:
                result = (self.native.snapshot() if action == "list" else self.native.around(page=True) if action == "around" else
                          self.native.interface() if action == "interface" else
                          self.native.selected(target) if action == "show" else self.native.act(action, target))
            self.check()
            return result
        finally:
            value.pop("password", None)
            self.cancelled, self.deadline = lambda: False, float("inf")
            self.selection_required = True

    def call(self, path, interface, method, *args):
        from wifi_profiles import Denied, Refused
        self.check()
        if self.selection_required and method in ("Delete", "Forget", "RemoveNetwork", "ActivateConnection", "DeactivateConnection",
                      "Connect", "Disconnect", "SelectNetwork", "Set"):
            self.native.check_selection()
        done = threading.Event()
        result, errors = [], []
        def reply(*values):
            result.extend(values)
            done.set()
        def error(value):
            errors.append(value)
            done.set()
        try:
            obj = self.native.bus.get_object(self.native.owner, path, introspect=False)
            obj.get_dbus_method(method, interface)(*args, timeout=min(15, self.deadline - time.monotonic()),
                                                   reply_handler=reply, error_handler=error)
        except Exception as exc:
            raise Refused("the native Wi-Fi request could not be dispatched", "unconfirmed") from exc
        while not done.wait(.05):
            self.check()
        self.check()
        if errors:
            name = getattr(errors[0], "get_dbus_name", lambda: "")()
            if name.endswith(("NotAuthorized", "PermissionDenied", "AccessDenied")):
                raise Denied("the native Wi-Fi service denied permission")
            raise Refused("the native Wi-Fi service did not confirm the request", "unconfirmed", name)
        return result[0] if len(result) == 1 else result


def observe(loop, lifetime):
    try:
        loop.run()
    finally:
        lifetime.disconnected()


def serve(manager, device, folder, parent):
    from wifi_profiles import Profiles
    bus = manager != "wpa_cli"   # wpa_supplicant's events arrive on its control socket, not a bus loop
    if bus:
        from dbus.mainloop.glib import DBusGMainLoop, threads_init
        threads_init()
        DBusGMainLoop(set_as_default=True)
    native = Profiles(manager, device)
    try:
        locator = uuid.uuid4().hex
        observer = Lifetime(native, locator)
        executor = Executor(native, observer)
        native.call = executor.call
        serve_native(executor, folder, parent, "wifi", observe_events=bus)
    finally:
        native.close()


def serve_native(executor, folder, parent, domain, observe_events=True):
    """A provider-owned transport; D-Bus domains also run their event loop."""
    from wifi_profiles import Refused as WifiRefused
    from network import Refused as NetworkRefused
    observer = executor.lifetime
    locator = observer.locator
    loop = events = None
    if observe_events:
        from gi.repository import GLib
        loop = GLib.MainLoop()
        events = threading.Thread(target=observe, args=(loop, observer), daemon=True)
        events.start()
    path = endpoint(locator, domain)
    stopped = threading.Event()
    def stop(*_):
        stopped.set()
        # A Wi-Fi request under way sees itself cancelled and puts back what it changed,
        # which it cannot once its observer has ended. The others end at their next call.
        if not hasattr(executor, "undoing"):
            observer.disconnected()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    signal.signal(signal.SIGINT, stop)
    # A launcher can inherit blocked signals. This process owns these handlers
    # and must receive its provider's shutdown even under that inherited mask.
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM, signal.SIGHUP, signal.SIGINT})
    def parent_alive():
        # This worker is an immediate child of the provider, never a daemon.
        return os.getppid() == parent and Path(folder).is_dir() and not stopped.is_set()
    try:
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(path))
            path.chmod(0o600)
            server.listen(8)
            server.settimeout(.25)
            ready = Path(folder) / (domain + ".session")
            pending = ready.with_suffix(".new")
            pending.write_text(locator + "\n", encoding="ascii")
            pending.chmod(0o600)
            pending.replace(ready)
            while parent_alive() and observer.alive:
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(2)
                    if hasattr(socket, "SO_PEERCRED"):
                        _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                        if uid != os.getuid():
                            continue
                    def cancelled():
                        if not parent_alive():
                            return True
                        # A closed client stops all subsequent native writes.
                        return bool(select.select([conn], [], [], 0)[0])
                    value = None
                    try:
                        value = receive(conn, 8192 if domain == "vpn" else 4096)
                        result = executor.dispatch(value, cancelled)
                    except (WifiRefused, NetworkRefused) as exc:
                        result = {"status": exc.status, "receipt": str(exc)}
                        if getattr(exc, "recovery", None):
                            result["recovery"] = exc.recovery
                    except SessionEnded as exc:
                        result = {"status": "unconfirmed", "receipt": str(exc)}
                    except Exception:
                        result = {"status": "unconfirmed", "receipt": tr("the native network state could not be confirmed")}
                    finally:
                        if isinstance(value, dict):
                            value.pop("password", None)
                    try:
                        conn.sendall(json.dumps(result).encode() + b"\n")
                    except OSError:
                        pass
    finally:
        observer.close()
        if loop is not None:
            loop.quit()
            events.join(timeout=2)
        path.unlink(missing_ok=True)
        if hasattr(executor, "close"):
            executor.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manager", choices=("nmcli", "wpa_cli", "iwctl"))
    parser.add_argument("device")
    parser.add_argument("folder")
    parser.add_argument("parent", type=int)
    args = parser.parse_args()
    try:
        serve(args.manager, args.device, args.folder, args.parent)
    except Exception:
        # Neither native errors nor settings may reach logs or the model.
        raise SystemExit(1) from None
