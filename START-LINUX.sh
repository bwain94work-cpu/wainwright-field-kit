#!/usr/bin/env sh
# Field Kit Setup — Linux launcher.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Field Kit Setup needs Python 3.9 or newer."
  echo "Install python3 with your package manager, then run this file again."
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] > (3, 8) else 1)' 2>/dev/null; then
  echo "Field Kit Setup needs Python 3.9 or newer. This system has an older python3."
  echo "Install a newer python3 with your package manager, then run this file again."
  exit 1
fi
exec python3 fieldkit_setup.py "$@"
