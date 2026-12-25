#!/bin/bash
# JobLark launcher. The first launch sets up a private Python in Application Support.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
SUPPORT="$HOME/Library/Application Support"
DATA="$SUPPORT/JobLark"
LOG="$DATA/joblark.log"
RUNTIME="$DATA/runtime"
VENV="$RUNTIME/venv"
NOTICE=""
alert() { /usr/bin/osascript -e 'on run a' -e 'display alert (item 1 of a) message (item 2 of a)' -e 'end run' "$1" "$2" >/dev/null 2>&1; }
hide_notice() { [ -n "$NOTICE" ] && kill "$NOTICE" 2>/dev/null; NOTICE=""; }
stop() { hide_notice; alert "JobLark could not finish setting up" "$1"; exit 1; }

# Bring over data saved under the app's earlier names
for NAME in Hirelark QuickJob; do
  OLD="$SUPPORT/$NAME"
  [ -d "$OLD" ] && [ ! -d "$DATA" ] || continue
  if /usr/bin/pgrep -u "$(id -u)" -f "desktop_app\.py" >/dev/null; then
    alert "Please quit $NAME first" "Then open JobLark again. Your settings and applications will be brought over."
    exit 1
  fi
  mv "$OLD" "$DATA" || { alert "JobLark could not finish setting up" "Your $NAME data could not be moved."; exit 1; }
  for DB in hirelark quickjob; do
    [ -f "$DATA/$DB.sqlite3" ] && mv "$DATA/$DB.sqlite3" "$DATA/joblark.sqlite3"
  done
  rm -rf "$RUNTIME" "$DATA/quickjob.log" "$DATA/hirelark.log"
done
mkdir -p "$RUNTIME" "$DATA/cache"

WANT="$(/usr/bin/shasum -a 256 < "$RES/app/requirements.txt")"
if [ ! -x "$VENV/bin/python" ] || [ "$(cat "$RUNTIME/ready" 2>/dev/null)" != "$WANT" ]; then
  if ! mkdir "$RUNTIME/setup.lock" 2>/dev/null; then
    if /usr/bin/pgrep -u "$(id -u)" -f "JobLark.app/Contents/Resources/setup\.sh" >/dev/null; then exit 0; fi
  fi
  /usr/bin/osascript -e 'display dialog "Setting up JobLark. This takes a few minutes the first time and needs the internet. JobLark opens by itself when it is ready." with title "JobLark" buttons {"Hide"} default button 1 giving up after 1800' >/dev/null 2>&1 &
  NOTICE=$!
  /bin/bash "$RES/setup.sh" "$RES/app" "$RUNTIME" >"$DATA/setup.log" 2>&1
  code=$?
  rm -rf "$RUNTIME/setup.lock"
  case $code in
    0) echo "$WANT" > "$RUNTIME/ready" ;;
    3) stop "Install Python 3.13 from python.org/downloads, then open JobLark again." ;;
    *) stop "Check your internet connection and open JobLark again. Details are in Library/Application Support/JobLark/setup.log" ;;
  esac
  hide_notice
fi

export PYTHONPYCACHEPREFIX="$DATA/cache"
cd "$DATA" || exit 1
exec "$VENV/bin/python" "$RES/app/desktop_app.py" >"$LOG" 2>&1
