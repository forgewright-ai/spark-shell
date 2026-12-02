#!/usr/bin/env python3
"""IPv4 and IPv6 settings through the active native network manager.

No passwords are read. Undo holds only the selected IP family fields changed here.
Other managers retain ownership; an unsupported owner is a refusal.
"""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time

VERIFY_SECONDS = 5
VERIFY_IPV6_SECONDS = 15  # router discovery, DHCPv6 and duplicate-address detection
FIELDS = ("ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns")


class Refused(Exception):
    def __init__(self, message, status="failed"):
        super().__init__(message)
        self.status = status


def native(*args):
    try:
        result = subprocess.run(["nmcli", "--wait", "15", "--colors", "no", *args],
                                text=True, capture_output=True, stdin=subprocess.DEVNULL,
                                timeout=20, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused("NetworkManager did not answer; check the native connection") from exc
    if result.returncode:
        raise Refused("NetworkManager refused the change; check native permissions and connection settings")
    return result.stdout.strip()


def device_name(value):
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", value):
        raise Refused("choose a native network interface")
    return value


def profile(device):
    value = native("-g", "GENERAL.CON-UUID", "device", "show", device_name(device))
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value):
        raise Refused("this interface has no active NetworkManager profile; its native manager keeps control")
    return value


def identity(device, uuid):
    """Bind a recovery record to this native device and profile incarnation.

    NetworkManager allocates object paths within a service lifetime. The
    bus ID and unique owner distinguish service and bus restarts, including
    a restart which happens to allocate the same paths and UUID again.
    GetSettings is public; this never requests credentials.
    """
    try:
        import dbus
        bus = dbus.SystemBus()
        service = "org.freedesktop.NetworkManager"
        owner = str(bus.get_name_owner(service))
        def call(path, interface, method, *args):
            return bus.get_object(owner, path, introspect=False).get_dbus_method(method, interface)(*args, timeout=5)
        def get(path, interface, key):
            return call(path, "org.freedesktop.DBus.Properties", "Get", interface, key)
        bus_id = str(dbus.Interface(bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
                                    "org.freedesktop.DBus").GetId(timeout=5))
        path = str(call("/org/freedesktop/NetworkManager", service, "GetDeviceByIpIface", device_name(device)))
        active = str(get(path, service + ".Device", "ActiveConnection"))
        connection = str(get(active, service + ".Connection.Active", "Connection"))
        settings = call(connection, service + ".Settings.Connection", "GetSettings")
        if (settings.get("connection", {}).get("uuid") != uuid or
                str(bus.get_name_owner(service)) != owner or
                not re.fullmatch(r"[0-9a-f]{32}", bus_id) or active == "/" or connection == "/"):
            raise ValueError()
        return dict(bus=bus_id, owner=owner, interface=device, device=path, active=active, connection=connection, uuid=uuid)
    except Exception as exc:
        raise Refused("the native connection identity could not be confirmed; refresh its settings") from exc


def revalidate(device, uuid, target):
    if profile(device) != uuid or identity(device, uuid) != target:
        raise Refused("the selected native connection changed; refresh its settings")


def recovery_identity(device, uuid, target):
    """A failed activation may disappear; the device and saved profile may not.

    Address the original object on its original bus owner. Never substitute a
    profile by UUID, or replace a different connection now using the device.
    """
    try:
        import dbus
        bus = dbus.SystemBus()
        service = "org.freedesktop.NetworkManager"
        def call(path, interface, method, *args):
            return bus.get_object(target["owner"], path, introspect=False).get_dbus_method(method, interface)(*args, timeout=5)
        def get(path, interface, key):
            return call(path, "org.freedesktop.DBus.Properties", "Get", interface, key)
        bus_id = str(dbus.Interface(bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
                                    "org.freedesktop.DBus").GetId(timeout=5))
        if bus_id != target["bus"] or str(bus.get_name_owner(service)) != target["owner"]:
            raise ValueError()
        path = str(call("/org/freedesktop/NetworkManager", service, "GetDeviceByIpIface", device_name(device)))
        if path != target["device"] or target["interface"] != device or target["uuid"] != uuid:
            raise ValueError()
        active = str(get(path, service + ".Device", "ActiveConnection"))
        if active != "/" and str(get(active, service + ".Connection.Active", "Connection")) != target["connection"]:
            raise ValueError()
        settings = call(target["connection"], service + ".Settings.Connection", "GetSettings")
        if settings.get("connection", {}).get("uuid") != uuid or str(bus.get_name_owner(service)) != target["owner"]:
            raise ValueError()
        return {**target, "active": active}
    except Exception as exc:
        raise Refused("the original native device or profile changed; recovery leaves the current connection alone") from exc


