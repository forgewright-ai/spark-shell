#!/usr/bin/env python3
"""Session-only wpa_supplicant joins on disposable mac80211_hwsim radios.

Two hostapd access points: the station's saved home network and the one it
joins. wpa_supplicant runs the station from a private configuration file,
which must keep its exact bytes. For an explicitly disposable VM, as root.
"""
import dbus
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
WPA = "fi.w1.wpa_supplicant1"
KEY = "disposable-radio-key"


def run(*args):
    subprocess.run(args, check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def radios():
    return sorted(p.parent.name for p in Path("/sys/class/net").glob("*/phy80211")
                  if not p.parent.name.startswith("p2p"))


def main():
    if (os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1" or os.geteuid() != 0
            or Path("/sys/class/dmi/id/sys_vendor").read_text().strip() != "QEMU"):
        raise SystemExit("only an explicitly disposable virtual machine")
    security = os.environ.get("SPARK_SHELL_TEST_WIFI_SECURITY", "wpa2")
    hidden = os.environ.get("SPARK_SHELL_TEST_WIFI_HIDDEN") == "1"
    assert security in ("open", "wpa2", "wpa3")
    original = Path("/sys/module/mac80211_hwsim/parameters/radios").read_text().strip()
    for name in radios():
        assert (Path("/sys/class/net") / name / "device/driver").resolve().name == "mac80211_hwsim", "only simulated radios"
    if len(radios()) < 3:
        run("modprobe", "-r", "mac80211_hwsim")
        run("modprobe", "mac80211_hwsim", "radios=3")
        time.sleep(1)
    live, home, station = radios()[:3]
    phys = {r: (Path("/sys/class/net") / r / "phy80211/name").read_text().strip() for r in (live, home, station)}
    processes, namespaces, interface = [], [], None
    bus = dbus.SystemBus()
    folder = Path(tempfile.mkdtemp(prefix="wifi-live-", dir="/var/tmp"))
    try:
        subprocess.run(["nmcli", "device", "set", station, "managed", "no"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for index, (radio, ssid) in enumerate(((live, "Arc3 live AP"), (home, "Arc3 home AP"))):
            namespace = "arc3-live-%d-%d" % (os.getpid(), index)
            run("ip", "netns", "add", namespace)
            namespaces.append(namespace)
            run("iw", "phy", phys[radio], "set", "netns", "name", namespace)
            mode = security if index == 0 else "open"
            config = folder / (radio + ".conf")
            config.write_text("interface=%s\ndriver=nl80211\nssid=%s\nhw_mode=g\nchannel=%d\nignore_broadcast_ssid=%d\n"
                % (radio, ssid, 1 + 5 * index, int(hidden and index == 0)) + {
                "open": "", "wpa2": "wpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=" + KEY + "\n",
                "wpa3": "wpa=2\nwpa_key_mgmt=SAE\nieee80211w=2\nrsn_pairwise=CCMP\nsae_password=" + KEY + "\n"}[mode])
            config.chmod(0o600)
            processes.append(subprocess.Popen(["ip", "netns", "exec", namespace, "hostapd", str(config)],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(1)
        assert all(p.poll() is None for p in processes), "simulated access point failed to start"
        live_address = json.loads(subprocess.check_output(["ip", "netns", "exec", namespaces[0], "ip", "-j", "link",
                                                           "show", "dev", live]))[0]["address"].upper()
        saved = folder / "station.conf"
        saved.write_text("ctrl_interface=DIR=/run/wpa_supplicant GROUP=root\nupdate_config=0\n"
                         'network={\n\tssid="Arc3 home AP"\n\tkey_mgmt=NONE\n}\n'
                         'network={\n\tssid="Arc3 absent AP"\n\tkey_mgmt=NONE\n}\n')
        saved.chmod(0o600)
        digest = hashlib.sha256(saved.read_bytes()).hexdigest()
        owner = str(bus.get_name_owner(WPA))
        root = dbus.Interface(bus.get_object(owner, "/fi/w1/wpa_supplicant1"), WPA)
        interface = str(root.CreateInterface(dbus.Dictionary({"Ifname": station, "Driver": "nl80211",
                                                               "ConfigFile": str(saved)}, signature="sv")))
        properties = dbus.Interface(bus.get_object(owner, interface), "org.freedesktop.DBus.Properties")
        # wpa_supplicant 2.12 keeps counting block ids across its lifetime.
        home_block = min((str(p) for p in properties.Get(WPA + ".Interface", "Networks")),
                         key=lambda p: int(p.rsplit("/", 1)[1]))

        def settled(network=None):
            for _ in range(300):
                # A reload renumbers the blocks; the home block is the first one.
                network = network or min((str(p) for p in properties.Get(WPA + ".Interface", "Networks")),
                                         key=lambda p: int(p.rsplit("/", 1)[1]))
                if (str(properties.Get(WPA + ".Interface", "State")) == "completed"
                        and str(properties.Get(WPA + ".Interface", "CurrentNetwork")) == network):
                    return
                time.sleep(.1)
            seen = subprocess.run(["wpa_cli", "-i", station, "scan_results"], capture_output=True, text=True, timeout=10).stdout
            raise AssertionError("wpa_supplicant did not settle on %s: %s %s\n%s" % (network,
                properties.Get(WPA + ".Interface", "State"), properties.Get(WPA + ".Interface", "CurrentNetwork"), seen))
        settled(home_block)
        exercise(folder, station, security, hidden, live_address, saved, digest, home_block, settled, properties)
        print(json.dumps({"status": "passed", "evidence": "simulated radios; native wpa_supplicant and hostapd",
            "security": security, "hidden": hidden,
            "checks": ["exact AP or explicit hidden security by readback", "configuration file bytes unchanged",
                       "credential-free receipt", "undo restores the saved network and enabled flags",
                       "interrupted join recovers from its receipt", "reload never lets undo remove a file network",
                       "CLI credential stdin through the observed session"]}))
    finally:
        if interface:
            try:
                root.RemoveInterface(dbus.ObjectPath(interface))
            except dbus.DBusException:
                pass
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
        for namespace in reversed(namespaces):
            subprocess.run(["ip", "netns", "delete", namespace], timeout=10)
        subprocess.run(["nmcli", "device", "set", station, "managed", "yes"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if original != Path("/sys/module/mac80211_hwsim/parameters/radios").read_text().strip():
            subprocess.run(["modprobe", "-r", "mac80211_hwsim"], timeout=20)
            subprocess.run(["modprobe", "mac80211_hwsim", "radios=" + original], timeout=20)
        subprocess.run(["rm", "-rf", "--", str(folder)], timeout=20)


def exercise(folder, station, security, hidden, live_address, saved, digest, home_block, settled, properties):
    from gi.repository import GLib
    from wifi_profiles import Profiles, Refused, WPA as SERVICE
    from wifi_session import Lifetime, request
    import wifi_join
    import wifi_live

    native = Profiles("wpa_cli", station)
    native.observer = Lifetime(native, "c" * 32)
    loop = GLib.MainLoop()
    threading.Thread(target=loop.run, daemon=True).start()
    receipts = folder / "receipts"
    password = "" if security == "open" else KEY
    request_hidden = {"name": "Arc3 live AP", "security": security} if hidden else None

    def target():
        for attempt in range(150):
            if attempt % 20 == 0:
                try:
                    native.call(native.device_path if hasattr(native, "device_path") else
                                str(native.call("/fi/w1/wpa_supplicant1", SERVICE, "GetInterface", station)),
                                SERVICE + ".Interface", "Scan", dbus.Dictionary({"Type": "active"}, signature="sv"))
                except Refused:
                    pass  # a native scan may already be running
            try:
                if hidden:
                    return native.interface()["id"]
                rows = [r for r in native.around() if r["native"] == live_address]
            except Refused:
                rows = []
            if len(rows) == 1 and rows[0]["security"] == security and rows[0]["mutable"]:
                return rows[0]["id"]
            time.sleep(.2)
        raise AssertionError("the simulated access point was not discovered")

    def unchanged():
        assert hashlib.sha256(saved.read_bytes()).hexdigest() == digest, "the configuration file changed"

    def joined(token):
        record = json.loads((receipts / (token + ".json")).read_text())
        assert record["phase"] == "ready" and KEY not in json.dumps(record)
        assert wifi_live.associated(native, record), "the joined BSS was not the requested one"
        assert str(properties.Get(SERVICE + ".Interface", "CurrentNetwork")) == record["path"]
        return record

    def restored(reloaded=False):
        settled(None if reloaded else home_block)
        blocks = wifi_live.networks(native)
        assert len(blocks) == 2 and all(b["enabled"] for b in blocks.values()), blocks
        unchanged()

    try:
        # 1. Join, verify, undo.
        result = wifi_join.connect(native, receipts, target(), password, request_hidden)
        assert result["status"] == "succeeded", result
        record = joined(result["undo"])
        assert not any(b["enabled"] for p, b in wifi_live.networks(native).items() if p != record["path"])
        unchanged()
        assert wifi_join.recover(native, receipts, result["undo"], record)["status"] == "succeeded"
        restored()
        # 2. Interrupted after selection: the receipt alone recovers.
        before = set(receipts.glob("*.json"))
        actual = native.call
        def interrupted(path, interface, method, *args):
            value = actual(path, interface, method, *args)
            if method == "SelectNetwork":
                raise SystemExit(77)
            return value
        try:
            with patch.object(native, "call", interrupted):
                wifi_join.connect(native, receipts, target(), password, request_hidden)
        except SystemExit as exc:
            assert exc.code == 77
        else:
            raise AssertionError("the join was not interrupted")
        pending, = set(receipts.glob("*.json")) - before
        record = wifi_join.load(receipts, pending.stem)
        assert record["phase"] == "connecting"
        assert wifi_join.recover(native, receipts, pending.stem, record)["status"] == "succeeded"
        restored()
        # 3. A reload rebuilds the blocks from the file; undo removes none of them.
        result = wifi_join.connect(native, receipts, target(), password, request_hidden)
        # wpa_supplicant 2.10 can re-create its control socket during the
        # reload, losing this reply; the reload itself is checked by readback.
        subprocess.run(["wpa_cli", "-i", station, "reconfigure"], timeout=20, stdout=subprocess.DEVNULL)
        assert result["undo"] and not any(
            p == json.loads((receipts / (result["undo"] + ".json")).read_text())["path"] for p in wifi_live.networks(native))
        settled()
        try:
            wifi_join.recover(native, receipts, result["undo"], wifi_join.load(receipts, result["undo"]))
        except Refused as exc:
            assert exc.status == "unconfirmed"
        restored(reloaded=True)
        home_block = min(wifi_live.networks(native), key=lambda p: int(p.rsplit("/", 1)[1]))
        # 4. The CLI sends the credential on stdin to the observed session.
        session = subprocess.Popen([sys.executable, str(REPO / "lib/wifi_session.py"), "wpa_cli", station,
                                    str(folder), str(os.getpid())], stdout=subprocess.DEVNULL, stderr=open(folder / "session.err", "w"),
                                   env={**os.environ, "XDG_STATE_HOME": str(folder / "state")})
        try:
            for _ in range(50):
                if (folder / "wifi.session").exists():
                    break
                time.sleep(.1)
            locator = (folder / "wifi.session").read_text().strip()
            for _ in range(100):
                rows = request(locator, {"manager": "wpa_cli", "device": station,
                                         "action": "interface" if hidden else "around", "target": None})
                rows = [rows] if hidden and isinstance(rows, dict) and "id" in rows else rows
                chosen = [r for r in rows if isinstance(r, dict) and (hidden or r.get("native") == live_address)]
                if len(chosen) == 1:
                    break
                time.sleep(.2)
            def client(action, ref, secret=""):
                args = [sys.executable, str(REPO / "lib/wifi_profiles.py"), "wpa_cli", station, action, ref]
                if action == "hidden":
                    args += ["--ssid=Arc3 live AP", "--security", security]
                reply = subprocess.run(args, input=secret + "\n", text=True, capture_output=True, timeout=60,
                                       env={**os.environ, "SPARK_SHELL_WIFI_SESSION": locator})
                assert reply.returncode == 0 and not reply.stderr and KEY not in reply.stdout, (
                    action, reply.stdout, reply.stderr[-2000:], (folder / "session.err").read_text()[-3000:])
                return json.loads(reply.stdout)
            done = client("hidden" if hidden else "join", chosen[0]["id"], password)
            assert done["status"] == "succeeded"
            unchanged()
            assert client("show-recovery", done["undo"])["phase"] == "ready"
            assert client("restore", done["undo"])["status"] == "succeeded"
            restored()
            for receipt in (folder / "state/spark-shell/wifi").glob("*.json"):
                assert receipt.stat().st_mode & 0o777 == 0o600 and KEY not in receipt.read_text()
        finally:
            session.terminate()
            session.wait(timeout=10)
    finally:
        native.observer.close()
        loop.quit()


if __name__ == "__main__":
    from dbus.mainloop.glib import DBusGMainLoop, threads_init
    threads_init()
    DBusGMainLoop(set_as_default=True)
    main()
