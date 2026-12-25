#!/usr/bin/env python3
"""Network drives: the address parser, the connect and disconnect rules against a stand-in for GIO,
and the storage rows, tools and undo through the real provider."""
import importlib.util
import io
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("netdrive", REPO / "lib/netdrive.py")
netdrive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(netdrive)
sys.path.insert(0, str(REPO / "test"))
import provider_acceptance
from display_test import Provider

CODES = {"FAILED": 0, "NOT_FOUND": 1, "PERMISSION_DENIED": 14, "ALREADY_MOUNTED": 17, "TIMED_OUT": 24, "BUSY": 26,
         "HOST_NOT_FOUND": 28, "FAILED_HANDLED": 30, "HOST_UNREACHABLE": 37, "NETWORK_UNREACHABLE": 38, "CONNECTION_REFUSED": 39}
SECRET = "pw-fixture-1"


def digest(text):
    """-> a password as the fake world keeps it, hashed, so no file holds the password itself."""
    return hashlib.pbkdf2_hmac("sha256", text.encode(), b"netdrive-test", 1000).hex()


def world():
    """One server with a guest share and a share for fixture alone, and nothing mounted."""
    return {"servers": {"nas": {"photos": {"user": "fixture", "password": digest(SECRET)}, "public": {}}},
            "mounts": [], "keyring": [], "busy": [], "missing": [], "ghost": [], "down": ["offline"], "calls": []}


class FakeGio:
    """GIO's few calls over a JSON world, as real gvfs answers them: no such server or share is a plain failure in gvfs's
    words, a share's root is casefolded, its folder named as gvfs-fuse names it, a server asks once."""

    def __init__(self, path):
        self.path = Path(path)
        self.world = json.loads(self.path.read_text())
        self.missing = self.world["missing"]

    def save(self):
        self.path.write_text(json.dumps(self.world))

    def code(self, name):
        return CODES[name]

    def mounts(self):
        return [(m["uri"], m["name"], m["path"], m["uri"]) for m in self.world["mounts"]]

    def mount(self, uri, user, password):
        self.world["calls"].append(["mount", uri, user, bool(password)])
        self.save()
        rest = uri.split("://", 1)[1].rstrip("/")
        host, _, share = rest.partition("/")
        share = netdrive.unquote(share)
        if host not in self.world["servers"]:
            return CODES["FAILED_HANDLED"], 1, False, ""   # real gvfs asks for a password first, and the handler gives up
        shares = {k.casefold(): v for k, v in self.world["servers"][host].items()}
        if share and share.casefold() not in shares:
            return CODES["FAILED"], 0, False, "Failed to mount Windows share: No such file or directory"
        need = shares.get(share.casefold(), {}) if share else {}
        asked = 0
        if need:
            want = user or "fixture"
            if not any(k == [host, want, need["password"]] for k in self.world["keyring"]) or want != need["user"]:
                asked = 1
                if not password:   # no password to give: the handler aborts at the first ask
                    return CODES["FAILED_HANDLED"], 1, False, ""
                if digest(password) != need["password"] or want != need["user"]:
                    return CODES["FAILED_HANDLED"], 2, False, ""
                self.world["keyring"].append([host, want, digest(password)])   # PERMANENTLY: gvfs keeps it
        root = "smb://%s/%s/" % (host, netdrive.quote(share.casefold(), safe="")) if share else uri
        if share and share.casefold() not in self.world["ghost"] and not any(m["uri"] == root for m in self.world["mounts"]):
            folder = self.path.parent / "gvfs" / ("smb-share:server=%s,share=%s" % (host, share.casefold()))
            folder.mkdir(parents=True, exist_ok=True)
            self.world["mounts"].append({"uri": root, "name": share.casefold() + " on " + host, "path": str(folder)})
        self.save()
        return None, asked, False, ""

    def unmount(self, mount):
        self.world["calls"].append(["unmount", mount])
        if mount in self.world["busy"]:
            self.save()
            return CODES["BUSY"], False
        self.world["mounts"] = [m for m in self.world["mounts"] if m["uri"] != mount]
        self.save()
        return None, False

    def children(self, uri):
        host = uri.split("://", 1)[1].strip("/")
        return list(self.world["servers"][host]) + ["IPC$"], False

    def enclosing(self, uri):
        return ""

    def reachable(self, host, ports):
        return "found" if host in self.world["servers"] else "unanswered" if host in self.world["down"] else "unknown"


