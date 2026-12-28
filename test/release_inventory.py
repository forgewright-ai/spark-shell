"""Build an offline release inventory from the checked-out commit and staged assets."""
import argparse
import io
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_materials
from release_rights import HISTORICAL, UNKNOWN, downloads, packages, require, run, sha, source_inventory, terms

BINARIES = "bar dialog ear guard wallpaper winpad".split()
TARGET = "x86_64-unknown-linux-gnu"
DIALOG = "spark-dialog.cdx.json"
MUSL = "spark-dialog-x86_64-linux-musl"
MIGRATION = b"spark-dialog for x86_64 Linux is spark-dialog-x86_64-linux-gnu from v0.152 on.\n"
REPO = "https://github.com/forgewright-ai/spark-shell"
SOURCE = "spark-shell-source.tar"
# Pending reviews are deliberately explicit. Generating evidence cannot approve it.
REVIEWS = [
    "Project declarations and inherited notices",
    "Artwork, audio, theme sources, documentation and attributions",
    "External model, voice runtime and font terms and notices",
    "Rust standard library, compiler runtimes and native archive inputs",
    "Static glibc in spark-guard, matching source and relinking materials",
    "Corresponding source, distribution channel and installation requirements",
]


def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def digest(path):
    return dict(sha256=sha(path.read_bytes()), size=path.stat().st_size)


def filename(name):
    return "spark-" + name + "-x86_64-linux-gnu"


def check_inputs(folder, published):
    expected = {MUSL, DIALOG}
    for name in BINARIES:
        expected.update([filename(name), filename(name) + ".sha256"])
    entries = {p.name for p in folder.iterdir()}
    if not published:
        entries.discard("notes.md")  # staging only, used as release body
    require(entries == expected, "unexpected release inventory: " + str(entries ^ expected))
    inputs = {key: digest(folder / key) for key in sorted(expected)}
    if published:
        release = json.loads(published.read_text())
        tag = release["tag_name"]
        require(re.fullmatch(r"v[0-9.]+", tag) and run("git", "rev-parse", tag + "^{commit}") ==
                run("git", "rev-parse", "HEAD"), "wrong release checkout")
        assets = release["assets"]
        require(len(assets) == len(expected) and {x["name"] for x in assets} == expected, "release manifest")
        for x in assets:
            actual = inputs[x["name"]]
            require(x["size"] == actual["size"] and x["digest"] == "sha256:" + actual["sha256"], x["name"])
    require((folder / MUSL).read_bytes() == MIGRATION, "review the musl asset")
    for name in BINARIES:
        file = filename(name)
        checksum = inputs[file]["sha256"]
        pin = Path("component", name, name + ".env").read_text().splitlines()
        require(name.upper() + "_SHA256_X86_64_LINUX_GNU=" + checksum in pin, "release pin: " + file)
        require((folder / (file + ".sha256")).read_bytes() == f"{checksum}  {file}\n".encode(), file + ".sha256")
    return inputs


def component(ref, name, kind, version=None, license=UNKNOWN, checksum=None, **props):
    obj = {"bom-ref": ref, "name": name, "type": kind}
    if version:
        obj["version"] = version
    if license == UNKNOWN:
        props["license"] = UNKNOWN
    else:
        obj["licenses"] = [{"expression": license}]
    if checksum:
        obj["hashes"] = [{"alg": "SHA-256", "content": checksum}]
    if props:
        obj["properties"] = [dict(name="spark-shell:" + k, value=str(v)) for k, v in sorted(props.items())]
    return obj


def document(root, nodes, edges):
    refs = {root["bom-ref"], *nodes}
    require(set(edges) == refs and all(children <= refs for children in edges.values()), "unresolved relationship")
    return dict(bomFormat="CycloneDX", specVersion="1.5", version=1, metadata=dict(component=root),
                components=[nodes[k] for k in sorted(nodes)],
                dependencies=[dict(ref=k, dependsOn=sorted(edges[k])) for k in sorted(edges)])


