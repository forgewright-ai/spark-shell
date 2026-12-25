#!/usr/bin/env python3
"""Saved profile identity and native readback without radios or credentials."""
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wifi_profiles", REPO / "lib/wifi_profiles.py")
wifi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wifi)
sys.path.insert(0, str(REPO / "test"))
import provider_acceptance
from display_test import Provider


class Read(str):
    """A text or a path as a property read gives it: dbus-python marks it a variant and, sent on, sends it as one."""
    variant_level = 1


class Clock:
    """The module's time, its sleeps passed at once: a wait of NetworkManager's 25 seconds in no time."""
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class NativeFixture(wifi.Profiles):
    def __init__(self, manager):
        self.manager, self.device = manager, "wlan0"
        self.service = {"nmcli": wifi.NM, "wpa_cli": wifi.WPA, "iwctl": wifi.IWD}[manager]
        self.bus_id = "a" * 32
        self.owner, self.current_owner = ":1.7", ":1.7"
        self.bus = SimpleNamespace(get_name_owner=lambda _: self.current_owner)
        self.dbus = SimpleNamespace(ObjectPath=str, Dictionary=lambda value, **_: dict(value))
        self.device_path = "/device/1"
        self.entries = [{"path": "/device/1/Networks/" + str(i), "uuid": "uuid-" + str(i),
                         "name": "Cafe", "ssid": b"Cafe", "bssid": "any"} for i in range(2)]
        self.active, self.mutations = "", []
        self.unreadable, self.noop, self.scans = False, False, 0

    def get(self, path, interface, name):
        if self.unreadable:
            raise wifi.Refused("unreadable", "unconfirmed")
        value = {"PermHwAddress": "00:11:22:33:44:55", "ActiveConnection": "/active" if self.active else "/",
                 "Connection": self.active, "State": "completed" if self.manager == "wpa_cli" else 2,
                 "Networks": [e["path"] for e in self.entries], "CurrentNetwork": self.active or "/",
                 "LastScan": self.scans, "Scanning": False}[name]
        return Read(value) if isinstance(value, str) else value

    def call(self, path, interface, method, *args):
        if self.unreadable:
            raise wifi.Refused("unreadable", "unconfirmed")
        if any(getattr(arg, "variant_level", 0) for arg in args):
            # the service's own answer to a value sent on as a property read gave it (NetworkManager 1.52: "Type of
            # message, (v), does not match expected type (o)")
            raise wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed",
                               "org.freedesktop.DBus.Error.InvalidArgs")
        if method in ("GetDeviceByIpIface", "GetInterface"):
            return self.device_path
        if method == "ListConnections":
            return [e["path"] for e in self.entries]
        if method == "GetSettings":
            entry = next(e for e in self.entries if e["path"] == path)
            return {"connection": {"uuid": entry["uuid"], "id": entry["name"], "type": "802-11-wireless"},
                    "802-11-wireless": {"ssid": entry["ssid"]},
                    "802-11-wireless-security": {"key-mgmt": "wpa-eap"}}
        if method == "GetManagedObjects":
            result = {self.device_path: {wifi.IWD + ".Device": {"Name": self.device, "Address": "00:11:22:33:44:55"},
                wifi.IWD + ".Station": {"State": "connected" if self.active else "disconnected", "ConnectedNetwork": self.active + "/visible"}}}
            for entry in self.entries:
                result[entry["path"]] = {wifi.IWD + ".KnownNetwork": {"Name": entry["name"], "Type": "psk"}}
                result[entry["path"] + "/visible"] = {wifi.IWD + ".Network": {
                    "KnownNetwork": entry["path"], "Device": self.device_path}}
            return result
        if method == "ListNetworks":
            # wpa_supplicant's blocks as its control socket lists them: the public columns.
            return [{"id": e["path"].rsplit("/", 1)[1], "ssid_hex": e["ssid"].hex(), "name": e["name"], "bssid": e["bssid"],
                     "enabled": True, "current": e["path"] == self.active, "paused": False} for e in self.entries]
        if method == "GetNetwork" and args[1:] == ("key_mgmt",):
            # A block's way in, as public as its name. No other field of a block is read for a list.
            return "WPA-PSK"
        if method in ("RequestScan", "Scan"):
            # An open page's scan, over at once. It changes no profile.
            self.scans += 1
            return True
        self.mutations.append((path, interface, method, args))
        if self.noop:
            return
        if method in ("Delete", "Forget", "RemoveNetwork"):
            chosen = args[0] if method == "RemoveNetwork" else path
            self.entries = [e for e in self.entries if e["path"] != chosen]
        elif method in ("ActivateConnection", "SelectNetwork", "Connect"):
            self.active = path.removesuffix("/visible") if method == "Connect" else args[0]
        elif method in ("DeactivateConnection", "Disconnect"):
            self.active = ""
        else:
            raise AssertionError("unexpected native operation: " + method)


