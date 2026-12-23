"""Join a network through iwd; undo forgets only the profile the join created.

iwd saves a network after its first successful connection. It sends the
passphrase request to the agent of the client that started the connection,
so a short-lived agent on this bus connection answers one request for the
selected network only, then forgets the passphrase. The receipt keeps public
identities. Ownership of the new profile is proven by the observer: exactly
one add event for it, in this observer's lifetime, after the join started.
Calls go through the session's asynchronous executor: a blocking call would
hold the bus connection while iwd waits for this connection's agent.
"""
from contextlib import contextmanager
import time
import uuid

from network import save
from wifi_profiles import IWD, Refused, Rejected
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path has no lib on its path
from spark_lang import tr  # noqa: E402

MANAGER = "/net/connman/iwd"
SETTLE = .5
AGENT = "/org/forgewright/spark_shell/wifi_agent/"


class Passphrase:
    """The answer to one passphrase request, from the sender and for the network it accepts."""
    def __init__(self, accept, password):
        self.accept, self.password, self.asked = accept, password, 0

    def answer(self, network, sender):
        self.asked += 1
        if self.asked > 1 or not self.password or not self.accept(str(network), str(sender)):
            return None
        value, self.password = self.password, ""
        return value

    def clear(self):
        self.password = ""


@contextmanager
def dbus_agent(native, path, passphrase):
    import dbus
    import dbus.service

    class Canceled(dbus.DBusException):
        _dbus_error_name = IWD + ".Agent.Error.Canceled"

    class Agent(dbus.service.Object):
        @dbus.service.method(IWD + ".Agent", in_signature="", out_signature="")
        def Release(self):
            passphrase.clear()

        @dbus.service.method(IWD + ".Agent", in_signature="o", out_signature="s", sender_keyword="sender")
        def RequestPassphrase(self, network, sender=None):
            value = passphrase.answer(network, sender)
            if value is None:
                raise Canceled("declined")
            return value

        @dbus.service.method(IWD + ".Agent", in_signature="o", out_signature="s")
        def RequestPrivateKeyPassphrase(self, network):
            raise Canceled("declined")

        @dbus.service.method(IWD + ".Agent", in_signature="o", out_signature="ss")
        def RequestUserNameAndPassword(self, network):
            raise Canceled("declined")

        @dbus.service.method(IWD + ".Agent", in_signature="os", out_signature="s")
        def RequestUserPassword(self, network, user):
            raise Canceled("declined")

        @dbus.service.method(IWD + ".Agent", in_signature="s", out_signature="")
        def Cancel(self, reason):
            passphrase.clear()

    agent = Agent(native.bus, path)
    try:
        native.call(MANAGER, IWD + ".AgentManager", "RegisterAgent", dbus.ObjectPath(path))
        try:
            yield
        finally:
            try:
                # Not through the executor, which refuses every call once the
                # request is cancelled or late. iwd answers this without the agent.
                native.bus.get_object(native.owner, MANAGER, introspect=False).get_dbus_method(
                    "UnregisterAgent", IWD + ".AgentManager")(dbus.ObjectPath(path), timeout=2)
            except Exception:
                pass  # iwd also drops an agent whose connection ends
    finally:
        passphrase.clear()
        agent.remove_from_connection()


def agent(native, path, passphrase):
    return getattr(native, "iwd_agent", dbus_agent)(native, path, passphrase)


def objects(native):
    return native.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")


def device(native):
    _, _, address = native.iwd_device()
    return {"bus": native.bus_id, "owner": native.owner, "interface": native.device,
            "path": native.device_path, "address": address}


def bind(native, expected):
    if str(native.bus.get_name_owner(native.service)) != native.owner or device(native) != expected:
        raise Refused("the native Wi-Fi interface changed; recovery needs a current selection", "unconfirmed")


def station(values, device_path):
    found = values.get(device_path, {}).get(IWD + ".Station")
    if found is None:
        raise Refused("the native Wi-Fi interface changed; refresh the networks", "unconfirmed")
    network = str(found.get("ConnectedNetwork", "/")) if found.get("State") == "connected" else "/"
    return str(found.get("State", "")), network


def known(values):
    return {str(p): [str(v[IWD + ".KnownNetwork"]["Name"]), str(v[IWD + ".KnownNetwork"]["Type"])]
            for p, v in values.items() if IWD + ".KnownNetwork" in v}


def network_of(values, path):
    found = values.get(str(path), {}).get(IWD + ".Network")
    return None if found is None else {"name": str(found["Name"]), "type": str(found["Type"]),
                                       "known": str(found.get("KnownNetwork", "/")) or "/"}


