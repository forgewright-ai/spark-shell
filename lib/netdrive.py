#!/usr/bin/env python3
"""Network drives: SMB shares and NFS exports mounted by GIO (gvfs), as GNOME Files mounts them.

An address names one share; its key is the identity a row and a saved connection
keep (gvfs casefolds an SMB server and share, and so does the key). A password
comes on stdin, goes to gvfs alone and gvfs keeps it in the Secret Service
keyring; it is never an argument, a file or a line out. The saved shares file
holds ADDRESS<tab>USER<tab>login|-<tab>NAME a line, written here alone.
"""
import argparse
import fcntl
import ipaddress
import json
import os
import re
import socket
import sys
import tempfile
import time
from urllib.parse import quote, unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # a loader that runs this file by path (python3 -I) has no lib on its path
from spark_lang import tr  # noqa: E402

SCHEMES = ("smb", "nfs")
CONNECT_SECONDS = 30
UNMOUNT_SECONDS = 20
SETTLE_SECONDS = 3
REACH_SECONDS = 3
HOST = re.compile(r"(?=.{1,253}$)[A-Za-z0-9_]([A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?(\.[A-Za-z0-9_]([A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?)*\.?")


class Refused(Exception):
    def __init__(self, message, status="failed", **more):
        super().__init__(message)
        self.status = status
        self.more = more


def unseen(text):
    """C0, DEL and C1: nothing a terminal or a row should get raw."""
    return any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in text)


def segment(text):
    """One path part, decoded: printable, no slash, no dot names, no = (a step's own sign)."""
    part = unquote(text)
    if part in ("", ".", "..") or "/" in part or "\\" in part or "=" in part or unseen(part):
        raise Refused("that address has a part no share can have")
    return part


def parse(text, user=""):
    """-> dict(address, key, target, scheme, host, port, share, user, name); share is empty for a server alone.
    address and key leave the user out; target carries it."""
    text = (text or "").strip()
    if not text or len(text) > 512 or unseen(text):
        raise Refused("give a share's address: smb://server/share or nfs://server/path")
    if text.startswith("\\\\"):   # \\server\share, as Windows writes it
        text = "smb://" + text[2:].replace("\\", "/")
    if "://" not in text:   # server/share: SMB, as macOS takes it
        text = "smb://" + text
    try:
        u = urlsplit(text)
        port = u.port
    except ValueError as exc:
        raise Refused("that address is not one a share has") from exc
    scheme = u.scheme.lower()
    if scheme not in SCHEMES:
        raise Refused("network drives take smb:// and nfs:// addresses")
    if u.query or u.fragment or u.password is not None:
        raise Refused(tr("a password never goes in the address") if u.password is not None else tr("that address is not one a share has"))
    host = (u.hostname or "").lower()
    try:
        ip = ipaddress.ip_address(host)
        shown = "[" + host + "]" if ip.version == 6 else host
    except ValueError:
        if not HOST.fullmatch(host):
            raise Refused("that address names no server") from None
        host = host.rstrip(".")
        shown = host
    named = unquote(u.username) if u.username else ""
    if user and named and user != named:
        raise Refused("the address names the user %s" % named)
    user = user or named
    if user and (len(user) > 128 or "=" in user or unseen(user)):
        raise Refused("that user name cannot be used")
    if user and scheme == "nfs":
        raise Refused("an NFS export takes no user")
    parts = [segment(p) for p in u.path.split("/") if p != ""]
    if scheme == "smb" and len(parts) > 1:
        raise Refused("connect to the share itself: smb://%s/%s" % (shown, quote(parts[0], safe="")))
    if scheme == "nfs" and not parts:
        raise Refused("an NFS address names the exported folder: nfs://%s/path" % shown)
    netloc = shown + (":%d" % port if port else "")
    path = "".join("/" + quote(p, safe="") for p in parts)
    share = parts[-1] if parts else ""
    address = scheme + "://" + netloc + path
    key = (scheme + "://" + netloc + "/" + "/".join(p.casefold() for p in parts)) if scheme == "smb" else address
    target = (scheme + "://" + quote(user, safe="") + "@" + netloc + path) if user else address
    return dict(address=address, key=key, target=target, scheme=scheme, host=shown, port=port or 0,
                share=share, user=user, name=(share + " on " + shown) if share else shown)


