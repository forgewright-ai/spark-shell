#!/usr/bin/env python3
"""Provider-owned native VPN observation and bounded public operations.

The host authorizes a complete tool call before sending it here. This transport
has no command, arbitrary D-Bus method or privileged fallback. Credential
forms come only from the separately authorized human host operation.
It exists only while its provider lives, using the established network session.
"""
import json
import os
import re
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # started isolated (python3 -I), this file's folder is not on the path: its neighbors are
from spark_lang import tr
from vpn import Lifetime, Refused
from vpn_connections import Connections
from vpn_recovery import discover
from vpn_prepared import Imports
import vpn_creation
from wifi_session import request, serve_native


class Executor:
    def __init__(self, native, lifetime):
        self.native, self.lifetime = native, lifetime
        native.observer = lifetime
        self.imports = Imports(native, lifetime.locator)

    def close(self):
        self.imports.close()

    def preflight(self, value):
        """Validate a complete public proposal before any plan step runs."""
        from vpn_contract import normalize
        if (not isinstance(value, dict) or set(value) != {'name', 'arguments'}
                or not isinstance(value['name'], str)):
            raise Refused('provide a complete public VPN proposal')
        request = normalize(value['name'], value['arguments'])
        action, target, settings = request['action'], request['target'], request['value']
        if action in ('endpoint', 'dns', 'address', 'route', 'routing', 'allowed-ips'):
            self.native.configuration(target, action, settings)
        elif action in ('connect', 'disconnect', 'remove'):
            if action == 'connect':
                self.native.connection(target)
            elif action == 'disconnect':
                self.native.disconnection(target)
            else:
                row = self.native.selected(target, mutable=True)
                if row['active']:
                    raise Refused('disconnect this VPN before removing its saved profile')
                self.native.binding(row)
            self.native.selected(target, mutable=True)
        elif action == 'restore':
            # Use the same bounded native eligibility used by recovery rows.
            after = ''
            while True:
                history = discover(self.native, after=after)
                if any(row['id'] == target and row['available'] for row in history['rows']):
                    break
                if not history['next']:
                    raise Refused('the selected VPN recovery is unavailable; refresh its state')
                after = history['next']
        else:
            raise Refused('this VPN operation requires the native human interface')
        return {'valid': True}

    def dispatch(self, value, cancelled):
        if not isinstance(value, dict) or set(value) != {"action", "target", "value"}:
            raise Refused("invalid VPN operation")
        action, target, settings = value["action"], value["target"], value["value"]
        if action not in ("check", "list", "recoveries", "show", "connect", "connect-saved", "authenticate", "disconnect", "remove", "endpoint", "dns", "address", "route", "routing", "allowed-ips", "restore",
                          "prepare-import", "prepare-wireguard", "prepare-openvpn", "prepared-list", "prepared-show", "import-create", "import-cancel"):
            raise Refused("invalid VPN operation")
        if action in ("check", "list", "prepare-import", "prepare-wireguard", "prepare-openvpn", "prepared-list"):
            if target is not None:
                raise Refused("VPN discovery takes no target")
        elif action == "recoveries":
            if target is not None and (not isinstance(target, str) or not re.fullmatch(r"[0-9a-f]{32}", target)):
                raise Refused("choose a valid VPN recovery page")
        elif action in ("prepared-show", "import-create", "import-cancel"):
            if not isinstance(target, str) or not re.fullmatch(r"vpn-prepared:" + self.lifetime.locator + r":[0-9a-f]{32}", target):
                raise Refused("choose a private import prepared in this VPN session")
        elif action == "restore":
            if not isinstance(target, str) or not re.fullmatch(r"vpn-(?:recovery|connection|created):[0-9a-f]{32}", target):
                raise Refused("choose an exact VPN recovery receipt")
        elif not isinstance(target, str) or not re.fullmatch(r"vpn:" + self.lifetime.locator + r":[0-9a-f]{64}", target):
            raise Refused("select a profile from this live VPN session")
        if action not in ("check", "endpoint", "dns", "address", "route", "routing", "allowed-ips", "authenticate", "prepare-import", "prepare-wireguard", "prepare-openvpn") and settings is not None:
            raise Refused("this VPN operation takes no settings or credentials")
        self.native.cancelled, self.native.deadline = cancelled, time.monotonic() + 40
        try:
            self.native.check()
            if action == 'check':
                return self.preflight(settings)
            if action == "list":
                self.imports.collect()
                return self.native.snapshot()
            if action == "recoveries":
                return discover(self.native, after=target or "")
            if action == "prepared-list":
                return self.imports.pending()
            if action == "prepared-show":
                return self.imports.show(target)
            if action == "show":
                return self.native.selected(target)
            if action == "authenticate":
                from vpn_agent import agent
                with agent(self.native, target, settings) as credentials:
                    return self.native.connect(target, credentials=credentials)
            if action == "connect-saved":
                from vpn_saved import saved_agent
                with saved_agent(self.native, target) as credentials:
                    return self.native.connect(target, credentials=credentials)
            if action == "prepare-import":
                return self.imports.prepare(settings)
            if action in ("prepare-wireguard", "prepare-openvpn"):
                return self.imports.prepare_form(action.removeprefix("prepare-"), settings)
            if action in ("import-create", "import-cancel"):
                return (self.imports.commit(target) if action == "import-create" else self.imports.cancel(target))
            if action in ("endpoint", "dns", "address", "route", "routing", "allowed-ips"):
                return self.native.configure(target, action, settings)
            if action == "restore":
                if target.startswith("vpn-created:"):
                    return vpn_creation.recover(self.native, target)
                return (self.native.restore(target) if target.startswith("vpn-recovery:") else
                        self.native.restore_connection(target))
            return {"connect": self.native.connect, "disconnect": self.native.disconnect,
                    "remove": self.native.remove}[action](target)
        finally:
            if action == "authenticate" and isinstance(settings, dict):
                settings.clear()
            self.native.cancelled, self.native.deadline = lambda: False, float("inf")


def serve(folder, parent):
    from dbus.mainloop.glib import DBusGMainLoop, threads_init
    threads_init()
    DBusGMainLoop(set_as_default=True)
    native = Connections()
    observer = Lifetime(native, uuid.uuid4().hex)
    serve_native(Executor(native, observer), folder, parent, "vpn")


def main(argv):
    if len(argv) == 3 and argv[0] == "serve":
        serve(argv[1], int(argv[2]))
        return 0
    if len(argv) != 1 or argv[0] != "call":
        raise Refused("VPN takes a provider session and one structured operation")
    data = sys.stdin.buffer.read(8193)
    if len(data) > 8192:
        raise Refused("the VPN request is too large")
    value = json.loads(data)
    # References carry the observer locator; discovery and recovery use the
    # current provider's private session, never a new observer for a stale row.
    locator = os.environ.get("SPARK_SHELL_VPN_SESSION", "")
    result = request(locator, value, "vpn")
    print(json.dumps(result))
    return 1 if isinstance(result, dict) and result.get("status") in ("failed", "cancelled", "unconfirmed", "partial") else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print(json.dumps({"status": "unconfirmed", "receipt": tr("the native VPN session is unavailable; refresh its state")}))
        sys.exit(1)
