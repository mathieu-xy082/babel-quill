import os
import signal
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import psutil
import pytest
from fixtures.llama_server_stub import LoopbackHTTPServer

from babel_quill.translation.providers.llama_runtime import local_port

STUB = Path(__file__).parents[1] / "fixtures" / "llama_server_stub.py"
# Isolate the caller in its own session so SIGINT targets the caller, not its server.
DRIVER = """
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from babel_quill.translation.providers.llama_cpp import LlamaSettings
from babel_quill.translation.providers.llama_runtime import launch_server

stub, events, port, mode = sys.argv[1:]
spawn = subprocess.Popen

def run_fixture(command, **kwargs):
    return spawn(
        [sys.executable, stub, "--events", events, "--mode", mode, *command[1:]], **kwargs
    )

settings = LlamaSettings(
    model="test-model",
    model_path=Path(events).with_suffix(".gguf"),
    model_sha256="0" * 64,
    port=int(port),
    output_tokens=64,
    timeout=1 if mode == "request-timeout" else 15,
)
try:
    with (
        patch("babel_quill.translation.providers.llama_runtime.subprocess.Popen", run_fixture),
        launch_server(
            settings, server_path=Path(sys.executable), threads=1,
            startup_timeout=2 if mode == "startup-timeout" else 10,
            layers=0, gpu=None,
        ) as client,
    ):
        assert client.placement["gpu_layers"] == 0
        result = client.complete({
            "model": settings.model,
            "messages": [{"role": "user", "content": "Texte fictif."}],
            "max_tokens": settings.output_tokens,
        })
        if mode == "cancel":
            raise KeyboardInterrupt
        print(result.id, result.choices[0].message.content)
except KeyboardInterrupt:
    raise SystemExit(130)
except ValueError as error:
    print(error, file=sys.stderr)
    raise SystemExit(1)
"""


def test_loopback_server_starts_without_reverse_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(_: str) -> str:
        pytest.fail("The local test server attempted reverse DNS")

    monkeypatch.setattr(socket, "getfqdn", unavailable)
    with LoopbackHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        assert server.server_name == "127.0.0.1"
        assert server.server_port > 0


@pytest.mark.parametrize(
    ("mode", "status", "diagnostic"),
    [
        ("normal", 0, "test-completion Fictitious text."),
        ("startup-timeout", 1, "llama-server indisponible"),
        ("request-timeout", 1, "Échange impossible avec llama-server"),
        ("cancel", 130, ""),
        pytest.param(
            "interrupt",
            130,
            "",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="SIGINT dans une session POSIX"
            ),
        ),
    ],
)
def test_llama_server_lifecycle(tmp_path: Path, mode: str, status: int, diagnostic: str) -> None:
    port = local_port()
    events = tmp_path / "events.log"
    caller = subprocess.Popen(
        [sys.executable, "-c", DRIVER, str(STUB.resolve()), str(events), str(port), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        start_new_session=sys.platform != "win32",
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

        assert events.is_file(), (stdout, stderr)
        identity, *requests = events.read_text(encoding="ascii").splitlines()
        assert identity.startswith("pid:")
        server_pid = int(identity.removeprefix("pid:"))
        assert requests[0] == "health:loading"
        if mode == "startup-timeout":
            assert set(requests) == {"health:loading"}
        else:
            assert requests[1:] == ["health:ready", "props", "completion"]
        assert not psutil.pid_exists(server_pid)
        with socket.socket() as released:
            released.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            released.bind(("127.0.0.1", port))
        stopped = True
    finally:
        # Cleanup also covers a regression that leaves the server child alive.
        if not stopped:
            if events.is_file():
                identity = events.read_text(encoding="ascii").splitlines()[0]
                try:
                    child = psutil.Process(int(identity.removeprefix("pid:")))
                    if str(events) in child.cmdline():
                        child.kill()
                except psutil.NoSuchProcess:
                    pass
            if caller.poll() is None:
                caller.kill()
            caller.communicate(timeout=5)