def cargo_graph(directory, app, modes):
    lines = run("cargo", "tree", "--frozen", "--target", TARGET, "--package", app, "--edges", modes,
                "--prefix", "depth", "--format", "|{p}|{f}", cwd=directory)
    stack, deps, features = [], {}, {}
    for line in lines.splitlines():
        depth, package, flags = line.removesuffix(" (*)").split("|")
        depth = int(depth)
        name, version, *_ = package.split()
        key = name + "@" + version.removeprefix("v")
        deps.setdefault(key, set())
        features.setdefault(key, set()).update(filter(bool, flags.split(",")))
        if depth:
            deps[stack[depth - 1]].add(key)
        stack[depth:] = [key]
    require(stack[0].startswith(app + "@"), "wrong root for " + app)
    return deps, features


def add(tar, path, data):
    record = tarfile.TarInfo(path)
    record.size = len(data)
    tar.addfile(record, io.BytesIO(data))


def crate(pkg, checksum, archive, reviews):
    directory = Path(pkg["manifest_path"]).parent
    file = directory.name + ".crate"
    path = directory.parents[2] / "cache" / directory.parent.name / file
    data = path.read_bytes()
    require(sha(data) == checksum, "registry checksum: " + file)
    # A directory source needs no registry index. Exclude the two Windows-only
    # libloading test fixtures. Never present filtered bytes as an original crate.
    notices, files, excluded = {}, {}, {}
    imports = directory.name in ("winapi-i686-pc-windows-gnu-0.4.0", "winapi-x86_64-pc-windows-gnu-0.4.0")
    with tarfile.open(fileobj=io.BytesIO(data)) as src:
        for member in src:
            name = Path(member.name)
            require(member.isfile() and not name.is_absolute() and ".." not in name.parts and
                    name.parts[0] == directory.name, "review crate member: " + member.name)
            relative = str(name.relative_to(directory.name))
            require(relative not in files and relative != ".cargo-checksum.json", member.name)
            if imports and relative.startswith("lib/") and relative.endswith(".a"):
                excluded["lib/*.a"] = dict(reason="Windows import libraries outside the Linux target")
                continue
            body = src.extractfile(member).read()
            if directory.name == "libloading-0.8.9" and relative in ("tests/nagisa32.dll", "tests/nagisa64.dll"):
                excluded[relative] = dict(sha256=sha(body), reason="Windows test fixture", license=UNKNOWN)
                continue
            require(not body.startswith((b"MZ", b"\x7fELF")), "review binary input: " + member.name)
            files[relative] = sha(body)
            add(archive, "vendor/" + member.name, body)
            if (imports and name.parts[1:] == ("src", "lib.rs")) or re.match(r"(?i)(unlicen[cs]e|licen[cs]e|copying|copyright|notice|patents|authors|ofl)", name.name):
                add(archive, "notices/" + member.name, body)
                notices[member.name] = sha(body)
    hashes = json.dumps(dict(package=checksum, files=files), sort_keys=True).encode()
    add(archive, "vendor/" + directory.name + "/.cargo-checksum.json", hashes)
    if not notices:
        reviews.add("Check for inline notices in " + file)
    license = expression(pkg["license"])
    if license == UNKNOWN:
        reviews.add("Missing Cargo declaration for " + file)
    return dict(sha256=checksum, source="https://static.crates.io/crates/" + pkg["name"] + "/" + file,
                notices=notices, license=license, vendorIndex=sha(hashes), excluded=excluded)


def expression(raw):
    return (raw or UNKNOWN).replace("/", " OR ")  # historical Cargo dual-license syntax


