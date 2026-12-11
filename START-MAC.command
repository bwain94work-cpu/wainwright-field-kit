#!/bin/sh
# Field Kit Setup - macOS launcher. Double-click this file, or run: sh START-MAC.command
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Field Kit Setup needs Python 3.9 or newer."
  echo "Install it from https://www.python.org/downloads/macos/"
  echo "Then double-click START-MAC.command again."
  open "https://www.python.org/downloads/macos/" 2>/dev/null || true
  printf "Press Return to close. "
  read _ || true
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] > (3, 8) else 1)' 2>/dev/null; then
  echo "Field Kit Setup needs Python 3.9 or newer. This Mac has an older python3."
  echo "Install the current Python from https://www.python.org/downloads/macos/"
  open "https://www.python.org/downloads/macos/" 2>/dev/null || true
  printf "Press Return to close. "
  read _ || true
  exit 1
fi
exec python3 fieldkit_setup.py "$@"
