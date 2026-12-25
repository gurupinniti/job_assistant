#!/bin/bash
# Installs QuickJob Applier into ~/Applications. Run it again to update; your data is kept.
set -euo pipefail
SOURCE="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$HOME/Library/Application Support/QuickJob"
RUNTIME="$DATA/runtime"
APP="$HOME/Applications/QuickJob Applier.app"
fail() { echo; echo "Install stopped: $1"; exit 1; }
trap 'echo; echo "Install did not finish. The message above says why."' ERR

[ "$(uname)" = "Darwin" ] || fail "this installer is for macOS."
mkdir -p "$RUNTIME" "$HOME/Applications"
echo "Installing QuickJob Applier. The first time takes a few minutes."

PYTHON=""
for v in 3.13 3.12; do
  for p in "python$v" "/opt/homebrew/bin/python$v" "/usr/local/bin/python$v" "/Library/Frameworks/Python.framework/Versions/$v/bin/python$v"; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import venv, ensurepip' 2>/dev/null; then PYTHON="$p"; break 2; fi
  done
done

rm -rf "$RUNTIME/venv.new"
if [ -n "$PYTHON" ]; then
  "$PYTHON" -m venv "$RUNTIME/venv.new"
  "$RUNTIME/venv.new/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
  "$RUNTIME/venv.new/bin/python" -m pip install --quiet --disable-pip-version-check -r "$SOURCE/quick_job_backend/requirements.txt"
else
  # No suitable Python: use the one that comes with Apple's tools only to fetch a private copy.
  xcode-select -p >/dev/null 2>&1 || fail "install Python 3.13 from https://www.python.org/downloads/ and run this again."
  echo "Getting a private copy of Python for QuickJob Applier..."
  /usr/bin/python3 -m venv "$RUNTIME/bootstrap"
  "$RUNTIME/bootstrap/bin/python" -m pip install --quiet --disable-pip-version-check uv
  export UV_PYTHON_INSTALL_DIR="$RUNTIME/python"
  "$RUNTIME/bootstrap/bin/uv" venv --quiet --python-preference only-managed --python 3.13 "$RUNTIME/venv.new"
  "$RUNTIME/bootstrap/bin/uv" pip install --quiet --python "$RUNTIME/venv.new/bin/python" -r "$SOURCE/quick_job_backend/requirements.txt"
fi
"$RUNTIME/venv.new/bin/python" -c 'import fastapi, pymupdf, keyring, playwright, webview' || fail "a component is missing."

rm -rf "$RUNTIME/venv" "$RUNTIME/app"
mv "$RUNTIME/venv.new" "$RUNTIME/venv"
cp -R "$SOURCE/quick_job_backend" "$RUNTIME/app"
rm -rf "$RUNTIME/app/tests"

if [ ! -d "/Applications/Google Chrome.app" ]; then
  echo "Google Chrome isn't installed, so getting a browser for QuickJob Applier..."
  "$RUNTIME/venv/bin/python" -m playwright install chromium
fi

# Replace the copy installed under the app's short-lived earlier name, if there is one.
OLD="$HOME/Applications/QuickJob.app"
if grep -q "local.quickjob.app" "$OLD/Contents/Info.plist" 2>/dev/null; then rm -rf "$OLD"; fi
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$SOURCE/quick_job_backend/assets/QuickJob.icns" "$APP/Contents/Resources/"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>QuickJob Applier</string>
  <key>CFBundleDisplayName</key><string>QuickJob Applier</string>
  <key>CFBundleIdentifier</key><string>local.quickjob.app</string>
  <key>CFBundleVersion</key><string>3.0.0</string>
  <key>CFBundleShortVersionString</key><string>3.0.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>QuickJob Applier</string>
  <key>CFBundleIconFile</key><string>QuickJob</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSRequiresNativeExecution</key><true/>
  <key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cat > "$APP/Contents/MacOS/QuickJob Applier" <<'LAUNCH'
#!/bin/bash
DATA="$HOME/Library/Application Support/QuickJob"
cd "$DATA/runtime/app" || exit 1
"$DATA/runtime/venv/bin/python" desktop_app.py >"$DATA/quickjob.log" 2>&1
code=$?
if [ $code -ne 0 ]; then
  /usr/bin/osascript -e 'display alert "QuickJob Applier could not open" message "Details are in Library/Application Support/QuickJob/quickjob.log"' >/dev/null
fi
exit $code
LAUNCH
chmod +x "$APP/Contents/MacOS/QuickJob Applier"
touch "$APP"
trap - ERR
echo
echo "Done. QuickJob Applier is in the Applications folder inside your home folder."
open "$APP"
