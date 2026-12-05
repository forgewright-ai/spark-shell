#!/usr/bin/env python3
"""A saved network's lifetime, outside reloads and edits, and observer cleanup on a disposable simulated Wi-Fi radio.

wpa_supplicant runs the radio as a stock service does: its own file, a control
socket, no bus interface. Another program (wpa_cli, an editor, a signal) changes
its networks beside a live session, and no row read before the change may act
on a network it was not read for.
"""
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
    name, other, outside, last = "Arc3Lifetime", "Arc3Other", "Arc3Outside", "Arc3Last"
    head = "ctrl_interface=/run/wpa_supplicant\nupdate_config=1\n"
    def block(ssid):
        return 'network={\n\tssid="%s"\n\tkey_mgmt=NONE\n}\n' % ssid
    def cli(*words):
        return subprocess.run(["wpa_cli", "-i", device, *words], capture_output=True, text=True, timeout=10).stdout.strip()
    try:
        for service in services:
            control("stop", service)
        with tempfile.TemporaryDirectory(prefix="wifi-lifetime-", dir="/var/tmp") as folder:
            base = Path(folder)
            config, pid, state = base / "wpa.conf", base / "wpa.pid", base / "session"
            config.write_text(head + block(name))
            config.chmod(0o600)
            state.mkdir()
            leftovers = set(Path("/tmp").glob("spark-shell-wpa-*"))
            subprocess.run(["wpa_supplicant", "-B", "-i", device, "-c", str(config), "-P", str(pid)], check=True, timeout=20,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, umask=0o077)
            for _ in range(50):
                if pid.exists() and Path("/run/wpa_supplicant", device).exists():
                    break
                time.sleep(.1)
            native = int(pid.read_text())
            observer = subprocess.Popen([sys.executable, str(REPO / "lib/wifi_session.py"), "wpa_cli", device, str(state), str(os.getpid())],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        env={**os.environ, "XDG_STATE_HOME": str(base / "state")})
            for _ in range(50):
                if (state / "wifi.session").exists() or observer.poll() is not None:
                    break
                time.sleep(.1)
            assert (state / "wifi.session").exists(), "observer did not start"
            locator = (state / "wifi.session").read_text().strip()
            def call(action="list", target=None):
                return request(locator, {"manager": "wpa_cli", "device": device, "action": action, "target": target})
            def names():
                rows = call()
                assert isinstance(rows, list) and all(row["mutable"] for row in rows), rows
                return [row["name"] for row in rows]
            def saved():
                return [ssid for ssid in (name, other, outside, last) if 'ssid="%s"' % ssid in config.read_text()]
            held = call()
            assert isinstance(held, list) and len(held) == 1 and held[0]["name"] == name and held[0]["mutable"], held
            # 1. Another client removes the block and adds one under the same number: a new block, by the service's
            # own events. A row read before that is refused, and the new block stays.
            assert cli("remove_network", "0") == "OK"
            assert cli("add_network") == "0", "fixture must exercise the reuse of a block's number"
            assert cli("set_network", "0", "ssid", '"%s"' % name) == "OK" and cli("set_network", "0", "key_mgmt", "NONE") == "OK"
            current = call()
            assert isinstance(current, list) and len(current) == 1, current
            assert current[0]["id"] != held[0]["id"]
            result = call("forget", held[0]["id"])
            assert result["status"] == "failed", result
            assert call()[0]["id"] == current[0]["id"], "stale selection changed the replacement"
            # 2. Another program rewrites the file and has the service read it again, by wpa_cli and then by a
            # signal: the same number is now another network. A row read before is refused, with or without
            # an event from the service for the swap, and the network that took its number stays.
            config.write_text(head + block(other))
            assert cli("reconfigure") == "OK"
            assert names() == [other]
            result = call("forget", current[0]["id"])
            assert result["status"] == "failed", result
            assert names() == [other] and saved() == [other]
            swapped = call()
            config.write_text(head + block(outside))
            os.kill(native, signal.SIGHUP)
            for _ in range(50):
                if names() == [outside]:
                    break
                time.sleep(.1)
            assert names() == [outside]
            result = call("forget", swapped[0]["id"])
            assert result["status"] == "failed", result
            assert names() == [outside] and saved() == [outside]
            # 3. An edit the service has not read, which put another network under the chosen one's number: the
            # file is read again before any save, the choice is refused, and the edit is kept.
            chosen = call()
            config.write_text(head + block(last) + block(outside))
            edited = config.read_text()
            result = call("forget", chosen[0]["id"])
            assert result["status"] == "failed", result
            assert config.read_text() == edited, "an edit made outside was overwritten"
            assert names() == [last, outside]
            # 4. An edit the service has not read, beside the chosen network: forgetting reads it in first, so
            # the save that takes the chosen network out keeps the one added outside.
            chosen = [row for row in call() if row["name"] == outside]
            config.write_text(head + block(last) + block(outside) + block(other))
            result = call("forget", chosen[0]["id"])
            assert result["status"] == "succeeded", result
            assert names() == [last, other] and saved() == [other, last], (names(), saved())
            assert config.stat().st_mode & 0o777 == 0o600, "the saved file opened to others"
            socket_path = endpoint(locator)
            observer.terminate()
            observer.wait(timeout=5)
            assert not socket_path.exists(), "provider cleanup left its socket"
            assert set(Path("/tmp").glob("spark-shell-wpa-*")) <= leftovers, "the session left a control socket of its own"
            assert request(locator, {"action": "list"})["status"] == "unconfirmed"
            print(json.dumps({"status": "passed", "evidence": "simulated radio; native wpa_supplicant by its control socket",
                "checks": ["a block's number reused by another client", "stale-selection refusal", "replacement preserved",
                           "a reload by wpa_cli and by a signal never lets an earlier row act on another network",
                           "an edit made outside is read before a save and kept", "observer and control socket cleanup"]}))
    finally:
        if observer and observer.poll() is None:
            observer.terminate()
            observer.wait(timeout=10)
        if native:
            try:
                os.kill(native, signal.SIGTERM)
            except ProcessLookupError:
                pass
            for _ in range(50):
                if not Path("/proc/%d" % native).exists():
                    break
                time.sleep(.1)
        for service in previous:
            control("start", service)


if __name__ == "__main__":
    main()
