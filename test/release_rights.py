"""Release inputs outside Cargo. Read source and archives without executing them."""
import hashlib
import json
import re
import subprocess
import tarfile
from pathlib import Path

UNKNOWN = "NOASSERTION"
BASE = "a4052fc52eaa2dea29c34538f3b7fe5d8ac617c4"
GALLERY = "4a6f830afb3d1875bdf90af68f6b8ff3a2a27801"
MIT = "e6b7a3679efbc0203c6797f50a39a1f4e2d52fbeb5a68e7b2961c4a66aed987d"
GPL = "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"
FONT = "0e84e5f7dd6f05e74a00f2fb828ca43e489d954f5509ff0fa439ea18c0d35fe9"


SHERPA = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
ORT = "2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*args, cwd="."):
    return subprocess.check_output(args, cwd=cwd, text=True, encoding="utf-8").strip()


def terms():
    if sha(Path("LICENSE").read_bytes()) == MIT:
        return "MIT"
    for path, digest in [("LICENSE", GPL), ("LICENSES/MIT.txt", MIT), ("LICENSES/Monaspace.txt", FONT),
                         ("LICENSES/sherpa-onnx.txt", SHERPA), ("LICENSES/onnxruntime.txt", ORT)]:
        require(sha(Path(path).read_bytes()) == digest, "check the notice in " + path)
    for name in ["README.md", "NOTICE", "CREDITS.md", "src/system.sh"]:
        require("GPL-3.0-only" in Path(name).read_text(), "missing project terms in " + name)
    return "GPL-3.0-only"


def tree(ref):
    return {line.split("\t")[1]: line.split()[2] for line in run("git", "ls-tree", "-r", ref).splitlines()}


def release_history():
    require(run("git", "rev-parse", "--is-shallow-repository") == "false", "shallow checkout: fetch complete history")
    # All 288 annotated release names and peeled commits through v0.244.
    # A complete clone with just the latest tag is still insufficient.
    tags = run("git", "tag", "--merged", "HEAD", "-l", "v[0-9]*", "--sort=version:refname",
               "--format=%(refname:short) %(*objectname)").splitlines()
    names = [row.split()[0] for row in tags]
    require("v0.244" in names, "missing baseline release")
    end = names.index("v0.244") + 1
    require(sha(("\n".join(tags[:end]) + "\n").encode()) ==
            "9c19b7151a69e2e5ccf6384aca3761fbabc861f750bef561c6281fea81f9c1d3", "incomplete release tags")
    newer = Path("CHANGELOG.md").read_text().split("## v0.244\n", 1)[0]
    require(re.findall(r"^## (v[0-9.]+)$", newer, re.M) == names[end:][::-1], "check newer release tags")
    return names


def origins():
    # First occurrence of these bytes on main, independent of later renames.
    # Walk actual tagged trees so a short-lived change between tags gets no release.
    versions = release_history()
    commits, releases = {}, {}
    history = run("git", "log", "--first-parent", "--diff-merges=first-parent", "--reverse",
                  "--no-renames", "--raw", "--no-abbrev", "--format=%H")
    for line in history.splitlines():
        if line.startswith(":"):
            commits.setdefault(line.split()[3], commit)
        elif line:
            commit = line
    for version in versions:
        for blob in tree(version).values():
            releases.setdefault(blob, version)
    return commits, releases


def source_inventory(archive):
    files = tree("HEAD")
    base = tree(BASE)
    commits, releases = origins()
    result = {}
    with tarfile.open(archive) as src:
        for item in src:
            if item.isdir():
                continue
            path = item.name
            require(item.isfile() and path in files and path not in result, "unexpected source " + path)
            data = src.extractfile(item).read()
            require(data == Path(path).read_bytes(), "source differs from tree: " + path)
            blob = files[path]
            row = dict(sha256=sha(data), blob=blob, firstCommit=commits[blob],
                       firstRelease=releases.get(blob), license=UNKNOWN, kind="source")
            if path.startswith(("asset/", "gallery/")):
                row["kind"] = "asset"
                if path.startswith("gallery/theme/"):
                    row["upstreamClaim"] = data.splitlines()[0].decode()
                elif path.startswith(("gallery/core/harbor/", "gallery/core/meadowlark/", "gallery/core/nightswim/")):
                    row["relatedSource"] = "https://github.com/forgewright-ai/spark-shell-gallery/tree/" + GALLERY
                    if path[13:] in {"harbor/look.env", "harbor/palette.env", "meadowlark/look.env",
                                     "nightswim/look.env", "nightswim/nightswim.png"} and base.get(path) == blob:
                        row.update(upstreamPath="themes/" + path[13:], license="MIT")
                elif b"(MIT, the repository's license)" in data[:256]:
                    row.update(license="MIT", evidence="file header")
            elif path.startswith("LICENSE") or path == "NOTICE":
                row["kind"] = "notice"
            elif path.endswith(".md"):
                row["kind"] = "documentation"
            elif path.startswith(("test/", ".github/", ".githooks/")) or "/tests/" in path:
                row["kind"] = "development"
            elif path.startswith(("lib/", "src/", "template/", "lang/", "distro/")) or path in {
                    "spark-shell", "allowed-signers"} or re.fullmatch(r"component/([a-z]+)/\1\.env", path):
                row["kind"] = "installer"
            if path == "lib/motion_orbit.py" and b"(MIT," in data[:256]:
                row.update(license="MIT", evidence="file header")
            if base.get(path) == blob:
                row["priorTree"] = "v0.244"
                if row["kind"] in ("installer", "source", "development") and path != "lib/motion_orbit.py":
                    row.update(license="MIT", evidence="v0.244 project declaration")
            result[path] = row
    require(files.keys() == result.keys(), "incomplete source archive")
    return result


