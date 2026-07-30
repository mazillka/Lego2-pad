#!/usr/bin/env bash
# Deploy frickpad sources to the device. Usage:
#   GLIDE_HOST=deck@192.168.1.42 ./deploy.sh
set -euo pipefail

HOST="${GLIDE_HOST:-deck@steamdeck.local}"

# Note: no --delete, so files renamed/removed on the mac will linger on the device.
rsync -av \
  --exclude='__pycache__' --exclude='.DS_Store' \
  src/ device config.example.json setup.md \
  "$HOST:frickpad/"

echo
echo "Deployed to $HOST:~/frickpad/"
echo "Diagnostics:  ssh -t $HOST 'cd frickpad && sudo PYTHONPATH=. python3 -m frickpad.diag'"
echo "Run daemon:   ssh -t $HOST 'cd frickpad && sudo PYTHONPATH=. python3 -m frickpad.glide'"
