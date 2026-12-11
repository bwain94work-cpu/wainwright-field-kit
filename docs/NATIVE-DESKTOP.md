# Field Kit native desktop plan

Status: plan and first shell, 11 December 2026.
Scope: turn the installed Field Kit from a local web page into a real desktop
application on Windows, macOS and Linux. Keep the portable USB copy and the
browser fallback.

## 1. The goal

A person downloads one installer, runs it, and gets a Field Kit icon in the
launcher. The app opens in its own window. No browser tab, no address bar and no
terminal window. The window closes to a stopped server. The files stay local.

The first native release must do these things:

- Install without Python on the target computer.
- Open a native window with the Field Kit interface.
- Keep the existing licence activation and weekly check.
- Keep the existing file tools, phone remote, themes and licence page.
- Work offline for the 14-day licence grace.
- Uninstall without deleting the user's files or journals.
- Keep the portable USB copy working with `python3 handykit.py`.

It must not do these things in the first release:

- Rewrite the file engine.
- Add cloud sync, telemetry or an account.
- Change the price, the licence or the 3-day return term.
- Format, partition or prepare a drive.
- Run with administrator rights by default.

## 2. Current state

The app is a Python 3.9+ standard-library program. `handykit/server.py` starts a
`ThreadingHTTPServer` on `127.0.0.1`, prints the URL and calls
`webbrowser.open(url)`. The interface is HTML, CSS and JavaScript in
`handykit/web`. The licence is checked before the server starts.

The current release is 1.5.0. The app source is not in the installer repository.
The installer repository holds the wizard, the licence, the build script and the
tests. `build_setup.py` copies an external app folder into the release payload.

The theme work is current with the studio site: six signature rooms, three
colorways each, the studio base, vertical rain with density and speed, and Tokyo
thunder. The app now has the same rain and thunder controls as the site.

## 3. Decision

Use **pywebview 6.2.1** for the native window and **PyInstaller 6.22.3** for the
bundle. Keep the existing Python server and interface.

Why this choice:

- pywebview uses the webview the operating system already has: WebView2 on
  Windows, WKWebView on macOS, WebKitGTK or Qt on Linux. The installer stays
  small.
- The existing interface, API and licence code stay in place.
- PyInstaller is mature, has a large hook library and builds a folder bundle
  that is easy to sign and inspect.
- The browser mode remains a one-flag fallback for rescue sticks and support.

Why not the alternatives:

| Option | Why not first |
| --- | --- |
| Electron | Reliable, but bundles Chromium. The installer grows by about 100 MB or more for a small utility. |
| Tauri 2 | Small installers and a good updater, but adds a Rust toolchain and a second build system. Linux still uses WebKitGTK. |
| Briefcase | Good for native Python GUI apps, but this app is a local web server with a browser interface. It would add a second packaging model without removing the server. |
| Nuitka | Good for compiled Python, but PyInstaller has the simpler path for a first native release. Nuitka can be a later performance option. |

The Linux exception: this computer has WebKitGTK 2.52.6. A known pywebview issue
reports a blank webview with WebKitGTK 2.52 and the Skia renderer. The plan uses
QtWebEngine through PySide6 as the Linux fallback, or pins WebKitGTK 2.44. Do not
ship a Linux build until the window is tested on this machine.

## 4. Architecture

```
FieldKit (native shell)
  |
  +-- starts handykit.server on 127.0.0.1:<free port>
  |     +-- random session token
  |     +-- licence check before the window opens
  |     +-- existing API and file engine
  |
  +-- opens a native webview at http://127.0.0.1:<port>/
        +-- same HTML, CSS and JavaScript
        +-- no address bar
        +-- app icon and title
```

The shell is `desktop/fieldkit_desktop.py`. It does four things:

1. Finds the app folder: `--app-root` in development, `sys._MEIPASS/app` when
   frozen.
2. Runs the licence check.
3. Starts the server and gets the real port.
4. Opens the window, or the browser with `--browser`.

The server stays on loopback. The window never loads a remote page. The phone
remote is the only listener on the local network, and it keeps its own pairing
code and private-address checks.

### Window behaviour

- Title: `Wainwright Field Kit`.
- Default size: 1280 × 860. Minimum: 980 × 640.
- Background: `#0B0F1C`, so the first paint is not white.
- Text selection: on.
- Closing the window stops the server and the phone remote.
- A second launch focuses the first window. It does not start a second server.
- The native menu has File (Open folder, Quit), Edit, View (Reload, Zoom) and
  Help (Licence, About).
- The tray icon is optional. Do not add it in the first release.

### Licence

The current app asks for a key in the terminal. A native app cannot rely on a
terminal. Phase 2 adds a small activation window:

