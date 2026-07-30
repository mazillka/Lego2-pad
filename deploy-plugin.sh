#!/usr/bin/env bash
# Build and deploy the FrickPad Decky plugin to the device. Usage:
#   GLIDE_HOST=deck@192.168.1.42 ./deploy-plugin.sh
#   ./deploy-plugin.sh --dry-run    # build + print remote commands, no device contact
#   FRICKPAD_LOG_CMD='ssh "$HOST" some-other-command' ./deploy-plugin.sh
#
# Beside the existing deploy.sh (daemon sources, untouched) -- this script
# owns the plugin/ tree only: build on the Mac, rsync a curated file list,
# restart plugin_loader, then prove the running build is the built one
# (DEPLOYED vs BUILT) instead of trusting a clean exit code alone.
set -euo pipefail

HOST="${GLIDE_HOST:-deck@192.168.50.76}"

DRY_RUN=false
if [ "${1:-}" = "--dry-run" ]; then
  DRY_RUN=true
fi

# --- 1. Build -------------------------------------------------------------

cd plugin
pnpm install
pnpm run build   # fires the "prebuild" version stamp automatically
cd ..

if [ ! -f plugin/version.txt ]; then
  echo "ERROR: plugin/version.txt missing after build -- prebuild stamp step did not run" >&2
  exit 1
fi
VERSION=$(cat plugin/version.txt)

# Regenerate the vendored daemon payload so the dev rsync deploy carries it
# too -- without this the Install button on an rsync-deployed plugin would
# have nothing to copy.
./build-payload.sh

# Built once as arrays -- the single source of truth for both the
# --dry-run preview below and the real invocations in steps 2-4. Two
# independent copies of the same three commands previously drifted
# apart silently if only one side was edited (WR-06); reusing the same
# array in both places makes that impossible.
MKDIR_ARGS=(ssh "$HOST" mkdir -p homebrew/plugins/frickpad)
RSYNC_ARGS=(rsync -a --exclude=node_modules --exclude=.DS_Store --exclude=.git
  plugin/dist plugin/main.py plugin/plugin.json plugin/package.json plugin/version.txt plugin/defaults
  "$HOST:homebrew/plugins/frickpad/")
RESTART_ARGS=(ssh -t "$HOST" sudo systemctl restart plugin_loader)

if [ "$DRY_RUN" = true ]; then
  echo "DRY RUN -- built version: $VERSION"
  echo "Would run:"
  echo "  ${MKDIR_ARGS[*]}"
  echo "  ${RSYNC_ARGS[*]}"
  echo "  ${RESTART_ARGS[*]}"
  echo "  (then a staleness check via FRICKPAD_LOG_CMD or the candidate log commands below)"
  exit 0
fi

# --- 2. Ensure destination exists ------------------------------------------

"${MKDIR_ARGS[@]}"

# --- 3. Sync the curated file list (never the whole plugin/ tree) ---------

if ! "${RSYNC_ARGS[@]}"; then
  echo "rsync failed -- if this is a permissions error on a root-owned plugins dir, try:" >&2
  echo "  ssh $HOST 'sudo chown -R deck:deck ~/homebrew/plugins/frickpad'" >&2
  exit 1
fi

# --- 4. Restart plugin_loader (never optional, never a manual step) -------

"${RESTART_ARGS[@]}"

# Let plugin_loader finish starting the plugin before grepping its log.
sleep 3

# --- 5. Staleness check (D-22) ---------------------------------------------
#
# The exact plugin_loader log sink was never confirmed on this loader
# version (RESEARCH.md A1/A2) -- a single hard-coded guess would make this
# check report NOT FOUND on every successful deploy and turn a diagnostic
# into a permanent false alarm. Try, in order: an operator override, then a
# list of candidate remote commands, taking the first whose stdout contains
# a version= token.

# Remote-side command text only -- never $HOST-interpolated, never passed
# through a local `eval` (WR-02). Each entry stays a plain string because it
# still needs remote-side shell features (the glob, `||`), but it is handed
# to `ssh "$HOST" "$REMOTE_CMD"` as a normal argv element instead of being
# spliced into a string that a local `eval` re-parses -- so a `GLIDE_HOST`
# value containing shell metacharacters can never be interpreted as local
# shell syntax.
CANDIDATE_REMOTE_CMDS=(
  'cat ~/homebrew/logs/frickpad/*.log 2>/dev/null'
  'cat ~/homebrew/logs/*.log 2>/dev/null'
  'journalctl --user -u plugin_loader --no-pager -n 300 2>/dev/null'
  'sudo journalctl -u plugin_loader --no-pager -n 300 2>/dev/null'
)

DEPLOYED=""
TRIED=()

if [ -n "${FRICKPAD_LOG_CMD:-}" ]; then
  TRIED+=("FRICKPAD_LOG_CMD override: $FRICKPAD_LOG_CMD")
  # FRICKPAD_LOG_CMD is an explicit operator override documented as a full
  # shell command (may itself embed "$HOST" or an entirely different
  # invocation) -- `bash -c` here is equivalent in capability to `eval` but
  # keeps this local-only, deliberately-arbitrary override syntactically
  # distinct from the CANDIDATE_REMOTE_CMDS loop below, which no longer
  # uses eval/string-interpolated $HOST at all.
  OUTPUT=$(bash -c "$FRICKPAD_LOG_CMD" || true)
  DEPLOYED=$(printf '%s\n' "$OUTPUT" | grep -o 'version=[0-9a-zA-Z.+-]*' | tail -1 | cut -d= -f2 || true)
fi

if [ -z "$DEPLOYED" ]; then
  for REMOTE_CMD in "${CANDIDATE_REMOTE_CMDS[@]}"; do
    TRIED+=("ssh $HOST '$REMOTE_CMD'")
    OUTPUT=$(ssh "$HOST" "$REMOTE_CMD" || true)
    CANDIDATE_VERSION=$(printf '%s\n' "$OUTPUT" | grep -o 'version=[0-9a-zA-Z.+-]*' | tail -1 | cut -d= -f2 || true)
    if [ -n "$CANDIDATE_VERSION" ]; then
      DEPLOYED="$CANDIDATE_VERSION"
      break
    fi
  done
fi

echo
echo "Deployed to $HOST:~/homebrew/plugins/frickpad/"
echo "Built version:    $VERSION"

if [ -z "$DEPLOYED" ]; then
  echo "Deployed version: NOT FOUND"
  echo
  echo "Could not locate a version= token in any of the candidate log sources tried:"
  for CMD in "${TRIED[@]}"; do
    echo "  - $CMD"
  done
  echo
  echo "Set FRICKPAD_LOG_CMD to the real log sink once known, e.g.:"
  echo "  FRICKPAD_LOG_CMD='ssh $HOST \"journalctl --user -u plugin_loader -n 50\"' ./deploy-plugin.sh"
  echo "'Not deployed' must never be reported as success -- exiting non-zero."
  exit 1
elif [ "$DEPLOYED" = "$VERSION" ]; then
  echo "Deployed version: $DEPLOYED"
  echo "DEPLOYED == BUILT ($VERSION)"
  exit 0
else
  echo "Deployed version: $DEPLOYED"
  echo "STALE: BUILT=$VERSION but DEPLOYED=$DEPLOYED -- plugin_loader may not have reloaded"
  exit 1
fi
