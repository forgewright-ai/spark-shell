"""Create one native Wi-Fi profile, verify its connection and guard recovery.

The host authorizes the operation and supplies a human-entered credential in
memory. Only public identities and digests enter the recovery record. Existing
profiles and their authentication settings stay with NetworkManager.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
import uuid

from network import save
from wifi_profiles import NM, Denied, Refused, Rejected, ended, restored
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
from spark_lang import tr  # noqa: E402

SETTINGS = NM + ".Settings.Connection"
DEVICE = NM + ".Device"
ACTIVE = NM + ".Connection.Active"
ROOT = "/org/freedesktop/NetworkManager"
MARKER = "org.forgewright.spark-shell.join"
INITIAL_VERSION = 2  # new native object (1), then its initial settings update
WAIT = 28  # NetworkManager gives a network 25 seconds, then gives it up: wait for its answer


def receipts():
    base = os.environ.get("XDG_STATE_HOME") or ""
    if not os.path.isabs(base):   # empty or relative is unset: never a folder under where this ran
        base = str(Path.home() / ".local/state")
    return Path(base) / "spark-shell/wifi"


def load(folder, token):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{32}", token):
        raise Refused("choose an exact Wi-Fi recovery receipt")
    try:
        fd = os.open(folder / (token + ".json"), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 32768):
                raise ValueError()
            data = stream.read(32769)
            if len(data) > 32768:
                raise ValueError()
            record = json.loads(data)
        if record["version"] != 1 or record["phase"] not in (
                "pending", "connecting", "connected", "persisting", "saved", "ready", "recovered"):
            raise ValueError()
        return record
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused("the private Wi-Fi recovery receipt is unavailable") from None


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
        default=lambda v: list(v) if isinstance(v, (bytes, bytearray)) else v).encode()).hexdigest()


def intent(values):
    return {group: {key: digest(value) for key, value in entries.items()
                   if (group, key) != ("802-11-wireless-security", "psk")}
            for group, entries in values.items()}


def public_digest(values):
    # GetSettings overlays these two native history fields without a settings
    # revision. They are not editable configuration. Keep every other field
    # and the native VersionId, including revisions which change only secrets.
    return digest({group: {key: value for key, value in entries.items()
                   if (group, key) not in (("connection", "timestamp"),
                                          ("802-11-wireless", "seen-bssids"))}
                   for group, entries in values.items()})


def check(row, password):
    """Explicit security and a credential that fits it, before any native call."""
    if row.get("kind") not in ("access-point", "hidden") or row["security"] not in ("open", "wpa2", "wpa3"):
        raise Refused("use an existing native profile for this network's authentication")
    ssid = bytes.fromhex(row["ssid_hex"])
    if (not 1 <= len(ssid) <= 32 or not isinstance(password, str)
        or any(ord(c) < 32 or ord(c) == 127 for c in password)):
        raise Refused("the native Wi-Fi settings are invalid")
    if row["security"] == "open":
        if password:
            raise Refused("an open network takes no password")
    elif row["security"] == "wpa2":
        if not (re.fullmatch(r"[0-9a-fA-F]{64}", password) or
                8 <= len(password) <= 63 and all(32 <= ord(c) <= 126 for c in password)):
            raise Refused("WPA2 needs an 8 to 63 character passphrase or a 64 digit hexadecimal key")
    elif not password or len(password.encode("utf-8")) > 256:
        raise Refused("enter a WPA3 passphrase of at most 256 bytes")
    return ssid


def hidden_row(row, hidden):
    """A hidden request names its SSID and security; nothing is inferred."""
    if (not isinstance(hidden, dict) or set(hidden) != {"name", "security"}
        or not isinstance(hidden["name"], str) or not 1 <= len(hidden["name"].encode("utf-8")) <= 32
        or any(ord(c) < 32 or ord(c) == 127 for c in hidden["name"])
        or hidden["security"] not in ("open", "wpa2", "wpa3")):
        raise Refused("a hidden network needs a 1 to 32 byte name and explicit open, WPA2 or WPA3 security")
    return {**row, "kind": "hidden", "path": "/", "name": hidden["name"],
            "ssid_hex": hidden["name"].encode("utf-8").hex(), "security": hidden["security"]}


def settings(native, row, identifier, password):
    """A new profile has explicit security, never an SSID-based downgrade."""
    ssid = check(row, password)
    dbus = native.dbus
    result = {
        "connection": dbus.Dictionary({"id": row["name"], "uuid": identifier, "type": "802-11-wireless",
            "interface-name": native.device, "autoconnect": dbus.Boolean(False)}, signature="sv"),
        "802-11-wireless": dbus.Dictionary({"ssid": dbus.ByteArray(ssid), "mode": "infrastructure"}, signature="sv"),
        "ipv4": dbus.Dictionary({"method": "auto"}, signature="sv"),
        "ipv6": dbus.Dictionary({"method": "auto"}, signature="sv")}
    if row["kind"] == "hidden":
        result["802-11-wireless"]["hidden"] = dbus.Boolean(True)
    else:
        result["802-11-wireless"]["bssid"] = dbus.ByteArray(bytes.fromhex(row["native"].replace(":", "")))
    if row["security"] != "open":
        result["802-11-wireless-security"] = dbus.Dictionary({
            "key-mgmt": "sae" if row["security"] == "wpa3" else "wpa-psk",
            "proto": dbus.Array(["rsn"], signature="s"),
            "pmf": dbus.Int32(3 if row["security"] == "wpa3" else 2),
            "psk": password}, signature="sv")
    return dbus.Dictionary(result, signature="sa{sv}")


def profile(native, path, with_settings=False):
    version = int(native.get(path, SETTINGS, "VersionId"))
    public = native.call(path, SETTINGS, "GetSettings")
    if not version or int(native.get(path, SETTINGS, "VersionId")) != version:
        raise Refused("the native Wi-Fi profile changed; refresh the networks")
    result = {"path": str(path), "uuid": str(public["connection"]["uuid"]), "version": version, "digest": public_digest(public)}
    return (result, public) if with_settings else result


def current(native):
    active = str(native.get(native.device_path, DEVICE, "ActiveConnection"))
    if active == "/":
        return {"active": "/", "profile": "/", "state": 0}
    return {"active": active, "profile": str(native.get(active, ACTIVE, "Connection")),
            "state": int(native.get(active, ACTIVE, "State"))}


def device(native):
    return {"bus": native.bus_id, "owner": native.owner, "interface": native.device,
            "path": str(native.call(ROOT, NM, "GetDeviceByIpIface", native.device)),
            "permanent": str(native.get(native.device_path, DEVICE + ".Wireless", "PermHwAddress"))}


def standalone(native):
    """The join module of a manager without NetworkManager's profile API."""
    if native.manager == "wpa_cli":
        import wifi_live
        return wifi_live
    import wifi_iwd
    return wifi_iwd


