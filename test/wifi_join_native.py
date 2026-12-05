#!/usr/bin/env python3
"""Create, verify, persist and undo a Wi-Fi profile on disposable radios."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_access_points_native import main


def exercise(folder, station, namespace, radio):
    from dbus.mainloop.glib import DBusGMainLoop, threads_init
    from gi.repository import GLib
    from wifi_profiles import Profiles, NM
    from wifi_session import Lifetime
    import wifi_join

    threads_init()
    DBusGMainLoop(set_as_default=True)
    subprocess.run(["ip", "netns", "exec", namespace, "ip", "address", "add", "192.0.2.1/24", "dev", radio], check=True)
    links = json.loads(subprocess.check_output(["ip", "netns", "exec", namespace, "ip", "-j", "link", "show", "dev", radio]))
    address = links[0]["address"].upper()
    dhcp = subprocess.Popen(["ip", "netns", "exec", namespace, "dnsmasq", "--no-daemon", "--port=0",
        "--interface=" + radio, "--bind-interfaces", "--dhcp-range=192.0.2.10,192.0.2.50,1h",
        "--dhcp-leasefile=" + str(folder / "leases"), "--no-resolv", "--no-hosts"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    native = Profiles("nmcli", station)
    observer = Lifetime(native, "b" * 32)
    native.observer = observer
    loop = GLib.MainLoop()
    thread = threading.Thread(target=loop.run, daemon=True)
    thread.start()
    try:
        choices = [r for r in native.around() if r["name"] == "Arc3 duplicate AP" and r["native"] == address]
        assert len(choices) == 1, "the exact simulated AP was not discovered"
        password = "" if choices[0]["security"] == "open" else "disposable-radio-key"
        paths = native.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections")
        before = set(str(p) for p in paths)
        result = wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
        assert result["status"] == "succeeded", result
        token = result["undo"]
        record = json.loads((folder / "receipts" / (token + ".json")).read_text())
        assert record["phase"] == "ready"
        assert "disposable-radio-key" not in json.dumps(record) + json.dumps(result)
        assert wifi_join.current(native)["profile"] == record["created"]["path"]
        restored = wifi_join.recover(native, folder / "receipts", token, record)
        assert restored["status"] == "succeeded", restored
        assert wifi_join.current(native)["profile"] == "/"
        after = set(str(p) for p in native.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections"))
        assert after == before, "join and undo changed an unrelated profile"
        # The short-lived CLI client sends the credential on stdin to the
        # provider-owned, continuously observed executor. Its output is public.
        from wifi_session import request
        locator = (folder / "wifi.session").read_text().strip()
        rows = request(locator, {"manager": "nmcli", "device": station, "action": "around", "target": None})
        selected, = [row for row in rows if row["native"] == address]
        def client(action, target, secret=""):
            reply = subprocess.run([sys.executable, str(REPO / "lib/wifi_profiles.py"), "nmcli", station, action, target],
                input=secret + "\n", text=True, capture_output=True, timeout=45,
                env={**os.environ, "SPARK_SHELL_WIFI_SESSION": locator})
            assert reply.returncode == 0, reply.stdout
            assert not reply.stderr
            assert "disposable-radio-key" not in reply.stdout
            return json.loads(reply.stdout)
        joined = client("join", selected["id"], password)
        assert joined["status"] == "succeeded"
        assert client("show-recovery", joined["undo"])["phase"] == "ready"
        assert client("restore", joined["undo"])["status"] == "succeeded"
        assert wifi_join.current(native)["profile"] == "/"
        for receipt in (folder / "state/spark-shell/wifi").glob("*.json"):
            assert receipt.stat().st_mode & 0o777 == 0o600
            assert "disposable-radio-key" not in receipt.read_text()
        # The page's rows on a saved profile, through the same client: disconnect takes the radio off it and leaves it
        # saved, connect brings it back, forget removes it. v0.179 to v0.183 failed the disconnect: the active
        # connection went on as its property read gave it, a variant, where NetworkManager takes an object path.
        client("join", selected["id"], password)
        def saved():
            return [row for row in request(locator, {"manager": "nmcli", "device": station, "action": "list", "target": None})
                    if row["path"] not in before]
        def left():
            deadline = time.monotonic() + 10
            while wifi_join.current(native)["active"] != "/":
                assert time.monotonic() < deadline, "the radio did not leave the network"
                time.sleep(.1)
        held, = saved()
        assert held["connected"], held
        assert client("disconnect", held["id"]) == {"status": "succeeded", "receipt": "selected Wi-Fi profile disconnected"}
        left()
        held, = saved()
        assert not held["connected"], held
        assert client("connect", held["id"]) == {"status": "succeeded", "receipt": "selected Wi-Fi profile connected"}
        back = wifi_join.current(native)
        assert back["profile"] == held["path"] and back["state"] == 2, back
        held, = saved()
        assert client("forget", held["id"]) == {"status": "succeeded", "receipt": "selected Wi-Fi profile removed"}
        left()
        assert not saved()
        assert set(str(p) for p in native.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections")) == before
        # Reopen durable receipts after interruption at both native boundaries.
        for boundary in ("activated", "persisted"):
            files = set((folder / "receipts").glob("*.json"))
            actual_call, actual_wait = native.call, wifi_join.wait_for
            def interrupted_call(path, interface, method, *args):
                result = actual_call(path, interface, method, *args)
                if boundary == "persisted" and method == "Update2":
                    raise SystemExit(77)
                return result
            def interrupted_wait(adapter, path, access_point=None, activation=None):
                result = actual_wait(adapter, path, access_point, activation)
                if boundary == "activated" and access_point:
                    raise SystemExit(77)
                return result
            try:
                with patch.object(native, "call", interrupted_call), patch.object(wifi_join, "wait_for", interrupted_wait):
                    wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
            except SystemExit as exc:
                assert exc.code == 77
            else:
                raise AssertionError("the native commit interruption did not occur")
            pending, = set((folder / "receipts").glob("*.json")) - files
            record = json.loads(pending.read_text())
            assert record["phase"] == ("connecting" if boundary == "activated" else "persisting")
            wifi_join.recover(native, folder / "receipts", pending.stem, record)
            assert wifi_join.current(native)["profile"] == "/"
        from wifi_profiles import Refused
        wrong_check = None
        if choices[0]["security"] != "open":
            # A wrong key. NetworkManager reads the new profile's key (one revision), the network turns it down
            # and NetworkManager gives the activation up: after the handshake's 4 seconds on WPA2, after its own
            # 25 on WPA3. The join says so and takes its profile back.
            def turned(back):
                """A join with a wrong key. BACK: a network was in use before, and the answer says it is again."""
                started = time.monotonic()
                try:
                    wifi_join.connect(native, folder / "receipts", choices[0]["id"], "wrong-disposable-key")
                except Refused as exc:
                    told = "the network did not accept the connection (check its password)"
                    assert (exc.status, str(exc)) == ("failed", told + ("; the previous connection was restored" if back else "")), \
                        (exc.status, str(exc))
                else:
                    raise AssertionError("a wrong key joined the network")
                return time.monotonic() - started
            profiles = lambda: set(str(p) for p in native.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections"))
            took = turned(False)
            assert took < (12 if choices[0]["security"] == "wpa2" else 31), "a wrong key took %.1f s" % took
            assert wifi_join.current(native)["profile"] == "/"
            assert profiles() == before, "a join with a wrong key left its profile"
            # The same from a network in use. NetworkManager goes back to it by itself, which advances its revision.
            used = wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
            used_path = json.loads((folder / "receipts" / (used["undo"] + ".json")).read_text())["created"]["path"]
            turned(True)
            back = wifi_join.current(native)
            assert back["profile"] == used_path and back["state"] == 2, back
            assert profiles() == before | {used_path}, "a join with a wrong key left its profile beside the one in use"
            # A saved network whose key the network no longer takes, as after a router's password changed: connect
            # says so when NetworkManager gives the network up.
            def idle():
                deadline = time.monotonic() + 10
                while wifi_join.current(native)["active"] != "/":
                    assert time.monotonic() < deadline, "the activation did not end"
                    time.sleep(.1)
            public = native.call(used_path, wifi_join.SETTINGS, "GetSettings")
            public["802-11-wireless-security"]["psk"] = "changed-disposable-key"
            native.call(used_path, wifi_join.SETTINGS, "Update2", public, native.dbus.UInt32(1),
                        native.dbus.Dictionary({}, signature="sv"))
            native.call(wifi_join.ROOT, NM, "DeactivateConnection", native.dbus.ObjectPath(back["active"]))
            idle()
            saved, = [r for r in native.snapshot() if r["path"] == used_path]
            started = time.monotonic()
            try:
                native.act("connect", saved["id"])
            except Refused as exc:
                assert (exc.status, str(exc)) == ("failed", "the selected network did not connect (a changed password, or out of reach?)"), (exc.status, str(exc))
            else:
                raise AssertionError("a saved network with a changed key connected")
            stale = time.monotonic() - started
            assert stale < (12 if choices[0]["security"] == "wpa2" else 31), "a changed key took %.1f s" % stale
            # This fixture created the profile in use as well.
            native.call(used_path, wifi_join.SETTINGS, "Delete")
            idle()
            assert profiles() == before
            wrong_check = ("a wrong key told in %.0f s, its profile taken back, also from a network in use; "
                           "a saved network with a changed key told in %.0f s" % (took, stale))
        if choices[0]["security"] == "wpa2":
            # Restoring a protected previous connection advances its native
            # revision. Resume after that native commit without reactivating
            # or rewriting the now-active previous profile.
            previous = wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
            previous_record = json.loads((folder / "receipts" / (previous["undo"] + ".json")).read_text())
            previous_path = previous_record["created"]["path"]
            joined = wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
            pending = folder / "receipts" / (joined["undo"] + ".json")
            record = json.loads(pending.read_text())
            actual_call = native.call
            def interrupted_restore(path, interface, method, *args):
                result = actual_call(path, interface, method, *args)
                if method == "ActivateConnection" and str(args[0]) == previous_path:
                    raise SystemExit(77)
                return result
            try:
                with patch.object(native, "call", interrupted_restore):
                    wifi_join.recover(native, folder / "receipts", pending.stem, record)
            except SystemExit as exc:
                assert exc.code == 77
            else:
                raise AssertionError("the previous connection restoration was not interrupted")
            previous_active = wifi_join.wait_for(native, previous_path, choices[0]["path"])
            previous_observed = wifi_join.profile(native, previous_path)
            assert previous_observed["version"] > record["previous"]["version"]
            wifi_join.recover(native, folder / "receipts", pending.stem, wifi_join.load(folder / "receipts", pending.stem))
            assert wifi_join.current(native) == previous_active
            assert wifi_join.profile(native, previous_path) == previous_observed
            # This fixture created the previous profile as well.
            native.call(previous_path, wifi_join.SETTINGS, "Delete")
            deadline = time.monotonic() + 10
            while wifi_join.current(native)["active"] != "/":
                assert time.monotonic() < deadline, "the deleted profile's activation did not end"
                time.sleep(.1)
        from wifi_profiles import Refused
        if choices[0]["security"] == "open":
            result = wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
            token = result["undo"]
            record = json.loads((folder / "receipts" / (token + ".json")).read_text())
            path = record["created"]["path"]
            # Another native client disconnects and then reactivates exactly
            # the same open profile. Its settings revision does not change.
            native.call(wifi_join.ROOT, NM, "DeactivateConnection", native.dbus.ObjectPath(record["activation"]))
            native.call(wifi_join.ROOT, NM, "ActivateConnection", native.dbus.ObjectPath(path),
                        native.dbus.ObjectPath(native.device_path), native.dbus.ObjectPath(choices[0]["path"]))
            external = wifi_join.wait_for(native, path, choices[0]["path"])
            assert external["active"] != record["activation"]
            assert wifi_join.profile(native, path) == record["created"]
            try:
                wifi_join.recover(native, folder / "receipts", token, record)
            except Refused as exc:
                assert exc.status == "unconfirmed"
            else:
                raise AssertionError("another client's open activation was undone")
            assert wifi_join.current(native) == external
            external_check = "another client's open-profile reactivation preserved"
        else:
            # A native secret-only edit increments VersionId without changing the
            # public profile. It must never be adopted as our persistence operation.
            actual_call = native.call
            edited = []
            def concurrent(path, interface, method, *args):
                if method == "Update2" and not edited:
                    public = actual_call(path, wifi_join.SETTINGS, "GetSettings")
                    public["802-11-wireless-security"]["psk"] = "different-disposable-key"
                    actual_call(path, interface, method, public, native.dbus.UInt32(1),
                                native.dbus.Dictionary({}, signature="sv"))
                    edited.append(str(path))
                return actual_call(path, interface, method, *args)
            from wifi_profiles import Refused
            try:
                with patch.object(native, "call", concurrent):
                    wifi_join.connect(native, folder / "receipts", choices[0]["id"], password)
            except Refused as exc:
                assert exc.status == "unconfirmed"
            else:
                raise AssertionError("a native secret-only edit was adopted")
            assert len(edited) == 1
            assert not bool(native.get(edited[0], wifi_join.SETTINGS, "Unsaved"))
            assert wifi_join.current(native)["profile"] == edited[0]
            external_check = "native secret-only edit preserved"
        print(json.dumps({"status": "passed", "evidence": "simulated radio; native NetworkManager and DHCP", "security": choices[0]["security"],
            "checks": ["exact AP activation with duplicate SSIDs", "verified persistence", "credential-free receipt",
                       "verified disconnect and created-profile removal", "unrelated native profiles preserved",
                       "CLI credential stdin and observed session join/recovery",
                       "a saved profile disconnected, connected again and removed through the session's client",
                       "durable recovery after activation and persistence interruption", external_check]
                      + ([wrong_check] if wrong_check else [])}))
        if choices[0]["security"] == "wpa2":
            print(json.dumps({"status": "passed", "evidence": "simulated WPA2 radio; native NetworkManager",
                "check": "resume interrupted protected-previous restoration without further activation or settings changes"}))
    finally:
        # Remove only profiles whose UUID this disposable proof created, even
        # when an assertion stopped before the normal guarded-undo check.
        identifiers = {json.loads(p.read_text())["uuid"] for p in (folder / "receipts").glob("*.json")}
        identifiers.update(json.loads(p.read_text())["uuid"] for p in (folder / "state/spark-shell/wifi").glob("*.json"))
        for path in native.call("/org/freedesktop/NetworkManager/Settings", NM + ".Settings", "ListConnections"):
            public = native.call(path, wifi_join.SETTINGS, "GetSettings")
            if public["connection"]["uuid"] in identifiers:
                native.call(path, wifi_join.SETTINGS, "Delete")
        observer.close()
        loop.quit()
        thread.join(timeout=2)
        dhcp.terminate()
        dhcp.wait(timeout=5)


if __name__ == "__main__":
    from dbus.mainloop.glib import DBusGMainLoop, threads_init
    threads_init()
    DBusGMainLoop(set_as_default=True)
    main(exercise)