def packages():
    profiles = {}
    for f in sorted(Path("distro").glob("*.env")):
        profiles[f.stem] = {k: v.split() for k, v in re.findall(r"^(PKG_\w+)=(.*)$", f.read_text(), re.M)}
    profiles["brew"] = {"brew": re.findall(r'^brew "([^"]+)"', Path("distro/brewfile").read_text(), re.M)}
    return profiles


def downloads():
    # Evidence is bound to a particular input. A new pin needs its own review.
    result = {}
    evidence = json.loads(Path(__file__).with_name("release_downloads.json").read_text())
    for path in sorted(Path("src").glob("*.sh")):
        text = path.read_text()
        for key, url in re.findall(r"^(\w+)_URL=\$\{[^}]*:-(https://[^}]+)\}", text, re.M):
            if key == "DIALOG":  # The project's own release binaries.
                continue
            if key == "GALLERY":
                for family in ("gallery", "exhibition"):
                    installer = Path("src", family + ".sh")
                    floor = re.search("^" + family.upper() + r"_FIRST=(\d+)", installer.read_text(), re.M)
                    result[family.upper()] = dict(source=url, revision="selected at install",
                                                  signedTags=family + "-v*", minimum=int(floor[1]),
                                                  signers="allowed-signers", installer=str(installer), license=UNKNOWN)
                continue
            match = re.search(r"^" + key + r"_SHA256=('.*?'|[a-f0-9]{64})", text, re.M)
            require(match, "missing download pin for " + key)
            members = []
            for token in match[1].strip("'").split():
                name, _, digest = token.rpartition(":")
                require(re.fullmatch("[a-f0-9]{64}", digest), key + " pin")
                members.append(dict(url=url + name, sha256=digest))
            row = dict(files=members, installer=str(path), license=UNKNOWN)
            if key == "VOICE_NOTICE":
                row.update(release="v1.28.2", purpose="ONNX Runtime third-party notices")
            elif "/resolve/" in url:
                row["revision"] = url.split("/resolve/")[1].split("/")[0]
            else:
                row["release"] = url.split("/download/")[1].split("/")[0]
            if key == "NEON" and members[0]["sha256"] == "ab66d71be751495f679727332a3345597943bd4d7beebca03f5cde04bf994de7":
                row.update(license="OFL-1.1", notice="https://github.com/githubnext/monaspace/blob/v1.400/LICENSE",
                           noticeSha256=FONT, faces=["Neon", "Argon", "Xenon", "Radon", "Krypton"],
                           styles=re.search(r"^NEON_STYLES='(.*?)'", text, re.M)[1].split())
            if key == "SEMANTIC" and row.get("revision") == "6ea3e3a309d12a4779cfda98b8c19800d2d5da71":
                row.update(cardDeclaration="Apache-2.0",
                           baseCard="https://huggingface.co/google/embeddinggemma-2/resolve/f9972ac22e696a105c482202646979e33e4b5a1e/README.md",
                           baseCardSha256="2c058c304c68221f1de80979594036eff3972b2bce686bb7b0f43621a6b0b011",
                           card=url.rsplit("/", 1)[0] + "/README.md",
                           cardSha256="319bbb434d2abe8f54f8571fa1e90973aa3cde85ab260312b7b7f8e3d9da02f5")
            if key in {"VOICE_MODEL", "VOICE_RUNTIME", "VOICE_PUNCT"}:
                row["installed"] = re.search(r'^ +voice_unpack "\$TMP/' + key[6:].lower()
                                             + r'\.tar.bz2" "[^"]+" (.*?) &&', text, re.M)[1].split()
            if key == "VOICE_RUNTIME" and row["release"] == "v2.0.1":
                row.update(projectDeclaration="Apache-2.0",
                           notice="https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.1/LICENSE",
                           noticeSha256=SHERPA,
                           onnxRuntime=dict(versionString="1.28.2", projectDeclaration="MIT",
                                            notice="https://github.com/microsoft/onnxruntime/blob/v1.28.2/LICENSE",
                                            noticeSha256=ORT, additional="ThirdPartyNotices.txt",
                                            additionalSha256="0e07b95f3a8d6230037707c5c4a2b554d12c4cb67369669ac255635528ffcee2"))
            if key in evidence:
                require(evidence[key]["archive"] == members[0]["sha256"], "refresh installed inventory: " + key)
                installed = evidence[key]["installed"]
                names = row.get("installed") or [f"Monaspace{face}-{style}.otf" for face in row["faces"] for style in row["styles"]]
                require(sorted(Path(p).name for p in installed) == sorted(names), "installer selection: " + key)
                row["installed"] = installed
            result[key] = row
    require(set(evidence) == {"NEON", "VOICE_RUNTIME", "VOICE_MODEL", "VOICE_PUNCT"}, "incomplete archive evidence")
    expected = {"GALLERY", "EXHIBITION", "NEON", "VOICE_RUNTIME", "VOICE_MODEL", "VOICE_PUNCT",
                "VOICE_REWRITE", "SEMANTIC"}
    if run("git", "rev-parse", "HEAD") != BASE:
        expected.add("VOICE_NOTICE")
    require(set(result) == expected, "review the installer downloads")
    return result
