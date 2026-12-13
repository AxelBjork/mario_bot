#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ldraw_root="${LDRAW_ROOT:-${repo_root}/build/ldraw}"
archive="${ldraw_root}/complete.zip"
library="${ldraw_root}/library/ldraw"
shadow="${ldraw_root}/shadow"
archive_url="https://library.ldraw.org/library/updates/complete.zip"
shadow_repo_url="${LDRAW_SHADOW_URL:-https://github.com/RolandMelkert/LDCadShadowLibrary.git}"

mkdir -p "${ldraw_root}"

if [[ "${LDRAW_REFRESH:-0}" == "1" ]] || [[ ! -f "${archive}" ]]; then
    printf 'Downloading the official LDraw complete library...\n'
    curl --fail --location --silent --show-error "${archive_url}" --output "${archive}.tmp"
    mv "${archive}.tmp" "${archive}"
fi

if [[ "${LDRAW_REFRESH:-0}" == "1" ]] || \
   [[ ! -f "${library}/parts/t1116c01.dat" ]] || \
   [[ ! -f "${library}/parts/t1190c01.dat" ]]; then
    unzip -tq "${archive}"
    staging="$(mktemp -d "${ldraw_root}/extract.XXXXXX")"
    trap 'rm -rf "${staging}"' EXIT
    unzip -q "${archive}" -d "${staging}"

    [[ -f "${staging}/ldraw/parts/t1116c01.dat" ]]
    [[ -f "${staging}/ldraw/parts/t1190c01.dat" ]]

    rm -rf "${ldraw_root}/library"
    mkdir -p "${ldraw_root}/library"
    mv "${staging}/ldraw" "${library}"
fi

if [[ "${LDRAW_REFRESH:-0}" == "1" ]] || [[ ! -d "${shadow}/parts" ]] || [[ ! -d "${shadow}/p" ]]; then
    printf 'Installing the LDCad LDraw snap shadow library...\n'
    rm -rf "${shadow}"
    git clone --depth 1 --quiet "${shadow_repo_url}" "${shadow}"
fi

printf 'LDraw library: %s\n' "${library}"
printf 'LDCad shadow library: %s\n' "${shadow}"
printf 'BuWizz 3.0 Pro: %s\n' "${library}/parts/t1116c01.dat"
printf 'BuWizz Motor: %s\n' "${library}/parts/t1190c01.dat"
printf 'Set LDRAW_REFRESH=1 to replace both with the latest upstream libraries.\n'
