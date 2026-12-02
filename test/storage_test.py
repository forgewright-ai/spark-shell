#!/usr/bin/env python3
"""Storage identity and verified lifecycle with disposable native device fixtures."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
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

    def test_labels_can_change_without_changing_native_identity(self):
        target = self.target("/dev/sdb1")
        self.devices[0]["children"][0]["label"] = "renamed"
        self.assertEqual(target, self.target("/dev/sdb1"))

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

    def test_mount_open_unmount_and_eject_are_read_back(self):
        volume = self.target("/dev/sdb1")
        drive = self.target("/dev/sdb")
        result = storage.act("open", volume)
        self.assertEqual(result["mount"], "/media/fixture")
        self.assertEqual(len(self.mutations()), 1)
        storage.act("mount", volume)
        self.assertEqual(len(self.mutations()), 1)
        storage.act("unmount", volume)
        storage.act("mount", volume)
        self.assertEqual(storage.act("eject", drive)["status"], "succeeded")
        self.assertEqual([d["path"] for d in self.devices], ["/dev/sdc"])
        self.assertNotIn("native diagnostic", json.dumps(result))

    def test_native_exit_success_without_effect_is_unconfirmed(self):
        self.noop = "mount"
        with patch.object(storage.time, "monotonic", side_effect=[0, 4]), self.assertRaises(storage.Refused) as error:
            storage.act("mount", self.target("/dev/sdb1"))
        self.assertEqual(error.exception.status, "unconfirmed")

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

    def test_failed_ejection_readback_never_claims_safe_removal(self):
        native = self.native
        def unreadable(*args):
            result = native(*args)
            if args[:2] == ("udisksctl", "power-off"):
                self.read_failure = True
            return result
        with patch.object(storage, "native", unreadable), self.assertRaises(storage.Refused) as error:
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

    def test_error_after_native_effect_is_reconciled_by_readback(self):
        native = self.native
        def error_after_effect(*args):
            result = native(*args)
            if args[0] == "udisksctl":
                raise storage.Refused("native error after changing state")
            return result
        volume, drive = self.target("/dev/sdb1"), self.target("/dev/sdb")
        with patch.object(storage, "native", error_after_effect):
            self.assertEqual(storage.act("mount", volume)["status"], "succeeded")
            self.assertEqual(storage.act("eject", drive)["status"], "succeeded")
        self.assertEqual([d["path"] for d in self.devices], ["/dev/sdc"])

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


class StoragePolicy(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rule = self.root / "root/etc/polkit-1/rules.d/50-spark-shell-storage.rules"
        self.record = self.root / "state/storage.polkit"
        self.script = '''set -eu
STATE_DIR=$POLKIT_TMP/state; TMP=$POLKIT_TMP; ROOT=$POLKIT_TMP/root
. "$POLKIT_REPO/src/storage.sh"
init_shape() { echo runit; }
storage_rule() { printf 'native policy fixture\n'; }
need() { [ "${POLKIT_DRY:-}" != yes ]; }
seat_root() { :; }
row() { :; }
ok() { :; }
mkdir_private() { mkdir -p "$1"; }
root_try() { mkdir -p "$(dirname "$2")"; cp "$1" "$2"; }
root_do() { "$@"; }
"$1"
'''

    def call(self, action="storage_apply", **env):
        result = subprocess.run(["sh", "-c", self.script, "test", action], capture_output=True, text=True, timeout=5,
            env={**os.environ, "POLKIT_TMP": str(self.root), "POLKIT_REPO": str(REPO), **env})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_first_install_dry_run_survives_a_missing_optional_receipt(self):
        self.call(POLKIT_DRY="yes")
        self.assertFalse(self.rule.exists())
        self.assertFalse(self.record.exists())

    def test_owned_policy_installs_and_removes_with_its_receipt(self):
        self.call()
        self.assertTrue(self.rule.exists())
        self.assertTrue(self.record.exists())
        self.call("storage_off")
        self.assertFalse(self.rule.exists())
        self.assertFalse(self.record.exists())

    def test_external_edits_survive_both_reinstall_and_removal(self):
        self.call()
        self.rule.write_text("native administrator policy\n")
        for action in ("storage_apply", "storage_off"):
            self.call(action)
            self.assertEqual(self.rule.read_text(), "native administrator policy\n")
            self.assertTrue(self.record.exists())

    def test_unowned_existing_policy_is_preserved(self):
        self.rule.parent.mkdir(parents=True)
        self.rule.write_text("existing policy\n")
        self.call()
        self.assertEqual(self.rule.read_text(), "existing policy\n")
        self.assertFalse(self.record.exists())

    def test_missing_owned_policy_is_reinstalled(self):
        self.call()
        self.rule.unlink()
        self.call()
        self.assertEqual(self.rule.read_text(), "native policy fixture\n")

    def test_replaced_symlink_is_preserved_without_following_it(self):
        self.call()
        self.rule.unlink()
        other = self.root / "administrator.rules"
        other.write_text("unrelated native policy\n")
        self.rule.symlink_to(other)
        for action in ("storage_apply", "storage_off"):
            self.call(action)
            self.assertTrue(self.rule.is_symlink())
            self.assertEqual(other.read_text(), "unrelated native policy\n")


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
if len(sys.argv)>1 and sys.argv[1].endswith('/lib/storage.py'):
 sys.path.insert(0,os.environ['STORAGE_REPO']+'/test')
 from storage_test import storage,udisks_fixture
 storage.udisks_objects=lambda: udisks_fixture(json.loads(Path(os.environ['STORAGE_FIXTURE']).read_text())['blockdevices'])
 sys.argv=sys.argv[1:]; raise SystemExit(storage.main())
os.execv(sys.executable,[sys.executable,*sys.argv[1:]])
''',
            "udisksctl": "#!" + sys.executable + "\n" + '''import json, os, sys
from pathlib import Path
p = Path(os.environ['STORAGE_FIXTURE']); data = json.loads(p.read_text()); a = sys.argv[1:]
with p.with_suffix('.calls').open('a') as stream: stream.write(json.dumps(a) + '\\n')
if a[0] == 'power-off': raise SystemExit(1)
for disk in data['blockdevices']:
    for part in disk['children']:
        if part['path'] == a[2]: part['mountpoints'] = ['/media/fixture'] if a[0] == 'mount' else []
p.write_text(json.dumps(data))
'''
        }.items():
            path = self.bins / name
            path.write_text(source)
            path.chmod(0o755)

    def rows(self, provider):
        return provider.rows("spark-shell://storage/rows")["rows"]

    def test_native_selection_survives_rows_more_page_and_mutation(self):
        with Provider(self, section="storage") as provider:
            rows = self.rows(provider)
            volumes = [r for r in rows if (r.get("tool") or {}).get("name") == "storage_mount"]
            self.assertEqual([r["text"] for r in volumes], ["Photos", "photos"])
            first, second = [r["tool"]["arguments"]["name"] for r in volumes]
            self.assertNotEqual(first, second)
            self.assertTrue(second.startswith("fs:"))
            self.assertTrue(volumes[1]["more"][0]["arguments"]["name"].startswith("drive:"))
            result = provider.call("storage_mount", name=second)
            self.assertFalse(result["isError"], result)
            self.assertEqual(result["structuredContent"]["undo"]["arguments"]["name"], second)
            state = json.loads(self.fixture.read_text())["blockdevices"]
            self.assertEqual(state[0]["children"][0]["mountpoints"], [])
            self.assertEqual(state[1]["children"][0]["mountpoints"], ["/media/fixture"])
            page = provider.ask("resources/read", {"uri": volumes[1]["page"]})
            self.assertNotIn("error", page)

    def test_model_discovers_operation_but_cannot_execute_without_grant(self):
        with Provider(self, section="storage", authorized=False) as provider:
            tools = provider.ask("tools/list")["result"]["tools"]
            mount = next(t for t in tools if t["name"] == "storage_mount")
            self.assertTrue(mount["_meta"]["spark-shell/approval"])
            self.assertNotIn("spark-shell/person", mount["_meta"])
            target = next(r["tool"]["arguments"]["name"] for r in self.rows(provider)
                          if (r.get("tool") or {}).get("name") == "storage_mount")
            result = provider.call("storage_mount", name=target)
            self.assertIn("authorization", result["error"]["message"])
            self.assertFalse(self.fixture.with_suffix(".calls").exists())

    def test_terminal_grant_preserves_current_account_ai_permissions(self):
        with Provider(self, section="storage") as provider:
            target = next(r["tool"]["arguments"]["name"] for r in self.rows(provider)
                          if (r.get("tool") or {}).get("name") == "storage_mount")
        config = self.home / "config/spark-shell/config"
        config.parent.mkdir(parents=True, exist_ok=True)
        for policy in ("read", "off", "act"):
            config.write_text("DESKTOP=sway\nAI_ACCESS=" + policy + "\n")
            with patch.dict(os.environ, self.env, clear=True):
                result = authorization._native_call("storage", {"name": "storage_mount", "arguments": {"name": target}})
            self.assertEqual(result.get("isError", False), policy != "act", result)
            self.assertEqual(result["structuredContent"]["status"], "succeeded" if policy == "act" else "failed")
            self.assertEqual(self.fixture.with_suffix(".calls").exists(), policy == "act")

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

    def test_stale_authorized_selection_cannot_mount_replacement(self):
        with Provider(self, section="storage") as provider:
            target = next(r["tool"]["arguments"]["name"] for r in self.rows(provider)
                          if (r.get("tool") or {}).get("name") == "storage_mount")
            (self.home / "sys/class/block/sdb/diskseq").write_text("99")
            result = provider.call("storage_mount", name=target)
            self.assertTrue(result.get("isError") or result.get("error"), result)
            self.assertFalse(self.fixture.with_suffix(".calls").exists())


if __name__ == "__main__":
    unittest.main()
