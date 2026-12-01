#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

echo "Building native Rust server with system OpenCV..."
cargo build --locked -p kart-server

smoke_dir="$(mktemp -d)"
trap 'rm -rf "$smoke_dir"' EXIT

echo "Building OpenCV and phone app for the browser..."
scripts/build-web.sh

python3 scripts/smoke-native.py target/debug/kart-server "$smoke_dir/tag.bmp"
node scripts/smoke-wasm.mjs "$smoke_dir/tag.bmp"
node scripts/smoke-camera.mjs

echo "Testing and running the hardware-free cart simulation..."
cargo test --locked -p kart-sim
cargo build --locked -p kart-sim
python3 scripts/smoke-sim.py target/debug/kart-sim

echo "All available toolchain smoke checks passed."
