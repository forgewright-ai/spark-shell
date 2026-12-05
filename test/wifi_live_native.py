#!/usr/bin/env python3
"""Joins on wpa_supplicant's control socket, on disposable mac80211_hwsim radios.

Two hostapd access points: the station's saved home network and the one it
joins. wpa_supplicant runs the station from a private configuration file, as
a stock service does: no bus interface, a control socket. Every change goes
the way the desktop makes it: a live session (lib/wifi_session.py) and the
command line (lib/wifi_profiles.py), the key on stdin. wpa_cli and the file
are read back.

Four ways. A file that takes no changes (update_config=0): its bytes stay
and the join is undone. A file that takes them, closed to other accounts,
under a service whose umask would write it open (wpa_supplicant saves a new
file under its umask and renames it over the old one): nothing is saved, the
receipts say why, and a restart brings the file's networks back. The same
file and service once its folder has the default ACL spark-shell on sets, and
again under a service with umask 077: the network is saved as the network (no
access point pinned, no marker of ours), the file stays closed, the service
comes back to the last one chosen after a restart, and forgetting takes it
out of the file.

For an explicitly disposable VM, as root:
    SPARK_SHELL_DISPOSABLE_VM=1 python3 -I test/wifi_live_native.py
SPARK_SHELL_TEST_WIFI_SECURITY=open|wpa2|wpa3 (wpa2), SPARK_SHELL_TEST_WIFI_HIDDEN=1.
SPARK_SHELL_TEST_WIFI_TRANSITION=1, with wpa3: the access point sends Transition
Disable. The service then drops TKIP from a block of SAE that still lists it
and writes its file again by itself; the joined block lists CCMP alone, so the
closed file keeps its bytes here too.
An interrupted join's recovery from its receipt is held by test/wifi_live_test.py.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
KEY = "disposable-radio-key"
LIVE, HOME, ABSENT = "Arc3 live AP", "Arc3 home AP", "Arc3 absent AP"
SOCKETS = Path("/run/wpa_supplicant")


def run(*args):
    subprocess.run(args, check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def radios():
    return sorted(p.parent.name for p in Path("/sys/class/net").glob("*/phy80211")
                  if not p.parent.name.startswith("p2p"))


def cli(station, *words):
    return subprocess.run(["wpa_cli", "-i", station, *words], capture_output=True, text=True, timeout=10).stdout


def status(station):
    return dict(line.split("=", 1) for line in cli(station, "status").splitlines() if "=" in line)


def blocks(station):
    """wpa_cli's list: {name: (id, access point, flags)}."""
    found = {}
    for line in cli(station, "list_networks").splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) >= 3 and fields[0].isdecimal():
            found[fields[1]] = (fields[0], fields[2], fields[3] if len(fields) > 3 else "")
    return found