class RadioFixture(NativeFixture):
    def __init__(self):
        super().__init__("nmcli")
        self.points = {"/ap/" + str(i): {"Ssid": ssid, "HwAddress": "02:00:00:00:00:0" + str(i),
            "Flags": 1, "WpaFlags": 0, "RsnFlags": 0x100, "Mode": 2, "Strength": 70}
            for i, ssid in enumerate((b"Cafe", b"Cafe", b"cafe"))}
        self.ap = "/"

    def get(self, path, interface, name):
        if name == "ActiveAccessPoint":
            return self.ap
        if name == "State" and interface == wifi.NM + ".Device":
            return 100 if self.active else 30
        return super().get(path, interface, name)

    def call(self, path, interface, method, *args):
        if method == "GetAllAccessPoints":
            return list(self.points)
        if method == "GetAll" and args == (wifi.NM + ".AccessPoint",):
            return self.points[path].copy()
        return super().call(path, interface, method, *args)


class Pace(unittest.TestCase):
    """The watcher's pause: a scan under way ends it after a second, so its results show as the scan ends."""
    SCRIPT = r"""
TMP=$1/watch; mkdir -p "$TMP"; PROVIDE_SECTIONS=''; SPARK_SHELL_PROVIDE_POLL=${POLL:-}
. "$REPO/src/mcp.sh"
sleep() { printf '%s ' "$1"; }
provide_wait "$2" "$3"
"""

    def pauses(self, section, seconds, poll="", main=None, own=None):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "watch").mkdir()
            if main is not None:
                (Path(folder) / "wifi.points").write_text(json.dumps(main))
            if own is not None:
                (Path(folder) / "watch/wifi.points").write_text(json.dumps(own))
            got = subprocess.run(["sh", "-c", self.SCRIPT, "pace", folder, section, str(seconds)], text=True, capture_output=True,
                                 cwd=folder, env={"PATH": os.environ["PATH"], "REPO": str(REPO), "POLL": poll}, timeout=20)
            self.assertEqual(got.returncode, 0, got.stderr)
            return got.stdout.split()

    def test_a_scan_under_way_ends_the_pause_after_a_second(self):
        looking, listed = [{"kind": "looking"}], [{"kind": "access-point", "name": "cafe"}]
        self.assertEqual(self.pauses("wifi", 5, main=listed), ["1"] * 5, "no scan: the whole pause, a second at a time")
        self.assertEqual(self.pauses("wifi", 5), ["1"] * 5, "nothing read yet: the whole pause")
        self.assertEqual(self.pauses("wifi", 5, main=looking), ["1"], "the page's own read saw the scan start")
        self.assertEqual(self.pauses("wifi", 5, own=looking), ["1"], "this watcher's last look saw it")
        self.assertEqual(self.pauses("wifi", 5, main=looking, own=listed), ["1"] * 5,
                         "the watcher's own look is the later one: a page not read again never keeps it hurried")
        self.assertEqual(self.pauses("wired", 3, main=looking), ["3"], "another section's pause is its own")
        self.assertEqual(self.pauses("wifi", ".1", poll=".1", main=looking), [".1"], "a set pause is kept as set")


