#!/usr/bin/env python3
"""Pairing response policy and the private reply socket, without a radio."""
import importlib.util
import copy
import json
import os
import queue
import shutil
import signal
import subprocess
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bluetooth", REPO / "lib/bluetooth.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)
sys.path.insert(0, str(REPO / "test"))
import provider_acceptance
from display_test import Provider


class NativeDevices(unittest.TestCase):
    def setUp(self):
        self.native = agent.Devices.__new__(agent.Devices)
        self.native.owner = ":1.7"
        self.native.bus_id = "a" * 32
        self.native.bus = SimpleNamespace(get_name_owner=lambda _: self.native.owner)
        self.native.dbus = SimpleNamespace(ObjectPath=str, Boolean=bool)
        self.objects = {}
        for index in range(2):
            adapter = "/org/bluez/hci" + str(index)
            self.objects[adapter] = {"org.bluez.Adapter1": {"Address": "00:11:22:33:44:0" + str(index), "Alias": "Adapter", "Powered": True}}
            self.objects[adapter + "/dev_00_11_22_33_44_55"] = {"org.bluez.Device1": {
                "Address": "00:11:22:33:44:55", "AddressType": "public", "Adapter": adapter,
                "Alias": "Speaker", "Paired": True, "Trusted": True, "Connected": False}}
        self.calls, self.unreadable, self.noop, self.denied = [], False, False, False
        self.native.call = self.call

    def call(self, path, interface, method, *args):
        if method == "GetManagedObjects":
            if self.unreadable:
                raise agent.DeviceFailure("readback failed", "unconfirmed")
            return copy.deepcopy(self.objects)
        self.calls.append((path, interface, method, args))
        if self.denied:
            raise agent.DeviceFailure("permission denied")
        if self.noop:
            return
        if method == "RemoveDevice":
            del self.objects[str(args[0])]
        elif method == "Set":
            self.objects[path][args[0]][args[1]] = args[2]
        else:
            self.objects[path]["org.bluez.Device1"]["Connected"] = method == "Connect"

    def test_same_address_and_name_on_two_adapters_remain_distinct(self):
        first, second = self.native.snapshot()["devices"]
        self.assertNotEqual(first["id"], second["id"])
        self.native.act("connect", second["id"])
        self.assertFalse(self.objects[first["path"]]["org.bluez.Device1"]["Connected"])
        self.native.act("disconnect", second["id"])
        self.native.act("remove", second["id"])
        self.assertIn(first["path"], self.objects)
        self.assertNotIn(second["path"], self.objects)
        self.assertEqual(self.calls[-1][0], second["adapter_path"])

    def test_labels_and_unscoped_addresses_cannot_mutate_devices(self):
        for target in ("Speaker", "speaker", "00:11:22:33:44:55"):
            with self.assertRaises(agent.DeviceFailure):
                self.native.act("remove", target)
        self.assertEqual(self.calls, [])

    def test_adapter_replacement_and_service_restart_invalidate_selections(self):
        target = self.native.snapshot()["devices"][0]["id"]
        self.objects["/org/bluez/hci0"]["org.bluez.Adapter1"]["Address"] = "00:11:22:33:44:99"
        with self.assertRaises(agent.DeviceFailure):
            self.native.act("remove", target)
        target = self.native.snapshot()["devices"][0]["id"]
        self.native.owner = ":1.8"
        with self.assertRaises(agent.DeviceFailure):
            self.native.act("connect", target)
        self.assertEqual(self.calls, [])

    def test_discovery_from_a_restarted_daemon_is_refused(self):
        self.native.bus = SimpleNamespace(get_name_owner=lambda _: ":1.8")
        with self.assertRaisesRegex(agent.DeviceFailure, "Bluetooth restarted"):
            self.native.snapshot()

    def test_disappearing_target_does_not_select_its_twin(self):
        first, second = self.native.snapshot()["devices"]
        del self.objects[second["path"]]
        with self.assertRaises(agent.DeviceFailure):
            self.native.act("remove", second["id"])
        self.assertIn(first["path"], self.objects)
        self.assertEqual(self.calls, [])

    def test_power_changes_only_selected_adapter(self):
        first, second = self.native.snapshot()["adapters"]
        self.native.act("power", second["id"], "off")
        self.assertTrue(self.objects[first["path"]]["org.bluez.Adapter1"]["Powered"])
        self.assertFalse(self.objects[second["path"]]["org.bluez.Adapter1"]["Powered"])

    def test_native_success_without_readback_is_unconfirmed(self):
        self.noop = True
        target = self.native.snapshot()["devices"][1]["id"]
        with patch.object(agent.time, "monotonic", side_effect=[0, 4]), self.assertRaises(agent.DeviceFailure) as error:
            self.native.act("connect", target)
        self.assertEqual(error.exception.status, "unconfirmed")

    def test_pairing_stays_bound_to_native_adapter_and_service_owner(self):
        target = self.native.snapshot()["devices"][1]
        with patch.object(agent, "pair", return_value=target) as pair:
            result = self.native.act("pair", target["id"], folder="fixture-bridge")
        pair.assert_called_once_with(target["address"], "fixture-bridge", adapter=target["adapter_path"], owner=self.native.owner, expected=target, bus_id=self.native.bus_id)
        self.assertEqual(result["status"], "succeeded")

    def test_pairing_reports_partial_when_connection_is_denied(self):
        target = self.native.snapshot()["devices"][1]
        self.denied = True
        with patch.object(agent, "pair", return_value=target), self.assertRaises(agent.DeviceFailure) as error:
            self.native.act("pair", target["id"])
        self.assertEqual(error.exception.status, "partial")