class Station:
    """The private wpa_supplicant, and the session and command line that act on it."""

    def __init__(self, folder, station, saved, umask):
        self.folder, self.station, self.saved, self.umask = folder, station, saved, umask   # SAVED's folder tells this station's from the next one's
        self.service = self.session = self.locator = None
        self.round = 0

    def start(self):
        assert not (SOCKETS / self.station).exists(), "another wpa_supplicant runs the station"
        pid = self.folder / "wpa.pid"
        subprocess.run(["wpa_supplicant", "-B", "-i", self.station, "-c", str(self.saved), "-P", str(pid)], check=True, timeout=20,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, umask=self.umask)
        for _ in range(50):
            if pid.exists() and (SOCKETS / self.station).exists():
                break
            time.sleep(.1)
        self.service = int(pid.read_text())
        self.round += 1
        state = self.folder / ("%s.session-%d" % (self.saved.parent.name, self.round))
        state.mkdir()
        self.session = subprocess.Popen(
            [sys.executable, str(REPO / "lib/wifi_session.py"), "wpa_cli", self.station, str(state), str(os.getpid())],
            stdout=subprocess.DEVNULL, stderr=open(self.folder / "session.err", "a"),
            env={**os.environ, "XDG_STATE_HOME": str(self.folder / "state")})
        for _ in range(50):
            if (state / "wifi.session").exists():
                break
            time.sleep(.1)
        self.locator = (state / "wifi.session").read_text().strip()

    def stop(self):
        if self.session is not None:
            self.session.terminate()
            self.session.wait(timeout=10)
            self.session = None
        if self.service is not None:
            try:
                os.kill(self.service, 15)
            except ProcessLookupError:
                pass
            for _ in range(50):
                if not (SOCKETS / self.station).exists() and not Path("/proc/%d" % self.service).exists():
                    break
                time.sleep(.1)
            self.service = None

    def client(self, action, ref=None, secret=None, extra=(), expected=0):
        args = [sys.executable, str(REPO / "lib/wifi_profiles.py"), "wpa_cli", self.station, action]
        args += [ref] if ref is not None else []
        reply = subprocess.run(args + list(extra), input=None if secret is None else secret + "\n", text=True,
                               capture_output=True, timeout=90, env={**os.environ, "SPARK_SHELL_WIFI_SESSION": self.locator,
                                                                      "XDG_STATE_HOME": str(self.folder / "state")})
        assert reply.returncode == expected and not reply.stderr and KEY not in reply.stdout, (
            action, reply.returncode, reply.stdout, reply.stderr[-2000:], (self.folder / "session.err").read_text()[-3000:])
        return json.loads(reply.stdout)

    def settled(self, name):
        for _ in range(300):
            now = status(self.station)
            if now.get("wpa_state") == "COMPLETED" and now.get("ssid") == name:
                return now
            time.sleep(.1)
        raise AssertionError("wpa_supplicant did not settle on %s: %s\n%s" % (name, status(self.station), cli(self.station, "scan_results")))

    def profile(self, name):
        rows = [row for row in self.client("list") if row["name"] == name]
        assert len(rows) == 1, (name, rows)
        return rows[0]

    def target(self, live_address, security, hidden):
        """What the page offers for the access point: its row, or for a hidden network the interface's."""
        for attempt in range(150):
            if attempt % 25 == 0:
                cli(self.station, "scan")
            if hidden:
                row = self.client("interface")
                if row.get("mutable"):
                    return row["id"]
            else:
                rows = [row for row in self.client("around") if row.get("native") == live_address]
                if len(rows) == 1 and rows[0]["security"] == security and rows[0]["mutable"]:
                    return rows[0]["id"]
            time.sleep(.2)
        raise AssertionError("the simulated access point was not discovered")


# the file's update_config, the service's umask, and whether its folder has the default ACL spark-shell on sets
WAYS = {"fixed": (0, 0o022, False), "closed": (1, 0o022, False), "kept": (1, 0o022, True), "saves": (1, 0o077, False)}
OPENS = "as saving could open its file of keys to other accounts"
OWNER_ONLY = bytes.fromhex("0200000001000700ffffffff04000000ffffffff20000000ffffffff")   # u::rwx,g::---,o::---, as src/devices.sh sets it


