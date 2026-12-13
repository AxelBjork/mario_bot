#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ "${REUSE_VISION_WASM:-0}" = 1 ]; then
    test -s web/vision.js && test -s web/vision.wasm || {
        echo "REUSE_VISION_WASM needs an existing OpenCV browser build" >&2
        exit 1
    }
elif [ -f "${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}/emsdk_env.sh" ]; then
    # The SDK activation script assumes Bash.
    bash -c '. "$1/emsdk_env.sh" && scripts/build-vision.sh' sh "${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}"
else
    scripts/build-vision.sh
fi
cargo build --locked --release -p kart-phone --target wasm32-unknown-unknown
wasm-bindgen --target web --out-dir web/pkg "${CARGO_TARGET_DIR:-target}/wasm32-unknown-unknown/release/kart_phone.wasm"
cargo build --locked --release -p kart-phone --features synthetic-camera --target wasm32-unknown-unknown
wasm-bindgen --target web --out-dir web/sim-pkg "${CARGO_TARGET_DIR:-target}/wasm32-unknown-unknown/release/kart_phone.wasm"
