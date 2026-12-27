# Check a release before publishing it

Run from a clean, full checkout with the release tags. Use a separate
directory for the staged files and evidence. The checker reads the six
pinned Linux executables with readelf. It never runs them. The file with
the musl name is a migration message. The installer ships as source.
The installed package list from `spark-shell sbom` describes a different
machine each time and has no role in the release inventory.

Use Linux, Git, binutils, Python 3.11 or newer, jsonschema 4.22 or newer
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
python3 -I test/release_inventory.py ../out ../evidence --audit
python3 -I test/release_inventory_test.py ../out ../evidence ../schemas
```

For a historical comparison, run the same scripts by absolute path from
the checkout of v0.244. Verify the tag as described in the README. Put
all 14 original assets in the input directory. Pass `--published FILE` to
both commands with the unmodified JSON response from the GitHub release
endpoint for that tag. This also checks the asset names, sizes and digests.
To check the four upstream archives, give the test `--archives DIR` with
the original ZIP and tar.bz2 files named in the download inventory. The
test reads just the selected members after checking each archive digest.
The other model files have individual pins.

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
  blob on first-parent history, first matching version tag and available
  declarations. Origins and project declarations cannot establish title.
  A palette header is a source lead. Model card declarations and runtime
  version strings need independent review. A download is distinct from
  redistribution in an image. Each image distributor needs its own
  inventory of actual packages, versions, files, notices and sources.
- The source tar includes the checkout, lockfiles, scripts and notices.
  A second tar holds project notices, checksum-verified Cargo archives and
  their notice files. Keep both available alongside the binaries at no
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
python3 -I test/release_inventory.py ../out ../evidence
python3 -I test/release_inventory_test.py ../out ../evidence ../schemas
```

Upload the evidence directory as one additional artifact. Make publish
depend on that job too. Download that artifact to evidence and verify every
manifest digest against the downloaded inputs and products before signing.
Keep the existing subjects and add `out/*.sha256`, the migration file,
`out/spark-dialog.cdx.json` and `evidence/*` to the attestation. Append
`evidence/*` to the existing release command. Keep notes.md as the release
body. Verify the published asset list, source access and attestations.