class Parse(unittest.TestCase):
    def test_canonical_addresses(self):
        cases = {"smb://NAS.local/Photos": ("smb://nas.local/Photos", "Photos on nas.local", "", "smb://nas.local/Photos"),
                 "\\\\nas\\My Photos": ("smb://nas/My%20Photos", "My Photos on nas", "", "smb://nas/My%20Photos"),
                 "nas/photos": ("smb://nas/photos", "photos on nas", "", "smb://nas/photos"),
                 "smb://ada@nas/photos": ("smb://nas/photos", "photos on nas", "ada", "smb://ada@nas/photos"),
                 "smb://my_nas/x": ("smb://my_nas/x", "x on my_nas", "", "smb://my_nas/x"),
                 "nfs://192.0.2.2/srv/export": ("nfs://192.0.2.2/srv/export", "export on 192.0.2.2", "", "nfs://192.0.2.2/srv/export"),
                 "smb://[fe80::1]:445/x": ("smb://[fe80::1]:445/x", "x on [fe80::1]", "", "smb://[fe80::1]:445/x"),
                 "smb://nas": ("smb://nas", "nas", "", "smb://nas")}
        for given, (address, name, user, target) in cases.items():
            item = netdrive.parse(given)
            self.assertEqual((item["address"], item["name"], item["user"], item["target"]), (address, name, user, target), given)
        item = netdrive.parse("smb://nas/photos", "jo smith")
        self.assertEqual((item["user"], item["target"]), ("jo smith", "smb://jo%20smith@nas/photos"))
        self.assertEqual(netdrive.parse(item["target"])["user"], "jo smith", "the target gives its user back")

    def test_refusals(self):
        for given, words in {"smb://ada:secret@nas/x": "password never goes in the address",
                             "ftp://nas/x": "smb:// and nfs://", "smb://nas/photos/2024": "the share itself: smb://nas/photos",
                             "nfs://nas": "names the exported folder", "smb://nas;id/x": "names no server",
                             "smb://nas/..": "no share can have", "smb://nas/a\x01b": "give a share", "": "give a share",
                             "smb://nas/a\x85b": "give a share", "smb://nas/a%C2%85b": "no share can have",
                             "smb://nas/x login=on": "no share can have", "smb://a=b@nas/x": "user name cannot be used",
                             "nfs://ada@nas/srv": "NFS export takes no user",
                             "smb://nas/x?y=1": "not one a share has", "smb://-nas/x": "names no server"}.items():
            with self.assertRaises(netdrive.Refused, msg=given) as caught:
                netdrive.parse(given)
            self.assertIn(words, str(caught.exception), given)
        with self.assertRaises(netdrive.Refused) as caught:
            netdrive.parse("smb://ada@nas/x", "bob")
        self.assertIn("names the user ada", str(caught.exception))

    def test_smb_names_casefold_as_gvfs_folds_them(self):
        key = lambda a: netdrive.parse(a)["key"]
        self.assertEqual(key("smb://nas/Photos"), key("smb://NAS/photos"))
        self.assertEqual(key("smb://nas/Stra%C3%9Fe"), key("smb://nas/STRASSE"))
        self.assertEqual(key("smb://ada@nas/x"), key("smb://nas/x"), "the user is no part of a share's identity")
        self.assertNotEqual(key("nfs://nas/Export"), key("nfs://nas/export"))


