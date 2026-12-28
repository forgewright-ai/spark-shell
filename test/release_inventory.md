# Check a release before publishing it

Run from a clean, full checkout with the release tags. Use a separate
directory for the staged files and evidence. The checker reads the six
pinned Linux executables with readelf. It never runs them. The file with
the musl name is a migration message. The installer ships as source.
The installed package list from `spark-shell sbom` describes a different
machine each time and has no role in the release inventory.

Use Linux, Git, binutils, a C compiler, Python 3.12, jsonschema 4.22 or newer
with referencing, and the Rust toolchain pinned by the components. Prepare
the Cargo cache and the official CycloneDX 1.5 schemas once. The checker
verifies the schema digests and works offline.

```sh
set -eu
for part in dialog ear wallpaper
do
    (cd "component/$part" && cargo fetch --locked)
done
mkdir ../schemas
for file in bom-1.5.schema.json spdx.schema.json jsf-0.82.schema.json
do
    curl -fsSL "https://raw.githubusercontent.com/CycloneDX/specification/1.5/schema/$file" -o "../schemas/$file"
done
python3 -I test/release_materials.py ../materials
python3 -I test/release_inventory.py ../out ../evidence --materials ../materials --audit
python3 -I test/release_inventory_test.py ../out ../evidence ../schemas
```

For a historical comparison, run the same scripts by absolute path from
a checkout of v0.244, v0.245 or v0.246. Only those exact commits can use
the original dialog inventory with its published digest and the earlier
voice installer. Verify the tag as described in the README. Put
all 14 original assets in the input directory. Pass `--published FILE` to
both commands with the unmodified JSON response from the GitHub release
endpoint for that tag. This also checks the asset names, sizes and digests.
To check the four upstream archives, give the test `--archives DIR` with
the original ZIP and tar.bz2 files named in the download inventory. The
test reads just the selected members after checking each archive digest.
The other model files have individual pins. Shallow checkouts or missing
historical tags stop the inventory. The baseline covers the 288 release
tags through v0.244. Later release headings must have matching tags.

## Check the origin records

For the two speech recognition downloads, compare each publisher URL and
digest with the corresponding upstream record. The 80 ms encoder names a
specific NGC model. The Parakeet conversion shares four documents with the
upstream model. Neither observation licenses a conversion. Both exports
stay under review for redistribution. The published voice credits and the
installer inventory distinguish the upstream terms from the downloaded
files.

The gallery records in `test/release_origins.json` use Git blob IDs from
the two named revisions of spark-shell-gallery. Compare the exact paths
and reverse the two recorded accent edits before comparing their blobs.
The five gallery-v3 imports retain the MIT notice, as do 54 drawings with
explicit MIT headers. Exhibition matches establish file identity only.

### Reproduce all 384 transitions

The reference environment used Linux x86_64 with FMA support, Python
3.12.14, NumPy 2.3.5 and GCC 14.2.0. Two builds of Pillow 13.0.0 from the
same source archive reproduce the shipped files. Use a scratch environment
with the build dependencies for Pillow and the reviewed source archive.
Set `PILLOW_SOURCE` to the archive path. From the checkout root, check
its digest and build both variants in a temporary directory.

```sh
set -eu
expected=$(jq -er .render.pillowSourceSha256 test/release_origins.json)
printf '%s  %s\n' "$expected" "$PILLOW_SOURCE" | sha256sum --check
out=$(mktemp -d)
export CC=gcc CXX=g++ LDSHARED="gcc -shared" AR=ar RANLIB=ranlib
for mode in off fast
do
    export CFLAGS="-O2 -mfma -ffp-contract=$mode"
    export CXXFLAGS="$CFLAGS"
    python3 -m pip install --no-deps --no-cache-dir --target "$out/pillow-$mode" \
        -C jpeg=disable "$PILLOW_SOURCE"
done
PYTHONPATH="$out/pillow-off" python3 lib/animation.py --out "$out/reference"
PYTHONPATH="$out/pillow-fast" python3 lib/animation.py --out "$out/redraw" \
    --piece flight gallery/theme/everforest-light.env gallery/theme/tokyonight-day.env \
    gallery/theme/solarized-light.env gallery/theme/selenized-dark.env gallery/theme/selenized-light.env
python3 -I test/release_assets.py "$out/reference" "$out/redraw"
```

The reference build matches 364 GIFs. Only the 20 flight GIFs redrawn
at commit 8cff6ab5 need the second build. The checker verifies both
render sets by digest, overlays them in memory and compares every byte
digest with the checkout. The recorded flags reproduce these bytes.
They do not identify the original build environment or grant rights to
the generator, palettes or output.

