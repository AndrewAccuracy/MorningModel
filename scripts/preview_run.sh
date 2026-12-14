#!/bin/sh
# Generate today's digest locally (no email) and open an HTML preview in the browser.
set -eu

cd "$(dirname "$0")/.."

ENV_FILE=".env.local"
if [ ! -f "$ENV_FILE" ]; then
  echo "Missing $ENV_FILE. Copy from .env.local.example and fill in API keys." >&2
  exit 1
fi

set -a
. "./$ENV_FILE"
set +a

# Preview mode disables all external delivery and history writes.
export BETTER_MORNING_DRY_RUN=1

export PYTHONPATH="src:${PYTHONPATH:-}"
export BETTER_MORNING_CLEAR_LOGS_ON_RUN=0

if [ ! -x ".venv/bin/python" ]; then
  echo "Missing .venv. Run: python3 -m venv .venv && .venv/bin/python -m pip install uv && .venv/bin/uv sync" >&2
  exit 1
fi

.venv/bin/python run_local.py

TODAY=$(.venv/bin/python -c 'from datetime import datetime, timezone; print(datetime.now(timezone.utc).date())')
HTML="outputs/previews/dry-run-digest-${TODAY}.html"

if [ ! -f "$HTML" ]; then
  echo "No preview file at $HTML — run may have failed. Check run-preview.log" >&2
  exit 1
fi

echo "Opening $HTML ..."
if command -v open >/dev/null 2>&1; then
  open "$HTML"
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$HTML"
else
  echo "file://$(pwd)/$HTML"
fi
