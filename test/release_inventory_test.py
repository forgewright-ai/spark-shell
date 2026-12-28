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
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_inventory as release
import release_rights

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

    def test_voice_exports(self):
        rights = load("rights")
        nodes = load("installer.cdx")["components"]
        for group, count, publisher, term in (
                ("VOICE_MODEL", 1, "k2-fsa/sherpa-onnx", "NGC"),
                ("VOICE_REWRITE", 4, "csukuangfj2", "NVIDIA Open Model License")):
            voice = rights["downloads"][group]
            self.assertEqual(voice["publisher"], publisher)
            self.assertIn(term, voice["upstream"]["terms"])
            self.assertEqual(voice["license"], "NOASSERTION")
            self.assertEqual(voice["redistribution"], "unresolved")
            self.assertIn("External license: " + group, rights["pending"])
            exports = [n for n in nodes if n["bom-ref"].startswith("download/" + group + "/")]
            self.assertEqual(len(exports), count)
            for n in exports:
                self.assertNotIn("licenses", n)
                self.assertEqual(n["publisher"], publisher)
                self.assertIn(voice["upstream"]["source"], {r["url"] for r in n["externalReferences"]})
            changed = [dict(row) for row in voice["files"]]
            changed[0]["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "voice export"):
                release_rights.voice_origin(group, changed)
        historical = rights["commit"] in release_rights.HISTORICAL
        self.assertEqual("VOICE_NOTICE" in rights["downloads"], not historical)
        if not historical:
            credits = Path("CREDITS.md").read_text()
            self.assertNotIn("CC-BY-4.0", credits)
            for voice in ("FastConformer", "Parakeet", "NVIDIA Open Model License", "NGC"):
                self.assertIn(voice, credits)

    def test_asset_origins(self):
        from collections import Counter
        import release_assets
        files = load("rights")["files"]
        assets = {p: r for p, r in files.items() if r["kind"] == "asset"}
        self.assertEqual(Counter(r["originGroup"] for r in assets.values()), {
            "transition": 384, "wallpaper drawing": 54, "wallpaper fallback": 18, "boot": 17,
            "mark": 12, "chime": 1, "palette": 16, "pairing": 6, "local setting": 36,
            "cinematic media": 35, "cinematic setting": 15, "gallery import": 5, "gallery variant": 5})
        self.assertEqual(Counter(r["license"] for r in assets.values()), {"MIT": 59, "NOASSERTION": 545})
        self.assertEqual(sum("exhibitionMatch" in r for r in assets.values()), 42)
        for p, r in assets.items():
            if r["license"] == "MIT":
                self.assertEqual(r["noticeSha256"], release_rights.MIT)
                if p.endswith(".svg"):
                    self.assertIn("(MIT,", r["declaration"])
                else:
                    self.assertEqual(r["blob"], r["upstreamBlob"])
        transitions = {p: r for p, r in assets.items() if r["originGroup"] == "transition"}
        self.assertEqual(len(transitions), 384)
        for name, row in transitions.items():
            render = row["render"]
            self.assertEqual(row["license"], "NOASSERTION")
            self.assertEqual(render["generatorSha256"], files["lib/animation.py"]["sha256"])
            self.assertEqual(render["paletteSha256"], files[render["palette"]]["sha256"])
            different = "/flight/" in name and name.split("/")[3] in {
                "everforest-light", "tokyonight-day", "solarized-light", "selenized-dark", "selenized-light"}
            self.assertEqual(render["matches"], not different)
            self.assertEqual(render["sha256"] == row["sha256"], not different)
            if different:
                rev = render["redrawCommit"]
                self.assertEqual(release.run("git", "rev-parse", rev + ":" + name), row["blob"])
        self.assertIn("Unresolved file terms: asset", load("rights")["pending"])
        results = {p: r["render"]["sha256"] for p, r in transitions.items()}
        record = load("rights")["transitionRenders"]
        release_assets.check_render(record, results)
        results.popitem()
        with self.assertRaisesRegex(ValueError, "transition renders"):
            release_assets.check_render(record, results)

    def test_flight_redraw(self):
        import release_assets
        rights = load("rights")
        records = rights["transitionRenders"]
        self.assertEqual(records["flags"], "-O2 -mfma -ffp-contract=off")
        self.assertEqual(records["redraw"]["flags"], "-O2 -mfma -ffp-contract=fast")
        primary, alternate = {}, {}
        for path, row in rights["files"].items():
            if row.get("originGroup") != "transition":
                continue
            render = row["render"]
            primary[path] = render["sha256"]
            if not render["matches"]:
                alternate[path] = render["redrawSha256"]
            self.assertEqual(alternate.get(path, primary[path]), row["sha256"])
        self.assertEqual(len(alternate), 20)
        release_assets.check_render(records["redraw"], alternate)
        one = next(iter(alternate))
        alternate[one] = primary[one]
        with self.assertRaisesRegex(ValueError, "transition renders"):
            release_assets.check_render(records["redraw"], alternate)

    def test_origin_history(self):
        with patch.object(release_rights, "run", return_value="true"):
            with self.assertRaisesRegex(ValueError, "shallow"):
                release_rights.release_history()
        with patch.object(release_rights, "run", side_effect=["false", "v0.244 " + release_rights.BASE]):
            with self.assertRaisesRegex(ValueError, "incomplete release tags"):
                release_rights.release_history()
        art = load("rights")["files"]["gallery/core/nightswim/nightswim.png"]
        self.assertEqual(art["firstRelease"], "v0.163")
        self.assertEqual(art["firstCommit"], "a4450ead759f6635748f5dfb9f5b75694d4cbf1e")
        self.assertEqual(art["sha256"], "ecb4a854c70e08cde047f658e7e403fbffffc91204e9cea78582cbea22ff2780")

    def test_released_origins(self):
        files = load("rights")["files"]
        boot = files["asset/boot/draw.py"]
        self.assertEqual(boot["firstRelease"], "v0.240")
        self.assertEqual(boot["firstCommit"], "08f293bd24466a5c35ad8775a6013294cb13cd29")
        # A later branch merge cannot have introduced a file already in a release.
        origins = {}
        for row in files.values():
            if row["firstRelease"]:
                origins.setdefault(row["firstRelease"], set()).add(row["firstCommit"])
        for tag, commits in origins.items():
            history = release.run("git", "rev-list", tag).splitlines()
            self.assertFalse(commits.difference(history), tag)

    def test_notices_and_matching_crate_sources(self):
        rights = load("rights")
        expected = {name: row["sha256"] for name, row in rights["files"].items()
                    if row["kind"] == "notice" or name == "CREDITS.md"}
        builds = rights["builds"].values()
        crates = {k for b in builds for k, v in b["crates"].items() if v["distribution"] == "registry"}
        resolution = set(rights["resolutionOnly"])
        self.assertEqual(resolution, {k for b in builds for k in b["resolutionOnly"]} - crates)
        self.assertTrue({"serde@1.0.228", "approx@0.5.1", "windows-link@0.2.1"} <= resolution)
        self.assertEqual(crates | resolution, set(rights["registry"]))
        self.assertFalse(crates & resolution)
        expected.update(rights["materials"])
        if rights["materials"]:
            for name, (_, digest) in release.release_materials.INPUTS.items():
                prefix = "notices/onnxruntime/" if name == "ThirdPartyNotices.txt" else "sources/"
                self.assertEqual(expected[prefix + name], digest)
            self.assertIn("notices/rust/COPYRIGHT-library.html", expected)
            self.assertIn("notices/debian/usr/share/doc/libc6-dev/copyright", expected)
        else:
            self.assertTrue(any("--materials" in reason for reason in rights["pending"]))
        archive = "spark-shell-notices-and-crates.tar"
        with tarfile.open(args.evidence / archive) as bundle:
            for k, row in rights["registry"].items():
                self.assertTrue(row["notices"], k)
                prefix = "vendor/" + k.replace("@", "-") + "/"
                index = prefix + ".cargo-checksum.json"
                expected[index] = row["vendorIndex"]
                data = json.load(bundle.extractfile(index))
                self.assertEqual(data["package"], row["sha256"])
                expected.update({prefix + n: h for n, h in data["files"].items()})
                for name, digest in row["notices"].items():
                    expected["notices/" + name] = digest
        self.assertFalse(any(p.endswith((".dll", ".a")) for p in expected))
        self.assertEqual(contents(archive), expected)

    def test_installer_relationships(self):
        installer = load("installer.cdx")
        rows = {n["bom-ref"]: n for n in installer["components"]}
        links = {n["ref"]: n["dependsOn"] for n in installer["dependencies"]}
        aggregate = {n["ref"]: n["dependsOn"] for n in load("release.cdx")["dependencies"]}
        for part in release.BINARIES:
            ref = "native/" + part
            self.assertIn(ref, links["installer"])
            self.assertEqual(set(links[ref]), {"file/allowed-signers", f"file/component/{part}/{part}.env"})
            root = load(part + ".cdx")["metadata"]["component"]
            self.assertEqual(rows[ref]["hashes"], root["hashes"])
            self.assertIn(part + "/" + root["bom-ref"], aggregate["installer/" + ref])
        for group, floor in (("GALLERY", 3), ("EXHIBITION", 1)):
            download = load("rights")["downloads"][group]
            self.assertEqual(download["minimum"], floor)
            self.assertEqual(download["signedTags"], group.lower() + "-v*")
            self.assertTrue(any(k.startswith("download/" + group + "/") for k in rows))

    def test_schema_closure_and_binary_identity(self):
        check = validator(args.schemas)
        aggregate = load("release.cdx")
        refs = {x["bom-ref"]: x for x in aggregate["components"]}
        check.validate(json.loads((args.artifacts / release.DIALOG).read_text()))
        release.check_dialog(args.artifacts / release.DIALOG, load("dialog.cdx"))
        for name in [*release.BINARIES, "installer", "release"]:
            doc = load(name + ".cdx")
            check.validate(doc)
            root = doc["metadata"]["component"]
            self.assertEqual(root["licenses"], [dict(expression=release.terms())])
            nodes = [root, *doc["components"]]
            for node in nodes:
                if node["name"].startswith("spark-"):
                    self.assertNotIn("purl", node)
                if "purl" in node:
                    self.assertEqual(node["purl"], "pkg:cargo/" + node["name"] + "@" + node["version"])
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
            local = next(p for p in dialog["components"] if p["name"] == "spark-theme")
            local["purl"] = "pkg:cargo/spark-theme@" + local["version"]
            release.write(path / release.DIALOG, dialog)
            with self.assertRaisesRegex(ValueError, "package identity"):
                release.check_dialog(path / release.DIALOG, load("dialog.cdx"))
            dialog = json.loads((args.artifacts / release.DIALOG).read_text())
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
