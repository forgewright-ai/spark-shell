"""Independently check staged release evidence, including the contents of both tar files."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_inventory as release

SCHEMAS = {
    "bom-1.5.schema.json": "067f7824b08653839ea050ae9e09ca48375eadc2652b0e2a299476e7db90335b",
    "jsf-0.82.schema.json": "8bae002c25e723db7ee1f26afde680ae1a2b1a8f6b4b4b0fd65dc3becb090aae",
    "spdx.schema.json": "4f6e2b05c05d26a4f2dc5879fbc2fca94b0a28db46289d0c51345621b71cfbfc",
}


def validator(folder):
    from jsonschema import Draft7Validator
    from referencing import Registry, Resource
    schemas = []
    for file, expected in SCHEMAS.items():
        data = (folder / file).read_bytes()
        release.require(release.sha(data) == expected, "schema digest: " + file)
        schemas.append(json.loads(data))
    registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
    return Draft7Validator(schemas[0], registry=registry)


def load(name):
    return json.loads((args.evidence / ("spark-shell-" + name + ".json")).read_text())


def contents(file):
    result = {}
    with tarfile.open(args.evidence / file) as archive:
        for item in archive:
            if item.isdir():
                continue
            release.require(item.isfile() and item.name not in result, item.name)
            result[item.name] = hashlib.file_digest(archive.extractfile(item), "sha256").hexdigest()
    return result


class Release(unittest.TestCase):
    def test_manifest_and_source_match_checkout(self):
        manifest = load("manifest")
        rights = load("rights")
        head = release.run("git", "rev-parse", "HEAD")
        self.assertEqual(manifest["commit"], head)
        self.assertEqual(rights["commit"], head)
        self.assertEqual(rights["source"], release.REPO + "/tree/" + head)
        self.assertEqual(manifest["inputs"], release.check_inputs(args.artifacts, args.published))
        self.assertEqual(manifest["products"], {p.name: release.digest(p) for p in args.evidence.iterdir()
                                               if p.name != "spark-shell-manifest.json"})
        source = contents(release.SOURCE)
        self.assertEqual(source, {n: release.sha(Path(n).read_bytes()) for n in release.run("git", "ls-files").splitlines()})
        self.assertEqual(source, {k: v["sha256"] for k, v in rights["files"].items()})
        self.assertEqual(rights["project"], release.terms())
        self.assertEqual(rights["downloads"], release.downloads())
        self.assertEqual(rights["distroManaged"], release.packages())
        self.assertIn("External license: VOICE_REWRITE", rights["pending"])
        self.assertEqual(rights["downloads"]["VOICE_REWRITE"]["license"], "NOASSERTION")

    def test_notices_and_matching_crate_sources(self):
        rights = load("rights")
        expected = {name: row["sha256"] for name, row in rights["files"].items()
                    if row["kind"] == "notice" or name == "CREDITS.md"}
        crates = {k for b in rights["builds"].values() for k, v in b["crates"].items() if v["distribution"] == "registry"}
        self.assertEqual(crates, set(rights["registry"]))
        for k, row in rights["registry"].items():
            expected["sources/" + k.replace("@", "-") + ".crate"] = row["sha256"]
            self.assertTrue(row["notices"], k)
            for name, digest in row["notices"].items():
                expected["notices/" + name] = digest
        self.assertEqual(contents("spark-shell-notices-and-crates.tar"), expected)

    def test_schema_closure_and_binary_identity(self):
        check = validator(args.schemas)
        aggregate = load("release.cdx")
        refs = {x["bom-ref"]: x for x in aggregate["components"]}
        check.validate(json.loads((args.artifacts / release.DIALOG).read_text()))
        for name in [*release.BINARIES, "installer", "release"]:
            doc = load(name + ".cdx")
            check.validate(doc)
            root = doc["metadata"]["component"]
            self.assertEqual(root["licenses"], [dict(expression=release.terms())])
            nodes = [root, *doc["components"]]
            ids = {x["bom-ref"] for x in nodes}
            self.assertEqual(len(ids), len(nodes))
            links = {x["ref"]: x["dependsOn"] for x in doc["dependencies"]}
            self.assertEqual(set(links), ids)
            reached = set()
            queue = [root["bom-ref"]]
            while queue:
                ref = queue.pop()
                if ref not in reached:
                    reached.add(ref)
                    queue.extend(links[ref])
            self.assertEqual(reached, ids)
            if name != "release":
                for node in nodes:
                    ref = name + "/" + node["bom-ref"]
                    self.assertEqual(refs[ref], {**node, "bom-ref": ref})
            if name in release.BINARIES:
                binary = args.artifacts / release.filename(name)
                self.assertEqual(root["hashes"], [dict(alg="SHA-256", content=release.sha(binary.read_bytes()))])
                manifest = load("rights")["builds"][name]
                self.assertEqual(set(manifest["crates"]), {k for k in ids if "@" in k})
                self.assertEqual(bool(manifest["needed"]), name != "guard")
        self.assertEqual(refs["migration"]["type"], "file")
        self.assertEqual(refs["source"]["hashes"][0]["content"], release.digest(args.evidence / release.SOURCE)["sha256"])

    def test_external_archive_members(self):
        if not args.archives:
            self.skipTest("supply --archives to check optional external downloads")
        for group, row in load("rights")["downloads"].items():
            if "installed" not in row:
                continue
            record, = row["files"]
            path = args.archives / Path(record["url"]).name
            self.assertEqual(release.sha(path.read_bytes()), record["sha256"])
            if group == "NEON":
                with zipfile.ZipFile(path) as fonts:
                    found = {n: release.sha(fonts.read(n)) for n in fonts.namelist() if n in row["installed"]}
            else:
                found = {}
                with tarfile.open(path, "r|bz2") as bundle:
                    for item in bundle:
                        name = Path(item.name).name
                        if item.isfile() and name in row["installed"]:
                            self.assertNotIn(name, found)
                            found[name] = release.sha(bundle.extractfile(item).read())
            self.assertEqual(row["installed"], found)

    def test_reject_drift(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "inputs"
            shutil.copytree(args.artifacts, path)
            for file in (release.filename("ear"), release.filename("guard") + ".sha256", release.MUSL):
                (path / file).write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    release.check_inputs(path, None)
                shutil.copyfile(args.artifacts / file, path / file)
            dialog = json.loads((path / release.DIALOG).read_text())
            dialog["components"].pop()
            release.write(path / release.DIALOG, dialog)
            with self.assertRaises(ValueError):
                release.check_dialog(path / release.DIALOG, load("dialog.cdx"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("artifacts", "evidence", "schemas"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--published", type=Path)
    parser.add_argument("--archives", type=Path, help="directory of the four external ZIP and tar.bz2 archives")
    args = parser.parse_args()
    unittest.main(argv=[sys.argv[0]], verbosity=2)