def connect(native, folder, target, password, hidden=None):
    import wifi_join
    if getattr(native, "observer", None) is None:
        raise Refused("join a network from a live native Wi-Fi session")
    row = native.selected(target)
    if not row.get("mutable") or row.get("kind") != ("interface" if hidden is not None else "access-point"):
        raise Refused("select a current supported native access point")
    if hidden is not None:
        row = wifi_join.hidden_row(row, hidden)
        if row["security"] == "wpa3":
            # iwd's hidden join takes no security, and its psk type is WPA2 or WPA3.
            raise Refused("iwd cannot confirm WPA3 on a hidden network; choose WPA2 or join it with iwctl")
    # iwd stores WPA2 and WPA3 personal networks alike; check the passphrase
    # against the stricter WPA2 form unless the person chose WPA3 explicitly.
    wifi_join.check({**row, "security": "wpa2" if row["security"] == "psk" else row["security"]}, password)
    kind = "open" if row["security"] == "open" else "psk"
    if kind == "psk" and len(password) == 64:
        # iwd's agent is asked for a passphrase; it takes no key of 64 digits.
        raise Refused("iwd takes a passphrase of 8 to 63 characters, not a 64 digit key")
    values = objects(native)
    before = station(values, native.device_path)
    if before[0] not in ("connected", "disconnected"):
        raise Refused("the native Wi-Fi connection is still changing; refresh the networks")
    saved = known(values)
    if [row["name"], kind] in saved.values():
        raise Refused("iwd already saved this network; connect to its saved profile")
    previous = network_of(values, before[1]) if before[1] != "/" else None
    token = uuid.uuid4().hex
    record = {"version": 1, "manager": "iwctl", "device": device(native), "phase": "pending",
              "name": row["name"], "type": kind, "hidden": hidden is not None,
              "network": None if hidden is not None else row["path"], "created": None, "lifetime": None,
              "previous": {"network": before[1], "known": previous["known"] if previous else "/"}, "known": saved}
    save(folder, token, record)
    # iwd names a network by its device, the SSID's bytes in hex and its type.
    asked = native.device_path + "/" + row["ssid_hex"] + "_psk" if hidden is not None else row["path"]
    passphrase = Passphrase(lambda path, sender: path == asked and sender == native.owner, password)
    try:
        native.selected(target)
        bind(native, record["device"])
        values = objects(native)
        if station(values, native.device_path) != before or known(values) != saved:
            raise Refused("native Wi-Fi changed; refresh the networks")
        with native.observer.lock:
            epoch, generations = native.observer.epoch, native.observer.generations.copy()
        record["phase"] = "connecting"
        save(folder, token, record)
        with agent(native, AGENT + token, passphrase):
            native.check_selection()
            try:
                if hidden is not None:
                    native.call(native.device_path, IWD + ".Station", "ConnectHiddenNetwork", row["name"])
                else:
                    native.call(row["path"], IWD + ".Network", "Connect")
            except Refused as exc:
                if exc.native.endswith(".Failed"):
                    # iwd answers once the network has taken the connection or turned it down, as for a wrong key
                    raise Rejected("the selected network did not connect") from None
                raise
        passphrase.clear()
        created, joined = wait_created(native, record)
        # iwd announces the new profile before it answers Connect. Exactly one
        # add event since the snapshot proves it is this join's profile.
        deadline = time.monotonic() + 5
        while native.observer.version(created) != (epoch, generations.get(created, 0) + 1):
            if time.monotonic() >= deadline:
                raise Refused("the new iwd profile's origin was not confirmed", "unconfirmed")
            time.sleep(.05)
        # iwd then updates the profile's timestamp. The update count once it
        # is quiet is this join's own; any later update is another client's
        # replacement (iwd reports it as an update) or a reconnect.
        count, quiet = native.observer.updated(created), time.monotonic()
        while time.monotonic() - quiet < SETTLE:
            if time.monotonic() >= deadline + 5:
                raise Refused("the new iwd profile did not settle", "unconfirmed")
            time.sleep(.05)
            if native.observer.updated(created) != count:
                count, quiet = native.observer.updated(created), time.monotonic()
        if native.observer.version(created) != (epoch, generations.get(created, 0) + 1):
            raise Refused("the new iwd profile's origin was not confirmed", "unconfirmed")
        record.update(created=created, type=joined, lifetime=[epoch, generations.get(created, 0) + 1], updates=count,
                      phase="ready" if joined == kind else "connecting")
        save(folder, token, record)
        if joined != kind:
            raise Refused("the hidden network is open, not protected", "unconfirmed")
        return {"status": "succeeded", "receipt": tr("selected Wi-Fi network connected; iwd saved it"), "undo": token}
    except Exception as exc:
        passphrase.clear()
        try:
            if not isinstance(exc, Refused):
                native.undoing()   # cancelled, or out of time: what it made is still taken back
            recover(native, folder, token, record)
        except Exception:
            raise Refused(tr("the Wi-Fi join was not confirmed; inspect recovery receipt %s before retrying") % ("wifi-join:" + token),
                          "unconfirmed") from None
        raise Refused(wifi_join.failed(exc, kind == "psk", "iwd", back=record["previous"]["network"] != "/")) from None