## Rebuild the packaged source offline

Check the attestation and manifest before running any code. Use the same
Rust toolchain and an isolated build environment. After preparing the
materials above, disconnect the builder from the network. The following
test builds all six programs from the two tar files in an empty Cargo home
and compares each SHA-256 with the original release. It also links the
guard again from the retained object and checks the result.

```sh
python3 -I test/release_rebuild.py ../evidence ../materials --keep ../rebuild
```

Omit `--keep` to discard scratch files. To relink with a modified library,
keep the build directory in place. Replace the library in the extracted
sysroot with a compatible build. Inspect the argument vector in
`relink.json`, then run the following from that directory. The output is
`guard-relinked`. A changed library can change the resulting digest.

```sh
python3 -I - <<'PYTHON'
import json
import subprocess
with open("relink.json") as f:
    subprocess.run(json.load(f), check=True)
PYTHON
```

The helper reads the Linux amd64 layers of the pinned Debian image as
archives. It uses their glibc 2.36-9+deb12u14 and GCC 12.2.0-14+deb12u1
link inputs and the pinned Rust toolchain's LLD. It does not start the
image. Keep the exact toolchain and image materials available for rebuilds.
Review any change of build flags, image or release targets before publishing.

## Read the evidence

- The manifest binds the input files and generated evidence to one commit.
  A second run into a fresh directory with the same checkout, tags, tools
  and inputs should give identical bytes. The manifest needs an external
  signature or attestation along with the other products.
- Six CycloneDX documents separate Cargo features and dependency edges
  by binary. Normal, build and proc-macro selection come from Cargo's
  locked target trees. This identifies inputs. Link-time optimization can
  remove code. ELF dependencies, library names found in local Rust sources
  and static runtime entries are distinct evidence. A runtime reference
  alone does not prove that a host library is present or loaded.
- The installer document lists the shipped files, external downloads and
  optional package profiles. The aggregate keeps each build's own graph.
  Local packages have no crates.io identity. The dialog-only document
  remains available under its existing name.
- The rights file lists all tracked paths, hashes, first occurrence of the
  blob on each release’s first-parent history in release order, the first
  matching version tag and available
  declarations. Origins and project declarations cannot establish title.
  A palette header is a source lead. Model card declarations and runtime
  version strings need independent review. A download is distinct from
  redistribution in an image. Each image distributor needs its own
  inventory of actual packages, versions, files, notices and sources.
- The source tar includes the checkout, lockfiles, scripts and notices.
  A second tar holds project notices, a Cargo directory source prepared from
  checksum-verified archives, the full ONNX Runtime notice, Rust library
  source and notices, glibc source and Debian runtime notices. Resolution
  inputs include other targets that Cargo consults even on Linux. The
  Windows import libraries and two libloading test DLLs are excluded.
  The ledger records each omission and the original package checksum. Keep both available alongside the binaries at no
  extra charge. Check source access from the consumer's side. Review Rust
  and native runtime inputs, including the exact static glibc build and
  relinking materials for the guard. Determine whether a particular
  distribution also needs installation information for a User Product.

## Release integration for review

Publication stays blocked while review entries or unresolved terms remain.
`--audit` only prepares evidence. It grants no clearance. Before enabling
publication, review each entry, include any missing notices, sources and
build inputs, and update the checked evidence and review list in code.
Host package versions and licenses come from the receiving distribution.

In the protected release workflow, retain every existing check. Use a
read-only job after the seven existing build jobs, before publish. Check
out the verified tag with full history and tags in a subdirectory. Fetch
the locked inputs and schemas above. Download the same seven artifacts
into a sibling directory called out. Capture the static runtime packages,
matching sources and linker inputs in the pinned build jobs. From the
checkout run the following commands with no audit override.

```sh
set -eu
python3 -I test/release_inventory.py ../out ../evidence --materials ../materials
python3 -I test/release_inventory_test.py ../out ../evidence ../schemas
python3 -I test/release_rebuild.py ../evidence ../materials
```

Upload the evidence directory as one additional artifact. Make publish
depend on that job too. Download that artifact to evidence and verify every
manifest digest against the downloaded inputs and products before signing.
Keep the existing subjects and add `out/*.sha256`, the migration file,
`out/spark-dialog.cdx.json` and `evidence/*` to the attestation. Append
`evidence/*` to the existing release command. Keep notes.md as the release
body. Verify the published asset list, source access and attestations.
