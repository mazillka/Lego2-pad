#!/usr/bin/env bash
# Deploy ggglide sources to the device. Usage:
#   GLIDE_HOST=deck@192.168.1.42 ./deploy.sh
set -euo pipefail

HOST="${GLIDE_HOST:-deck@steamdeck.local}"

rsync -av --delete \
  src/ config.example.json setup.md \
  "$HOST:ggglide/"

echo
echo "Deployed to $HOST:~/ggglide/"
echo "Diagnostics:  ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.diag'"
echo "Run daemon:   ssh -t $HOST 'cd ggglide && sudo PYTHONPATH=. python3 -m ggglide.glide'"