def native(name, folder, inputs, project, archive, registry, reviews):
    directory = Path("component", name)
    app = "spark-" + name
    script = Path("test", name + "_build.sh").read_text()
    require('target=' + TARGET in script and 'cargo build --release --locked --target "$target" --bin ' + app +
            ' >&2' in script and ("+crt-static" in script) == (name == "guard"), "review build flags: " + app)
    meta = json.loads(run("cargo", "metadata", "--frozen", "--format-version", "1", cwd=directory))
    target = json.loads(run("cargo", "metadata", "--frozen", "--filter-platform", TARGET, "--format-version", "1", cwd=directory))
    linux = {p["name"] + "@" + p["version"] for p in target["packages"]}
    pkgs = {p["name"] + "@" + p["version"]: p for p in meta["packages"]}
    require(len(pkgs) == len(meta["packages"]), "ambiguous cargo identities")
    lock = Path(meta["workspace_root"], "Cargo.lock").relative_to(Path.cwd())
    locked = {p["name"] + "@" + p["version"]: p for p in tomllib.loads(lock.read_text())["package"]}
    # Full metadata also holds packages needed only to resolve
    # a lock offline. Keep them out of the binary dependency graphs.
    resolution = set()
    for key, pkg in sorted(pkgs.items()):
        if pkg["source"] is None:
            continue
        checksum = locked[key]["checksum"]
        require(pkg["source"] == locked[key]["source"] == "registry+https://github.com/rust-lang/crates.io-index",
                "review source: " + key)
        if key not in registry:
            registry[key] = crate(pkg, checksum, archive, reviews)
        require(registry[key]["sha256"] == checksum, "inconsistent locks for " + key)
        resolution.add(key)
    edges, features = cargo_graph(directory, app, "normal,build")
    runtime, _ = cargo_graph(directory, app, "normal,no-proc-macro")
    root = next(iter(edges))
    nodes, selected = {}, {}
    for key in sorted(edges):
        pkg = pkgs[key]
        license = expression(pkg["license"])
        if license == UNKNOWN:
            reviews.add("Missing Cargo declaration for " + key)
        kind = "normal" if key in runtime else "build or proc-macro"
        flags = sorted(features[key])
        checksum = locked[key].get("checksum")
        if pkg["source"] is None:
            require(license == project and checksum is None and Path(pkg["manifest_path"]).is_relative_to(Path.cwd() / "component"),
                    "local package terms or path: " + key)
        selected[key] = dict(role=kind, features=flags, license=license, declared=pkg["license"],
                             distribution="registry" if checksum else "local")
        node = component(key, pkg["name"], "application" if key == root else "library", pkg["version"], license,
                         inputs[filename(name)]["sha256"] if key == root else checksum, role=kind,
                         features=",".join(flags), lock=str(lock), target=TARGET)
        if checksum:
            node.update(purl="pkg:cargo/" + key, externalReferences=[dict(type="distribution", url=registry[key]["source"])])
        nodes[key] = node

    binary = folder / filename(name)
    needed = sorted(re.findall(r"\(NEEDED\).*?\[(.*?)\]", run("readelf", "-d", binary)))
    compiler = run("readelf", "-p", ".comment", binary)
    channel = tomllib.loads((directory / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    require("rustc version " + channel + " " in compiler and run("rustc", "-V", cwd=directory).split()[1] == channel, "toolchain")
    require(bool(needed) == (name != "guard"), "review native linkage: " + name)
    dynamic = set()
    for key in edges:
        if pkgs[key]["source"] is None:
            for path in Path(pkgs[key]["manifest_path"]).parent.glob("src/**/*.rs"):
                dynamic.update(re.findall(r"\blib[\w.-]+\.so(?:\.\d+)*", path.read_text()))
    for lib in sorted(dynamic | set(needed) | {"rust-std"} | ({"glibc", "libgcc"} if name == "guard" else set())):
        role = "ELF NEEDED" if lib in needed else "runtime reference"
        if lib in {"rust-std", "glibc", "libgcc"}:
            role = "static runtime"
        ref = app + "/" + lib
        version = {"rust-std": channel, "glibc": "2.36-9+deb12u14", "libgcc": "12.2.0-14+deb12u1"}.get(lib)
        nodes[ref] = component(ref, lib, "library", version, role=role)
        edges[root].add(ref)
        edges[ref] = set()
    graph = document(nodes.pop(root), nodes, edges)
    return graph, dict(artifact=filename(name), lock=str(lock), target=TARGET, crates=selected,
                       resolutionOnly=sorted(resolution - edges.keys()), otherTargets=sorted(resolution - linux),
                       needed=needed, runtimeReferences=sorted(dynamic), compiler=compiler.splitlines())


def check_dialog(path, graph):
    old = json.loads(path.read_text())
    root = graph["metadata"]["component"]
    require(old["bomFormat"] == "CycloneDX" and old["specVersion"] == "1.5" and
            all(old["metadata"]["component"][k] == root[k] for k in ("name", "version")), "dialog identity")
    if "licenses" in old["metadata"]["component"] or root.get("licenses") != [{"expression": "MIT"}]:
        require(old["metadata"]["component"].get("licenses") == root["licenses"], "dialog project terms")

    historical = run("git", "rev-parse", "HEAD") in HISTORICAL and sha(path.read_bytes()) == (
        "2f928e96ad96950be2dd0710d54d485642c9feeb733af1483bb058872a9de5e5")
    if not historical:
        require("purl" not in old["metadata"]["component"], "local dialog identity")
        expected = {(p["name"], p["version"]): p.get("purl") for p in graph["components"] if "version" in p}
        for item in old["components"]:
            require(item.get("purl") == expected.get((item["name"], item["version"])), "dialog package identity")

    def rows(bom):
        return sorted((p["name"], p["version"], expression(p.get("licenses", [{}])[0].get("expression")))
                      for p in bom["components"] if "version" in p and p["name"] != "rust-std")
    require(rows(old) == rows(graph) and len(old["components"]) == len(rows(graph)), "dialog graph or terms")


def installer(commit, project, files, fetched, profiles, graphs):
    app = component("installer", "spark-shell", "application", commit, project, files["spark-shell"]["sha256"],
                    source=REPO + "/tree/" + commit)
    nodes = {}
    for path, row in files.items():
        if row["kind"] in {"asset", "installer", "notice", "documentation"} and path != "spark-shell":
            ref = "file/" + path
            nodes[ref] = component(ref, path, "file", checksum=row["sha256"], license=row["license"], role=row["kind"],
                                   **{k: row[k] for k in ("originGroup", "noticeSha256") if k in row})
    for name, graph in graphs.items():
        ref = "native/" + name
        native = graph["metadata"]["component"]
        nodes[ref] = {**native, "bom-ref": ref, "scope": "optional"}
    for group, download in fetched.items():
        for entry in download.get("files", [dict(url=download.get("source"))]):
            ref = "download/" + group + "/" + entry["url"].split("/")[-1]
            nodes[ref] = component(ref, entry["url"].split("/")[-1], "file", license=download["license"],
                                   checksum=entry.get("sha256"), role="external download", group=group,
                                   **{k: download[k] for k in ("signedTags", "minimum") if k in download})
            nodes[ref]["externalReferences"] = [dict(type="distribution", url=entry["url"])]
            if "upstream" in download:
                nodes[ref]["publisher"] = download["publisher"]
                nodes[ref]["externalReferences"].append(dict(type="documentation", url=download["upstream"]["source"]))
                nodes[ref]["properties"].append(dict(name="spark-shell:redistribution", value=download["redistribution"]))
            nodes[ref]["scope"] = "optional"
    for profile, groups in profiles.items():
        for group, names in groups.items():
            for name in names:
                ref = "host/" + profile + "/" + name
                nodes[ref] = component(ref, name, "application", role="distro managed", profile=profile)
                nodes[ref]["scope"] = "optional"
    edges = {"installer": set(nodes), **{ref: set() for ref in nodes}}
    for name in graphs:
        edges["native/" + name] = {"file/allowed-signers", f"file/component/{name}/{name}.env"}
    return document(app, nodes, edges)


def aggregate(commit, project, graphs, inputs, source):
    # A crate version can have different features, role and edges in each build.
    root = component("release", "spark-shell", "application", commit, project)
    nodes = {"migration": component("migration", MUSL, "file", checksum=inputs[MUSL]["sha256"], role="migration text"),
             "source": component("source", SOURCE, "file", checksum=source, role="source archive")}
    edges = {"release": set(nodes), "migration": set(), "source": set()}
    for name, graph in graphs.items():
        parent = graph["metadata"]["component"]
        prefix = name + "/"
        for item in [parent, *graph["components"]]:
            ref = prefix + item["bom-ref"]
            nodes[ref] = {**item, "bom-ref": ref}
        edges["release"].add(prefix + parent["bom-ref"])
        for row in graph["dependencies"]:
            edges[prefix + row["ref"]] = {prefix + child for child in row["dependsOn"]}
    for name in BINARIES:
        edges["installer/native/" + name].add(name + "/" + graphs[name]["metadata"]["component"]["bom-ref"])
    return document(root, nodes, edges)


def build(folder, output, published=None, materials=None):
    require(not run("git", "status", "--porcelain", "--untracked-files=normal"), "use a clean checkout")
    commit = run("git", "rev-parse", "HEAD")
    project = terms()
    inputs = check_inputs(folder, published)
    output.mkdir()
    archive = output / SOURCE
    run("git", "-c", "tar.umask=0002", "archive", "--format=tar", "--output=" + str(archive), commit)
    files, renders = source_inventory(archive)
    fetched, profiles = downloads(), packages()
    graphs = {}
    local = {tomllib.loads(p.read_text())["package"]["name"] for p in Path("component").glob("*/Cargo.toml")}
    reviews, registry, builds = set(REVIEWS), {}, {}
    extra = {}
    with tarfile.open(output / "spark-shell-notices-and-crates.tar", "w") as bundle:
        if materials:
            for name, data in release_materials.materials(materials):
                add(bundle, name, data)
                extra[name] = sha(data)
        else:
            reviews.add("Missing external source and notice material. Supply --materials.")
        for name in sorted(files):
            if files[name]["kind"] == "notice" or name == "CREDITS.md":
                add(bundle, name, Path(name).read_bytes())
        for name in BINARIES:
            graphs[name], builds[name] = native(name, folder, inputs, project, bundle, registry, reviews)
    resolution_only = sorted(registry.keys() - {key for b in builds.values() for key in b["crates"]})
    covered = {k.split("@")[0] for b in builds.values() for k, row in b["crates"].items() if row["distribution"] == "local"}
    require(covered == local, "missing local component")
    check_dialog(folder / DIALOG, graphs["dialog"])
    graphs["installer"] = installer(commit, project, files, fetched, profiles, graphs)
    graphs["release"] = aggregate(commit, project, graphs, inputs, digest(archive)["sha256"])
    for name, graph in graphs.items():
        write(output / ("spark-shell-" + name + ".cdx.json"), graph)
    for key, download in fetched.items():
        if download["license"] == UNKNOWN or download.get("redistribution") == "unresolved":
            reviews.add("External license: " + key)
    for kind in {v["kind"] for v in files.values() if v["license"] == UNKNOWN and v["kind"] != "notice"}:
        reviews.add("Unresolved file terms: " + kind)
    images = sorted(set(re.findall(r"^ +container: (\S+)", Path(".github/workflows/release.yml").read_text(), re.M)))
    require(images and all("@sha256:" in x for x in images), "review build containers")
    require(len(images) == 1 and images[0].endswith("@sha256:" + release_materials.IMAGE), "review native image")
    if "VOICE_NOTICE" in fetched:
        url, digest_notice = release_materials.INPUTS["ThirdPartyNotices.txt"]
        require(fetched["VOICE_NOTICE"]["files"] == [dict(url=url, sha256=digest_notice)], "notice pin mismatch")
    native_inputs = dict(layers=release_materials.LAYERS, sources=release_materials.INPUTS,
                         glibc="2.36-9+deb12u14", gcc="12.2.0-14+deb12u1", rust="1.99.1", lld="23.1.1")
    write(output / "spark-shell-rights.json", dict(commit=commit, project=project, images=images,
          nativeInputs=native_inputs, materials=extra,
          files=files, transitionRenders=renders, registry=registry, resolutionOnly=resolution_only, builds=builds, downloads=fetched, distroManaged=profiles,
          source=REPO + "/tree/" + commit, pending=sorted(reviews)))
    products = {f.name: digest(f) for f in sorted(output.iterdir())}
    write(output / "spark-shell-manifest.json", dict(commit=commit, inputs=inputs, products=products))
    return reviews


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--materials", type=Path, help="verified notices, sources and image layers")
    parser.add_argument("--published", type=Path, help="GitHub release JSON for a tagged baseline")
    parser.add_argument("--audit", action="store_true", help="report pending reviews without authorizing publication")
    args = parser.parse_args()
    os.environ["LC_ALL"] = "C"
    reviews = build(args.artifacts, args.output, args.published, args.materials)
    for reason in sorted(reviews):
        print("pending:", reason, file=sys.stderr)
    if reviews and not args.audit:
        sys.exit("Release blocked. Review spark-shell-rights.json.")


if __name__ == "__main__":
    main()