def recover_live(device, uuid, target, settings):
    """Reconcile the original profile's native retry without replacing a user connection.

    ActivateConnection has no conditional version argument. Calling it after
    an idle-device check could replace a concurrently activated profile.
    Instead, let the native manager own its retry and reapply only an exact,
    active original connection. A disabled retry remains explicitly unconfirmed.
    """
    try:
        import dbus
        bus = dbus.SystemBus()
        properties = dbus.Interface(bus.get_object(target["owner"], target["device"], introspect=False),
                                    "org.freedesktop.DBus.Properties")
        family = family_of(settings)
        deadline = time.monotonic() + VERIFY_IPV6_SECONDS
        while True:
            current = recovery_identity(device, uuid, target)
            if read(uuid, family) != settings:
                raise Refused("the native profile changed during recovery; external settings remain")
            state = int(properties.Get("org.freedesktop.NetworkManager.Device", "State", timeout=5))
            if current["active"] != "/" and state == 100:
                revalidate(device, uuid, current)
                reapply(device, uuid, current)
                verify(device, uuid, settings, current)
                return current
            if time.monotonic() >= deadline:
                raise Refused("prior profile restored; native reconnection is unconfirmed; reconnect it in the native manager")
            time.sleep(.05)
    except Refused:
        raise
    except Exception as exc:
        raise Refused("the original native connection did not confirm recovery activation") from exc


