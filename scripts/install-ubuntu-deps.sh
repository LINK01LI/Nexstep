#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This installer supports Ubuntu/Linux only." >&2
  exit 1
fi
if [[ -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  source /etc/os-release
  if [[ "${ID:-}" != "ubuntu" && "${ID_LIKE:-}" != *debian* ]]; then
    echo "Warning: this dependency list is tested on Ubuntu 24.04 (noble)." >&2
  fi
fi

SUDO=()
if [[ "$(id -u)" -ne 0 ]]; then
  if ! command -v sudo >/dev/null 2>&1; then
    echo "Run as root or install sudo, then rerun this script." >&2
    exit 1
  fi
  SUDO=(sudo)
fi

export DEBIAN_FRONTEND=noninteractive
"${SUDO[@]}" apt-get update
"${SUDO[@]}" apt-get install -y --no-install-recommends \
  ca-certificates curl git build-essential python3 python3-venv python3-pip \
  libgtk-3-0 libnss3 libasound2t64 libgbm1 libxss1 libatk-bridge2.0-0 \
  libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
  libx11-xcb1 libxcb-dri3-0 libcups2 fonts-noto-cjk
"${SUDO[@]}" apt-get install -y --no-install-recommends \
  libnotify4 libxtst6 xdg-utils libatspi2.0-0 libuuid1 libsecret-1-0 \
  libfuse2 patchelf desktop-file-utils chromium-browser xvfb

python3 -c 'import sys; assert sys.version_info >= (3, 12), "Python 3.12+ is required"'

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Node.js 20+ and npm are required. Install them from NodeSource or nvm." >&2
  exit 1
fi
node -e 'const major=Number(process.versions.node.split(".")[0]); if(major<20) process.exit(1)'
echo "[Nexstep] Ubuntu build/runtime dependencies installed."
