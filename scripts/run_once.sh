#!/bin/zsh
set -eu

SCRIPT_DIR="${0:A:h}"
SERVICE_DIR="${AGENCY_DOC_BOT_HOME:-$SCRIPT_DIR}"
CONFIG_PATH="${AGENCY_DOC_BOT_CONFIG:-$SERVICE_DIR/config.toml}"
PYTHON_BIN="${AGENCY_DOC_BOT_PYTHON:-$SERVICE_DIR/.venv/bin/python}"

export PATH="$SERVICE_DIR/.venv/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONUNBUFFERED=1
export PYTHONPATH="$SERVICE_DIR"

cd "$SERVICE_DIR"
exec "$PYTHON_BIN" -m agency_doc_bot \
  --config "$CONFIG_PATH" \
  --env-file "$SERVICE_DIR/.env.local" \
  --apply
