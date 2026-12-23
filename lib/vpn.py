#!/usr/bin/env python3
"""Native VPN profiles and public configuration, without credential discovery.

NetworkManager owns WireGuard and its installed OpenVPN plugin. Profile names
are presentation only. Mutations require a continuously observed selection and
native permission; no command-line authentication or alternative root path.
"""
import hashlib
from functools import wraps
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import stat
import time
import uuid

from network import Refused, canonical_ip_settings, save, terminal_authentication
from spark_lang import tr
from wifi_session import Lifetime as NetworkLifetime, SessionEnded
import vpn_ip

NM = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/NetworkManager"
SETTINGS = NM + ".Settings.Connection"
ACTIVE = NM + ".Connection.Active"
PROPERTIES = "org.freedesktop.DBus.Properties"
OPENVPN = NM + ".openvpn"
MARKER = "org.forgewright.spark-shell.vpn-change"


class Denied(Refused):
    """The native manager refused this account; nothing was carried out."""


def transaction(method):
    """A cancelled request may already have committed; retain its recovery ID."""
    @wraps(method)
    def run(self, *args, **kwargs):
        previous = getattr(self, "dispatched", False), getattr(self, "recovery", None)
        deadline = self.deadline
        self.deadline = min(deadline, time.monotonic() + 40)
        self.dispatched, self.recovery = False, None
        try:
            # Register before native target validation. Registration can take
            # time; it must never open a new gap after the final identity guard.
            # The native operation alone decides whether OS credentials are
            # required, and its agent handles them outside domain transport.
            with terminal_authentication():
                return method(self, *args, **kwargs)
        except Refused as exc:
            if self.dispatched:
                exc.status = "unconfirmed"
            if self.recovery:
                exc.recovery = self.recovery
            raise
        except Exception as exc:
            message = ("VPN recovery storage is unavailable" if isinstance(exc, OSError) else
                       "the native VPN operation could not be confirmed")
            refused = Refused(message, "unconfirmed" if self.dispatched else "failed")
            if self.recovery:
                refused.recovery = self.recovery
            raise refused from None
        finally:
            self.dispatched, self.recovery = previous
            self.deadline = deadline
    return run


def receipts():
    base = os.environ.get("XDG_STATE_HOME") or ""
    if not os.path.isabs(base):   # empty or relative is unset: never a folder under where this ran
        base = str(Path.home() / ".local/state")
    return Path(base) / "spark-shell/vpn"


def read_receipt(folder, token, prefix):
    if not isinstance(token, str) or not re.fullmatch(re.escape(prefix) + r":[0-9a-f]{32}", token):
        raise Refused("choose an exact VPN recovery receipt")
    try:
        fd = os.open(folder / (token.split(":")[1] + ".json"), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 32768):
                raise ValueError()
            data = stream.read(32769)
            if len(data) > 32768:
                raise ValueError()
            record = json.loads(data)
        if not isinstance(record, dict):
            raise ValueError()
        return record
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused("the private VPN recovery receipt is unavailable") from None


def load(folder, token):
    record = read_receipt(folder, token, "vpn-recovery")
    try:
        if (set(record) != {"version", "phase", "dispatching", "action", "value", "before", "after", "previous_marker", "marker", "target"}
            or record["version"] != 1 or type(record["dispatching"]) is not bool
            or record["phase"] not in ("pending", "ready", "restoring", "restored")
            or record["marker"] != token.split(":")[1]
            or record["previous_marker"] is not None and not re.fullmatch(r"[0-9a-f]{32}", record["previous_marker"])):
            raise ValueError()
        target = record["target"]
        if (set(target) != {"bus", "owner", "path", "uuid", "type", "lifetime"}
            or not re.fullmatch(r"[0-9a-f]{32}", target["bus"])
            or not re.fullmatch(r":[0-9]+\.[0-9]+", target["owner"])
            or not re.fullmatch(r"(?:/[A-Za-z0-9_]+)+", target["path"])
            or not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", target["uuid"])
            or not isinstance(target["lifetime"], list) or len(target["lifetime"]) != 2
            or not re.fullmatch(r"[0-9a-f]{32}", target["lifetime"][0])
            or type(target["lifetime"][1]) is not int or target["lifetime"][1] < 0):
            raise ValueError()
        value = validate(target["type"], record["action"], record["value"])
        if record["after"] != desired(target["type"], record["action"], value):
            raise ValueError()
        validate_fields(target["type"], record["action"], value, record["before"])
        return record
    except (OSError, ValueError, KeyError, TypeError, Refused):
        raise Refused("the private VPN recovery receipt is unavailable") from None


