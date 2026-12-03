"""Bounded public VPN addressing and routing fields for native transactions."""
import ipaddress
import re

from network import Refused

ACTIONS = ("address", "routes", "allowed-ips")


def family(value):
    if type(value) is not int or value not in (4, 6):
        raise Refused("choose the VPN IPv4 or IPv6 family")
    return value


def address(value, version, network=False):
    try:
        if not isinstance(value, str) or len(value) > 64 or "%" in value:
            raise ValueError()
        parsed = ipaddress.ip_network(value) if network else ipaddress.ip_interface(value)
        ip = parsed.network_address if network else parsed.ip
        if parsed.version != version or ip.is_multicast or ip.is_loopback or not network and ip.is_unspecified:
            raise ValueError()
        return str(parsed)
    except ValueError:
        raise Refused("enter a valid address and prefix for the selected VPN IP family") from None


def gateway(value, version):
    if value == "":
        return ""
    try:
        ip = ipaddress.ip_address(value)
        if ip.version != version or ip.is_multicast or ip.is_unspecified or ip.is_loopback or "%" in value:
            raise ValueError()
        return str(ip)
    except (TypeError, ValueError):
        raise Refused("enter a valid VPN gateway, or none") from None


def cidrs(values, version=None, network=False):
    if not isinstance(values, list) or len(values) > 64:
        raise Refused("a VPN IP list contains at most 64 entries")
    result = [address(value, version or (6 if isinstance(value, str) and ":" in value else 4), network) for value in values]
    if len(result) != len(set(result)):
        raise Refused("a VPN IP list must not repeat an address or network")
    return result


def validate(protocol, action, value):
    if not isinstance(value, dict):
        raise Refused("the VPN IP settings must be a complete object")
    if action == "allowed-ips":
        from vpn import public_key
        if protocol != "wireguard" or set(value) != {"peer", "networks"}:
            raise Refused("choose a WireGuard peer and its allowed networks")
        return {"peer": public_key(value["peer"]), "networks": cidrs(value["networks"], network=True)}
    required = ({"family", "method", "addresses", "gateway"} if action == "address" else
                {"family", "routes", "automatic", "default_route"})
    if set(value) != required:
        raise Refused("the VPN IP fields are incomplete or unknown")
    version = family(value["family"])
    if action == "address":
        method = value["method"]
        if method not in ("auto", "manual") or method == "auto" and protocol == "wireguard":
            raise Refused("WireGuard needs manual addresses; OpenVPN accepts automatic or manual addressing")
        addresses = cidrs(value["addresses"], version)
        via = gateway(value["gateway"], version)
        if method == "manual" and not addresses or method == "auto" and (addresses or via):
            raise Refused("manual addressing needs addresses; automatic addressing takes no static address or gateway")
        return {"family": version, "method": method, "addresses": addresses, "gateway": via}
    if type(value["automatic"]) is not bool or type(value["default_route"]) is not bool:
        raise Refused("VPN routing choices must be true or false")
    if not isinstance(value["routes"], list) or len(value["routes"]) > 64:
        raise Refused("a VPN route list contains at most 64 routes")
    routes = []
    for item in value["routes"]:
        if (not isinstance(item, dict) or set(item) != {"destination", "gateway", "metric"}
            or type(item["metric"]) is not int or not 0 <= item["metric"] <= 4294967295):
            raise Refused("each VPN route needs its destination, gateway and unsigned metric")
        route = {"destination": address(item["destination"], version, network=True),
                 "gateway": gateway(item["gateway"], version), "metric": item["metric"]}
        if route in routes:
            raise Refused("a VPN route list must not repeat a route")
        routes.append(route)
    return {**value, "family": version, "routes": routes}


def desired(action, value):
    if action == "allowed-ips":
        return {"allowed-ips": value["networks"]}
    if action == "address":
        addresses = [ipaddress.ip_interface(ip) for ip in value["addresses"]]
        return {"method": value["method"], "address-data": [
            {"address": str(ip.ip), "prefix": ip.network.prefixlen} for ip in addresses], "gateway": value["gateway"]}
    routes = []
    for route in value["routes"]:
        ip = ipaddress.ip_network(route["destination"])
        fields = {"dest": str(ip.network_address), "prefix": ip.prefixlen, "metric": route["metric"]}
        if route["gateway"]:
            fields["next-hop"] = route["gateway"]
        routes.append(fields)
    return {"route-data": routes, "ignore-auto-routes": not value["automatic"], "never-default": not value["default_route"]}