- Key field with the `HK-XXXX-XXXX-XXXX-XXXX-XXXX` format.
- Online check with a clear error for `not_authorized`, a used seat and no
  network.
- `--deactivate` and `--license-status` stay available from the command line.
- The token is stored in the OS keychain where possible: Windows Credential
  Manager, macOS Keychain, libsecret on Linux. Fall back to a file with mode
  `0600` in the data folder.
- The key is never written to a log, a crash report or the repository.

## 5. Data, portable mode and file access

### Installed mode

The install folder is read-only for a normal user. Runtime data goes to the
user's data folder:

| System | Data folder |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Wainwright\FieldKit` |
| macOS | `~/Library/Application Support/Wainwright/FieldKit` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/wainwright/fieldkit` |

The data folder holds `.handykit` (licence, journals, quarantine), the window
state and the update check. The install folder holds only program files.

Current app behaviour: the app expects `.handykit` beside its own code. The
native shell copies the bundled app into `<data>/app` on first run and starts
that copy, so `/opt/fieldkit` stays read-only. This is a bridge for the first
native release. Phase 3 should split the code and data roots so the copy is not
needed.

### Portable mode

If `portable.flag` sits beside the executable, or the app folder is on a
removable drive, keep `.handykit` beside the app. This preserves the USB stick
behaviour. The app must not write to a read-only stick; show a clear message and
offer a writable data folder.

### File access

- Windows: no administrator rights for a normal folder. A protected folder such
  as `Program Files` needs elevation, and the app must say so before it asks.
- macOS: the first access to Desktop, Documents, Downloads or a removable drive
  triggers a TCC prompt. Add `NSDesktopFolderUsageDescription`,
  `NSDocumentsFolderUsageDescription`, `NSDownloadsFolderUsageDescription` and
  `NSRemovableVolumesUsageDescription`. Full Disk Access is a user choice, not a
  silent request.
- Linux: respect the desktop portal and the mount permissions. Do not run as
  root. A mounted NTFS or exFAT drive may not keep POSIX permissions.

## 6. Packaging matrix

| System | Bundle | Installer | Runtime dependency | Output |
| --- | --- | --- | --- | --- |
| Windows 10/11 x64 | PyInstaller one-folder | Inno Setup or WiX MSI | WebView2 (present on Windows 11 and most Windows 10) | `FieldKit-Setup-<version>.exe` or `.msi` |
| macOS 12+ Intel/Apple silicon | py2app `.app` | Signed DMG | WKWebView (system) | `FieldKit-<version>.dmg` |
| Linux x64 | PyInstaller one-folder | `.deb` first, AppImage second | GTK 3 + WebKitGTK 4.1, or QtWebEngine | `fieldkit_<version>_amd64.deb` |

### Windows

- Build on `windows-latest` with Python 3.12 x64.
- Use PyInstaller one-folder, not one-file. One-file unpacks to a temp folder on
  every start and makes antivirus false positives more likely.
- Include the WebView2 bootstrapper only if the target may lack the runtime.
  Windows 11 has it. Windows 10 may not.
- Sign the executable and the installer with the same publisher identity.
- Add an uninstall entry, the app icon and the version resource.
- Test on a clean Windows 10 VM and a Windows 11 VM.

### macOS

- Build on `macos-14` or newer, both arm64 and x86_64, or build a universal
  binary.
- Use py2app for a proper `.app` bundle. PyInstaller can make a folder, but the
  `.app` metadata, `Info.plist` and code signing are easier with py2app.
- Set a bundle identifier such as `com.wainwrightshandystudios.fieldkit`.
- Add the local-network usage text for the phone remote.
- Sign with a Developer ID Application certificate, enable the hardened runtime,
  then notarize with `notarytool` and staple the ticket.
- Build a DMG with a drag-to-Applications layout.
- Test on a clean macOS VM with Gatekeeper on.

### Linux

- Build on Ubuntu 24.04 or Linux Mint 22.3, x86_64.
- Use PyInstaller one-folder. Do not use one-file.
- The `.deb` declares `libgtk-3-0 | libgtk-3-0t64`, `libwebkit2gtk-4.1-0` and
  `python3-gi`. The system owns the webview; the bundle owns Python and the app.
- If WebKitGTK 2.52 is blank, use the Qt backend: install PySide6, build with
  `--gui qt`, and declare the Qt WebEngine packages instead.
- Add a `.desktop` file, an icon and `/usr/bin/fieldkit`.
- Test on this machine before publishing. The current preview has no Xvfb, so
  the window test must run on the real desktop.
- AppImage is phase 4. It must bundle WebKitGTK or QtWebEngine, which makes it
  much larger. The `.deb` is the first Linux deliverable.

