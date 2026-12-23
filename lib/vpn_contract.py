#!/usr/bin/env python3
"""VPN tool schemas and whole-request validation shared by CLI and MCP.

Credential forms are human-only host operations, excluded from model discovery.
"""
import copy
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
from vpn import Refused, validate

PROFILE = {"type": "string", "pattern": r"^vpn:[0-9a-f]{32}:[0-9a-f]{64}$",
           "description": "Exact profile reference from the current VPN rows"}
RECEIPT = {"type": "string", "pattern": r"^vpn-(recovery|connection|created):[0-9a-f]{32}$",
           "description": "Exact guarded recovery receipt"}
PREPARED = {"type": "string", "pattern": r"^vpn-prepared:[0-9a-f]{32}:[0-9a-f]{32}$",
            "description": "Exact private import prepared for human review in this session"}
SERVER = {"type": "string", "minLength": 1, "maxLength": 253,
          "description": "Server IP address or DNS name; no URI or credentials"}
PORT = {"type": "integer", "minimum": 1, "maximum": 65535}
IP_REVIEW = {"type": "object", "properties": {
    "method": {"type": "string", "maxLength": 32}, "automatic_dns": {"type": "boolean"},
    "addresses": {"type": "array", "maxItems": 128, "items": {"type": "string", "maxLength": 64}},
    "routes": {"type": "array", "maxItems": 128, "items": {"type": "string", "maxLength": 160}},
    "dns": {"type": "array", "maxItems": 128, "items": {"type": "string", "maxLength": 64}},
    "gateway": {"type": "string", "maxLength": 64}, "allow_default_route": {"type": "boolean"},
    "automatic_routes": {"type": "boolean"}},
    "required": ["method", "automatic_dns"], "additionalProperties": False}
IMPORT_OUTPUT = {"prepared": {"type": "string", "minLength": 78, "maxLength": 78,
    "description": PREPARED["description"]}, "review": {"type": "object", "properties": {
    "type": {"type": "string", "enum": ["wireguard", "openvpn"]},
    "name": {"type": "string", "maxLength": 80}, "interface": {"type": "string", "maxLength": 15},
    "ipv4": IP_REVIEW, "ipv6": IP_REVIEW,
    "public_key": {"type": "string", "minLength": 44, "maxLength": 44},
    "peers": {"type": "array", "maxItems": 128, "items": {"type": "object", "properties": {
        "public_key": {"type": "string", "maxLength": 44}, "endpoint": {"type": "string", "maxLength": 300},
        "allowed_ips": {"type": "array", "maxItems": 128, "items": {"type": "string", "maxLength": 64}}},
        "required": ["public_key", "endpoint", "allowed_ips"], "additionalProperties": False}},
    "endpoint": {"type": "string", "maxLength": 300}, "transport": {"type": "string", "enum": ["tcp", "udp"]},
    "authentication": {"type": "string", "minLength": 1, "maxLength": 32},
    "proxy": {"type": "string", "maxLength": 300}, "files": {"type": "integer", "minimum": 0, "maximum": 32}},
    "required": ["type", "name", "interface", "ipv4", "ipv6"], "additionalProperties": False}}
NAME = {"type": "string", "minLength": 1, "maxLength": 80}
FILE = {"type": "string", "format": "path", "minLength": 1, "maxLength": 1024}
KEY = {"type": "string", "format": "password", "minLength": 0, "maxLength": 44}
PASSWORD = {"type": "string", "format": "password", "minLength": 0, "maxLength": 1024}
FAMILY = {"type": "string", "enum": ["ipv4", "ipv6"]}
IP_LIST = {"type": "string", "minLength": 1, "maxLength": 1024, "description": "Comma-separated addresses with prefixes, or none"}
GATEWAY = {"type": "string", "minLength": 1, "maxLength": 64, "description": "IP gateway, or none"}


def review(settings):
    from vpn import public
    value = public(settings)
    if (len(value["name"]) > 80 or len(value["interface"]) > 15 or
        any(len(value[family]["method"]) > 32 for family in ("ipv4", "ipv6")) or
        len(value.get("peers", [])) > 128 or len(value.get("endpoint", "")) > 300 or
        any(len(peer["endpoint"]) > 300 or len(peer["allowed_ips"]) > 128 or
            any(len(ip) > 64 for ip in peer["allowed_ips"]) for peer in value.get("peers", []))):
        raise Refused("the VPN import exceeds the supported review size")
    return value


