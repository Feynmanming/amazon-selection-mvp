#!/bin/zsh
set -euo pipefail

ROOT="/Users/feynman/Documents/codex"
cd "$ROOT"

export PYTHONPYCACHEPREFIX="$ROOT/data/.pycache"

python3 -m src.tasks.scheduler --execute