class Rows(unittest.TestCase):
    """The Wi-Fi page's rows from what a manager reports: one row a network."""
    SCRIPT = r"""
TMP=$1; REPO=$2
PANEL_DOT=@; PANEL_RING=o; PANEL_TICK=v
SCRUB_JQ='gsub("[\u0000-\u0008\u000b-\u001f\u007f-\u009f]"; "")'
scrub_text() { cat; }
PANEL_FACTS=${4:-}
tl() { _t=$1; shift; if [ $# -eq 0 ]; then printf '%s' "$_t"; else printf "$_t" "$@"; fi; }   # lang.sh's tl, in English
wifi_tool() { echo nmcli; }
wifi_if() { echo wlan0; }
wifi_radio() { echo on; }
wifi_radio_way() { echo nmcli; }
tln() { _n=$1; _o=$2; _m=$3; shift 3; if [ "$_n" = 1 ]; then printf "$_o" "$_n" "$@"; else printf "$_m" "$_n" "$@"; fi; }   # lang.sh's tln, in English
bar_addr() { :; }
lang_json() { echo "{}" > "$TMP/lang.json"; echo "$TMP/lang.json"; }
wifi_interface() { echo '{}'; }
bar_wireless() { echo wlan0; }   # an adapter is here: without one the page is the fact "no adapter"
wifi_profiles() { cat "$TMP/saved.json"; }
wifi_access_points() { cat "$TMP/around.json"; }
. "$REPO/src/sections.sh"
panel_rows_wifi wifi "${3:-}" | sed "/	network-settings /d"   # the switch first, then the networks; the ip address row is network_controls_test's
"""

    def lines(self, saved, around, full="", facts=""):
        """The page's lines split at their tabs, for SAVED profiles and the access points AROUND; FACTS as home's page reads them."""
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "saved.json").write_text(json.dumps(saved))
            (Path(folder) / "around.json").write_text(json.dumps(around))
            got = subprocess.run(["sh", "-c", self.SCRIPT, "rows", folder, str(REPO), full, facts], text=True, capture_output=True,
                                 cwd=folder, env={"PATH": os.environ["PATH"]}, timeout=20)
        self.assertEqual((got.returncode, got.stderr), (0, ""))
        return [line.split("\t") for line in got.stdout.splitlines()]

    def rows(self, saved, around, full=""):
        """The page's lines as (text, action, column) for SAVED profiles and the access points AROUND."""
        lines = self.lines(saved, around, full)   # the first is the wi-fi switch
        return [(line[1], line[2], (line[3:] or [""])[0].split("|")[1] if len(line) > 3 and "|" in line[3] else "") for line in lines[1:]]

    @staticmethod
    def point(name, security, strength, address, raw=None, **more):
        raw = name.encode() if raw is None else raw
        return {"kind": "access-point", "id": "wifi-ap:" + address, "native": address, "name": raw.decode("utf-8", "replace"),
                "ssid_hex": raw.hex(), "security": security, "security_modes": [security] if security in ("open", "wpa2", "wpa3", "psk") else [],
                "strength": strength, "connected": False, "mutable": security in ("open", "wpa2", "wpa3", "psk"), **more}

    @staticmethod
    def profile(name, modes, **more):
        return {"id": "wifi:" + name, "name": name, "ssid_hex": name.encode().hex(), "security": "native profile",
                "connected": False, "mutable": True, "modes": modes, **more}

    def test_an_access_point_that_tells_no_name_is_no_row(self):
        # A hidden network sends no name, or its length in zero bytes. The first rows showed the second as a row
        # with no words that a click tried to join. It is joined by name, from "join a hidden network".
        around = [self.point("Cafe", "wpa2", 80, "AA"), self.point("", "wpa2", 99, "BB"), self.point("", "wpa2", 98, "CC", raw=bytes(6)),
                  self.point("", "open", 97, "DD", raw=bytes(1))]
        self.assertEqual(self.rows([], around), [("Cafe 80%", "connect wifi-ap:AA", "")])
        many = around + [self.point(name, "wpa2", 50, name) for name in ("b", "c", "d")]
        self.assertEqual([row[0] for row in self.rows([], many)], ["Cafe 80%", "b 50%", "c 50%", "1 more"])

    def test_a_network_of_a_saved_name_and_another_security_is_another_network(self):
        # The first rows dropped every access point named as a saved profile: an open Cafe beside a saved
        # protected one was on no row, and could not be joined.
        saved = [self.profile("Cafe", ["wpa2"])]
        open_cafe, kept = ("Cafe 80%", "connect wifi-ap:AA", ""), "Cafe v saved"
        self.assertEqual(self.rows(saved, [self.point("Cafe", "open", 80, "AA")]),
                         [open_cafe, (kept, "connect wifi:Cafe", "not in reach"), ("forget Cafe", "forget wifi:Cafe", "")])
        # Its own access point in reach too: the saved one first, by its profile, and the open one still to join.
        self.assertEqual(self.rows(saved, [self.point("Cafe", "open", 80, "AA"), self.point("Cafe", "wpa2", 40, "BB")]),
                         [("Cafe 40% v saved", "connect wifi:Cafe", ""), ("forget Cafe", "forget wifi:Cafe", ""), open_cafe])
        # An access point that offers both ways is the profile's, whichever of them the profile uses.
        both = self.point("Cafe", "wpa3", 60, "CC", security_modes=["wpa2", "wpa3"])
        for modes in (["wpa2"], ["wpa3"], ["wpa2", "enterprise"]):
            with self.subTest(modes=modes):
                self.assertEqual([row[0] for row in self.rows([self.profile("Cafe", modes)], [both])], ["Cafe 60% v saved", "forget Cafe"])

    def test_where_the_kind_is_not_told_a_saved_name_stands_for_every_access_point_of_it(self):
        around = [self.point("Cafe", "open", 80, "AA"), self.point("Cafe", "wpa2", 40, "BB")]
        self.assertEqual([row[0] for row in self.rows([self.profile("Cafe", None)], around)], ["Cafe 80% v saved", "forget Cafe"])
        # Security this code cannot name (WEP, WPA1 alone) may still be the profile's: never a second row for it.
        old = [self.point("Cafe", "unsupported", 80, "AA", mutable=False)]
        self.assertEqual([row[0] for row in self.rows([self.profile("Cafe", ["wpa2"])], old)], ["Cafe 80% v saved", "forget Cafe"])


    def test_the_signal_is_a_plain_value_and_home_s_page_reads_it_apart_from_the_name(self):
        # The page drew a staircase of blocks after a name; the dialog now draws the bar's Wi-Fi icon from a number.
        # The panel's list and the model's brief keep the number in words; home's page gets the name alone and the
        # number as a sixth field after the row's key, which provide_rows turns into the row's "signal"; a seventh, lock,
        # where a password guards a network it can join.
        saved, around = [self.profile("Home", ["wpa2"])], [self.point("Home", "wpa2", 71, "AA"), self.point("Cafe", "open", 30, "BB"),
                                                            self.point("Corp", "enterprise", 55, "CC", mutable=False)]
        self.assertEqual([row[0] for row in self.rows(saved, around)], ["Home 71% v saved", "forget Home", "Corp 55%", "Cafe 30%"])
        home = {line[1]: line[3:] for line in self.lines(saved, around, facts="1")[1:]}
        self.assertEqual(home, {"Home v saved": ["|||||71|lock"], "forget Home": [], "Corp": ["|wpa enterprise|||near-" + "wifi-ap:CC"[-12:] + "|55"],
                                "Cafe": ["|||||30"]})
        for extras in ("|||||71", "|open||||30"):
            self.assertEqual(len(extras.split("|")), 6, "GROUP|COLUMN|DATE|SUFFIX|KEY|SIGNAL")

    def test_a_sixth_field_leaves_the_row_s_key_and_id_as_they_were(self):
        import subprocess
        script = r"""
. "$1/src/rows.sh"
US=$(printf '\037'); PANEL_DOT=@; PANEL_RING=o; PANEL_TICK=v; PANEL_CROSS=x; PANEL_GO='>'
provide_row_line wifi - Corp show '|enterprise|||near-abc|55'
provide_row_line wifi - Corp show '|enterprise|||near-abc'
"""
        got = subprocess.run(["sh", "-c", script, "line", str(REPO)], text=True, capture_output=True, env={"PATH": os.environ["PATH"]}, timeout=20)
        self.assertEqual((got.returncode, got.stderr), (0, ""))
        ids = [line.split("\x1f")[0] for line in got.stdout.splitlines()]
        self.assertEqual(ids, ["wifi:row:near-abc", "wifi:row:near-abc"])


