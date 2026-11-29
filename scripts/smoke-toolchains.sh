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

echo "Testing and running the hardware-free cart simulation..."
cargo test --locked -p kart-sim
cargo run --locked -p kart-sim -- --output-dir "$smoke_dir/demo"
python3 -c 'import json,sys,xml.etree.ElementTree as E; assert json.load(open(sys.argv[1]))["status"] == "completed"; E.parse(sys.argv[2])' \
    "$smoke_dir/demo/result.json" "$smoke_dir/demo/result.svg"

echo "All available toolchain smoke checks passed."
