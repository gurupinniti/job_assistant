#!/bin/bash
# Usage: setup.sh <app folder> <runtime folder>. Exit 3 means no usable Python was found.
set -eo pipefail
APP_CODE="$1"; RUNTIME="$2"; NEW="$RUNTIME/venv"
rm -rf "$NEW" "$RUNTIME/ready"
PYTHON=""
for v in 3.13 3.12; do
  for p in "/Library/Frameworks/Python.framework/Versions/$v/bin/python$v" "/opt/homebrew/bin/python$v" "/usr/local/bin/python$v" "$(command -v python$v || true)"; do
    if [ -x "$p" ] && "$p" -c 'import venv, ensurepip' 2>/dev/null; then PYTHON="$p"; break 2; fi
  done
done
if [ -n "$PYTHON" ]; then
  echo "Using $PYTHON"
  "$PYTHON" -m venv "$NEW"
  "$NEW/bin/python" -m pip install --disable-pip-version-check -r "$APP_CODE/requirements.txt"
else
  xcode-select -p >/dev/null 2>&1 || exit 3
  echo "Getting a private copy of Python"
  /usr/bin/python3 -m venv "$RUNTIME/bootstrap"
  "$RUNTIME/bootstrap/bin/python" -m pip install --disable-pip-version-check uv
  export UV_PYTHON_INSTALL_DIR="$RUNTIME/python"
  "$RUNTIME/bootstrap/bin/uv" venv --python-preference only-managed --python 3.13 "$NEW"
  "$RUNTIME/bootstrap/bin/uv" pip install --python "$NEW/bin/python" -r "$APP_CODE/requirements.txt"
fi
"$NEW/bin/python" -c 'import fastapi, pymupdf, keyring, playwright, webview'
if [ ! -d "/Applications/Google Chrome.app" ]; then
  "$NEW/bin/python" -m playwright install chromium
fi
echo "Ready"
