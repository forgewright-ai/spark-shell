#!/usr/bin/env python3
"""The vault: the person's saved passwords in the standard Secret Service
(gnome-keyring's login keyring, opened by the login password at sign-in).

  vault.py state                 locked | unlocked | none (no Secret Service)
  vault.py list                  ID<tab>NAME<tab>USER<tab>SITE for each saved password; others<tab>N
  vault.py add                   stdin: one line of JSON {name, user, site}, then the password; a blank one is generated
  vault.py rename ID             stdin: the new name, one line
  vault.py change ID             stdin: the new password; a blank one is generated
  vault.py remove ID
  vault.py secret ID             the password on stdout, for the clipboard's pipe alone
  vault.py lock
  vault.py unlock                stdin: the login password

A password is only ever read from stdin and written to stdout: never an
argument, never a log line, never an error's words. Names, users and sites
are the person's and stay on this machine; spark-shell never hands them to a
model. Exit 0 done, 1 refused (its reason on stderr, one line), 2 no Secret
Service here, 3 the keyring is locked.
"""
import json
import os
import secrets
import string
import sys

BUS = "org.freedesktop.secrets"
SERVICE = "/org/freedesktop/secrets"
DEFAULT = "/org/freedesktop/secrets/aliases/default"
SCHEMA = "org.forgewright.spark-shell.Password"
SVC_I = "org.freedesktop.Secret.Service"
COL_I = "org.freedesktop.Secret.Collection"
ITEM_I = "org.freedesktop.Secret.Item"
PROP_I = "org.freedesktop.DBus.Properties"
GUILT_I = "org.gnome.keyring.InternalUnsupportedGuiltRiddenInterface"
NAME_MOST = 80
FIELD_MOST = 200
SECRET_MOST = 1024
GENERATED = 20
SYMBOLS = "!#$%&*+-=?@^_"


class Refused(Exception):
    pass


def one_line(s, most):
    s = "".join(c if c.isprintable() else " " for c in str(s))
    return " ".join(s.split())[:most]


def generate(n=GENERATED):
    """A password of n characters from the CSPRNG: letters, digits and a few symbols, at least one of each kind."""
    alphabet = string.ascii_letters + string.digits + SYMBOLS
    while True:
        p = "".join(secrets.choice(alphabet) for _ in range(n))
        if (any(c.islower() for c in p) and any(c.isupper() for c in p)
                and any(c.isdigit() for c in p) and any(c in SYMBOLS for c in p)):
            return p


def read_secret(stream):
    """The rest of stdin as a password: one line, its newline off; nothing (blank) when empty."""
    b = stream.read(SECRET_MOST + 2)
    if len(b) > SECRET_MOST + 1:
        raise Refused("a password is at most %d bytes" % SECRET_MOST)
    if b.endswith(b"\n"):
        b = b[:-1]
    if b"\n" in b or b"\0" in b:
        raise Refused("a password is one line")
    return b