def bind(native, expected):
    if native.manager in ("wpa_cli", "iwctl"):
        return standalone(native).bind(native, expected)
    if str(native.bus.get_name_owner(native.service)) != native.owner or device(native) != expected:
        raise Refused("the native Wi-Fi interface changed; recovery needs a current selection", "unconfirmed")


def created(native, record, recovering=False):
    paths = native.call(ROOT + "/Settings", NM + ".Settings", "ListConnections")
    matches = []
    for path in paths:
        try:
            public = native.call(path, SETTINGS, "GetSettings")
        except Refused as exc:
            # A denial (status failed): another account's private profile. This join's own profile is readable.
            if exc.status != "failed":
                raise
            continue
        if public.get("connection", {}).get("uuid") == record["uuid"]:
            matches.append(str(path))
    if len(matches) > 1:
        raise Refused("the created Wi-Fi profile identity is ambiguous", "unconfirmed")
    if not matches:
        return None
    observed, public = profile(native, matches[0], with_settings=True)
    expected = record.get("created")
    if observed["path"] != record.get("path"):
        raise Refused("the new profile's native path was not confirmed; refresh before removing it", "unconfirmed")
    lifetime = record.get("lifetime")
    if lifetime and native.observer.epoch == lifetime[0] and list(native.observer.version(observed["path"])) != lifetime:
        raise Refused("the created native profile was replaced; refresh the networks", "unconfirmed")
    if expected is None and record["phase"] == "pending":
        # AddConnection2 creates a new, inactive profile at its initial version.
        # Before activation, every explicitly requested public field must still
        # match. A later native edit increments its version, including secrets.
        if not lifetime or native.observer.epoch != lifetime[0] or observed["version"] != INITIAL_VERSION or any(digest(public.get(group, {}).get(key)) != value
                for group, fields in record["intent"].items() for key, value in fields.items()):
            raise Refused("the new native Wi-Fi profile changed before ownership was established", "unconfirmed")
        return observed
    if record["phase"] == "persisting" and observed == record["persisted"]:
        if bool(native.get(observed["path"], SETTINGS, "Unsaved")):
            raise Refused("the native persistence result is inconsistent", "unconfirmed")
        return observed
    if record["phase"] == "connecting" and observed == record["activated"]:
        # NetworkManager clears the applied connection's secrets, then obtains
        # them from native storage. One WPA2/SAE activation performs one
        # settings update even when the stored secret is unchanged. Only
        # accept that exact revision after the exact AP is active; an extra
        # native edit, retry or unconfirmed activation cannot be adopted.
        active = current(native)
        if (active["active"] == record.get("activation")
            and active["profile"] == observed["path"] and active["state"] == 2
            and connected_network(native, record)):
            return observed
        # The update is made when the activation starts, so one the network
        # turned down (a wrong key) leaves the same revision. Taking the join
        # back, it is the revision of the activation this join itself started,
        # once NetworkManager has given that activation up.
        if recovering and record.get("activation") and active["active"] != record["activation"]:
            return observed
    if observed != expected:
        raise Refused("the created Wi-Fi profile changed; its native settings were preserved", "unconfirmed")
    return observed