class DeviceProvider(unittest.TestCase):
    def setUp(self):
        provider_acceptance.Providers.setUp(self)
        self.bins = self.home / "bin"
        self.bins.mkdir()
        fixture = NativeDevices()
        fixture.setUp()
        self.fixture = self.home / "bluetooth.json"
        self.fixture.write_text(json.dumps({"objects": fixture.objects, "owner": ":1.7"}))
        self.env.update(PATH=str(self.bins) + os.pathsep + self.env["PATH"],
                        BLUETOOTH_FIXTURE=str(self.fixture), BLUETOOTH_REPO=str(REPO))
        programs = {"uname": "#!/bin/sh\necho Linux\n", "dbus-send": "#!/bin/sh\necho 'boolean true'\n",
                    "bluetoothctl": "#!/bin/sh\n[ \"$1\" != show ] || echo 'Powered: yes'\n",
                    "python3": "#!" + sys.executable + "\n" + '''import json,os,sys
from pathlib import Path
if len(sys.argv)>2 and sys.argv[1].endswith('/lib/bluetooth.py') and sys.argv[2]=='devices':
 sys.path.insert(0,os.environ['BLUETOOTH_REPO']+'/test')
 from bluetooth_test import NativeDevices,agent
 p=Path(os.environ['BLUETOOTH_FIXTURE']); state=json.loads(p.read_text())
 fixture=NativeDevices(); fixture.setUp(); fixture.objects=state['objects']; native=fixture.native; native.owner=state['owner']
 try:
  result=native.snapshot() if sys.argv[3]=='list' else native.act(sys.argv[3],sys.argv[4],sys.argv[5] if sys.argv[3]=='power' else None)
  if sys.argv[3]!='list':
   p.write_text(json.dumps({'objects':fixture.objects,'owner':native.owner}))
   with p.with_suffix('.calls').open('a') as output: output.write(json.dumps(fixture.calls)+'\\n')
  print(json.dumps(result)); raise SystemExit(0)
 except agent.DeviceFailure as error:
  print(json.dumps({'status':error.status,'receipt':str(error)})); raise SystemExit(1)
os.execv(sys.executable,[sys.executable,*sys.argv[1:]])
'''}
        for name, source in programs.items():
            path = self.bins / name
            path.write_text(source)
            path.chmod(0o755)

    def test_same_address_on_two_adapters_keeps_target_through_page_and_remove(self):
        with Provider(self, section="bt") as provider:
            rows = provider.rows("spark-shell://bt/rows")["rows"]
            devices = [r for r in rows if (r.get("tool") or {}).get("name") == "bt_connect"]
            self.assertEqual(len(devices), 2, rows)
            first, second = [r["tool"]["arguments"]["name"] for r in devices]
            self.assertNotEqual(first, second)
            self.assertEqual(devices[1]["more"][0]["arguments"]["name"], second)
            page = provider.ask("resources/read", {"uri": devices[1]["page"]})
            self.assertNotIn("error", page)
            result = provider.call("bt_remove", name=second)
            self.assertFalse(result.get("isError") or result.get("error"), result)
            objects = json.loads(self.fixture.read_text())["objects"]
            self.assertIn("/org/bluez/hci0/dev_00_11_22_33_44_55", objects)
            self.assertNotIn("/org/bluez/hci1/dev_00_11_22_33_44_55", objects)

    def test_power_row_carries_the_selected_adapter(self):
        with Provider(self, section="bt") as provider:
            rows = provider.rows("spark-shell://bt/rows")["rows"]
            powers = [r["tool"] for r in rows if (r.get("tool") or {}).get("name") == "bt_power"]
            self.assertEqual(len(powers), 2, rows)
            self.assertNotEqual(powers[0]["arguments"]["adapter"], powers[1]["arguments"]["adapter"])
            result = provider.call("bt_power", **powers[1]["arguments"])
            self.assertFalse(result.get("isError") or result.get("error"), result)
            objects = json.loads(self.fixture.read_text())["objects"]
            self.assertTrue(objects["/org/bluez/hci0"]["org.bluez.Adapter1"]["Powered"])
            self.assertFalse(objects["/org/bluez/hci1"]["org.bluez.Adapter1"]["Powered"])


