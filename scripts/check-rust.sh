#!/usr/bin/env bash
# Hardware-free checks for the entire workspace, including both phone builds.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

cargo fmt --all -- --check
cargo test --workspace --locked --all-features
cargo clippy --workspace --locked --all-targets --all-features -- -D warnings
cargo check --locked --target wasm32-unknown-unknown -p kart-phone
cargo check --locked --target wasm32-unknown-unknown -p kart-phone --all-features
