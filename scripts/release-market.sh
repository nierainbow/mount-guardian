#!/usr/bin/env bash
# Sync the plugin into a cage-plugins market checkout and rebuild dist/ + index.json
# inside the Debian environment (build.py's dist comparison is gzip byte-level and
# therefore zlib-version-sensitive; the environment's Python/zlib matches CI).
#
# Required env:
#   CAGE_PLUGINS_DIR  path to a local cage-plugins checkout
#   LIMA_HOME         lima state dir of the environment
#   LIMA_INSTANCE     lima instance name
# Optional env:
#   MG_SHARE          host folder shared into the environment
#                     (default: /Volumes/RainData/Rainbow/.claude-cage-downloads)
set -euo pipefail

: "${CAGE_PLUGINS_DIR:?set CAGE_PLUGINS_DIR to a cage-plugins checkout}"
: "${LIMA_HOME:?set LIMA_HOME}"
: "${LIMA_INSTANCE:?set LIMA_INSTANCE}"
SHARE="${MG_SHARE:-/Volumes/RainData/Rainbow/.claude-cage-downloads}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$SHARE/cage-plugins-build"

make -C "$ROOT" test

rsync -a --delete --exclude '__pycache__' "$ROOT/plugin/" "$CAGE_PLUGINS_DIR/plugins/mount-guardian/"
cp "$ROOT/README.md" "$CAGE_PLUGINS_DIR/plugins/mount-guardian/README.md"

rm -rf "$WORK"
cp -R "$CAGE_PLUGINS_DIR" "$WORK"

LIMA_HOME="$LIMA_HOME" limactl shell "$LIMA_INSTANCE" -- bash -lc \
  "cd '$WORK' && python3 scripts/build.py && python3 scripts/build.py --check"

rsync -a "$WORK/dist/" "$CAGE_PLUGINS_DIR/dist/"
cp "$WORK/index.json" "$CAGE_PLUGINS_DIR/index.json"
rm -rf "$WORK"

echo "market checkout updated: $CAGE_PLUGINS_DIR"
echo "review with: git -C '$CAGE_PLUGINS_DIR' status --short"
