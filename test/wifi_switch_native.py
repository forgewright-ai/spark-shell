#!/usr/bin/env python3
"""A saved network connected while another is in use, on disposable simulated radios.

NetworkManager removes the old active connection mid-switch, and a readback that meets it fails: v0.183 to v0.192
answered "native readback was unavailable" at once while the switch went on (v0.192.1). Five rounds each, or
SPARK_SHELL_TEST_ROUNDS: a saved profile with the right key connects, and one with a key the network no longer takes
is said not to connect.
Run as wifi_access_points_native.py is: two AP radios and a station, in a disposable VM, as root."""
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "test"))
from wifi_access_points_native import main

ROUNDS = int(os.environ.get("SPARK_SHELL_TEST_ROUNDS", "5"))   # the race is a few milliseconds wide: more rounds to see it


def exercise(folder, station, namespace, radio):
    from wifi_profiles import Profiles, Refused, UNJOINED

    native = Profiles("nmcli", station)
    failed, read = [], native.snapshot
    def snapshot():   # counts the reads that met NetworkManager mid-switch, which v0.192.1 reads past
        try:
            return read()
        except Refused:
            failed.append(1)
            raise
    native.snapshot = snapshot
    def nm(*args):
        subprocess.run(["nmcli", "--wait", "40", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
    points = sorted(r["native"] for r in native.around() if r.get("kind") == "access-point" and r["name"] == "Arc3 duplicate AP")
    assert len(points) == 2, points
    names = {"Arc3 switch A": (points[0], "disposable-radio-key"), "Arc3 switch B": (points[1], "disposable-radio-key"),
             "Arc3 switch old key": (points[1], "a-key-the-network-no-longer-takes")}
    try:
        for name, (bssid, key) in names.items():
            # no address to wait for, no autoconnect to switch by itself: a switch is association alone
            nm("connection", "add", "type", "wifi", "ifname", station, "con-name", name, "ssid", "Arc3 duplicate AP",
               "802-11-wireless.bssid", bssid, "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", key,
               "connection.autoconnect", "no", "ipv4.method", "disabled", "ipv6.method", "disabled")
        tally, wrong, past = {}, 0, 0
        for rounds in range(ROUNDS):
            for name, want in (("Arc3 switch B", "succeeded"), ("Arc3 switch old key", UNJOINED)):
                nm("connection", "up", "Arc3 switch A")
                row = next(r for r in native.snapshot() if r["name"] == name)
                assert next(r for r in native.snapshot() if r["name"] == "Arc3 switch A")["connected"]
                started = time.monotonic()
                failed.clear()
                try:
                    got = native.act("connect", row["id"])["status"]
                except Refused as exc:
                    got = str(exc)
                said = "%s: %s" % (name, got)
                tally[said] = tally.get(said, 0) + 1
                print("round %d, %s in %.1f s%s" % (rounds + 1, said, time.monotonic() - started,
                      ", failed reads before it: %d" % len(failed) if failed else ""), flush=True)
                wrong += got != want
                past += bool(failed) and got == want
        assert not wrong, "%d of %d answers wrong: %s" % (wrong, 2 * ROUNDS, tally)
        print("ok: a saved network connected while another is in use waits for NetworkManager's switch, %d rounds each "
              "(simulated radios), %d answered right past a failed read: %s" % (ROUNDS, past, tally))
    finally:
        subprocess.run(["nmcli", "device", "disconnect", station], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        for name in names:
            subprocess.run(["nmcli", "connection", "delete", "id", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)


if __name__ == "__main__":
    from dbus.mainloop.glib import DBusGMainLoop, threads_init
    threads_init()
    DBusGMainLoop(set_as_default=True)
    main(exercise)