def kind(settings):
    connection_type = settings.get("connection", {}).get("type")
    if connection_type == "wireguard":
        return "wireguard"
    if connection_type == "vpn" and settings.get("vpn", {}).get("service-type") == OPENVPN:
        return "openvpn"
    return None


def settings_digest(settings):
    # GetSettings excludes native secrets. The timestamp is native history and
    # changes independently of settings revisions; every configuration field
    # remains bound without putting plugin data in a receipt.
    value = {group: {key: value for key, value in fields.items()
                    if (group, key) != ("connection", "timestamp")}
             for group, fields in settings.items()}
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
        default=lambda value: list(value) if isinstance(value, (bytes, bytearray)) else value).encode()).hexdigest()


def host(value):
    """One literal address or DNS name; no URI, userinfo or OpenVPN option."""
    if not isinstance(value, str) or not value or len(value) > 253:
        raise Refused("enter a VPN server address or DNS name")
    try:
        address = ipaddress.ip_address(value)
        if address.is_unspecified or address.is_multicast or address.is_loopback or "%" in value:
            raise ValueError()
        return str(address)
    except ValueError:
        # Resolvers read a numeric last label (0x7f.1, 0x0) as an IPv4 address.
        if ":" in value or re.fullmatch(r"[0-9.]+", value) or re.fullmatch(
                r"[0-9]+|0[xX][0-9a-fA-F]*", value.rstrip(".").rpartition(".")[2]):
            raise Refused("enter a valid VPN server address") from None
    if not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
               for label in value.rstrip(".").split(".")):
        raise Refused("enter a valid VPN server DNS name")
    return value.lower().rstrip(".")


