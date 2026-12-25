#!/bin/bash
# Builds JobLark.app. Usage: build_app.sh [output folder]   (default: mac/dist)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$HERE/dist}"
APP="$OUT/JobLark.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/app"
cp "$HERE/bundle/Info.plist" "$APP/Contents/"
cp "$HERE/bundle/launcher.sh" "$APP/Contents/MacOS/JobLark"
cp "$HERE/bundle/setup.sh" "$APP/Contents/Resources/"
cp "$HERE/../quick_job_backend/assets/JobLark.icns" "$APP/Contents/Resources/"
( cd "$HERE/../quick_job_backend" && tar --exclude=tests --exclude=__pycache__ -cf - . ) | tar -C "$APP/Contents/Resources/app" -xf -
chmod +x "$APP/Contents/MacOS/JobLark" "$APP/Contents/Resources/setup.sh"
echo "Built $APP"