def connected_network(native, record):
    path = str(native.get(native.device_path, DEVICE + ".Wireless", "ActiveAccessPoint"))
    hidden = record.get("hidden")
    if hidden is None:
        return path == record["access_point"]
    # A hidden-network request selects a radio, raw SSID and explicit security,
    # not a discovered AP. Verify those public fields on the actual active AP.
    # No password or native authentication properties are read here.
    points = [row for row in native.around() if row["path"] == path and row["connected"]]
    return (len(points) == 1 and points[0]["ssid_hex"] == hidden["ssid_hex"]
            and hidden["security"] in points[0]["security_modes"])


def wait_for(native, path, access_point=None, activation=None):
    """Until the profile at PATH is connected. With ACTIVATION, the wait ends when NetworkManager gives that one up."""
    deadline = time.monotonic() + WAIT
    while True:
        try:
            active = current(native)
        except Refused as exc:
            # Another activation can replace the device's active connection between reading its path and its
            # state, and the old object is gone: read again until the deadline.
            if exc.status != "unconfirmed" or time.monotonic() >= deadline:
                raise
            time.sleep(.1)
            continue
        if active["profile"] == path and active["state"] == 2:
            if access_point is not None and str(native.get(native.device_path, DEVICE + ".Wireless", "ActiveAccessPoint")) != access_point:
                raise Refused("a different access point became active", "unconfirmed")
            return active
        if activation is not None and active["active"] != activation and ended(native, activation):
            # as for a wrong key: after 4 seconds on WPA2, after NetworkManager's 25 on WPA3
            raise Rejected("the selected network did not connect")
        if time.monotonic() >= deadline:
            raise Refused("the selected native Wi-Fi connection was not confirmed", "unconfirmed")
        time.sleep(.1)


