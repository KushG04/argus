#!/bin/sh
# Sign only the project's Tauri build. An existing signed installation must
# never be silently replaced with a different signing identity.
set -eu
cd "$(dirname "$0")"
bundle=src-tauri/target/release/bundle/macos/Argus.app
pin=../.tools/argus-signing.sha1
codesign --verify --strict "$bundle"
if [ ! -e "$pin" ]; then
    if [ -d ../Argus.app ] && ! codesign -dv ../Argus.app 2>&1 | grep -q '^Signature=adhoc$'; then
        echo "Existing Argus is certificate signed. Restore the local signing pin before updating." >&2
        exit 1
    fi
    echo "Using the ad hoc build. No local identity configured." >&2
    exit 0
fi
identity=$(cat "$pin")
if [ "${#identity}" -ne 40 ] || ! printf '%s\n' "$identity" | grep -Eq '^[0-9A-Fa-f]{40}$'; then
    echo "Invalid signing certificate fingerprint." >&2
    exit 1
fi
requirement="identifier \"dev.kushgupta.argus\" and certificate leaf = H\"$identity\""
if [ -d ../Argus.app ] && ! codesign -dv ../Argus.app 2>&1 | grep -q '^Signature=adhoc$'; then
    codesign --verify --strict -R="$requirement" ../Argus.app
fi
if ! codesign --verify --strict -R="$requirement" "$bundle" 2>/dev/null; then
    codesign --force --sign "$identity" --options runtime --timestamp=none \
        --entitlements src-tauri/Entitlements.plist -r="designated => $requirement" "$bundle"
fi
codesign --verify --strict -R="$requirement" "$bundle"
codesign -dr - "$bundle"
