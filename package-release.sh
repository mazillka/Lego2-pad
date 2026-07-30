#!/usr/bin/env bash
# Build the sideload-shaped FrickPad release archive. Usage:
#   ./package-release.sh              # writes release/frickpad.zip(.sha256)
#   ./package-release.sh --out DIR    # writes DIR/frickpad.zip(.sha256)
#
# Beside deploy-plugin.sh (rsync deploy to the device) -- this script builds
# the same plugin/ + defaults/daemon payload but stages it into a folder
# literally named "FrickPad" and zips *that*, so Decky's loader finds exactly
# one plugin.json at zip-path depth 1 (04-RESEARCH.md Pattern 2 / Pitfall 7).
# Run from the repo root, matching deploy-plugin.sh's own convention.
set -euo pipefail

OUT="release"
while [ $# -gt 0 ]; do
  case "$1" in
    --out)
      if [ $# -lt 2 ]; then
        echo "ERROR: --out requires a directory argument" >&2
        exit 1
      fi
      OUT="$2"
      shift 2
      ;;
    *)
      echo "ERROR: unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

STAGE_ROOT=".release-stage"
cleanup() {
  rm -rf "$STAGE_ROOT"
}
trap cleanup EXIT

# --- 1. Build the frontend -------------------------------------------------
# Identical to deploy-plugin.sh's build step -- "prebuild" stamps
# version.txt and src/version.ts automatically, no separate stamping call.

cd plugin
pnpm install
pnpm run build
cd ..

if [ ! -f plugin/version.txt ]; then
  echo "ERROR: plugin/version.txt missing after build -- prebuild stamp step did not run" >&2
  exit 1
fi
VERSION=$(cat plugin/version.txt)

# --- 2. Regenerate the vendored daemon payload ------------------------------

./build-payload.sh

# --- 3. Stage into a folder literally named FrickPad -----------------------
# The zip's first path component becomes the on-disk plugin directory name
# on install -- it must be exactly "FrickPad" (D-58), independent of
# plugin.json's own name field.

rm -rf "$STAGE_ROOT"
mkdir -p "$STAGE_ROOT/FrickPad"
FP_STAGE="$STAGE_ROOT/FrickPad"

cp -R plugin/dist "$FP_STAGE/dist"
cp plugin/main.py plugin/plugin.json plugin/package.json plugin/version.txt "$FP_STAGE/"
cp -R plugin/defaults "$FP_STAGE/defaults"

# Strip build junk that must never ship in a release artifact.
find "$FP_STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$FP_STAGE" -name '.DS_Store' -type f -delete
find "$FP_STAGE" -name '*.pyc' -type f -delete

# --- 4. Archive --------------------------------------------------------------

mkdir -p "$OUT"
ARCHIVE="$OUT/frickpad.zip"
CHECKSUM="$ARCHIVE.sha256"
rm -f "$ARCHIVE" "$CHECKSUM"

ARCHIVE_DIR_ABS="$(cd "$(dirname "$ARCHIVE")" && pwd)"
ARCHIVE_ABS="$ARCHIVE_DIR_ABS/$(basename "$ARCHIVE")"

( cd "$STAGE_ROOT" && zip -rq -X "$ARCHIVE_ABS" FrickPad )

# Checksum recorded with the archive's path relative to the repo root (cwd
# here), so `shasum -a 256 -c release/frickpad.zip.sha256` verifies
# correctly when run from the repo root, exactly as the file will be
# published and later checked.
shasum -a 256 "$ARCHIVE" > "$CHECKSUM"

echo "Built version:  $VERSION"
echo "Archive:         $ARCHIVE"
echo "Checksum:        $(cat "$CHECKSUM")"

# --- 5. Self-verify before exiting ------------------------------------------
# A malformed archive must never be reported as a successful build.

LISTING="$(unzip -Z1 "$ARCHIVE")"

PLUGIN_JSON_COUNT="$(printf '%s\n' "$LISTING" | grep -c 'plugin\.json$')"
if [ "$PLUGIN_JSON_COUNT" -ne 1 ]; then
  echo "ERROR: expected exactly one plugin.json entry in $ARCHIVE, found $PLUGIN_JSON_COUNT" >&2
  exit 1
fi

PLUGIN_JSON_PATH="$(printf '%s\n' "$LISTING" | grep 'plugin\.json$')"
SLASH_COUNT="$(printf '%s' "$PLUGIN_JSON_PATH" | tr -cd '/' | wc -c | tr -d ' ')"
if [ "$SLASH_COUNT" -ne 1 ]; then
  echo "ERROR: plugin.json entry '$PLUGIN_JSON_PATH' must have exactly one '/' (found $SLASH_COUNT)" >&2
  exit 1
fi

for REQUIRED in \
  "FrickPad/dist/index.js" \
  "FrickPad/main.py" \
  "FrickPad/plugin.json" \
  "FrickPad/version.txt" \
  "FrickPad/defaults/daemon/frickpad.service" \
  "FrickPad/defaults/daemon/config.default.json" \
  ; do
  if ! printf '%s\n' "$LISTING" | grep -qx "$REQUIRED"; then
    echo "ERROR: archive is missing required entry '$REQUIRED'" >&2
    exit 1
  fi
done

if ! printf '%s\n' "$LISTING" | grep -qx 'FrickPad/defaults/daemon/frickpad/glide.py'; then
  echo "ERROR: archive is missing the vendored daemon package (FrickPad/defaults/daemon/frickpad/glide.py)" >&2
  exit 1
fi

echo "Self-verify OK -- $ARCHIVE is sideload-shaped."
