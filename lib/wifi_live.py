"""Networks on wpa_supplicant: join one, choose a saved one, forget one, undo a join.

A join adds one network block, tagged with a random public id_str while it is
this join's alone, and pinned to the chosen access point until that is the one
associated. Then the block is the network's: any of its access points.
Choosing a block makes the service disable the others in its memory. They are
enabled again once the chosen one is connected, and the chosen block's priority
is raised above theirs, or the next scan would move to whichever the service
rates first.
The service writes its whole file from memory. A change is saved only where the
file takes changes (update_config) and memory equals the file: untouched since
the service read it, last written by this code, or read again first.
"""
import json
import os
from pathlib import Path
import re
import stat
import time
import uuid

from network import save
from wifi_profiles import PROPERTIES, WPA, Refused

ROOT = "/fi/w1/wpa_supplicant1"
INTERFACE = WPA + ".Interface"
STEADY = ("completed", "disconnected", "inactive", "scanning")
OPTIONS = "bcCDefgGiImoOpP"   # wpa_supplicant's options that take a value
KEPT = "selected Wi-Fi network connected and saved"
UNKEPT = "; wpa_supplicant keeps it until it restarts, as its file takes no changes"


class Rejected(Refused):
    """The network turned the connection down, as it does for a wrong key."""


def request(native, method, *args):
    return native.call(native.device_path, INTERFACE, method, *args)


def networks(native):
    """Network blocks by object path: the public list columns only."""
    return {native.device_path + "/Networks/" + b["id"]: {"ssid": b["ssid_hex"], "bssid": b["bssid"], "enabled": b["enabled"]}
            for b in request(native, "ListNetworks")}


def owned(native, record):
    """The created block while it is provably this join's: its marker, or once
    saved without one, its unbroken lifetime in this session and its name."""
    path = record.get("path")
    listed = networks(native)
    if not path or path not in listed:
        return None
    marker = str(request(native, "GetNetwork", path, "id_str") or "").strip('"')
    if marker:
        return path if marker == record["marker"] else None
    lifetime = record.get("lifetime")
    if (lifetime and native.observer.epoch == lifetime[0] and list(native.observer.version(path)) == lifetime
            and listed[path]["ssid"] == record["ssid_hex"]):
        return path
    return None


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
    """Explicit key management and access point; credentials only in this one request."""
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


def wait_connected(native, path, record=None):
    """Until PATH is the connected block; with RECORD, on the access point it names."""
    deadline = time.monotonic() + 25
    while True:
        now, network = state(native)
        if now == "completed" and network == path:
            if record is not None and not associated(native, record):
                raise Refused("a different access point became active", "unconfirmed")
            return
        if now == "completed" and network != path:
            raise Refused("another native network became active", "unconfirmed")
        if any(b["paused"] for b in request(native, "ListNetworks") if native.device_path + "/Networks/" + b["id"] == path):
            # The service sets a block aside after the network turns it down.
            raise Rejected("the network did not accept the connection", "failed")
        if time.monotonic() >= deadline:
            raise Refused("the selected native Wi-Fi connection was not confirmed", "unconfirmed")
        time.sleep(.1)


def config_file(device):
    """The file the running service read for DEVICE, by its command line; None when that is not plain."""
    found = set()
    try:
        entries = [e.path for e in os.scandir("/proc") if e.name.isdigit()]
    except OSError:
        return None
    for entry in entries:
        try:
            if Path(entry, "comm").read_text().strip() != "wpa_supplicant":
                continue
            words = [w.decode("utf-8", "replace") for w in Path(entry, "cmdline").read_bytes().split(b"\0")[1:]]
        except OSError:
            continue
        groups, at = [{}], 0   # -N starts another interface's options
        while at < len(words):
            word = words[at]
            at += 1
            if not word.startswith("-") or word.startswith("--"):
                continue
            for n, letter in enumerate(word[1:], 2):
                if letter == "N":
                    groups.append({})
                elif letter in OPTIONS:
                    value = word[n:]
                    if not value and at < len(words):
                        value = words[at]
                        at += 1
                    groups[-1].setdefault(letter, []).append(value)
                    break
        for group in groups:
            names, files = group.get("i", []), group.get("c", [])
            if len(files) == 1 and files[0].startswith("/") and (device in names or not names):
                found.add(files[0])
    return found.pop() if len(found) == 1 else None


def ledger():
    import wifi_join
    return wifi_join.receipts()


def written(native):
    """The service's socket and its file's state now, or None when the file is not known."""
    path = config_file(native.device)
    try:
        info = os.stat(path) if path else None
    except OSError:
        info = None
    if info is None:
        return None
    return {"socket": native.owner, "file": [info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size]}


