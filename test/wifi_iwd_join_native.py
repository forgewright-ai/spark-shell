#!/usr/bin/env python3
"""iwd joins on disposable mac80211_hwsim radios, with iwd's own agent requests.

Two hostapd access points: the station's saved open home network and the one
it joins. iwd manages only the station, from private configuration and state
folders. For an explicitly disposable VM, as root.
"""
import dbus
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
IWD = "net.connman.iwd"
KEY = "disposable-radio-key"


def run(*args):
    subprocess.run(args, check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def radios():
    return sorted(p.parent.name for p in Path("/sys/class/net").glob("*/phy80211"))


def until(read, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            value = read()
            if value:
                return value
        except Exception:
            pass
        time.sleep(.1)
    raise AssertionError("the native iwd fixture did not reach its expected state")


def main():
    if (os.environ.get("SPARK_SHELL_DISPOSABLE_VM") != "1" or os.geteuid() != 0
            or Path("/sys/class/dmi/id/sys_vendor").read_text().strip() != "QEMU"):
        raise SystemExit("only an explicitly disposable virtual machine")
    security = os.environ.get("SPARK_SHELL_TEST_WIFI_SECURITY", "wpa2")
    hidden = os.environ.get("SPARK_SHELL_TEST_WIFI_HIDDEN") == "1"
    assert security in ("open", "wpa2", "wpa3")
    assert not (hidden and security == "wpa3"), "spark-shell refuses a hidden WPA3 join under iwd, which cannot confirm it"
    bus = dbus.SystemBus()
    assert not bus.name_has_owner(IWD), "iwd already runs on this machine"
    original = Path("/sys/module/mac80211_hwsim/parameters/radios").read_text().strip()
    for name in radios():
        assert (Path("/sys/class/net") / name / "device/driver").resolve().name == "mac80211_hwsim", "only simulated radios"
    if len(radios()) < 3:
        run("modprobe", "-r", "mac80211_hwsim")
        run("modprobe", "mac80211_hwsim", "radios=3")
        time.sleep(1)
    join, home, station = radios()[:3]
    phys = {r: (Path("/sys/class/net") / r / "phy80211/name").read_text().strip() for r in (join, home, station)}
    processes, namespaces = [], []
    folder = Path(tempfile.mkdtemp(prefix="wifi-iwd-join-", dir="/var/tmp"))
    try:
        subprocess.run(["nmcli", "device", "set", station, "managed", "no"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for index, (radio, ssid) in enumerate(((join, "Arc3 join"), (home, "Arc3 home"))):
            namespace = "arc3-iwd-%d-%d" % (os.getpid(), index)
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
        for name in ("config", "state"):
            (folder / name).mkdir(mode=0o700)
        (folder / "config/main.conf").write_text("[General]\nAddressRandomization=disabled\nEnableNetworkConfiguration=false\n")
        (folder / "state/Arc3 home.open").write_text("[Settings]\nAutoConnect=true\n")
        daemon = subprocess.Popen(["/usr/libexec/iwd", "--interfaces", station], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  env={**os.environ, "CONFIGURATION_DIRECTORY": str(folder / "config"),
                                       "STATE_DIRECTORY": str(folder / "state")})
        processes.append(daemon)
        until(lambda: bus.name_has_owner(IWD))
        exercise(bus, folder, station, security, hidden)
        assert daemon.poll() is None, "iwd stopped during the proof"
        print(json.dumps({"status": "passed", "evidence": "simulated radios; native iwd and hostapd",
            "security": security, "hidden": hidden,
            "checks": ["one agent answer for the selected network only", "iwd saved the joined network",
                       "credential-free receipt", "undo forgets only the joined profile and reconnects home",
                       "a wrong password saves nothing and restores home",
                       "a profile recreated by another client is preserved",
                       "CLI credential stdin through the observed session's own agent"]}))
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        for namespace in reversed(namespaces):
            subprocess.run(["ip", "netns", "delete", namespace], timeout=10)
        subprocess.run(["nmcli", "device", "set", station, "managed", "yes"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if original != Path("/sys/module/mac80211_hwsim/parameters/radios").read_text().strip():
            subprocess.run(["modprobe", "-r", "mac80211_hwsim"], timeout=20)
            subprocess.run(["modprobe", "mac80211_hwsim", "radios=" + original], timeout=20)
        subprocess.run(["rm", "-rf", "--", str(folder)], timeout=20)


def exercise(bus, folder, station, security, hidden):
    from gi.repository import GLib
    from wifi_profiles import Profiles, Refused
    from wifi_session import Executor, Lifetime, request
    import wifi_iwd
    import wifi_join

    native = Profiles("iwctl", station)
    # As in the session: a blocking call would hold the bus connection, and
    # iwd's passphrase request to this connection's agent would wait it out.
    executor = Executor(native, Lifetime(native, "d" * 32))
    native.call = executor.call
    executor.selection_required = False
    loop = GLib.MainLoop()
    threading.Thread(target=loop.run, daemon=True).start()
    receipts = folder / "receipts"
    password = "" if security == "open" else KEY
    kind = "open" if security == "open" else "psk"
    saved_file = folder / "state" / ("Arc3 join." + kind)
    request_hidden = {"name": "Arc3 join", "security": security} if hidden else None
    owner = str(bus.get_name_owner(IWD))

    def scan():
        try:
            native.call(native.device_path, IWD + ".Station", "Scan")
        except Refused:
            pass  # iwd may already be scanning

    def home_connected():
        values = wifi_iwd.objects(native)
        state, network = wifi_iwd.station(values, native.device_path)
        found = wifi_iwd.network_of(values, network) if network != "/" else None
        return found is not None and found["name"] == "Arc3 home"

    def target():
        native.iwd_device()
        for attempt in range(150):
            if attempt % 25 == 0:
                scan()
            try:
                if hidden:
                    # iwd joins a hidden network only after a scan has seen it.
                    if native.call(native.device_path, IWD + ".Station", "GetHiddenAccessPoints"):
                        return native.interface()["id"]
                    continue
                rows = [r for r in native.around() if r["name"] == "Arc3 join" and r["security"] == kind and r["mutable"]]
                if len(rows) == 1:
                    return rows[0]["id"]
            except Refused:
                pass
            time.sleep(.2)
        raise AssertionError("the simulated access point was not discovered")

    try:
        native.iwd_device()
        until(home_connected, 40)
        # 1. A wrong password saves nothing and restores home. First: after a
        # successful SAE join, iwd's PMKSA cache can skip the password check.
        if security != "open":
            try:
                wifi_join.connect(native, receipts, target(), "wrong-radio-key", request_hidden)
            except Refused as exc:
                assert (exc.status, str(exc)) == ("failed", "the network did not accept the connection (check its password)"
                                                  "; the previous connection was restored"), (exc.status, str(exc))
            else:
                raise AssertionError("a wrong password joined")
            assert not saved_file.exists()
            until(home_connected)
        # 2. Join, check iwd saved it, undo forgets it and reconnects home.
        result = wifi_join.connect(native, receipts, target(), password, request_hidden)
        assert result["status"] == "succeeded", result
        record = json.loads((receipts / (result["undo"] + ".json")).read_text())
        assert record["phase"] == "ready" and KEY not in json.dumps(record)
        assert saved_file.exists(), "iwd did not save the joined network"
        assert wifi_join.recover(native, receipts, result["undo"], record)["status"] == "succeeded"
        assert not saved_file.exists() and (folder / "state/Arc3 home.open").exists()
        until(home_connected)
        # 3. Another client forgets and recreates the profile; undo keeps it.
        result = wifi_join.connect(native, receipts, target(), password, request_hidden)
        record = wifi_join.load(receipts, result["undo"])
        content = saved_file.read_text()
        dbus.Interface(bus.get_object(owner, record["created"]), IWD + ".KnownNetwork").Forget()
        until(lambda: not saved_file.exists())
        saved_file.write_text(content)
        saved_file.chmod(0o600)
        # Undo honors what iwd reported before it began: a remove and add, or
        # one update when iwd's file watch saw only the replaced file.
        until(lambda: native.observer.version(record["created"]) != tuple(record["lifetime"])
              or native.observer.updated(record["created"]) != record["updates"])
        until(lambda: record["created"] in wifi_iwd.known(wifi_iwd.objects(native)))
        try:
            wifi_join.recover(native, receipts, result["undo"], record)
        except Refused as exc:
            assert exc.status == "unconfirmed"
        else:
            raise AssertionError("recovery claimed a profile recreated by another client")
        assert saved_file.exists()
        dbus.Interface(bus.get_object(owner, record["created"]), IWD + ".KnownNetwork").Forget()
        until(lambda: not saved_file.exists())
        until(home_connected, 40)
        # 4. The CLI sends the credential on stdin; the session's agent answers.
        session = subprocess.Popen([sys.executable, str(REPO / "lib/wifi_session.py"), "iwctl", station,
                                    str(folder), str(os.getpid())], stdout=subprocess.DEVNULL,
                                   stderr=open(folder / "session.err", "w"),
                                   env={**os.environ, "XDG_STATE_HOME": str(folder / "session-state")})
        try:
            until(lambda: (folder / "wifi.session").exists())
            locator = (folder / "wifi.session").read_text().strip()
            def chosen():
                rows = request(locator, {"manager": "iwctl", "device": station,
                                         "action": "interface" if hidden else "around", "target": None})
                if hidden:
                    return rows if isinstance(rows, dict) and "id" in rows else None
                found = [r for r in rows if isinstance(r, dict) and r.get("name") == "Arc3 join" and r.get("mutable")] \
                    if isinstance(rows, list) else []
                return found[0] if len(found) == 1 else None
            row = until(chosen, 30)
            def client(action, ref, secret=""):
                args = [sys.executable, str(REPO / "lib/wifi_profiles.py"), "iwctl", station, action, ref]
                if action == "hidden":
                    args += ["--ssid=Arc3 join", "--security", security]
                reply = subprocess.run(args, input=secret + "\n", text=True, capture_output=True, timeout=60,
                                       env={**os.environ, "SPARK_SHELL_WIFI_SESSION": locator})
                assert reply.returncode == 0 and not reply.stderr and KEY not in reply.stdout, (
                    action, reply.stdout, reply.stderr[-2000:], (folder / "session.err").read_text()[-3000:])
                return json.loads(reply.stdout)
            done = client("hidden" if hidden else "join", row["id"], password)
            assert done["status"] == "succeeded" and saved_file.exists()
            assert client("show-recovery", done["undo"])["phase"] == "ready"
            assert client("restore", done["undo"])["status"] == "succeeded"
            assert not saved_file.exists()
            until(home_connected)
            for receipt in (folder / "session-state/spark-shell/wifi").glob("*.json"):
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
