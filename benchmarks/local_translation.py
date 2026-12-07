"""Measure translation calls against a running, loopback-only llama-server."""

import argparse
import json
import time
from http.client import HTTPConnection
from pathlib import Path
from typing import Any


def translate(port: int, model: str, max_tokens: int, case: dict[str, Any]) -> dict[str, Any]:
    russian = case["russian"]
    glossary = case.get("glossary", {})
    prompt = "Translate the following Russian text into French. Return only the translation."
    if glossary:
        terms = "\n".join(f"{term} translates to {french}" for term, french in glossary.items())
        prompt = f"Reference the following translations:\n{terms}\n\n{prompt}"
    prompt += f"\n\n{russian}"
    request = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.7,
        "top_p": 0.6,
        "top_k": 20,
        "repeat_penalty": 1.05,
        "seed": 42,
        "cache_prompt": False,
    }

    start = time.perf_counter()
    connection = HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        connection.request(
            "POST",
            "/v1/chat/completions",
            body=json.dumps(request, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            return {"id": case["id"], "http_status": response.status}
        result = json.load(response)
    finally:
        connection.close()

    choice = result["choices"][0]
    return {
        "id": case["id"],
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
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.max_tokens < 1:
        parser.error("Le port doit être valide et la limite de tokens strictement positive.")
    if args.corpus.resolve() == args.report.resolve():
        parser.error("Le corpus et le rapport doivent être deux fichiers distincts.")

    cases = json.loads(args.corpus.read_text(encoding="utf-8"))
    with args.report.open("x", encoding="utf-8") as report:
        for case in cases:
            result = translate(args.port, args.model, args.max_tokens, case)
            report.write(json.dumps(result, ensure_ascii=False) + "\n")
            report.flush()


if __name__ == "__main__":
    main()
