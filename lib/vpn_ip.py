"""Bounded public VPN addressing and routing fields for native transactions."""
import ipaddress
import re

from network import Refused

ACTIONS = ("address", "route", "routing", "allowed-ips")


def family(value):
    if type(value) is not int or value not in (4, 6):
        raise Refused("choose the VPN IPv4 or IPv6 family")
    return value


def address(value, version, network=False, strict=True):
    try:
        if not isinstance(value, str) or len(value) > 64 or "%" in value:
            raise ValueError()
        parsed = ipaddress.ip_network(value, strict=strict) if network else ipaddress.ip_interface(value)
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
    required = {"address": {"family", "method", "addresses", "gateway"},
                "route": {"family", "destination", "gateway", "metric", "present"},
                "routing": {"family", "automatic", "default_route"}}[action]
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
    if action == "routing":
        if type(value["automatic"]) is not bool or type(value["default_route"]) is not bool:
            raise Refused("VPN routing choices must be true or false")
        return dict(value)
    if type(value["present"]) is not bool or type(value["metric"]) is not int or not -1 <= value["metric"] <= 4294967295:
        raise Refused("choose whether the VPN route is present and a metric from -1 to 4294967295")
    return {**value, "destination": address(value["destination"], version, network=True),
            "gateway": gateway(value["gateway"], version)}


def route_fields(value):
    ip = ipaddress.ip_network(value["destination"])
    result = {"dest": str(ip.network_address), "prefix": ip.prefixlen}
    if value["metric"] != -1:
        result["metric"] = value["metric"]
    if value["gateway"]:
        result["next-hop"] = value["gateway"]
    return result


def route_key(route):
    return (route.get("dest"), route.get("prefix"), route.get("next-hop", ""), route.get("metric", -1))


def desired(action, value):
    if action == "allowed-ips":
        return {"allowed-ips": value["networks"]}
    if action == "address":
        addresses = [ipaddress.ip_interface(ip) for ip in value["addresses"]]
        return {"method": value["method"], "address-data": [
            {"address": str(ip.ip), "prefix": ip.network.prefixlen} for ip in addresses], "gateway": value["gateway"]}
    if action == "route":
        return {"route": route_fields(value) if value["present"] else None}
    return {"ignore-auto-routes": not value["automatic"], "never-default": not value["default_route"]}


def validate_fields(action, value, fields):
    """Only recover bounded native IP fields; unknown attributes stay native."""
    if not isinstance(fields, dict) or set(fields) != set(desired(action, value)):
        raise Refused("the VPN IP recovery fields are invalid")
    if action == "allowed-ips":
        # What the profile holds, kept as stored: WireGuard ignores host bits (192.0.2.1/24). Typed lists stay strict.
        items = fields["allowed-ips"]
        if not isinstance(items, list) or len(items) > 64:
            raise Refused("a VPN IP list contains at most 64 entries")
        for item in items:
            address(item, 6 if isinstance(item, str) and ":" in item else 4, network=True, strict=False)
        return
    version = family(value["family"])
    if action == "route":
        if fields["route"] is not None and fields["route"] != route_fields(value):
            raise Refused("the VPN recovery route differs from the selected native route")
        return
    if action == "routing":
        if type(fields["ignore-auto-routes"]) is not bool or type(fields["never-default"]) is not bool:
            raise Refused("the native VPN route policy cannot be recovered")
        return
    if action == "address":
        if fields["method"] not in ("auto", "manual", "disabled", "ignore", "link-local", "dhcp", "shared"):
            raise Refused("the native VPN address mode cannot be recovered")
        gateway(fields["gateway"], version)
        items, ipkey, allowed = fields["address-data"], "address", {"address", "prefix", "label"}
    if not isinstance(items, list) or len(items) > 64:
        raise Refused("the native VPN IP fields exceed the recovery limit")
    for item in items:
        if (not isinstance(item, dict) or not {ipkey, "prefix"} <= set(item) or set(item) - allowed
            or type(item["prefix"]) is not int or not 0 <= item["prefix"] <= (32 if version == 4 else 128)
            or not isinstance(item[ipkey], str) or "/" in item[ipkey]):
            raise Refused("native VPN IP attributes need native-manager configuration")
        address(item[ipkey] + "/" + str(item["prefix"]), version)
        if "label" in item and (version != 4 or not isinstance(item["label"], str)
                                or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", item["label"])):
            raise Refused("the native VPN address label cannot be recovered")


def owned(settings, action, value):
    if action == "allowed-ips":
        matches = [peer for peer in settings.get("wireguard", {}).get("peers", []) if peer.get("public-key") == value["peer"]]
        if len(matches) != 1:
            raise Refused("the selected WireGuard peer is missing or ambiguous")
        result = {"allowed-ips": [str(ip) for ip in matches[0].get("allowed-ips", [])]}
    else:
        group = settings.get("ipv" + str(value["family"]), {})
        if action == "routing":
            # NM normalizes never-default=true by deleting gateway. That is
            # outside this operation: require an explicit address edit first.
            if not value["default_route"] and group.get("gateway"):
                raise Refused("remove the explicit VPN gateway before disabling its default route")
            return {"ignore-auto-routes": bool(group.get("ignore-auto-routes", False)),
                    "never-default": bool(group.get("never-default", False))}
        key, legacy = ("address-data", "addresses") if action == "address" else ("route-data", "routes")
        if legacy in group and key not in group:
            raise Refused("the native VPN manager does not expose recoverable IP fields")
        if action == "route":
            selected = route_fields(value)
            matches = [item for item in group.get(key, []) if route_key(item) == route_key(selected)]
            if len(matches) > 1 or matches and dict(matches[0]) != selected:
                raise Refused("the selected native VPN route is ambiguous or has custom attributes; preserve it in the native manager")
            return {"route": selected if matches else None}
        # Convert only known public native wire types. Never stringify unknown
        # attributes: they may contain data that does not belong in a receipt.
        items = []
        for item in group.get(key, []):
            if set(item) - {"address", "prefix", "label"}:
                raise Refused("native VPN IP attributes need native-manager configuration")
            items.append({k: int(v) if k in ("prefix", "metric") else str(v) for k, v in item.items()})
        result = {"method": str(group.get("method", "")), key: items, "gateway": str(group.get("gateway", ""))}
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
    if action == "route":
        selected = route_key(route_fields(value))
        routes = [entry for entry in group.get("route-data", []) if route_key(entry) != selected]
        if fields["route"] is not None:
            routes.append(dbus.Dictionary({k: dbus.UInt32(v) if k in ("prefix", "metric") else v
                for k, v in fields["route"].items()}, signature="sv"))
        group["route-data"] = dbus.Array(routes, signature="a{sv}")
        return
    if action == "address" and fields["gateway"] and group.get("never-default", False):
        raise Refused("enable the VPN default route before setting an explicit gateway")
    if action == "routing" and fields["never-default"] and group.get("gateway"):
        raise Refused("the native VPN gateway changed; preserve its current routing policy")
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
