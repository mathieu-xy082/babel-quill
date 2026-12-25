"""Loopback HTTP stand-in for the three llama-server routes used by the runtime tests."""

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import TCPServer, ThreadingMixIn
from threading import Event


class LoopbackHTTPServer(HTTPServer):
    def server_bind(self) -> None:
        # Keep the numeric address instead of resolving a name through DNS.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class ThreadingLoopbackHTTPServer(ThreadingMixIn, LoopbackHTTPServer):
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument(
        "--mode", choices=("normal", "startup-timeout", "request-timeout", "cancel", "interrupt")
    )
    parser.add_argument("--host", choices=("127.0.0.1",), required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--alias", required=True)
    parser.add_argument("--ctx-size", type=int, required=True)
    parser.add_argument("--api-key-file", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--no-webui", action="store_true", required=True)
    settings, _ = parser.parse_known_args()
    authorization = "Bearer " + settings.api_key_file.read_text(encoding="ascii").strip()
    health_checks = 0

    def event(value: str) -> None:
        with settings.events.open("a", encoding="ascii") as output:
            output.write(value + "\n")

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status: int, data: object) -> None:
            payload = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            nonlocal health_checks
            if self.path == "/health":
                health_checks += 1
                ready = health_checks > 1 and settings.mode != "startup-timeout"
                event("health:ready" if ready else "health:loading")
                self.send_json(200 if ready else 503, {"status": "ok" if ready else "loading"})
            elif self.path == "/props" and self.headers.get("Authorization") == authorization:
                event("props")
                self.send_json(
                    200,
                    {
                        "build_info": "b12977-fixture",
                        "model_path": str(settings.model),
                        "default_generation_settings": {"n_ctx": settings.ctx_size},
                    },
                )
            else:
                self.send_error(403)

        def do_POST(self) -> None:
            if (
                self.path != "/v1/chat/completions"
                or self.headers.get("Authorization") != authorization
            ):
                self.send_error(403)
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if body != {
                "model": settings.alias,
                "messages": [{"role": "user", "content": "Texte fictif."}],
                "max_tokens": 64,
            }:
                self.send_error(422)
                return
            event("completion")
            if settings.mode in {"request-timeout", "interrupt"}:
                Event().wait()
            self.send_json(
                200,
                {
                    "model": settings.alias,
                    "id": "test-completion",
                    "choices": [
                        {"message": {"content": "Fictitious text."}, "finish_reason": "stop"}
                    ],
                },
            )

    with LoopbackHTTPServer((settings.host, settings.port), Handler) as server:
        event(f"pid:{os.getpid()}")
        server.serve_forever()


if __name__ == "__main__":
    main()