def loaded(native):
    """True when the service's memory provably equals its file."""
    now = written(native)
    made = re.fullmatch(r"\d+:\d+:(\d+)", native.owner)   # when the service made its socket, after reading the file
    if now is None or not made:
        return False
    if now["file"][2] <= int(made[1]):
        return True
    try:
        fd = os.open(ledger() / "wpa-file.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
                return False
            return json.loads(stream.read(4097)) == now
    except (OSError, ValueError):
        return False


def remember(native):
    now = written(native)
    if now is not None:
        save(ledger(), "wpa-file", now)


def saving(native):
    """(KEEP, RELOADED): whether this change can be written to the service's file.

    When the file changed since the service read it, the service reads it
    again first: the edit applies, and the service reconnects once.
    """
    if str(request(native, "Setting")) == "0":
        return False, False
    if loaded(native):
        return True, False
    try:
        request(native, "Reconfigure")
    except Refused:
        return False, False
    remember(native)
    deadline = time.monotonic() + 12
    while (any(v["enabled"] for v in networks(native).values()) and state(native)[0] != "completed"
           and time.monotonic() < deadline):
        time.sleep(.2)
    return True, True


def keep(native):
    """Write the service's networks to its file; True when it did."""
    try:
        request(native, "SaveConfig")
    except Refused:
        return False
    remember(native)
    return True


def settle(native, chosen, flags):
    """After CHOSEN is connected: prefer it, then enable what choosing disabled. True when a priority changed."""
    listed = networks(native)
    ranks = {path: int(str(request(native, "GetNetwork", path, "priority") or "0")) for path in listed}
    raised = any(ranks[path] >= ranks[chosen] for path in listed if path != chosen)
    if raised:
        request(native, "SetNetwork", chosen, "priority", max(ranks.values()) + 1)
    for path, enabled in flags.items():
        if path != chosen and enabled and path in listed and not listed[path]["enabled"]:
            request(native, "EnableNetwork", path)
    return raised


def restore(native, previous):
    """The recorded network chosen again, the recorded enabled flags, the recorded disconnect."""
    now, network = state(native)
    if previous["network"] != "/" and network != previous["network"]:
        request(native, "SelectNetwork", previous["network"])
    for path, value in previous["networks"].items():
        if networks(native)[path]["enabled"] != value["enabled"]:
            request(native, "EnableNetwork" if value["enabled"] else "DisableNetwork", path)
    if previous["network"] == "/" and previous["state"] == "disconnected":
        request(native, "Disconnect")
    deadline = time.monotonic() + 20
    while True:
        flags = {path: v["enabled"] for path, v in networks(native).items()}
        now, network = state(native)
        settled = (now == "completed" and network == previous["network"] if previous["network"] != "/"
                   else network == "/" or previous["state"] != "disconnected")
        if settled and flags == {path: v["enabled"] for path, v in previous["networks"].items()}:
            return
        if time.monotonic() >= deadline:
            raise Refused("the previous Wi-Fi state was not confirmed", "unconfirmed")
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
    kept, _ = saving(native)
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
        path = str(request(native, "AddNetwork", values))
        values.clear()
        record.update(path=path, phase="connecting")
        save(folder, token, record)
        if owned(native, record) != path:
            raise Refused("the native service returned a different Wi-Fi network", "unconfirmed")
        if kept:
            # The marker is this join's, not the file's. It goes before the block is
            # chosen, as the service ends a connection's cached keys when it changes.
            # From here the block is known by its unbroken lifetime in this session.
            record["lifetime"] = list(native.observer.version(path))
            save(folder, token, record)
            request(native, "SetNetwork", path, "id_str", None)
        native.selected(target)
        bind(native, record["device"])
        native.check_selection()
        request(native, "SelectNetwork", native.dbus.ObjectPath(path))
        wait_connected(native, path, record)
        bind(native, record["device"])
        if record["access_point"] is not None:
            # The chosen access point is the one associated. From here the block is
            # the network's, so the machine roams and outlives a replaced router.
            request(native, "SetNetwork", path, "bssid", None)
        settle(native, path, {p: v["enabled"] for p, v in listed.items()})
        if kept:
            record["phase"] = "persisting"
            save(folder, token, record)
            kept = keep(native)
            record["kept"] = kept
        record["phase"] = "ready"
        save(folder, token, record)
        return {"status": "succeeded", "undo": token,
                "receipt": KEPT if kept else "selected Wi-Fi network connected" + UNKEPT}
    except Exception as exc:
        if values is not None:
            values.clear()
        turned = isinstance(exc, Rejected)
        try:
            recover(native, folder, token, record)
        except Exception:
            raise Refused("the Wi-Fi join was not confirmed; inspect recovery receipt wifi-join:" + token + " before retrying",
                          "unconfirmed") from None
        raise Refused(("the network did not accept the connection (check its password)" if turned else "the Wi-Fi join failed")
                      + "; the previous connection was restored") from None


def recover(native, folder, token, record):
    """Remove the joined block while it is provably this join's, then restore what was recorded."""
    if record["phase"] == "recovered":
        return {"status": "succeeded", "receipt": "this Wi-Fi recovery was already completed"}
    bind(native, record["device"])
    mine = owned(native, record)
    previous = record["previous"]
    listed = {path: value for path, value in networks(native).items() if path != mine}
    same = {path: (v["ssid"], v["bssid"]) for path, v in listed.items()} == {
        path: (v["ssid"], v["bssid"]) for path, v in previous["networks"].items()} and not any(
        # Choosing only disables blocks: one enabled since was another client's choice.
        v["enabled"] and not previous["networks"][path]["enabled"] for path, v in listed.items())
    now, network = state(native)
    if network not in ("/", previous["network"], mine):
        raise Refused("another native network is now active; recovery left it unchanged", "unconfirmed")
    if record["phase"] == "ready" and network == "/" and mine:
        # A disconnect after a completed join, our block kept, is the person's: no reconnect.
        previous = {**previous, "network": "/"}
    if record.get("kept") and not mine:
        raise Refused("the joined Wi-Fi network is no longer known as this join's; forget it from the networks", "unconfirmed")
    if mine:
        kept = record.get("kept") and loaded(native)
        request(native, "RemoveNetwork", native.dbus.ObjectPath(mine))
        if owned(native, record) is not None:
            raise Refused("the joined Wi-Fi network's removal was not confirmed", "unconfirmed")
        if record.get("kept") and not (kept and keep(native)):
            # Its file changed outside since the join: removed from memory, and the file left alone.
            raise Refused("the joined Wi-Fi network was removed until wpa_supplicant restarts; forget it from the networks "
                          "to take it out of its file", "unconfirmed")
    if not same:
        # A reload or another client replaced the blocks; their flags are theirs.
        raise Refused("native Wi-Fi networks changed since the join; their settings were preserved", "unconfirmed")
    restore(native, previous)
    record["phase"] = "recovered"
    save(folder, token, record)
    return {"status": "succeeded", "receipt": "previous Wi-Fi network is active; the joined network was removed"
            if previous["network"] != "/" else "the joined Wi-Fi network was removed"}


def select(native, row):
    """Connect a saved block: the service's own select, then the other blocks enabled again."""
    path = row["path"]
    before = state(native)
    if before[0] not in STEADY:
        raise Refused("the native Wi-Fi connection is still changing; refresh the networks")
    previous = {"state": before[0], "network": before[1], "networks": networks(native)}
    native.check_selection()
    request(native, "SelectNetwork", native.dbus.ObjectPath(path))
    try:
        wait_connected(native, path)
    except Refused as exc:
        turned = isinstance(exc, Rejected)
        try:
            restore(native, previous)
        except Refused:
            raise Refused("the selected network did not connect, and the previous Wi-Fi state was not confirmed; "
                          "refresh the networks", "unconfirmed") from None
        raise Refused(("the network did not accept its saved key" if turned else "the selected network did not connect "
                       "(out of reach?)") + "; the previous connection was restored") from None
    # A raised priority is written only where the file is provably the service's memory.
    if (settle(native, path, {p: v["enabled"] for p, v in previous["networks"].items()})
            and str(request(native, "Setting")) != "0" and loaded(native)):
        keep(native)
    return None


def forget(native, row):
    """Remove a saved block from the service, and from its file where that takes changes."""
    path = row["path"]
    known = networks(native).get(path)
    kept, reloaded = saving(native)
    if reloaded:
        # The file was read again, so every block is a new object. The same id
        # with the same public name is the selected block; anything else is not.
        again = networks(native).get(path)
        if known is None or again is None or (again["ssid"], again["bssid"]) != (known["ssid"], known["bssid"]):
            raise Refused("the saved networks changed when their file was read again; refresh the networks")
        native.selection = (path, native.observer.version(path))
    request(native, "RemoveNetwork", native.dbus.ObjectPath(path))
    if kept and keep(native):
        return None
    return "selected Wi-Fi profile removed until wpa_supplicant restarts, as its file takes no changes"


def disconnect(native, row):
    request(native, "Disconnect")
    return None
