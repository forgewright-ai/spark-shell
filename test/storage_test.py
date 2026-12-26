#!/usr/bin/env python3
"""Storage identity and verified lifecycle with disposable native device fixtures."""
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
spec = importlib.util.spec_from_file_location("storage", REPO / "lib/storage.py")
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)
spec = importlib.util.spec_from_file_location("authorization", REPO / "lib/authorization.py")
authorization = importlib.util.module_from_spec(spec)
spec.loader.exec_module(authorization)
sys.path.insert(0, str(REPO / "test"))
import provider_acceptance
from display_test import Provider


def disk(path, label, serial):
    return {"path": path, "type": "disk", "size": 100000, "serial": serial,
            "rm": True, "hotplug": True, "maj:min": "8:" + serial, "model": "USB",
            "children": [{"path": path + "1", "type": "part", "size": 90000,
                "label": label, "uuid": serial, "partuuid": "part-" + serial, "start": 2048,
                "fstype": "ext4", "maj:min": "8:" + serial + "1", "mountpoints": []}]}


def udisks_fixture(devices):
    result = {}
    for index, drive in enumerate(devices):
        path = "/org/freedesktop/UDisks2/drives/fixture" + str(index)
        result[path] = {"org.freedesktop.UDisks2.Drive": {"CanPowerOff": True, "SiblingId": drive.get("sibling", str(index))}}
        result["/org/freedesktop/UDisks2/block_devices/fixture" + str(index)] = {
            "org.freedesktop.UDisks2.Block": {"Device": os.fsencode(drive["path"]) + b"\0", "Drive": path}}
    return result


class Storage(unittest.TestCase):
    def setUp(self):
        self.devices = [disk("/dev/sdb", "Photos", "1"), disk("/dev/sdc", "photos", "2")]
        self.sequence = {"/dev/sdb": "boot:1", "/dev/sdc": "boot:2"}
        self.calls = []
        self.read_failure = False
        self.refuse = ""
        self.noop = ""
        for mock in (patch.object(storage, "native", self.native),
                     patch.object(storage, "incarnation", lambda p: self.sequence.get(p, "")),
                     patch.object(storage, "udisks_objects", lambda: udisks_fixture(self.devices))):
            mock.start()
            self.addCleanup(mock.stop)

    def native(self, *args):
        self.calls.append(args)
        if args[0] == "lsblk":
            if self.read_failure:
                raise storage.Refused("discovery failed", "unconfirmed")
            return json.dumps({"blockdevices": self.devices})
        self.assertEqual(args[0], "udisksctl")
        self.assertEqual(args[-1], "--no-user-interaction")
        action, path = args[1], args[3]
        if action == self.refuse:
            raise storage.Refused("native refusal")
        if action == self.noop:
            return "success"
        if action == "power-off":
            self.devices = [d for d in self.devices if d["path"] != path]
        else:
            target = next(n for d in self.devices for n in [d, *d.get("children", [])] if n["path"] == path)
            target["mountpoints"] = ["/media/fixture"] if action == "mount" else []
        return "native diagnostic is not a receipt"

    def target(self, path):
        return next(r["id"] for r in storage.snapshot() if r["path"] == path)

    def mutations(self):
        return [c for c in self.calls if c[0] == "udisksctl"]

    def test_identical_and_case_colliding_labels_do_not_select_other_volume(self):
        for label in ("Photos", "photos", "Photos\nforged receipt"):
            with self.subTest(label=label):
                self.devices[1]["children"][0]["label"] = label
                storage.act("mount", self.target("/dev/sdc1"))
                self.assertEqual(self.devices[0]["children"][0]["mountpoints"], [])
                self.assertEqual(self.devices[1]["children"][0]["mountpoints"], ["/media/fixture"])
                self.devices[1]["children"][0]["mountpoints"] = []
        for label in ("Photos", "photos", "/dev/sdc1"):
            with self.assertRaises(storage.Refused):
                storage.act("mount", label)

    def test_path_uuid_and_major_minor_reuse_on_replacement_refuses_stale_selection(self):
        target = self.target("/dev/sdb1")
        self.sequence["/dev/sdb"] = "boot:3"
        with self.assertRaisesRegex(storage.Refused, "changed or disappeared"):
            storage.act("mount", target)
        self.assertEqual(self.mutations(), [])

    def test_reformatted_partition_refuses_stale_selection(self):
        target = self.target("/dev/sdb1")
        self.devices[0]["children"][0]["uuid"] = "replacement"
        with self.assertRaises(storage.Refused):
            storage.act("mount", target)
        self.assertEqual(self.mutations(), [])

    def test_relocated_partition_reusing_native_identifiers_refuses_selection(self):
        target = self.target("/dev/sdb1")
        self.devices[0]["children"][0]["start"] = 4096
        with self.assertRaises(storage.Refused):
            storage.act("mount", target)
        self.assertEqual(self.mutations(), [])

    def test_reformatted_whole_disk_filesystem_has_a_new_volume_identity(self):
        self.devices[0].update(fstype="ext4", uuid="original", mountpoints=[], children=[])
        before = storage.snapshot()
        target = next(r["id"] for r in before if r["path"] == "/dev/sdb" and r["kind"] == "fs")
        drive = next(r["id"] for r in before if r["path"] == "/dev/sdb" and r["kind"] == "drive")
        self.devices[0]["uuid"] = "replacement"
        with self.assertRaises(storage.Refused):
            storage.act("mount", target)
        self.assertEqual(self.mutations(), [])
        self.assertEqual(self.target("/dev/sdb"), drive)

    def test_disappearing_device_never_falls_back_to_label(self):
        target = self.target("/dev/sdb1")
        self.devices.pop(0)
        with self.assertRaises(storage.Refused):
            storage.act("mount", target)
        self.assertEqual(self.mutations(), [])

    def test_replacement_between_discovery_and_write_is_refused(self):
        target = self.target("/dev/sdb1")
        native = self.native
        reads = 0
        def changing(*args):
            nonlocal reads
            if args[0] == "lsblk":
                reads += 1
                if reads == 2:
                    self.sequence["/dev/sdb"] = "boot:9"
            return native(*args)
        with patch.object(storage, "native", changing), self.assertRaises(storage.Refused):
            storage.act("mount", target)
        self.assertEqual(self.mutations(), [])

    def test_eject_refusal_after_unmount_is_partial(self):
        self.devices[0]["children"][0]["mountpoints"] = ["/media/fixture"]
        self.refuse = "power-off"
        with self.assertRaises(storage.Refused) as error:
            storage.act("eject", self.target("/dev/sdb"))
        self.assertEqual(error.exception.status, "partial")
        self.assertEqual(self.devices[0]["children"][0]["mountpoints"], [])

    def test_power_off_without_disappearance_is_unconfirmed(self):
        self.noop = "power-off"
        with self.assertRaises(storage.Refused) as error:
            storage.act("eject", self.target("/dev/sdb"))
        self.assertEqual(error.exception.status, "unconfirmed")

    def test_new_partition_during_ejection_stops_further_mutations(self):
        self.devices[0]["children"][0]["mountpoints"] = ["/media/fixture"]
        native = self.native
        def attach(*args):
            result = native(*args)
            if args[:2] == ("udisksctl", "unmount"):
                child = copy.deepcopy(self.devices[0]["children"][0])
                child.update(path="/dev/sdb2", uuid="new", partuuid="new", **{"maj:min": "8:12"})
                self.devices[0]["children"].append(child)
            return result
        with patch.object(storage, "native", attach), self.assertRaises(storage.Refused) as error:
            storage.act("eject", self.target("/dev/sdb"))
        self.assertEqual(error.exception.status, "partial")
        self.assertFalse(any(c[1] == "power-off" for c in self.mutations()))

    def test_shared_enclosure_refuses_before_unmounting_either_drive(self):
        for drive in self.devices:
            drive["sibling"] = "same-enclosure"
            drive["children"][0]["mountpoints"] = ["/media/fixture"]
        with self.assertRaisesRegex(storage.Refused, "another drive"):
            storage.act("eject", self.target("/dev/sdb"))
        self.assertEqual(self.mutations(), [])

    def test_sibling_appearing_during_eject_stops_before_power_off(self):
        self.devices[0]["children"][0]["mountpoints"] = ["/media/fixture"]
        native = self.native
        def attach(*args):
            result = native(*args)
            if args[:2] == ("udisksctl", "unmount"):
                for drive in self.devices:
                    drive["sibling"] = "new-enclosure"
            return result
        with patch.object(storage, "native", attach), self.assertRaises(storage.Refused) as error:
            storage.act("eject", self.target("/dev/sdb"))
        self.assertEqual(error.exception.status, "partial")
        self.assertFalse(any(c[1] == "power-off" for c in self.mutations()))

    def test_missing_kernel_identity_and_system_mounts_refuse_mutation(self):
        self.sequence["/dev/sdb"] = ""
        with self.assertRaises(storage.Refused):
            storage.act("mount", self.target("/dev/sdb1"))
        self.sequence["/dev/sdb"] = "boot:1"
        self.devices[0]["children"][0]["mountpoints"] = ["/"]
        with self.assertRaises(storage.Refused):
            storage.act("eject", self.target("/dev/sdb"))
        self.assertEqual(self.mutations(), [])

    def test_permission_denial_is_failed_and_no_alternative_target_is_tried(self):
        self.refuse = "mount"
        with self.assertRaises(storage.Refused) as error:
            storage.act("mount", self.target("/dev/sdb1"))
        self.assertEqual(error.exception.status, "failed")
        self.assertEqual(len(self.mutations()), 1)
        self.assertEqual(self.mutations()[0][3], "/dev/sdb1")


