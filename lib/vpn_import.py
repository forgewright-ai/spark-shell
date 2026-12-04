"""Private VPN import input validation before invoking installed native parsers.

NetworkManager importers accept some options they do not preserve, including
script hooks. Reject those whole inputs before parsing or saving any profile.
Source bytes and referenced credential filenames stay inside the human host.
"""
import os
from pathlib import Path
import pwd
import re
import stat
import sys
import time
import uuid

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from vpn import Refused

MAX_SOURCE = 1024 * 1024
MAX_ASSETS = 32
WIREGUARD = {
    "Interface": {"PrivateKey", "Address", "DNS", "ListenPort", "MTU", "FwMark"},
    "Peer": {"PublicKey", "PresharedKey", "AllowedIPs", "Endpoint", "PersistentKeepalive"},
}
# Native OpenVPN importer fields, plus inert client-process preferences which
# the installed manager supplies itself. Unrecognized directives are refused,
# never treated as harmless comments or silently omitted security policy.
OPENVPN = set("""client tls-client key-direction dev dev-type proto mssfix mtu-disc
ns-cert-type tun-mtu connect-timeout server-poll-timeout fragment allow-compression
comp-lzo compress float reneg-sec max-routes http-proxy-retry socks-proxy-retry
http-proxy socks-proxy remote remote-random remote-random-hostname allow-pull-fqdn
tun-ipv6 push-peer-info port rport ping ping-exit ping-restart tls-version-min
tls-version-max cipher data-ciphers data-ciphers-fallback tls-cipher keepalive
keysize tls-remote verify-x509-name remote-cert-tls ifconfig auth-user-pass auth
route nobind auth-nocache persist-key persist-tun resolv-retry verb mute""".split())
ASSETS = set("ca cert extra-certs key pkcs12 secret tls-auth tls-crypt tls-crypt-v2 crl-verify".split())


def openvpn_words(line):
    """A conservative common grammar for OpenVPN and its native importer.

    Shell quoting is different: OpenVPN ends a quoted token at its closing
    quote, and backslash escapes every next character outside single quotes.
    Refuse mixed quoting instead of giving either parser another directive.
    """
    words, index = [], 0
    while index < len(line):
        if line[index] in " \t\r":
            index += 1
            continue
        if line[index] in "#;":
            break
        quote = line[index] if line[index] in "\"'" else None
        if quote:
            index += 1
        word, closed = [], False
        while index < len(line):
            char = line[index]
            if quote and char == quote:
                index += 1
                closed = True
                break
            if not quote and char in " \t\r":
                break
            if not quote and char in "\"'":
                raise Refused("the OpenVPN profile contains mixed quoting")
            if char == "\\" and quote != "'":
                index += 1
                if index == len(line):
                    raise Refused("the OpenVPN profile contains invalid escaping")
                char = line[index]
            word.append(char)
            index += 1
        if quote and (not closed or index < len(line) and line[index] not in " \t\r#;"):
            raise Refused("the OpenVPN profile contains invalid or mixed quoting")
        words.append("".join(word))
    return words


def openvpn_quote(word):
    return '"' + word.replace("\\", "\\\\").replace('"', '\\"') + '"'


def identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SOURCE:
        raise Refused("choose a regular VPN profile of at most one MiB")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def read_source(path, selected):
    """Read the exact file selected by the human, refusing swaps and rewrites."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            before = identity(os.fstat(stream.fileno()))
            if before != selected:
                raise Refused("the selected VPN file changed; select it again")
            data = stream.read(MAX_SOURCE + 1)
            if (len(data) > MAX_SOURCE or identity(os.fstat(stream.fileno())) != before or
                identity(os.stat(path, follow_symlinks=False)) != before):
                raise Refused("the selected VPN file changed while being read")
        return data
    except OSError:
        raise Refused("the selected VPN file is unavailable; select it again") from None


def preflight(protocol, data):
    """Validate the complete input; native libraries validate protocol values.

    Return only referenced asset paths, for private host file authorization.
    Neither the source nor its parser errors belong in model-visible results.
    """
    if protocol not in ("wireguard", "openvpn") or not isinstance(data, bytes) or not 0 < len(data) <= MAX_SOURCE:
        raise Refused("choose a supported VPN profile of at most one MiB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        raise Refused("the VPN profile must contain UTF-8 text") from None
    if any(ord(char) < 32 and char not in "\n\r\t" or 127 <= ord(char) <= 159
           or char.isspace() and char not in " \n\r\t" for char in text):
        raise Refused("the VPN profile contains unsupported control characters")
    section, inline, assets = None, None, []
    for line in text.splitlines():
        if len(line) > 8192:
            raise Refused("a VPN profile line is too long")
        line = line.strip()
        if inline:
            if line == "</" + inline + ">":
                inline = None
            elif line.startswith("<"):
                raise Refused("the VPN profile has an invalid inline credential block")
            continue
        if not line or line.startswith(("#", ";")):
            continue
        if protocol == "wireguard":
            if line.startswith("["):
                match = re.fullmatch(r"\[(Interface|Peer)\]\s*(?:#.*)?", line)
                if not match:
                    raise Refused("the WireGuard profile contains an unsupported section")
                section = match[1]
                continue
            key, separator, _ = line.partition("=")
            if section not in WIREGUARD or not separator or key.strip() not in WIREGUARD[section]:
                raise Refused("the WireGuard profile contains an unsupported option; hooks cannot be imported")
            continue
        if line.startswith("<"):
            match = re.fullmatch(r"<([a-z0-9-]+)>", line)
            if not match or match[1] not in ASSETS:
                raise Refused("the OpenVPN profile contains an unsupported inline block")
            inline = match[1]
            continue
        words = openvpn_words(line)
        if not words:
            continue
        tag = words[0].removeprefix("--")
        if tag not in OPENVPN | ASSETS:
            raise Refused("the OpenVPN profile contains an unsupported option; hooks cannot be imported")
        if tag in ASSETS:
            if len(words) < 2 or words[1] in ("", "[inline]"):
                raise Refused("the OpenVPN profile has an invalid credential file reference")
            if tag == "crl-verify" and len(words) > 2:
                raise Refused("choose a CRL file for this imported profile")
            assets.append(words[1])
        if tag in ("http-proxy", "socks-proxy") and len(words) > 3 and words[3] not in ("auto", "auto-nct", "stdin"):
            # Native import reads this file into proxy credentials.
            raise Refused("VPN proxy credential files cannot be imported")
        if tag == "auth-user-pass" and len(words) > 1:
            # Native import ignores this file's contents. Its credentials must
            # instead be supplied by the human secure-input workflow.
            raise Refused("enter VPN authentication through native secure input")
        if len(assets) > MAX_ASSETS:
            raise Refused("a VPN profile can reference at most 32 credential files")
    if inline:
        raise Refused("the VPN profile has an unfinished inline credential block")
    return assets


def private_workspace(workspace):
    try:
        workspace = Path(workspace)
        info = workspace.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or
            stat.S_IMODE(info.st_mode) != 0o700):
            raise ValueError()
        return workspace.resolve(strict=True)
    except (OSError, ValueError):
        raise Refused("the private VPN import workspace is unavailable") from None


def stage(protocol, source, selected, workspace, check=lambda: None, form=False):
    """Copy a human-selected input and its exact assets into a fresh workspace.

    Nothing is registered or activated. The caller retains the private copies
    through review and persistence; later source edits cannot change the import.
    No file contents or original paths are returned as public metadata.
    An imported file may name only files in its own folder; a form's file
    paths are the ones the person typed.
    """
    workspace = private_workspace(workspace)
    source = Path(source)
    check()
    data = read_source(source, selected)
    assets = preflight(protocol, data)
    copied = {}
    try:
        if any(workspace.iterdir()):
            raise Refused("VPN import needs a new empty private workspace")
        folder = source.parent.resolve(strict=True)
        for asset in dict.fromkeys(assets):
            check()
            original = source.parent / asset
            if not form and (Path(asset).is_absolute() or ".." in Path(asset).parts or
                             not original.parent.resolve(strict=True).is_relative_to(folder)):
                raise Refused("an imported VPN profile can use only credential files in its own folder")
            snapshot = identity(original.lstat())
            copied[asset] = read_source(original, snapshot)
        # Complete validation and copying to memory precede all staging writes.
        names = {asset: "asset-" + str(index) for index, asset in enumerate(copied)}
        if protocol == "openvpn":
            lines, inline = [], None
            for line in data.decode("utf-8-sig").splitlines():
                stripped = line.strip()
                if inline:
                    if stripped == "</" + inline + ">":
                        inline = None
                elif stripped.startswith("<"):
                    inline = stripped[1:-1]
                elif stripped and not stripped.startswith(("#", ";")):
                    words = openvpn_words(line)
                    tag = words[0].removeprefix("--") if words else ""
                    if tag in ASSETS:
                        words[1] = str(workspace / names[words[1]])
                    line = " ".join(openvpn_quote(word) for word in words)
                lines.append(line)
            data = ("\n".join(lines) + "\n").encode()
        values = {names[asset]: content for asset, content in copied.items()}
        filename = "profile.conf" if protocol == "wireguard" else "profile.ovpn"
        values[filename] = data
        for name, content in values.items():
            check()
            fd = os.open(workspace / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
        check()
        return workspace / filename
    except OSError:
        raise Refused("a selected VPN file is unavailable; select it again") from None


def parse_native(protocol, path, name, workspace):
    """Prepare an inactive connection in a dedicated private import process.

    The caller stages authorized source/assets before starting that process.
    Inline credentials emitted by the native plugin can only use its private
    home. This function never registers or activates a native connection.
    The returned libnm object contains secrets and stays inside the host.
    """
    if (not isinstance(name, str) or not 1 <= len(name) <= 80 or
        any(not char.isprintable() for char in name) or not name.strip()):
        raise Refused("enter a VPN profile name of at most 80 characters")
    workspace, path = private_workspace(workspace), Path(path)
    try:
        if not path.resolve(strict=True).is_relative_to(workspace):
            raise Refused("the private VPN import workspace is unavailable")
        selected = identity(path.lstat())
        data = read_source(path, selected)
        paths = [path]
        for asset in preflight(protocol, data):
            asset = path.parent/asset
            if not asset.resolve(strict=True).is_relative_to(workspace):
                raise Refused("authorize VPN credential files before importing them")
            paths.append(asset)
        selected_files = [(asset, identity(asset.lstat())) for asset in paths]
    except OSError:
        raise Refused("a private VPN import file is unavailable") from None
    try:
        import gi
        gi.require_version("NM", "1.0")
        from gi.repository import GLib, NM
    except (ImportError, ValueError):
        raise Refused("the installed NetworkManager import library is unavailable") from None
    if any(not Path(directory).resolve().is_relative_to(workspace.resolve()) for directory in (
            GLib.get_home_dir(), GLib.get_user_data_dir(), GLib.get_user_config_dir(), GLib.get_user_cache_dir())):
        raise Refused("VPN import needs its own private process environment")
    try:
        if protocol == "wireguard":
            connection = NM.conn_wireguard_import(str(path))
        else:
            candidates = [plugin for plugin in NM.VpnPluginInfo.list_load()
                          if plugin.get_service() == "org.freedesktop.NetworkManager.openvpn"]
            if len(candidates) != 1:
                raise Refused("the installed native OpenVPN import plugin is unavailable")
            connection = candidates[0].load_editor_plugin().import_(str(path))
        identifier = str(uuid.uuid4())
        setting = connection.get_setting_connection()
        setting.props.id, setting.props.uuid, setting.props.autoconnect = name, identifier, False
        # Imports cannot preserve someone else's permissions or acquire system
        # scope. Native OS policy still authorizes the later add operation.
        while setting.get_num_permissions():
            setting.remove_permission(0)
        if not setting.add_permission("user", pwd.getpwuid(os.getuid()).pw_name, None):
            raise Refused("the native VPN account permission could not be set")
        if protocol == "wireguard":
            setting.props.interface_name = "spwg" + identifier.replace("-", "")[:10]
        connection.normalize()
        connection.verify()
        for asset, previous in selected_files:
            if identity(asset.lstat()) != previous:
                raise Refused("a private VPN import file changed during parsing")
        return connection
    except Refused:
        raise
    except Exception:
        # Native diagnostics can quote the original configuration or secrets.
        raise Refused("the native VPN parser refused this profile") from None


def dbus_value(value, dbus, level=0, depth=0):
    """Keep libnm's exact D-Bus types when using the existing observed bus."""
    if depth > 12:
        raise Refused("the native VPN settings are too deeply nested")
    signature = value.get_type_string()
    if signature == "v":
        return dbus_value(value.get_variant(), dbus, level + 1, depth + 1)
    if signature.startswith("a{"):
        return dbus.Dictionary({dbus_value(item.get_child_value(0), dbus, depth=depth+1):
                                dbus_value(item.get_child_value(1), dbus, depth=depth+1)
                                for item in (value.get_child_value(i) for i in range(value.n_children()))},
                               signature=signature[2:-1], variant_level=level)
    if signature.startswith("a"):
        return dbus.Array([dbus_value(value.get_child_value(i), dbus, depth=depth+1)
                           for i in range(value.n_children())], signature=signature[1:], variant_level=level)
    scalars = {"b": dbus.Boolean, "y": dbus.Byte, "n": dbus.Int16, "q": dbus.UInt16,
               "i": dbus.Int32, "u": dbus.UInt32, "x": dbus.Int64, "t": dbus.UInt64,
               "d": dbus.Double, "s": dbus.String, "o": dbus.ObjectPath, "g": dbus.Signature}
    if signature not in scalars:
        raise Refused("the native VPN setting type is unsupported")
    return scalars[signature](value.unpack(), variant_level=level)


