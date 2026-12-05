#!/usr/bin/env python3
"""Native duplicate AP discovery on three disposable mac80211_hwsim radios."""
import dbus
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
from wifi_session import request


def main(exercise=None, hidden=False):
    if (os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1" or os.geteuid() != 0
            or Path("/sys/class/dmi/id/sys_vendor").read_text().strip() != "QEMU"):
        raise SystemExit("only an explicitly disposable virtual machine")
    if len(sys.argv) != 4 or len(set(sys.argv[1:])) != 3:
        raise SystemExit("choose two simulated AP radios and one simulated station")
    radios = sys.argv[1:]
    security = os.environ.get("SPARK_SHELL_TEST_WIFI_SECURITY", "wpa2")
    assert security in ("open", "wpa2", "wpa3")
    transition = os.environ.get("SPARK_SHELL_TEST_WIFI_TRANSITION") == "1"
    assert not transition or security == "wpa2"
    advertised = "wpa3" if transition else security
    phys = {}
    for radio in radios:
        native = Path("/sys/class/net") / radio
        assert (native / "device/driver").resolve().name == "mac80211_hwsim", "only simulated radios"
        phys[radio] = (native / "phy80211/name").read_text().strip()
    bus = dbus.SystemBus()
    owner = bus.get_name_owner("org.freedesktop.NetworkManager")
    nm = dbus.Interface(bus.get_object(owner, "/org/freedesktop/NetworkManager"), "org.freedesktop.NetworkManager")
    def run(*args):
        subprocess.run(args, check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def properties(radio):
        return dbus.Interface(bus.get_object(owner, nm.GetDeviceByIpIface(radio)), "org.freedesktop.DBus.Properties")
    for radio in radios:
        assert properties(radio).Get("org.freedesktop.NetworkManager.Device", "ActiveConnection") == "/", "radio is in use"
    processes, namespaces, managed = [], [], {}
    with tempfile.TemporaryDirectory(prefix="wifi-aps-", dir="/var/tmp") as temporary:
        folder = Path(temporary)
        try:
            for index, radio in enumerate(radios[:2]):
                managed[radio] = bool(properties(radio).Get("org.freedesktop.NetworkManager.Device", "Managed"))
                properties(radio).Set("org.freedesktop.NetworkManager.Device", "Managed", False)
                namespace = "arc3-ap-" + str(os.getpid()) + "-" + str(index)
                run("ip", "netns", "add", namespace)
                namespaces.append(namespace)
                run("iw", "phy", phys[radio], "set", "netns", "name", namespace)
                config = folder / (radio + ".conf")
                authentication = ("" if security == "open" else
                    "wpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=disposable-radio-key\n"
                    if security == "wpa2" else
                    "wpa=2\nwpa_key_mgmt=SAE\nieee80211w=2\nrsn_pairwise=CCMP\nsae_password=disposable-radio-key\n")
                if transition:
                    authentication = "wpa=2\nwpa_key_mgmt=WPA-PSK SAE\nieee80211w=1\nrsn_pairwise=CCMP\nwpa_passphrase=disposable-radio-key\n"
                hidden_name = "-Arc3 hidden AP" if os.environ.get("SPARK_SHELL_TEST_WIFI_LEADING_DASH") == "1" else "Arc3 hidden AP"
                ssid = (hidden_name if index == 0 else "Arc3 other AP") if hidden else "Arc3 duplicate AP"
                config.write_text("interface=" + radio + "\ndriver=nl80211\nssid=" + ssid + "\n"
                    "ignore_broadcast_ssid=" + str(int(hidden and index == 0)) + "\n"
                    "hw_mode=g\nchannel=" + str(1 + 5 * index) + "\n" + authentication)
                config.chmod(0o600)
                process = subprocess.Popen(["ip", "netns", "exec", namespace, "hostapd", str(config)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                processes.append(process)
            time.sleep(1)
            assert all(p.poll() is None for p in processes), "simulated access point failed to start"
            station = radios[2]
            observer = subprocess.Popen([sys.executable, str(REPO / "lib/wifi_session.py"), "nmcli", station,
                temporary, str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={**os.environ, "XDG_STATE_HOME": str(folder / "state")})
            processes.append(observer)
            for _ in range(50):
                if (folder / "wifi.session").exists() or observer.poll() is not None:
                    break
                time.sleep(.1)
            locator = (folder / "wifi.session").read_text().strip()
            def call(action="around", target=None):
                return request(locator, {"manager": "nmcli", "device": station, "action": action, "target": target})
            wireless = dbus.Interface(bus.get_object(owner, nm.GetDeviceByIpIface(station)),
                                      "org.freedesktop.NetworkManager.Device.Wireless")
            try:
                wireless.RequestScan(dbus.Dictionary({}, signature="sv"))
            except dbus.DBusException:
                pass  # a native scan may already be running
            points = []
            for attempt in range(150):
                rows = call()
                if rows == {"status": "failed", "receipt": "native access points changed during discovery; refresh the networks"}:
                    time.sleep(.2)
                    continue
                assert isinstance(rows, list), rows
                # a page's read: a last entry that says a scan is still running is no access point
                points = [r for r in rows if r.get("kind") == "access-point"
                          and r["name"] in (("", "Arc3 other AP") if hidden else ("Arc3 duplicate AP",))]
                if len(points) == 2 and all(r["security"] == advertised for r in points):
                    break
                if attempt and attempt % 20 == 0:
                    try:
                        wireless.RequestScan(dbus.Dictionary({}, signature="sv"))
                    except dbus.DBusException:
                        pass  # the native service limits scan frequency
                time.sleep(.2)
            assert len(points) == 2, "native scan did not find both simulated access points"
            assert len({r["id"] for r in points}) == len({r["native"] for r in points}) == 2
            assert all(r["security"] == advertised and (r["mutable"] or hidden and not r["name"]) for r in points)
            if transition:
                assert all(r["security_modes"] == ["wpa2", "wpa3"] for r in points)
            for row in points:
                assert call("show", row["id"])["native"] == row["native"]
            if exercise is not None:
                exercise(folder, station, namespaces[0], radios[0])
            # Removing only the simulated station invalidates every held AP
            # selection; the network service and its other devices stay up.
            namespace = "arc3-station-" + str(os.getpid())
            run("ip", "netns", "add", namespace)
            namespaces.append(namespace)
            run("iw", "phy", phys[station], "set", "netns", "name", namespace)
            time.sleep(.3)
            assert call("show", points[0]["id"])["status"] in ("failed", "unconfirmed")
            print(json.dumps({"status": "passed", "evidence": "simulated radios; native NetworkManager and hostapd",
                "checks": ["hidden AP discovery" if hidden else "duplicate SSIDs retain exact native identities", security + " metadata", "exact selected AP readback",
                           "station hot-unplug invalidates held selections"]}))
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
            for namespace in reversed(namespaces):
                run("ip", "netns", "delete", namespace)
            for radio, state in managed.items():
                for _ in range(30):
                    try:
                        properties(radio).Set("org.freedesktop.NetworkManager.Device", "Managed", state)
                        break
                    except dbus.DBusException:
                        time.sleep(.1)


if __name__ == "__main__":
    main()
