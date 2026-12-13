#!/usr/bin/env bash
set -Eeuo pipefail

RUST_VERSION=1.100.1
WASM_BINDGEN_VERSION=0.2.105
EMSDK_VERSION=3.1.64
MARIO_EMSDK="${MARIO_EMSDK:-$HOME/.local/share/mario-bot/emsdk}"
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ "$(id -u)" -eq 0 ]]; then
    APT=(apt-get)
elif command -v sudo >/dev/null 2>&1; then
    APT=(sudo apt-get)
else
    echo "Run as root or install sudo to add the system packages." >&2
    exit 1
fi

echo "Installing system build dependencies..."
"${APT[@]}" update
"${APT[@]}" install -y --no-install-recommends \
    bash build-essential ca-certificates clang cmake curl git libclang-dev \
    dbus-daemon libdbus-1-dev python3-dbus python3-gi \
    libopencv-dev libopencv-contrib-dev ninja-build openssl pkg-config python3 \
    tar xz-utils

if ! command -v rustup >/dev/null 2>&1; then
    rustup_installer="$(mktemp)"
    trap 'rm -f "$rustup_installer"' EXIT
    curl --proto '=https' -fsSL https://sh.rustup.rs -o "$rustup_installer"
    sh "$rustup_installer" -y --profile minimal --default-toolchain "$RUST_VERSION"
fi

if [[ -f "$HOME/.cargo/env" ]]; then
    # shellcheck source=/dev/null
    source "$HOME/.cargo/env"
fi

echo "Installing Rust ${RUST_VERSION} and project components..."
rustup toolchain install "$RUST_VERSION" --profile minimal \
    --target wasm32-unknown-unknown --component rustfmt --component clippy

if ! command -v wasm-bindgen >/dev/null 2>&1 || \
    [[ "$(wasm-bindgen --version 2>/dev/null || true)" != "wasm-bindgen ${WASM_BINDGEN_VERSION}" ]]; then
    echo "Installing wasm-bindgen-cli ${WASM_BINDGEN_VERSION}..."
    cargo +"$RUST_VERSION" install --locked wasm-bindgen-cli --version "$WASM_BINDGEN_VERSION" --force
fi

if [[ ! -x "$MARIO_EMSDK/emsdk" ]]; then
    mkdir -p "$(dirname "$MARIO_EMSDK")"
    if [[ -e "$MARIO_EMSDK" ]]; then
        echo "emsdk path exists but has no executable installer: $MARIO_EMSDK" >&2
        exit 1
    fi
    git clone https://github.com/emscripten-core/emsdk.git "$MARIO_EMSDK"
fi

echo "Installing and activating emsdk ${EMSDK_VERSION}..."
"$MARIO_EMSDK/emsdk" install "$EMSDK_VERSION"
"$MARIO_EMSDK/emsdk" activate "$EMSDK_VERSION"

OPENCV_VERSION="$(pkg-config --modversion opencv4)"
if [[ "$OPENCV_VERSION" != "4.5.4" ]]; then
    echo "Expected OpenCV 4.5.4, found ${OPENCV_VERSION}." >&2
    exit 1
fi

WASM_BINDGEN_ACTUAL="$(wasm-bindgen --version)"
if [[ "$WASM_BINDGEN_ACTUAL" != "wasm-bindgen ${WASM_BINDGEN_VERSION}" ]]; then
    echo "Expected wasm-bindgen ${WASM_BINDGEN_VERSION}, found ${WASM_BINDGEN_ACTUAL}." >&2
    exit 1
fi

EMCC_VERSION="$(bash -c 'source "$1/emsdk_env.sh" >/dev/null && emcc --version' _ "$MARIO_EMSDK")"
if [[ "$EMCC_VERSION" != *"3.1.64"* ]]; then
    echo "Expected emsdk 3.1.64, but emcc reported: ${EMCC_VERSION}" >&2
    exit 1
fi

echo
echo "Development environment is ready."
echo "Rust: $(rustc --version)"
echo "wasm-bindgen: $WASM_BINDGEN_ACTUAL"
echo "OpenCV: $OPENCV_VERSION"
echo "emsdk: $MARIO_EMSDK (${EMSDK_VERSION})"
echo "scripts/build-web.sh activates emsdk automatically when building the web app."
