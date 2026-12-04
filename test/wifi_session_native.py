#!/usr/bin/env python3
"""Profile lifetime and observer cleanup on a disposable simulated Wi-Fi radio."""
import dbus
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
from wifi_session import endpoint, request


def virtual():
    """A VM by its firmware's product name, as network_auth_native checks it: runit has no systemd-detect-virt."""
    try:
        product = Path("/sys/class/dmi/id/product_name").read_text()
    except OSError:
        return False
    return any(name in product for name in ("QEMU", "KVM", "Standard PC"))


def main():
    if os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1" or not virtual():
        raise SystemExit("only an explicitly disposable virtual machine")
    if len(sys.argv) != 2:
        raise SystemExit("choose one simulated Wi-Fi interface")
    device = sys.argv[1]
    driver = Path("/sys/class/net") / device / "device/driver"
    assert driver.resolve().name == "mac80211_hwsim", "only a simulated radio"
    services = ("NetworkManager", "iwd", "wpa_supplicant")
    systemd = Path("/run/systemd/system").is_dir()
    def active(s):
        if systemd:
            return subprocess.run(["systemctl", "is-active", "--quiet", s]).returncode == 0
        # runit: a service linked in /var/service whose sv status says run
        return Path("/var/service", s).exists() and subprocess.run(
            ["sv", "status", "/var/service/" + s], capture_output=True, text=True).stdout.startswith("run:")
    previous = [s for s in services if active(s)]
    def run(*args):
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    def control(verb, s):
        if systemd:
            run("systemctl", verb, s)
        elif Path("/var/service", s).exists():
            run("sv", "-w", "15", "down" if verb == "stop" else "up", "/var/service/" + s)
    native = observer = None
    try:
        for service in services:
            control("stop", service)
        with tempfile.TemporaryDirectory(prefix="wifi-lifetime-", dir="/var/tmp") as folder:
            base = Path(folder)
            config = base / "wpa.conf"
            config.write_text("ctrl_interface=/run/wpa_supplicant\nupdate_config=1\n")
            native = subprocess.Popen(["wpa_supplicant", "-u"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            bus = dbus.SystemBus()
            for _ in range(50):
                if bus.name_has_owner("fi.w1.wpa_supplicant1"):
                    break
                time.sleep(.1)
            owner = str(bus.get_name_owner("fi.w1.wpa_supplicant1"))
            root = dbus.Interface(bus.get_object(owner, "/fi/w1/wpa_supplicant1"), "fi.w1.wpa_supplicant1")
            path = root.CreateInterface(dbus.Dictionary({"Ifname": device, "Driver": "nl80211", "ConfigFile": str(config)}, signature="sv"))
            interface = dbus.Interface(bus.get_object(owner, path), "fi.w1.wpa_supplicant1.Interface")
            settings = dbus.Dictionary({"ssid": dbus.ByteArray(b"Arc3Lifetime"), "key_mgmt": "NONE"}, signature="sv")
            first = str(interface.AddNetwork(settings))
            observer = subprocess.Popen([sys.executable, str(REPO / "lib/wifi_session.py"), "wpa_cli", device, folder, str(os.getpid())],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(50):
                if (base / "wifi.session").exists() or observer.poll() is not None:
                    break
                time.sleep(.1)
            assert (base / "wifi.session").exists(), "observer did not start"
            locator = (base / "wifi.session").read_text().strip()
            def call(action="list", target=None):
                return request(locator, {"manager": "wpa_cli", "device": device, "action": action, "target": target})
            held = call()
            assert isinstance(held, list) and len(held) == 1, held
            interface.RemoveNetwork(dbus.ObjectPath(first))
            replacement = str(interface.AddNetwork(settings))
            assert first == replacement, "fixture must exercise same-owner native path reuse"
            current = call()
            assert isinstance(current, list) and len(current) == 1, current
            assert current[0]["id"] != held[0]["id"]
            result = call("forget", held[0]["id"])
            assert result["status"] == "failed", result
            assert call()[0]["id"] == current[0]["id"], "stale selection changed the replacement"
            # Older supplicants reload the same numbered objects without
            # addition/removal signals. Native reloads must not grant mutation.
            interface.SaveConfig()
            run("wpa_cli", "-i", device, "reconfigure")
            after_reload = call()
            assert isinstance(after_reload, list) and len(after_reload) == 1, after_reload
            assert not after_reload[0]["mutable"], "configuration reload needs an authoritative lifetime boundary"
            result = call("forget", current[0]["id"])
            assert result["status"] == "failed", result
            os.kill(native.pid, signal.SIGHUP)
            time.sleep(.2)
            current = call()
            assert isinstance(current, list) and len(current) == 1 and not current[0]["mutable"], current
            # An unsynchronized native file edit must never be overwritten by
            # SaveConfig. This manager's persistent removal is still unfinished.
            edited = config.read_text() + "ap_scan=0\n"
            config.write_text(edited)
            result = call("forget", current[0]["id"])
            assert result["status"] == "failed", result
            assert call()[0]["id"] == current[0]["id"], "unsafe persistent removal was attempted"
            assert config.read_text() == edited, "unrelated native file edit was overwritten"
            socket_path = endpoint(locator)
            observer.terminate()
            observer.wait(timeout=5)
            assert not socket_path.exists(), "provider cleanup left its socket"
            assert request(locator, {"action": "list"})["status"] == "unconfirmed"
            print(json.dumps({"status": "passed", "evidence": "simulated radio; native wpa_supplicant",
                "checks": ["same-owner path reuse", "stale-selection refusal", "replacement preserved",
                           "reconfigure and SIGHUP remain read-only", "unsafe whole-file save refused",
                           "external file edit preserved", "observer cleanup"]}))
    finally:
        for process in (observer, native):
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        for service in previous:
            control("start", service)


if __name__ == "__main__":
    main()
