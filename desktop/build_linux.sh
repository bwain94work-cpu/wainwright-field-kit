#!/usr/bin/env sh
# Build the Linux native Field Kit package.
#
# Usage:
#   FIELDKIT_APP_ROOT="/path/to/FieldKit" sh desktop/build_linux.sh
#
# Output:
#   dist/desktop/FieldKit/                 PyInstaller bundle
#   dist/fieldkit_<version>_<arch>.deb     Debian package
#
# The script does not install the package. Install it with:
#   sudo apt install ./dist/fieldkit_<version>_<arch>.deb
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO=$(dirname "$HERE")
APP_ROOT=${FIELDKIT_APP_ROOT:-}
if [ -z "$APP_ROOT" ] || [ ! -f "$APP_ROOT/handykit/server.py" ]; then
  echo "Set FIELDKIT_APP_ROOT to the Field Kit app folder." >&2
  exit 2
fi
APP_ROOT=$(CDPATH= cd -- "$APP_ROOT" && pwd)

command -v python3 >/dev/null 2>&1 || { echo "python3 is missing." >&2; exit 2; }
command -v dpkg-deb >/dev/null 2>&1 || { echo "dpkg-deb is missing." >&2; exit 2; }

VERSION=$(python3 - "$APP_ROOT" <<'PY'
import re
import sys
from pathlib import Path
text = (Path(sys.argv[1]) / "handykit" / "__init__.py").read_text(encoding="utf-8")
match = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", text)
print(match.group(1) if match else "0.0.0")
PY
)
ARCH=$(dpkg --print-architecture)
BUILD="$REPO/.build"
DEPS="$BUILD/pydeps"
DIST="$REPO/dist/desktop"

mkdir -p "$BUILD" "$DIST"
if [ ! -d "$DEPS/PyInstaller" ]; then
  python3 -m pip install --disable-pip-version-check --no-warn-script-location \
    --target "$DEPS" -r "$HERE/requirements.txt"
fi

if [ "${FIELDKIT_SKIP_BUILD:-0}" != "1" ]; then
  PYTHONPATH="$DEPS${PYTHONPATH:+:$PYTHONPATH}" \
  FIELDKIT_APP_ROOT="$APP_ROOT" \
    python3 -m PyInstaller \
    --clean --noconfirm \
    --distpath "$DIST" \
    --workpath "$BUILD/pyinstaller" \
    "$HERE/fieldkit.spec"
fi

# dpkg-deb rejects the 0777 mode that the NTFS data disk forces on folders.
# Assemble the package on the system temp disk (ext4), then copy the .deb back.
PKG=$(mktemp -d "${TMPDIR:-/tmp}/fieldkit-deb.XXXXXX")
trap 'rm -rf "$PKG"' EXIT
mkdir -p "$PKG/DEBIAN" "$PKG/opt/fieldkit" "$PKG/usr/share/applications" \
  "$PKG/usr/share/icons/hicolor/scalable/apps" "$PKG/usr/bin"
cp -a "$DIST/FieldKit/." "$PKG/opt/fieldkit/"
cp "$HERE/fieldkit.desktop" "$PKG/usr/share/applications/fieldkit.desktop"
cp "$APP_ROOT/handykit/web/badge.svg" "$PKG/usr/share/icons/hicolor/scalable/apps/fieldkit.svg"
ln -s /opt/fieldkit/FieldKit "$PKG/usr/bin/fieldkit"
find "$PKG" -type d -exec chmod 0755 {} +
find "$PKG" -type f -exec chmod 0644 {} +
chmod 0755 "$PKG/opt/fieldkit/FieldKit"

cat > "$PKG/DEBIAN/control" <<EOF
Package: fieldkit
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Depends: libgtk-3-0 | libgtk-3-0t64, libwebkit2gtk-4.1-0, python3-gi
Maintainer: WainwrightsHandyStudios <wainwrightshandyman@gmail.com>
Description: Wainwright Field Kit
 A local file toolkit: organizer, duplicate finder, archiver, rescue ISO
 helper, system check, phone remote, themes and licence.
EOF
chmod 0644 "$PKG/DEBIAN/control"

DEB="$REPO/dist/fieldkit_${VERSION}_${ARCH}.deb"
dpkg-deb --build "$PKG" "$DEB" >/dev/null
printf 'Built %s\n' "$DEB"
printf 'Bundle: %s\n' "$DIST/FieldKit"