CANARY = "canary-7f3a horse"


class NativeError(Exception):
    """As dbus-python raises a service's error: a name, and words that are no receipt."""
    def __init__(self, name, message):
        super().__init__(message)
        self.name = name

    def get_dbus_name(self):
        return self.name


def luks(path, label, serial, removable=True):
    drive = disk(path, label, serial)
    drive["rm"] = drive["hotplug"] = removable
    drive["children"][0].update(fstype="crypto_LUKS", label=None)
    return drive


class Encrypted(unittest.TestCase):
    """A LUKS volume on a removable drive: unlocked with a person's passphrase through UDisks, then mounted; locked after an unmount."""
    target = Storage.target
    mutations = Storage.mutations

    def setUp(self):
        Storage.setUp(self)
        self.devices = [luks("/dev/sdd", "Vault", "3"), luks("/dev/sde", "Vault", "4")]
        self.sequence.update({"/dev/sdd": "boot:3", "/dev/sde": "boot:4"})
        self.encrypted = []
        self.deny = ""
        self.inside = "ext4"
        mock = patch.object(storage, "udisks_call", self.udisks_call)
        mock.start()
        self.addCleanup(mock.stop)

    def volume(self, path):
        return next(n for d in self.devices for n in d["children"] if n["path"] == path)

    def udisks_call(self, path, interface, method, *args, uuid=None):
        self.assertEqual(interface, "Encrypted")
        self.assertEqual(uuid, self.volume(path)["uuid"], "the block is found by its UUID too")
        self.encrypted.append((path, method))
        volume = self.volume(path)
        if self.deny:
            raise NativeError(self.deny, "Not authorized to perform operation " + CANARY)
        if method == "Unlock":
            if args[0] != CANARY:
                raise NativeError("org.freedesktop.UDisks2.Error.Failed", "Error unlocking %s: Failed to activate device: Operation not permitted" % path)
            volume["children"] = [{"path": "/dev/mapper/luks-" + volume["uuid"], "type": "crypt", "size": 80000,
                "label": "Vault", "uuid": "clear-" + volume["uuid"], "fstype": self.inside, "maj:min": "254:" + volume["uuid"], "mountpoints": []}]
            return "/org/freedesktop/UDisks2/block_devices/dm_2d" + volume["uuid"]
        self.assertEqual(method, "Lock")
        if any(c.get("mountpoints") for c in volume.get("children", [])):
            raise NativeError("org.freedesktop.UDisks2.Error.Failed", "busy")
        volume["children"] = []
        return None

    def native(self, *args):
        if args[0] == "udisksctl" and args[3].startswith("/dev/mapper/"):
            self.calls.append(args)
            clear = next(c for d in self.devices for n in d["children"] for c in n.get("children", []) if c["path"] == args[3])
            clear["mountpoints"] = ["/media/Vault"] if args[1] == "mount" else []
            return "mounted"
        return Storage.native(self, *args)

    def test_unlock_mounts_the_volume_and_lock_unmounts_it_first(self):
        target = self.target("/dev/sdd1")
        result = storage.unlock(target, CANARY)
        self.assertEqual(result, {"status": "succeeded", "receipt": "volume unlocked and mounted", "mount": "/media/Vault"})
        self.assertEqual(self.encrypted, [("/dev/sdd1", "Unlock")])
        self.assertEqual(self.volume("/dev/sdd1")["children"][0]["mountpoints"], ["/media/Vault"])
        self.assertEqual(storage.act("lock", target), {"status": "succeeded", "receipt": "volume locked"})
        self.assertEqual([c[1] for c in self.mutations()], ["mount", "unmount"])
        self.assertEqual(self.encrypted, [("/dev/sdd1", "Unlock"), ("/dev/sdd1", "Lock")])
        self.assertEqual(self.volume("/dev/sdd1")["children"], [])

    def test_a_wrong_passphrase_says_so_and_mounts_nothing(self):
        with self.assertRaises(storage.Refused) as error:
            storage.unlock(self.target("/dev/sdd1"), "not it")
        self.assertEqual((error.exception.status, str(error.exception)), ("wrong-password", "the passphrase did not unlock the volume"))
        self.assertEqual(self.mutations(), [])

    def test_an_empty_passphrase_asks_for_one_and_calls_nothing(self):
        with self.assertRaises(storage.Refused) as error:
            storage.unlock(self.target("/dev/sdd1"), "")
        self.assertEqual(error.exception.status, "needs-password")
        self.assertEqual((self.encrypted, self.mutations()), ([], []))

    def test_a_native_denial_is_said_without_its_words(self):
        self.deny = "org.freedesktop.UDisks2.Error.NotAuthorizedCanObtain"
        with self.assertRaises(storage.Refused) as error:
            storage.unlock(self.target("/dev/sdd1"), CANARY)
        self.assertEqual((error.exception.status, str(error.exception)), ("failed", "the administrator did not allow unlocking this volume"))
        self.assertNotIn(CANARY, str(error.exception))

    def test_an_unlocked_volume_is_only_mounted_and_asks_no_passphrase(self):
        target = self.target("/dev/sdd1")
        storage.unlock(target, CANARY)
        storage.act("unmount", self.target("/dev/mapper/luks-3"))
        self.assertEqual(storage.unlock(target, "")["mount"], "/media/Vault")
        self.assertEqual(self.encrypted, [("/dev/sdd1", "Unlock")])

    def test_the_passphrase_is_in_the_one_native_call_alone(self):
        target = self.target("/dev/sdd1")
        seen = []
        call = self.udisks_call
        def watched(path, interface, method, *args, **kw):
            seen.append(args)
            return call(path, interface, method, *args, **kw)
        with patch.object(storage, "udisks_call", watched):
            receipt = json.dumps(storage.unlock(target, CANARY))
        self.assertEqual(seen[0][0], CANARY)
        self.assertNotIn(CANARY, receipt)
        self.assertFalse(any(CANARY in " ".join(map(str, c)) for c in self.calls))

    def test_a_volume_on_an_internal_disk_or_beside_the_system_is_not_unlocked(self):
        self.devices.append(luks("/dev/sdf", "Inside", "5", removable=False))
        self.sequence["/dev/sdf"] = "boot:5"
        with self.assertRaisesRegex(storage.Refused, "removable drive"):
            storage.unlock(self.target("/dev/sdf1"), CANARY)
        self.devices[0]["children"].append({"path": "/dev/sdd2", "type": "part", "size": 10, "uuid": "root", "partuuid": "p-root",
            "start": 4096, "fstype": "ext4", "maj:min": "8:32", "mountpoints": ["/"]})
        with self.assertRaisesRegex(storage.Refused, "system filesystem"):
            storage.unlock(self.target("/dev/sdd1"), CANARY)
        self.assertEqual(self.encrypted, [])

    def test_a_second_volume_of_the_same_name_is_left_alone(self):
        storage.unlock(self.target("/dev/sde1"), CANARY)
        self.assertEqual(self.encrypted, [("/dev/sde1", "Unlock")])
        self.assertEqual(self.volume("/dev/sdd1").get("children", []), [])

    def test_a_drive_pulled_while_unlocked_is_not_locked_by_another(self):
        target = self.target("/dev/sdd1")
        storage.unlock(target, CANARY)
        self.devices.pop(0)
        with self.assertRaisesRegex(storage.Refused, "changed or disappeared"):
            storage.act("lock", target)
        self.assertEqual(self.encrypted, [("/dev/sdd1", "Unlock")])

    def test_eject_unmounts_and_locks_before_power_off(self):
        storage.unlock(self.target("/dev/sdd1"), CANARY)
        self.assertEqual(storage.act("eject", self.target("/dev/sdd"))["status"], "succeeded")
        self.assertEqual([c[1] for c in self.mutations()], ["mount", "unmount", "power-off"])
        self.assertEqual(self.encrypted, [("/dev/sdd1", "Unlock"), ("/dev/sdd1", "Lock")])

    def test_a_volume_on_a_whole_disk_is_unlocked_mounted_and_locked(self):
        """LUKS on the disk itself, no partition table: what it holds is the volume's, as on a partition."""
        whole = disk("/dev/sdf", "Vault", "5")
        whole.update(fstype="crypto_LUKS", uuid="5", children=[], mountpoints=[])
        self.devices.append(whole)
        self.sequence["/dev/sdf"] = "boot:5"
        self.volume = lambda path: whole
        native = self.native

        def mounts(*args):   # the unlocked volume is the disk's own child here
            if args[0] == "udisksctl" and args[3].startswith("/dev/mapper/"):
                self.calls.append(args)
                whole["children"][0]["mountpoints"] = ["/media/Vault"] if args[1] == "mount" else []
                return "mounted"
            return native(*args)
        with patch.object(storage, "native", mounts):
            target = next(r["id"] for r in storage.snapshot() if r["path"] == "/dev/sdf" and r["kind"] == "fs")
            self.assertEqual(storage.unlock(target, CANARY), {"status": "succeeded", "receipt": "volume unlocked and mounted", "mount": "/media/Vault"})
            rows = storage.snapshot()
            self.assertEqual([r["parent"] for r in rows if r["path"].startswith("/dev/mapper/")], [target])
            self.assertEqual(storage.act("lock", target), {"status": "succeeded", "receipt": "volume locked"})
            self.assertEqual(self.encrypted, [("/dev/sdf", "Unlock"), ("/dev/sdf", "Lock")])
            self.assertEqual(whole["children"], [])
            storage.unlock(target, CANARY)
            self.assertEqual(storage.act("eject", self.target("/dev/sdf"))["status"], "succeeded")
            self.assertEqual(self.encrypted[-1], ("/dev/sdf", "Lock"))

    def test_lock_and_unlock_take_only_an_encrypted_volume(self):
        self.devices.append(disk("/dev/sdb", "Photos", "1"))
        with self.assertRaisesRegex(storage.Refused, "encrypted volume"):
            storage.unlock(self.target("/dev/sdb1"), CANARY)
        with self.assertRaisesRegex(storage.Refused, "encrypted volume"):
            storage.act("lock", self.target("/dev/sdb1"))
        self.assertEqual(self.encrypted, [])

    def test_a_volume_holding_lvm_is_unlocked_mounts_nothing_and_names_the_native_tools(self):
        self.inside = "LVM2_member"
        target = self.target("/dev/sdd1")
        with self.assertRaises(storage.Refused) as error:
            storage.unlock(target, CANARY)
        self.assertEqual((error.exception.status, str(error.exception)),
                         ("partial", "the volume is unlocked; it holds LVM volumes, use the native tools"))
        self.assertEqual(self.mutations(), [])
        self.assertEqual(storage.act("lock", target), {"status": "succeeded", "receipt": "volume locked"})
        self.assertEqual(self.encrypted, [("/dev/sdd1", "Unlock"), ("/dev/sdd1", "Lock")])

    def test_an_lvm_volume_is_not_mounted_and_names_the_native_tools(self):
        self.inside = "LVM2_member"
        self.udisks_call("/dev/sdd1", "Encrypted", "Unlock", CANARY, {}, uuid="3")   # unlocked outside spark-shell
        for action in ("mount", "open"):
            with self.subTest(action=action), self.assertRaises(storage.Refused) as error:
                storage.act(action, self.target("/dev/mapper/luks-3"))
            self.assertEqual(str(error.exception), "this volume holds LVM volumes; use the native tools")
        self.assertEqual(self.mutations(), [])

    def test_the_passphrase_is_read_from_stdin_never_an_argument(self):
        with patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO((CANARY + "\n").encode()))):
            self.assertEqual(storage.passphrase(), CANARY)

    def test_a_passphrase_that_is_no_text_is_refused_in_our_words(self):
        for raw in (b"ab\xffcd\n", b"ab\x00cd\n", b"x" * 257 + b"\n"):
            with self.subTest(raw=raw[:8]), patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))):
                with self.assertRaises(storage.Refused) as error:
                    storage.passphrase()
                self.assertEqual(str(error.exception), "the passphrase is one line of text, 256 characters at most")


