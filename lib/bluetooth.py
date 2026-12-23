#!/usr/bin/env python3
"""One BlueZ pairing agent for one chosen device. No default agent or daemon.

The dialog's questions cross a private socket. Submitted codes stay in memory.
The request file holds only the question and is removed after it is sent.
"""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
from spark_lang import tr  # noqa: E402


class Rejected(Exception):
    pass


class DeviceFailure(Exception):
    def __init__(self, message, status="failed"):
        super().__init__(message)
        self.status = status


class Devices:
    """BlueZ objects stay bound to their adapter and the current service owner."""
    def __init__(self):
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        DBusGMainLoop(set_as_default=True)
        self.dbus = dbus
        self.bus = dbus.SystemBus()
        self.bus_id = str(dbus.Interface(self.bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
                                        "org.freedesktop.DBus").GetId(timeout=5))
        if not re.fullmatch(r"[0-9a-f]{32}", self.bus_id):
            raise DeviceFailure("the native Bluetooth bus identity is unavailable")
        self.owner = str(self.bus.get_name_owner("org.bluez"))

    def call(self, path, interface, method, *args):
        try:
            obj = self.bus.get_object(self.owner, path, introspect=False)
            return obj.get_dbus_method(method, interface)(*args, timeout=15)
        except Exception as exc:
            name = getattr(exc, "get_dbus_name", lambda: "")()
            if name.endswith(("NotAuthorized", "PermissionDenied", "AccessDenied")):
                raise DeviceFailure("the native Bluetooth service denied permission") from exc
            raise DeviceFailure("the native Bluetooth operation could not be confirmed", "unconfirmed") from exc

    def snapshot(self):
        if str(self.bus.get_name_owner("org.bluez")) != self.owner:
            raise DeviceFailure("bluetooth restarted; refresh the devices")
        objects = self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        adapters, devices = [], []
        def ref(kind, values):
            return kind + ":" + hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()
        for path, interfaces in objects.items():
            value = interfaces.get("org.bluez.Adapter1")
            if value is not None:
                address = str(value["Address"])
                adapters.append({"id": ref("bt-adapter", [self.bus_id, self.owner, str(path), address]),
                    "path": str(path), "address": address, "name": str(value.get("Alias", address)),
                    "powered": bool(value.get("Powered", False))})
        by_path = {a["path"]: a for a in adapters}
        for path, interfaces in objects.items():
            value = interfaces.get("org.bluez.Device1")
            if value is None:
                continue
            adapter = by_path.get(str(value.get("Adapter")))
            if adapter is None:
                raise DeviceFailure("bluetooth discovery changed; refresh the devices", "unconfirmed")
            address = str(value["Address"])
            devices.append({"id": ref("bt", [self.bus_id, self.owner, adapter["id"], str(path), address, str(value.get("AddressType", ""))]),
                "path": str(path), "adapter": adapter["id"], "adapter_path": adapter["path"],
                "adapter_address": adapter["address"], "address_type": str(value.get("AddressType", "")),
                "address": address, "name": str(value.get("Alias", value.get("Name", address))),
                "paired": bool(value.get("Paired", False)), "trusted": bool(value.get("Trusted", False)),
                "connected": bool(value.get("Connected", False)),
                "battery": int(interfaces["org.bluez.Battery1"]["Percentage"]) if "org.bluez.Battery1" in interfaces else None})
        return {"adapters": adapters, "devices": devices}

    def selected(self, target, adapter=False):
        choices = self.snapshot()["adapters" if adapter else "devices"]
        matches = [d for d in choices if d["id"] == target]
        if len(matches) != 1:
            raise DeviceFailure("the selected Bluetooth target changed or disappeared; refresh the devices")
        return matches[0]

    def scan(self):
        started = []
        try:
            for adapter in self.snapshot()["adapters"]:
                if adapter["powered"]:
                    self.selected(adapter["id"], True)
                    self.call(adapter["path"], "org.bluez.Adapter1", "StartDiscovery")
                    started.append(adapter["path"])
            if not started:
                raise DeviceFailure("turn on a Bluetooth adapter before discovery")
            time.sleep(8)
            self.snapshot()
            return {"status": "succeeded", "receipt": tr("bluetooth discovery refreshed")}
        finally:
            for path in started:
                try:
                    self.call(path, "org.bluez.Adapter1", "StopDiscovery")
                except DeviceFailure:
                    pass  # loss of the D-Bus client also ends its discovery session

    def act(self, action, target, value=None, folder=None):
        if action not in ("connect", "disconnect", "remove", "pair", "power"):
            raise DeviceFailure("choose a supported Bluetooth operation")
        if action == "power" and value not in ("on", "off"):
            raise DeviceFailure("bluetooth power is on or off")
        item = self.selected(target, action == "power")
        item = self.selected(target, action == "power")
        if action == "pair":
            item = pair(item["address"], folder, adapter=item["adapter_path"], owner=self.owner,
                        expected=item, bus_id=self.bus_id)
            if not isinstance(item, dict):
                raise DeviceFailure("pairing finished without a confirmed device identity", "unconfirmed")
            target = item["id"]
            try:
                self.selected(target)
            except DeviceFailure as exc:
                raise DeviceFailure("pairing finished, but its device identity could not be confirmed", "unconfirmed") from exc
            try:
                self.call(item["path"], "org.freedesktop.DBus.Properties", "Set", "org.bluez.Device1", "Trusted", self.dbus.Boolean(True))
                self.call(item["path"], "org.bluez.Device1", "Connect")
            except DeviceFailure as exc:
                current = self.selected(target)
                if current["paired"]:
                    raise DeviceFailure("the device paired, but trust or connection did not complete", "partial") from exc
                raise
        elif action == "remove":
            self.call(item["adapter_path"], "org.bluez.Adapter1", "RemoveDevice", self.dbus.ObjectPath(item["path"]))
        elif action == "power":
            self.call(item["path"], "org.freedesktop.DBus.Properties", "Set", "org.bluez.Adapter1", "Powered", self.dbus.Boolean(value == "on"))
        else:
            self.call(item["path"], "org.bluez.Device1", "Connect" if action == "connect" else "Disconnect")
        deadline = time.monotonic() + 3
        while True:
            try:
                current = self.snapshot()["adapters" if action == "power" else "devices"]
            except Exception as exc:
                raise DeviceFailure("bluetooth changed, but native readback was unavailable", "unconfirmed") from exc
            matches = [d for d in current if d["id"] == target]
            if action == "remove":
                done = not matches or not (matches[0]["paired"] or matches[0]["trusted"] or matches[0]["connected"])
            elif len(matches) != 1:
                raise DeviceFailure("the Bluetooth target disappeared before readback", "unconfirmed")
            elif action == "power":
                done = matches[0]["powered"] == (value == "on")
            else:
                done = matches[0]["connected"] == (action != "disconnect") and (action != "pair" or matches[0]["paired"])
            if done:
                return {"status": "succeeded", "receipt": {"connect": tr("selected Bluetooth device connected"),
                    "disconnect": tr("selected Bluetooth device disconnected"), "remove": tr("selected Bluetooth pairing removed"),
                    "pair": tr("selected Bluetooth device paired and connected"),
                    "power": tr("selected Bluetooth adapter on") if value == "on" else tr("selected Bluetooth adapter off")}[action]}
            if time.monotonic() >= deadline:
                raise DeviceFailure("the native Bluetooth state did not confirm the request", "unconfirmed")
            time.sleep(.1)


