# Native desktop shell

This folder turns the existing Field Kit local server into an installed desktop
window. It does not rewrite the app. The server still binds to `127.0.0.1`; the
window is a native webview, not a browser tab.

## Run from source

```sh
python3 -m pip install --target .build/pydeps -r desktop/requirements.txt
PYTHONPATH=.build/pydeps python3 desktop/fieldkit_desktop.py \
  --app-root "/path/to/FieldKit"
```

On Linux, `python3-gi` and `libwebkit2gtk-4.1-0` must be installed. If the
window is blank on WebKitGTK 2.52, install `desktop/requirements-linux-qt.txt`
and add `--gui qt`.

## Browser fallback

```sh
PYTHONPATH=.build/pydeps python3 desktop/fieldkit_desktop.py \
  --app-root "/path/to/FieldKit" --browser
```

## Smoke test

The smoke test starts the server, fetches the page and exits. It does not open a
window and does not need a licence.

```sh
PYTHONPATH=.build/pydeps python3 desktop/fieldkit_desktop.py \
  --app-root "/path/to/FieldKit" --smoke-test
```

## Build the Linux package

```sh
FIELDKIT_APP_ROOT="/path/to/FieldKit" sh desktop/build_linux.sh
```

The output is `dist/fieldkit_<version>_<arch>.deb`. Install it with:

```sh
sudo apt install ./dist/fieldkit_<version>_<arch>.deb
```

The package installs to `/opt/fieldkit`, adds `/usr/bin/fieldkit` and a desktop
entry. It does not start the app during install.

On this machine, `pkexec` is not setuid root, so the system install is blocked.
The 1.5.0 build is installed user-local at `~/.local/opt/fieldkit` instead, with
`~/.local/bin/fieldkit` and a menu entry in `~/.local/share/applications`.

Do not use `gnome-screenshot -w` to capture the window on Cinnamon 6.6.9. It
crashed Cinnamon in `grab_window_screenshot` during the first check; the app
itself stayed up. Use a different capture path for release screenshots.

## Build Windows and macOS

PyInstaller is not a cross-compiler. Build on each system:

- Windows: run the same spec with `FIELDKIT_APP_ROOT` set, then wrap
  `dist/desktop/FieldKit` with Inno Setup or WiX.
- macOS: use py2app for a signed `.app`, then sign and notarize it. See
  `docs/NATIVE-DESKTOP.md`.

## What is still needed

The packaged app copies its bundled source into the user data folder on first
run, because the current app writes `.handykit` beside its code. That keeps
`/opt/fieldkit` read-only. The first native release still needs a licence
dialog, a single-instance lock, a native menu, an update check and signed
installers. The plan in `docs/NATIVE-DESKTOP.md` lists the phases and acceptance
tests.
