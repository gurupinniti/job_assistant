#!/bin/bash
# Hirelark launcher. The first launch sets up a private Python in Application Support.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
SUPPORT="$HOME/Library/Application Support"
DATA="$SUPPORT/Hirelark"
OLD="$SUPPORT/QuickJob"
LOG="$DATA/hirelark.log"
RUNTIME="$DATA/runtime"
VENV="$RUNTIME/venv"
NOTICE=""
alert() { /usr/bin/osascript -e 'on run a' -e 'display alert (item 1 of a) message (item 2 of a)' -e 'end run' "$1" "$2" >/dev/null 2>&1; }
hide_notice() { [ -n "$NOTICE" ] && kill "$NOTICE" 2>/dev/null; NOTICE=""; }
stop() { hide_notice; alert "Hirelark could not finish setting up" "$1"; exit 1; }

# Bring over data saved under the app's earlier name
if [ -d "$OLD" ] && [ ! -d "$DATA" ]; then
  if /usr/bin/pgrep -u "$(id -u)" -f "desktop_app\.py" >/dev/null; then
    alert "Please quit QuickJob first" "Then open Hirelark again. Your settings and applications will be brought over."
    exit 1
  fi
  mv "$OLD" "$DATA" || { alert "Hirelark could not finish setting up" "Your QuickJob data could not be moved."; exit 1; }
  [ -f "$DATA/quickjob.sqlite3" ] && mv "$DATA/quickjob.sqlite3" "$DATA/hirelark.sqlite3"
  rm -rf "$RUNTIME" "$DATA/quickjob.log"
fi
mkdir -p "$RUNTIME" "$DATA/cache"

WANT="$(/usr/bin/shasum -a 256 < "$RES/app/requirements.txt")"
if [ ! -x "$VENV/bin/python" ] || [ "$(cat "$RUNTIME/ready" 2>/dev/null)" != "$WANT" ]; then
  if ! mkdir "$RUNTIME/setup.lock" 2>/dev/null; then
    if /usr/bin/pgrep -u "$(id -u)" -f "Hirelark.app/Contents/Resources/setup\.sh" >/dev/null; then exit 0; fi
  fi
  /usr/bin/osascript -e 'display dialog "Setting up Hirelark. This takes a few minutes the first time and needs the internet. Hirelark opens by itself when it is ready." with title "Hirelark" buttons {"Hide"} default button 1 giving up after 1800' >/dev/null 2>&1 &
  NOTICE=$!
  /bin/bash "$RES/setup.sh" "$RES/app" "$RUNTIME" >"$DATA/setup.log" 2>&1
  code=$?
  rm -rf "$RUNTIME/setup.lock"
  case $code in
    0) echo "$WANT" > "$RUNTIME/ready" ;;
    3) stop "Install Python 3.13 from python.org/downloads, then open Hirelark again." ;;
    *) stop "Check your internet connection and open Hirelark again. Details are in Library/Application Support/Hirelark/setup.log" ;;
  esac
  hide_notice
fi

export PYTHONPYCACHEPREFIX="$DATA/cache"
cd "$DATA" || exit 1
exec "$VENV/bin/python" "$RES/app/desktop_app.py" >"$LOG" 2>&1
