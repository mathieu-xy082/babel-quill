import os
import re
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory

from babel_quill.translation.providers.llama_cpp import (
    LlamaCppClient,
    LlamaSettings,
    ModelIntegrityError,
    verify_weights,
)
from babel_quill.translation.providers.llama_hardware import GPU, detect_hardware
from babel_quill.translation.providers.llama_profiles import (
    CONTEXT_TOKENS,
    OUTPUT_TOKENS,
    RUNTIME_BUILD,
)
from babel_quill.translation.providers.llama_selection import (
    AutoSettings,
    Candidate,
    Layers,
    select,
)

BATCH_TOKENS = 128
if sys.platform == "win32":
    SERVER_CREATION_FLAGS = subprocess.CREATE_NO_WINDOW
else:
    SERVER_CREATION_FLAGS = 0


def local_port() -> int:
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return int(reservation.getsockname()[1])


def ready(port: int) -> bool:
    connection = HTTPConnection("127.0.0.1", port, timeout=0.25)
    try:
        connection.request("GET", "/health")
        return connection.getresponse().status == 200
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def wait_for_load(process: subprocess.Popen[bytes], port: int, timeout: float, log: Path) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = log.read_text(encoding="utf-8", errors="replace").splitlines()[-4:]
            raise ValueError(
                f"Chargement impossible (code {process.returncode}) · {' / '.join(details)}"
            )
        if ready(port) and process.poll() is None:
            return
        time.sleep(0.1)
    raise ValueError(f"llama-server indisponible après {timeout:g} s")


def check_layers(log: Path, requested: Layers) -> int:
    layers = re.search(
        r"offloaded (\d+)/(\d+) layers to GPU", log.read_text(encoding="utf-8", errors="replace")
    )
    actual = int(layers[1]) if layers else 0
    requested = int(layers[2]) if layers and requested == "all" else requested
    if actual != requested:
        raise ValueError(
            f"Répartition effective inattendue · {actual} couche(s) GPU, {requested} demandée(s)"
        )
    return actual


def stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@contextmanager
def launch(
    auto: AutoSettings, settings: LlamaSettings, candidate: Candidate
) -> Iterator[LlamaCppClient]:
    with launch_server(
        settings,
        server_path=auto.server_path,
        threads=auto.threads,
        startup_timeout=auto.startup_timeout,
        layers=candidate.placement.layers,
        gpu=candidate.gpu,
        quantization="Q4_K_M",
    ) as client:
        yield client


@contextmanager
def launch_server(
    settings: LlamaSettings,
    *,
    server_path: Path,
    threads: int,
    startup_timeout: float,
    layers: Layers,
    gpu: GPU | None,
    quantization: str | None = None,
) -> Iterator[LlamaCppClient]:
    api_key = secrets.token_urlsafe(24)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not (key.startswith("LLAMA_ARG_") or key == "LLAMA_API_KEY")
    }
    environment["CUDA_VISIBLE_DEVICES"] = gpu.uuid if gpu else ""
    command = [
        str(server_path.expanduser().resolve()),
        "--offline",
        "--no-webui",
        "--host",
        "127.0.0.1",
        "--port",
        str(settings.port),
        "--model",
        str(settings.model_path),
        "--alias",
        settings.model,
        "--ctx-size",
        str(settings.context_tokens),
        "--parallel",
        "1",
        "--gpu-layers",
        str(layers),
        "--device",
        "CUDA0" if gpu else "none",
        "--threads",
        str(threads),
        "--threads-batch",
        str(threads),
        "--batch-size",
        str(BATCH_TOKENS),
        "--ubatch-size",
        str(BATCH_TOKENS),
        "--fit",
        "off",
        "--no-context-shift",
        "--cache-ram",
        "0",
        "-lv",
        "4",
    ]
    with TemporaryDirectory(prefix="babel-quill-llama-") as directory:
        private = Path(directory)
        token = private / "api-key"
        token.write_text(api_key + "\n", encoding="ascii")
        command.extend(("--api-key-file", str(token)))
        log = private / "server.log"
        with log.open("wb") as stream:
            process = subprocess.Popen(
                command,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                creationflags=SERVER_CREATION_FLAGS,
            )
        try:
            wait_for_load(process, settings.port, startup_timeout, log)
            actual_layers = check_layers(log, layers)
            yield LlamaCppClient(
                settings,
                api_key=api_key,
                verified_placement={
                    **({"quantization": quantization} if quantization else {}),
                    "backend": "cuda" if gpu else "cpu",
                    "gpu_layers": actual_layers,
                    "threads": threads,
                    "parallel": 1,
                    "batch_tokens": BATCH_TOKENS,
                },
            )
        finally:
            stop(process)


@contextmanager
def managed_client(auto: AutoSettings, report: Callable[[str], None]) -> Iterator[LlamaCppClient]:
    server_path = auto.server_path.expanduser()
    if not server_path.is_file() or not os.access(server_path, os.X_OK):
        raise ValueError(f"Exécutable llama-server absent ou inaccessible · {auto.server_path}")
    selection = select(auto, detect_hardware())
    for reason in selection.reasons:
        report(reason)
    verified = set()
    invalid = set()
    integrity_error: ModelIntegrityError | None = None
    with ExitStack() as servers:
        for candidate in selection.candidates:
            if candidate.path in invalid:
                continue
            settings = LlamaSettings(
                model=candidate.model.alias,
                model_path=candidate.path,
                model_sha256=candidate.model.sha256,
                runtime_build=RUNTIME_BUILD,
                port=local_port(),
                context_tokens=CONTEXT_TOKENS,
                output_tokens=OUTPUT_TOKENS,
                timeout=auto.request_timeout,
            )
            if candidate.path not in verified:
                try:
                    verify_weights(settings)
                except (ValueError, OSError) as error:
                    invalid.add(candidate.path)
                    if isinstance(error, ModelIntegrityError):
                        integrity_error = error
                    report(f"{candidate.model.alias} écarté · {error}")
                    continue
                verified.add(candidate.path)
            try:
                client = servers.enter_context(launch(auto, settings, candidate))
            except (ValueError, OSError) as error:
                report(f"{candidate.describe()} · échec du chargement · {error}")
                continue
            report(f"Profil chargé · {candidate.describe()}")
            yield client
            return
    if integrity_error is not None and not verified:
        raise integrity_error
    raise ValueError("Aucun profil Hy‑MT3 utilisable avec les ressources et les poids locaux")
