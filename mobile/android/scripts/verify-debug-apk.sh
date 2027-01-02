#!/usr/bin/env bash
set -euo pipefail

if (( $# > 1 )); then
    printf 'Usage: %s [path/to/app-debug.apk]\n' "$0" >&2
    exit 2
fi
project=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
apk=${1-"$project/app/build/outputs/apk/debug/app-debug.apk"}
if [[ ! "$apk" = /* ]]; then apk="$PWD/$apk"; fi
if [[ ! -s "$apk" ]]; then
    printf 'APK is missing or empty: %s\n' "$apk" >&2
    exit 1
fi
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
: "${sdk:?Set ANDROID_HOME to the Android SDK path}"
build_tools="$sdk/build-tools/35.0.0"
apkanalyzer="$sdk/cmdline-tools/19.0/bin/apkanalyzer"
readelf=${READELF:-readelf}

printf 'Verifying APK: %s\n' "$apk"
"$build_tools/apksigner" verify --verbose "$apk"
"$build_tools/zipalign" -c -P 16 4 "$apk"
badging=$("$build_tools/aapt" dump badging "$apk")
# Compare version metadata against the same project release used by Gradle.
read -r expected_version expected_code < <(python3 - "$project/../../pyproject.toml" <<'PY'
import re
import sys
import tomllib

with open(sys.argv[1], "rb") as source:
    version = tomllib.load(source)["project"]["version"]
if not re.fullmatch(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", version):
    raise SystemExit("Expected a numeric MAJOR.MINOR.PATCH project version")
major, minor, patch = map(int, version.split("."))
if not (0 <= major <= 2099 and 0 <= minor <= 999 and 0 <= patch <= 999):
    raise SystemExit("Project version exceeds Android versionCode bounds")
code = major * 1_000_000 + minor * 1_000 + patch
if code <= 0:
    raise SystemExit("Android versionCode must be positive")
print(version, code)
PY
)
grep -E "^package: name='org\.babelquill\.mobile' " <<< "$badging" |
    grep -F "versionCode='$expected_code' versionName='$expected_version'"
grep -Fx "sdkVersion:'31'" <<< "$badging"
grep -Fx "targetSdkVersion:'36'" <<< "$badging"
grep -Fx 'application-debuggable' <<< "$badging"
grep -E "^launchable-activity: name='org\\.babelquill\\.mobile\\.MainActivity' " <<< "$badging"
grep -Fx "native-code: 'arm64-v8a'" <<< "$badging"

# Require exactly the JNI library and Compose's AndroidX Graphics Path, both ARM64.
expected_libraries=(lib/arm64-v8a/libandroidx.graphics.path.so lib/arm64-v8a/libbabel_quill_llama.so)
entries=$(jar tf "$apk")
if grep -Eiq '\.gguf$' <<< "$entries"; then
    printf '%s\n' 'The APK must not ship GGUF weights.' >&2
    exit 1
fi
test "$(grep -E '^lib/.+\.so$' <<< "$entries" | LC_ALL=C sort)" = "$(printf '%s\n' "${expected_libraries[@]}")"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
(cd "$scratch" && jar xf "$apk" "${expected_libraries[@]}")
for library in "${expected_libraries[@]}"; do
    LC_ALL=C "$readelf" -hW "$scratch/$library" | grep -E 'Machine:[[:space:]]+AArch64$'
    LC_ALL=C "$readelf" -lW "$scratch/$library" | awk '
        $1 == "LOAD" { seen++; if ($NF !~ /^0x([456789a-fA-F][0-9a-fA-F]{3}|[0-9a-fA-F]{5,})$/) bad = 1 }
        END { exit (!seen || bad) }
    '
done
# Fail on unexpected dynamic dependencies, including alternate compute backends.
LC_ALL=C "$readelf" -dW "$scratch/${expected_libraries[1]}" | awk '
    /\(NEEDED\)/ && $NF !~ /^\[lib(c|m|dl|log|android)\.so\]$/ { print; bad = 1 }
    END { exit bad }
'
# Decode the packaged manifest, not just the app source: dependencies can add permissions.
rules_file=res/xml/data_extraction_rules.xml
rules_resource=$(LC_ALL=C "$build_tools/aapt2" dump resources "$apk" | awk '
    $1 == "resource" { checking = ($3 == "xml/data_extraction_rules"); if (checking) print "@ref/" $2 }
    checking && $2 == "(file)" { print $1, $3 }
')
rules_ref=${rules_resource%%$'\n'*}
if [[ ! "$rules_ref" =~ ^@ref/0x[[:xdigit:]]+$ ||
      "$rules_resource" != "$rules_ref"$'\n'"() $rules_file" ]]; then
    printf '%s\n' 'Expected a single, default APK backup rules resource.' >&2
    exit 1
fi
"$apkanalyzer" manifest print "$apk" > "$scratch/manifest.xml"
"$apkanalyzer" resources xml --file "/$rules_file" "$apk" > "$scratch/rules.xml"
python3 "$project/scripts/apk_policy.py" "$scratch/manifest.xml" "$scratch/rules.xml" "$rules_ref"

printf 'APK size: %s bytes\n' "$(wc -c < "$apk")"
if command -v sha256sum >/dev/null 2>&1; then
    digest=(sha256sum)
else
    digest=(shasum -a 256)
fi
if (( $# == 0 )); then
    (cd "$(dirname "$apk")" && "${digest[@]}" app-debug.apk | tee app-debug.apk.sha256)
else
    # A downloaded artifact comes with its own sidecar. Never overwrite it.
    (cd "$(dirname "$apk")" && "${digest[@]}" -- "$(basename "$apk")")
fi
