# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Field Kit native shell.

Set FIELDKIT_APP_ROOT to the Field Kit app folder before running:
  FIELDKIT_APP_ROOT="/path/to/FieldKit" pyinstaller desktop/fieldkit.spec

The spec bundles the app source as data, not as a second source tree. The
native shell finds it at sys._MEIPASS/app when frozen.
"""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

HERE = Path(SPECPATH)
APP_ROOT = Path(os.environ.get("FIELDKIT_APP_ROOT", "")).expanduser().resolve()
if not (APP_ROOT / "handykit" / "server.py").is_file():
    raise SystemExit("Set FIELDKIT_APP_ROOT to the Field Kit app folder")

sys.path.insert(0, str(APP_ROOT))

datas = [
    (APP_ROOT / "handykit", "app/handykit"),
    (APP_ROOT / "handykit.py", "app"),
    (APP_ROOT / "LEGAL", "app/LEGAL"),
    (APP_ROOT / "docs", "app/docs"),
    (APP_ROOT / "README.md", "app"),
]
datas = [(str(src), dst) for src, dst in datas if Path(src).exists()]

hiddenimports = collect_submodules("handykit") + [
    "webview.platforms.gtk",
    "webview.platforms.qt",
    "webview.platforms.edgechromium",
    "webview.platforms.cocoa",
]

a = Analysis(
    [str(HERE / "fieldkit_desktop.py")],
    pathex=[str(APP_ROOT), str(HERE)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PyQt5",
        "PyQt6",
        "PySide2",
        "tkinter",
        "numpy",
        "PIL",
        "scipy",
        "pandas",
        "matplotlib",
        "setuptools",
        "pkg_resources",
        "jaraco",
    ],
    noarchive=False,
)

# PyInstaller's GTK hook collects every cursor and icon theme, which adds about
# 800 MB. The desktop already supplies cursors and icons. Keep the GLib schemas
# and drop only the icon, theme and font trees.
a.datas = [
    entry
    for entry in a.datas
    if not str(entry[0]).replace("\\", "/").startswith(("share/icons", "share/themes", "share/fonts"))
]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FieldKit",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="FieldKit",
)
