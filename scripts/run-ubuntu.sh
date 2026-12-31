#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export JOB_AUTO_ROOT="${JOB_AUTO_ROOT:-$ROOT_DIR/.linux-workspace}"

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --disable-pip-version-check -e .
.venv/bin/python -m playwright install chromium

if [[ ! -f frontend/dist/index.html ]]; then
  npm --prefix frontend ci
  npm --prefix frontend run build
fi
if [[ ! -d desktop/node_modules/electron ]]; then
  npm --prefix desktop ci
fi

echo "[Nexstep] Isolated workspace: $JOB_AUTO_ROOT"
exec npm --prefix desktop start -- "$@"