def recover(native, folder, token, record):
    """Undo only the created profile while preserving later native choices."""
    if record["phase"] == "recovered":
        return {"status": "succeeded", "receipt": tr("this Wi-Fi recovery was already completed")}
    if record.get("manager", "nmcli") != native.manager:
        raise Refused("this Wi-Fi recovery receipt belongs to another network manager", "unconfirmed")
    if native.manager in ("wpa_cli", "iwctl"):
        return standalone(native).recover(native, folder, token, record)
    bind(native, record["device"])
    owned = created(native, record, recovering=True)
    if owned and record["phase"] == "connecting" and owned == record["activated"]:
        record.update(created=owned, phase="connected")
        save(folder, token, record)
    active = current(native)
    if owned and active["profile"] == owned["path"] and active["active"] != record.get("activation"):
        raise Refused("another native activation now uses the created profile; recovery preserved it", "unconfirmed")
    previous = record["previous"]
    if record["phase"] == "ready" and active["profile"] == "/" and owned:
        # A disconnect after a completed join, our profile kept, is the person's: no reconnect.
        previous = None
    already_previous = previous and active["profile"] == previous["path"] and active["state"] == 2
    # NetworkManager goes back to the previous profile by itself when the new one fails.
    returning = previous and active["profile"] == previous["path"] and active["state"] == 1
    if previous:
        observed_previous = profile(native, previous["path"])
        if already_previous or returning:
            # Recovery may have been interrupted after native activation. That
            # activation can advance its version. Leave this already-active
            # profile entirely alone, including later native settings changes;
            # only the unchanged profile we created remains to be removed.
            if observed_previous["uuid"] != previous["uuid"]:
                raise Refused("the previous native Wi-Fi identity changed; recovery preserved it", "unconfirmed")
        elif observed_previous != previous:
            raise Refused("the previous native Wi-Fi profile changed; recovery preserved it", "unconfirmed")
    allowed = {"/"}
    if previous:
        allowed.add(previous["path"])
    if owned:
        allowed.add(owned["path"])
    if active["profile"] not in allowed:
        raise Refused("another native connection is now active; recovery left it unchanged", "unconfirmed")
    if returning:
        wait_for(native, previous["path"])
    elif previous and not already_previous:
        bind(native, record["device"])
        if profile(native, previous["path"]) != previous:
            raise Refused("native Wi-Fi changed during recovery", "unconfirmed")
        if created(native, record) != owned:
            raise Refused("the created native profile changed during recovery", "unconfirmed")
        if current(native) != active:
            raise Refused("native connectivity changed during recovery", "unconfirmed")
        native.call(ROOT, NM, "ActivateConnection", native.dbus.ObjectPath(previous["path"]),
                    native.dbus.ObjectPath(native.device_path), native.dbus.ObjectPath("/"))
        wait_for(native, previous["path"])
    elif not previous and owned and active["profile"] == owned["path"]:
        bind(native, record["device"])
        if created(native, record) != owned:
            raise Refused("the created native profile changed during recovery", "unconfirmed")
        if current(native) != active:
            raise Refused("native connectivity changed during recovery", "unconfirmed")
        native.call(ROOT, NM, "DeactivateConnection", native.dbus.ObjectPath(active["active"]))
        deadline = time.monotonic() + 10
        while current(native)["profile"] != "/":
            if time.monotonic() >= deadline:
                raise Refused("Wi-Fi disconnection recovery was not confirmed", "unconfirmed")
            time.sleep(.1)
    # Volatile profiles may already have disappeared after disconnection.
    owned = created(native, record)
    if owned:
        bind(native, record["device"])
        owned = created(native, record)
        after = current(native)
        if after["profile"] != (previous["path"] if previous else "/") or previous and after["state"] != 2:
            raise Refused("native connectivity changed after recovery; the created profile was preserved", "unconfirmed")
    if owned:
        native.call(owned["path"], SETTINGS, "Delete")
        if created(native, record) is not None:
            raise Refused("the temporary Wi-Fi profile removal was not confirmed", "unconfirmed")
    record["phase"] = "recovered"
    save(folder, token, record)
    return {"status": "succeeded", "receipt": tr("previous Wi-Fi profile is active; the created profile was removed") if previous else
            tr("Wi-Fi is disconnected; the created profile was removed")}