def response_value(kind, result):
    if not isinstance(result, dict) or result.get("action") != "accept":
        raise Rejected("pairing cancelled")
    content = result.get("content", {})
    if not isinstance(content, dict):
        raise Rejected("pairing response is invalid")
    value = content.get("answer")
    if kind in ("confirm", "display"):
        if value is not True:
            raise Rejected("pairing declined")
        return None
    if not isinstance(value, str):
        raise Rejected("a pairing code is required")
    if kind == "passkey":
        if not re.fullmatch(r"[0-9]{1,6}", value):
            raise Rejected("the passkey is one to six digits")
        return int(value)
    if not re.fullmatch(r"[\x20-\x7e]{1,16}", value):
        raise Rejected("the PIN is one to sixteen plain characters")
    return value


class Bridge:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else None
        self.server = None
        self.busy = False
        self.display_id = None
        if self.folder:
            with socket.socket(socket.AF_UNIX) as probe:
                probe.settimeout(1)
                try:
                    probe.connect(str(self.folder / "bt.sock"))
                except ConnectionRefusedError:
                    # A killed pairing left its socket; a live one still answers.
                    if (self.folder / "bt.sock").is_socket() and not (self.folder / "bt.sock").is_symlink():
                        (self.folder / "bt.sock").unlink()
                except FileNotFoundError:
                    pass
            self.server = socket.socket(socket.AF_UNIX)
            self.server.bind(str(self.folder / "bt.sock"))
            os.chmod(self.folder / "bt.sock", 0o600)
            self.server.listen(1)

    def publish(self, kind, message):
        request_id = "bt-pair-" + uuid.uuid4().hex
        request = {"jsonrpc": "2.0", "id": request_id, "method": "spark-shell/pairing", "params": {"kind": kind, "message": message}}
        temp = self.folder / "bt.ask.new"
        temp.write_text(json.dumps(request) + "\n", encoding="utf-8")
        os.chmod(temp, 0o600)
        temp.replace(self.folder / "bt.ask")
        return request_id

    def show(self, message):
        # Display callbacks must return immediately so BlueZ can finish pairing.
        if self.server:
            self.display_id = self.publish("display", message)
        else:
            self.display_id = "tty"
            print(message, file=sys.stderr)

    def dismiss(self):
        if self.display_id and self.server:
            self.publish("dismiss", "")
        self.display_id = None

    def receive(self):
        if not self.server or not select.select([self.server], [], [], 0)[0]:
            return None
        conn, _ = self.server.accept()
        with conn:
            conn.settimeout(2)
            data = bytearray()
            while len(data) <= 4096 and not data.endswith(b"\n"):
                part = conn.recv(4097 - len(data))
                if not part:
                    break
                data.extend(part)
            try:
                result = json.loads(data)
                return result if isinstance(result, dict) else None
            except (ValueError, UnicodeError):
                return None

    def poll_display(self):
        if self.display_id:
            reply = self.receive()
            if reply and reply.get("id") == self.display_id:
                response_value("display", reply.get("result", {}))

    def ask(self, kind, message, pump=lambda: None):
        if self.busy:
            raise Rejected("another pairing question is pending")
        self.busy = True
        try:
            return self._ask(kind, message, pump)
        finally:
            self.busy = False

    def _ask(self, kind, message, pump):
        if not self.server:
            try:
                with open("/dev/tty", "r") as answer, open("/dev/tty", "w") as tty:
                    if kind in ("confirm", "display"):
                        tty.write(message + " [yes/no]: "); tty.flush()
                        value = answer.readline().strip() == "yes"
                    else:
                        value = getpass.getpass(message + ": ", stream=tty)
                return response_value(kind, {"action": "accept", "content": {"answer": value}})
            except OSError as exc:
                raise Rejected("pairing needs an interactive client") from exc
        request_id = self.publish(kind, message)
        end = time.monotonic() + 120
        while time.monotonic() < end:
            pump()
            if not self.folder.exists() or (self.folder / "bt.cancel").exists():
                raise Rejected("pairing cancelled")
            if not select.select([self.server], [], [], 0.1)[0]:
                continue
            reply = self.receive()
            if reply and reply.get("id") == request_id:
                return response_value(kind, reply.get("result", {}))
        raise Rejected("pairing timed out")

    def close(self):
        if self.server:
            self.server.close()
            for name in ("bt.sock", "bt.ask", "bt.ask.new"):
                (self.folder / name).unlink(missing_ok=True)


