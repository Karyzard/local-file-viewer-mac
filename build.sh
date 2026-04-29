#!/usr/bin/env bash
set -euo pipefail

# One-shot build script. Produces dist/lfv.app.
# Re-run after every code change.

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

echo "==> Installing build dependencies"
"$PYTHON" -m pip install --upgrade rumps py2app >/dev/null

if [[ -d build ]]; then
  echo "==> Removing stale build/"
  rm -rf build
fi
if [[ -d dist ]]; then
  echo "==> Removing stale dist/"
  rm -rf dist
fi

echo "==> Building .app bundle"
"$PYTHON" setup.py py2app

echo
echo "Done."
echo "  Output: $(pwd)/dist/lfv.app"
echo
echo "Install with:"
echo "  cp -r dist/lfv.app /Applications/"
echo "  open /Applications/lfv.app"
