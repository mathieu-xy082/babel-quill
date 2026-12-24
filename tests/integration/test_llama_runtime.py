import os
import shlex
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from babel_quill.translation.providers.llama_runtime import local_port

STUB = Path(__file__).parents[1] / "fixtures" / "llama_server_stub.py"
# Isolate the caller in its own session so SIGINT targets the caller, not its server.
DRIVER = """
import sys
from pathlib import Path

from babel_quill.translation.providers.llama_cpp import LlamaSettings
from babel_quill.translation.providers.llama_runtime import launch_server

server, port, mode = sys.argv[1:]
settings = LlamaSettings(
    model="test-model",
    model_path=Path(server).with_suffix(".gguf"),
    model_sha256="0" * 64,
    port=int(port),
    output_tokens=64,
    timeout=1 if mode == "request-timeout" else 15,
)
try:
    with launch_server(
        settings, server_path=Path(server), threads=1,
        startup_timeout=2 if mode == "startup-timeout" else 10,
        layers=0, gpu=None,
    ) as client:
        assert client.placement["gpu_layers"] == 0
        result = client.complete({
            "model": settings.model,
            "messages": [{"role": "user", "content": "Texte fictif."}],
            "max_tokens": settings.output_tokens,
        })
        print(result.id, result.choices[0].message.content)
except KeyboardInterrupt:
    raise SystemExit(130)
except ValueError as error:
    print(error, file=sys.stderr)
    raise SystemExit(1)
"""


@pytest.mark.parametrize(
    ("mode", "status", "diagnostic"),
    [
        ("normal", 0, "test-completion Fictitious text."),
        ("startup-timeout", 1, "llama-server indisponible"),
        ("request-timeout", 1, "Échange impossible avec llama-server"),
        ("interrupt", 130, ""),
    ],
)
def test_llama_server_lifecycle(tmp_path: Path, mode: str, status: int, diagnostic: str) -> None:
    port = local_port()
    events = tmp_path / "events.log"
    server = tmp_path / "llama-server"
    argv = [sys.executable, str(STUB.resolve()), "--events", str(events), "--mode", mode]
    server.write_text("#!/bin/sh\nexec " + shlex.join(argv) + ' "$@"\n', encoding="utf-8")
    server.chmod(0o700)

    caller = subprocess.Popen(
        [sys.executable, "-c", DRIVER, str(server), str(port), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    stopped = False
    try:
        if mode == "interrupt":
            deadline = time.monotonic() + 15
            while caller.poll() is None and time.monotonic() < deadline:
                if events.exists() and "completion\n" in events.read_text(encoding="ascii"):
                    caller.send_signal(signal.SIGINT)
                    break
                time.sleep(0.02)
            else:
                pytest.fail("The caller never reached the pending HTTP request")
        stdout, stderr = caller.communicate(timeout=20)
        assert caller.returncode == status, (stdout, stderr)
        assert diagnostic in (stdout if status == 0 else stderr)

        identity, *requests = events.read_text(encoding="ascii").splitlines()
        assert identity.startswith("pid:")
        server_pid = int(identity.removeprefix("pid:"))
        assert requests[0] == "health:loading"
        if mode == "startup-timeout":
            assert set(requests) == {"health:loading"}
        else:
            assert requests[1:] == ["health:ready", "props", "completion"]
        with pytest.raises(ProcessLookupError):
            os.kill(server_pid, 0)
        with socket.socket() as released:
            released.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            released.bind(("127.0.0.1", port))
        stopped = True
    finally:
        # Cleanup also covers a regression that leaves the server child alive.
        if not stopped:
            try:
                os.killpg(caller.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            caller.communicate(timeout=5)