class AccessPoints(unittest.TestCase):
    def test_a_network_that_cannot_be_joined_here_says_why_in_a_word(self):
        self.assertEqual(wifi.why_not(True, True, True, "wpa2", object()), "")
        self.assertEqual(wifi.why_not(True, True, True, "enterprise", object()), "wpa enterprise")
        self.assertEqual(wifi.why_not(True, True, True, "unsupported", object()), "security not supported")
        self.assertEqual(wifi.why_not(False, False, True, "wpa2", object()), "no name")
        self.assertEqual(wifi.why_not(False, True, False, "open", object()), "not an access point")
        self.assertEqual(wifi.why_not(False, True, True, "enterprise", object()), "wpa enterprise")
        self.assertEqual(wifi.why_not(False, True, True, "unsupported", object()), "security not supported")
        self.assertEqual(wifi.why_not(False, True, True, "wpa3", None), "not available now")

    def test_a_service_that_cannot_be_reached_is_named_as_a_person_knows_it(self):
        # The page shows this line. It names the service, never "the native Wi-Fi service".
        with patch.dict(sys.modules, {"wpa_ctrl": SimpleNamespace(types=None, Bus=lambda device: 1 / 0, boot=lambda: "b" * 32)}):
            with self.assertRaisesRegex(wifi.Refused, "^wpa_supplicant did not answer$"):
                wifi.Profiles("wpa_cli", "wlan0")
        silent = SimpleNamespace(SystemBus=lambda: 1 / 0)
        for manager, name in (("nmcli", "NetworkManager"), ("iwctl", "iwd")):
            with self.subTest(manager=manager), patch.dict(sys.modules, {"dbus": silent}):
                with self.assertRaisesRegex(wifi.Refused, "^" + name + " did not answer$"):
                    wifi.Profiles(manager, "wlan0")
        with patch.dict(sys.modules, {"dbus": None}), self.assertRaisesRegex(wifi.Refused, "^Python's D-Bus module is not installed$"):
            wifi.Profiles("nmcli", "wlan0")

    def test_identical_names_and_case_collisions_retain_distinct_access_points(self):
        native = RadioFixture()
        rows = native.around()
        self.assertEqual([r["name"] for r in rows], ["Cafe", "Cafe", "cafe"])
        self.assertEqual(len({r["id"] for r in rows}), 3)
        for row in rows:
            self.assertEqual(native.selected(row["id"])["native"], row["native"])
            self.assertFalse(row["mutable"], "unobserved discovery never grants mutation")
        for name in ("Cafe", "cafe", "/ap/0", "02:00:00:00:00:00"):
            with self.assertRaises(wifi.Refused):
                native.selected(name)

    def test_strength_changes_preserve_identity_but_security_and_bytes_do_not(self):
        native = RadioFixture()
        held = native.around()[0]["id"]
        native.points["/ap/0"]["Strength"] = 21
        self.assertEqual(native.selected(held)["strength"], 21)
        for key, value in (("RsnFlags", 0x400), ("Ssid", b"different"), ("HwAddress", "02:00:00:00:00:ff")):
            before = native.points["/ap/0"][key]
            native.points["/ap/0"][key] = value
            with self.assertRaises(wifi.Refused):
                native.selected(held)
            native.points["/ap/0"][key] = before

    def test_untrusted_or_incomplete_radio_data_never_issues_a_mutable_target(self):
        native = RadioFixture()
        native.points["/ap/0"]["Ssid"] = b"\xff\nCafe"
        held = native.around()[0]
        self.assertEqual(held["ssid_hex"], b"\xff\nCafe".hex())
        native.points["/ap/0"]["Ssid"] = b"x" * 33
        with self.assertRaises(wifi.Refused):
            native.around()
        native.points["/ap/0"]["Ssid"] = b"Cafe"
        native.points["/ap/0"]["HwAddress"] = "not an address"
        with self.assertRaises(wifi.Refused):
            native.around()


    def test_an_open_page_asks_for_a_scan_and_a_single_read_for_none(self):
        native = RadioFixture()
        native.around()
        self.assertEqual(native.scans, 0)
        # In a live session: one request, then none for half a minute.
        native.observer = SimpleNamespace(version=lambda path=None: ("epoch", 0), reference=lambda token, path: token)
        self.assertEqual(len(native.around() + native.around()), 6)
        self.assertEqual(native.scans, 1)
        native.looked -= 31
        native.around()
        self.assertEqual(native.scans, 2)
        # A scan the manager refuses leaves the results it has: never a failed read.
        call = native.call
        def busy(path, interface, method, *args):
            if method == "RequestScan":
                raise wifi.Refused("scanning is not allowed now")
            return call(path, interface, method, *args)
        native.call, native.looked = busy, native.looked - 31
        self.assertEqual([r["name"] for r in native.around()], ["Cafe", "Cafe", "cafe"])
        self.assertEqual((native.scans, native.mutations), (2, []))