class Pairing(unittest.TestCase):
    def test_codes_and_confirmation_require_explicit_valid_answers(self):
        answer = lambda value: {"action": "accept", "content": {"answer": value}}
        self.assertEqual(agent.response_value("pin", answer("aB12")), "aB12")
        self.assertEqual(agent.response_value("passkey", answer("000042")), 42)
        self.assertIsNone(agent.response_value("confirm", answer(True)))
        for kind, value in [("confirm", False), ("confirm", "yes"), ("passkey", "1234567"), ("pin", "bad\ncode"), ("passkey", "1;exec")]:
            with self.subTest(kind=kind, value=value), self.assertRaises(agent.Rejected):
                agent.response_value(kind, answer(value))
        for result in [{"action": "cancel"}, {"action": "decline"}, [], {"action": "accept", "content": []}]:
            with self.assertRaises(agent.Rejected):
                agent.response_value("pin", result)

    def test_only_the_matching_reply_reaches_the_pending_question(self):
        with tempfile.TemporaryDirectory() as folder:
            bridge = agent.Bridge(folder)
            result = []
            unrelated_read = threading.Event()
            receive = bridge.receive
            def observed_receive():
                value = receive()
                if value and value.get("id") == "bt-pair-unrelated":
                    unrelated_read.set()
                return value
            bridge.receive = observed_receive
            def ask():
                result.append(bridge.ask("pin", "Enter the device PIN"))
            thread = threading.Thread(target=ask)
            thread.start()
            request = Path(folder) / "bt.ask"
            deadline = time.monotonic() + 3
            while not request.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            body = json.loads(request.read_text())
            self.assertEqual(body["method"], "spark-shell/pairing")
            self.assertEqual(os.stat(Path(folder) / "bt.sock").st_mode & 0o777, 0o600)
            for request_id, value in [("bt-pair-unrelated", "bad"), (body["id"], "aB12")]:
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.connect(str(Path(folder) / "bt.sock"))
                    peer.sendall((json.dumps({"id": request_id, "result": {"action": "accept", "content": {"answer": value}}}) + "\n").encode())
                if request_id == "bt-pair-unrelated":
                    # A backlog of one need not accept the second connection
                    # until the first reply has been consumed (macOS).
                    self.assertTrue(unrelated_read.wait(3))
                    self.assertTrue(thread.is_alive())
            thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertEqual(result, ["aB12"])
            for f in Path(folder).iterdir():
                if f.is_file():
                    self.assertNotIn("aB12", f.read_text())
            bridge.close()
            self.assertFalse(list(Path(folder).iterdir()))

    def test_cancel_stops_waiting_for_a_reply(self):
        with tempfile.TemporaryDirectory() as folder:
            bridge = agent.Bridge(folder)
            (Path(folder) / "bt.cancel").touch()
            with self.assertRaises(agent.Rejected):
                bridge.ask("confirm", "Confirm device code")
            bridge.close()


