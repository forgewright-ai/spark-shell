"""Provider-owned VPN imports: private preparation before human confirmation."""
import copy
import os
import ipaddress
from pathlib import Path
import re
import stat
import time
import uuid

from spark_lang import tr
from vpn import Refused, endpoint, host
from vpn_contract import review
from vpn_import import identity, private_workspace, prepare, stage
from vpn_creation import create
import vpn_assets


def connection_review(connection, check):
    """Allowlisted human review from native getters; no serialized secrets."""
    from gi.repository import NM
    result = review(connection.to_dbus(NM.ConnectionSerializationFlags.NO_SECRETS).unpack())
    for family, setting in (("ipv4", connection.get_setting_ip4_config()),
                            ("ipv6", connection.get_setting_ip6_config())):
        check()
        if setting is None:
            continue
        counts = (setting.get_num_addresses(), setting.get_num_routes(), setting.get_num_dns())
        if any(count > 128 for count in counts):
            raise Refused("the VPN import exceeds the supported review size")
        addresses, routes, dns = [], [], []
        for index in range(counts[0]):
            item = setting.get_address(index)
            addresses.append(str(ipaddress.ip_interface(item.get_address() + '/' + str(item.get_prefix()))))
        for index in range(counts[1]):
            item = setting.get_route(index)
            text = str(ipaddress.ip_network(item.get_dest() + '/' + str(item.get_prefix()), strict=False))
            if item.get_next_hop():
                text += ' via ' + str(ipaddress.ip_address(item.get_next_hop()))
            metric = item.get_metric()
            if metric != -1:
                if not 0 <= metric <= 4294967295:
                    raise Refused("the native VPN route metric is unsupported")
                text += ' metric ' + str(metric)
            routes.append(text)
        for index in range(counts[2]):
            dns.append(str(ipaddress.ip_address(setting.get_dns(index))))
        gateway = str(ipaddress.ip_address(setting.get_gateway())) if setting.get_gateway() else ''
        result[family].update(addresses=addresses, routes=routes, dns=dns, gateway=gateway,
            allow_default_route=not setting.get_never_default(), automatic_routes=not setting.get_ignore_auto_routes())
    if result['type'] == 'wireguard':
        from vpn_keys import run
        secret = connection.get_setting_by_name('wireguard').get_private_key()
        if secret:
            result['public_key'] = run('pubkey', secret, check)
    else:
        setting = connection.get_setting_vpn()
        authentication = setting.get_data_item('connection-type')
        if not isinstance(authentication, str) or not 1 <= len(authentication) <= 32 or not authentication.isprintable():
            raise Refused('the native VPN authentication method cannot be reviewed')
        result['authentication'] = authentication
        proxy = setting.get_data_item('proxy-server')
        if proxy:
            proxy_type, number = setting.get_data_item('proxy-type'), setting.get_data_item('proxy-port')
            try:
                if proxy_type not in ('http', 'socks'):
                    raise ValueError()
                result['proxy'] = proxy_type + ' ' + (endpoint({'host': proxy, 'port': int(number)}) if number else host(proxy))
            except (Refused, TypeError, ValueError):
                raise Refused('the VPN proxy cannot be reviewed') from None
    return result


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
        base = os.environ.get("XDG_STATE_HOME") or ""
        if not os.path.isabs(base):   # empty or relative is unset: never a folder under where this ran
            base = str(Path.home() / ".local/state")
        self.folder = folder or Path(base) / "spark-shell/vpn-imports"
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

    def pending(self):
        """Only private references and public review, never connection settings."""
        self.expire()
        return [{"prepared": "vpn-prepared:" + self.locator + ":" + token,
                 "name": entry["review"]["name"], "type": entry["review"]["type"]}
                for token, entry in self.entries.items() if not entry["attempted"]]

    def show(self, reference):
        _, entry = self.selected(reference)
        self.native.check()
        if manifest(entry["folder"], self.native.check) != entry["assets"]:
            raise Refused("the prepared VPN files changed; prepare the import again")
        return copy.deepcopy(entry["review"])

    def prepare(self, values):
        if (not isinstance(values, dict) or set(values) != {"protocol", "source", "name"}
            or values["protocol"] not in ("wireguard", "openvpn")
            or not isinstance(values["source"], str) or not values["source"].startswith("/")
            or not 1 <= len(values["source"]) <= 1024 or any(not c.isprintable() for c in values["source"])):
            raise Refused("choose a local WireGuard or OpenVPN file and a profile name")
        def load(folder):
            source = Path(values["source"])
            return stage(values["protocol"], source, identity(source.lstat()), folder, self.native.check)
        return self.begin(values["protocol"], values["name"], load)

    def prepare_form(self, protocol, values):
        from vpn_forms import profile
        self.native.check()
        data = profile(protocol, values, self.native.check)
        self.native.check()
        def load(folder):
            source = folder.parent/'.form-input'
            fd = os.open(source, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
                return stage(protocol, source, identity(source.lstat()), folder, self.native.check, form=True)
            finally:
                source.unlink(missing_ok=True)
        return self.begin(protocol, values["name"], load, form=values)

    def begin(self, protocol, name, load, form=None):
        self.native.check()
        self.collect()
        self.expire()
        if len(self.entries) >= 8:
            raise Refused("finish or cancel a prepared VPN import before preparing another")
        owner = folder = lease = None
        try:
            owner, folder, lease = vpn_assets.allocate(self.folder)
            staged = load(folder)
            connection = prepare(protocol, staged, name, folder, self.native.check)
            if protocol == 'openvpn' and form is not None:
                from vpn_forms import configure_openvpn
                configure_openvpn(connection, form)
            assets = manifest(folder, self.native.check)
            public_review = connection_review(connection, self.native.check)
            if protocol == 'openvpn':
                public_review['files'] = sum(name.startswith('asset-') for name in assets)
            token = uuid.uuid4().hex
            reference = "vpn-prepared:" + self.locator + ":" + token
            self.entries[token] = {"owner": owner, "lease": lease, "folder": folder, "connection": connection, "assets": assets,
                "expires": time.monotonic() + 600, "attempted": False, "review": public_review}
            return {"status": "succeeded", "receipt": tr("VPN import prepared for review; no native profile has been created"),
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
            from gi.repository import NM
            # create() verified the saved profile equals this one, secrets aside.
            vpn_assets.prune(entry["folder"], entry["connection"].to_dbus(NM.ConnectionSerializationFlags.NO_SECRETS).unpack())
            self.discard(token)
        except Exception:
            exc = Refused("VPN creation finished but its final private state is unconfirmed; inspect its recovery", "unconfirmed")
            exc.recovery = result["recovery"]
            raise exc from None
        return result

    def cancel(self, reference):
        token, _ = self.selected(reference)
        self.discard(token)
        return {"status": "succeeded", "receipt": tr("the prepared VPN import was cancelled")}