class UDisksBlock(unittest.TestCase):
    def objects(self, uuid):
        return {"/org/freedesktop/UDisks2/block_devices/sdd1": {"org.freedesktop.UDisks2.Block": {
            "Device": b"/dev/sdd1\0", "IdUUID": uuid, "Drive": "/org/freedesktop/UDisks2/drives/x"}}}

    def test_a_volume_swapped_onto_the_same_path_is_not_the_block(self):
        self.assertEqual(storage.udisks_block(self.objects("3"), "/dev/sdd1", "3"), "/org/freedesktop/UDisks2/block_devices/sdd1")
        with self.assertRaisesRegex(storage.Refused, "changed"):
            storage.udisks_block(self.objects("another"), "/dev/sdd1", "3")


class UDisksActivation(unittest.TestCase):
    def test_udisks_is_started_by_its_bus_when_no_one_started_it_yet(self):
        asked = []
        class Bus:
            def get_name_owner(self, name):
                raise RuntimeError("no such name")
            def activate_name_owner(self, name):
                asked.append(name)
                return ":1.9"
            def get_object(self, owner, path):
                return (owner, path)
        class Manager:
            def __init__(self, proxy, interface):
                pass
            def GetManagedObjects(self, timeout):
                return {"/org/freedesktop/UDisks2/drives/x": {}}
        dbus = type(sys)("dbus")
        dbus.SystemBus, dbus.Interface = Bus, Manager
        with patch.dict(sys.modules, dbus=dbus):
            self.assertEqual(list(storage.udisks_objects()), ["/org/freedesktop/UDisks2/drives/x"])
        self.assertEqual(asked, ["org.freedesktop.UDisks2"])