def port(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise Refused("the VPN server port must be between 1 and 65535")
    return value


def public_key(value):
    import base64
    try:
        if not isinstance(value, str) or len(value) != 44:
            raise ValueError()
        raw = base64.b64decode(value, validate=True)
        if len(raw) != 32 or not any(raw) or base64.b64encode(raw).decode() != value:
            raise ValueError()
        return value
    except ValueError:
        raise Refused("choose a valid WireGuard peer public key") from None


def endpoint(value):
    if not isinstance(value, dict) or set(value) != {"host", "port"}:
        raise Refused("a VPN endpoint needs only its host and port")
    name, number = host(value["host"]), port(value["port"])
    return ("[" + name + "]" if ":" in name else name) + ":" + str(number)


def observed_endpoint(value):
    match = re.fullmatch(r"(?:\[([^\]]+)\]|([^:\s]+)):([0-9]+)", str(value))
    if not match:
        raise Refused("the native WireGuard endpoint cannot be safely recovered")
    return endpoint({"host": match[1] or match[2], "port": int(match[3])})


def observed_remotes(data):
    """NM's OpenVPN remote list: "host[:port[:proto]]" items, IPv6 hosts in brackets."""
    result = []
    for item in re.split(r"[\s,]+", str(data.get("remote", "")).strip()):
        match = re.fullmatch(r"(?:\[([^\]]+)\]|([^:\[\]]+))(?::([0-9]+)(?::(udp[46]?|tcp[46]?(?:-client)?))?)?", item)
        if not match:
            raise Refused("the native OpenVPN server cannot be safely shown")
        address = endpoint({"host": match[1] or match[2], "port": int(match[3] or data.get("port", "1194"))})
        result.append((address, match[4][:3] if match[4] else "tcp" if data.get("proto-tcp") == "yes" else "udp"))
    return result


def public_peer(peer):
    try:
        key = public_key(str(peer.get("public-key", "")))
    except Refused:
        key = "unavailable"
    try:
        address = observed_endpoint(peer["endpoint"]) if peer.get("endpoint") else ""
    except Refused:
        address = "configured by the native profile"
    try:
        # WireGuard ignores host bits: 0.0.0.1/0 routes everything.
        allowed = [str(ipaddress.ip_network(str(ip), strict=False)) for ip in peer.get("allowed-ips", [])]
    except (TypeError, ValueError):
        # Unknown networks are never offered as an empty list to edit.
        key, allowed = "unavailable", []
    return {"public_key": key, "endpoint": address, "allowed_ips": allowed}


def validate(protocol, action, value):
    """Validate the complete public request before reading or mutating a target."""
    if protocol not in ("wireguard", "openvpn"):
        raise Refused("choose a WireGuard or OpenVPN profile")
    if action in vpn_ip.ACTIONS:
        return vpn_ip.validate(protocol, action, value)
    if action == "endpoint":
        fields = {"host", "port", "peer"} if protocol == "wireguard" else {"host", "port", "transport"}
        if not isinstance(value, dict) or set(value) != fields:
            raise Refused("the VPN endpoint fields are incomplete or unknown")
        result = {"host": host(value["host"]), "port": port(value["port"])}
        if protocol == "wireguard":
            result["peer"] = public_key(value["peer"])
        elif value["transport"] in ("udp", "tcp"):
            result["transport"] = value["transport"]
        else:
            raise Refused("OpenVPN transport must be udp or tcp")
        return result
    if action == "dns":
        if not isinstance(value, dict) or set(value) != {"family", "servers"} or value["family"] not in (4, 6):
            raise Refused("choose an IP family and its DNS servers")
        servers = value["servers"]
        if servers != "auto":
            if not isinstance(servers, list) or not 1 <= len(servers) <= 3:
                raise Refused("enter up to three VPN DNS servers, or auto")
            try:
                servers = [str(ipaddress.ip_address(s)) for s in servers]
                if len(set(servers)) != len(servers) or any(
                    ipaddress.ip_address(s).version != value["family"] or
                    ipaddress.ip_address(s).is_unspecified or ipaddress.ip_address(s).is_multicast or
                    ipaddress.ip_address(s).is_loopback or "%" in s for s in servers):
                    raise ValueError()
            except (TypeError, ValueError):
                raise Refused("enter valid DNS addresses for the selected IP family") from None
        return {"family": value["family"], "servers": servers}
    raise Refused("choose a supported public VPN setting")


def public(settings):
    """An allowlist, never a dump of plugin data, certificate paths or keys."""
    protocol = kind(settings)
    if protocol is None:
        raise Refused("that native profile is not a supported VPN")
    result = {"type": protocol, "name": str(settings["connection"].get("id", "VPN")),
              "interface": str(settings["connection"].get("interface-name", ""))}
    for family in ("ipv4", "ipv6"):
        ip = settings.get(family, {})
        result[family] = {"method": str(ip.get("method", "")),
                          "automatic_dns": not bool(ip.get("ignore-auto-dns", False))}
    if protocol == "wireguard":
        # Public peer keys identify the configured peer. Preshared keys and
        # private keys are neither requested nor copied into an observation.
        result["peers"] = [public_peer(peer) for peer in settings.get("wireguard", {}).get("peers", [])]
    else:
        data = settings.get("vpn", {}).get("data", {})
        # Even native public plugin data is untrusted. Do not reflect arbitrary
        # strings from imported remote/port properties into the model catalog.
        result["transport"] = "tcp" if data.get("proto-tcp") == "yes" else "udp"
        try:
            servers = observed_remotes(data)
            mixed = len({transport for _, transport in servers}) > 1
            result["endpoint"] = ", ".join(address + (" " + transport if mixed else "") for address, transport in servers)
            result["transport"] = servers[0][1]
        except (Refused, TypeError, ValueError):
            result["endpoint"] = "configured by the native profile"
    return result


def owned(settings, action, value):
    """Only the fields this operation may restore; never retain plugin data."""
    if action in vpn_ip.ACTIONS:
        return vpn_ip.owned(settings, action, value)
    if action == "dns":
        ip = settings.get("ipv" + str(value["family"]), {})
        if not ip.get("method") or ip["method"] in ("disabled", "ignore"):
            raise Refused("that IP family is disabled in the native VPN profile")
        servers = list(ip.get("dns-data", []))
        if "dns" in ip and "dns-data" not in ip:
            raise Refused("the native VPN manager does not expose recoverable DNS settings")
        if len(servers) > 64:
            raise Refused("the native VPN DNS settings exceed the recovery limit")
        try:
            for server in servers:
                address, _, name = str(server).partition("#")
                if ipaddress.ip_address(address).version != value["family"] or "%" in address:
                    raise ValueError()
                if name:
                    host(name)
        except (Refused, ValueError):
            raise Refused("the native VPN DNS settings cannot be safely recovered") from None
        return {"dns-data": servers, "ignore-auto-dns": bool(ip.get("ignore-auto-dns", False))}
    if kind(settings) == "wireguard":
        matches = [peer for peer in settings.get("wireguard", {}).get("peers", []) if peer.get("public-key") == value["peer"]]
        if len(matches) != 1:
            raise Refused("the selected WireGuard peer is missing or ambiguous")
        address = str(matches[0].get("endpoint", ""))
        if address:
            observed_endpoint(address)
        return {"endpoint": address}
    data = settings.get("vpn", {}).get("data", {})
    result = {key: str(data[key]) if key in data else None for key in ("remote", "port", "proto-tcp")}
    if result["port"] is not None:
        try:
            port(int(result["port"]))
        except ValueError:
            raise Refused("the native OpenVPN port cannot be safely recovered") from None
    if result["proto-tcp"] not in (None, "yes", "no"):
        raise Refused("the native OpenVPN transport cannot be safely recovered")
    if result["remote"] is not None:
        # The manager's own form, "host:port" items in a list: checked as read, kept as stored.
        try:
            observed_remotes({key: item for key, item in result.items() if item is not None})
        except Refused:
            raise Refused("the native OpenVPN server cannot be safely recovered") from None
    return result


def desired(protocol, action, value):
    if action in vpn_ip.ACTIONS:
        return vpn_ip.desired(action, value)
    if action == "dns":
        automatic = value["servers"] == "auto"
        return {"dns-data": [] if automatic else value["servers"], "ignore-auto-dns": not automatic}
    if protocol == "wireguard":
        return {"endpoint": endpoint({key: value[key] for key in ("host", "port")})}
    # The manager reads "host:port" items in remote, so an IPv6 address goes in brackets.
    return {"remote": "[" + value["host"] + "]" if ":" in value["host"] else value["host"], "port": str(value["port"]), "proto-tcp": "yes" if value["transport"] == "tcp" else "no"}


def validate_fields(protocol, action, value, fields):
    """Receipt contents can restore only the same bounded public field set."""
    if action in vpn_ip.ACTIONS:
        return vpn_ip.validate_fields(action, value, fields)
    if not isinstance(fields, dict) or set(fields) != set(desired(protocol, action, value)):
        raise Refused("the VPN recovery fields are invalid")
    if action == "dns":
        if (not isinstance(fields["dns-data"], list) or len(fields["dns-data"]) > 64
            or any(not isinstance(server, str) for server in fields["dns-data"])
            or type(fields["ignore-auto-dns"]) is not bool):
            raise Refused("the VPN recovery DNS fields are invalid")
        owned({"ipv" + str(value["family"]): {"method": "auto", **fields}}, action, value)
    elif protocol == "wireguard":
        if not isinstance(fields["endpoint"], str):
            raise Refused("the VPN recovery endpoint is invalid")
        if fields["endpoint"]:
            observed_endpoint(fields["endpoint"])
    else:
        if any(item is not None and not isinstance(item, str) for item in fields.values()):
            raise Refused("the VPN recovery endpoint is invalid")
        owned({"connection": {"type": "vpn"}, "vpn": {"service-type": OPENVPN,
              "data": {key: item for key, item in fields.items() if item is not None}}}, action, value)


def patched(native, original, action, value, fields):
    validate_fields(kind(original), action, value, fields)
    dbus = native.dbus
    # deepcopy loses dbus-python container signatures, including empty native
    # arrays. Copy only dictionaries we edit; preserve the other typed values.
    settings = dbus.Dictionary({group: dbus.Dictionary(entries, signature="sv")
                                for group, entries in original.items()}, signature="sa{sv}")
    if action in vpn_ip.ACTIONS:
        vpn_ip.patch(dbus, settings, action, value, fields)
    elif action == "dns":
        group = settings["ipv" + str(value["family"])]
        group["dns-data"] = dbus.Array(fields["dns-data"], signature="s")
        group["ignore-auto-dns"] = dbus.Boolean(fields["ignore-auto-dns"])
        group.pop("dns", None)
    elif kind(settings) == "wireguard":
        peers = dbus.Array([dbus.Dictionary(peer, signature="sv")
                            for peer in settings["wireguard"]["peers"]], signature="a{sv}")
        settings["wireguard"]["peers"] = peers
        matches = [peer for peer in peers if peer.get("public-key") == value["peer"]]
        if len(matches) != 1:
            raise Refused("the selected WireGuard peer is missing or ambiguous")
        if fields["endpoint"]:
            matches[0]["endpoint"] = fields["endpoint"]
        else:
            matches[0].pop("endpoint", None)
    else:
        data = dbus.Dictionary(settings["vpn"].get("data", {}), signature="ss")
        settings["vpn"]["data"] = data
        for key, value in fields.items():
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
    return canonical_ip_settings(settings)


def marker(settings):
    value = settings.get("user", {}).get("data", {}).get(MARKER)
    if value is not None and not re.fullmatch(r"[0-9a-f]{32}", str(value)):
        raise Refused("the native VPN recovery marker is not recognized; preserve its configuration")
    return str(value) if value is not None else None


def marked(native, settings, token):
    dbus = native.dbus
    group = dbus.Dictionary(settings.get("user", {}), signature="sv")
    data = dbus.Dictionary(group.get("data", {}), signature="ss")
    if token is None:
        data.pop(MARKER, None)
    else:
        data[MARKER] = token
    group["data"] = data
    settings["user"] = group
    return settings


class Lifetime(NetworkLifetime):
    """Reuse the network observer; include VPN activation and device lifetimes."""
    def __init__(self, native, locator):
        super().__init__(native, locator)
        self.activations = None
        try:
            self.listen(self.properties_changed, "PropertiesChanged", PROPERTIES, native.owner, path=ROOT)
            self.listen(self.changed, "DeviceRemoved", NM, native.owner)
        except Exception:
            self.close()
            raise

    def activation_paths(self, paths, initial=False):
        with self.lock:
            if initial and self.activations is not None:
                return
            current = {str(path) for path in paths}
            if len(current) > 10000:
                self.disconnected()
                return
            if self.activations is not None:
                for path in current.symmetric_difference(self.activations):
                    self.changed(path)
            elif not initial:
                self.revision += 1
            self.activations = current

    def properties_changed(self, interface, properties, invalidated):
        # NetworkManager exports ActiveConnections through PropertiesChanged;
        # its internal active-connection-added/removed signals are not D-Bus.
        if str(interface) != NM:
            return
        if "ActiveConnections" in invalidated:
            self.disconnected()
        elif "ActiveConnections" in properties:
            self.activation_paths(properties["ActiveConnections"])


class Profiles:
    manager, service = "nmcli", NM
    session_label, reference_prefix = "VPN", "vpn"

    def __init__(self):
        # dbus-python logs whole argument tuples on marshalling errors. Native
        # plugin settings and future human-only imports must never reach a log.
        logger = logging.getLogger("dbus")
        logger.addHandler(logging.NullHandler())
        logger.propagate = False
        try:
            import dbus
            self.dbus = dbus
            self.bus = dbus.SystemBus()
            self.owner = str(self.bus.get_name_owner(NM))
            self.bus_id = str(dbus.Interface(self.bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
                "org.freedesktop.DBus").GetId(timeout=5))
            if not re.fullmatch(r"[0-9a-f]{32}", self.bus_id):
                raise ValueError()
        except Exception:
            raise Refused("the native VPN manager is unavailable") from None
        self.observer = None
        self.cancelled = lambda: False
        self.deadline = float("inf")

    def check(self):
        if self.cancelled():
            raise Refused("the VPN request was cancelled; refresh its observed state", "cancelled")
        if time.monotonic() >= self.deadline:
            raise Refused("the VPN request timed out; refresh its observed state", "unconfirmed")
        if self.observer is not None:
            try:
                self.observer.check()
            except SessionEnded:
                raise Refused("VPN monitoring ended; refresh the profiles", "unconfirmed") from None
        if str(self.bus.get_name_owner(NM)) != self.owner:
            raise Refused("the native VPN manager restarted; refresh the profiles")

    def call(self, path, interface, method, *args):
        self.check()
        writing = method in ("Update2", "AddConnection2", "ActivateConnection", "DeactivateConnection", "Delete")
        was_dispatched = getattr(self, "dispatched", False)
        try:
            if writing:
                self.dispatched = True
            reply = self.bus.get_object(self.owner, path, introspect=False).get_dbus_method(method, interface)(
                *args, timeout=max(.01, min(15, self.deadline - time.monotonic())))
        except Exception as exc:
            name = getattr(exc, "get_dbus_name", lambda: "")()
            if name.endswith(("NotAuthorized", "PermissionDenied", "AccessDenied")):
                if writing:
                    self.dispatched = was_dispatched
                raise Denied("the native VPN manager denied permission") from None
            raise Refused("the native VPN manager did not confirm the request", "unconfirmed") from None
        try:
            self.check()
        except Refused:
            if writing:
                raise Refused("the VPN request ended after native dispatch; inspect its recovery receipt", "unconfirmed") from None
            raise
        return reply

    def get(self, path, interface, key):
        return self.call(path, PROPERTIES, "Get", interface, key)

    def profile(self, path):
        version = int(self.get(path, SETTINGS, "VersionId"))
        settings = self.call(path, SETTINGS, "GetSettings")
        if not version or int(self.get(path, SETTINGS, "VersionId")) != version:
            raise Refused("the native VPN profile changed; refresh the profiles")
        return version, settings

    def active(self):
        end = min(self.deadline, time.monotonic() + 2)
        while True:
            result = []
            paths = self.get(ROOT, NM, "ActiveConnections")
            if self.observer is not None:
                self.observer.activation_paths(paths, initial=True)
            try:
                for path in paths:
                    result.append({"path": str(path), "profile": str(self.get(path, ACTIVE, "Connection")),
                                   "state": int(self.get(path, ACTIVE, "State")),
                                   "devices": [str(device) for device in self.get(path, ACTIVE, "Devices")]})
            except Refused:
                self.check()
                # Removal can complete between enumerating an activation and
                # reading it. Only a successful new enumeration proves absence.
                current = self.get(ROOT, NM, "ActiveConnections")
                if path in current or time.monotonic() >= end:
                    raise
            else:
                if set(paths) == set(self.get(ROOT, NM, "ActiveConnections")):
                    return result
            if time.monotonic() >= end:
                raise Refused("native VPN activations are changing; refresh their state", "unconfirmed")
            time.sleep(.02)

    def snapshot(self):
        # Completed native changes can deliver their final lifecycle event
        # during discovery. Discard that entire read, retaining the observer
        # and supplied selection; only a fresh, coherent read may be returned.
        end = min(self.deadline, time.monotonic() + 2)
        while True:
            result = self.observed_snapshot()
            if result is not None:
                return result
            self.check()
            if time.monotonic() >= end:
                raise Refused("native VPN objects are changing; refresh the profiles", "unconfirmed")
            time.sleep(.02)

    def observed_snapshot(self):
        self.check()
        before = self.observer.version() if self.observer is not None else None
        active = self.active()
        result = []
        for path in self.call(ROOT + "/Settings", NM + ".Settings", "ListConnections"):
            try:
                version, settings = self.profile(path)
            except Refused as exc:
                self.check()
                # Native cleanup can remove a profile after enumeration but
                # before its lifecycle signal reaches the observer. A fresh
                # successful enumeration must prove absence before discarding
                # this whole read. Never retry a write or a still-present
                # profile whose settings could not be read.
                if path in self.call(ROOT + "/Settings", NM + ".Settings", "ListConnections"):
                    if isinstance(exc, Denied):
                        continue  # another account's private profile: listed, never shown
                    raise
                return None
            if kind(settings) is None:
                continue
            connection = settings["connection"]
            identifier = str(connection.get("uuid", ""))
            if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", identifier):
                raise Refused("the native VPN profile identity is incomplete", "unconfirmed")
            activations = [a for a in active if a["profile"] == str(path)]
            incarnations = ([[list(self.observer.version(a["path"])),
                              [list(self.observer.version(device)) for device in a["devices"]]] for a in activations]
                            if self.observer is not None else [])
            binding = [self.bus_id, self.owner, str(path), identifier, version, kind(settings), activations, incarnations]
            digest = hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            reference = self.observer.reference(digest, path) if self.observer is not None else "vpn:" + digest
            result.append({**public(settings), "id": reference, "path": str(path), "uuid": identifier,
                           "version": version, "active": activations,
                           "connected": len(activations) == 1 and activations[0]["state"] == 2,
                           "mutable": self.observer is not None})
        if self.observer is not None and before != self.observer.version():
            return None
        self.check()
        return result

    def selected(self, reference, mutable=False):
        if not isinstance(reference, str) or not re.fullmatch(r"vpn:(?:[0-9a-f]{32}:)?[0-9a-f]{64}", reference):
            raise Refused("choose an exact native VPN profile reference")
        rows = [row for row in self.snapshot() if row["id"] == reference]
        if len(rows) != 1 or mutable and not rows[0]["mutable"]:
            raise Refused("the VPN selection is stale; refresh the profiles")
        return rows[0]

    def bind(self, record):
        """Keep recovery attached to the original native manager and profile.

        NM Settings.Connection uses NM_DBUS_EXPORT_PATH_NUMBERED: its paths
        increase monotonically for one manager lifetime. Bus ID plus unique
        owner and exact path therefore survive a provider restart, never a
        native manager restart. A live observer also detects object replacement.
        """
        self.check()
        target = record["target"]
        if self.bus_id != target["bus"] or self.owner != target["owner"]:
            raise Refused("the original VPN manager ended; recovery leaves the current profiles alone")
        if self.observer is None:
            raise Refused("recovery needs a live native VPN observation")
        lifetime = self.observer.version(target["path"])
        if lifetime[0] == target["lifetime"][0] and list(lifetime) != target["lifetime"]:
            raise Refused("the original VPN profile was replaced; recovery leaves it alone")
        version, settings = self.profile(target["path"])
        if settings.get("connection", {}).get("uuid") != target["uuid"] or kind(settings) != target["type"]:
            raise Refused("the original VPN profile changed; recovery leaves it alone")
        if any(a["profile"] == target["path"] for a in self.active()):
            raise Refused("disconnect this VPN before recovering its saved settings")
        return version, settings

    def update(self, path, version, settings):
        unsaved = bool(self.get(path, SETTINGS, "Unsaved"))
        self.check()
        self.call(path, SETTINGS, "Update2", settings, self.dbus.UInt32((2 if unsaved else 1) | 64),
                  self.dbus.Dictionary({"version-id": self.dbus.UInt64(version)}, signature="sv"))

    def configuration(self, reference, action, value):
        """Prepare the exact public edit without writing a receipt or profile."""
        row = self.selected(reference, mutable=True)
        value = validate(row["type"], action, value)
        if row["active"]:
            raise Refused("disconnect this VPN before changing its saved settings")
        version, original = self.profile(row["path"])
        if version != row["version"]:
            raise Refused("the native VPN profile changed before configuration")
        before, after = owned(original, action, value), desired(row["type"], action, value)
        settings = None
        if before != after:
            marker(original)
            settings = patched(self, original, action, value, after)
        self.selected(reference, mutable=True)
        return row, value, version, original, before, after, settings

    @transaction
    def configure(self, reference, action, value, folder=None):
        row, value, version, original, before, after, settings = self.configuration(reference, action, value)
        if before == after:
            return {"status": "succeeded", "receipt": tr("native VPN settings already match")}
        folder = receipts() if folder is None else folder
        token = uuid.uuid4().hex
        record = {"version": 1, "phase": "pending", "dispatching": False,
                  "action": action, "value": value, "before": before, "after": after,
                  "previous_marker": marker(original), "marker": token,
                  "target": {"bus": self.bus_id, "owner": self.owner, "path": row["path"], "uuid": row["uuid"],
                             "type": row["type"], "lifetime": list(self.observer.version(row["path"]))}}
        settings = marked(self, settings, token)
        save(folder, token, record)
        self.recovery = "vpn-recovery:" + token
        self.selected(reference, mutable=True)
        record["dispatching"] = True
        save(folder, token, record)
        self.selected(reference, mutable=True)
        self.update(row["path"], version, settings)
        observed_version, observed = self.profile(row["path"])
        if (observed_version <= version or kind(observed) != row["type"] or
            list(self.observer.version(row["path"])) != record["target"]["lifetime"] or
            observed.get("connection", {}).get("uuid") != row["uuid"]):
            raise Refused("VPN configuration readback is incomplete", "unconfirmed")
        if owned(observed, action, value) != after or marker(observed) != token:
            raise Refused("the native VPN settings do not match", "unconfirmed")
        self.check()
        record["phase"] = "ready"
        save(folder, token, record)
        return {"status": "succeeded", "receipt": tr("saved native VPN %s settings") % action, "undo": "vpn-recovery:" + token}

    def restoration(self, record):
        """Prepare guarded recovery with the same preservation checks as execution."""
        version, settings = self.bind(record)
        action, value = record["action"], validate(record["target"]["type"], record["action"], record["value"])
        current = owned(settings, action, value)
        current_marker = marker(settings)
        if record["phase"] == "restored":
            if current == record["before"] and current_marker == record["previous_marker"]:
                return version, None, tr("previous native VPN settings already confirmed")
            raise Refused("this VPN recovery receipt was already used; refresh the current settings")
        if not record["dispatching"]:
            return version, None, tr("no native VPN update was dispatched")
        if current_marker != record["marker"]:
            if current == record["before"] and current_marker == record["previous_marker"]:
                return version, None, tr("previous native VPN settings already confirmed")
            raise Refused("this VPN update is not the current native change; recovery preserves its settings")
        if current not in (record["before"], record["after"]):
            raise Refused("native VPN settings changed after this receipt; recovery preserves them")
        updated = marked(self, patched(self, settings, action, value, record["before"]), record["previous_marker"])
        return version, updated, None

    @transaction
    def restore(self, token, folder=None):
        folder = receipts() if folder is None else folder
        record = load(folder, token)
        self.recovery = token
        version, updated, completed = self.restoration(record)
        if completed is not None:
            if record['phase'] != 'restored':
                record['phase'] = 'restored'
                save(folder, token.split(':')[1], record)
            return {'status': 'succeeded', 'receipt': completed}
        record["phase"] = "restoring"
        save(folder, token.split(":")[1], record)
        if self.bind(record)[0] != version:
            raise Refused("the native VPN profile changed before recovery")
        self.update(record["target"]["path"], version, updated)
        _, observed = self.bind(record)
        if owned(observed, record['action'], record['value']) != record["before"] or marker(observed) != record["previous_marker"]:
            raise Refused("native VPN recovery is not confirmed", "unconfirmed")
        self.check()
        record["phase"] = "restored"
        save(folder, token.split(":")[1], record)
        return {"status": "succeeded", "receipt": tr("previous native VPN settings verified")}

    def recovery_available(self, record):
        """Read-only eligibility; restore always repeats these native checks."""
        if record["phase"] == "restored" or not record["dispatching"]:
            return False
        self.restoration(record)
        return True
