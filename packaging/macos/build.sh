#!/bin/sh
# Build dist/d3argus.app from this checkout. Needs the dev dependencies (uv sync) and a built
# interface (npm run build in web/). The result is unsigned; macOS opens it from the Finder with
# Open, or after `xattr -dr com.apple.quarantine` when it was downloaded.
set -eu
cd "$(dirname "$0")/../.."
test -f src/d3argus/api/static/index.html || { echo "build the interface first: cd web && npm ci && npm run build" >&2; exit 1; }
uv sync --extra desktop --quiet
uv run pyinstaller --noconfirm --clean --distpath dist --workpath build/pyinstaller packaging/macos/d3argus.spec
echo "built dist/d3argus.app"
