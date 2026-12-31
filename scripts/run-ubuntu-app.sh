#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 /path/to/nexstep|Nexstep-x.y.z-x86_64.AppImage [extra Electron args]" >&2
  exit 2
fi
APP=$1
shift
if [[ ! -f $APP || ! -x $APP ]]; then
  echo "Application is missing or not executable: $APP" >&2
  exit 1
fi
export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
export GALLIUM_DRIVER="${GALLIUM_DRIVER:-llvmpipe}"
export JOB_AUTO_BACKEND_TIMEOUT_MS="${JOB_AUTO_BACKEND_TIMEOUT_MS:-120000}"
ARGS=(--no-sandbox --disable-gpu-compositing --in-process-gpu --enable-logging=stderr)
if [[ $APP == *.AppImage && ${NEXSTEP_APPIMAGE_EXTRACT:-1} == 1 ]]; then ARGS+=(--appimage-extract-and-run); fi
echo "[Nexstep] Ubuntu/WSL software-rendered launcher: $APP"
exec "$APP" "${ARGS[@]}" "$@"
