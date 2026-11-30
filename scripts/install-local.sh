#!/usr/bin/env bash
# Install the plugin into the local app config directory, then ask the
# workbench to reload plugins (Plugins page -> reload button).
set -euo pipefail

SRC="$(cd "$(dirname "$0")/../plugin" && pwd)"
DEST="${CAGE_CONFIG_DIR:-$HOME/.claude-cage}/plugins/mount-guardian"

mkdir -p "$DEST"
config_backup=""
if [ -f "$DEST/config.json" ]; then
  config_backup="$(mktemp)"
  cp "$DEST/config.json" "$config_backup"
fi
rsync -a --delete --exclude '__pycache__' "$SRC/" "$DEST/"
if [ -n "$config_backup" ]; then
  cp "$config_backup" "$DEST/config.json"
  rm -f "$config_backup"
fi
echo "installed to $DEST"
echo "now reload plugins in the workbench (Plugins page -> reload)"
