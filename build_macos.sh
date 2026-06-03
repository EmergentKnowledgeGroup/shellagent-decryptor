#!/usr/bin/env bash
#
# Build a macOS .app and package it into a .dmg installer.
# MUST be run on macOS (uses PyInstaller's .app bundling + hdiutil).
#
# Usage:
#   chmod +x build_macos.sh
#   ./build_macos.sh
#
# Output:
#   dist/ShellAgentDecryptor.dmg   <- drag-to-Applications installer
#
set -euo pipefail

APP_NAME="ShellAgent Decryptor"
BUNDLE_ID="com.shellagent.decryptor"
DMG_NAME="ShellAgentDecryptor.dmg"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [[ "$(uname)" != "Darwin" ]]; then
  echo "ERROR: this script must run on macOS (needs hdiutil + .app bundling)." >&2
  exit 1
fi

echo "==> Python: $(python3 --version)"

# 1) Isolated build environment
python3 -m venv .venv-build
# shellcheck disable=SC1091
source .venv-build/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 2) Build the .app bundle (windowed = no terminal window)
rm -rf build dist
pyinstaller --noconfirm --clean --windowed \
  --name "$APP_NAME" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --collect-submodules PIL \
  gui.py

APP_PATH="dist/$APP_NAME.app"
if [[ ! -d "$APP_PATH" ]]; then
  echo "ERROR: build failed, $APP_PATH not found." >&2
  exit 1
fi

# 3) Ad-hoc code-sign so it launches more smoothly (not notarized).
codesign --force --deep --sign - "$APP_PATH" || \
  echo "WARN: ad-hoc codesign failed (app still works; see README Gatekeeper note)."

# 4) Stage a drag-to-Applications layout and build a compressed .dmg
STAGING="dist/dmg-staging"
rm -rf "$STAGING"
mkdir -p "$STAGING"
cp -R "$APP_PATH" "$STAGING/"
ln -s /Applications "$STAGING/Applications"

rm -f "dist/$DMG_NAME"
hdiutil create \
  -volname "$APP_NAME" \
  -srcfolder "$STAGING" \
  -ov -format UDZO \
  "dist/$DMG_NAME"

rm -rf "$STAGING"
deactivate || true

echo ""
echo "==> Done:  dist/$DMG_NAME"
echo "    Open it, drag '$APP_NAME' to Applications."
echo "    First launch: right-click the app -> Open (unsigned app)."
