#!/usr/bin/env bash
set -euo pipefail

echo "Installation des dépendances Python"
pdm_version=2.29.4
tools="$PWD/.ruslit-work/tools"
launcher="$tools/bin/pdm"
pdm_path=$(command -v pdm || true)

if [[ -z "$pdm_path" || "$("$pdm_path" --version 2>/dev/null)" != "PDM, version $pdm_version" ]]; then
    pdm_env="$tools/pdm-$pdm_version"
    python3.12 -m venv "$pdm_env"
    "$pdm_env/bin/python" -m pip install "pdm[locked]==$pdm_version"
    pdm_path="$pdm_env/bin/pdm"
fi

if [[ "$pdm_path" != "$launcher" ]]; then
    temporary=$(mktemp "$tools/bin/.pdm.XXXXXX")
    trap 'rm -f -- "$temporary"' EXIT
    {
        printf '#!/usr/bin/env bash\n'
        printf 'export PATH=%q:"$PATH"\n' "$tools/bin"
        printf 'exec %q "$@"\n' "$pdm_path"
    } >"$temporary"
    chmod +x "$temporary"
    mv -f -- "$temporary" "$launcher"
fi

"$launcher" lock --check
"$launcher" sync --prod
