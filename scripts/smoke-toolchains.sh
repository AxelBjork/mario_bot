#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

scripts/check-rust.sh
debug="${CARGO_TARGET_DIR:-target}/debug"
cargo build --workspace --locked

smoke_dir="$(mktemp -d)"
trap 'rm -rf "$smoke_dir"' EXIT

echo "Building OpenCV and phone app for the browser..."
scripts/build-web.sh

python3 scripts/smoke-native.py "$debug/kart-server" "$smoke_dir/tag.bmp"
node scripts/smoke-wasm.mjs "$smoke_dir/tag.bmp"
node scripts/smoke-motor.mjs
node scripts/smoke-camera.mjs
node scripts/smoke-moving.mjs

echo "Testing and running the hardware-free cart simulation..."
python3 scripts/smoke-sim.py "$debug/kart-sim"
"${BLE_PYTHON:-python3}" scripts/smoke-ble.py "$debug/kart-ble"

echo "All available toolchain smoke checks passed."