class Rules(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="netdrive-test."))
        self.state = self.dir / "world.json"
        self.state.write_text(json.dumps(world()))

    def gio(self):
        return FakeGio(self.state)

    def run_main(self, *args, stdin=""):
        out = io.StringIO()
        with patch.object(sys, "argv", ["netdrive.py", *args]), patch.object(sys, "stdin", io.StringIO(stdin)), patch.object(sys, "stdout", out), \
                patch.object(netdrive, "SETTLE_SECONDS", 0.2):
            rc = netdrive.main(backend=self.gio)
        return rc, json.loads(out.getvalue())

    def test_guest_share_connects_without_asking(self):
        rc, got = self.run_main("connect", "smb://nas/public")
        self.assertEqual((rc, got["status"], got["receipt"]), (0, "done", "connected public on nas"))
        self.assertTrue(Path(got["path"]).is_dir())

    def test_a_password_goes_to_the_keyring_once_and_never_out(self):
        rc, got = self.run_main("connect", "smb://nas/photos", "--user=fixture")
        self.assertEqual((rc, got["status"]), (1, "needs-password"), got)
        rc, got = self.run_main("connect", "smb://nas/photos", "--user=fixture", stdin="wrong\n")
        self.assertEqual((rc, got["status"], got["receipt"]), (1, "refused", "nas refused that user or password"))
        rc, got = self.run_main("connect", "smb://nas/photos", "--user=fixture", stdin=SECRET + "\n")
        self.assertEqual((rc, got["status"]), (0, "done"))
        self.assertNotIn(SECRET, json.dumps(got))
        self.run_main("disconnect", "smb://nas/photos")
        rc, got = self.run_main("connect", "smb://nas/photos", "--user=fixture")   # from the keyring now
        self.assertEqual((rc, got["status"]), (0, "done"), got)
        rc, got = self.run_main("connect", "smb://nas/public", "--user=-x")   # a user name that looks like an option
        self.assertEqual((rc, got["status"]), (0, "done"), got)

    def test_gvfs_words_for_no_server_no_share_and_missing_gvfs(self):
        rc, got = self.run_main("connect", "smb://elsewhere/x", "--user=fixture")   # gvfs asks for a password before it finds no server
        self.assertEqual((got["status"], got["receipt"]), ("unreachable", "elsewhere is not found: check the name or use the server's IP address"))
        rc, got = self.run_main("connect", "smb://offline/x")   # a name with an address that does not answer
        self.assertEqual((got["status"], got["receipt"]), ("unreachable", "offline cannot be reached"))
        self.assertEqual(self.run_main("connect", "smb://nas/nothing")[1]["receipt"],
                         "nothing on nas could not be connected: Failed to mount Windows share: No such file or directory")
        w = world(); w["missing"] = ["nfs"]; self.state.write_text(json.dumps(w))
        self.assertEqual(self.run_main("connect", "nfs://nas/srv")[1]["receipt"], "NFS shares need gvfs (spark-shell on desktop installs it)")

    def test_a_share_named_in_another_case_is_found_as_gvfs_holds_it(self):
        rc, got = self.run_main("connect", "smb://NAS/Public")
        self.assertEqual((rc, got["status"], got["address"]), (0, "done", "smb://nas/Public"), got)
        rc, got = self.run_main("disconnect", "smb://nas/PUBLIC")
        self.assertEqual((rc, got["receipt"]), (0, "disconnected PUBLIC on nas"))

    def test_a_mount_that_never_shows_is_unconfirmed(self):
        w = world(); w["ghost"] = ["public"]; self.state.write_text(json.dumps(w))
        rc, got = self.run_main("connect", "smb://nas/public")
        self.assertEqual((rc, got["status"]), (1, "unconfirmed"), got)

    def test_a_server_alone_names_its_shares(self):
        rc, got = self.run_main("connect", "smb://nas")
        self.assertEqual((rc, got["status"], got["shares"]), (0, "server", ["smb://nas/photos", "smb://nas/public"]))
        self.assertIn("nas shares photos, public", got["receipt"])

    def test_disconnect_by_the_mount_says_busy_and_what_is_not_connected(self):
        self.run_main("connect", "smb://nas/public")
        w = json.loads(self.state.read_text()); w["busy"] = ["smb://nas/public/"]; self.state.write_text(json.dumps(w))
        rc, got = self.run_main("disconnect", "smb://NAS/Public")
        self.assertEqual((rc, got["status"], got["receipt"]), (1, "refused", "files on Public on nas are open: close them first"))
        w = json.loads(self.state.read_text()); w["busy"] = []
        w["mounts"][0]["uri"] = "smb://ada@nas/public/"   # mounted with a user, by another program
        self.state.write_text(json.dumps(w))
        self.assertEqual(self.run_main("disconnect", "smb://nas/public")[1]["receipt"], "disconnected public on nas")
        self.assertIn(["unmount", "smb://ada@nas/public/"], json.loads(self.state.read_text())["calls"])
        self.assertEqual(self.run_main("disconnect", "smb://nas/public")[1]["receipt"], "public on nas is not connected")

    def test_the_saved_file_is_kept_whole(self):
        path = self.dir / "netdrives"
        self.assertEqual(self.run_main("save", str(path), "smb://nas/photos", "--user=jo smith", "--login=login")[0], 0)
        self.assertEqual(self.run_main("save", str(path), "smb://NAS/Public")[0], 0)
        self.assertEqual(self.run_main("save", str(path), "smb://nas/PUBLIC", "--login=login")[0], 0)   # the same share: one line
        self.assertEqual(path.read_text(), "smb://nas/photos\tjo smith\tlogin\tphotos on nas\nsmb://nas/PUBLIC\t\tlogin\tPUBLIC on nas\n")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        path.write_text(path.read_text() + "not a line\nsmb://nas/x\tbad\tmaybe\tx\n")
        self.assertEqual(self.run_main("drop", str(path), "smb://nas/public")[0], 0)
        self.assertEqual(path.read_text(), "smb://nas/photos\tjo smith\tlogin\tphotos on nas\n")
        self.assertEqual([p.name for p in self.dir.iterdir() if p.name.startswith(".netdrives")], [], "no file left from a write")
        if os.geteuid():   # root reads a closed file all the same
            path.chmod(0)
            rc, got = self.run_main("save", str(path), "smb://nas/x")
            path.chmod(0o600)
            self.assertEqual((rc, path.read_text()), (1, "smb://nas/photos\tjo smith\tlogin\tphotos on nas\n"), "a file that cannot be read is never written over")
        path.write_bytes(b"smb://nas/\xff\t\t-\tx\n")
        out = io.StringIO()
        with patch.object(sys, "argv", ["netdrive.py", "rows", str(path)]), patch.object(sys, "stdout", out):
            self.assertEqual(netdrive.main(backend=self.gio), 0)
        self.assertEqual(out.getvalue(), "", "a file that is not UTF-8: no row, and no answer read as one")
        self.assertEqual(self.run_main("save", str(path), "smb://nas/x")[0], 1)
        self.assertEqual(path.read_bytes(), b"smb://nas/\xff\t\t-\tx\n")


