"""Provider-owned VPN imports: private preparation before human confirmation."""
import os
from pathlib import Path
import re
import stat
import time
import uuid

from vpn import Refused
from vpn_contract import review
from vpn_import import identity, private_workspace, prepare, stage
from vpn_creation import create
import vpn_assets


def manifest(folder, check=lambda: None):
    """Bind every private credential asset without exporting its contents."""
    folder = private_workspace(folder)
    result, count = {}, 0
    for directory, directories, files in os.walk(folder, followlinks=False):
        for name in directories + files:
            check()
            count += 1
            if count > 128:
                raise Refused("the private VPN import has too many assets")
            path = Path(directory)/name
            info = path.lstat()
            if (info.st_uid != os.getuid() or stat.S_ISLNK(info.st_mode) or
                stat.S_IMODE(info.st_mode) != (0o700 if name in directories else 0o600)):
                raise Refused("a private VPN import asset changed; prepare the import again")
            if name in files:
                result[str(path.relative_to(folder))] = identity(info)
    return result


def durable(folder, selected, check):
    """Persist credential bytes and directory entries before native TO_DISK."""
    for name, expected in selected.items():
        check()
        fd = os.open(folder/name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if identity(os.fstat(fd)) != expected:
                raise Refused("the prepared VPN files changed; prepare the import again")
            os.fsync(fd)
        finally:
            os.close(fd)
    for directory, _, _ in os.walk(folder, topdown=False, followlinks=False):
        check()
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    if manifest(folder, check) != selected:
        raise Refused("the prepared VPN files changed; prepare the import again")


class Imports:
    """At most eight unconfirmed imports, each scoped to this provider session.

    Unsubmitted drafts expire and are removed on normal shutdown. Once native
    creation is attempted, retain files on uncertainty: a lost acknowledgement
    must never break an existing native profile's credential references.
    """
    def __init__(self, native, locator, folder=None):
        self.native, self.locator = native, locator
        self.folder = folder or Path(os.environ.get("XDG_STATE_HOME", str(Path.home()/".local/state"))) / "spark-shell/vpn-imports"
        self.entries = {}

    def expire(self):
        for token, entry in list(self.entries.items()):
            if time.monotonic() >= entry["expires"]:
                self.discard(token)

    def discard(self, token):
        entry = self.entries[token]
        entry["connection"].clear_secrets()
        del self.entries[token]
        vpn_assets.release(entry["owner"], entry["lease"], entry["attempted"])

    def close(self):
        for token in list(self.entries):
            self.discard(token)

    def collect(self):
        vpn_assets.collect(self.folder, self.native)

    def selected(self, reference):
        self.expire()
        if not isinstance(reference, str) or not re.fullmatch(r"vpn-prepared:" + self.locator + r":[0-9a-f]{32}", reference):
            raise Refused("choose a prepared import from this VPN session")
        token = reference.rsplit(":", 1)[1]
        if token not in self.entries or self.entries[token]["attempted"]:
            raise Refused("this VPN import expired or was already submitted; refresh its native state")
        return token, self.entries[token]

    def prepare(self, values):
        if (not isinstance(values, dict) or set(values) != {"protocol", "source", "name"}
            or values["protocol"] not in ("wireguard", "openvpn")
            or not isinstance(values["source"], str) or not values["source"].startswith("/")
            or not 1 <= len(values["source"]) <= 1024 or any(not c.isprintable() for c in values["source"])):
            raise Refused("choose a local WireGuard or OpenVPN file and a profile name")
        self.native.check()
        self.collect()
        self.expire()
        if len(self.entries) >= 8:
            raise Refused("finish or cancel a prepared VPN import before preparing another")
        owner = folder = lease = None
        try:
            owner, folder, lease = vpn_assets.allocate(self.folder)
            source = Path(values["source"])
            staged = stage(values["protocol"], source, identity(source.lstat()), folder, self.native.check)
            connection = prepare(values["protocol"], staged, values["name"], folder, self.native.check)
            assets = manifest(folder, self.native.check)
            from gi.repository import NM
            public_review = review(connection.to_dbus(NM.ConnectionSerializationFlags.NO_SECRETS).unpack())
            token = uuid.uuid4().hex
            reference = "vpn-prepared:" + self.locator + ":" + token
            self.entries[token] = {"owner": owner, "lease": lease, "folder": folder, "connection": connection, "assets": assets,
                "expires": time.monotonic() + 600, "attempted": False, "review": public_review}
            return {"status": "succeeded", "receipt": "VPN import prepared for review; no native profile has been created",
                    "prepared": reference, "review": public_review}
        except Refused:
            if owner is not None:
                vpn_assets.release(owner, lease, False)
            raise
        except Exception:
            if owner is not None:
                vpn_assets.release(owner, lease, False)
            raise Refused("the private VPN import could not be prepared; select its source again") from None

    def commit(self, reference):
        token, entry = self.selected(reference)
        self.native.check()
        if manifest(entry["folder"], self.native.check) != entry["assets"]:
            raise Refused("the prepared VPN files changed; prepare the import again")
        identifier = entry["connection"].get_uuid()
        try:
            durable(entry["folder"], entry["assets"], self.native.check)
            vpn_assets.state(entry["owner"], "submitting", identifier)
        except OSError:
            raise Refused("the private VPN files could not be persisted; no profile was created") from None
        # Mark before calling the native creation boundary. Never automatically
        # delete files which an unacknowledged native profile may reference.
        entry["attempted"] = True
        try:
            result = create(self.native, entry["connection"])
        except Refused as exc:
            if exc.status in ("failed", "cancelled"):
                vpn_assets.state(entry["owner"], "prepared")
                entry["attempted"] = False  # Native creation was not dispatched.
            raise
        try:
            vpn_assets.state(entry["owner"], "saved", identifier, result["recovery"])
            if manifest(entry["folder"], self.native.check) != entry["assets"]:
                raise Refused("the private VPN assets changed")
            self.discard(token)
        except Exception:
            exc = Refused("VPN creation finished but its final private state is unconfirmed; inspect its recovery", "unconfirmed")
            exc.recovery = result["recovery"]
            raise exc from None
        return result

    def cancel(self, reference):
        token, _ = self.selected(reference)
        self.discard(token)
        return {"status": "succeeded", "receipt": "the prepared VPN import was cancelled"}