class Gio:
    """The few GIO calls, in one place a test can stand in for."""

    def __init__(self):
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio as gio, GLib
        except (ImportError, ValueError) as exc:
            raise Refused("network drives need python3's gobject module (spark-shell on desktop)") from exc
        self.gio, self.glib = gio, GLib
        self.io = GLib.quark_to_string(gio.io_error_quark())
        schemes = gio.Vfs.get_default().get_supported_uri_schemes() or []
        self.missing = [s for s in SCHEMES if s not in schemes]

    def mounts(self):
        """-> [(root uri, name, folder path or "", the mount)] of every mount gvfs holds, as it holds them now."""
        ctx = self.glib.MainContext.default()
        while ctx.pending():   # the monitor learns of a mount or an unmount by signals
            ctx.iteration(False)
        out = []
        for m in self.gio.VolumeMonitor.get().get_mounts():
            root = m.get_root()
            out.append((root.get_uri(), m.get_name(), root.get_path() or "", m))
        return out

    def _wait(self, start, seconds):
        loop, cancel, out = self.glib.MainLoop(), self.gio.Cancellable(), {}

        def late():
            out["late"] = True
            cancel.cancel()
            return False
        timer = self.glib.timeout_add_seconds(seconds, late)

        def done(source, result):
            try:
                out["value"] = finish(source, result)
            except self.glib.Error as exc:
                out["error"] = exc
            loop.quit()
        finish = start(cancel, done)
        loop.run()
        if "late" not in out:
            self.glib.source_remove(timer)
        return out

    def _code(self, out):
        """-> GIO's error code, -1 for an error of another domain, None for none."""
        if "error" not in out:
            return None
        return out["error"].code if out["error"].domain == self.io else -1

    def mount(self, uri, user, password):
        """-> (error code or None, asked: how often gvfs asked, late, gvfs's words)."""
        op, asked = self.gio.MountOperation(), []

        def ask(op, message, default_user, default_domain, flags):
            asked.append(int(flags))
            if len(asked) > 1:   # what we gave was refused: never a second guess
                op.reply(self.gio.MountOperationResult.ABORTED)
                return
            if user:
                op.set_username(user)
            if password:
                op.set_password(password)
                op.set_password_save(self.gio.PasswordSave.PERMANENTLY)   # the keyring, as GNOME Files keeps it
            elif not user and flags & self.gio.AskPasswordFlags.ANONYMOUS_SUPPORTED:
                op.set_anonymous(True)
            elif flags & self.gio.AskPasswordFlags.NEED_PASSWORD:
                op.reply(self.gio.MountOperationResult.ABORTED)
                return
            op.reply(self.gio.MountOperationResult.HANDLED)

        def question(op, message, choices):   # nothing is answered for a person
            op.reply(self.gio.MountOperationResult.ABORTED)
        op.connect("ask-password", ask)
        op.connect("ask-question", question)
        f = self.gio.File.new_for_uri(uri)
        out = self._wait(lambda c, d: (f.mount_enclosing_volume(self.gio.MountMountFlags.NONE, op, c, d),
                                       lambda s, r: s.mount_enclosing_volume_finish(r))[1], CONNECT_SECONDS)
        code = self._code(out)
        if code == self.gio.IOErrorEnum.ALREADY_MOUNTED:
            code = None
        return code, len(asked), "late" in out, out["error"].message if "error" in out else ""

    def unmount(self, mount):
        """-> (error code or None, late) for one mount mounts() gave."""
        out = self._wait(lambda c, d: (mount.unmount_with_operation(self.gio.MountUnmountFlags.NONE, None, c, d),
                                       lambda s, r: s.unmount_with_operation_finish(r))[1], UNMOUNT_SECONDS)
        return self._code(out), "late" in out

    def children(self, uri):
        """-> ([name] of a mounted server's shares, or None when it did not list them, late)."""
        f, names = self.gio.File.new_for_uri(uri), []
        got = self._wait(lambda c, d: (f.enumerate_children_async("standard::name", 0, self.glib.PRIORITY_DEFAULT, c, d),
                                       lambda s, r: s.enumerate_children_finish(r))[1], CONNECT_SECONDS)
        if "value" not in got:
            return None, "late" in got
        listing = got["value"]
        while True:   # each batch waits its own time: a server that lists and then stalls ends here too
            got = self._wait(lambda c, d: (listing.next_files_async(64, self.glib.PRIORITY_DEFAULT, c, d),
                                           lambda s, r: s.next_files_finish(r))[1], CONNECT_SECONDS)
            if "value" not in got:
                return None, "late" in got
            if not got["value"]:
                listing.close(None)
                return names, False
            names += [i.get_name() for i in got["value"]]

    def enclosing(self, uri):
        """-> the root of the mount that holds uri, or "": gvfs mounts an NFS folder by its whole export."""
        try:
            return self.gio.File.new_for_uri(uri).find_enclosing_mount(None).get_root().get_uri()
        except self.glib.Error:
            return ""

    def reachable(self, host, ports):
        """-> "found" when the server takes a connection on one of its ports, "unanswered" when its name gives an
        address that answers on none, "unknown" when the name gives none: gvfs asks for a password before it finds a server"""
        try:
            places = socket.getaddrinfo(host, ports[0], type=socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            return "unknown"
        for port in ports:
            for family, kind, proto, _, place in places:
                try:
                    with socket.socket(family, kind, proto) as s:
                        s.settimeout(REACH_SECONDS)
                        s.connect((place[0], port) + tuple(place[2:]))
                        return "found"
                except OSError:
                    continue
        return "unanswered"

    def code(self, name):
        return int(getattr(self.gio.IOErrorEnum, name))


def connected(gio):
    """-> [dict(address, key, name, path, mount)] for each SMB share and NFS export mounted now."""
    out = []
    for uri, _, path, mount in gio.mounts():
        try:
            item = parse(uri.rstrip("/"))
        except Refused:
            continue
        if item["share"]:
            out.append(dict(address=item["address"], key=item["key"], name=item["name"], user=item["user"], path=path, mount=mount))
    return out


def settle(gio, key, present):
    """-> the mounts of key once they show (present) or are gone, or as they are after SETTLE_SECONDS."""
    end = time.monotonic() + SETTLE_SECONDS
    while True:
        mine = [m for m in connected(gio) if m["key"] == key]
        if bool(mine) == present or time.monotonic() > end:
            return mine
        time.sleep(0.1)


def needs(gio, item):
    if item["scheme"] in gio.missing:
        raise Refused("%s shares need gvfs (spark-shell on desktop installs it)" % item["scheme"].upper())


def why(gio, code, late, asked, words, item, password):
    """-> the refusal a failed mount says, in a person's words."""
    if late:
        return Refused("%s did not answer in %d seconds" % (item["host"], CONNECT_SECONDS), "unreachable")
    unreachable = ("HOST_NOT_FOUND", "HOST_UNREACHABLE", "NETWORK_UNREACHABLE", "CONNECTION_REFUSED", "TIMED_OUT")
    if any(code == gio.code(n) for n in unreachable):
        return Refused("%s cannot be reached" % item["host"], "unreachable")
    ports = [item["port"]] if item["port"] else ([445, 139] if item["scheme"] == "smb" else [2049])
    seen = gio.reachable(item["host"].strip("[]"), ports)
    if seen == "unanswered":
        return Refused("%s cannot be reached" % item["host"], "unreachable")
    if seen == "unknown":   # a typo, no network yet, or a name only Windows' own NetBIOS gives
        return Refused("%s is not found: check the name or use the server's IP address" % item["host"], "unreachable")
    if code == gio.code("NOT_FOUND"):
        return Refused("%s has no share %s" % (item["host"], item["share"]), "refused")
    if asked and not password:
        return Refused("%s needs a user and password" % item["name"], "needs-password")
    if asked or code == gio.code("PERMISSION_DENIED"):
        return Refused("%s refused that user or password" % item["host"], "refused")
    words = "".join(c for c in words if not unseen(c))[:200]   # gvfs says why (no such share, no such server), in the person's language
    return Refused("%s could not be connected%s" % (item["name"], ": " + words if words else ""))


def connect(gio, address, user, password):
    item = parse(address, user)
    needs(gio, item)
    user = item["user"]
    if not item["share"]:   # a server alone: say its shares (gvfs keeps its list of them out of sight, as GNOME Files leaves it)
        code, asked, late, words = gio.mount(item["address"] + "/", user, password)
        if code is not None:
            raise why(gio, code, late, asked, words, item, password)
        listed, late = gio.children(item["address"] + "/")
        if listed is None:
            raise Refused("%s did not list its shares%s" % (item["host"], " in %d seconds" % CONNECT_SECONDS if late else ""), "unreachable" if late else "failed")
        shares = sorted({n for n in listed if n and not n.endswith("$") and not unseen(n) and "=" not in n}, key=str.lower)
        if not shares:
            raise Refused("%s shares nothing this user can see" % item["host"], "refused")
        return dict(status="server", address=item["address"], shares=[parse(item["address"] + "/" + quote(s, safe=""))["address"] for s in shares],
                    receipt="%s shares %s: connect to one, such as %s/%s" % (item["host"], ", ".join(shares), item["address"], quote(shares[0], safe="")))
    before = {m["key"] for m in connected(gio)}
    code, asked, late, words = gio.mount(item["address"], user, password)
    if code is not None:
        raise why(gio, code, late, asked, words, item, password)
    mine = [m for m in connected(gio) if m["key"] == item["key"]]
    if not mine and item["scheme"] == "nfs":   # a folder inside an export: gvfs mounts the whole export, so it is the one to connect
        root = gio.enclosing(item["address"])
        try:
            outer = parse(root.rstrip("/")) if root else None
        except Refused:
            outer = None
        if outer and outer["key"] != item["key"]:
            for m in connected(gio):
                if m["key"] == outer["key"] and m["key"] not in before:
                    gio.unmount(m["mount"])
            raise Refused("%s is a folder inside the export %s: connect to that" % (item["address"], outer["address"]), "refused")
    mine = mine or settle(gio, item["key"], True)
    if not mine:
        raise Refused("%s did not show up as connected" % item["name"], "unconfirmed")
    return dict(status="done", address=item["address"], key=item["key"], name=item["name"], user=user, path=mine[0]["path"],
                receipt="connected %s" % item["name"])


def disconnect(gio, address):
    item = parse(address)
    mine = [m for m in connected(gio) if m["key"] == item["key"]]
    if not mine:
        return dict(status="done", address=item["address"], receipt="%s is not connected" % item["name"])
    for m in mine:   # by the mount itself: one mounted with a user in its address is the same share
        code, late = gio.unmount(m["mount"])
        if late:
            raise Refused("%s did not let go in %d seconds" % (item["name"], UNMOUNT_SECONDS), "unconfirmed")
        if code == gio.code("BUSY"):
            raise Refused("files on %s are open: close them first" % item["name"], "refused")
        if code is not None:
            raise Refused("%s could not be disconnected" % item["name"])
    if settle(gio, item["key"], False):
        raise Refused("%s still shows as connected" % item["name"], "unconfirmed")
    return dict(status="done", address=item["address"], receipt="disconnected %s" % item["name"])


def saved(path):
    """-> the saved shares, each dict(address, key, user, login, name); a line that is not one is left out."""
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except FileNotFoundError:
        return out
    for line in lines:
        f = line.split("\t")
        if len(f) != 4 or f[2] not in ("login", "-"):
            continue
        try:
            item = parse(f[0], f[1])
        except Refused:
            continue
        if item["share"] and item["address"] == f[0] and not any(s["key"] == item["key"] for s in out):
            out.append(dict(address=item["address"], key=item["key"], user=item["user"], login=f[2], name=item["name"]))
    return out


def keep(path, item, login=None):
    """The saved shares with item's line set (login given) or gone (None): under a lock, written whole, then moved in."""
    folder = os.path.dirname(path) or "."
    lock = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)   # open for writing: an NFS home locks by byte ranges
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lines = [s for s in saved(path) if s["key"] != item["key"]]
        if login is not None:
            lines.append(dict(item, login=login))
        fd, new = tempfile.mkstemp(prefix=".netdrives.", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.writelines("%s\t%s\t%s\t%s\n" % (s["address"], s["user"], s["login"], s["name"]) for s in lines)
            os.replace(new, path)
        except BaseException:
            os.unlink(new)
            raise
    finally:
        os.close(lock)


def rows(path, backend):
    """-> ADDRESS NAME PATH USER LOGIN KEY a share, by US: the saved ones, then any other mounted; PATH "" when not
    connected and "-" when connected with no folder; LOGIN "" when not saved."""
    try:
        mounted = connected(backend())
    except Exception:   # no gobject, no session bus: the saved ones, none connected
        mounted = []
    try:
        kept = saved(path)
    except (OSError, ValueError):   # unreadable, or not UTF-8: none to show, and keep() writes nothing over it
        kept = []
    out, seen = [], set()
    for s in kept:
        m = next((m for m in mounted if m["key"] == s["key"]), None)
        out.append([s["address"], s["name"], "" if m is None else (m["path"] or "-"), s["user"], s["login"], s["key"]])
        seen.add(s["key"])
    for m in mounted:
        if m["key"] not in seen:   # another program's mount: its user too, for an undo to mount it as it was
            out.append([m["address"], m["name"], m["path"] or "-", m["user"], "", m["key"]])
            seen.add(m["key"])
    return ["\x1f".join("".join(c for c in v if not unseen(c)) for v in r) for r in out]


def main(backend=Gio):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("parse", "rows", "save", "drop", "connect", "disconnect"))
    parser.add_argument("where", nargs="?", help="the address; for rows, save and drop the saved shares file")
    parser.add_argument("address", nargs="?")
    parser.add_argument("--user", default="")
    parser.add_argument("--login", choices=("login", "-"), default="-")
    args = parser.parse_args()
    try:
        if args.action == "parse":   # the address on stdin: a password typed into it is refused, never an argument
            value = parse(sys.stdin.readline().rstrip("\n"), args.user)
        elif args.action == "rows":
            for row in rows(args.where, backend):
                print(row)
            return 0
        elif args.action in ("save", "drop"):
            item = parse(args.address, args.user)
            if not item["share"]:
                raise Refused("only a share is saved")
            keep(args.where, item, args.login if args.action == "save" else None)
            value = dict(status="done", address=item["address"])
        elif args.action == "connect":
            password = sys.stdin.readline().rstrip("\n") if not sys.stdin.isatty() else ""
            value = connect(backend(), args.where, args.user, password)
        else:
            value = disconnect(backend(), args.where)
        print(json.dumps(value))
        return 0
    except Refused as exc:
        print(json.dumps({"status": exc.status, "receipt": str(exc), **exc.more}))
        return 1
    except Exception as exc:   # GIO said something no rule above knows: the step is not confirmed, and the person is told so
        print(json.dumps({"status": "unconfirmed", "receipt": "the network drive service gave no clear answer (%s)" % type(exc).__name__}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