class StorageProvider(unittest.TestCase):
    setUp_home = provider_acceptance.Providers.setUp
    provider = provider_acceptance.Providers.provider

    def setUp(self):
        self.setUp_home()
        self.bins = self.home / "bin"
        self.bins.mkdir()
        self.fixture = self.home / "devices.json"
        self.fixture.write_text(json.dumps({"blockdevices": [disk("/dev/sdb", "Photos", "1"), disk("/dev/sdc", "photos", "2")]}))
        for name, sequence in (("sdb", "1"), ("sdc", "2")):
            folder = self.home / "sys/class/block" / name
            folder.mkdir(parents=True)
            (folder / "diskseq").write_text(sequence)
        boot = self.home / "proc/sys/kernel/random/boot_id"
        boot.parent.mkdir(parents=True)
        boot.write_text("00000000-1111-2222-3333-444444444444")
        self.env.update(PATH=str(self.bins) + os.pathsep + self.env["PATH"],
                        SPARK_SHELL_SYS=str(self.home / "sys"), SPARK_SHELL_PROC=str(self.home / "proc"),
                        STORAGE_FIXTURE=str(self.fixture), STORAGE_REPO=str(REPO))
        for name, source in {
            "uname": "#!/bin/sh\necho Linux\n",
            "lsblk": "#!" + sys.executable + "\nimport os\nfrom pathlib import Path\nprint(Path(os.environ['STORAGE_FIXTURE']).read_text())\n",
            "python3": "#!" + sys.executable + "\n" + '''import os,sys,json
from pathlib import Path
flags=[]
while len(sys.argv)>1 and sys.argv[1] in ('-I','-B'): flags.append(sys.argv.pop(1))   # the shell starts its Python isolated: the script is the first word after the flags
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/storage.py'):
 sys.path.insert(0,os.environ['STORAGE_REPO']+'/test')
 from storage_test import storage,udisks_fixture
 storage.udisks_objects=lambda: udisks_fixture(json.loads(Path(os.environ['STORAGE_FIXTURE']).read_text())['blockdevices'])
 def call(path, interface, method, *args, uuid=None):
  p=Path(os.environ['STORAGE_FIXTURE']); data=json.loads(p.read_text())
  part=next(c for d in data['blockdevices'] for c in d['children'] if c['path']==path)
  if method=='Unlock':
   if args[0]!=CANARY: raise NativeError('org.freedesktop.UDisks2.Error.Failed','Failed to activate device: Operation not permitted')
   part['children']=[{'path':'/dev/mapper/luks-'+part['uuid'],'type':'crypt','size':80000,'label':'Vault','uuid':'clear','fstype':'ext4','maj:min':'254:0','mountpoints':[]}]
  else: part['children']=[]
  p.write_text(json.dumps(data))
 storage.udisks_call=call
 from storage_test import CANARY,NativeError
 sys.argv=sys.argv[1:]; raise SystemExit(storage.main())
os.execv(sys.executable,[sys.executable,*flags,*sys.argv[1:]])
''',
            "udisksctl": "#!" + sys.executable + "\n" + '''import json, os, sys
from pathlib import Path
p = Path(os.environ['STORAGE_FIXTURE']); data = json.loads(p.read_text()); a = sys.argv[1:]
with p.with_suffix('.calls').open('a') as stream: stream.write(json.dumps(a) + '\\n')
if a[0] == 'power-off': raise SystemExit(1)
def walk(nodes):
    for node in nodes:
        if node['path'] == a[2]: node['mountpoints'] = ['/media/fixture'] if a[0] == 'mount' else []
        walk(node.get('children', []))
walk(data['blockdevices'])
p.write_text(json.dumps(data))
'''
        }.items():
            path = self.bins / name
            path.write_text(source)
            path.chmod(0o755)

    def rows(self, provider):
        return provider.rows("spark-shell://storage/rows")["rows"]

    def test_partial_ejection_survives_the_provider_contract(self):
        data = json.loads(self.fixture.read_text())
        data["blockdevices"][0]["children"][0]["mountpoints"] = ["/media/fixture"]
        self.fixture.write_text(json.dumps(data))
        with Provider(self, section="storage") as provider:
            volume = next(r for r in self.rows(provider) if (r.get("tool") or {}).get("name") == "storage_open")
            target = next(t["arguments"]["name"] for t in volume["more"] if t["name"] == "storage_eject")
            result = provider.call("storage_eject", name=target)
            self.assertTrue(result["isError"], result)
            self.assertEqual(result["structuredContent"]["status"], "partial")
            after = json.loads(self.fixture.read_text())
            self.assertEqual(after["blockdevices"][0]["children"][0]["mountpoints"], [])

    def test_a_person_unlocks_and_locks_a_volume_and_the_passphrase_is_kept_nowhere(self):
        self.fixture.write_text(json.dumps({"blockdevices": [luks("/dev/sdb", "Vault", "1")]}))
        with Provider(self, section="storage") as provider:
            row = next(r for r in self.rows(provider) if (r.get("tool") or {}).get("name") == "storage_unlock")
            self.assertEqual((row["sign"], row["tool"]["ask"]), ("ring", ["password"]))
            tool = next(t for t in provider.ask("tools/list")["result"]["tools"] if t["name"] == "storage_unlock")
            self.assertEqual(tool["_meta"], {"spark-shell/person": True})
            self.assertEqual(tool["inputSchema"]["properties"]["password"].get("format"), "password")
            target = row["tool"]["arguments"]["name"]
            wrong = provider.call("storage_unlock", name=target, password="not it")
            self.assertTrue(wrong["isError"], wrong)
            self.assertEqual((wrong["structuredContent"]["status"], wrong["structuredContent"]["receipt"]), ("failed", "the passphrase did not unlock the volume"))
            done = provider.call("storage_unlock", name=target, password=CANARY)
            self.assertFalse(done["isError"], done)
            self.assertEqual(done["structuredContent"]["undo"]["name"], "storage_lock")
            # group four: lock is among the volume's actions, never a row of its own
            rows = self.rows(provider)
            self.assertFalse([r for r in rows if (r.get("tool") or {}).get("name") == "storage_lock"], rows)
            locker = next(m for r in rows for m in r.get("more") or [] if m["name"] == "storage_lock")
            self.assertFalse(provider.call("storage_lock", **locker["arguments"])["isError"])
            self.assertTrue(any((r.get("tool") or {}).get("name") == "storage_unlock" for r in self.rows(provider)))
        for path in self.home.rglob("*"):
            if path.is_file():
                self.assertNotIn(CANARY, path.read_text(errors="replace"), path)

    def test_the_disks_inside_are_shown_to_look_at_and_offer_no_step(self):
        # group four: the disk that holds / is the system disk row; another disk inside is one row, its model and size
        inside = disk("/dev/nvme0n1", "root", "9", )
        inside.update(rm=False, hotplug=False, model="Internal NVMe", size=512000000000)
        inside["children"][0].update(path="/dev/nvme0n1p1", fstype="ext4", mountpoints=["/"], size=500000000000)
        inside["children"].append({"path": "/dev/nvme0n1p2", "type": "part", "size": 8000000000, "uuid": "swap", "partuuid": "p-swap",
                                   "start": 99, "fstype": "swap", "maj:min": "259:2", "mountpoints": ["[SWAP]"]})
        second = disk("/dev/sda", "data", "10")
        second.update(rm=False, hotplug=False, model="WD Blue", size=1000204886016)
        data = json.loads(self.fixture.read_text())
        data["blockdevices"] += [inside, second]
        self.fixture.write_text(json.dumps(data))
        for name, seq in (("nvme0n1", "9"), ("sda", "10")):
            (self.home / "sys/class/block" / name).mkdir(parents=True)
            (self.home / "sys/class/block" / name / "diskseq").write_text(seq)
        with Provider(self, section="storage") as provider:
            rows = self.rows(provider)
            self.assertEqual(rows[0]["id"], "storage:row:system-disk", rows)
            self.assertEqual(rows[0]["children"], "spark-shell://system/rows/space")
            ours = [r for r in rows if r["id"].startswith("storage:row:disk-")]
            self.assertEqual([(r["text"], r["columns"], r.get("tool"), r.get("more") or []) for r in ours], [("WD Blue", ["931.5 gb"], None, [])])
            self.assertFalse(any("nvme0n1" in r["text"] for r in rows), rows)
            self.assertFalse(any((r.get("tool") or {}).get("arguments", {}).get("name", "").startswith("drive:") and "nvme" in json.dumps(r) for r in rows))

    def test_a_passphrase_that_is_no_single_line_is_refused_before_anything_runs(self):
        self.fixture.write_text(json.dumps({"blockdevices": [luks("/dev/sdb", "Vault", "1")]}))
        with Provider(self, section="storage") as provider:
            target = next(r["tool"]["arguments"]["name"] for r in self.rows(provider) if (r.get("tool") or {}).get("name") == "storage_unlock")
            for bad in (CANARY + "\nmore", CANARY + "\u0000more", [CANARY], "x" * 257):
                with self.subTest(bad=str(bad)[:12]):
                    got = provider.call("storage_unlock", name=target, password=bad)
                    self.assertTrue(got.get("isError") or got.get("error"), got)
                    self.assertIn("one line", json.dumps(got))
            data = json.loads(self.fixture.read_text())
            self.assertNotIn("children", data["blockdevices"][0]["children"][0])

    def test_stale_authorized_selection_cannot_mount_replacement(self):
        with Provider(self, section="storage") as provider:
            target = next(r["tool"]["arguments"]["name"] for r in self.rows(provider)
                          if (r.get("tool") or {}).get("name") == "storage_mount")
            (self.home / "sys/class/block/sdb/diskseq").write_text("99")
            result = provider.call("storage_mount", name=target)
            self.assertTrue(result.get("isError") or result.get("error"), result)
            self.assertFalse(self.fixture.with_suffix(".calls").exists())