def validate_fields(action, value, fields):
    """Only recover bounded native IP fields; unknown attributes stay native."""
    if not isinstance(fields, dict) or set(fields) != set(desired(action, value)):
        raise Refused("the VPN IP recovery fields are invalid")
    if action == "allowed-ips":
        cidrs(fields["allowed-ips"], network=True)
        return
    version = family(value["family"])
    if action == "address":
        if fields["method"] not in ("auto", "manual", "disabled", "ignore", "link-local", "dhcp", "shared"):
            raise Refused("the native VPN address mode cannot be recovered")
        gateway(fields["gateway"], version)
        items, ipkey, allowed = fields["address-data"], "address", {"address", "prefix", "label"}
    else:
        if type(fields["ignore-auto-routes"]) is not bool or type(fields["never-default"]) is not bool:
            raise Refused("the native VPN route policy cannot be recovered")
        items, ipkey, allowed = fields["route-data"], "dest", {"dest", "prefix", "next-hop", "metric"}
    if not isinstance(items, list) or len(items) > 64:
        raise Refused("the native VPN IP fields exceed the recovery limit")
    for item in items:
        if (not isinstance(item, dict) or not {ipkey, "prefix"} <= set(item) or set(item) - allowed
            or type(item["prefix"]) is not int or not 0 <= item["prefix"] <= (32 if version == 4 else 128)
            or not isinstance(item[ipkey], str) or "/" in item[ipkey]):
            raise Refused("native VPN IP attributes need native-manager configuration")
        address(item[ipkey] + "/" + str(item["prefix"]), version, network=action == "routes")
        if "label" in item and (version != 4 or not isinstance(item["label"], str)
                                or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", item["label"])):
            raise Refused("the native VPN address label cannot be recovered")
        if "next-hop" in item:
            gateway(item["next-hop"], version)
        if "metric" in item and (type(item["metric"]) is not int or not 0 <= item["metric"] <= 4294967295):
            raise Refused("the native VPN route metric cannot be recovered")


def owned(settings, action, value):
    if action == "allowed-ips":
        matches = [peer for peer in settings.get("wireguard", {}).get("peers", []) if peer.get("public-key") == value["peer"]]
        if len(matches) != 1:
            raise Refused("the selected WireGuard peer is missing or ambiguous")
        result = {"allowed-ips": [str(ip) for ip in matches[0].get("allowed-ips", [])]}
    else:
        group = settings.get("ipv" + str(value["family"]), {})
        key, legacy = ("address-data", "addresses") if action == "address" else ("route-data", "routes")
        if legacy in group and key not in group:
            raise Refused("the native VPN manager does not expose recoverable IP fields")
        # Convert only known public native wire types. Never stringify unknown
        # attributes: they may contain data that does not belong in a receipt.
        items = []
        for item in group.get(key, []):
            if set(item) - ({"address", "prefix", "label"} if action == "address" else {"dest", "prefix", "next-hop", "metric"}):
                raise Refused("native VPN IP attributes need native-manager configuration")
            items.append({k: int(v) if k in ("prefix", "metric") else str(v) for k, v in item.items()})
        result = ({"method": str(group.get("method", "")), key: items, "gateway": str(group.get("gateway", ""))}
                  if action == "address" else {key: items, "ignore-auto-routes": bool(group.get("ignore-auto-routes", False)),
                                               "never-default": bool(group.get("never-default", False))})
    validate_fields(action, value, result)
    return result


def patch(dbus, settings, action, value, fields):
    if action == "allowed-ips":
        peers = dbus.Array([dbus.Dictionary(peer, signature="sv") for peer in settings["wireguard"]["peers"]], signature="a{sv}")
        settings["wireguard"]["peers"] = peers
        matches = [peer for peer in peers if peer.get("public-key") == value["peer"]]
        if len(matches) != 1:
            raise Refused("the selected WireGuard peer is missing or ambiguous")
        matches[0]["allowed-ips"] = dbus.Array(fields["allowed-ips"], signature="s")
        return
    group = settings.setdefault("ipv" + str(value["family"]), dbus.Dictionary({}, signature="sv"))
    for key, item in fields.items():
        if key in ("address-data", "route-data"):
            group[key] = dbus.Array([dbus.Dictionary({k: dbus.UInt32(v) if k in ("prefix", "metric") else v
                for k, v in entry.items()}, signature="sv") for entry in item], signature="a{sv}")
        elif isinstance(item, bool):
            group[key] = dbus.Boolean(item)
        elif key == "gateway" and not item:
            group.pop(key, None)
        else:
            group[key] = item
