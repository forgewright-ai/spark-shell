#!/bin/sh
# The memory guard's release build, the one CI's guard job and release.yml
# both run, in the pad's pinned Debian 12 image (glibc 2.36): the toolchain
# component/guard/rust-toolchain.toml pins, the locked crates, every path
# remapped, no build id, so the same tree builds the same bytes. It links
# glibc in (crt-static) and loads nothing: the guard locks its memory, and
# with no library to map the whole of it stays under a megabyte. Prints the
# binary's sha256 and its path.
set -eu
cd "$(dirname "$0")/../component/guard"
target=x86_64-unknown-linux-gnu
export CARGO_INCREMENTAL=0
RUSTFLAGS="--remap-path-prefix=$(cd .. && pwd)=/build/component --remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}=/cargo --remap-path-prefix=${RUSTUP_HOME:-$HOME/.rustup}=/rustup -C link-arg=-Wl,--build-id=none -C target-feature=+crt-static"
export RUSTFLAGS
cargo build --release --locked --target "$target" --bin spark-guard >&2
bin=${CARGO_TARGET_DIR:-../target}/$target/release/spark-guard
printf '%s %s\n' "$(sha256sum "$bin" | cut -d' ' -f1)" "$bin"