SHIM = '''import os, sys
args = sys.argv[1:]
while args and args[0].startswith("-") and not args[0].endswith(".py"):
    args = args[1:]
if args and args[0].endswith("/lib/netdrive.py"):
    sys.path.insert(0, os.environ["NETDRIVE_REPO"] + "/test")
    from netdrive_test import netdrive, FakeGio
    netdrive.SETTLE_SECONDS = 0.2
    sys.argv = args
    raise SystemExit(netdrive.main(backend=lambda: FakeGio(os.environ["NETDRIVE_WORLD"])))
os.execv(os.environ["NETDRIVE_PYTHON"], [os.environ["NETDRIVE_PYTHON"], *sys.argv[1:]])
'''
SWAYMSG = '''#!/bin/sh
case "$*" in
    *get_version*) echo '{"human_readable": "stand-in"}' ;;
    *subscribe*) echo '{"success": true}'; echo '{"change":"new"}' ;;
    *) [ "$1" != -- ] || shift; [ "$1" != exec ] || shift; printf '%s\\n' "$1" >> "$SWAY_LOG" ;;
esac
'''


class StorageProvider(unittest.TestCase):
    setUp_home = provider_acceptance.Providers.setUp

    def setUp(self):
        self.setUp_home()
        self.bins = self.home / "bin"
        self.bins.mkdir()
        self.world = self.home / "world.json"
        self.world.write_text(json.dumps(world()))
        mounts = self.home / "root/usr/share/gvfs/mounts"
        mounts.mkdir(parents=True)
        (mounts / "smb.mount").write_text("[Mount]\nType=smb-share\n")
        self.notes = self.home / "notified"
        self.env.update(PATH=str(self.bins) + os.pathsep + self.env["PATH"], NETDRIVE_WORLD=str(self.world),
                        NETDRIVE_REPO=str(REPO), NETDRIVE_PYTHON=sys.executable,
                        SPARK_SHELL_NO_UDISKS="1", SPARK_SHELL_NETDRIVE_WAIT="0")
        for name, source in {"uname": "#!/bin/sh\necho Linux\n", "python3": "#!" + sys.executable + "\n" + SHIM,
                             "notify-send": "#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s'\n" % self.notes}.items():
            (self.bins / name).write_text(source)
            (self.bins / name).chmod(0o755)
        self.saved = self.home / "config/spark-shell/netdrives"

    def rows(self, provider):
        return [r for r in provider.rows("spark-shell://storage/rows")["rows"] if r.get("group") == "network drives"]

    def shell(self, *args, stdin=""):
        return subprocess.run([str(REPO / "spark-shell"), *args], env=self.env, input=stdin, capture_output=True, text=True, timeout=60)

    def secret_nowhere(self):
        for path in self.home.rglob("*"):
            if path.is_file() and "gvfs" not in path.parts:   # the fake world too: it keeps the password hashed
                self.assertNotIn(SECRET, path.read_text(errors="replace"), path)

    def mounted(self):
        return [m["uri"] for m in json.loads(self.world.read_text())["mounts"]]

    def test_connect_to_server_asks_and_a_saved_share_folds_its_steps(self):
        with Provider(self, section="storage") as p:
            rows = self.rows(p)
            self.assertEqual([r["text"] for r in rows], ["connect to server"])
            self.assertEqual(rows[0]["tool"], {"name": "storage_connect", "arguments": {}, "ask": ["address", "user", "password"]})
            schema = [t for t in p.ask("tools/list")["result"]["tools"] if t["name"] == "storage_connect"][0]["inputSchema"]["properties"]
            self.assertEqual((schema["user"]["minLength"], schema["password"]["minLength"]), (0, 0), "a guest share or a known one: both left empty")
            got = p.call("storage_connect", address="smb://NAS/photos", user="fixture", password=SECRET)
            self.assertFalse(got["isError"], got)
            self.assertEqual(got["structuredContent"]["receipt"], "connected photos on nas")
            self.assertEqual(got["structuredContent"]["undo"], {"name": "storage_restore", "arguments": {"address": "smb://nas/photos", "saved": "no", "connected": "no"}})
            self.assertEqual(self.saved.read_text(), "smb://nas/photos\tfixture\t-\tphotos on nas\n")
            share = self.rows(p)[0]
            self.assertEqual((share["text"], share["sign"], share["tool"], share["columns"]),
                             ("photos", "dot", {"name": "storage_open", "arguments": {"name": "smb://nas/photos"}}, []))
            # group four: connected is the dot alone; its page holds its address, user, connect at login and forget
            self.assertEqual([(m["name"], m["said"]) for m in share["more"]], [("storage_view", "view"), ("storage_disconnect", "disconnect")])
            page = json.loads(p.ask("resources/read", {"uri": share["more"][0]["children"]})["result"]["contents"][0]["text"])
            self.assertEqual((page["title"], [(r["text"], r["columns"]) for r in page["rows"]]),
                             ("photos", [("address", ["smb://nas/photos"]), ("user", ["fixture"]), ("connect at login", []), ("forget", [])]),
                             "its page's title is its row's name; the server is in the address (the coordinator, 2026-12-25)")
            got = p.call("storage_connect", address="", user="", password="")   # the form left empty but for nothing
            self.assertTrue(got.get("isError") or "error" in got, got)
            got = p.call("storage_connect", address="smb://nas/public", user="", password="")   # a guest share from the form
            self.assertFalse(got["isError"], got)
        self.secret_nowhere()

    def test_a_user_in_the_address_is_kept(self):
        with Provider(self, section="storage") as p:
            got = p.call("storage_connect", address="smb://fixture@nas/photos", password=SECRET)
            self.assertFalse(got["isError"], got)
            self.assertEqual(self.saved.read_text(), "smb://nas/photos\tfixture\t-\tphotos on nas\n")
            got = p.call("storage_connect", address="smb://ada@nas/photos", user="fixture")
            self.assertIn("names the user ada", json.dumps(got))

    def test_each_undo_puts_the_share_back_whole(self):
        with Provider(self, section="storage") as p:
            p.call("storage_connect", address="smb://nas/photos", user="fixture", password=SECRET)
            got = p.call("storage_login", address="smb://nas/photos", state="on")
            self.assertEqual((got["isError"], got["structuredContent"]["receipt"]), (False, "photos on nas connects at login"))
            self.assertEqual(got["structuredContent"]["undo"]["arguments"], {"address": "smb://fixture@nas/photos", "saved": "yes", "connected": "yes"})
            uri = self.rows(p)[0]["more"][0]["children"]
            login = next(r for r in json.loads(p.ask("resources/read", {"uri": uri})["result"]["contents"][0]["text"])["rows"] if r["text"] == "connect at login")
            self.assertTrue(login["switch"]["on"], login)
            got = p.call("storage_disconnect", address="smb://nas/photos")
            self.assertEqual(got["structuredContent"]["undo"], {"name": "storage_restore", "arguments": {"address": "smb://fixture@nas/photos", "saved": "login", "connected": "yes"}})
            share = self.rows(p)[0]
            self.assertEqual((share["sign"], share["tool"], share["columns"]), ("blank", {"name": "storage_connect", "arguments": {"address": "smb://nas/photos"}}, ["not connected"]))
            got = p.call("storage_connect", address="smb://nas/photos")   # the keyring's password: none given; its login kept
            self.assertFalse(got["isError"], got)
            self.assertEqual(self.saved.read_text(), "smb://nas/photos\tfixture\tlogin\tphotos on nas\n")
            p.call("storage_disconnect", address="smb://nas/photos")
            got = p.call("storage_forget", address="smb://nas/photos")   # saved, not connected
            self.assertEqual(got["structuredContent"]["receipt"], "forgot photos on nas")
            undo = got["structuredContent"]["undo"]
            self.assertEqual(undo["arguments"], {"address": "smb://fixture@nas/photos", "saved": "login", "connected": "no", "record": "forget"})
            self.assertEqual((self.saved.read_text(), self.mounted()), ("", []))
            got = p.call(undo["name"], **undo["arguments"])
            self.assertEqual((got["isError"], got["structuredContent"]["receipt"]), (False, "photos on nas is as it was"))
            self.assertEqual((self.saved.read_text(), self.mounted()), ("smb://nas/photos\tfixture\tlogin\tphotos on nas\n", []), "saved again, and not connected")
            p.call("storage_connect", address="smb://nas/public", user="jo smith")   # a guest share: any user
            got = p.call("storage_forget", address="smb://nas/public")
            undo = got["structuredContent"]["undo"]
            self.assertEqual(undo["arguments"]["address"], "smb://jo%20smith@nas/public")
            p.call(undo["name"], **undo["arguments"])
            self.assertIn("smb://nas/public\tjo smith\t-\tpublic on nas\n", self.saved.read_text())
            self.assertEqual(self.mounted(), ["smb://nas/public/"])

    def test_a_forgets_undo_reads_its_record_alone(self):
        """Red's condition (#a5-home-consistency, PR 4): the record is in the state folder, 0600, with no password; its
        undo goes to the address and the user there, whatever the call says; with no record kept, nothing is forgotten."""
        record = self.home / "state/spark-shell/netdrives.forgotten"
        with Provider(self, section="storage") as p:
            p.call("storage_connect", address="smb://nas/photos", user="fixture", password=SECRET)
            undo = p.call("storage_forget", address="smb://nas/photos")["structuredContent"]["undo"]
            self.assertEqual(record.stat().st_mode & 0o777, 0o600)
            self.assertEqual(record.read_text().rstrip("\n").split("\x1f")[1:], ["smb://nas/photos", "fixture", "-", "yes"])
            got = p.call("storage_restore", address="smb://mallory@nas/photos", saved="login", connected="yes", record="forget")
            self.assertFalse(got["isError"], got)
            self.assertEqual(self.saved.read_text(), "smb://nas/photos\tfixture\t-\tphotos on nas\n", "the record's user and login, not the call's")
            got = p.call(undo["name"], **undo["arguments"])
            self.assertTrue(got["isError"], "a record is used once")
            before = self.saved.read_text()
            record.unlink(); record.mkdir()   # it cannot be written
            got = p.call("storage_forget", address="smb://nas/photos")
            self.assertTrue(got["isError"], got)
            self.assertIn("its undo could not be kept", json.dumps(got))
            self.assertEqual((self.saved.read_text(), self.mounted()), (before, ["smb://nas/photos/"]), "still saved, still connected")
        self.secret_nowhere()

    def test_undo_of_a_share_another_program_mounted_leaves_it_unsaved(self):
        w = world(); w["mounts"] = [{"uri": "smb://ada@nas/public/", "name": "public on nas", "path": str(self.home)}]
        self.world.write_text(json.dumps(w))
        with Provider(self, section="storage") as p:
            got = p.call("storage_disconnect", address="smb://nas/public")
            undo = got["structuredContent"]["undo"]
            self.assertEqual(undo["arguments"], {"address": "smb://ada@nas/public", "saved": "no", "connected": "yes"}, "mounted again with its own user")
            p.call(undo["name"], **undo["arguments"])
            self.assertEqual((self.mounted(), self.saved.exists() and self.saved.read_text()), (["smb://nas/public/"], ""))
            self.assertEqual(json.loads(self.world.read_text())["calls"][-1], ["mount", "smb://nas/public", "ada", False])

    def test_an_unconfirmed_mount_is_said_so(self):
        w = world(); w["ghost"] = ["public"]; self.world.write_text(json.dumps(w))
        with Provider(self, section="storage") as p:
            got = p.call("storage_connect", address="smb://nas/public")
            self.assertEqual((got["isError"], got["structuredContent"]["status"]), (True, "unconfirmed"), got)

    def test_refusals_name_the_reason_and_change_nothing(self):
        with Provider(self, section="storage") as p:
            for args, words in (({"address": "smb://ada:pw@nas/x"}, "password never goes in the address"),
                                ({"address": "smb://nas/photos", "user": "fixture"}, "photos on nas needs a user and password"),
                                ({"address": "smb://nas/photos", "user": "fixture", "password": "wrong"}, "nas refused that user or password"),
                                ({"address": "smb://nas/photos", "user": "bob login=on"}, "no ="),
                                ({"address": "smb://nas/x login=on"}, "which has no ="),
                                ({"address": "smb://nas"}, "nas shares photos, public")):
                got = p.call("storage_connect", **args)
                self.assertTrue(got.get("isError") or "error" in got, got)
                self.assertIn(words, json.dumps(got), args)
            for tool, args in (("storage_disconnect", {"address": "smb://nas/photos"}), ("storage_login", {"address": "smb://nas/photos", "state": "on"}),
                               ("storage_forget", {"address": "nfs://nas/srv"}), ("storage_restore", {"address": "smb://nas/photos", "saved": "maybe", "connected": "no"})):
                got = p.call(tool, **args)
                self.assertTrue(got.get("isError") or "error" in got, (tool, got))
        self.assertFalse(self.saved.exists())

    def test_open_hands_sway_the_folder_whole(self):
        log = self.home / "sway.log"
        (self.bins / "swaymsg").write_text(SWAYMSG)
        (self.bins / "swaymsg").chmod(0o755)
        self.env.update(SWAYSOCK=str(self.home / "sway.sock"), SWAY_LOG=str(log))
        with Provider(self, section="storage") as p:
            p.call("storage_connect", address="smb://nas/public")
            p.call("storage_disconnect", address="smb://nas/public")
            got = p.call("storage_open", name="smb://nas/public")   # saved: connected first, then opened
        folder = self.home / "gvfs/smb-share:server=nas,share=public"
        self.assertIs(got.get("isError"), False, got)
        if shutil.which("timeout", path=self.env["PATH"]):
            self.assertIs(got.get("structuredContent", {}).get("opened"), True, got)
        else:   # the new window is seen through sway's events, which need timeout; macOS has none, so it says where the folder is
            self.assertIn("public on nas is at " + str(folder), got["content"][0]["text"], got)
        words = subprocess.run(["sh", "-c", 'eval "set -- $1"; printf "%s\\n" "$@"', "sh", log.read_text().splitlines()[-1]],
                               capture_output=True, text=True).stdout.splitlines()
        self.assertTrue(words[-1] == str(folder) or words[-1] == "--working-directory=" + str(folder), words)

    def test_login_tries_again_while_the_network_comes_up(self):
        self.saved.parent.mkdir(parents=True, exist_ok=True)
        self.saved.write_text("smb://elsewhere/x\t\tlogin\tx on elsewhere\nsmb://nas/public\t\tlogin\tpublic on nas\nsmb://nas/photos\t\t-\tphotos on nas\n")
        self.env["WAYLAND_DISPLAY"] = "stand-in"
        got = self.shell("desktop", "storage", "--login")
        self.assertEqual(got.returncode, 0, got.stderr)
        calls = [c[1] for c in json.loads(self.world.read_text())["calls"]]
        self.assertEqual((calls.count("smb://elsewhere/x"), calls.count("smb://nas/public"), calls.count("smb://nas/photos")), (6, 1, 0))
        for _ in range(50):
            if self.notes.exists():
                break
            time.sleep(0.1)
        self.assertEqual(self.notes.read_text().count("x on elsewhere did not connect"), 1, self.notes.read_text())
        self.world.write_text(json.dumps(world()))
        self.saved.write_text("smb://nas/public\t\t-\tpublic on nas\n")
        self.shell("desktop", "storage", "--login")
        self.assertEqual(json.loads(self.world.read_text())["calls"], [], "no share saved for login: gvfs is not asked at all")

    def test_terminal_lists_connects_and_goes_without_gvfs(self):
        got = self.shell("desktop", "storage", "connect", "smb://nas/public")
        self.assertEqual((got.returncode, got.stdout), (0, "connected public on nas\n"), got.stderr)
        got = self.shell("desktop", "storage", "login", "smb://nas/public", "on")
        self.assertEqual(got.stdout, "public on nas connects at login\n")
        listed = self.shell("desktop", "storage").stdout
        self.assertIn("public on nas  connected at %s, connects at login  smb://nas/public\n" % (self.home / "gvfs/smb-share:server=nas,share=public"), listed)
        got = self.shell("desktop", "storage", "connect", "smb://fixture@nas/photos")
        self.assertEqual((got.returncode, got.stdout), (1, "photos on nas needs a user and password\n"))
        got = self.shell("desktop", "storage", "open", "smb://nas/photos")
        self.assertEqual((got.returncode, got.stdout), (1, "photos on nas is neither saved nor connected: connect to it first\n"))
        (self.home / "root/usr/share/gvfs/mounts/smb.mount").unlink()
        got = self.shell("desktop", "storage", "connect", "smb://nas/public")
        self.assertEqual((got.returncode, got.stdout), (1, "network drives need gvfs (spark-shell on desktop installs it)\n"))
        with Provider(self, section="storage") as p:
            self.assertEqual(self.rows(p), [], "no gvfs, no network drive rows")


if __name__ == "__main__":
    unittest.main()