class Vault:
    def __init__(self):
        # the session's own bus alone: never a bus started for this (dbus-launch), never another session's
        rt = os.environ.get("XDG_RUNTIME_DIR", "")
        if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and not (rt and os.path.exists(os.path.join(rt, "bus"))):
            raise LookupError("no session bus here")
        import dbus
        self.dbus = dbus
        try:
            self.bus = dbus.SessionBus()
            self.svc = dbus.Interface(self.bus.get_object(BUS, SERVICE), SVC_I)
            self.session = self.svc.OpenSession("plain", dbus.String("", variant_level=1))[1]
        except dbus.exceptions.DBusException:
            raise LookupError("no Secret Service on this session (gnome-keyring)")

    def obj(self, path):
        return self.bus.get_object(BUS, path)

    def prop(self, path, iface, name):
        return self.dbus.Interface(self.obj(path), PROP_I).Get(iface, name)

    def collection(self):
        path = self.svc.ReadAlias("default")
        if str(path) == "/":
            raise Refused("this keyring has no default collection: unlock it once (sign in again)")
        return str(path)

    def locked(self):
        return bool(self.prop(self.collection(), COL_I, "Locked"))

    def mine(self, item):
        attrs = self.prop(item, ITEM_I, "Attributes")
        return str(attrs.get("xdg:schema", "")) == SCHEMA, attrs

    def items(self):
        col = self.collection()
        return [str(p) for p in self.prop(col, COL_I, "Items")]

    def item(self, ident):
        if not ident.isdigit() or len(ident) > 12:
            raise Refused("an entry's id is a number")
        path = self.collection() + "/" + ident
        if path not in self.items():
            raise Refused("no such entry (it may have been removed)")
        ours, _ = self.mine(path)
        if not ours:
            raise Refused("that entry is an app's, not one of your saved passwords")
        return path

    def need_open(self):
        if self.locked():
            raise PermissionError("the keyring is locked")

    def secret(self, value):
        return self.dbus.Struct((self.session, self.dbus.ByteArray(b""), self.dbus.ByteArray(value), "text/plain"), signature="oayays")

    def attrs(self, user, site):
        a = {"xdg:schema": SCHEMA}
        if user:
            a["user"] = user
        if site:
            a["site"] = site
        return self.dbus.Dictionary(a, signature="ss")

    # the steps
    def state(self):
        return "locked" if self.locked() else "unlocked"

    def list(self):
        out, others = [], 0
        if self.locked():
            return out, None
        for p in self.items():
            ours, attrs = self.mine(p)
            if not ours:
                others += 1
                continue
            label = one_line(self.prop(p, ITEM_I, "Label"), NAME_MOST)
            out.append((p.rsplit("/", 1)[1], label, one_line(attrs.get("user", ""), FIELD_MOST), one_line(attrs.get("site", ""), FIELD_MOST)))
        out.sort(key=lambda r: r[1].lower())
        return out, others

    def add(self, meta, value):
        self.need_open()
        name = one_line(meta.get("name", ""), NAME_MOST)
        if not name:
            raise Refused("a saved password needs a name")
        props = self.dbus.Dictionary({
            ITEM_I + ".Label": self.dbus.String(name, variant_level=1),
            ITEM_I + ".Attributes": self.dbus.Dictionary(self.attrs(one_line(meta.get("user", ""), FIELD_MOST), one_line(meta.get("site", ""), FIELD_MOST)), signature="ss", variant_level=1),
        }, signature="sv")
        col = self.dbus.Interface(self.obj(self.collection()), COL_I)
        item, prompt = col.CreateItem(props, self.secret(value), False)
        if str(item) == "/":
            raise Refused("the keyring asked for a prompt: unlock it first")
        return str(item).rsplit("/", 1)[1], name

    def rename(self, ident, name):
        self.need_open()
        name = one_line(name, NAME_MOST)
        if not name:
            raise Refused("a saved password needs a name")
        p = self.item(ident)
        self.dbus.Interface(self.obj(p), PROP_I).Set(ITEM_I, "Label", self.dbus.String(name))
        return name

    def change(self, ident, value):
        self.need_open()
        p = self.item(ident)
        self.dbus.Interface(self.obj(p), ITEM_I).SetSecret(self.secret(value))

    def remove(self, ident):
        self.need_open()
        p = self.item(ident)
        prompt = self.dbus.Interface(self.obj(p), ITEM_I).Delete()
        if str(prompt) != "/":
            raise Refused("the keyring asked for a prompt to remove it")

    def read(self, ident):
        self.need_open()
        p = self.item(ident)
        s = self.dbus.Interface(self.obj(p), ITEM_I).GetSecret(self.session)
        return bytes(s[2])

    def lock(self):
        self.svc.Lock([self.dbus.ObjectPath(self.collection())])

    def unlock(self, password):
        col = self.collection()
        if not self.locked():
            return
        guilt = self.dbus.Interface(self.obj(SERVICE), GUILT_I)
        try:
            guilt.UnlockWithMasterPassword(self.dbus.ObjectPath(col), self.secret(password))
        except self.dbus.exceptions.DBusException:
            raise Refused("wrong password")
        if self.locked():
            raise Refused("wrong password")


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    verb, args = argv[1], argv[2:]
    if verb == "generate":
        sys.stdout.write(generate() + "\n")
        return 0
    try:
        v = Vault()
    except (ImportError, LookupError) as e:
        if verb == "state":
            print("none")
            return 0
        sys.stderr.write("%s\n" % (e if isinstance(e, LookupError) else "python3-dbus is not installed"))
        return 2
    stdin = sys.stdin.buffer
    try:
        if verb == "state" and not args:
            print(v.state())
        elif verb == "list" and not args:
            rows, others = v.list()
            if others is None:
                return 3
            for r in rows:
                print("\t".join(r))
            print("others\t%d" % others)
        elif verb == "add" and not args:
            meta = json.loads(stdin.readline().decode("utf-8", "replace") or "{}")
            if not isinstance(meta, dict):
                raise Refused("the entry's line is an object")
            value = read_secret(stdin) or generate().encode()
            ident, name = v.add(meta, value)
            print("%s\t%s" % (ident, name))
        elif verb == "rename" and len(args) == 1:
            # the name on stdin, as every name and secret is: never in a process list
            print(v.rename(args[0], stdin.readline(NAME_MOST * 4 + 2).decode("utf-8", "replace").rstrip("\n")))
        elif verb == "change" and len(args) == 1:
            v.change(args[0], read_secret(stdin) or generate().encode())
        elif verb == "remove" and len(args) == 1:
            v.remove(args[0])
        elif verb == "secret" and len(args) == 1:
            sys.stdout.buffer.write(v.read(args[0]))
            sys.stdout.buffer.flush()
        elif verb == "lock" and not args:
            v.lock()
        elif verb == "unlock" and not args:
            v.unlock(read_secret(stdin))
        else:
            sys.stderr.write("vault.py: %s is not a step here\n" % one_line(verb, 40))
            return 1
    except PermissionError:
        sys.stderr.write("the keyring is locked\n")
        return 3
    except Refused as e:
        sys.stderr.write("%s\n" % e)
        return 1
    except v.dbus.exceptions.DBusException as e:
        # never the bus's own words: they may quote what was sent
        name = e.get_dbus_name() or "an error"
        sys.stderr.write("the keyring refused (%s)\n" % one_line(name.rsplit(".", 1)[-1], 60))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
