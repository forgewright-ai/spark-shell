#!/bin/sh
# test/deny.sh MANIFEST -- cargo-deny on one component's lock: advisories, licences, no network crate, as deny.toml says.
# The release binary of cargo-deny, its sha256 checked before it runs, in place of its GitHub action: the action
# builds its own image FROM Docker Hub's alpine, and Docker Hub refused GitHub's anonymous pulls on 2026-12-16
# (every deny job red with nothing of ours at fault). Logged at info, so a stall names what it fetches (#306).
# Each run downloads into a folder of its own and checks what it runs: nothing left from another run is trusted.
set -eu
v=0.22.2
sum=9f831cfb5d03a5093c0810091a7bd3b5e4724a1288cbe5718d8ce8cef2590adf   # cargo-deny-0.22.2-x86_64-unknown-linux-musl.tar.gz
m=${1:?the Cargo.toml of a component}
d=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/cargo-deny.XXXXXX")
trap 'rm -rf "$d"' EXIT
curl -sSfL --retry 3 -o "$d/cd.tgz" "https://github.com/EmbarkStudios/cargo-deny/releases/download/$v/cargo-deny-$v-x86_64-unknown-linux-musl.tar.gz"
echo "$sum  $d/cd.tgz" | sha256sum -c - >/dev/null || { echo "deny: cargo-deny $v is not the release its sha256 names" >&2; exit 1; }
tar -xzf "$d/cd.tgz" -C "$d" --strip-components=1
"$d/cargo-deny" --log-level info --manifest-path "$m" --all-features check
