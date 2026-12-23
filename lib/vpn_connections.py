"""VPN tunnel lifecycle through exact native profile and activation objects."""
import re
import time
import uuid

from spark_lang import tr
from vpn import ACTIVE, NM, ROOT, SETTINGS, Denied, Profiles, Refused, kind, read_receipt, receipts, save, settings_digest, transaction


def object_path(value):
    return isinstance(value, str) and re.fullmatch(r"(?:/[A-Za-z0-9_]+)+", value)


def lifetime(value):
    return (isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)
            and re.fullmatch(r"[0-9a-f]{32}", value[0]) and type(value[1]) is int and value[1] >= 0)


def activation(value):
    return (isinstance(value, dict) and set(value) == {"path", "profile", "state", "devices"}
            and object_path(value["path"]) and object_path(value["profile"])
            and type(value["state"]) is int and 0 <= value["state"] <= 4
            and isinstance(value["devices"], list) and len(value["devices"]) <= 32
            and all(object_path(path) for path in value["devices"]))


def load(folder, token):
    record = read_receipt(folder, token, "vpn-connection")
    try:
        required = {"version", "action", "phase", "dispatching", "target", "active"}
        optional = {"activation_lifetime", "base", "activation", "active_profile_version", "credential_reply"}
        target = record["target"]
        if (not required <= set(record) or set(record) - required - optional or record["version"] != 1
            or record["action"] not in ("connect", "disconnect", "remove")
            or record["phase"] not in ("pending", "connecting", "connected", "disconnected", "removed", "recovering", "reconnecting", "recovered")
            or type(record["dispatching"]) is not bool
            or set(target) != {"bus", "owner", "path", "uuid", "type", "version", "lifetime", "digest"}
            or not re.fullmatch(r"[0-9a-f]{64}", target["digest"])
            or not re.fullmatch(r"[0-9a-f]{32}", target["bus"])
            or not re.fullmatch(r":[0-9]+\.[0-9]+", target["owner"])
            or not object_path(target["path"]) or not lifetime(target["lifetime"])
            or not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", target["uuid"])
            or type(target["version"]) is not int or target["version"] < 1
            or target["type"] not in ("wireguard", "openvpn")
            or not isinstance(record["active"], list) or len(record["active"]) > 1
            or any(not activation(value) or value["profile"] != target["path"] for value in record["active"])):
            raise ValueError()
        if "activation" in record and not object_path(record["activation"]):
            raise ValueError()
        if record.get("activation_lifetime") is not None and not lifetime(record["activation_lifetime"]):
            raise ValueError()
        if "active_profile_version" in record and (type(record["active_profile_version"]) is not int or record["active_profile_version"] < 1):
            raise ValueError()
        if "credential_reply" in record and (record["credential_reply"] is not True
            or record["action"] != "connect" or target["type"] != "openvpn"):
            raise ValueError()
        if (record["action"] == "connect" and record["active"] and record["active"][0]["path"] != record.get("activation")
            or record["action"] == "remove" and record["active"]
            or record["action"] == "disconnect" and len(record["active"]) != 1):
            raise ValueError()
        if "base" in record:
            base = record["base"]
            if (set(base) != {"path", "profile", "state", "devices", "lifetime", "device_lifetimes"}
                or not activation({key: base[key] for key in ("path", "profile", "state", "devices")})
                or not lifetime(base["lifetime"]) or not isinstance(base["device_lifetimes"], list)
                or len(base["device_lifetimes"]) != len(base["devices"])
                or not all(lifetime(value) for value in base["device_lifetimes"])):
                raise ValueError()
        return record
    except (KeyError, TypeError, ValueError):
        raise Refused("the private VPN connection receipt is invalid") from None