def reply(folder):
    data = sys.stdin.buffer.read(4097)
    if len(data) > 4096:
        return 1
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(2)
        client.connect(str(Path(folder) / "bt.sock"))
        client.sendall(data.rstrip(b"\n") + b"\n")
    return 0


def pair(address, folder=None, adapter=None, owner=None, expected=None, bus_id=None):
    # These are the distro's native D-Bus bindings, loaded only on Linux.
    import dbus
    import dbus.service
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    if bus_id and str(dbus.Interface(bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"), "org.freedesktop.DBus").GetId(timeout=5)) != bus_id:
        raise Rejected("the Bluetooth bus restarted; choose the device again")
    if owner and str(bus.get_name_owner("org.bluez")) != owner:
        raise Rejected("bluetooth restarted; choose the device again")
    destination = owner or "org.bluez"
    objects = dbus.Interface(bus.get_object(destination, "/"), "org.freedesktop.DBus.ObjectManager").GetManagedObjects()
    paths = [path for path, interfaces in objects.items()
             if str(interfaces.get("org.bluez.Device1", {}).get("Address", "")).lower() == address.lower()
             and (adapter is None or str(interfaces.get("org.bluez.Device1", {}).get("Adapter")) == adapter)]
    if len(paths) != 1:
        raise Rejected("the chosen device is missing or belongs to more than one adapter")
    target = paths[0]
    if expected is not None:
        properties = objects[target]["org.bluez.Device1"]
        adapter_properties = objects.get(adapter, {}).get("org.bluez.Adapter1", {})
        if (str(target) != expected["path"] or str(properties.get("AddressType", "")) != expected["address_type"]
                or str(adapter_properties.get("Address", "")) != expected["adapter_address"]):
            raise Rejected("the selected Bluetooth identity changed before pairing")
    device = dbus.Interface(bus.get_object(destination, target), "org.bluez.Device1")
    manager = dbus.Interface(bus.get_object(destination, "/org/bluez"), "org.bluez.AgentManager1")
    bridge = Bridge(folder)
    loop = GLib.MainLoop()
    outcome = {"paired": False, "cancelled": False, "error": "pairing did not finish"}

    class AgentRejected(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    class Agent(dbus.service.Object):
        def check(self, path):
            if path != target or outcome["cancelled"]:
                raise AgentRejected("this agent belongs to the chosen device only")

        def ask(self, path, kind, message):
            self.check(path)
            def pump():
                context = GLib.MainContext.default()
                while context.pending():
                    context.iteration(False)
                if outcome["cancelled"]:
                    raise Rejected("pairing cancelled")
            try:
                return bridge.ask(kind, message, pump)
            except Rejected as exc:
                raise AgentRejected(str(exc)) from exc

        @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
        def Release(self):
            outcome["cancelled"] = True
            loop.quit()

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="s")
        def RequestPinCode(self, path):
            return self.ask(path, "pin", tr("enter the PIN shown by the chosen device"))

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="u")
        def RequestPasskey(self, path):
            return dbus.UInt32(self.ask(path, "passkey", tr("enter the passkey shown by the chosen device")))

        @dbus.service.method("org.bluez.Agent1", in_signature="ou", out_signature="")
        def RequestConfirmation(self, path, passkey):
            self.ask(path, "confirm", tr("does the chosen device show %s?") % ("%06d" % passkey))

        @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
        def DisplayPinCode(self, path, pin):
            self.check(path)
            bridge.show(tr("type %s on the chosen device") % pin)

        @dbus.service.method("org.bluez.Agent1", in_signature="ouq", out_signature="")
        def DisplayPasskey(self, path, passkey, entered):
            self.check(path)
            # BlueZ repeats this callback for keys already entered; show once.
            if not entered:
                bridge.show(tr("type %s on the chosen device") % ("%06d" % passkey))

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="")
        def RequestAuthorization(self, path):
            self.ask(path, "confirm", tr("allow pairing with the chosen device?"))

        @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
        def AuthorizeService(self, path, service):
            self.ask(path, "confirm", tr("allow the chosen device to use service %s?") % service)

        @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
        def Cancel(self):
            if bridge.display_id:
                bridge.dismiss()
            else:
                outcome["cancelled"] = True
                loop.quit()

    def failed(error):
        outcome["error"] = str(error).split(":", 1)[-1].strip()
        outcome["cancelled"] = True
        loop.quit()

    def done():
        outcome["paired"] = True
        loop.quit()

    def cancel(*_):
        outcome["cancelled"] = True
        device.CancelPairing(reply_handler=lambda: None, error_handler=lambda _: None)
        loop.quit()
        return False

    def disconnected():
        if folder and (not Path(folder).exists() or (Path(folder) / "bt.cancel").exists()):
            return cancel()
        try:
            bridge.poll_display()
        except (Rejected, OSError):
            return cancel()
        return True

    agent_path = "/org/forgewright/SparkPairing"
    agent = Agent(bus, agent_path)
    registered = False
    previous_handlers = {}
    try:
        manager.RegisterAgent(agent_path, "KeyboardDisplay")
        registered = True
        # No RequestDefaultAgent: other apps and incoming devices keep theirs.
        for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            previous_handlers[signum] = signal.getsignal(signum)
            signal.signal(signum, cancel)
        GLib.timeout_add_seconds(120, cancel)
        GLib.timeout_add(100, disconnected)
        device.Pair(reply_handler=done, error_handler=failed, timeout=120)
        loop.run()
        if not outcome["paired"] or outcome["cancelled"]:
            raise Rejected(outcome["error"])
        paired = dbus.Interface(bus.get_object(destination, target), "org.freedesktop.DBus.Properties").Get("org.bluez.Device1", "Paired")
        if not paired:
            raise Rejected("the native device did not report a completed pairing")
        if outcome["cancelled"]:
            raise DeviceFailure("the device paired; cancellation stopped trust and connection", "partial")
        if expected is not None:
            # LE privacy may resolve a random connection address to the bonded
            # identity. Only the successful native Pair transaction on this path
            # and unchanged adapter can establish that transition.
            native = Devices.__new__(Devices)
            native.dbus, native.bus, native.owner, native.bus_id = dbus, bus, destination, bus_id
            try:
                matches = [d for d in native.snapshot()["devices"] if d["path"] == str(target)]
            except Exception as exc:
                raise DeviceFailure("pairing finished, but native identity readback failed", "unconfirmed") from exc
            if (len(matches) != 1 or not matches[0]["paired"]
                    or matches[0]["adapter"] != expected["adapter"]):
                raise DeviceFailure("pairing finished, but the target changed before readback", "unconfirmed")
            if outcome["cancelled"]:
                raise DeviceFailure("the device paired; cancellation stopped trust and connection", "partial")
            return matches[0]
        if outcome["cancelled"]:
            raise DeviceFailure("the device paired; cancellation stopped trust and connection", "partial")
        return 0
    finally:
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)
        if registered:
            try:
                manager.UnregisterAgent(agent_path)
            except dbus.DBusException:
                pass
        bridge.close()