class Profiles(unittest.TestCase):
    def fixture(self, manager):
        return NativeFixture(manager)

    def test_a_saved_profile_tells_its_kind_of_security_and_nothing_more(self):
        # The page matches access points to a saved profile by name and by this: never a key, never a setting.
        for manager, modes in (("nmcli", ["enterprise"]), ("wpa_cli", ["wpa2"]), ("iwctl", ["psk"])):
            with self.subTest(manager=manager):
                native = self.fixture(manager)
                self.assertEqual([row["modes"] for row in native.snapshot()], [modes, modes])
                self.assertEqual(native.mutations, [])

    def test_names_case_collisions_and_native_handles_are_not_selection_tokens(self):
        for manager in ("nmcli", "wpa_cli", "iwctl"):
            native = self.fixture(manager)
            native.entries[1]["name"] = "cafe"
            for target in ("Cafe", "cafe", "uuid-1", "/device/1/Networks/1"):
                with self.assertRaises(wifi.Refused):
                    native.act("forget", target)
            self.assertEqual(native.mutations, [])

    def test_service_restart_and_object_path_reuse_invalidate_old_selection(self):
        for manager in ("nmcli", "wpa_cli", "iwctl"):
            native = self.fixture(manager)
            target = native.snapshot()[1]["id"]
            native.owner = native.current_owner = ":1.8"
            with self.assertRaises(wifi.Refused):
                native.act("forget", target)
            self.assertEqual(native.mutations, [])

    def test_reads_from_a_restarted_service_are_refused(self):
        native = RadioFixture()
        native.current_owner = ":1.9"
        for read in (native.around, native.interface, native.snapshot):
            with self.subTest(read=read.__name__), self.assertRaisesRegex(wifi.Refused, "service restarted"):
                read()

    def cli(self, *args, stdin=b""):
        import io
        with patch.object(sys, "path", [str(REPO / "lib"), *sys.path]):
            import wifi_session
        out = io.StringIO()
        with patch.object(sys, "argv", ["wifi_profiles.py", *args]), \
                patch.object(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(stdin))), \
                patch.object(wifi_session, "request", side_effect=AssertionError("session reached")), \
                patch.object(wifi, "Profiles", side_effect=AssertionError("native manager reached")), \
                patch.dict(os.environ, {"SPARK_SHELL_WIFI_SESSION": ""}), patch("sys.stdout", out):
            self.assertEqual(wifi.main(), 1)
        return json.loads(out.getvalue())["receipt"]

    def test_the_cli_bounds_credentials_and_keeps_joins_in_a_live_session(self):
        target = "wifi-ap:" + "a" * 32 + ":" + "b" * 64
        self.assertIn("credential is too large", self.cli("nmcli", "wlan0", "join", target, stdin=b"x" * 4097))
        for action in ("join", "restore"):
            with self.subTest(action=action):
                self.assertIn("live native Wi-Fi session", self.cli("nmcli", "wlan0", action, "x"))

    def test_recreated_uuid_with_a_new_native_object_is_not_the_selected_profile(self):
        native = self.fixture("nmcli")
        target = native.snapshot()[1]["id"]
        native.entries[1]["path"] = "/device/1/Networks/9"
        with self.assertRaises(wifi.Refused):
            native.act("forget", target)
        self.assertEqual(native.mutations, [])

    def test_disappearance_after_first_validation_stops_before_mutation(self):
        native = self.fixture("nmcli")
        target = native.snapshot()[1]["id"]
        original = native.selected
        def disappear(value):
            selected = original(value)
            native.entries.pop()
            return selected
        with patch.object(native, "selected", disappear), self.assertRaises(wifi.Refused):
            native.act("forget", target)
        self.assertEqual(native.mutations, [])

    def test_networkmanager_disconnects_and_connects_a_saved_profile(self):
        # v0.179 to v0.183 sent the active connection on as its property read gave it, a variant: NetworkManager took
        # no such argument, the page said "did not confirm the request" and the network stayed in use
        native = self.fixture("nmcli")
        native.active = native.entries[0]["path"]
        home = next(row for row in native.snapshot() if row["connected"])
        self.assertEqual(native.act("disconnect", home["id"]), {"status": "succeeded", "receipt": "disconnected"})
        path, interface, method, args = native.mutations[-1]
        self.assertEqual((path, interface, method, args), ("/org/freedesktop/NetworkManager", wifi.NM, "DeactivateConnection", ("/active",)))
        self.assertIs(type(args[0]), str, "an object path of its own, not the property's variant")
        self.assertEqual([row["connected"] for row in native.snapshot()], [False, False])
        self.assertEqual(native.act("connect", home["id"]), {"status": "succeeded", "receipt": "connected"})
        path, interface, method, args = native.mutations[-1]
        self.assertEqual((method, args), ("ActivateConnection", (home["path"], "/device/1", "/")))
        self.assertEqual([type(arg) for arg in args], [str, str, str])
        self.assertTrue(next(row for row in native.snapshot() if row["id"] == home["id"])["connected"])

    def test_a_connect_reads_again_while_networkmanager_swaps_the_active_connection(self):
        # NetworkManager removes the old active connection mid-switch, and a read that meets it fails: v0.183 to v0.192
        # answered "native readback was unavailable" after half a second while the switch went on (v0.192.1)
        native = self.fixture("nmcli")
        native.active = native.entries[1]["path"]
        target = next(row for row in native.snapshot() if not row["connected"])
        get, gone = native.get, []
        def swapping(path, interface, name):
            if name == "Connection" and native.mutations and not gone:
                gone.append(path)
                raise wifi.Refused("the native Wi-Fi service did not confirm the request", "unconfirmed",
                                   "org.freedesktop.DBus.Error.UnknownObject")
            return get(path, interface, name)
        with patch.object(native, "get", swapping), patch.object(wifi, "time", Clock()):
            self.assertEqual(native.act("connect", target["id"]), {"status": "succeeded", "receipt": "connected"})
        self.assertEqual(gone, ["/active"])

    def test_a_readback_that_never_comes_back_is_unconfirmed_at_the_deadline(self):
        # read again until the readback's deadline, then say the change is unconfirmed (v0.192.1)
        native = self.fixture("nmcli")
        target = native.snapshot()[0]
        call, reads, clock = native.call, [], Clock()
        def unreadable(path, interface, method, *args):
            if native.mutations:
                reads.append(method)
                raise wifi.Refused("unreadable", "unconfirmed")
            return call(path, interface, method, *args)
        with patch.object(native, "call", unreadable), patch.object(wifi, "time", clock):
            with self.assertRaisesRegex(wifi.Refused, "native readback was unavailable") as error:
                native.act("connect", target["id"])
        self.assertEqual(error.exception.status, "unconfirmed")
        self.assertGreaterEqual(clock.now, 20)
        self.assertGreater(len(reads), 100)

    def test_a_native_error_keeps_its_kind_and_its_name(self):
        # a denial is its own kind, and any other error carries the service's name for it: a join and a connect tell a
        # network the service gave up from a request that got no answer
        class Error(Exception):
            def get_dbus_name(self):
                return self.args[0]
        def raising(name):
            def method(*args, timeout):
                raise Error(name)
            return SimpleNamespace(get_dbus_method=lambda member, interface: method)
        for name, kind, status, kept in (
                ("org.freedesktop.NetworkManager.Settings.PermissionDenied", wifi.Denied, "failed", ""),
                ("org.freedesktop.DBus.Error.AccessDenied", wifi.Denied, "failed", ""),
                ("org.freedesktop.DBus.Error.UnknownObject", wifi.Refused, "unconfirmed", "org.freedesktop.DBus.Error.UnknownObject"),
                ("net.connman.iwd.Failed", wifi.Refused, "unconfirmed", "net.connman.iwd.Failed")):
            native = SimpleNamespace(owner=":1.7", bus=SimpleNamespace(get_object=lambda owner, path, introspect, name=name: raising(name)))
            with self.subTest(name=name):
                with self.assertRaises(wifi.Refused) as failure:
                    wifi.Profiles.call(native, "/x", "org.example", "Get")
                self.assertIs(type(failure.exception), kind)
                self.assertEqual((failure.exception.status, failure.exception.native), (status, kept))
        self.assertTrue(issubclass(wifi.Denied, wifi.Refused) and issubclass(wifi.Rejected, wifi.Refused))
        self.assertEqual(wifi.Refused("x").native, "")

    def test_another_accounts_private_profile_is_skipped_and_never_counted_as_removed(self):
        native = self.fixture("nmcli")
        call, denied = native.call, {"/device/1/Networks/0"}
        def private(path, interface, method, *args):
            if method == "Delete":
                denied.add(path)
            if method == "GetSettings" and path in denied:
                raise wifi.Refused("the native Wi-Fi service denied permission")
            return call(path, interface, method, *args)
        native.call, native.noop = private, True
        held = native.snapshot()
        self.assertEqual([r["path"] for r in held], ["/device/1/Networks/1"])
        with self.assertRaisesRegex(wifi.Refused, "can no longer be read") as error:
            native.act("forget", held[0]["id"])
        self.assertEqual(error.exception.status, "unconfirmed")

    def test_bus_restart_invalidates_repeated_unique_owner_and_object_paths(self):
        native = self.fixture("nmcli")
        selected = native.snapshot()[1]["id"]
        native.bus_id = "b" * 32
        with self.assertRaises(wifi.Refused):
            native.act("forget", selected)
        self.assertEqual(native.mutations, [])