Current machine note (11 December 2026): `pkexec` is not setuid root here, so
`apt-get` could not install the `.deb` system-wide. The 1.5.0 build was installed
for the user at `~/.local/opt/fieldkit`, with a menu entry and
`~/.local/bin/fieldkit`. The `.deb` itself was extracted to a read-only tree and
its packaged binary passed the smoke test. Fix `pkexec` or use a root shell
before claiming a system-wide install.

## 7. Signing and trust

### Windows

Microsoft's current guidance:

- The Microsoft Store re-signs the package and avoids SmartScreen warnings.
- Azure Artifact Signing (formerly Trusted Signing) costs about $9.99/month and
  is Microsoft's recommended option for non-Store distribution. Availability is
  limited by country.
- An OV certificate costs about $150–300/year.
- An EV certificate no longer grants an instant SmartScreen bypass. Reputation
  builds over time for OV and EV alike.
- An unsigned app gets a strong SmartScreen warning and may be blocked by
  enterprise policy.

Plan: start with Azure Artifact Signing if the owner is eligible. Otherwise use
an OV certificate. Sign every release with the same identity. Do not buy an EV
certificate only for SmartScreen.

### macOS

- Join the Apple Developer Program.
- Create a Developer ID Application certificate.
- Sign the `.app` and the DMG with `codesign --deep --options runtime`.
- Notarize with `xcrun notarytool submit --wait`.
- Staple the ticket with `xcrun stapler staple`.
- Test with `spctl --assess --type execute`.

Without signing and notarization, Gatekeeper blocks the app on a normal Mac.

### Linux

Linux packages are not code-signed in the same way. Publish a SHA-256 for every
file, sign the release manifest with a studio key, and keep the repository
metadata. The `.deb` can be installed with `apt`, which checks the package
structure but not a publisher identity.

## 8. CI and release

Use GitHub Actions with one job per operating system. PyInstaller is not a
cross-compiler, so each system builds its own bundle.

```
push tag v*  ->  build Linux, Windows, macOS
             ->  run tests and smoke test
             ->  sign and notarize
             ->  create draft release
             ->  attach installers, SHA-256SUMS and release notes
             ->  publish after owner approval
```

The workflow scaffold is `.github/workflows/desktop.yml`. It expects the app
source at `app/` or a release archive URL in the repository variable
`FIELDKIT_APP_ARCHIVE_URL`. Phase 1 should add the app source to this repository
as `app/`, so the workflow builds the same code that was tested.

Release assets:

- `FieldKit-Setup-<version>.exe` (Windows)
- `FieldKit-<version>.dmg` (macOS)
- `fieldkit_<version>_amd64.deb` (Linux)
- `SHA256SUMS`
- `release-notes.md`

The release notes must name the supported systems, the Python version inside
the bundle, the licence terms and the 3-day return term.

## 9. Updates

First release: no silent update. Add a **Check for updates** item in Help.

- Read a signed JSON manifest from GitHub Releases.
- Compare the version and the operating system.
- Show the release notes and the download size.
- Download the installer, verify its SHA-256 and signature, then let the user
  run it.
- Keep the previous version until the new one starts once.
- Never update while a file job is running.

Phase 5 can add an in-app updater. Do not add a background service.

## 10. Security and privacy

- Bind the app server to `127.0.0.1` only.
- Keep the random session token on every API call.
- Keep the Content Security Policy. Do not load remote scripts, fonts or images.
- The only network calls are licence activation/check and the optional Hiren ISO
  download.
- The phone remote keeps its private-address checks, one-time code and one-phone
  pairing.
- Store the licence token in the OS keychain where possible.
- Do not log file names, folder paths or licence keys in crash reports.
- Sign release artifacts. Publish SHA-256 sums.
- Keep dependencies pinned. Run `pip-audit` in CI.
- Do not bundle the Hiren ISO or the Ventoy tools in the paid package.

## 11. Migration from 1.5.0

1. The installer detects an existing `HandyKit` or `FieldKit` folder and leaves
   it alone.
2. The native app reads the existing `.handykit/license.json` once, then moves
   the token to the keychain if the user agrees.
3. Journals and quarantine stay in the old data folder until the user chooses a
   new data folder. The app shows the old and new paths.
4. The old `python3 handykit.py` command keeps working. The native app is an
   additional entry point, not a replacement for the portable copy.
5. Uninstall removes program files and the launcher entry. It asks before it
   removes the data folder.

## 12. Phases and acceptance

### Phase 0 — research and decision (done)

- Compare pywebview, Electron, Tauri and Briefcase.
- Check the Linux WebKitGTK risk.
- Check the Windows and macOS signing rules.
- Write this plan.

### Phase 1 — native shell prototype (started)

