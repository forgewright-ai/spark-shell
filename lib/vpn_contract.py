#!/usr/bin/env python3
"""Public VPN tool schemas and whole-request validation shared by CLI and MCP."""
import copy
import json
import re
import sys

from vpn import Refused, validate

PROFILE = {"type": "string", "pattern": r"^vpn:[0-9a-f]{32}:[0-9a-f]{64}$",
           "description": "Exact profile reference from the current VPN rows"}
RECEIPT = {"type": "string", "pattern": r"^vpn-(recovery|connection):[0-9a-f]{32}$",
           "description": "Exact guarded recovery receipt"}
SERVER = {"type": "string", "minLength": 1, "maxLength": 253,
          "description": "Server IP address or DNS name; no URI or credentials"}
PORT = {"type": "integer", "minimum": 1, "maximum": 65535}
FIELDS = {
    "vpn_connect": {"profile": PROFILE},
    "vpn_disconnect": {"profile": PROFILE},
    "vpn_remove": {"profile": PROFILE},
    "vpn_restore": {"receipt": RECEIPT},
    "vpn_wireguard_endpoint": {"profile": PROFILE, "host": SERVER, "port": PORT,
        "peer": {"type": "string", "minLength": 44, "maxLength": 44, "description": "Peer public key from the current profile"}},
    "vpn_openvpn_endpoint": {"profile": PROFILE, "host": SERVER, "port": PORT,
        "transport": {"type": "string", "enum": ["udp", "tcp"]}},
    "vpn_dns": {"profile": PROFILE, "family": {"type": "string", "enum": ["ipv4", "ipv6"]},
        "servers": {"type": "string", "minLength": 1, "maxLength": 384,
                    "description": "Comma-separated DNS addresses, or auto for native DNS"}},
}


def schema(tool):
    if tool not in FIELDS:
        raise Refused("unknown VPN operation")
    return {"type": "object", "properties": copy.deepcopy(FIELDS[tool]),
            "required": list(FIELDS[tool]), "additionalProperties": False}


def normalize(tool, arguments):
    fields = schema(tool)["properties"]
    if not isinstance(arguments, dict) or set(arguments) != set(fields):
        raise Refused("the VPN arguments are incomplete or contain unknown fields")
    for key, field in fields.items():
        value = arguments[key]
        if field["type"] == "string":
            if not isinstance(value, str) or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value):
                raise Refused("VPN text arguments must contain plain text")
            if not field.get("minLength", 1) <= len(value) <= field.get("maxLength", 256):
                raise Refused("a VPN text argument has an invalid length")
            if "pattern" in field and not re.fullmatch(field["pattern"], value):
                raise Refused("select an exact native VPN profile or recovery receipt")
            if "enum" in field and value not in field["enum"]:
                raise Refused("a VPN argument is outside its supported choices")
        elif type(value) is not int or not field["minimum"] <= value <= field["maximum"]:
            raise Refused("the VPN port must be an integer between 1 and 65535")
    action, settings = tool.removeprefix("vpn_"), None
    target = arguments.get("profile", arguments.get("receipt"))
    if action in ("wireguard_endpoint", "openvpn_endpoint"):
        settings = validate(action.split("_")[0], "endpoint", {k: v for k, v in arguments.items() if k != "profile"})
        action = "endpoint"
    elif action == "dns":
        servers = arguments["servers"]
        settings = validate("openvpn", "dns", {"family": 4 if arguments["family"] == "ipv4" else 6,
            "servers": "auto" if servers == "auto" else servers.split(",")})
    return {"action": action, "target": target, "value": settings}


def main(argv):
    if len(argv) != 2 or argv[0] not in ("schema", "check", "call"):
        raise Refused("choose a public VPN contract operation")
    if argv[0] == "schema":
        print(json.dumps(schema(argv[1])))
        return 0
    data = sys.stdin.buffer.read(4097)
    if len(data) > 4096:
        raise Refused("the VPN request is too large")
    result = normalize(argv[1], json.loads(data))
    if argv[0] == "call":
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, TypeError, Refused) as exc:
        print(str(exc) if isinstance(exc, Refused) else "the VPN request is invalid")
        sys.exit(1)