def main():
    if sys.argv[1:2] == ["devices"]:
        parser = argparse.ArgumentParser(description="Native Bluetooth targets and verified operations")
        parser.add_argument("action", choices=("list", "scan", "connect", "disconnect", "remove", "pair", "power"))
        parser.add_argument("target", nargs="?")
        parser.add_argument("value", nargs="?")
        parser.add_argument("--bridge")
        args = parser.parse_args(sys.argv[2:])
        def interrupted(*_):
            raise InterruptedError()
        for signum in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(signum, interrupted)
        try:
            native = Devices()
            result = native.snapshot() if args.action == "list" else native.scan() if args.action == "scan" else native.act(args.action, args.target, args.value, args.bridge)
            print(json.dumps(result))
            return 0
        except (DeviceFailure, Rejected) as exc:
            print(json.dumps({"status": getattr(exc, "status", "failed"), "receipt": tr(str(exc))}))   # BlueZ is told the English, the person reads the language
        except (KeyboardInterrupt, InterruptedError):
            print(json.dumps({"status": "cancelled" if args.action in ("list", "scan") else "unconfirmed", "receipt": tr("bluetooth operation interrupted; refresh the devices")}))
        except Exception:
            print(json.dumps({"status": "unconfirmed", "receipt": tr("bluetooth is not available: no service is running")}))
        return 1
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", nargs="?")
    parser.add_argument("--bridge")
    parser.add_argument("--reply")
    args = parser.parse_args()
    try:
        if args.reply:
            return reply(args.reply)
        if not args.address or not re.fullmatch(r"[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}", args.address):
            raise Rejected("choose a Bluetooth device first")
        return pair(args.address, args.bridge)
    except ImportError:
        print(tr("pairing needs the native Python D-Bus bindings (spark-shell on desktop)"), file=sys.stderr)
    except (Rejected, OSError) as exc:
        print(tr(str(exc)), file=sys.stderr)
    except Exception:
        print(tr("bluetooth pairing failed; check the native service and permissions"), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
