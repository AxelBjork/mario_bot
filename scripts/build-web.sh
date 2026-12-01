#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -f "${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}/emsdk_env.sh" ]; then
    # The SDK activation script assumes Bash.
    bash -c '. "$1/emsdk_env.sh" && scripts/build-vision.sh' sh "${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}"
else
    scripts/build-vision.sh
fi
cargo build --locked --release -p kart-phone --target wasm32-unknown-unknown
wasm-bindgen --target web --out-dir web/pkg target/wasm32-unknown-unknown/release/kart_phone.wasm
cargo build --locked --release -p kart-phone --features synthetic-camera --target wasm32-unknown-unknown
wasm-bindgen --target web --out-dir web/sim-pkg target/wasm32-unknown-unknown/release/kart_phone.wasm