def exercise(folder, station, security, hidden, live_address, way):
    keeps, umask, acl = WAYS[way]
    home = folder / way   # a folder other accounts can enter, as /etc/wpa_supplicant is
    home.mkdir()
    home.chmod(0o755)
    if acl:
        os.setxattr(home, "system.posix_acl_default", OWNER_ONLY, os.XATTR_CREATE)
    saved = home / "station.conf"
    saved.write_text("ctrl_interface=DIR=%s GROUP=root\nupdate_config=%d\n" % (SOCKETS, keeps)
                     + 'network={\n\tssid="%s"\n\tkey_mgmt=NONE\n}\n' % HOME
                     + 'network={\n\tssid="%s"\n\tkey_mgmt=NONE\n}\n' % ABSENT)
    saved.chmod(0o600)
    digest = hashlib.sha256(saved.read_bytes()).hexdigest()

    def untouched():
        assert hashlib.sha256(saved.read_bytes()).hexdigest() == digest, "the configuration file changed"
        assert saved.stat().st_mode & 0o777 == 0o600, "the file opened to others: %o" % (saved.stat().st_mode & 0o777)
        assert [entry.name for entry in home.iterdir()] == ["station.conf"], sorted(entry.name for entry in home.iterdir())

    password = "" if security == "open" else KEY
    native = Station(folder, station, saved, umask)
    try:
        native.start()
        native.settled(HOME)
        assert set(blocks(station)) == {HOME, ABSENT}
        # 1. Join the way the page does: the key on stdin, the exact access point (a hidden one by its name and security).
        ref = native.target(live_address, security, hidden)
        done = native.client("hidden" if hidden else "join", ref, password,
                             ["--ssid=" + LIVE, "--security", security] if hidden else [])
        assert done["status"] == "succeeded", done
        now = native.settled(LIVE)
        assert now["bssid"].upper() == live_address, "the joined access point is not the one chosen"
        assert now["key_mgmt"] == {"open": "NONE", "wpa2": "WPA2-PSK", "wpa3": "SAE"}[security], now
        listed = blocks(station)
        assert set(listed) == {HOME, ABSENT, LIVE}, listed
        assert listed[LIVE][1] == "any", "the joined network stayed pinned to one access point: %r" % (listed[LIVE],)
        assert not any("DISABLED" in flags for _, _, flags in listed.values()), "choosing left a saved network disabled: %r" % listed
        assert native.client("show-recovery", done["undo"])["phase"] == "ready"
        assert native.profile(LIVE)["connected"] and not native.profile(HOME)["connected"]
        if way in ("fixed", "closed"):
            # 2a. Nothing is written: a file that takes no changes, or one a save would open to other accounts. The
            # receipt says the network lasts until a restart, and why; undo puts the saved networks back.
            why = "as its file takes no changes" if way == "fixed" else OPENS
            assert done["receipt"] == "selected Wi-Fi network connected; wpa_supplicant keeps it until it restarts, " + why, done
            untouched()
            assert native.client("restore", done["undo"])["status"] == "succeeded"
            native.settled(HOME)
            listed = blocks(station)
            assert set(listed) == {HOME, ABSENT} and not any("DISABLED" in flags for _, _, flags in listed.values()), listed
            untouched()
            # A forgotten network is gone from the service, and its file keeps it: after a restart it is back.
            gone = native.client("forget", native.profile(ABSENT)["id"])
            assert gone["status"] == "succeeded" and gone["receipt"] == "selected Wi-Fi profile removed until wpa_supplicant restarts, " + why, gone
            assert set(blocks(station)) == {HOME}
            untouched()
            native.stop()
            native.start()
            native.settled(HOME)
            assert set(blocks(station)) == {HOME, ABSENT}
            untouched()
        else:
            # 2b. The file holds the network as the network: its name and key, no access point, no marker. It stays closed.
            assert done["receipt"] == "selected Wi-Fi network connected and saved", done
            text = saved.read_text()
            assert saved.stat().st_mode & 0o777 == 0o600, "the saved file opened to others: %o" % (saved.stat().st_mode & 0o777)
            assert text.count("network={") == 3 and all('ssid="%s"' % name in text for name in (HOME, ABSENT, LIVE)), "a saved network left the file"
            assert "id_str" not in text and "\tbssid=" not in text, "the file holds this join's marker or one access point"
            assert ("scan_ssid=1" in text) == hidden
            # 3. The service comes back to the network chosen last, by itself: after the join, then after choosing home.
            native.stop()
            native.start()
            native.settled(LIVE)
            assert native.client("connect", native.profile(HOME)["id"])["status"] == "succeeded"
            native.settled(HOME)
            assert not any("DISABLED" in flags for _, _, flags in blocks(station).values())
            native.stop()
            native.start()
            native.settled(HOME)
            # 4. Forgetting takes it out of the service and out of its file; the others stay.
            assert native.client("forget", native.profile(LIVE)["id"])["status"] == "succeeded"
            text = saved.read_text()
            assert set(blocks(station)) == {HOME, ABSENT}
            assert text.count("network={") == 2 and LIVE not in text and HOME in text and ABSENT in text
            assert saved.stat().st_mode & 0o777 == 0o600, "the saved file opened to others: %o" % (saved.stat().st_mode & 0o777)
            assert native.settled(HOME)["ssid"] == HOME
        receipts = list((folder / "state/spark-shell/wifi").glob("*.json"))
        assert receipts, "no receipt was written"
        for receipt in receipts:
            assert receipt.stat().st_mode & 0o777 == 0o600 and KEY not in receipt.read_text(), receipt.name
    finally:
        native.stop()