class NativeAgent(unittest.TestCase):
    def test_native_agent_is_scoped_and_unregistered_after_pairing(self):
        state = {}
        target = "/org/bluez/hci0/dev_00_11_22_33_44_55"
        dbus = ModuleType("dbus")
        service = ModuleType("dbus.service")
        mainloop = ModuleType("dbus.mainloop")
        glib = ModuleType("dbus.mainloop.glib")
        gi = ModuleType("gi")
        repository = ModuleType("gi.repository")
        class DBusError(Exception):
            pass
        class Object:
            def __init__(self, bus, path):
                state["agent"] = self
        class Interface:
            def GetManagedObjects(self):
                return {target: {"org.bluez.Device1": {"Address": "00:11:22:33:44:55"}}}
            def RegisterAgent(self, path, capability):
                state["registered"] = (path, capability)
            def UnregisterAgent(self, path):
                state["unregistered"] = path
            def RequestDefaultAgent(self, path):
                raise AssertionError("never replace another app's default agent")
            def Pair(self, reply_handler, error_handler, timeout):
                state["done"] = reply_handler
            def Get(self, interface, prop):
                return True
        test = self
        class Loop:
            def run(self):
                native = state["agent"]
                with test.assertRaises(DBusError):
                    native.RequestConfirmation("/org/bluez/another_device", 123456)
                native.RequestConfirmation(target, 123456)
                test.assertEqual(native.RequestPinCode(target), "aB12")
                test.assertEqual(native.RequestPasskey(target), 42)
                native.DisplayPasskey(target, 42, 0)
                test.assertEqual(state["display"], "Type 000042 on the chosen device")
                native.Cancel()  # BlueZ dismisses a code after entry; this is not failure.
                test.assertTrue(state["dismissed"])
                state["done"]()
            def quit(self):
                pass
        class FakeBridge:
            def __init__(self, folder):
                self.display_id = None
            def show(self, message):
                self.display_id = "display"
                state["display"] = message
            def dismiss(self):
                self.display_id = None
                state["dismissed"] = True
            def ask(self, kind, message, pump):
                state.setdefault("questions", []).append((kind, message))
                return {"pin": "aB12", "passkey": 42}.get(kind)
            def close(self):
                state["closed"] = True
        dbus.service = service
        dbus.DBusException = DBusError
        dbus.UInt32 = int
        dbus.SystemBus = lambda: SimpleNamespace(get_object=lambda *args: None)
        dbus.Interface = lambda *args: Interface()
        service.Object = Object
        service.method = lambda *args, **kwargs: (lambda fn: fn)
        glib.DBusGMainLoop = lambda **kwargs: None
        repository.GLib = SimpleNamespace(MainLoop=Loop, timeout_add_seconds=lambda *args: None, timeout_add=lambda *args: None)
        modules = {"dbus": dbus, "dbus.service": service, "dbus.mainloop": mainloop,
                   "dbus.mainloop.glib": glib, "gi": gi, "gi.repository": repository}
        with patch.dict(sys.modules, modules), patch.object(agent, "Bridge", FakeBridge), patch.object(agent.signal, "signal"):
            self.assertEqual(agent.pair("00:11:22:33:44:55"), 0)
        self.assertEqual(state["registered"][1], "KeyboardDisplay")
        self.assertEqual(state["unregistered"], state["registered"][0])
        self.assertTrue(state["closed"])
        self.assertEqual(len(state["questions"]), 3)


