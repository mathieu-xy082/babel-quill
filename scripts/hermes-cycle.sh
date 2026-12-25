#!/usr/bin/env bash
set -euo pipefail

repo=mathieu-xy082/babel-quill
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
export GIT_TERMINAL_PROMPT=0 GH_PROMPT_DISABLED=1

case "$(git remote get-url origin)" in
    "https://github.com/$repo"|"https://github.com/$repo.git"|"git@github.com:$repo.git"|"ssh://git@github.com/$repo.git") ;;
    *)
        echo "Utiliser le clone de référence de $repo." >&2
        exit 1
        ;;
esac

git_dir=$(git rev-parse --path-format=absolute --git-common-dir)
exec 9>"$git_dir/babel-quill-hermes.lock"
flock -n -E 75 9 || {
    status=$?
    if [ "$status" -eq 75 ]; then
        exit 0
    fi
    exit "$status"
}

if [ "$(git branch --show-current)" != main ] || [ -n "$(git status --porcelain)" ]; then
    echo "Le clone de référence doit être sur main avec un arbre de travail propre." >&2
    exit 1
fi

git fetch --quiet origin refs/heads/main:refs/remotes/origin/main
git merge --ff-only --quiet origin/main
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
    echo "Le clone de référence diverge de origin/main." >&2
    exit 1
fi

ready=$(gh issue list --repo "$repo" --state open --label 'agent:ready' \
    --limit 1 --json number --jq '.[].number')
if [ -z "$ready" ]; then
    exit 0
fi

if [ -d .babel-quill-work/tools/bin ]; then
    export PATH="$PWD/.babel-quill-work/tools/bin:$PATH"
fi

workflow_path=.agents/skills/babel-quill-development/SKILL.md
if ! workflow=$(git show "HEAD:$workflow_path") || [ -z "$workflow" ]; then
    echo "Instructions Hermes indisponibles · $workflow_path" >&2
    exit 1
fi

exec timeout --kill-after=30s 30m hermes chat --quiet --oneshot \
    --query "Exécute un cycle de développement sur $repo. Le lanceur détient le verrou du clone de référence. Lis AGENTS.md à la racine et applique les instructions de $workflow_path, reproduites ci-dessous.

$workflow"