def connect(native, folder, target, password, hidden=None):
    if native.manager in ("wpa_cli", "iwctl"):
        return standalone(native).connect(native, folder, target, password, hidden)
    if native.manager != "nmcli" or getattr(native, "observer", None) is None:
        raise Refused("join a network from a live native Wi-Fi session")
    row = native.selected(target)
    if not row.get("mutable") or row.get("kind") != ("interface" if hidden is not None else "access-point"):
        raise Refused("select a current supported native access point")
    if hidden is not None:
        row = hidden_row(row, hidden)
    identifier, token = str(uuid.uuid4()), uuid.uuid4().hex
    values = settings(native, row, identifier, password)
    active = current(native)
    if active["active"] != "/" and active["state"] != 2:
        raise Refused("the native Wi-Fi connection is still changing; refresh the networks")
    previous = profile(native, active["profile"]) if active["profile"] != "/" else None
    values["user"] = native.dbus.Dictionary({"data": native.dbus.Dictionary({MARKER: token}, signature="ss")}, signature="sv")
    record = {"version": 1, "device": device(native), "uuid": identifier, "previous": previous,
              "created": None, "path": None, "phase": "pending", "intent": intent(values)}
    if hidden is not None:
        record["hidden"] = {key: row[key] for key in ("ssid_hex", "security")}
    save(folder, token, record)
    try:
        native.selected(target)
        bind(native, record["device"])
        if current(native) != active:
            raise Refused("the active native Wi-Fi connection changed; refresh the networks")
        with native.observer.lock:
            epoch = native.observer.epoch
            generations = native.observer.generations.copy()
        # Creation is deliberately separate from activation. Its inactive,
        # non-persistent profile can be reconciled before connectivity changes.
        native.check_selection()
        path, _ = native.call(ROOT + "/Settings", NM + ".Settings", "AddConnection2", values,
            native.dbus.UInt32(2 | 32), native.dbus.Dictionary({}, signature="sv"))
        values.clear()
        record.update(path=str(path), lifetime=[epoch, generations.get(str(path), 0) + 1])
        save(folder, token, record)
        owned = created(native, record)
        if owned is None or owned["path"] != str(path):
            raise Refused("the native service returned a different Wi-Fi profile", "unconfirmed")
        record.update(created=owned, phase="connecting", access_point=row["path"],
                      activated={**owned, "version": owned["version"] + (row["security"] != "open")})
        save(folder, token, record)
        native.selected(target)
        bind(native, record["device"])
        if created(native, record) != owned or current(native) != active:
            raise Refused("native Wi-Fi changed before activation; refresh the networks")
        native.check_selection()
        connection = native.call(ROOT, NM, "ActivateConnection", native.dbus.ObjectPath(path),
            native.dbus.ObjectPath(native.device_path), native.dbus.ObjectPath(row["path"]))
        record["activation"] = str(connection)
        save(folder, token, record)
        result = wait_for(native, str(path), row["path"] if hidden is None else None, str(connection))
        if result["active"] != str(connection) or not connected_network(native, record):
            raise Refused("the native activation was replaced", "unconfirmed")
        native.selected(target)
        bind(native, record["device"])
        expected = created(native, record)
        if expected != record["activated"]:
            raise Refused("the native Wi-Fi activation revision was not confirmed", "unconfirmed")
        record.update(created=expected, phase="connected")
        save(folder, token, record)
        observed, public = profile(native, path, with_settings=True)
        if observed != expected:
            raise Refused("the native Wi-Fi profile changed before persistence", "unconfirmed")
        # The saved profile is a normal one: it connects on its own and follows
        # its network to any of its access points. The hold on connecting and
        # the lock to one access point were for this join alone; saved, they
        # left a network to be picked again after every restart, and a second
        # access point of the same network unused.
        public["connection"].pop("autoconnect", None)
        public["802-11-wireless"].pop("bssid", None)
        # The public nonce identifies this exact persistence transition. A
        # failed CAS cannot claim another writer's version increment as ours.
        public["user"]["data"][MARKER] = uuid.uuid4().hex
        record.update(phase="persisting", persisted={**expected, "version": expected["version"] + 1,
                                                     "digest": public_digest(public)})
        save(folder, token, record)
        native.selected(target)
        bind(native, record["device"])
        if created(native, record) != expected or current(native) != result:
            raise Refused("native Wi-Fi changed before persistence; refresh the networks")
        native.check_selection()
        native.call(path, SETTINGS, "Update2", public,
            native.dbus.UInt32(1 | 64), native.dbus.Dictionary({"version-id": native.dbus.UInt64(expected["version"])}, signature="sv"))
        persisted = profile(native, path)
        if persisted != record["persisted"]:
            raise Refused("native Wi-Fi settings changed during persistence; they were preserved", "unconfirmed")
        record.update(created=persisted, phase="saved")
        save(folder, token, record)
        if bool(native.get(path, SETTINGS, "Unsaved")):
            raise Refused("native Wi-Fi persistence was not confirmed", "unconfirmed")
        final = wait_for(native, str(path), row["path"] if hidden is None else None)
        if final["active"] != str(connection) or not connected_network(native, record):
            raise Refused("the native activation changed after persistence", "unconfirmed")
        bind(native, record["device"])
        record["phase"] = "ready"
        save(folder, token, record)
        return {"status": "succeeded", "receipt": tr("selected Wi-Fi network connected and profile saved"), "undo": token}
    except Exception as exc:
        values.clear()
        try:
            # cancelled, or out of time: what it made is still taken back; failed: in the time it has left
            native.undoing(isinstance(exc, Refused))
            recover(native, folder, token, record)
        except Exception:
            raise Refused(tr("the Wi-Fi join was not confirmed; inspect recovery receipt %s before retrying") % ("wifi-join:" + token), "unconfirmed") from None
        raise Refused(failed(exc, row["security"] != "open", "NetworkManager", hidden is not None,
                             record["previous"] is not None)) from None


def failed(exc, protected, service, unseen=False, back=True):
    """What a join that failed says once what it made is taken back. UNSEEN: a hidden network the service gave up.
    BACK: a connection was in use before the join."""
    if isinstance(exc, Denied):
        return tr("%s denied this account permission to join a network") % service
    told = tr("the Wi-Fi join failed")
    if isinstance(exc, Rejected) and unseen:
        # NetworkManager gives up a name no network answers to as it does a key the network turns down
        told = tr("the hidden network did not connect (check its name and password)" if protected else "the hidden network did not connect (check its name)")
    elif isinstance(exc, Rejected) and protected:
        told = tr("the network did not accept the connection (check its password)")
    return told + restored(back)
