#!/usr/bin/env bash
# Deploy ggglide sources to the device. Usage:
#   GLIDE_HOST=deck@192.168.1.42 ./deploy.sh
set -euo pipefail

HOST="${GLIDE_HOST:-deck@steamdeck.local}"

# Note: no --delete, so files renamed/removed on the mac will linger on the device.
rsync -av \
  --exclude='__pycache__' --exclude='.DS_Store' \
  src/ device config.example.json setup.md \
  "$HOST:ggglide/"

echo
echo "Deployed to $HOST:~/ggglide/"
echo "Diagnostics:  ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag'"
echo "Run daemon:   ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.glide'"