Deliverables:

- `desktop/fieldkit_desktop.py`
- `desktop/requirements.txt`
- `desktop/fieldkit.spec`
- `desktop/build_linux.sh`
- `desktop/fieldkit.desktop`
- Theme parity patch for 1.5.0

Acceptance:

- `--smoke-test` returns HTTP 200 and the Field Kit title.
- `--browser` still works.
- A native window opens on this Linux desktop and shows the app.
- Closing the window stops the server.
- No browser tab opens in native mode.

### Phase 2 — Linux install

Verified on 11 December 2026: the user-local install opens a native window,
loads the full interface and serves HTTP 200. A `gnome-screenshot -w` capture
crashed Cinnamon 6.6.9 in `grab_window_screenshot`; the app did not crash. Do not
use that capture path on Cinnamon for release screenshots.

Deliverables:

- `.deb` with `/opt/fieldkit`, `/usr/bin/fieldkit` and a desktop entry.
- Licence activation window.
- Data folder migration.
- Single-instance lock.
- Native menu.

Acceptance:

- Install on a clean Linux Mint 22.3 VM.
- Launch from the application menu.
- Activate a key, run an organize preview, undo it, run a duplicate scan.
- Start and stop the phone remote.
- Change all six rooms and all three colorways; rain and thunder work.
- Uninstall; the user's files and journals remain.
- No terminal window is required.

### Phase 3 — Windows and macOS

Deliverables:

- Inno Setup or MSI installer.
- Signed Windows executable and installer.
- py2app `.app`, signed and notarized DMG.
- Platform-specific licence dialog and file permissions.

Acceptance:

- Install on clean Windows 10 and 11 VMs.
- Install on clean macOS 14 and 15 VMs.
- No SmartScreen block after reputation is established; Gatekeeper accepts the
  notarized app.
- The phone remote works after the firewall or local-network prompt.
- Uninstall leaves user files.

### Phase 4 — Linux AppImage and update check

Deliverables:

- AppImage with the chosen webview.
- Signed update manifest and Help > Check for updates.

Acceptance:

- AppImage runs on a clean Linux Mint VM.
- Update check shows the correct version and verifies the hash.
- A failed update leaves the old version working.

### Phase 5 — release

Deliverables:

- Version 2.0.0 release.
- Installers, SHA-256SUMS, release notes.
- Website Field Kit page updated from "runs in a browser" to "installs as a
  desktop app", with the portable USB copy still described.
- HandyCore card updated.

## 13. Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| WebKitGTK 2.52 blank window | Linux app looks broken | Test first; use QtWebEngine fallback or pin WebKitGTK 2.44 |
| PyInstaller antivirus false positive | Windows users cannot install | One-folder build, sign every release, submit false positives to vendors |
| SmartScreen warning on first downloads | Users stop | Sign with a consistent identity; publish through the Store if possible; explain the warning on the download page |
| macOS notarization failure | Gatekeeper blocks the app | Test `codesign`, hardened runtime and `notarytool` in CI before release |
| Large bundle | Slow download | One-folder build; exclude Qt when using GTK; exclude unused pywebview backends |
| Licence token in a file | Key theft | OS keychain first; file mode 0600 fallback; never log the key |
| Data folder in Program Files | Write failures | Installed mode uses the user data folder; portable mode uses the app folder |
| Phone remote blocked by firewall | Feature looks broken | Clear firewall guidance; macOS local-network usage text; test on each OS |
| Two app instances | Two servers, two phone remotes | Single-instance lock and focus the first window |
| App source drift | Installer and repo differ | Add `app/` to the repo in phase 1; build from the same commit |

## 14. Sources

- pywebview 6.2.1: <https://pywebview.flowrl.com/>
- pywebview freezing guide: <https://pywebview.flowrl.com/guide/freezing>
- pywebview Linux installation: <https://pywebview.flowrl.com/guide/installation>
- pywebview WebKitGTK 2.52 blank-window issue:
  <https://github.com/r0x0r/pywebview/issues/1875>
- PyInstaller 6.22.3: <https://pyinstaller.org/en/stable>
- Briefcase: <https://beeware.org/briefcase>
- Tauri 2: <https://v2.tauri.app/>
- Tauri webview versions: <https://v2.tauri.app/reference/webview-versions>
- Microsoft code signing options:
  <https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options>
- Microsoft SmartScreen reputation:
  <https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation>
- Azure Artifact Signing: <https://azure.microsoft.com/products/artifact-signing>
- Apple notarization: <https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution>
- Inno Setup: <https://jrsoftware.org/isinfo.php>
- AppImage: <https://appimage.org/>
- GitHub Actions: <https://docs.github.com/actions>
