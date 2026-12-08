#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -sm)" != 'Linux x86_64' ]]; then
    echo "L’installation automatique est prévue pour Ubuntu 24.04 x86-64." >&2
    exit 1
fi
# shellcheck source=/dev/null
source /etc/os-release
if [[ "$ID" != ubuntu || "$VERSION_ID" != 24.04 ]]; then
    echo "L’installation automatique est prévue pour Ubuntu 24.04 x86-64." >&2
    exit 1
fi

echo "Vérification des dépendances système"
packages=()
if ! python3.12 -c 'import ensurepip' >/dev/null 2>&1; then
    packages+=(python3.12 python3.12-venv)
fi
if [[ "$1" == full ]]; then
    if ! command -v curl >/dev/null; then
        packages+=(ca-certificates curl)
    fi
    if ! java -version >/dev/null 2>&1; then
        packages+=(default-jre-headless)
    fi
    if ! tesseract --list-langs 2>/dev/null | grep -Fx rus >/dev/null; then
        packages+=(tesseract-ocr tesseract-ocr-rus)
    fi
    if ! dpkg-query -W -f='${db:Status-Status}\n' libgomp1 2>/dev/null | grep -Fx installed >/dev/null; then
        packages+=(libgomp1)
    fi
fi

if ((${#packages[@]})); then
    echo "Paquets Ubuntu à installer — ${packages[*]}"
    apt=(apt-get)
    if ((EUID != 0)); then
        apt=(sudo apt-get)
    fi
    "${apt[@]}" update
    "${apt[@]}" install -y --no-install-recommends "${packages[@]}"
fi

if [[ "$1" == full ]]; then
    tesseract --list-langs 2>/dev/null | grep -Fx rus >/dev/null
fi
