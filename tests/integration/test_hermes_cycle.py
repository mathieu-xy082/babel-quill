import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WORKFLOW_PATH = Path(".agents/skills/babel-quill-development/SKILL.md")


@pytest.mark.skipif(
    sys.platform != "linux"
    or any(shutil.which(tool) is None for tool in ("bash", "flock", "timeout")),
    reason="Le lanceur Hermes exige Bash, flock et timeout sous Linux",
)
@pytest.mark.parametrize("has_workflow", [True, False])
def test_hermes_cycle_uses_instructions_from_git(tmp_path: Path, has_workflow: bool) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    launcher = scripts / "hermes-cycle.sh"
    shutil.copyfile(Path(__file__).resolve().parents[2] / "scripts/hermes-cycle.sh", launcher)
    (tmp_path / ".git").mkdir()

    instructions = "Vérifier `gh issue view` et conserver la commande $(printf literal)."
    if has_workflow:
        path = tmp_path / WORKFLOW_PATH
        path.parent.mkdir(parents=True)
        path.write_text(instructions + "\n", encoding="utf-8")

    binaries = tmp_path / "bin"
    binaries.mkdir()
    commands = {
        "git": r"""#!/usr/bin/env bash
case "$*" in
    "remote get-url origin") echo https://github.com/mathieu-xy082/babel-quill.git ;;
    "rev-parse --path-format=absolute --git-common-dir") printf '%s/.git\n' "$PWD" ;;
    "branch --show-current") echo main ;;
    "status --porcelain") ;;
    "fetch --quiet origin refs/heads/main:refs/remotes/origin/main") ;;
    "merge --ff-only --quiet origin/main") ;;
    "rev-parse HEAD"|"rev-parse origin/main") echo fixture-commit ;;
    "show HEAD:"*) cat -- "${2#HEAD:}" ;;
    *) exit 20 ;;
esac
""",
        "gh": "#!/usr/bin/env bash\necho 1\n",
        "hermes": r"""#!/usr/bin/env bash
if [[ "$*" == *--skills* ]]; then
    echo unknown_skill >&2
    exit 22
fi
[[ "$#" == 5 && "$4" == --query ]] || exit 23
printf '%s\n' "$5"
""",
    }
    for name, body in commands.items():
        executable = binaries / name
        executable.write_text(body, encoding="utf-8")
        executable.chmod(0o755)

    result = subprocess.run(
        ["bash", str(launcher)],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PATH": f"{binaries}{os.pathsep}{os.environ['PATH']}"},
        timeout=10,
    )
    if has_workflow:
        assert result.returncode == 0, result.stderr
        assert instructions in result.stdout
    else:
        assert result.returncode == 1
        assert "Instructions Hermes indisponibles" in result.stderr
        assert not result.stdout