class PairingIdentity(unittest.TestCase):
    """Exercise the real Pair boundary with a disposable BlueZ transport."""
    call = NativeDevices.call

    def setUp(self):
        NativeDevices.setUp(self)
        self.events = []
        self.on_pair = lambda: None
        dbus = ModuleType("dbus")
        service = ModuleType("dbus.service")
        mainloop = ModuleType("dbus.mainloop")
        glib = ModuleType("dbus.mainloop.glib")
        gi = ModuleType("gi")
        repository = ModuleType("gi.repository")
        fixture = self
        class Object:
            def __init__(self, *args):
                pass
        class Interface:
            def __init__(self, path):
                self.path = path
            def GetId(self, **kwargs):
                return fixture.native.bus_id
            def GetManagedObjects(self):
                return copy.deepcopy(fixture.objects)
            def RegisterAgent(self, *args):
                fixture.events.append("register")
            def UnregisterAgent(self, *args):
                fixture.events.append("unregister")
            def Pair(self, reply_handler, error_handler, **kwargs):
                fixture.events.append("pair")
                fixture.done = reply_handler
            def CancelPairing(self, **kwargs):
                fixture.events.append("cancel")
            def Get(self, interface, prop):
                return fixture.objects[self.path][interface][prop]
            def get_dbus_method(self, method, interface):
                return lambda *args, **kwargs: fixture.call(self.path, interface, method, *args)
        class Loop:
            def run(self):
                fixture.on_pair()
                fixture.done()
            def quit(self):
                pass
        dbus.service, dbus.DBusException = service, Exception
        dbus.UInt32, dbus.ObjectPath, dbus.Boolean = int, str, bool
        dbus.SystemBus = lambda: SimpleNamespace(get_object=lambda destination, path, **kwargs: Interface(path),
                                                 get_name_owner=lambda _: fixture.native.owner)
        dbus.Interface = lambda obj, interface: obj
        service.Object = Object
        service.method = lambda *args, **kwargs: (lambda fn: fn)
        glib.DBusGMainLoop = lambda **kwargs: None
        repository.GLib = SimpleNamespace(MainLoop=Loop, timeout_add_seconds=lambda *args: None, timeout_add=lambda *args: None)
        modules = {"dbus": dbus, "dbus.service": service, "dbus.mainloop": mainloop,
                   "dbus.mainloop.glib": glib, "gi": gi, "gi.repository": repository}
        mock = patch.dict(sys.modules, modules)
        mock.start()
        self.addCleanup(mock.stop)

    def test_replacement_before_pair_never_receives_pair_or_trust(self):
        for field, value in (("AddressType", "random"), ("Adapter", "/org/bluez/hci1")):
            target = self.native.snapshot()["devices"][0]
            old = self.objects[target["path"]]["org.bluez.Device1"][field]
            self.objects[target["path"]]["org.bluez.Device1"][field] = value
            with self.assertRaises(agent.Rejected):
                agent.pair(target["address"], adapter=target["adapter_path"], owner=self.native.owner,
                           expected=target, bus_id=self.native.bus_id)
            self.objects[target["path"]]["org.bluez.Device1"][field] = old
        self.assertEqual(self.events, [])
        self.assertEqual(self.calls, [])

    def test_bus_restart_with_same_owner_rejects_pair(self):
        target = self.native.snapshot()["devices"][0]
        old_bus = self.native.bus_id
        self.native.bus_id = "b" * 32
        with self.assertRaises(agent.Rejected):
            agent.pair(target["address"], adapter=target["adapter_path"], owner=self.native.owner,
                       expected=target, bus_id=old_bus)
        self.assertEqual(self.events, [])

    def test_a_restarted_daemon_never_receives_pair(self):
        target = self.native.snapshot()["devices"][0]
        old, self.native.owner = self.native.owner, ":1.8"
        with self.assertRaisesRegex(agent.Rejected, "Bluetooth restarted"):
            agent.pair(target["address"], adapter=target["adapter_path"], owner=old,
                       expected=target, bus_id=self.native.bus_id)
        self.assertEqual(self.events, [])

    def test_privacy_address_resolves_through_successful_pair_before_connection(self):
        path = "/org/bluez/hci0/dev_00_11_22_33_44_55"
        self.objects[path]["org.bluez.Device1"].update(Paired=False, AddressType="random")
        target = self.native.snapshot()["devices"][0]
        def bonded():
            self.objects[path]["org.bluez.Device1"].update(Paired=True, AddressType="public", Address="00:11:22:33:44:66")
        self.on_pair = bonded
        result = self.native.act("pair", target["id"])
        self.assertEqual(result["status"], "succeeded")
        self.assertNotEqual(target["id"], self.native.snapshot()["devices"][0]["id"])
        self.assertEqual([c[2] for c in self.calls], ["Set", "Connect"])

    def test_adapter_replacement_after_pair_is_unconfirmed_without_trust(self):
        target = self.native.snapshot()["devices"][0]
        self.on_pair = lambda: self.objects[target["adapter_path"]]["org.bluez.Adapter1"].update(Address="00:11:22:33:44:99")
        with self.assertRaises(agent.DeviceFailure) as error:
            self.native.act("pair", target["id"])
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertEqual(self.calls, [])

    def test_cancellation_during_identity_readback_stops_before_trust(self):
        target = self.native.snapshot()["devices"][0]
        call = self.call
        def cancelled_readback(path, interface, method, *args):
            if method == "GetManagedObjects":
                os.kill(os.getpid(), signal.SIGTERM)
            return call(path, interface, method, *args)
        with patch.object(self, "call", cancelled_readback), self.assertRaises(agent.DeviceFailure) as error:
            self.native.act("pair", target["id"])
        self.assertEqual(error.exception.status, "partial")
        self.assertIn("cancel", self.events)
        self.assertEqual(self.calls, [])

    def test_cancellation_after_pair_stops_before_trust_and_during_connect(self):
        for boundary in ("selected", "connect"):
            with self.subTest(boundary=boundary):
                target = self.native.snapshot()["devices"][0]
                self.calls.clear()
                def interrupt(*_):
                    raise InterruptedError()
                previous = signal.signal(signal.SIGTERM, interrupt)
                selected, call = self.native.selected, self.native.call
                def after_pair(value, adapter=False):
                    if boundary == "selected" and "unregister" in self.events:
                        os.kill(os.getpid(), signal.SIGTERM)
                    return selected(value, adapter)
                def during_connect(path, interface, method, *args):
                    if boundary == "connect" and method == "Connect":
                        os.kill(os.getpid(), signal.SIGTERM)
                    return call(path, interface, method, *args)
                self.events.clear()
                try:
                    with patch.object(self.native, "selected", after_pair), patch.object(self.native, "call", during_connect), self.assertRaises(InterruptedError):
                        self.native.act("pair", target["id"])
                    self.assertIs(signal.getsignal(signal.SIGTERM), interrupt)
                    self.assertEqual([c[2] for c in self.calls], [] if boundary == "selected" else ["Set"])
                    self.assertNotIn("cancel", self.events)
                finally:
                    signal.signal(signal.SIGTERM, previous)


