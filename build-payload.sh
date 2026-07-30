#!/usr/bin/env bash
# Regenerate the daemon payload vendored inside the plugin directory.
#
# The daemon source tree and the InputPlumber patch script are never a
# second checked-in copy of src/frickpad/ or device/patch-inputplumber.py
# (04-RESEARCH.md Open Question 1) -- this script regenerates them fresh
# from those single sources of truth every run. plugin/defaults/daemon/
# frickpad/ and plugin/defaults/daemon/patch-inputplumber.py are
# gitignored; plugin/defaults/daemon/frickpad.service and
# plugin/defaults/daemon/config.default.json are checked in and only
# verified present here, never overwritten.
#
# install_daemon() in plugin/main.py reads its payload from
# <plugin_dir>/defaults/daemon -- the identical relative path this script
# generates, deploy-plugin.sh rsyncs, and the release ZIP packaging stages.
#
# Usage: ./build-payload.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAYLOAD_DIR="$ROOT/plugin/defaults/daemon"

mkdir -p "$PAYLOAD_DIR"

# --- Daemon source package (regenerated, gitignored) -----------------------

rm -rf "$PAYLOAD_DIR/frickpad"
rsync -a --exclude='__pycache__' "$ROOT/src/frickpad/" "$PAYLOAD_DIR/frickpad/"

# --- InputPlumber patch script (regenerated, gitignored) -------------------
#
# Staged here so the payload path is defined once; consumed by plan 04-02's
# fix_touchpad/--check wiring, not by this plan's install_daemon.

cp "$ROOT/device/patch-inputplumber.py" "$PAYLOAD_DIR/patch-inputplumber.py"

# --- Checked-in members: assert present, never generated here --------------

MISSING=()
for member in frickpad.service config.default.json; do
  if [ ! -f "$PAYLOAD_DIR/$member" ]; then
    MISSING+=("$member")
  fi
done

if [ "${#MISSING[@]}" -gt 0 ]; then
  echo "ERROR: missing checked-in payload member(s) under $PAYLOAD_DIR:" >&2
  for member in "${MISSING[@]}"; do
    echo "  - $member" >&2
  done
  exit 1
fi

echo "Payload built at $PAYLOAD_DIR"