def main():
    if (os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1" or os.geteuid() != 0
            or Path("/sys/class/dmi/id/sys_vendor").read_text().strip() != "QEMU"):
        raise SystemExit("only an explicitly disposable virtual machine")
    security = os.environ.get("SPARK_SHELL_TEST_WIFI_SECURITY", "wpa2")
    hidden = os.environ.get("SPARK_SHELL_TEST_WIFI_HIDDEN") == "1"
    transition = os.environ.get("SPARK_SHELL_TEST_WIFI_TRANSITION") == "1"
    assert security in ("open", "wpa2", "wpa3") and (security == "wpa3" or not transition)
    module = Path("/sys/module/mac80211_hwsim/parameters/radios")
    original = module.read_text().strip() if module.exists() else None
    for name in radios():
        assert (Path("/sys/class/net") / name / "device/driver").resolve().name == "mac80211_hwsim", "only simulated radios"
    if len(radios()) < 3:
        subprocess.run(["modprobe", "-r", "mac80211_hwsim"], timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run("modprobe", "mac80211_hwsim", "radios=3")
        time.sleep(1)
    live, home, station = radios()[:3]
    phys = {r: (Path("/sys/class/net") / r / "phy80211/name").read_text().strip() for r in (live, home, station)}
    processes, namespaces = [], []
    folder = Path(tempfile.mkdtemp(prefix="wifi-live-", dir="/var/tmp"))
    folder.chmod(0o700)
    made = not SOCKETS.exists()   # a service's own folder keeps its owner and mode
    kept = None if made else (SOCKETS.stat().st_uid, SOCKETS.stat().st_gid, SOCKETS.stat().st_mode & 0o7777)
    try:
        subprocess.run(["nmcli", "device", "set", station, "managed", "no"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for index, (radio, ssid) in enumerate(((live, LIVE), (home, HOME))):
            namespace = "arc3-live-%d-%d" % (os.getpid(), index)
            run("ip", "netns", "add", namespace)
            namespaces.append(namespace)
            run("iw", "phy", phys[radio], "set", "netns", "name", namespace)
            mode = security if index == 0 else "open"
            config = folder / (radio + ".conf")
            config.write_text("interface=%s\ndriver=nl80211\nssid=%s\nhw_mode=g\nchannel=%d\nignore_broadcast_ssid=%d\n"
                % (radio, ssid, 1 + 5 * index, int(hidden and index == 0)) + {
                "open": "", "wpa2": "wpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=" + KEY + "\n",
                "wpa3": "wpa=2\nwpa_key_mgmt=SAE\nieee80211w=2\nrsn_pairwise=CCMP\nsae_password=" + KEY + "\n"
                        + ("transition_disable=0x01\n" if transition else "")}[mode])
            config.chmod(0o600)
            processes.append(subprocess.Popen(["ip", "netns", "exec", namespace, "hostapd", str(config)],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(1)
        assert all(p.poll() is None for p in processes), "simulated access point failed to start"
        live_address = json.loads(subprocess.check_output(["ip", "netns", "exec", namespaces[0], "ip", "-j", "link",
                                                           "show", "dev", live]))[0]["address"].upper()
        for way in WAYS:
            exercise(folder, station, security, hidden, live_address, way)
        print(json.dumps({"status": "passed", "evidence": "simulated radios; native wpa_supplicant by its control socket, and hostapd",
            "security": security, "hidden": hidden, "transition_disable": transition,
            "checks": ["the exact access point, or a hidden network's name and security, by wpa_cli readback",
                       "the key on stdin through the live session; receipts hold none",
                       "a file that takes no changes keeps its bytes, and undo restores the saved networks",
                       "a closed file that a save would open to other accounts keeps its bytes and mode; the receipts say why",
                       "under the folder's default ACL the same service saves the network and the file stays closed",
                       "a file that takes changes saves the network with no access point and no marker, and stays closed",
                       "after a restart the service returns to the network chosen last",
                       "forget removes the network from the service and its file"]}))
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
        for namespace in reversed(namespaces):
            subprocess.run(["ip", "netns", "delete", namespace], timeout=10)
        subprocess.run(["nmcli", "device", "set", station, "managed", "yes"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if original != (module.read_text().strip() if module.exists() else None):
            subprocess.run(["modprobe", "-r", "mac80211_hwsim"], timeout=20)
            if original is not None:
                subprocess.run(["modprobe", "mac80211_hwsim", "radios=" + original], timeout=20)
        if made:
            subprocess.run(["rmdir", "--", str(SOCKETS)], timeout=10, stderr=subprocess.DEVNULL)
        elif kept is not None and SOCKETS.exists():
            os.chown(SOCKETS, kept[0], kept[1])
            os.chmod(SOCKETS, kept[2])
        subprocess.run(["rm", "-rf", "--", str(folder)], timeout=20)


if __name__ == "__main__":
    main()
