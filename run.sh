#!/bin/sh
set -eu

cd "$(dirname "$0")"

case "${1:-}" in
--scheduled|--force|"")
  INTERVAL_DAYS="${BETTER_MORNING_RUN_INTERVAL_DAYS:-1}"
  if [ ! -x ".venv/bin/python" ]; then
    echo "Missing .venv. Run: python3 -m venv .venv && .venv/bin/python -m pip install uv && .venv/bin/uv sync" >&2
    exit 1
  fi
  if [ "${1:-}" = "--scheduled" ]; then
    .venv/bin/python scripts/run_if_due.py --root "$(pwd)" --calendar-day -- ./run.sh --execute
  elif [ "${1:-}" = "--force" ]; then
    .venv/bin/python scripts/run_if_due.py --root "$(pwd)" --interval-days "$INTERVAL_DAYS" --force -- ./run.sh --execute
  else
    .venv/bin/python scripts/run_if_due.py --root "$(pwd)" --interval-days 0 -- ./run.sh --execute
  fi
  exit $?
  ;;
--execute)
  shift
  ;;
*)
  echo "Unknown option: $1" >&2
  exit 2
  ;;
esac

ENV_FILE=".env.local"

if [ ! -f "$ENV_FILE" ]; then
  echo "Missing $ENV_FILE. Create it from .env.local.example and fill in your local secrets." >&2
  exit 1
fi

set -a
. "./$ENV_FILE"
set +a

if [ "${BETTER_MORNING_CLEAR_LOGS_ON_RUN:-0}" = "1" ]; then
  : > run.log
  : > run.err.log
fi

export PYTHONPATH="src:${PYTHONPATH:-}"
export PYTHONUNBUFFERED=1

if [ ! -x ".venv/bin/python" ]; then
  echo "Missing .venv. Run: python3 -m venv .venv && .venv/bin/python -m pip install uv && .venv/bin/uv sync" >&2
  exit 1
fi

if ! .venv/bin/python scripts/cleanup_old_data.py --tiered --days 90 --temp-days 14; then
  .venv/bin/python -c 'from better_morning.delivery.failure_notification import notify_generation_failure; notify_generation_failure(RuntimeError("History cleanup failed; digest generation did not start."))' || true
  exit 1
fi
.venv/bin/python run_local.py