def kinds(record):
    """iwd's hidden join takes a name only: a protected request can meet an open network."""
    return (record["type"], "open") if record["hidden"] else (record["type"],)


def wait_created(native, record):
    """The connected network is the requested one and iwd saved it anew."""
    deadline = time.monotonic() + 25
    while True:
        values = objects(native)
        state, network = station(values, native.device_path)
        found = network_of(values, network) if network != "/" else None
        if found is not None:
            if found["name"] != record["name"] or found["type"] not in kinds(record) or (
                    record["network"] is not None and network != record["network"]):
                raise Refused("another native network became active", "unconfirmed")
            if found["known"] != "/" and found["known"] not in record["known"]:
                return found["known"], found["type"]
        if time.monotonic() >= deadline:
            raise Refused("the selected native Wi-Fi connection was not confirmed", "unconfirmed")
        time.sleep(.1)


def recover(native, folder, token, record):
    """Forget only this join's profile, then reconnect the previous network."""
    if record["phase"] == "recovered":
        return {"status": "succeeded", "receipt": tr("this Wi-Fi recovery was already completed")}
    bind(native, record["device"])
    values = objects(native)
    saved = known(values)
    created = record["created"]
    if created is None:
        # Interrupted before the receipt named a profile: nothing is ours to
        # forget unless no new profile of this name and type exists.
        if any(path not in record["known"] and value[0] == record["name"] and value[1] in kinds(record)
               for path, value in saved.items()):
            raise Refused("a new iwd profile for this network exists; its origin is unproven, so it was preserved", "unconfirmed")
    elif created in saved:
        if (list(native.observer.version(created)) != record["lifetime"] or saved[created] != [record["name"], record["type"]]
                or native.observer.updated(created) != record.get("updates")):
            raise Refused("the iwd profile changed since the join; it was preserved", "unconfirmed")
    state, network = station(values, native.device_path)
    previous = record["previous"]
    found = network_of(values, network) if network != "/" else None
    ours = found is not None and created is not None and found["known"] == created
    if network not in ("/", previous["network"]) and not ours:
        raise Refused("another native network is now active; recovery left it unchanged", "unconfirmed")
    if record["phase"] == "ready" and network == "/" and created in saved:
        # A disconnect after a completed join, our profile kept, is the person's: no reconnect.
        previous = {**previous, "network": "/"}
    if created is not None and created in saved:
        native.call(created, IWD + ".KnownNetwork", "Forget")
        if created in known(objects(native)):
            raise Refused("the joined Wi-Fi profile's removal was not confirmed", "unconfirmed")
    if previous["network"] != "/":
        values = objects(native)
        prior = network_of(values, previous["network"])
        if prior is None or prior["known"] != previous["known"]:
            raise Refused("the previous Wi-Fi network is unavailable; reconnect it from the networks", "unconfirmed")
        if station(values, native.device_path)[1] != previous["network"]:
            native.call(previous["network"], IWD + ".Network", "Connect")
    deadline = time.monotonic() + 20
    while True:
        values = objects(native)   # one read a turn: a network can leave between two
        state, network = station(values, native.device_path)
        if (network == previous["network"] if previous["network"] != "/" else
                network == "/" or (network_of(values, network) or {"known": "/"})["known"] != created):
            break
        if time.monotonic() >= deadline:
            raise Refused("the previous Wi-Fi state was not confirmed", "unconfirmed")
        time.sleep(.1)
    # iwd briefly removes and re-adds a profile whose file another client
    # rewrites. A profile for this network that exists now was not ours.
    if [record["name"], record["type"]] in known(objects(native)).values():
        raise Refused("a saved iwd profile for this network exists again; it was preserved", "unconfirmed")
    record["phase"] = "recovered"
    save(folder, token, record)
    return {"status": "succeeded", "receipt": tr("previous Wi-Fi network is active; the joined profile was forgotten")
            if previous["network"] != "/" else tr("the joined Wi-Fi profile was forgotten")}
