"""Rebuild from the two verified archives with a new Cargo home and no registry access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_materials import GCC, LIB, system_files


def rebuild(evidence, materials, work):
    manifest = json.loads((evidence / "spark-shell-manifest.json").read_text())
    for name in ("spark-shell-source.tar", "spark-shell-notices-and-crates.tar"):
        path = evidence / name
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != manifest["products"][name]["sha256"]:
                raise ValueError(name)
        with tarfile.open(path) as archive:
            archive.extractall(work / ("source" if name.endswith("-source.tar") else "bundle"), filter="data")
    home = work / "cargo"
    # Match the paths remapped by the release scripts, even with a directory source.
    vendor = home / "registry/src/index.crates.io-1949cf8c6b5b557f"
    vendor.parent.mkdir(parents=True)
    (work / "bundle/vendor").rename(vendor)
    (home / "config.toml").write_text('[source.crates-io]\nreplace-with="local"\n[source.local]\ndirectory=' +
                                      json.dumps(str(vendor)) + '\n[net]\noffline=true\n')
    system_files(materials, work / "sysroot")
    linker = work / "link-cc"
    linker.write_text("""#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
work = Path(os.environ["BUILD"])
gcc, lib = os.environ["GCC_DIR"], os.environ["LIB_DIR"]
cmd = ["cc"]
if any("spark_" in a and a.endswith(".rcgu.o") for a in args):
    cmd.extend(["--sysroot=" + str(work / "sysroot"), "-B" + gcc, "-B" + lib, "-L" + gcc, "-L" + lib])
if any("spark_guard" in a and a.endswith(".rcgu.o") for a in args):
    copy = args.copy()
    for i, arg in enumerate(args):
        if arg.endswith(".o"):
            obj = work / ("guard-%d.o" % i)
            shutil.copyfile(arg, obj)
            copy[i] = str(obj)
    copy[copy.index("-o") + 1] = str(work / "guard-relinked")
    (work / "relink.json").write_text(json.dumps(cmd + copy))
os.execvp("cc", cmd + args)
""")
    linker.chmod(0o700)
    env = dict(os.environ, CARGO_NET_OFFLINE="true", CARGO_HOME=str(home), CARGO_TARGET_DIR=str(work / "target"),
               CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=str(linker), BUILD=str(work),
               GCC_DIR=str(work / "sysroot" / GCC) + "/", LIB_DIR=str(work / "sysroot" / LIB) + "/")
    for part in ("guard", "ear", "dialog", "bar", "wallpaper", "winpad"):
        result = subprocess.check_output(["sh", f"test/{part}_build.sh"], cwd=work / "source", env=env, text=True)
        want = manifest["inputs"][f"spark-{part}-x86_64-linux-gnu"]["sha256"]
        if result.split()[0] != want:
            raise ValueError(f"{part} build differs: {result}")
        print("matched", part, want, flush=True)
        if part == "guard":
            subprocess.run(json.loads((work / "relink.json").read_text()), check=True, env=env, cwd=work)
            if hashlib.sha256((work / "guard-relinked").read_bytes()).hexdigest() != want:
                raise ValueError("guard relink differs")
            print("matched guard relink", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("materials", type=Path)
    parser.add_argument("--keep", type=Path, help="new directory for objects, link command and editable sysroot")
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir()
        rebuild(args.evidence, args.materials, args.keep.resolve())
    else:
        with tempfile.TemporaryDirectory() as directory:
            rebuild(args.evidence, args.materials, Path(directory))
