"""Verified upstream notices, guard link inputs and runtime sources for release review."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tarfile
import urllib.request

DEBIAN = "https://deb.debian.org/debian/pool/main/g/glibc/"
LAYERS = ("3c5439d0ae62993af4cc4e21b8c777297e81bc40e200d4633c85a3e0f977a3bc",
          "f0b02f8b5703ae1559ae8f9c0f5d7426035c9deff786791a83b9f4b4354cb089")
IMAGE = "24707e70a4f1e23d9a7b25202ec43126d28a52294b96aad5c670df1fd1f1d400"
INPUTS = {
    "ThirdPartyNotices.txt": ("https://raw.githubusercontent.com/microsoft/onnxruntime/v1.28.2/ThirdPartyNotices.txt",
                              "0e07b95f3a8d6230037707c5c4a2b554d12c4cb67369669ac255635528ffcee2"),
    "rust-src-1.99.1.tar.xz": ("https://static.rust-lang.org/dist/2026-10-15/rust-src-1.99.1.tar.xz",
                               "e485a88c45db546b73571df7bebfcb4454ba4fb552c492e25fc5b00eeb5bf22d"),
    "glibc_2.36-9+deb12u14.dsc": (DEBIAN + "glibc_2.36-9+deb12u14.dsc",
                                "cfe1f0b8dc1fa211ce5a45b3725cc38b29f88667f1140ebdca6de35cf9c6f1fd"),
    "glibc_2.36.orig.tar.xz": (DEBIAN + "glibc_2.36.orig.tar.xz",
                              "a543c02070d46ccaf866957efd13f10c924daa74c86a90a0254db09a92a708ee"),
    "glibc_2.36-9+deb12u14.debian.tar.xz": (DEBIAN + "glibc_2.36-9+deb12u14.debian.tar.xz",
                                           "cf4ac9cd98185452cae3ef34e2e4ee12753e3d93fd0c62c61396d4a47eec902f"),
}
BLOBS = {d + ".tgz": ("https://mirror.gcr.io/v2/library/rust/blobs/sha256:" + d, d) for d in LAYERS}
LIB = "usr/lib/x86_64-linux-gnu/"
GCC = "usr/lib/gcc/x86_64-linux-gnu/12/"
COPYRIGHT = ["usr/share/doc/" + p + "/copyright" for p in ("gcc-12-base", "libc6", "libc6-dev")]


def check(folder, fetch=False):
    for name, (url, expected) in {**INPUTS, **BLOBS}.items():
        path = folder / name
        if fetch and not path.exists():
            partial = folder / (name + ".part")
            urllib.request.urlretrieve(url, partial)
            with partial.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                    raise ValueError("wrong download: " + name)
            partial.replace(path)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("wrong release material: " + name)


def system_files(folder, sysroot=None):
    # Never run the image. Read regular files for notices and optionally a link-only sysroot.
    check(folder)
    notices = {}
    for name in BLOBS:
        with tarfile.open(folder / name, "r|gz") as layer:
            for item in layer:
                if not item.isfile():
                    continue
                if item.name in COPYRIGHT:
                    notices[item.name] = layer.extractfile(item).read()
                elif sysroot and item.name.startswith((LIB, GCC)) and re.search(r"\.(?:a|o|so(?:\.\d+)*)$", item.name):
                    layer.extract(item, sysroot, filter="data")
    if set(notices) != set(COPYRIGHT):
        raise ValueError("incomplete image notices")
    if sysroot:
        (sysroot / "lib").symlink_to("usr/lib")
        (sysroot / "lib64").mkdir()
        (sysroot / "lib64/ld-linux-x86-64.so.2").symlink_to("../" + LIB + "ld-linux-x86-64.so.2")
    return notices


def materials(folder):
    docs = Path(subprocess.check_output(["rustc", "--print", "sysroot"], text=True).strip()) / "share/doc/rust"
    for path in [docs / "COPYRIGHT-library.html", *sorted((docs / "licenses").glob("*.txt"))]:
        yield "notices/rust/" + str(path.relative_to(docs)), path.read_bytes()
    for name, data in sorted(system_files(folder).items()):
        yield "notices/debian/" + name, data
    for name in INPUTS:
        prefix = "notices/onnxruntime/" if name == "ThirdPartyNotices.txt" else "sources/"
        yield prefix + name, (folder / name).read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(exist_ok=True)
    check(args.folder, fetch=True)