class Connections(Profiles):
    def binding(self, row):
        version, settings = self.profile(row["path"])
        if version != row["version"]:
            raise Refused("the selected native VPN profile changed")
        return {"bus": self.bus_id, "owner": self.owner, "path": row["path"], "uuid": row["uuid"],
                "type": row["type"], "version": version, "digest": settings_digest(settings),
                "lifetime": list(self.observer.version(row["path"]))}

    def selected_activation(self, reference):
        row = self.selected(reference, mutable=True)
        if len(row["active"]) > 1:
            raise Refused("this VPN profile has multiple native activations; choose one in the native manager")
        return row, row["active"][0] if row["active"] else None

    def profile_matches(self, target, unchanged=False):
        self.check()
        if self.bus_id != target["bus"] or self.owner != target["owner"] or self.observer is None:
            raise Refused("the original VPN manager ended; refresh the profiles")
        lifetime = self.observer.version(target["path"])
        if lifetime[0] == target["lifetime"][0] and list(lifetime) != target["lifetime"]:
            raise Refused("the selected VPN profile was replaced")
        version, settings = self.profile(target["path"])
        if (settings.get("connection", {}).get("uuid") != target["uuid"] or kind(settings) != target["type"]
            or settings_digest(settings) != target["digest"]
            or unchanged and version != target["version"]):
            raise Refused("the selected native VPN profile changed")
        return version, settings

    def begin(self, action, row, folder):
        token = uuid.uuid4().hex
        record = {"version": 1, "action": action, "phase": "pending", "dispatching": False,
                  "target": self.binding(row), "active": row["active"]}
        save(folder, token, record)
        self.recovery = "vpn-connection:" + token
        return token, record

    def disconnection(self, reference):
        row, active = self.selected_activation(reference)
        base = None
        if active is not None:
            base_path = str(self.get(active["path"], ACTIVE, "SpecificObject")) if row["type"] == "openvpn" else str(self.get(ROOT, NM, "PrimaryConnection"))
            if base_path == active["path"]:
                # A tunnel that takes the default route is the primary connection itself:
                # the base is the one other network under it, or none where that is unclear.
                under = [a["path"] for a in self.active() if a["path"] != base_path and a["state"] == 2
                         and str(self.get(a["path"], ACTIVE, "Type")) not in ("wireguard", "vpn", "tun", "loopback", "dummy")]
                base_path = under[0] if len(under) == 1 else '/'
            if base_path != '/':
                base = self.base_connection(base_path)
        return row, active, base

    @transaction
    def disconnect(self, reference, folder=None):
        row, active, base = self.disconnection(reference)
        if active is None:
            return {"status": "succeeded", "receipt": tr("the selected native VPN is already disconnected")}
        folder = receipts() if folder is None else folder
        token, record = self.begin("disconnect", row, folder)
        if base is not None:
            record['base'] = base
        record["activation_lifetime"] = list(self.observer.version(active["path"]))
        record["dispatching"] = True
        save(folder, token, record)
        self.selected(reference, mutable=True)
        self.call(ROOT, NM, "DeactivateConnection", self.dbus.ObjectPath(active["path"]))
        end = min(self.deadline, time.monotonic() + 15)
        while True:
            self.check()
            now = self.active()
            remaining = [a for a in now if a["path"] == active["path"]]
            if not remaining:
                break
            if (remaining[0]["profile"] != row["path"] or
                list(self.observer.version(active["path"])) != record["activation_lifetime"]):
                raise Refused("the native activation was replaced; its state is unconfirmed", "unconfirmed")
            if time.monotonic() >= end:
                raise Refused("the selected VPN is still disconnecting; refresh its status", "unconfirmed")
            time.sleep(.05)
        record["active_profile_version"] = self.profile_matches(record["target"], unchanged=True)[0]
        record["phase"] = "disconnected"
        save(folder, token, record)
        if any(a["profile"] == row["path"] for a in now):
            return {"status": "partial", "receipt": tr("the selected VPN activation ended; a later native activation was preserved"),
                    "recovery": self.recovery}
        return {"status": "succeeded", "receipt": tr("the selected native VPN activation is disconnected"), "recovery": self.recovery}

    @transaction
    def remove(self, reference, folder=None):
        row = self.selected(reference, mutable=True)
        if row["active"]:
            raise Refused("disconnect this VPN before removing its saved profile")
        folder = receipts() if folder is None else folder
        token, record = self.begin("remove", row, folder)
        record["dispatching"] = True
        save(folder, token, record)
        self.selected(reference, mutable=True)
        self.call(row["path"], SETTINGS, "Delete")
        # Native Delete removes persistence. Read every current profile before
        # reporting completion; never remove a recreated UUID or equal name.
        paths = [str(path) for path in self.call(ROOT + "/Settings", NM + ".Settings", "ListConnections")]
        if row["path"] in paths:
            raise Refused("the native VPN profile is still present; removal is not confirmed", "unconfirmed")
        replaced = False
        for path in paths:
            try:
                _, settings = self.profile(path)
            except Denied:
                continue  # another account's private profile; its UUID cannot be read
            if settings.get("connection", {}).get("uuid") == row["uuid"]:
                replaced = True
        self.check()
        record["phase"] = "removed"
        save(folder, token, record)
        return {"status": "partial" if replaced else "succeeded",
                "receipt": (tr("the selected VPN profile was removed; a recreated native profile was preserved") if replaced else
                            tr("the selected saved VPN profile was removed")), "recovery": self.recovery}

    def base_connection(self, path=None):
        path = str(self.get(ROOT, NM, "PrimaryConnection")) if path is None else path
        if path == "/":
            raise Refused("connect a native network before connecting this VPN")
        active = next((a for a in self.active() if a["path"] == path and a["state"] == 2), None)
        if active is None:
            raise Refused("the native base connection changed; refresh the VPN profiles")
        return {**active, "lifetime": list(self.observer.version(path)),
                "device_lifetimes": [list(self.observer.version(p)) for p in active["devices"]]}

    def check_base(self, base):
        """A provider restart may keep native paths, never reuse a live lifetime."""
        now = self.base_connection(base["path"])
        if any(now[key] != base[key] for key in ("path", "profile", "state", "devices")):
            raise Refused("the original base connection changed; preserve its current state")
        for before, current in zip([base["lifetime"], *base["device_lifetimes"]],
                                   [now["lifetime"], *now["device_lifetimes"]]):
            if before[0] == current[0] and before != current:
                raise Refused("the original base device was replaced; refresh its state")

    def available_interface(self, settings):
        wireguard = kind(settings) == "wireguard"
        name = str(settings["connection"].get("interface-name", "")) if wireguard else str(settings.get("vpn", {}).get("data", {}).get("dev", ""))
        if not wireguard and name in ("", "tun", "tap"):
            return  # the native plugin allocates an unused interface name
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", name) or name in ("lo", ".", ".."):
            raise Refused("this VPN profile needs a valid native interface name")
        end = min(self.deadline, time.monotonic() + (0 if wireguard else 5))
        while True:
            paths = self.call(ROOT, NM, "GetDevices")
            occupied = False
            try:
                for path in paths:
                    if str(self.get(path, NM + ".Device", "Interface")) == name:
                        occupied = True
            except Refused:
                self.check()
                # As with activations, only a successful fresh enumeration can
                # prove a failed object read was caused by native removal.
                if path in self.call(ROOT, NM, "GetDevices") or time.monotonic() >= end:
                    raise
                continue
            if not occupied:
                if set(paths) != set(self.call(ROOT, NM, "GetDevices")):
                    if time.monotonic() >= end:
                        raise Refused("native VPN interfaces changed; refresh their state")
                    continue
                return
            # OpenVPN may acknowledge disconnection before its exit notification
            # and TUN cleanup finish. Wait read-only; never reuse an occupied
            # interface or terminate its native owner to make room.
            if time.monotonic() >= end:
                raise Refused("the VPN interface already exists; preserve its native owner")
            self.check()
            time.sleep(.05)

    def ip_configuration(self, activation):
        observed = {}
        for family in (4, 6):
            path = str(self.get(activation, ACTIVE, "Ip" + str(family) + "Config"))
            if path == "/":
                continue
            interface = NM + ".IP" + str(family) + "Config"
            observed[str(family)] = {"addresses": self.get(path, interface, "AddressData"),
                                     "routes": self.get(path, interface, "RouteData")}
        return observed

    def connection(self, reference, credentials=None):
        row, active = self.selected_activation(reference)
        if active is not None:
            if active["state"] == 2:
                return row, active, None, None, None
            raise Refused("the selected VPN activation is still changing; refresh its status")
        target = self.binding(row)
        if credentials is not None and (credentials.closed or credentials.target != target):
            raise Refused('the VPN activation differs from the authorized credential target')
        _, settings = self.profile_matches(target, unchanged=True)
        base = self.base_connection()
        self.available_interface(settings)
        return row, None, target, settings, base

    @transaction
    def connect(self, reference, folder=None, credentials=None):
        row, active, target, settings, base = self.connection(reference, credentials)
        if active is not None:
            return {"status": "succeeded", "receipt": tr("the selected native VPN is already active")}
        folder = receipts() if folder is None else folder
        token, record = self.begin("connect", row, folder)
        record["base"] = base
        record["dispatching"] = True
        save(folder, token, record)
        try:
            self.selected(reference, mutable=True)
            if self.base_connection() != base:
                raise Refused("the native base connection changed before activation")
            self.available_interface(settings)
            self.selected(reference, mutable=True)
            self.profile_matches(target, unchanged=True)
            if credentials is not None:
                credentials.recovery = self.recovery
                credentials.arm(target)
            activation = str(self.call(ROOT, NM, "ActivateConnection", self.dbus.ObjectPath(row["path"]),
                                      self.dbus.ObjectPath("/"), self.dbus.ObjectPath(base["path"] if row["type"] == "openvpn" else "/")))
        except Refused:
            if not self.dispatched:
                # Nothing was sent, so there is no activation to undo.
                record["dispatching"] = False
                save(folder, token, record)
                self.recovery = None
            raise
        record["activation"] = activation
        record["activation_lifetime"] = None
        record["phase"] = "connecting"
        save(folder, token, record)
        active = self.wait_connected(record, folder, token, credentials=credentials)
        record["active"] = [active]
        if credentials is not None and credentials.delivery_complete():
            record["active_profile_version"] = self.activated_profile(target, credential_reply=True)
        else:
            record["active_profile_version"] = self.activated_profile(target)
        self.check()
        record["phase"] = "connected"
        save(folder, token, record)
        return {"status": "succeeded", "receipt": tr("the native VPN is active with an assigned IP configuration"),
                "peer_reachability": "unconfirmed", "recovery": self.recovery}

    def connecting_activation(self, record):
        """Read the acknowledged activation without adopting a replacement."""
        activation = record['activation']
        candidates = [a for a in self.active() if a['path'] == activation]
        if not candidates:
            raise Refused('the native VPN activation ended before connection was verified', 'unconfirmed')
        active = candidates[0]
        if active['profile'] != record['target']['path']:
            raise Refused('the native VPN activation identity changed', 'unconfirmed')
        lifetime = None
        if activation in (self.observer.activations or set()):
            lifetime = list(self.observer.version(activation))
            previous = record['activation_lifetime']
            if lifetime[1] > 1 or previous and previous[0] == lifetime[0] and previous != lifetime:
                raise Refused('the native VPN activation was replaced', 'unconfirmed')
        if active['state'] >= 3:
            raise Refused('the native VPN did not reach its active state; inspect its recovery receipt', 'unconfirmed')
        return active, lifetime

    def wait_connected(self, record, folder, token, credentials=None):
        activation = record["activation"]
        end = min(self.deadline, time.monotonic() + 35)
        while True:
            # Persist observed delivery before verifying activation. After a
            # provider restart, an unexplained second revision is never adopted.
            if credentials is not None and credentials.delivery_complete() and not record.get("credential_reply"):
                record["credential_reply"] = True
                save(folder, token, record)
            self.check()
            active, lifetime = self.connecting_activation(record)
            if lifetime is not None:
                previous = record["activation_lifetime"]
                if previous != lifetime:
                    record["activation_lifetime"] = lifetime
                    save(folder, token, record)
            if active["state"] == 2 and record["activation_lifetime"] is not None:
                # Activation and IP object property delivery need not be atomic.
                observed = self.ip_configuration(activation)
                if any(values["addresses"] for values in observed.values()):
                    break
            if time.monotonic() >= end:
                raise Refused("the native VPN did not reach its active state; inspect its recovery receipt", "unconfirmed")
            time.sleep(.05)
        # Readback comes from the native IP configuration attached to this exact
        # activation. It describes assigned state, not a claim of peer traffic.
        if (list(self.observer.version(activation)) != record["activation_lifetime"] or
            [a for a in self.active() if a["path"] == activation] != [active]):
            raise Refused("the native VPN activation changed during verification", "unconfirmed")
        if credentials is not None and credentials.delivery_complete() and not record.get("credential_reply"):
            record["credential_reply"] = True
            save(folder, token, record)
        return active

    def activated_profile(self, target, credential_reply=False):
        # NM refreshes the applied connection's native secrets once during a
        # successful activation, even when their values did not change. Permit
        # exactly that revision, with every public setting still unchanged.
        # A reply from our scoped agent adds one native secret-cache update.
        # Extra edits, including secret-only edits, cannot become an undo baseline.
        expected = target['version'] + 1 + int(credential_reply)
        return self.profile_matches({**target, "version": expected}, unchanged=True)[0]

    def activation_versions(self, record, active):
        if "active_profile_version" in record:
            return [record["active_profile_version"]]
        version = record["target"]["version"]
        if record.get("credential_reply"):
            # The acknowledged agent reply explains this cache revision even
            # while authentication is pending or being rejected by the plugin.
            return [version + 2]
        versions = [version]
        if active["state"] == 2 and any(values["addresses"] for values in self.ip_configuration(active["path"]).values()):
            versions.append(version + 1)
        return versions

    def reconnection(self, record):
        """Read-only native eligibility shared by planning and reconnection."""
        target = {**record["target"], "version": record.get("active_profile_version", record["target"]["version"])}
        version, settings = self.profile_matches(target, unchanged=record["phase"] != "reconnecting")
        if "base" not in record:
            raise Refused("the original base connection was not recorded; use a fresh native selection")
        self.check_base(record["base"])
        current = [a for a in self.active() if a["profile"] == target["path"]]
        if record["phase"] == "recovered":
            if len(current) != 1 or current[0]["path"] != record.get("activation") or current[0]["state"] != 2:
                raise Refused("this VPN recovery receipt was already used; refresh the current connection")
            previous, now = record.get("activation_lifetime"), list(self.observer.version(current[0]["path"]))
            if previous and previous[0] == now[0] and previous != now:
                raise Refused("the recovered VPN activation was replaced; refresh its current state")
        elif record["phase"] == "reconnecting":
            if version not in (target['version'], target['version'] + 1):
                raise Refused('the native VPN profile changed during reconnection; preserve its current settings')
            if not record.get("activation"):
                raise Refused("VPN reconnection was not acknowledged; refresh its current state", "unconfirmed")
            if len(current) != 1 or current[0]["path"] != record["activation"]:
                raise Refused("the recovering VPN activation ended or changed; use a fresh native selection", "unconfirmed")
            self.connecting_activation(record)
        else:
            if record["phase"] != "disconnected" or current:
                raise Refused("the original disconnection is not confirmed or a later VPN is active; preserve its current state")
            self.available_interface(settings)
        return target, settings

    def reconnect(self, record, folder, token):
        target, settings = self.reconnection(record)
        if record['phase'] == 'recovered':
            return {"status": "succeeded", "receipt": tr("the recovered native VPN remains active")}
        if record['phase'] != 'reconnecting':
            # Write intent before dispatch. A lost activation reply can never
            # adopt a later native activation by UUID or automatically retry.
            previous = dict(record)
            record["phase"] = "reconnecting"
            record.pop("activation", None)
            record["activation_lifetime"] = None
            save(folder, token, record)
            try:
                self.check_base(record["base"])
                reference = next((row["id"] for row in self.snapshot() if row["path"] == target["path"]), None)
                row = self.selected(reference, mutable=True)
                if row["active"]:
                    raise Refused("another client activated this VPN; preserve its current state")
                self.available_interface(settings)
                self.selected(reference, mutable=True)
                self.profile_matches(target, unchanged=True)
                record["activation"] = str(self.call(ROOT, NM, "ActivateConnection", self.dbus.ObjectPath(target["path"]),
                    self.dbus.ObjectPath("/"), self.dbus.ObjectPath(record["base"]["path"] if target["type"] == "openvpn" else "/")))
            except Refused:
                if not self.dispatched:
                    # Nothing was sent; the disconnection stays undoable.
                    record.clear()
                    record.update(previous)
                    save(folder, token, record)
                raise
            save(folder, token, record)
        self.wait_connected(record, folder, token)
        record["active_profile_version"] = self.activated_profile(target)
        record["phase"] = "recovered"
        save(folder, token, record)
        return {"status": "succeeded", "receipt": tr("the original native VPN profile is active again"),
                "peer_reachability": "unconfirmed"}

    @transaction
    def restore_connection(self, token, folder=None):
        folder = receipts() if folder is None else folder
        record = load(folder, token)
        self.recovery = token
        target = record["target"]
        self.check()
        if self.bus_id != target["bus"] or self.owner != target["owner"] or self.observer is None:
            raise Refused("the original VPN manager ended; recovery preserves current connections")
        if record["action"] == "disconnect":
            return self.reconnect(record, folder, token.split(":")[1])
        if record["action"] == "remove":
            raise Refused("removed VPN credentials require a new human import; the profile cannot be recreated from this public receipt")
        version, _ = self.profile_matches(target)
        if not record["dispatching"]:
            record["phase"] = "recovered"
            save(folder, token.split(":")[1], record)
            return {"status": "succeeded", "receipt": tr("no VPN activation was dispatched")}
        path = record.get("activation")
        if not path:
            raise Refused("the VPN activation was not acknowledged; select its current native state before disconnecting", "unconfirmed")
        active = next((value for value in self.active() if value["path"] == path), None)
        if active is not None:
            if record["phase"] == "recovered":
                raise Refused("this VPN recovery receipt was already used; refresh its current state")
            versions = self.activation_versions(record, active)
            if active["profile"] != target["path"] or version not in versions:
                raise Refused("the native VPN profile changed; recovery preserves its activation")
            observed = list(self.observer.version(path))
            previous = record.get("activation_lifetime")
            if (previous is not None and observed[0] == previous[0] and observed != previous
                or previous is None and observed[1] > 1):
                raise Refused("the original VPN activation was replaced; recovery leaves it alone")
            if record["active"] and active["devices"] != record["active"][0]["devices"]:
                raise Refused("the VPN devices changed; recovery preserves the current activation")
            record["phase"] = "recovering"
            save(folder, token.split(":")[1], record)
            self.profile_matches({**target, "version": version}, unchanged=True)
            if [value for value in self.active() if value["path"] == path] != [active]:
                raise Refused("the VPN activation changed before recovery")
            self.call(ROOT, NM, "DeactivateConnection", self.dbus.ObjectPath(path))
            end = min(self.deadline, time.monotonic() + 15)
            while any(value["path"] == path for value in self.active()):
                self.check()
                if time.monotonic() >= end:
                    raise Refused("the original VPN activation has not ended; recovery is unconfirmed", "unconfirmed")
                time.sleep(.05)
        self.profile_matches(target)
        current = self.active()
        record["phase"] = "recovered"
        save(folder, token.split(":")[1], record)
        if any(value["profile"] == target["path"] for value in current):
            return {"status": "partial", "receipt": tr("the original VPN activation ended; a later native activation was preserved")}
        return {"status": "succeeded", "receipt": tr("the original VPN activation ended; native base connections were preserved")}

    def connection_recovery_available(self, record):
        """Read-only eligibility for offering a guarded native recovery."""
        if record["phase"] in ("recovered", "removed") or not record["dispatching"] or record["action"] == "remove":
            return False
        target = record["target"]
        if record["action"] == "disconnect":
            self.reconnection(record)
            return True
        version, _ = self.profile_matches(target)
        path = record.get("activation")
        if not path:
            return False  # A lost activation reply cannot identify its owner.
        active = next((a for a in self.active() if a["path"] == path), None)
        if active is None:
            return True  # Idempotent verification closes a lost recovery result.
        versions = self.activation_versions(record, active)
        observed, previous = list(self.observer.version(path)), record.get("activation_lifetime")
        return (active["profile"] == target["path"] and version in versions and
                not (previous and observed[0] == previous[0] and observed != previous or previous is None and observed[1] > 1) and
                (not record["active"] or active["devices"] == record["active"][0]["devices"]))
