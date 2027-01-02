#!/usr/bin/env bash
set -euo pipefail
project=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
: "${JAVA_HOME:?Set JAVA_HOME to JDK 17}"
: "${1:?Usage: smoke-jni-host.sh /path/to/host/libbabel_quill_llama.so}"
library=$1
if [[ "$library" != /* ]]; then library="$PWD/$library"; fi
test -s "$library"
fixtures="$project/engine-llama/src/test/fixtures"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
python3 "$fixtures/make_tiny_gguf.py" "$scratch/tiny.gguf"
"$JAVA_HOME/bin/javac" -encoding UTF-8 -d "$scratch" "$fixtures/NativeBridge.java"
"$JAVA_HOME/bin/java" -Xcheck:jni -cp "$scratch" org.babelquill.mobile.engine.NativeBridge "$library" "$scratch/tiny.gguf" \
    > "$scratch/run.log" 2>&1 || { printf '%s\n' "$(<"$scratch/run.log")" >&2; exit 1; }
printf '%s\n' "$(<"$scratch/run.log")"
if grep -Fq 'WARNING in native method' "$scratch/run.log"; then exit 1; fi