def prepare(protocol, path, name, workspace, check=lambda: None, seconds=15):
    """Run the installed importer with private HOME and bounded, private pipes.

    The result is native typed settings containing credentials, never a public
    response. No bus or authorization descriptor is inherited by the parser.
    """
    import json
    import selectors
    import subprocess
    workspace = private_workspace(workspace)
    check()
    if not 0 < seconds <= 15:
        raise Refused("the native VPN importer timed out")
    request = json.dumps({"protocol": protocol, "path": str(path), "name": name,
                          "workspace": str(workspace), "parent": os.getpid(), "seconds": seconds}).encode()
    if len(request) > 4096:
        raise Refused("the private VPN import request is too large")
    environment = {"HOME": str(workspace), "PATH": os.defpath, "LANG": "C.UTF-8",
                   **{key: str(workspace / child) for key, child in (
                       ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"))}}
    process = subprocess.Popen([sys.executable, "-B", "-I", str(Path(__file__).resolve()), "prepare"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=environment, close_fds=True)
    data = bytearray()
    try:
        process.stdin.write(request)
        process.stdin.close()
        end = time.monotonic() + seconds
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                check()
                if time.monotonic() >= end:
                    raise Refused("the native VPN importer timed out")
                if not selector.select(min(.1, max(0, end - time.monotonic()))):
                    continue
                part = os.read(process.stdout.fileno(), 65536)
                if not part:
                    break
                data.extend(part)
                if len(data) > MAX_SOURCE * 8:
                    raise Refused("the native VPN import result is too large")
        check()
        process.wait(timeout=max(.01, end - time.monotonic()))
        if process.returncode or not data:
            raise Refused("the native VPN parser refused this profile")
        import gi
        gi.require_version("NM", "1.0")
        from gi.repository import GLib, NM
        variant = GLib.Variant.new_from_bytes(GLib.VariantType.new("a{sa{sv}}"), GLib.Bytes.new(bytes(data)), False)
        if not variant.is_normal_form():
            raise Refused("the native VPN parser returned invalid settings")
        connection = NM.SimpleConnection.new_from_dbus(variant)
        connection.verify()
        return connection
    except Refused:
        raise
    except Exception:
        raise Refused("the native VPN import could not be prepared") from None
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        if not process.stdin.closed:
            process.stdin.close()
        data.clear()


def worker():
    """Private subprocess entry; no diagnostics may quote an imported secret."""
    import json
    import resource
    import ctypes
    import signal
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    # Like the existing native network worker, this process belongs to its
    # exact parent. A killed provider cannot leave private parsing alive.
    parent = os.getppid()
    if parent <= 1 or ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        return 1
    signal.setitimer(signal.ITIMER_REAL, 15)
    if sys.argv[1:] != ["prepare"]:
        return 1
    data = sys.stdin.buffer.read(4097)
    if len(data) > 4096:
        return 1
    request = json.loads(data)
    if not isinstance(request, dict) or set(request) != {"protocol", "path", "name", "workspace", "parent", "seconds"}:
        return 1
    if request.pop("parent") != parent or not 0 < request["seconds"] <= 15:
        return 1
    signal.setitimer(signal.ITIMER_REAL, request.pop("seconds"))
    connection = parse_native(**request)
    from gi.repository import NM
    sys.stdout.buffer.write(connection.to_dbus(NM.ConnectionSerializationFlags.ALL).get_data_as_bytes().get_data())
    return 0


if __name__ == "__main__":
    try:
        sys.exit(worker())
    except Exception:
        sys.exit(1)
