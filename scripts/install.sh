#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
Usage : ./scripts/install.sh [--demo | --cpu] [--model both|1.8b|7b]

Installe Babel Quill sur Ubuntu 24.04 x86-64.
Par défaut, installe les outils d’OCR et d’export, llama.cpp et les deux
modèles Hy-MT3 (environ 6,5 Go de poids).

  --demo         Installe seulement le nécessaire pour créer l’EPUB de démo.
  --cpu          Installe llama.cpp pour le CPU, même si un GPU est visible.
  --model 1.8b   Télécharge uniquement les poids du 1.8B (environ 1,35 Go).
  --model 7b     Télécharge uniquement les poids du 7B (environ 5,15 Go).
EOF
}

mode=full
backend=auto
model=both
while (($#)); do
    case "$1" in
        --demo) mode=demo ;;
        --cpu) backend=cpu ;;
        --model)
            model=${2:-}
            case "$model" in
                both|1.8b|7b) ;;
                *) usage >&2; exit 2 ;;
            esac
            shift
            ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done
if [[ "$mode" == demo && ( "$backend" == cpu || "$model" != both ) ]]; then
    usage >&2
    exit 2
fi

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
if [[ -d .ruslit-work && ! -e .babel-quill-work && ! -L .babel-quill-work ]]; then
    ln -sT -- .ruslit-work .babel-quill-work || [[ .babel-quill-work -ef .ruslit-work ]]
fi
mkdir -p .babel-quill-work/tools/bin
exec 9>.babel-quill-work/install.lock
if ! flock -n 9; then
    echo "Une installation Babel Quill est déjà en cours." >&2
    exit 1
fi
export PATH="$PWD/.babel-quill-work/tools/bin:$PATH"

bash scripts/install-system.sh "$mode"
bash scripts/install-python.sh
pdm=.babel-quill-work/tools/bin/pdm

if [[ "$mode" == full ]]; then
    "$pdm" run python -m babel_quill.installation epubcheck
    "$pdm" run python -m babel_quill.installation translation "$backend" "$model"
fi

echo
echo "Installation terminée. Pour créer l’EPUB de démonstration :"
echo "  $pdm run python examples/demo.py"
