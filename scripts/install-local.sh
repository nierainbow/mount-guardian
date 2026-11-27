#!/usr/bin/env bash
# Install the plugin into the local app config directory, then ask the
# workbench to reload plugins (Plugins page -> reload button).
set -euo pipefail

SRC="$(cd "$(dirname "$0")/../plugin" && pwd)"
DEST="${CAGE_CONFIG_DIR:-$HOME/.claude-cage}/plugins/mount-guardian"

mkdir -p "$DEST"
rsync -a --delete --exclude '__pycache__' "$SRC/" "$DEST/"
cp "$(dirname "$SRC")/README.md" "$DEST/README.md"
echo "installed to $DEST"
echo "now reload plugins in the workbench (Plugins page -> reload)"
