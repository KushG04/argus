#!/bin/sh
# Install a verified development bundle only after Quit Argus.
set -eu
cd "$(dirname "$0")"
bundle=src-tauri/target/release/bundle/macos/Argus.app
sh sign-local.sh
if pgrep -x argus >/dev/null; then
    echo "Quit Argus from the menu bar before updating. Closing its window keeps it running." >&2
    exit 1
elif [ "$?" -ne 1 ]; then
    echo "Could not check for a running Argus process. Update cancelled." >&2
    exit 1
fi
ditto "$bundle" ../Argus.app
codesign --verify --strict ../Argus.app
cmp "$bundle/Contents/MacOS/argus" ../Argus.app/Contents/MacOS/argus
