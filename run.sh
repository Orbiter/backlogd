#!/bin/zsh

set -euo pipefail

SCRIPT_DIR="${0:A:h}"
cd "$SCRIPT_DIR"

PYTHON_BIN="python"
if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
fi

export PYTHONPATH="${PYTHONPATH:-src}"
export BACKLOGD_PROJECT_CONFIG="${BACKLOGD_PROJECT_CONFIG:-projects/backlogd/config.json}"
export BACKLOGD_PORT="${BACKLOGD_PORT:-5001}"
export BACKLOGD_DEBUG="${BACKLOGD_DEBUG:-1}"

exec "$PYTHON_BIN" -m backlogd.web