FIELDS = {
    "vpn_address": {"profile": PROFILE, "family": FAMILY,
        "method": {"type": "string", "enum": ["manual", "auto"]}, "addresses": IP_LIST, "gateway": GATEWAY},
    "vpn_route": {"profile": PROFILE, "family": FAMILY,
        "destination": {"type": "string", "minLength": 1, "maxLength": 64}, "gateway": GATEWAY,
        "metric": {"type": "integer", "minimum": -1, "maximum": 4294967295, "description": "Native route metric; -1 for automatic"},
        "present": {"type": "boolean"}},
    "vpn_routing": {"profile": PROFILE, "family": FAMILY,
        "automatic": {"type": "boolean"}, "default_route": {"type": "boolean"}},
    "vpn_wireguard_routes": {"profile": PROFILE,
        "peer": {"type": "string", "minLength": 44, "maxLength": 44}, "networks": IP_LIST},
    "vpn_prepare_wireguard": {"name": NAME, "host": SERVER, "port": PORT,
        "address": {"type": "string", "minLength": 1, "maxLength": 1024},
        "allowed_ips": {"type": "string", "minLength": 1, "maxLength": 1024},
        "peer": {"type": "string", "minLength": 44, "maxLength": 44},
        "private_key": {**KEY, "description": "Private key; leave empty to generate with native WireGuard"},
        "preshared_key": {**KEY, "description": "Optional preshared key; leave empty if none"}},
    "vpn_prepare_openvpn": {"name": NAME, "host": SERVER, "port": PORT,
        "transport": {"type": "string", "enum": ["udp", "tcp"]},
        "authentication": {"type": "string", "enum": ["tls", "password", "password-tls"],
                           "description": "Certificates, password, or password with certificates"},
        "username": {"type": "string", "minLength": 0, "maxLength": 200,
                     "description": "VPN username; leave empty for certificates alone"},
        "ca": FILE, "certificate": {**FILE, "minLength": 0}, "private_key_file": {**FILE, "minLength": 0}},
    "vpn_prepare_import": {"protocol": {"type": "string", "enum": ["wireguard", "openvpn"]},
        "source": {"type": "string", "format": "path", "minLength": 1, "maxLength": 1024},
        "name": {"type": "string", "minLength": 1, "maxLength": 80}},
    "vpn_import_create": {"prepared": PREPARED},
    "vpn_import_cancel": {"prepared": PREPARED},
    "vpn_connect": {"profile": PROFILE},
    "vpn_connect_saved": {"profile": PROFILE},
    "vpn_authenticate": {"profile": PROFILE,
        "password": {**PASSWORD, "description": "VPN password; leave empty when only the certificate needs unlocking"},
        "certificate_password": {**PASSWORD, "description": "Private-key password; leave empty when the key is not encrypted"}},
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


def field_value(field, value):
    if field["type"] == "object":
        if not isinstance(value, dict) or set(value) != set(field["properties"]):
            raise Refused("the VPN arguments are incomplete or contain unknown fields")
        for key, child in field["properties"].items():
            field_value(child, value[key])
    elif field["type"] == "boolean":
        if type(value) is not bool:
            raise Refused("the VPN choice must be true or false")
    elif field["type"] == "string":
        if not isinstance(value, str) or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value):
            raise Refused("VPN text arguments must contain plain text")
        if not field.get("minLength", 1) <= len(value) <= field.get("maxLength", 256):
            raise Refused("a VPN text argument has an invalid length")
        if "pattern" in field and not re.fullmatch(field["pattern"], value):
            raise Refused("select an exact native VPN profile or recovery receipt")
        if "enum" in field and value not in field["enum"]:
            raise Refused("a VPN argument is outside its supported choices")
    elif type(value) is not int or not field["minimum"] <= value <= field["maximum"]:
        raise Refused("the VPN number is outside its supported range")


def listed(text):
    """A comma list as a person types it: a space after a comma is no part of an item."""
    return [item.strip() for item in text.split(",")]


def normalize(tool, arguments):
    field_value(schema(tool), arguments)
    action, settings = tool.removeprefix("vpn_"), None
    target = arguments.get("profile", arguments.get("receipt"))
    if action == "authenticate":
        settings = {key: value for key, value in arguments.items() if key != "profile"}
    elif action == "connect_saved":
        action = 'connect-saved'
    elif action == "address":
        settings = validate("openvpn", action, {"family": 4 if arguments["family"] == "ipv4" else 6,
            "method": arguments["method"], "addresses": [] if arguments["addresses"] == "none" else listed(arguments["addresses"]),
            "gateway": "" if arguments["gateway"] == "none" else arguments["gateway"]})
    elif action in ("route", "routing"):
        settings = {key: value for key, value in arguments.items() if key != "profile"}
        settings["family"] = 4 if arguments["family"] == "ipv4" else 6
        if action == "route" and settings["gateway"] == "none":
            settings["gateway"] = ""
        settings = validate("openvpn", action, settings)
    elif action == "wireguard_routes":
        action = "allowed-ips"
        settings = validate("wireguard", action, {"peer": arguments["peer"],
            "networks": [] if arguments["networks"] == "none" else listed(arguments["networks"])})
    elif action in ("prepare_wireguard", "prepare_openvpn"):
        action, settings = action.replace("_", "-"), dict(arguments)
    elif action == "prepare_import":
        if not arguments["source"].startswith("/") or not arguments["name"].strip():
            raise Refused("choose a local VPN file and a profile name")
        action, settings = "prepare-import", dict(arguments)
    elif action in ("import_create", "import_cancel"):
        action, target = action.replace("_", "-"), arguments["prepared"]
    elif action in ("wireguard_endpoint", "openvpn_endpoint"):
        settings = validate(action.split("_")[0], "endpoint", {k: v for k, v in arguments.items() if k != "profile"})
        action = "endpoint"
    elif action == "dns":
        servers = arguments["servers"]
        settings = validate("openvpn", "dns", {"family": 4 if arguments["family"] == "ipv4" else 6,
            "servers": "auto" if servers == "auto" else listed(servers)})
    return {"action": action, "target": target, "value": settings}


def main(argv):
    if argv == ["schemas"]:   # every operation's input and the prepared outputs at once: one python3 a tools/list
        print(json.dumps({"schema": {tool: schema(tool) for tool in FIELDS},
                          "output": {tool: IMPORT_OUTPUT for tool in ("vpn_prepare_import", "vpn_prepare_wireguard", "vpn_prepare_openvpn")}}))
        return 0
    if len(argv) != 2 or argv[0] not in ("schema", "output", "check", "call"):
        raise Refused("choose a public VPN contract operation")
    if argv[0] == "schema":
        print(json.dumps(schema(argv[1])))
        return 0
    if argv[0] == "output":
        print(json.dumps(IMPORT_OUTPUT if argv[1] in ("vpn_prepare_import", "vpn_prepare_wireguard", "vpn_prepare_openvpn") else {}))
        return 0
    data = sys.stdin.buffer.read(8193)
    if len(data) > 8192:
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
