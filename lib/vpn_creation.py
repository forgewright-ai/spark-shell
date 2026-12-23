"""Create inactive native VPN profiles from privately prepared libnm settings.

The human host owns file selection, secure input and single-use authorization.
This module never reads a model-supplied configuration or activates a tunnel.
"""
import pwd
import os
import re
import uuid

from spark_lang import tr
from vpn import NM, ROOT, SETTINGS, Denied, Refused, kind, read_receipt, receipts, save, settings_digest, transaction
from vpn_import import dbus_value


def native_settings(settings, dbus, GLib):
    """Convert the observed bus's typed settings for libnm's own comparison."""
    scalars = {dbus.Boolean: "b", dbus.Byte: "y", dbus.Int16: "n", dbus.UInt16: "q",
               dbus.Int32: "i", dbus.UInt32: "u", dbus.Int64: "x", dbus.UInt64: "t",
               dbus.Double: "d", dbus.String: "s", dbus.ObjectPath: "o", dbus.Signature: "g"}
    def convert(value, expected=None, depth=0):
        if depth > 12:
            raise Refused("the observed native VPN settings are too deeply nested")
        if isinstance(value, dbus.Dictionary):
            signature = str(value.signature)
            children = [GLib.Variant.new_dict_entry(convert(key, signature[0], depth+1),
                        convert(item, signature[1:], depth+1)) for key, item in value.items()]
            result = GLib.Variant.new_array(GLib.VariantType.new("{" + signature + "}"), children)
        elif isinstance(value, dbus.Array):
            signature = str(value.signature)
            result = GLib.Variant.new_array(GLib.VariantType.new(signature),
                [convert(item, signature, depth+1) for item in value])
        elif isinstance(value, dbus.ByteArray):
            result = GLib.Variant("ay", bytes(value))
        elif isinstance(value, dbus.Struct):
            result = GLib.Variant.new_tuple(*[convert(item, depth=depth+1) for item in value])
        elif type(value) in scalars:
            result = GLib.Variant(scalars[type(value)], value)
        else:
            raise Refused("the observed native VPN setting type is unsupported")
        return GLib.Variant.new_variant(result) if expected == "v" else result
    return convert(settings)


@transaction
def create(native, connection, folder=None):
    from gi.repository import GLib, NM as LibNM
    native.check()
    if native.observer is None:
        raise Refused("creating a VPN needs live native observation")
    connection.verify()
    connection.verify_secrets()
    private = dbus_value(connection.to_dbus(LibNM.ConnectionSerializationFlags.ALL), native.dbus)
    public = dbus_value(connection.to_dbus(LibNM.ConnectionSerializationFlags.NO_SECRETS), native.dbus)
    details = public.get("connection", {})
    identifier, protocol = str(details.get("uuid", "")), kind(public)
    if (protocol is None or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", identifier)
        or details.get("autoconnect", True)
        or list(details.get("permissions", [])) != ["user:" + pwd.getpwuid(os.getuid()).pw_name + ":"]):
        raise Refused("prepare an inactive VPN profile for this account before creating it")
    existing = native.snapshot()
    if any(row["uuid"] == identifier for row in existing):
        raise Refused("this prepared VPN was already registered; refresh the profiles")
    folder = receipts() if folder is None else folder
    token = uuid.uuid4().hex
    record = {"version": 1, "action": "create", "phase": "pending", "dispatching": False,
              "bus": native.bus_id, "owner": native.owner, "uuid": identifier, "type": protocol,
              "path": None, "target": None}
    save(folder, token, record)
    native.recovery = "vpn-created:" + token
    try:
        native.check()
        record["dispatching"] = True
        save(folder, token, record)
        with native.observer.lock:
            epoch = native.observer.epoch
            generations = native.observer.generations.copy()
        path, _ = native.call(ROOT + "/Settings", NM + ".Settings", "AddConnection2", private,
            native.dbus.UInt32(1 | 32), native.dbus.Dictionary({}, signature="sv"))
    except Refused:
        if not native.dispatched:
            # Nothing reached the native manager, so there is no creation to undo.
            (folder / (token + ".json")).unlink(missing_ok=True)
            native.recovery = None
        raise
    finally:
        private.clear()
    path = str(path)
    if not re.fullmatch(re.escape(ROOT) + r"/Settings/[0-9]+", path) or any(row["path"] == path for row in existing):
        raise Refused("the native manager did not acknowledge a new VPN profile", "unconfirmed")
    record["path"] = path
    save(folder, token, record)
    version, observed = native.profile(path)
    readback = LibNM.SimpleConnection.new_from_dbus(native_settings(observed, native.dbus, GLib))
    # A newly exported native settings object has its initial revision (1),
    # then its first settings update (2). Later edits, including secret-only
    # edits, cannot become the imported profile's recovery baseline.
    if (version != 2 or not connection.compare(readback, LibNM.SettingCompareFlags.IGNORE_SECRETS)
        or any(value["profile"] == path for value in native.active())
        or bool(native.get(path, SETTINGS, "Unsaved"))):
        raise Refused("the saved VPN profile did not match its prepared state; inspect its current state", "unconfirmed")
    expected_lifetime = [epoch, generations.get(path, 0) + 1]
    if list(native.observer.version(path)) != expected_lifetime:
        raise Refused("the new native VPN profile lifetime is unconfirmed; refresh its state", "unconfirmed")
    record["target"] = {"bus": native.bus_id, "owner": native.owner, "path": path,
                        "uuid": identifier, "type": protocol, "version": version,
                        "digest": settings_digest(observed), "lifetime": expected_lifetime}
    native.profile_matches(record["target"], unchanged=True)
    record["phase"] = "created"
    save(folder, token, record)
    return {"status": "succeeded", "receipt": tr("the VPN profile is saved for this account and remains disconnected"),
            "recovery": native.recovery, "uuid": identifier}


