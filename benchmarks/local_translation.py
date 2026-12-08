"""Measure translation calls against a running, loopback-only llama-server."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

from babel_quill.models.document import digest
from babel_quill.storage.local import Workspace
from babel_quill.translation.providers.llama_cpp import completion_payload

PROFILES = ("baseline", "previous", "literary", "low-temperature")


def request_for(model: str, max_tokens: int, case: dict[str, Any], profile: str) -> dict[str, Any]:
    request = completion_payload(model, max_tokens, case["russian"], case.get("glossary", {}))
    messages = request["messages"]
    if profile == "previous" and case.get("previous"):
        messages[0]["content"] = (
            "The previous paragraph is background information only. "
            "Translate only the requested source text.\n"
            "[Previous paragraph]\n"
            f"{case['previous']}\n"
            "[End of previous paragraph]\n\n" + messages[0]["content"]
        )
    if profile == "literary":
        instruction = messages[0]["content"].removesuffix("\n\n" + case["russian"])
        messages[0]["content"] = (
            instruction
            + " Preserve narrative voice, register, dialogue and verse line breaks."
            + "\n\n"
            + case["russian"]
        )
    if profile == "low-temperature":
        request["temperature"] = 0.2
    return request


def translate(
    port: int, case_id: str, request: dict[str, Any], timeout: float = 120
) -> dict[str, Any]:
    start = time.perf_counter()
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(
            "POST",
            "/v1/chat/completions",
            body=json.dumps(request, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            return {"id": case_id, "http_status": response.status}
        result = json.load(response)
    finally:
        connection.close()

    choice = result["choices"][0]
    return {
        "id": case_id,
        "seconds": time.perf_counter() - start,
        "french": choice["message"]["content"],
        "finish_reason": choice["finish_reason"],
        "usage": result.get("usage"),
        "timings": result.get("timings"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--model", default="hy-mt3-1.8b-q4-k-m")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--profile", choices=PROFILES, default="baseline")
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=120, help="Délai par requête en secondes")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.max_tokens < 1:
        parser.error("Le port doit être valide et la limite de tokens strictement positive.")
    if args.concurrency < 1 or args.timeout < 1:
        parser.error("La concurrence et le délai par requête doivent être strictement positifs.")
    if args.corpus.resolve() == args.report.resolve():
        parser.error("Le corpus et le rapport doivent être deux fichiers distincts.")
    try:
        work = Workspace(args.report.parent)
        report_path = work.path(args.report.name)
    except ValueError as error:
        parser.error(str(error))

    cases = json.loads(args.corpus.read_bytes())
    requests = {
        case["id"]: request_for(args.model, args.max_tokens, case, args.profile) for case in cases
    }
    if len(requests) != len(cases):
        parser.error("Le corpus contient un identifiant dupliqué.")
    run = [args.port, args.profile, requests]
    if args.concurrency > 1:
        run.append(args.concurrency)
    fingerprint = digest(json.dumps(run, ensure_ascii=False))

    def run_request(item: tuple[str, dict[str, Any]]) -> dict[str, Any]:
        case_id, request = item
        return translate(args.port, case_id, request, args.timeout)

    try:
        with work.locked():
            saved = set()
            if args.resume and report_path.exists():
                for line in report_path.read_text(encoding="utf-8").splitlines():
                    row = json.loads(line)
                    if (
                        row.get("run_hash") != fingerprint
                        or row["id"] in saved
                        or row["id"] not in requests
                    ):
                        raise ValueError("Rapport incompatible avec ces réglages ou doublon.")
                    saved.add(row["id"])
            pending = (item for item in requests.items() if item[0] not in saved)
            with report_path.open("a" if args.resume else "x", encoding="utf-8") as report:
                executor = ThreadPoolExecutor(max_workers=args.concurrency)
                try:
                    for result in executor.map(run_request, pending):
                        result["run_hash"] = fingerprint
                        report.write(json.dumps(result, ensure_ascii=False) + "\n")
                        report.flush()
                finally:
                    executor.shutdown(cancel_futures=True)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