class ProviderProfiles(unittest.TestCase):
    def setUp(self):
        provider_acceptance.Providers.setUp(self)
        self.bins = self.home / "bin"
        self.bins.mkdir()
        iface = self.home / "sys/class/net/wlan0"
        (iface / "wireless").mkdir(parents=True)
        for name, value in {"type": "1", "carrier": "1", "operstate": "up"}.items():
            (iface / name).write_text(value)
        self.fixture = self.home / "wifi.json"
        native = NativeFixture("nmcli")
        self.fixture.write_text(json.dumps({"entries": [dict(e, ssid=e["ssid"].hex()) for e in native.entries], "active": "", "owner": ":1.7"}))
        self.env.update(PATH=str(self.bins) + os.pathsep + self.env["PATH"], SPARK_SHELL_SYS=str(self.home / "sys"),
                        WIFI_PROFILE_FIXTURE=str(self.fixture), WIFI_PROFILE_REPO=str(REPO))
        programs = {
            "uname": "#!/bin/sh\necho Linux\n", "ip": "#!/bin/sh\nexit 0\n",
            "nmcli": "#!" + sys.executable + "\n" + '''import json,os,sys
from pathlib import Path
a=sys.argv[1:]; state=json.loads(Path(os.environ['WIFI_PROFILE_FIXTURE']).read_text())
if a == ['-t','-f','RUNNING','general']: print('running')
elif a[:2] == ['-g','GENERAL.NM-MANAGED']: print('yes')
elif 'UUID,NAME,TYPE' in a:
 for e in state['entries']: print(e['uuid']+':'+e['name']+':802-11-wireless')
elif 'IN-USE,SSID' in a:
 if state.get('joined'): print('*:'+state['joined'])
 for e in state['entries']:
  if e['path']==state['active']: print('*:'+e['name'])
elif 'SIGNAL,SECURITY,SSID' in a: print(state.get('scan','80:WPA2:Cafe'))
elif 'wifi' in a and 'connect' in a:
 state['joined']=a[a.index('connect')+1]
 Path(os.environ['WIFI_PROFILE_FIXTURE']).write_text(json.dumps(state))
else: raise SystemExit(1)
''',
            "python3": "#!" + sys.executable + "\n" + '''import json,os,sys
from pathlib import Path
flags=[]
while len(sys.argv)>1 and sys.argv[1] in ('-I','-B'): flags.append(sys.argv.pop(1))   # the shell starts its Python isolated: the script is the first word after the flags
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/wifi_profiles.py'):
 sys.path.insert(0,os.environ['WIFI_PROFILE_REPO']+'/test')
 from wifi_profiles_test import NativeFixture,wifi
 p=Path(os.environ['WIFI_PROFILE_FIXTURE']); state=json.loads(p.read_text())
 native=NativeFixture(sys.argv[2]); native.entries=[dict(e,ssid=bytes.fromhex(e['ssid'])) for e in state['entries']]
 native.owner=native.current_owner=state['owner']; native.active=state['active']
 try:
  result=native.snapshot() if sys.argv[4]=='list' else native.selected(sys.argv[5]) if sys.argv[4]=='show' else native.act(sys.argv[4],sys.argv[5])
  if sys.argv[4] not in ('list','show'):
   p.write_text(json.dumps({'entries':[dict(e,ssid=e['ssid'].hex()) for e in native.entries],'active':native.active,'owner':native.owner}))
   with p.with_suffix('.calls').open('a') as output: output.write(json.dumps(native.mutations)+'\\n')
  print(json.dumps(result)); raise SystemExit(0)
 except wifi.Refused as error:
  print(json.dumps({'status':error.status,'receipt':str(error)})); raise SystemExit(1)
os.execv(sys.executable,[sys.executable,*flags,*sys.argv[1:]])
'''}
        for name, text in programs.items():
            path = self.bins / name
            path.write_text(text)
            path.chmod(0o755)

    def test_duplicate_profiles_keep_identity_through_rows_page_and_removal(self):
        with Provider(self, section="wifi") as provider:
            rows = provider.rows("spark-shell://wifi/rows")["rows"]
            profiles = [r for r in rows if (r.get("tool") or {}).get("name") == "wifi_connect"]
            self.assertEqual(len(profiles), 2, rows)
            first, second = [r["tool"]["arguments"]["name"] for r in profiles]
            self.assertNotEqual(first, second)
            self.assertEqual(profiles[1]["more"][0]["arguments"]["name"], second)
            page = provider.ask("resources/read", {"uri": profiles[1]["page"]})
            self.assertNotIn("error", page)
            result = provider.call("wifi_forget", name=second)
            self.assertFalse(result.get("isError") or result.get("error"), result)
            self.assertEqual([e["uuid"] for e in json.loads(self.fixture.read_text())["entries"]], ["uuid-0"])


if __name__ == "__main__":
    unittest.main()
