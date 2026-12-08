#!/usr/bin/env bash
set -euo pipefail

echo "Installation des dépendances Python"
pdm_version=2.29.4
tools="$PWD/.babel-quill-work/tools"
launcher="$tools/bin/pdm"
pdm_path=
while IFS= read -r candidate; do
    if [[ ! "$candidate" -ef "$launcher" &&
        "$("$candidate" --version 2>/dev/null)" == "PDM, version $pdm_version" ]]; then
        pdm_path="$candidate"
        break
    fi
done < <(type -aP pdm || true)

if [[ -z "$pdm_path" ]]; then
    pdm_env="$tools/pdm-$pdm_version"
    if [[ "$("$pdm_env/bin/python" -m pdm --version 2>/dev/null)" != "PDM, version $pdm_version" ]]; then
        python3.12 -m venv "$pdm_env"
        "$pdm_env/bin/python" -m pip install "pdm[locked]==$pdm_version"
    fi
fi

temporary=$(mktemp "$tools/bin/.pdm.XXXXXX")
trap 'rm -f -- "$temporary"' EXIT
{
    cat <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
bin_dir=$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")
export PATH="$bin_dir:$PATH"
EOF
    if [[ -n "$pdm_path" ]]; then
        printf 'exec %q "$@"\n' "$pdm_path"
    else
        printf 'exec "$bin_dir/../pdm-%s/bin/python" -m pdm "$@"\n' "$pdm_version"
    fi
} >"$temporary"
chmod 755 "$temporary"
mv -f -- "$temporary" "$launcher"

"$launcher" lock --check
"$launcher" sync --prod
