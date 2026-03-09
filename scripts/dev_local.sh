#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-8501}"
INIT_ONLY="false"
SKIP_INSTALL="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --init-only)
      INIT_ONLY="true"
      shift
      ;;
    --skip-install)
      SKIP_INSTALL="true"
      shift
      ;;
    --port)
      PORT="${2:-8501}"
      shift 2
      ;;
    *)
      echo "Unknown argument: $1" >&2
      echo "Usage: bash scripts/dev_local.sh [--init-only] [--skip-install] [--port 8501]" >&2
      exit 1
      ;;
  esac
done

cd "$ROOT_DIR"
export DATABASE_URL="${DATABASE_URL:-sqlite:///./data/amazon_selection.db}"
export SCAN_PIPELINE_MODE="${SCAN_PIPELINE_MODE:-hybrid}"
export AMAZON_SCAN_MODE="${AMAZON_SCAN_MODE:-http_html}"
export SELLER_SPRITE_SCAN_MODE="${SELLER_SPRITE_SCAN_MODE:-product_research_api}"
export SELLER_SPRITE_VALIDATION_MODE="${SELLER_SPRITE_VALIDATION_MODE:-browser_rpa}"
export GOOGLE_TRENDS_MODE="${GOOGLE_TRENDS_MODE:-live}"
export SCAN_LIMIT_PER_SOURCE="${SCAN_LIMIT_PER_SOURCE:-60}"

if [[ "$SKIP_INSTALL" != "true" ]]; then
  if ! python3 -c "import streamlit" >/dev/null 2>&1; then
    echo "Installing dependencies..."
    python3 -m pip install --user -r requirements.txt
  fi
fi

echo "Initializing database..."
python3 -m src.db.init_db --with-seed --allow-existing

if [[ "$INIT_ONLY" == "true" ]]; then
  echo "Initialization completed."
  exit 0
fi

echo "Starting Streamlit on port ${PORT}..."
exec python3 -m streamlit run app.py --server.port "${PORT}"