def reference(device, target, family="ipv4"):
    fields(family)
    return ("net6:" if family == "ipv6" else "net:") + device + ":" + hashlib.sha256(json.dumps(target, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def selected_device(value):
    match = re.fullmatch(r"net6?:([A-Za-z0-9_.:-]{1,15}):[0-9a-f]{64}", value)
    if not match:
        raise Refused("select the exact native connection from its current settings")
    return device_name(match[1])


def fields(family):
    if family not in ("ipv4", "ipv6"):
        raise Refused("choose IPv4 or IPv6 settings")
    return tuple(family + key[4:] for key in FIELDS)


def family_of(settings):
    for family in ("ipv4", "ipv6"):
        if isinstance(settings, dict) and set(settings) == set(fields(family)):
            return family
    raise Refused("native recovery needs complete settings from one IP family")


def read(uuid, family="ipv4"):
    return {key: native("--escape", "no", "-g", key, "connection", "show", "uuid", uuid) for key in fields(family)}


def address_data(target, family="ipv4"):
    """Public address attributes needed for exact recovery, never secrets."""
    try:
        import dbus
        obj = dbus.Interface(dbus.SystemBus().get_object(target["owner"], target["connection"], introspect=False),
                             "org.freedesktop.NetworkManager.Settings.Connection")
        result = []
        for value in obj.GetSettings(timeout=5).get(family, {}).get("address-data", []):
            if set(value) - {"address", "prefix", "label"}:
                raise Refused("this address has native attributes that cannot yet be recovered; use its native manager")
            item = {"address": str(value["address"]), "prefix": int(value["prefix"])}
            if "label" in value:
                item["label"] = str(value["label"])
            result.append(item)
        return result
    except Refused:
        raise
    except Exception as exc:
        raise Refused("native address recovery attributes could not be read") from exc


def write(uuid, values, target, before, addresses=None, expected_addresses=None, recovery=False):
    """Update only the requested public fields on the selected native owner.

    Retain all other native settings and address attributes. NetworkManager
    keeps its own secrets; never request them or synthesize a replacement.
    """
    family = family_of(values)
    if family_of(before) != family:
        raise Refused("native settings must use the selected IP family")
    try:
        import dbus
        bus = dbus.SystemBus()
        device = target["interface"]
        guard = recovery_identity if recovery else revalidate
        guard(device, uuid, target)
        obj = dbus.Interface(bus.get_object(target["owner"], target["connection"], introspect=False),
                             "org.freedesktop.NetworkManager.Settings.Connection")
        properties = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
        version = properties.Get("org.freedesktop.NetworkManager.Settings.Connection", "VersionId", timeout=5)
        unsaved = bool(properties.Get("org.freedesktop.NetworkManager.Settings.Connection", "Unsaved", timeout=5))
        if not int(version):
            raise Refused("the native profile cannot guard concurrent updates")
        original = obj.GetSettings(timeout=5)
        if expected_addresses is not None and original.get(family, {}).get("address-data", []) != expected_addresses:
            raise Refused("native address attributes changed before update")
        # Keep the native wire types, including empty arrays and variants.
        # deepcopy drops dbus-python container signatures and cannot safely
        # round-trip otherwise untouched native settings.
        settings = dbus.Dictionary(original, signature="sa{sv}")
        group = dbus.Dictionary(original[family], signature="sv")
        settings[family] = group
        for key in fields(family):
            if values[key] == before[key]:
                continue
            name, value = key.split(".", 1)[1], values[key]
            if name == "addresses":
                kept = {(str(v.get("address")), int(v.get("prefix", 0))): v for v in group.get("address-data", [])}
                if addresses is not None:
                    kept = {(v["address"], v["prefix"]): dbus.Dictionary({
                        k: dbus.UInt32(n) if k == "prefix" else dbus.String(n) for k, n in v.items()}, signature="sv")
                        for v in addresses}
                updated = []
                for entry in value.replace(",", " ").split():
                    address = ipaddress.ip_interface(entry)
                    updated.append(kept.get((str(address.ip), address.network.prefixlen),
                        dbus.Dictionary({"address": str(address.ip), "prefix": dbus.UInt32(address.network.prefixlen)}, signature="sv")))
                group.pop("addresses", None)
                group["address-data"] = dbus.Array(updated, signature="a{sv}")
            elif name == "dns":
                # The public native string form preserves DoT server names
                # when restoring an existing profile. Legacy integers cannot.
                group.pop("dns", None)
                group["dns-data"] = dbus.Array(value.replace(",", " ").split(), signature="s")
            elif name == "ignore-auto-dns":
                group[name] = dbus.Boolean(value == "yes")
            elif name == "gateway":
                # The legacy address tuple overrides the separate gateway.
                group.pop("addresses", None)
                if value:
                    group[name] = dbus.String(value)
                else:
                    group.pop(name, None)
            else:
                group[name] = dbus.String(value)
        guard(device, uuid, target)
        if obj.GetSettings(timeout=5) != original or read(uuid, family) != before:
            raise Refused("the native connection changed before update")
        guard(device, uuid, target)
        obj.Update2(settings, dbus.UInt32((2 if unsaved else 1) | 64),
                    dbus.Dictionary({"version-id": dbus.UInt64(version)}, signature="sv"), timeout=15)
    except Refused:
        raise
    except Exception as exc:
        raise Refused("the selected native connection did not confirm the update") from exc


def reapply(device, uuid, target):
    """Address the selected native device, preserving external IP state."""
    try:
        import dbus
        bus = dbus.SystemBus()
        revalidate(device, uuid, target)
        obj = dbus.Interface(bus.get_object(target["owner"], target["device"], introspect=False),
                             "org.freedesktop.NetworkManager.Device")
        _, version = obj.GetAppliedConnection(dbus.UInt32(0), timeout=5)
        revalidate(device, uuid, target)
        obj.Reapply(dbus.Dictionary({}, signature="sa{sv}"), dbus.UInt64(version), dbus.UInt32(1), timeout=15)
    except Refused:
        raise
    except Exception as exc:
        raise Refused("the native device did not confirm reapply; inspect connection recovery") from exc


def applied_policy(device, uuid, family="ipv4"):
    """Read the selected device's applied public policy, never credentials."""
    try:
        import dbus
        target = identity(device, uuid)
        obj = dbus.Interface(dbus.SystemBus().get_object(target["owner"], target["device"], introspect=False),
                             "org.freedesktop.NetworkManager.Device")
        settings, _ = obj.GetAppliedConnection(dbus.UInt32(0), timeout=5)
        if str(settings.get("connection", {}).get("uuid")) != uuid:
            raise Refused("the applied network connection changed")
        group = settings[family]
        dns = group.get("dns-data")
        if dns is None:
            dns = ([str(ipaddress.IPv4Address(socket.ntohl(int(value)))) for value in group.get("dns", [])]
                   if family == "ipv4" else [str(ipaddress.IPv6Address(bytes(value))) for value in group.get("dns", [])])
        return {family + ".method": str(group.get("method", "")),
                family + ".ignore-auto-dns": "yes" if group.get("ignore-auto-dns", False) else "no",
                family + ".dns": ",".join(str(value) for value in dns)}
    except Refused:
        raise
    except Exception as exc:
        raise Refused("the applied network policy could not be read") from exc


def ipv6_addresses(device):
    """Kernel readback excludes tentative addresses and failed DAD."""
    try:
        # Without -6, an existing interface with IPv6 disabled still has a
        # row. An empty filtered listing cannot distinguish it from removal.
        result = subprocess.run(["ip", "-j", "address", "show", "dev", device_name(device)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5, check=True)
        links = json.loads(result.stdout)
        if len(links) != 1 or links[0]["ifname"] != device:
            raise ValueError()
        return {str(ipaddress.IPv6Interface(str(item["local"]) + "/" + str(item["prefixlen"])))
                for item in links[0].get("addr_info", []) if item.get("family") == "inet6"
                and not item.get("tentative", False) and not item.get("dadfailed", False)}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        raise Refused("the kernel IPv6 addresses could not be confirmed") from exc


def verify(device, uuid, expected, target=None):
    """Wait for asynchronous native reapply, while refusing a changed target."""
    family = family_of(expected)
    live_family = "IP4" if family == "ipv4" else "IP6"
    deadline = time.monotonic() + (VERIFY_IPV6_SECONDS if family == "ipv6" else VERIFY_SECONDS)
    def entries(value):
        return set(value.replace(",", " ").split())
    while True:
        if target is not None:
            revalidate(device, uuid, target)
        if profile(device) != uuid or read(uuid, family) != expected:
            raise Refused("the native connection changed during verification")
        live = {key: native("--escape", "no", "-g", key, "device", "show", device)
                for key in (live_family + ".ADDRESS", live_family + ".GATEWAY", live_family + ".DNS")}
        policy = applied_policy(device, uuid, family)
        reason = ""
        addresses = entries(live[live_family + ".ADDRESS"])
        method = expected[family + ".method"]
        if family == "ipv6":
            addresses &= ipv6_addresses(device)
            if method != "link-local":
                addresses = {entry for entry in addresses if not ipaddress.IPv6Interface(entry).ip.is_link_local}
        if (not addresses and method != "disabled") or not entries(expected[family + ".addresses"]).issubset(addresses):
            reason = "the live " + family.replace("ipv", "IPv") + " address could not be confirmed"
        elif expected[family + ".method"] == "manual" and entries(expected[family + ".gateway"]) != entries(live[live_family + ".GATEWAY"]):
            reason = "the live " + family.replace("ipv", "IPv") + " gateway could not be confirmed"
        elif (expected[family + ".ignore-auto-dns"] == "yes" or expected[family + ".method"] == "manual") and {v.split("#", 1)[0] for v in entries(expected[family + ".dns"])} != {v.split("#", 1)[0] for v in entries(live[live_family + ".DNS"])}:
            reason = "the live " + family.replace("ipv", "IPv") + " DNS servers could not be confirmed"
        elif any((list(dict.fromkeys(expected[key].replace(",", " ").split())) != value.replace(",", " ").split())
                 if key == family + ".dns" else expected[key] != value for key, value in policy.items()):
            reason = "the applied " + family.replace("ipv", "IPv") + " method or DNS policy could not be confirmed"
        if profile(device) != uuid or read(uuid, family) != expected:
            raise Refused("the native connection changed during verification")
        if target is not None:
            revalidate(device, uuid, target)
        if not reason:
            return
        if time.monotonic() >= deadline:
            raise Refused(reason)
        time.sleep(0.05)


def changes(action, values, family="ipv4"):
    fields(family)
    version = 4 if family == "ipv4" else 6
    if action == "auto" and not values:
        return {family + ".method": "auto", family + ".addresses": "", family + ".gateway": ""}
    if action == "address" and len(values) == 2:
        address, gateway = values
        try:
            if "/" not in address or "%" in address or "%" in gateway:
                raise ValueError()
            net = ipaddress.ip_interface(address)
            if (net.version != version or version == 6 and net.ip.is_link_local
                    or net.ip.is_unspecified or net.ip.is_multicast or net.ip.is_loopback):
                raise ValueError()
            if gateway != "none":
                route = ipaddress.ip_address(gateway)
                if (route.version != version or route.is_unspecified or route.is_multicast or route.is_loopback or route == net.ip
                        or not (route in net.network or version == 6 and route.is_link_local)):
                    raise ValueError()
        except ValueError as exc:
            raise Refused("use an " + family.replace("ipv", "IPv") + " address with prefix and an on-link gateway, or none") from exc
        return {family + ".method": "manual", family + ".addresses": str(net), family + ".gateway": "" if gateway == "none" else str(route)}
    if action == "dns" and len(values) == 1:
        if values[0] == "auto":
            return {family + ".dns": "", family + ".ignore-auto-dns": "no"}
        try:
            servers = [ipaddress.ip_address(x) for x in values[0].split(",")]
            if not 1 <= len(servers) <= 3 or any(x.version != version or x.is_unspecified or x.is_multicast or "%" in str(x) for x in servers):
                raise ValueError()
        except ValueError as exc:
            raise Refused("DNS is auto or one to three " + family.replace("ipv", "IPv") + " addresses separated by commas") from exc
        return {family + ".dns": ",".join(map(str, servers)), family + ".ignore-auto-dns": "yes"}
    raise Refused("network settings take address, auto or dns with their values")


def ours(found, before, after):
    family = family_of(after)
    # What the native manager may do to our write: give a list back with each entry once and its own separator,
    # and drop a new gateway from a profile that is never the default route. Anything else is another editor's.
    def entries(value):
        return list(dict.fromkeys(value.replace(",", " ").split()))
    return all(entries(found[key]) == entries(after[key])
               or key == family + ".gateway" and not found[key] and after[key] != before[key] for key in fields(family))


def save(folder, token, record):
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(folder, 0o700)
    fd, tmp = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, folder / (token + ".json"))
        directory = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(tmp).unlink(missing_ok=True)


def recover_failed_activation(folder, token, record):
    """Recover a pending write even when its original activation has ended."""
    device, uuid, target = record["device"], record["uuid"], record["target"]
    before, after = record["before"], record["after"]
    family = family_of(before)
    recovery_identity(device, uuid, target)
    current = read(uuid, family)
    previous_addresses = record.get("addresses_before")
    if current == before:
        if previous_addresses is not None and address_data(target, family) != previous_addresses:
            raise Refused("native address attributes changed; recovery leaves them alone")
    else:
        if not ours(current, before, after):
            raise Refused("network settings changed since this receipt; recovery leaves them alone")
        if previous_addresses is not None and address_data(target, family) != record["addresses_after"]:
            raise Refused("native address attributes changed; recovery leaves them alone")
        write(uuid, before, target, current, previous_addresses, record.get("addresses_after"), recovery=True)
    record["restored"] = True
    save(folder, token, record)
    recover_live(device, uuid, target, before)
    if previous_addresses is not None and address_data(target, family) != previous_addresses:
        raise Refused("previous native address attributes could not be confirmed")
    record["status"] = "rolled_back"
    save(folder, token, record)
    return {"receipt": "previous native network settings confirmed on " + device}


def apply(folder, device, uuid, before, after, target=None, addresses=None):
    family = family_of(before)
    if family_of(after) != family:
        raise Refused("native settings must use the selected IP family")
    target = identity(device, uuid) if target is None else target
    revalidate(device, uuid, target)
    if before == after:
        verify(device, uuid, after, target)
        return {"receipt": "network settings already match"}
    token = hashlib.sha256(os.urandom(32)).hexdigest()
    record = {"device": device, "uuid": uuid, "target": target, "before": before, "after": after, "ready": False}
    previous_addresses = None
    if before[family + ".addresses"] != after[family + ".addresses"]:
        previous_addresses = address_data(target, family)
        record["addresses_before"] = previous_addresses
        wanted = list(dict.fromkeys(str(ipaddress.ip_interface(v)) for v in after[family + ".addresses"].replace(",", " ").split()))
        kept = {v["address"] + "/" + str(v["prefix"]): v for v in
                (previous_addresses if addresses is None else addresses)}
        record["addresses_after"] = [kept.get(v, {"address": str(ipaddress.ip_interface(v).ip),
            "prefix": ipaddress.ip_interface(v).network.prefixlen}) for v in wanted]
    save(folder, token, record)  # a crash leaves recovery evidence before any native write
    attempted = after
    try:
        if profile(device) != uuid or read(uuid, family) != before:
            raise Refused("the native connection changed; read its settings again")
        revalidate(device, uuid, target)
        if previous_addresses is not None and address_data(target, family) != previous_addresses:
            raise Refused("native address attributes changed before update")
        write(uuid, after, target, before, addresses, previous_addresses)
        revalidate(device, uuid, target)
        written = read(uuid, family)
        if not ours(written, before, after):  # another editor's change is never taken for our write
            raise Refused("the native connection changed during apply")
        if previous_addresses is not None and address_data(target, family) != record["addresses_after"]:
            raise Refused("native address attributes changed during apply")
        attempted = written  # our write in its native form; undo compares with it
        record["after"] = attempted
        save(folder, token, record)
        revalidate(device, uuid, target)
        reapply(device, uuid, target)
        verify(device, uuid, attempted, target)
        if previous_addresses is not None and address_data(target, family) != record["addresses_after"]:
            raise Refused("native address attributes changed during verification")
    except Refused as exc:
        # Restore only fields still equal to our attempted write. External edits win.
        try:
            retry = False
            try:
                revalidate(device, uuid, target)
            except Refused:
                recovery_identity(device, uuid, target)
                retry = True
            if retry:
                recover_failed_activation(folder, token, record)
                raise Refused(str(exc) + "; previous settings restored") from exc
            current = read(uuid, family)
            if current == before and (previous_addresses is None or address_data(target, family) == previous_addresses):
                raise Refused(str(exc) + "; previous profile settings remain") from exc
            if not ours(current, before, attempted):
                raise Refused(str(exc) + "; the connection changed again, so inspect it in the native manager") from exc
            revalidate(device, uuid, target)
            if previous_addresses is not None and address_data(target, family) != record["addresses_after"]:
                raise Refused("native address attributes changed again; inspect recovery in the native manager")
            write(uuid, before, target, current, previous_addresses, record.get("addresses_after"))
            revalidate(device, uuid, target)
            reapply(device, uuid, target)
            verify(device, uuid, before, target)
            if previous_addresses is not None and address_data(target, family) != previous_addresses:
                raise Refused("previous native address attributes could not be confirmed")
        except Refused as recovery:
            if record.get("status") == "rolled_back":
                raise
            record["status"] = "unconfirmed"
            save(folder, token, record)
            raise Refused(str(recovery), "unconfirmed") from exc
        record["status"] = "rolled_back"
        save(folder, token, record)
        raise Refused(str(exc) + "; previous settings restored") from exc
    record["after"] = attempted
    record["ready"] = True
    record["status"] = "succeeded"
    save(folder, token, record)
    return {"receipt": "native network settings applied to " + device, "undo": token}


def dhcpcd_helper():
    # the file beside this one that talks to dhcpcd. It was renamed once (v0.137) and its old name stayed here:
    # every network step on a dhcpcd machine then found no helper. The tests ask that this names a file
    return Path(__file__).with_name("dhcp.py")


@contextmanager
def terminal_authentication():
    """A temporary native agent talks only to the person's controlling TTY.

    Registration belongs only to this short-lived calling process. Neither
    prompts nor answers use the protocol, captured output or lifetime pipe.
    """
    tty = None
    agent = None
    ready = notify = None
    try:
        if os.geteuid() != 0:
            try:
                tty = open('/dev/tty', 'r+b', buffering=0)
                started = Path('/proc/self/stat').read_text().rpartition(') ')[2].split()[19]
                if not started.isdecimal():
                    raise ValueError()
                ready, notify = os.pipe()
                # The unprivileged agent dies even if this caller is killed
                # abruptly. This wrapper immediately execs the native binary.
                guard = ('import ctypes,os,signal,sys; '
                         'libc=ctypes.CDLL(None); '
                         'ok=libc.prctl(1,signal.SIGTERM,0,0,0)==0 and os.getppid()==int(sys.argv[1]); '
                         'sys.exit(1) if not ok else os.execvp("pkttyagent",["pkttyagent",*sys.argv[2:]])')
                agent = subprocess.Popen([sys.executable, '-I', '-c', guard, str(os.getpid()),
                    '--process', f'{os.getpid()},{started}',
                    '--notify-fd', str(notify)], stdin=tty, stdout=tty, stderr=tty, pass_fds=(notify,))
                os.close(notify)
                notify = None
                # The native agent closes notify after registration. A failure
                # leaves pkexec to use an existing native agent or deny safely.
                select.select([ready], [], [], 5)
            except (OSError, ValueError, IndexError):
                pass
        yield
    finally:
        if agent is not None:
            if agent.poll() is None:
                agent.terminate()
            try:
                agent.wait(timeout=2)
            except subprocess.TimeoutExpired:
                agent.kill()
                agent.wait(timeout=2)
        for fd in (ready, notify):
            if fd is not None:
                os.close(fd)
        if tty is not None:
            tty.close()


def privileged_dhcp(options, action, device, values):
    """Only the installed root-owned helper crosses the OS permission boundary.

    Its stdin remains open until this caller exits or cancels. The helper has
    its own deadline and watches the pipe, so an unprivileged caller need not
    have permission to signal a process after pkexec changes its UID.
    """
    # The public CLI also runs under -I. Append its own helpers after Python's
    # standard library; privileged execution still uses only the fixed path.
    sys.path.append(str(Path(__file__).resolve().parent))
    from network_root import HELPER, installation
    try:
        installation()
    except (OSError, ValueError) as exc:
        raise Refused('install the native network permission helper with spark-shell on desktop') from exc
    command = [str(HELPER), *options, action, device, *values]
    if os.geteuid() != 0:
        command = ['pkexec', '--disable-internal-agent', *command]
    with terminal_authentication():
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, env={**os.environ, 'LC_ALL': 'C'})
        try:
            process.wait(timeout=50)
            output = process.stdout.read(65537)
            error = process.stderr.read(65537)
            if len(output) > 65536 or len(error) > 65536:
                raise Refused('the native network helper returned too much data', 'unconfirmed')
            if process.returncode in (126, 127) and not output.strip():
                message = ('native administrator authentication was cancelled' if process.returncode == 126 else
                           'native administrator authentication was denied or no authentication agent is available')
                status = 'cancelled' if process.returncode == 126 else 'failed'
                return subprocess.CompletedProcess(command, process.returncode, json.dumps({'status': status}), message)
            return subprocess.CompletedProcess(command, process.returncode, output, error)
        finally:
            process.stdin.close()
            if process.poll() is None:
                try:
                    process.terminate()  # ends a pending unprivileged native authentication prompt
                except (PermissionError, ProcessLookupError):
                    pass  # after elevation, the lifetime pipe cancels the root helper
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                # The root helper's independent deadline is the final bound; no
                # signal permission or cached administrator credential is assumed.
                pass
            process.stdout.close()
            process.stderr.close()


def dhcpcd(folder, action, device, values, check=False):
    helper = dhcpcd_helper()
    receipt = None
    if action != "show" and not check:
        receipt = hashlib.sha256(os.urandom(32)).hexdigest()
        save(folder, receipt, {"backend": "dhcpcd"})  # recoverable even if the helper or caller is interrupted
    options = ["--check"] if check else ["--receipt", receipt] if receipt else []
    try:
        if action == 'show' or check and action != 'restore':
            # Public ownership/configuration checks run without elevation.
            command = [sys.executable, "-I", str(helper), *options, action, device, *values]
            result = subprocess.run(command, text=True, capture_output=True,
                                    stdin=subprocess.DEVNULL, timeout=50)
        else:
            # Recovery checks include the root-private receipt and current
            # native target. Missing native authorization fails closed; a
            # local pointer alone can never validate an undo operation.
            result = privileged_dhcp(options, action, device, values)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused("the native dhcpcd helper did not answer; inspect its recovery receipt", "unconfirmed") from exc
    if result.returncode:
        try:
            status = json.loads(result.stdout).get("status", "failed")
        except (ValueError, AttributeError):
            status = "failed"
        raise Refused(result.stderr.strip() or "native dhcpcd permission is required", status)
    try:
        output = json.loads(result.stdout)
        if "undo" in output:
            save(folder, output["undo"], {"backend": "dhcpcd"})
        elif receipt:
            (folder / (receipt + ".json")).unlink(missing_ok=True)
        return output
    except (ValueError, TypeError, KeyError) as exc:
        raise Refused("the native dhcpcd helper returned an invalid receipt") from exc


@contextmanager
def mutation_lock(folder):
    """Serialize our writers; flock releases on exit, signals and crashes."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(folder / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Refused("another network change is still running; inspect it before retrying") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def run(folder, action, device, values, check=False):
    if action in ("show", "show6") or check:
        return run_locked(folder, action, device, values, check)
    with mutation_lock(folder):
        return run_locked(folder, action, device, values)


def run_locked(folder, action, device, values, check=False):
    if action == "restore":
        if values or not re.fullmatch(r"[0-9a-f]{64}", device):
            raise Refused("choose an undo receipt from a network change")
        try:
            record = json.loads((folder / (device + ".json")).read_text())
            if record.get("backend") == "dhcpcd":
                return dhcpcd(folder, action, device, values, check)
            family = family_of(record["before"])
            if family_of(record["after"]) != family:
                raise ValueError()
            old = record["before"]
            now = record["after"]
            token = device
            device = device_name(record["device"])
            uuid = record["uuid"]
            target = record.get("target")
            if not isinstance(target, dict):
                raise Refused("this older receipt has no native device identity; inspect recovery in the native manager")
            try:
                revalidate(device, uuid, target)
            except Refused:
                if record["ready"]:
                    raise
                recovery_identity(device, uuid, target)
                current = read(uuid, family)
                if current != old and not ours(current, old, now):
                    raise Refused("network settings changed since this receipt; undo leaves those changes alone")
                if "addresses_after" in record and address_data(target, family) != record[
                        "addresses_before" if current == old else "addresses_after"]:
                    raise Refused("native address attributes changed since this receipt; undo leaves them alone")
                if check:
                    return {}
                try:
                    return recover_failed_activation(folder, token, record)
                except Refused as exc:
                    record["status"] = "unconfirmed"
                    save(folder, token, record)
                    raise Refused(str(exc), "unconfirmed") from exc
            current = read(uuid, family)
            if "addresses_after" in record:
                expected_addresses = record["addresses_before"] if not record["ready"] and current == old else record["addresses_after"]
                if address_data(target, family) != expected_addresses:
                    raise Refused("native address attributes changed since this receipt; undo leaves them alone")
            if not record["ready"] and uuid == record["uuid"] and current == old:
                revalidate(device, uuid, target)
                if check:
                    return {}
                reapply(device, uuid, target)
                verify(device, uuid, old, target)
                return {"receipt": "previous native network settings confirmed on " + device}
            if uuid != record["uuid"] or (current != now and
                    (record["ready"] or not ours(current, old, now))):
                raise Refused("network settings changed since this receipt; undo leaves those changes alone")
            now = current  # an interrupted write can precede the normalized receipt
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise Refused("that network undo receipt is not available") from exc
        revalidate(device, uuid, target)
        return {} if check else apply(folder, device, uuid, now, old, target, record.get("addresses_before"))
    family = "ipv6" if action == "show6" or device.startswith("net6:") else "ipv4"
    if action == "show6":
        action = "show"
    selection = device
    device = device_name(device) if action == "show" else selected_device(selection)
    update = None if action == "show" else changes(action, values, family)
    try:
        uuid = profile(device)
    except Refused:
        if family == "ipv6":
            raise Refused("this IPv6 interface needs an active native NetworkManager profile")
        if sys.platform == "linux" and any(Path(p).is_socket() for p in ("/run/dhcpcd/unpriv.sock", "/run/dhcpcd/sock")):
            return dhcpcd(folder, action, selection, values, check)
        raise
    target = identity(device, uuid)
    if action != "show" and reference(device, target, family) != selection:
        raise Refused("the selected native connection changed; refresh its settings")
    before = read(uuid, family)
    revalidate(device, uuid, target)
    if action == "show":
        return {"device": device, "profile": uuid, "settings": before, "target": reference(device, target, family)}
    if before[family + ".method"] not in (("auto", "manual", "dhcp", "disabled", "link-local") if family == "ipv6" else ("auto", "manual")):
        raise Refused("this connection uses a special native mode; change it in the native manager")
    if check:
        return {}
    return apply(folder, device, uuid, before, {**before, **update}, target)


def main():
    def stopped(signum, _):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, stopped)
    signal.signal(signal.SIGHUP, stopped)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("action", choices=("show", "show6", "address", "auto", "dns", "restore"))
    parser.add_argument("device")
    parser.add_argument("values", nargs="*")
    args = parser.parse_args()
    try:
        if args.check:
            if args.action == "restore":
                if args.values or not re.fullmatch(r"[0-9a-f]{64}", args.device):
                    raise Refused("choose a network undo receipt")
            else:
                selected_device(args.device)
                changes(args.action, args.values, "ipv6" if args.device.startswith("net6:") else "ipv4")
            run(args.state, args.action, args.device, args.values, check=True)
            return 0
        print(json.dumps(run(args.state, args.action, args.device, args.values)))
        return 0
    except (Refused, OSError) as exc:
        print(json.dumps({"status": getattr(exc, "status", "unconfirmed")}))
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