def load(folder, token):
    from vpn_connections import lifetime, object_path
    record = read_receipt(folder, token, "vpn-created")
    try:
        if (set(record) != {"version", "action", "phase", "dispatching", "bus", "owner", "uuid", "type", "path", "target"}
            or type(record["version"]) is not int or record["version"] != 1 or record["action"] != "create"
            or record["phase"] not in ("pending", "created", "removing", "removed")
            or type(record["dispatching"]) is not bool or not re.fullmatch(r"[0-9a-f]{32}", record["bus"])
            or not re.fullmatch(r":[0-9]+\.[0-9]+", record["owner"])
            or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", record["uuid"])
            or record["type"] not in ("wireguard", "openvpn")
            or record["path"] is not None and not object_path(record["path"])):
            raise ValueError()
        target = record["target"]
        if target is None:
            if record["phase"] != "pending":
                raise ValueError()
        elif (set(target) != {"bus", "owner", "uuid", "type", "path", "version", "digest", "lifetime"}
              or any(target[key] != record[key] for key in ("bus", "owner", "uuid", "type", "path"))
              or type(target["version"]) is not int or target["version"] != 2 or not object_path(target["path"])
              or not re.fullmatch(r"[0-9a-f]{64}", target["digest"]) or not lifetime(target["lifetime"])):
            raise ValueError()
        return record
    except (ValueError, TypeError, KeyError):
        raise Refused("the private VPN creation receipt is unavailable") from None


def available(native, record):
    if record["target"] is None or record["phase"] == "removed" or not record["dispatching"]:
        return False
    revision = native.observer.version()
    native.profile_matches(record["target"], unchanged=True)
    active = any(value["profile"] == record["path"] for value in native.active())
    # Native reads can overlap an editor's update. The last profile guard must
    # follow activation discovery; observed lifecycle changes invalidate both.
    native.profile_matches(record["target"], unchanged=True)
    if native.observer.version() != revision:
        raise Refused("native VPN state changed during recovery; refresh its state")
    return not active


@transaction
def recover(native, token, folder=None):
    folder = receipts() if folder is None else folder
    record = load(folder, token)
    native.recovery = token
    native.check()
    if record["bus"] != native.bus_id or record["owner"] != native.owner or native.observer is None:
        raise Refused("the original VPN manager ended; preserve its current profiles")
    if record["target"] is None:
        raise Refused("VPN creation was not verified; select its current native state before removing it", "unconfirmed")
    paths = native.call(ROOT + "/Settings", NM + ".Settings", "ListConnections")
    if record["path"] in paths:
        if record["phase"] == "removed" or not available(native, record):
            raise Refused("the created VPN changed or is active; preserve its current state")
        record["phase"] = "removing"
        save(folder, token.split(":")[1], record)
        if not available(native, record):
            raise Refused("the created VPN changed before recovery")
        native.call(record["path"], SETTINGS, "Delete")
        paths = native.call(ROOT + "/Settings", NM + ".Settings", "ListConnections")
        if record["path"] in paths:
            raise Refused("the created VPN profile removal is unconfirmed", "unconfirmed")
    # Never follow a reused UUID to another object. Report its preservation.
    replaced = False
    for path in paths:
        try:
            replaced = replaced or native.profile(path)[1].get("connection", {}).get("uuid") == record["uuid"]
        except Denied:
            continue  # another account's private profile; its UUID cannot be read
    native.check()
    record["phase"] = "removed"
    save(folder, token.split(":")[1], record)
    return {"status": "partial" if replaced else "succeeded",
            "receipt": (tr("the created VPN is absent; a later native profile was preserved") if replaced else
                        tr("the created VPN profile was removed"))}
