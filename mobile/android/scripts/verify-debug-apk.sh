#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
: "${sdk:?Set ANDROID_HOME to the Android SDK path}"
build_tools="$sdk/build-tools/35.0.0"
apk=app/build/outputs/apk/debug/app-debug.apk
apk_path="$PWD/$apk"
readelf=${READELF:-readelf}

test -s "$apk"
"$build_tools/apksigner" verify --verbose "$apk"
"$build_tools/zipalign" -c -P 16 4 "$apk"
badging=$("$build_tools/aapt" dump badging "$apk")
grep -E "^package: name='org\.babelquill\.mobile' " <<< "$badging"
grep -Fx "sdkVersion:'31'" <<< "$badging"
grep -Fx "targetSdkVersion:'36'" <<< "$badging"
grep -Fx 'application-debuggable' <<< "$badging"
grep -E "^launchable-activity: name='org\\.babelquill\\.mobile\\.MainActivity' " <<< "$badging"
grep -Fx "native-code: 'arm64-v8a'" <<< "$badging"

# Compose brings AndroidX Graphics Path. M02 has no other native payload.
expected_library=lib/arm64-v8a/libandroidx.graphics.path.so
entries=$(jar tf "$apk")
test "$(grep -E '^lib/.+\.so$' <<< "$entries")" = "$expected_library"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
(cd "$scratch" && jar xf "$apk_path" "$expected_library")
LC_ALL=C "$readelf" -hW "$scratch/$expected_library" | grep -E 'Machine:[[:space:]]+AArch64$'
LC_ALL=C "$readelf" -lW "$scratch/$expected_library" | awk '
    $1 == "LOAD" { seen++; if ($NF !~ /^0x([456789a-fA-F][0-9a-fA-F]{3}|[0-9a-fA-F]{5,})$/) bad = 1 }
    END { exit (!seen || bad) }
'
permissions=$("$build_tools/aapt" dump permissions "$apk")
if grep -Eq "android\.permission\.(INTERNET|ACCESS_NETWORK_STATE|MANAGE_EXTERNAL_STORAGE|READ_EXTERNAL_STORAGE|WRITE_EXTERNAL_STORAGE)|com\.google\.android\.gms" <<< "$permissions"; then
    printf '%s\n' "$permissions" 'Unexpected network, storage or Google services permission.' >&2
    exit 1
fi

printf 'APK size: %s bytes\n' "$(wc -c < "$apk")"
if command -v sha256sum >/dev/null 2>&1; then
    digest=(sha256sum)
else
    digest=(shasum -a 256)
fi
(cd "$(dirname "$apk")" && "${digest[@]}" app-debug.apk | tee app-debug.apk.sha256)
