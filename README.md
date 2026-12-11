# HandyKit Setup 1.4

A portable installer for the WainwrightsHandyStudios Field Kit.

## Install from GitHub

The built installer is a release asset. You do not need Git to use it.

1. Open <https://github.com/bwain94work-cpu/handykit-setup/releases/latest>.
2. Download `HandyKit-Setup-1.4.0.zip` and the release notes' SHA-256 line.
3. Extract the zip and open the `HandyKit-Setup` folder inside it.
4. Start the wizard:
   - Windows 10 or 11: double-click `START-WINDOWS.bat`.
   - macOS: double-click `START-MAC.command`. If macOS blocks it, right-click and choose Open.
   - Linux: run `sh START-LINUX.sh` in a terminal.
5. Enter your key (`HK-XXXX-XXXX-XXXX-XXXX-XXXX`) when the wizard asks. The wizard copies the app, checks every file and activates the key online once.

To check the download on Linux or macOS before you run it:

```sh
shasum -a 256 HandyKit-Setup-1.4.0.zip
```

On Windows, run `certutil -hashfile HandyKit-Setup-1.4.0.zip SHA256`. Compare the result with the SHA-256 in the release notes.

## Start the wizard

- Windows 10 or 11: double-click `START-WINDOWS.bat`
- macOS: double-click `START-MAC.command`
- Linux: `sh START-LINUX.sh`
- Any system with Python 3.9+: `python3 handykit_setup.py`

Each launcher checks for Python first. Windows and macOS open the python.org download page when it is missing; Linux prints the package-manager steps and exits. Windows tries `py -3`, then `python`; macOS and Linux use `python3`.

The wizard opens on `127.0.0.1` in the browser. It uses the internet once, for the licence check.

## What it does

1. Detects this computer: operating system, processor, memory, Python version and free space. It writes a simple install guide for that operating system.
2. Shows every mounted drive and folder it can see.
3. Lets you choose a target and preview the exact install path.
4. Copies the HandyKit app into a **new** `HandyKit` folder.
5. Checks every copied file against the bundled SHA-256 manifest.
6. Activates the licence online and binds the key to this computer.
7. Writes `START-HERE.txt` with the start steps for this operating system and shows the command to start the installed app.

If the target already has a `HandyKit` folder, the wizard uses
`HandyKit-1.4.0` beside it. It never overwrites or deletes the existing folder.

## Supported systems

Windows 10 and 11 (x64), macOS 12 or newer (Intel or Apple silicon), and Linux with Python 3.9 or newer. The app has no compiled parts: it uses the Python standard library, so one package runs on all three systems. System detection also uses the standard library only — `/proc` on Linux, kernel32 calls on Windows, and `sysctl`/`vm_stat` on macOS.

## Licence key

Every install needs a HandyKit key in the form `HK-XXXX-XXXX-XXXX-XXXX-XXXX`.
A key costs **$19.99** for one computer. Contact `wainwrightshandyman@gmail.com`
with the subject `HandyKit key ($19.99)`. Run the setup on the computer that will
use HandyKit: the key is bound to the computer that runs the setup.

- The key is checked **online**, once, after the files are copied. The service is
  `https://handykit-license-en55up.freebuff.site`.
- The studio switches the key on before it will activate. A key that is still
  switched off is refused with `not_authorized`. The portal also records which
  customer holds the key; that record is for the studio's books.
- The licence service stores only a hash of the key, a one-way machine code and
  the activation state. It stores no name, email, IP address or location. The
  installer keeps your files and settings on this computer.
- The licence is then bound to this computer's machine ID, so the app starts
  offline on this computer.
- A copied install folder does not run on another computer without the key and a
  free seat. One key covers one computer unless the studio sets more seats.
- If the online check fails, the new install folder is **removed**. Nothing is
  left half-installed, and no unlicensed copy is kept.

Terminal install:

```sh
mkdir -p /path/to/drive/HandyKit
targetdir="/path/to/drive/HandyKit"
python3 handykit_setup.py --cli --target "$targetdir" --license-key HK-XXXX-XXXX-XXXX-XXXX-XXXX --yes
```

The target folder must already exist. The installer writes a `HandyKit` folder
inside it and never overwrites an existing `HandyKit` folder.

In the installed folder:

```sh
python3 handykit.py --license-status
python3 handykit.py --activate HK-XXXX-XXXX-XXXX-XXXX-XXXX
python3 handykit.py --deactivate
```

After activation the app works offline. It renews its 30-day token in the
background, rechecks online every 7 days, and keeps a 14-day offline grace.

## Build the installer

The app source is not in this repository. Point the builder at a HandyKit app
folder. The builder writes `payload/`, `payload/manifest.json` and the light zip
in `dist/`:

```sh
python3 build_setup.py --source "/path/to/HandyKit"
```

Add `--with-iso` when the app folder also holds the Hiren's BootCD PE ISO.

## Rescue image

The light package contains the app only. It leaves out the optional Ventoy
folder and the ISO; HandyKit detects a Ventoy install or shows the download
guidance. To include Hiren's BootCD PE and the Ventoy tools, build a full
package while the ISO is present:

```sh
python3 build_setup.py --source "/path/to/HandyKit" --with-iso
```

The installer will offer the image as an option when the payload has it. The
image is copied to the installed `HirensBootCD/` folder.

## Safety

- No formatting, partitioning, or drive preparation.
- No changes outside the new install folder.
- System detection reads local data only and is written to `installed.json` in the new folder.
- The only network use is the licence activation for the new copy.
- The setup server binds only `127.0.0.1` and requires a per-run session token.

## Tests

From the setup folder:

```sh
python3 -m unittest discover -s tests -v
```

The tests read the bundled payload and install it into temporary folders. They
check the manifest hashes, the copy-and-verify path, the no-overwrite folder
name, the key format, that a key is required, and that a failed activation
removes the new install.

Python 3.9 or newer is required for the installed app and the wizard.
