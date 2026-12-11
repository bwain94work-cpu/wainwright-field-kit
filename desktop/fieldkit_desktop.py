#!/usr/bin/env python3
"""Native desktop shell for Wainwright Field Kit.

The existing Field Kit server still does the work. This shell starts it on
127.0.0.1 and shows the same interface in a native window through pywebview.
Use --browser for the old browser-tab mode, or for a rescue stick where a
native window is not available.

Examples:
  python3 desktop/fieldkit_desktop.py --app-root "/path/to/FieldKit"
  python3 desktop/fieldkit_desktop.py --app-root "/path/to/FieldKit" --browser
  python3 desktop/fieldkit_desktop.py --app-root "/path/to/FieldKit" --smoke-test
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

APP_NAME = "Wainwright Field Kit"
APP_FILES = ("handykit", "handykit.py", "LEGAL", "docs", "README.md")


def bundled_root() -> Path:
    """Return the app folder inside a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return base / "app"


def user_data_root() -> Path:
    """Return the per-user folder for the app copy and its .handykit data."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "Wainwright" / "FieldKit"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Wainwright" / "FieldKit"
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "wainwright" / "fieldkit"


def source_version(source: Path) -> str:
    text = (source / "handykit" / "__init__.py").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip("'\"")
    return "unknown"


def install_app_copy(source: Path) -> Path:
    """Copy the bundled app into the writable user folder, keeping .handykit."""
    target = user_data_root() / "app"
    marker = target / ".fieldkit-app-version"
    version = source_version(source)
    try:
        current = marker.read_text(encoding="utf-8").strip()
    except OSError:
        current = ""

    target.mkdir(parents=True, exist_ok=True)
    if current != version:
        for name in APP_FILES:
            src = source / name
            dst = target / name
            if src.is_dir():
                shutil.copytree(src, dst, dirs_exist_ok=True)
            elif src.is_file():
                shutil.copy2(src, dst)
        marker.write_text(version, encoding="utf-8")
    return target


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Wainwright Field Kit desktop shell")
    parser.add_argument(
        "--app-root",
        default="",
        help="Field Kit app folder (the folder that holds handykit.py)",
    )
    parser.add_argument("--port", type=int, default=8787, help="First local port to try")
    parser.add_argument("--browser", action="store_true", help="Open the system browser instead of a native window")
    parser.add_argument("--debug", action="store_true", help="Show the webview developer tools")
    parser.add_argument(
        "--gui",
        choices=["auto", "gtk", "qt", "edgechromium", "cocoa"],
        default="auto",
        help="Webview backend. auto lets pywebview choose.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Start the server, fetch the page, print the status and exit. No window.",
    )
    return parser.parse_args(argv)


def resolve_app_root(raw: str) -> Path:
    if raw:
        return Path(raw).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return install_app_copy(bundled_root().resolve())
    raise SystemExit(
        "Set --app-root to the Field Kit folder when running from source. "
        "A packaged build installs its own app copy under the user data folder."
    )


def load_app(app_root: Path):
    if not (app_root / "handykit" / "server.py").is_file():
        raise SystemExit(f"Not a Field Kit app folder: {app_root}")
    sys.path.insert(0, str(app_root))
    from handykit import __version__  # noqa: PLC0415
    from handykit import license as license_mod  # noqa: PLC0415
    from handykit.server import create_server  # noqa: PLC0415

    return __version__, license_mod, create_server


def ensure_license(app_root: Path, license_mod, version: str) -> bool:
    try:
        license_mod.ensure(app_root, app_version=version)
        return True
    except license_mod.LicenseMissing:
        print("Field Kit needs a licence key on this computer.")
        print("Activate it first with: python3 handykit.py --activate HK-XXXX-XXXX-XXXX-XXXX-XXXX")
        return False
    except license_mod.LicenseError as exc:
        print(f"Licence error: {exc.message}")
        print("Check the key with: python3 handykit.py --license-status")
        return False


def run_browser(server, url: str) -> int:
    import webbrowser  # noqa: PLC0415

    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


def run_window(server, url: str, gui: str, debug: bool) -> int:
    try:
        import webview  # noqa: PLC0415
    except ImportError:
        print("pywebview is missing. Install desktop/requirements.txt, or run with --browser.")
        server.server_close()
        return 2

    thread = threading.Thread(target=server.serve_forever, name="fieldkit-http", daemon=True)
    thread.start()
    webview.create_window(
        APP_NAME,
        url,
        width=1280,
        height=860,
        min_size=(980, 640),
        background_color="#0B0F1C",
        text_select=True,
    )
    try:
        webview.start(debug=debug, gui=None if gui == "auto" else gui)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    app_root = resolve_app_root(args.app_root)
    version, license_mod, create_server = load_app(app_root)

    if not args.smoke_test and not ensure_license(app_root, license_mod, version):
        return 2

    server = create_server(app_root, host="127.0.0.1", port=args.port)
    host, port = server.server_address[:2]
    url = f"http://127.0.0.1:{port}/"
    print(f"{APP_NAME} {version}")
    print(f"App folder: {app_root}")
    print(f"Local URL: {url}")
    sys.stdout.flush()

    if args.smoke_test:
        thread = threading.Thread(target=server.serve_forever, name="fieldkit-smoke", daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                body = response.read(4096)
            ok = response.status == 200 and b"Field Kit" in body
            print(f"smoke: status={response.status} fieldkit={ok}")
            return 0 if ok else 1
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    if args.browser:
        return run_browser(server, url)
    return run_window(server, url, args.gui, args.debug)


if __name__ == "__main__":
    raise SystemExit(main())