class ClosedRulesFolder(unittest.TestCase):
    """polkit's rules folder is closed to every account but polkitd's on many systems: a rule there is looked at as root."""
    SEES = os.getuid() == 0   # root sees into every folder, as in CI's containers: it looks itself and asks no one to
    SCRIPT = r"""set -eu
T=$1; ROOT=''; OS=Linux; TMP=$T/tmp; STATE_DIR=$T/state; CONFIG_DIR=$T/config; REPO=$2; TAB=$(printf '\t'); BAR_SYS=$T/sys
MODE=apply; acting=0; todo=0
mkdir_private() { [ -d "$1" ] || (umask 077 && mkdir -p "$1"); }
row() { printf 'row %s %s: %s\n' "$1" "$2" "${3:-}"; }
ok() { printf 'ok %s: %s\n' "$1" "$2"; }
need() { [ "$MODE" != dry ] || { printf 'would %s: %s\n' "$1" "$2"; return 1; }; }
seat_root() { printf 'asked\n'; : > "$T/asked"; }   # a password given: root answers without one from here
as_root() { sudo "$@"; }
root_do() { as_root "$@"; }
eval "$(sed -n '/^root_wrote() {/,/^}/p' "$REPO/src/core.sh")"   # the real one (src/core.sh, which this harness does not load): what on's closing list records
root_said() { printf '%s\n' "$1" | tail -1; }
render_sed() { sed "$1" "$2"; }
esc() { printf '%s' "$1"; }
sudo() {   # root by a stand-in: the closed folder opens for one command. -n answers once a password was given, or where none is asked
    if [ "$1" = -n ]; then shift; [ -e "$T/asked" ] || [ -e "$T/nopassword" ] || return 1; fi
    printf '%s\n' "$1" >> "$T/sudo.log"
    # $T/answers: a line a call, in order; "no" is a sudo that gives no answer (refused, or its time ran out). Past its end, yes
    if [ -s "$T/answers" ]; then
        _sa=$(sed -n 1p "$T/answers"); sed 1d "$T/answers" > "$T/answers.next"; mv "$T/answers.next" "$T/answers"
        [ "$_sa" != no ] || return 1
    fi
    chmod 700 "$T/etc/rules.d"; _st=0; "$@" || _st=$?; chmod 000 "$T/etc/rules.d"; return "$_st"
}
. "$REPO/src/console.sh"
. "$REPO/src/storage.sh"
. "$REPO/src/devices.sh"
init_shape() { echo runit; }
firewall_rule_needed() { return 0; }
REPO=$T/repo   # the templates, where the rules' own paths (under the test's folder, not /etc) look for them
STORAGE_RULE=${T#/}/etc/rules.d/50-spark-shell-storage.rules
FIREWALL_RULE=${T#/}/etc/rules.d/50-spark-shell-firewall.rules
rm -f "$T/asked"
"$3"
"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        for name in ("tmp", "state/firewall.helper", "config", "etc/rules.d"):
            (self.base / name).mkdir(parents=True)
        self.rules = self.base / "etc/rules.d"
        self.rules.chmod(0o000)
        self.addCleanup(self.rules.chmod, 0o700)
        templates = REPO / "template/etc/polkit-1/rules.d"
        for source, target in (("50-spark-shell-firewall.rules", str(self.rules).lstrip("/") + "/50-spark-shell-firewall.rules"),
                               ("50-spark-shell-storage.rules", "etc/polkit-1/rules.d/50-spark-shell-storage.rules"),
                               ("50-spark-shell-storage-nologind.rules", "etc/polkit-1/rules.d/50-spark-shell-storage-nologind.rules")):
            copy = self.base / "repo/template" / target
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text((templates / source).read_text())
        self.me = subprocess.run(["id", "-un"], capture_output=True, text=True, check=True).stdout.strip()

    def run_step(self, step, nopassword=False, answers=(), mode="apply"):
        """ANSWERS: what the stand-in root says to each call in turn, "yes" or "no" (no answer); yes past their end."""
        (self.base / "nopassword").unlink(missing_ok=True)
        (self.base / "sudo.log").unlink(missing_ok=True)
        (self.base / "answers").write_text("".join(a + "\n" for a in answers))
        if nopassword:
            (self.base / "nopassword").write_text("")
        step = "MODE=%s; %s" % (mode, step) if mode != "apply" else step
        got = subprocess.run(["sh", "-c", self.SCRIPT.replace('"$3"\n', 'eval "$3"\n'), "rule", str(self.base), str(REPO), step],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual((got.returncode, got.stderr), (0, ""), got.stdout)
        return got.stdout.splitlines()

    def looked(self):
        """What the stand-in root ran in the last step, a word a call."""
        log = self.base / "sudo.log"
        return log.read_text().split() if log.exists() else []

    def inside(self):
        self.rules.chmod(0o700)
        try:
            return {p.name: p.read_text() for p in self.rules.iterdir()}
        finally:
            self.rules.chmod(0o000)

    def test_a_rule_in_a_closed_folder_is_written_once_kept_and_taken_out_by_off(self):
        # Void and Arch keep /etc/polkit-1/rules.d to polkitd alone. A test of yours sees nothing inside: the first
        # code (and the drives' rule since v0.178) wrote the rule again at every on, and off dropped its record and
        # left the rule, a grant no release would ever take back.
        for part, apply, off in (("firewall", "firewall_rule_apply", "firewall_rule_off"), ("storage", "storage_apply", "storage_off")):
            name, record = "50-spark-shell-" + part + ".rules", part + ".polkit"
            with self.subTest(rule=name):
                first = self.run_step(apply)
                self.assertEqual((first[0], first[-1].split(":")[0]), ("asked", "ok " + part))
                written = self.inside()[name]
                self.assertIn(self.me, written)
                self.assertTrue((self.base / "state" / record).read_text().strip())
                # again: as recorded, and not looked at behind a password that was not given
                self.assertNotIn("asked", self.run_step(apply))
                self.assertEqual(self.looked(), [])
                # where root answers without a password, it is looked at, once: still no write
                self.assertNotIn("asked", self.run_step(apply, nopassword=True))
                self.assertEqual(self.looked(), [] if self.SEES else ["true", "sh"], "asked whether it answers, then one look")
                self.assertEqual(self.inside()[name], written)
                # off: the rule goes, and then its record
                gone = self.run_step(off)
                self.assertEqual(gone[0], "asked")
                self.assertNotIn(name, self.inside())
                self.assertFalse((self.base / "state" / record).exists())

    def test_a_rule_changed_by_the_admin_is_preserved_though_its_folder_is_closed(self):
        self.run_step("firewall_rule_apply")
        self.rules.chmod(0o700)
        (self.rules / "50-spark-shell-firewall.rules").write_text("// the admin's own\n")
        self.rules.chmod(0o000)
        (self.base / "state/firewall.polkit").write_text("1 1\n")   # another release's rule was the one recorded
        self.assertEqual(self.run_step("firewall_rule_apply")[-1].split(":")[0], "row todo firewall")
        self.assertEqual(self.run_step("firewall_rule_off")[-1].split(":")[0], "row todo firewall")
        self.assertEqual(self.inside()["50-spark-shell-firewall.rules"], "// the admin's own\n")
        self.assertTrue((self.base / "state/firewall.polkit").exists())
        # a record of a rule that is no longer there is dropped, with nothing to remove: looked at with root where the
        # folder hides it (root itself sees into every folder, as in CI's containers, and is asked for nothing)
        self.rules.chmod(0o700)
        (self.rules / "50-spark-shell-firewall.rules").unlink()
        self.rules.chmod(0o000)
        self.assertEqual(self.run_step("firewall_rule_off"), [] if os.getuid() == 0 else ["asked"])
        self.assertFalse((self.base / "state/firewall.polkit").exists())

    def test_a_rule_of_this_codes_with_no_record_is_taken_as_its_own(self):
        # an off before v0.184 dropped its record and left the rule where the folder is closed to you; so does a
        # state folder made anew. The rule is byte for byte what on writes: every on said "preserved", check warned
        # for good, and no off ever took it back
        for part, apply, off in (("firewall", "firewall_rule_apply", "firewall_rule_off"), ("storage", "storage_apply", "storage_off")):
            name, record = "50-spark-shell-" + part + ".rules", self.base / "state" / (part + ".polkit")
            with self.subTest(rule=name):
                self.run_step(apply)
                written, recorded = self.inside()[name], record.read_text()
                record.unlink()
                # a dry run says it and writes no record
                self.assertEqual(self.run_step(apply, nopassword=True, mode="dry")[-1].split(":")[0], "ok " + part)
                self.assertFalse(record.exists())
                said = self.run_step(apply)
                self.assertEqual([line.split(":")[0] for line in said], ([] if self.SEES else ["asked"]) + ["ok " + part],
                                 "looked at with the root given: its own")
                self.assertEqual((record.read_text(), self.inside()[name], self.looked()), (recorded, written, [] if self.SEES else ["sh"]),
                                 "recorded, and not written again")
                self.assertEqual(self.run_step(off)[-1].split(":")[0], "row ok " + part)
                self.assertNotIn(name, self.inside())
                self.assertFalse(record.exists())

    def test_a_root_that_gives_no_answer_is_not_a_rule_that_is_gone(self):
        # sudo refused, or its time ran out after the password: that read as "none there". on wrote the rule again,
        # and off dropped its record and left the rule, a grant no release would ever take back
        for part, apply, off in (("firewall", "firewall_rule_apply", "firewall_rule_off"), ("storage", "storage_apply", "storage_off")):
            name, record = "50-spark-shell-" + part + ".rules", self.base / "state" / (part + ".polkit")
            with self.subTest(rule=name):
                self.run_step(apply)
                written, recorded = self.inside()[name], record.read_text()
                said = self.run_step(off, answers=["no"])
                self.assertEqual((said[0], said[-1]), ("asked", "row todo %s: /%s/%s stays -- spark-shell off desktop again"
                                                       % (part, str(self.rules).lstrip("/"), name)))
                self.assertEqual((record.read_text(), self.inside()[name]), (recorded, written), "the rule and its record both stay")
                # on, with a record of another release's rule: not known to be as the new one, so looked at, and no answer
                record.write_text("1 1\n")
                if not self.SEES:
                    said = self.run_step(apply, answers=["no"])
                    self.assertEqual((said[0], said[-1].split(" -- ")[0]), ("asked", "row todo %s: /%s/%s could not be looked at"
                                                                            % (part, str(self.rules).lstrip("/"), name)))
                    self.assertEqual((record.read_text(), self.inside()[name], self.looked()), ("1 1\n", written, ["sh"]), "and nothing written unseen")
                # looked at, it is the rule this release writes: its own, whatever an old record says
                self.assertEqual(self.run_step(apply)[-1].split(":")[0], "ok " + part)
                self.assertEqual((record.read_text(), self.inside()[name]), (recorded, written))
                self.assertEqual(self.run_step(off)[-1].split(":")[0], "row ok " + part)
        # on takes the firewall's rule back where a logind came to say who sits at the screen: its rows name on, not off
        self.run_step("firewall_rule_apply")
        said = self.run_step("firewall_rule_needed() { return 1; }; firewall_rule_apply", answers=["no"])
        self.assertEqual(said, ["asked", "row todo firewall: /%s/50-spark-shell-firewall.rules stays -- spark-shell on desktop again"
                                % str(self.rules).lstrip("/")])
        self.assertEqual(self.run_step("firewall_rule_needed() { return 1; }; firewall_rule_apply")[-1], "row ok firewall: the polkit rule for the firewall's status is gone")

    def test_off_removes_only_the_rule_it_looked_at(self):
        # off looked twice. Where root answered the first look without a password and not the second (its time ran
        # out between them), the second read as "ours", and the rule its admin had changed was removed unread
        self.run_step("firewall_rule_apply")
        recorded, written = (self.base / "state/firewall.polkit").read_text(), self.inside()["50-spark-shell-firewall.rules"]
        self.rules.chmod(0o700)
        (self.rules / "50-spark-shell-firewall.rules").write_text("// the admin's own\n")
        self.rules.chmod(0o000)
        if os.getuid() != 0:   # root sees into every folder and asks no one
            said = self.run_step("firewall_rule_off", nopassword=True, answers=["yes", "yes", "yes", "yes", "no"])
            self.assertEqual(said[-1].split(":")[0], "row todo firewall", said)
            self.assertNotIn("asked", said)
        # and between the look and the removal: one root step looks and removes, so what goes is what was seen
        (self.base / "state/firewall.polkit").write_text(recorded)
        script = 'rule_take "$ROOT/$FIREWALL_RULE" "$(cat "$STATE_DIR/firewall.polkit")"'
        self.assertEqual((self.run_step(script), self.looked()), (["changed"], ["sh"]))
        self.assertEqual(self.inside()["50-spark-shell-firewall.rules"], "// the admin's own\n")
        self.rules.chmod(0o700)
        (self.rules / "50-spark-shell-firewall.rules").unlink()
        (self.rules / "target").write_text(written)   # a link to the very bytes this code wrote is still not its rule
        (self.rules / "50-spark-shell-firewall.rules").symlink_to(self.rules / "target")
        self.rules.chmod(0o000)
        self.assertEqual(self.run_step(script), ["changed"], "a link is never followed, nor removed")
        self.rules.chmod(0o700)
        self.assertTrue((self.rules / "50-spark-shell-firewall.rules").is_symlink())
        (self.rules / "50-spark-shell-firewall.rules").unlink()
        self.rules.chmod(0o000)
        self.assertEqual((self.run_step(script), self.run_step(script, answers=["no"])), (["none"], []))

    def test_what_a_rule_calls_for(self):
        script = self.SCRIPT.replace('"$3"\n', 'rule_standing "$ROOT/$FIREWALL_RULE" "$4" "$5" ${6:+ask}\n')
        def standing(recorded, new, ask=""):
            got = subprocess.run(["sh", "-c", script, "rule", str(self.base), str(REPO), "-", recorded, new, ask], capture_output=True, text=True, timeout=30)
            self.assertEqual((got.returncode, got.stderr), (0, ""))
            return got.stdout.strip()
        if os.getuid() != 0:   # root sees into every folder: nothing is hidden from it
            self.assertEqual((standing("", "9 9"), standing("9 9", "9 9"), standing("8 8", "9 9")), ("look", "keep", "look"))
        self.assertEqual(standing("", "9 9", "ask"), "write")
        self.rules.chmod(0o700)
        (self.rules / "50-spark-shell-firewall.rules").write_text("rule\n")
        self.rules.chmod(0o000)
        mine = subprocess.run(["cksum"], input="rule\n", capture_output=True, text=True).stdout.strip()
        self.assertEqual((standing(mine, mine, "ask"), standing(mine, "9 9", "ask"), standing("8 8", "9 9", "ask"), standing("", "9 9", "ask")),
                         ("keep", "write", "preserved", "preserved"))
        self.assertEqual((standing("", mine, "ask"), standing("8 8", mine, "ask")), ("adopt", "adopt"),
                         "as the new one, with no record of it: this code's all the same")


if __name__ == "__main__":
    unittest.main()
