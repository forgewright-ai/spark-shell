"""Join a network for this wpa_supplicant session only; never save it.

wpa_supplicant exposes no loaded-configuration revision, and SaveConfig
rewrites its whole file. A join adds one unsaved network block, tagged with a
random public id_str, selects it and verifies the associated BSS by readback.
Selection disables the other blocks in memory; their enabled flags are kept in
the private receipt. Undo removes only the tagged block and restores those
flags, and changes nothing when the native configuration changed since.
"""
import os
import subprocess
import time
import uuid

from network import save
from wifi_profiles import PROPERTIES, WPA, Refused

ROOT = "/fi/w1/wpa_supplicant1"
INTERFACE = WPA + ".Interface"
STEADY = ("completed", "disconnected", "inactive", "scanning")


def wpa_cli(native, *args):
    try:
        return subprocess.run(["wpa_cli", "-i", native.device, *args], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"}, check=True).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused("the native Wi-Fi configuration could not be read", "unconfirmed") from exc


def command(native, verb, path):
    """A block-id command. wpa_supplicant 2.12 lists blocks loaded by a reload
    without D-Bus objects, so restoration addresses them by id."""
    if wpa_cli(native, verb, path.rsplit("/", 1)[1]).strip() != "OK":
        raise Refused("the native Wi-Fi service did not confirm the request", "unconfirmed")


def networks(native):
    """Network blocks by object path: the public list_networks columns only."""
    paths = {str(p) for p in native.get(native.device_path, INTERFACE, "Networks")}
    rows = {}
    for line in wpa_cli(native, "list_networks").splitlines():
        fields = line.split("\t")
        if len(fields) != 4 or not fields[0].isdecimal():
            continue
        rows[native.device_path + "/Networks/" + fields[0]] = {
            "ssid": fields[1], "bssid": fields[2], "enabled": "[DISABLED]" not in fields[3]}
    if set(rows) != paths:
        raise Refused("native Wi-Fi networks changed during discovery; refresh the networks", "unconfirmed")
    return rows


def owned(native, record):
    """The created block only while it still carries this join's marker."""
    path = record.get("path")
    if not path or path not in networks(native):
        return None
    marker = wpa_cli(native, "get_network", path.rsplit("/", 1)[1], "id_str").strip().strip('"')
    return path if marker == record["marker"] else None


def device(native):
    return {"bus": native.bus_id, "owner": native.owner, "interface": native.device,
            "path": str(native.call(ROOT, WPA, "GetInterface", native.device))}


def bind(native, expected):
    if str(native.bus.get_name_owner(native.service)) != native.owner or device(native) != expected:
        raise Refused("the native Wi-Fi interface changed; recovery needs a current selection", "unconfirmed")


def state(native):
    return (str(native.get(native.device_path, INTERFACE, "State")),
            str(native.get(native.device_path, INTERFACE, "CurrentNetwork")))


def block(native, row, password, marker):
    """Explicit key management and BSSID; credentials only in this D-Bus call."""
    dbus = native.dbus
    values = {"ssid": dbus.ByteArray(bytes.fromhex(row["ssid_hex"])), "id_str": marker,
              "scan_ssid": dbus.Int32(1 if row["kind"] == "hidden" else 0)}
    if row["kind"] == "access-point":
        values["bssid"] = row["native"].lower()
    if row["security"] == "open":
        values["key_mgmt"] = "NONE"
    else:
        values.update(proto="RSN", key_mgmt="SAE" if row["security"] == "wpa3" else "WPA-PSK",
                      ieee80211w=dbus.Int32(2 if row["security"] == "wpa3" else 1))
        if row["security"] == "wpa3":
            values["sae_password"] = password
        elif len(password) == 64:
            # A byte array is written as unquoted hex: the raw 256-bit key.
            values["psk"] = dbus.ByteArray(bytes.fromhex(password))
        else:
            values["psk"] = password
    return dbus.Dictionary(values, signature="sv")


def associated(native, record):
    """The current BSS has the requested SSID, AP or security, by readback."""
    bss = str(native.get(native.device_path, INTERFACE, "CurrentBSS"))
    if bss == "/":
        return False
    values = native.call(bss, PROPERTIES, "GetAll", WPA + ".BSS")
    if bytes(values["SSID"]).hex() != record["ssid_hex"]:
        return False
    if record["access_point"] is not None:
        return ":".join("%02X" % b for b in bytes(values["BSSID"])) == record["access_point"]
    rsn = {str(k) for k in values.get("RSN", {}).get("KeyMgmt", [])}
    return {"open": not (rsn or values.get("WPA", {}).get("KeyMgmt") or values.get("Privacy")),
            "wpa2": bool({"wpa-psk", "wpa-psk-sha256"} & rsn), "wpa3": "sae" in rsn}[record["security"]]


def wait_connected(native, record):
    deadline = time.monotonic() + 25
    while True:
        now, network = state(native)
        if now == "completed" and network == record["path"]:
            if not associated(native, record):
                raise Refused("a different access point became active", "unconfirmed")
            return
        if now == "completed" and network != record["path"]:
            raise Refused("another native network became active", "unconfirmed")
        if time.monotonic() >= deadline:
            raise Refused("the selected native Wi-Fi connection was not confirmed", "unconfirmed")
        time.sleep(.1)


def connect(native, folder, target, password, hidden=None):
    import wifi_join
    if getattr(native, "observer", None) is None:
        raise Refused("join a network from a live native Wi-Fi session")
    row = native.selected(target)
    if not row.get("mutable") or row.get("kind") != ("interface" if hidden is not None else "access-point"):
        raise Refused("select a current supported native access point")
    if hidden is not None:
        row = wifi_join.hidden_row(row, hidden)
    wifi_join.check(row, password)
    before = state(native)
    if before[0] not in STEADY:
        raise Refused("the native Wi-Fi connection is still changing; refresh the networks")
    listed = networks(native)
    token = uuid.uuid4().hex
    record = {"version": 1, "manager": "wpa_cli", "device": device(native), "marker": uuid.uuid4().hex,
              "path": None, "phase": "pending", "ssid_hex": row["ssid_hex"], "security": row["security"],
              "access_point": row["native"] if row["kind"] == "access-point" else None,
              "previous": {"state": before[0], "network": before[1], "networks": listed}}
    save(folder, token, record)
    values = None
    try:
        native.selected(target)
        bind(native, record["device"])
        if state(native) != before or networks(native) != listed:
            raise Refused("native Wi-Fi changed; refresh the networks")
        values = block(native, row, password, record["marker"])
        native.check_selection()
        path = str(native.call(native.device_path, INTERFACE, "AddNetwork", values))
        values.clear()
        record.update(path=path, phase="connecting")
        save(folder, token, record)
        if owned(native, record) != path:
            raise Refused("the native service returned a different Wi-Fi network", "unconfirmed")
        native.selected(target)
        bind(native, record["device"])
        native.check_selection()
        native.call(native.device_path, INTERFACE, "SelectNetwork", native.dbus.ObjectPath(path))
        wait_connected(native, record)
        bind(native, record["device"])
        record["phase"] = "ready"
        save(folder, token, record)
        return {"status": "succeeded", "receipt": "selected Wi-Fi network connected for this session; it was not saved",
                "undo": token}
    except Exception:
        if values is not None:
            values.clear()
        try:
            recover(native, folder, token, record)
        except Exception:
            raise Refused("the Wi-Fi join was not confirmed; inspect recovery receipt wifi-join:" + token + " before retrying",
                          "unconfirmed") from None
        raise Refused("the Wi-Fi join failed; the previous connection was restored") from None


def recover(native, folder, token, record):
    """Remove the tagged block, then restore the recorded enabled flags."""
    if record["phase"] == "recovered":
        return {"status": "succeeded", "receipt": "this Wi-Fi recovery was already completed"}
    bind(native, record["device"])
    mine = owned(native, record)
    previous = record["previous"]
    listed = {path: value for path, value in networks(native).items() if path != mine}
    same = {path: (v["ssid"], v["bssid"]) for path, v in listed.items()} == {
        path: (v["ssid"], v["bssid"]) for path, v in previous["networks"].items()} and not any(
        # Selection only disables blocks: one enabled since was another client's choice.
        v["enabled"] and not previous["networks"][path]["enabled"] for path, v in listed.items())
    now, network = state(native)
    if network not in ("/", previous["network"], mine):
        raise Refused("another native network is now active; recovery left it unchanged", "unconfirmed")
    if record["phase"] == "ready" and network == "/" and mine:
        # A disconnect after a completed join, our block kept, is the person's: no reconnect.
        previous = {**previous, "network": "/"}
    if mine:
        native.call(native.device_path, INTERFACE, "RemoveNetwork", native.dbus.ObjectPath(mine))
        if owned(native, record) is not None:
            raise Refused("the joined Wi-Fi network's removal was not confirmed", "unconfirmed")
    if not same:
        # A reload or another client replaced the blocks; their flags are theirs.
        raise Refused("native Wi-Fi networks changed since the join; their settings were preserved", "unconfirmed")
    if previous["network"] != "/" and network != previous["network"]:
        command(native, "select_network", previous["network"])
    for path, value in previous["networks"].items():
        if networks(native)[path]["enabled"] != value["enabled"]:
            command(native, "enable_network" if value["enabled"] else "disable_network", path)
    if previous["network"] == "/" and previous["state"] == "disconnected":
        native.call(native.device_path, INTERFACE, "Disconnect")
    deadline = time.monotonic() + 20
    while True:
        flags = {path: v["enabled"] for path, v in networks(native).items()}
        now, network = state(native)
        settled = (now == "completed" and network == previous["network"] if previous["network"] != "/"
                   else network == "/" or previous["state"] != "disconnected")
        if settled and flags == {path: v["enabled"] for path, v in previous["networks"].items()}:
            break
        if time.monotonic() >= deadline:
            raise Refused("the previous Wi-Fi state was not confirmed", "unconfirmed")
        time.sleep(.1)
    record["phase"] = "recovered"
    save(folder, token, record)
    return {"status": "succeeded", "receipt": "previous Wi-Fi network is active; the joined network was removed"
            if previous["network"] != "/" else "the joined Wi-Fi network was removed"}
