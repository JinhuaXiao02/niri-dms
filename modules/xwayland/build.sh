#!/usr/bin/env bash
# Build a pinned upstream tree as the desktop user. No program in /usr is replaced.
set -euo pipefail
umask 077
(( EUID != 0 && $# == 1 )) || exit 2
module=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -m -- "$1")
cd "$module/../.."
. ./core/resources.sh
cache=${XDG_CACHE_HOME:-$HOME/.cache}
mkdir -p "$cache"
work=$(mktemp -d "$cache/niriflow-xw.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$work"
download_verified xwayland-source source.tar.gz
tar -xzf source.tar.gz --strip-components=1
patch --batch --fuzz=0 -p1 <"$module/titlebar.patch"
cp "$module/theme.rs" src/theme.rs
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4} CARGO_TARGET_DIR="$work/target"
cargo build --release --locked
if [[ ${NIRIFLOW_TEST_XWAYLAND:-0} == 1 ]]; then
    cargo test --release --locked --lib theme::tests
fi
target/release/xwayland-satellite :0 --test-listenfd-support
install -m700 target/release/xwayland-satellite "$out"