class ProviderPairing(unittest.TestCase):
    def test_mcp_question_reaches_the_native_tool_and_cancel_does_not_trust(self):
        for accept in (True, False, None):
            with self.subTest(accept=accept), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                repo = root / "repo"
                repo.mkdir()
                for name in ("spark-shell", "config.example"):
                    shutil.copy2(REPO / name, repo / name)
                shutil.copytree(REPO / "src", repo / "src")
                shutil.copytree(REPO / "gallery/theme", repo / "gallery/theme")
                (repo / "component/dialog").mkdir(parents=True)
                shutil.copy2(REPO / "component/dialog/dialog.env", repo / "component/dialog/dialog.env")
                (repo / "lib").mkdir()
                for helper in ("authorization.py", "mcp_input.py"):
                    shutil.copy2(REPO / "lib" / helper, repo / "lib" / helper)
                # A native-agent stand-in asks through the real socket bridge.
                (repo / "lib/bluetooth.py").write_text(
                    "import sys,json,os\nfrom pathlib import Path\nsys.path.insert(0, %r)\nimport bluetooth\n" % str(REPO / "lib") +
                    "if '--reply' in sys.argv: sys.exit(bluetooth.main())\n"
                    "log=Path(os.environ['HOME'])/'native.log'\n"
                    "if sys.argv[1:3] == ['devices','list']:\n"
                    " print(json.dumps({'adapters':[{'id':'bt-adapter:'+'2'*64,'name':'Adapter','address':'00:11:22:33:44:00','powered':True}], 'devices':[{'id':'bt:'+'1'*64,'adapter':'bt-adapter:'+'2'*64,'name':'Buds','address':'00:11:22:33:44:55','paired':log.exists(),'connected':log.exists()}]})); sys.exit(0)\n"
                    "b = bluetooth.Bridge(sys.argv[sys.argv.index('--bridge') + 1])\n"
                    "try: b.ask('pin', 'Enter the code from the chosen device')\n"
                    "except bluetooth.Rejected: print(json.dumps({'status':'cancelled','receipt':'pairing cancelled'})); sys.exit(1)\n"
                    "finally: b.close()\n"
                    "log.write_text('trust 00:11:22:33:44:55\\n')\n"
                    "print(json.dumps({'status':'succeeded','receipt':'selected device paired and connected'}))\n")
                home = root / "home"
                config = home / ".config/spark-shell"
                config.mkdir(parents=True)
                (config / "config").write_text("DESKTOP=sway\nTHEME=nord\n")
                bins = home / ".local/bin"
                bins.mkdir(parents=True)
                stubs = {
                    "uname": "if [ \"$1\" = -s ]; then echo Linux; else /usr/bin/uname \"$@\"; fi",
                    "dbus-send": "echo 'boolean true'",
                    "bluetoothctl": """case "$*" in
show) printf 'Controller 00:11:22:33:44:00\nPowered: yes\n' ;;
devices) echo 'Device 00:11:22:33:44:55 Buds' ;;
'devices Paired'|'devices Connected') : ;;
*) echo "$*" >> "$HOME/native.log"; echo 'Connection successful' ;;
esac""",
                }
                for name, body in stubs.items():
                    (bins / name).write_text("#!/bin/sh\n" + body + "\n")
                    (bins / name).chmod(0o755)
                (root / "sys/class/bluetooth/hci0").mkdir(parents=True)
                (root / "os-release").write_text("ID=fixture\n")
                (root / "tmp").mkdir()
                env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                           XDG_STATE_HOME=str(home / ".local/state"), XDG_DATA_HOME=str(home / ".local/share"),
                           PATH=str(bins) + ":" + os.environ["PATH"], TMPDIR=str(root / "tmp"),
                           SPARK_SHELL_SYS=str(root / "sys"), SPARK_OS_RELEASE=str(root / "os-release"),
                           SPARK_SHELL_ROOT=str(root / "system"), SPARK_SHELL_NO_APPLY="1")
                proc = subprocess.Popen([sys.executable, str(REPO / "test/mcp_client.py"), "sh", str(repo / "spark-shell"), "provide", "bt"], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                messages = queue.Queue()
                def read():
                    for line in proc.stdout:
                        messages.put(json.loads(line))
                reader = threading.Thread(target=read, daemon=True)
                reader.start()
                def send(message):
                    proc.stdin.write(json.dumps(dict(jsonrpc="2.0", **message)) + "\n")
                    proc.stdin.flush()
                try:
                    send({"id": 1, "method": "initialize", "params": {"protocolVersion":"2025-06-18", "clientInfo":{"name":"test","version":"0"}, "capabilities": {"experimental": {"spark-shell/pairing": True}}}})
                    self.assertEqual(messages.get(timeout=10)["id"], 1)
                    send({"method":"notifications/initialized"})
                    send({"id": 2, "method": "tools/call", "params": {"name": "bt_pair", "arguments": {"name": "bt:" + "1" * 64}}})
                    question = messages.get(timeout=10)
                    self.assertEqual(question.get("method"), "spark-shell/pairing", question)
                    if accept is None:
                        proc.stdin.close()
                    else:
                        send({"id": question["id"], "result": {"action": "accept" if accept else "cancel", "content": {"answer": "aB12"}}})
                    result = messages.get(timeout=10)
                    self.assertEqual(result["id"], 2)
                    self.assertEqual(result["result"]["isError"], not accept)
                    log = home / "native.log"
                    if accept:
                        self.assertIn("trust 00:11:22:33:44:55", log.read_text())
                    else:
                        self.assertFalse(log.exists())
                    for file in (root / "tmp").rglob("*"):
                        try:   # the provider removes its temp files as it ends: one listed can be gone, holding nothing (#270)
                            held = file.read_bytes() if file.is_file() else b""
                        except FileNotFoundError:
                            held = b""
                        self.assertNotIn(b"aB12", held)
                    if not proc.stdin.closed:
                        proc.stdin.close()
                    self.assertEqual(proc.wait(timeout=10), 0)
                finally:
                    if not proc.stdin.closed:
                        proc.stdin.close()
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                    proc.stdout.close()
                    proc.stderr.close()


if __name__ == "__main__":
    unittest.main()
