#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export JOB_AUTO_ROOT="${JOB_AUTO_ROOT:-$ROOT_DIR/.linux-build-smoke}"
# Mirrors are optional; official sources remain the default when unset.
export ELECTRON_MIRROR="${ELECTRON_MIRROR:-https://npmmirror.com/mirrors/electron/}"
export PLAYWRIGHT_DOWNLOAD_HOST="${PLAYWRIGHT_DOWNLOAD_HOST:-https://cdn.npmmirror.com/binaries/playwright}"

python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check --upgrade pip
.venv/bin/python -m pip install --disable-pip-version-check -e '.[dev]' pyinstaller
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
.venv/bin/python -m pytest -q
.venv/bin/python desktop/build_backend.py
npm --prefix desktop ci
npm --prefix desktop test
npm --prefix desktop run build:linux -- --publish never

echo "[Nexstep] Linux artifacts:"
printf '%s\n' desktop/dist/*.AppImage desktop/dist/*.deb
