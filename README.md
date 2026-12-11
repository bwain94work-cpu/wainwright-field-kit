# Field Kit Setup 1.5

A portable installer for the Wainwright Field Kit.

## Install from GitHub

The built installer is a release asset. You do not need Git to use it.

1. Open <https://github.com/bwain94work-cpu/wainwright-field-kit/releases/latest>.
2. Download `FieldKit-Setup-1.5.0.zip` and the release notes' SHA-256 line.
3. Extract the zip and open the `FieldKit-Setup` folder inside it.
4. Start the wizard:
   - Windows 10 or 11: double-click `START-WINDOWS.bat`.
   - macOS: double-click `START-MAC.command`. If macOS blocks it, right-click and choose Open.
   - Linux: run `sh START-LINUX.sh` in a terminal.
5. Read the licence and tick the agreement box. Enter your key (`HK-XXXX-XXXX-XXXX-XXXX-XXXX`) when the wizard asks. The wizard copies the app, checks every file and activates the key online once.

To check the download on Linux or macOS before you run it:

```sh
shasum -a 256 FieldKit-Setup-1.5.0.zip
```

On Windows, run `certutil -hashfile FieldKit-Setup-1.5.0.zip SHA256`. Compare the result with the SHA-256 in the release notes.

## Start the wizard

- Windows 10 or 11: double-click `START-WINDOWS.bat`
- macOS: double-click `START-MAC.command`
- Linux: `sh START-LINUX.sh`
- Any system with Python 3.9+: `python3 fieldkit_setup.py`

Each launcher checks for Python first. Windows and macOS open the python.org download page when it is missing; Linux prints the package-manager steps and exits. Windows tries `py -3`, then `python`; macOS and Linux use `python3`.

The wizard opens on `127.0.0.1` in the browser. It uses the internet for the licence check. The app then checks the licence every 7 days.

## Native desktop

The current app opens in the system browser. The native desktop plan is in
[`docs/NATIVE-DESKTOP.md`](docs/NATIVE-DESKTOP.md). The first shell is in
[`desktop/`](desktop/README.md): it starts the same local server and shows the
same interface in a native window through pywebview. The browser mode stays as
a fallback for rescue sticks and support.

The native release is not published yet. The plan covers the Linux `.deb`, the
Windows installer, the signed macOS DMG, code signing, notarization, updates and
the acceptance tests.

## What it does

1. Detects this computer: operating system, processor, memory, Python version and free space. It writes a simple install guide for that operating system.
2. Shows every mounted drive and folder it can see.
3. Lets you choose a target and preview the exact install path.
4. Copies the Field Kit app into a **new** `FieldKit` folder.
5. Checks every copied file against the bundled SHA-256 manifest.
6. Activates the licence online and binds the key to this computer.
7. Writes `START-HERE.txt` with the start steps for this operating system and shows the command to start the installed app.

If the target already has a `FieldKit` folder, the wizard uses
`FieldKit-1.5.0` beside it. It never overwrites or deletes the existing folder.
An older `HandyKit` folder is left unchanged; the new install goes into `FieldKit`.

## Supported systems

Windows 10 and 11 (x64), macOS 12 or newer (Intel or Apple silicon), and Linux with Python 3.9 or newer. The app has no compiled parts: it uses the Python standard library, so one package runs on all three systems. System detection also uses the standard library only — `/proc` on Linux, kernel32 calls on Windows, and `sysctl`/`vm_stat` on macOS.

## Licence key

Every install needs a Field Kit key in the form `HK-XXXX-XXXX-XXXX-XXXX-XXXX`.
A key costs **$19.99** for one computer. Contact `wainwrightshandyman@gmail.com`
with the subject `Field Kit key ($19.99)`. Run the setup on the computer that will
use Field Kit: the key is bound to the computer that runs the setup.

- The key is checked **online at activation and every 7 days**. The app keeps
  working for **14 days without a check**; after that, connect once.
- The service is `https://handykit-license-en55up.freebuff.site`.
- The studio switches the key on before it will activate. A key that is still
  switched off is refused with `not_authorized`. The portal also records which
  customer holds the key; that record is for the studio's books.
- A copied install folder does not run on another computer without the key and a
  free seat. One key covers one computer unless the studio sets more seats.
- To move the key to another computer, run `python3 handykit.py --deactivate`
  on the old computer first.
- If the online check fails, the new install folder is **removed**. Nothing is
  left half-installed, and no unlicensed copy is kept.

By installing, you agree to the **Wainwright Field Kit License, version 2.0**.
The wizard links to the licence, and the Install button stays disabled until you
tick the box. The licence is also in the app under **License**.

### Key sale and refunds

The key sale terms are on the studio website at `/field-kit`. In short: an unused
key can be refunded within 3 days of delivery. If the software is faulty, the
studio will repair it or refund the key. A key revoked for a chargeback or a
breach is not refunded.

### Privacy

The licence service stores a salted hash of the key, the key prefix, the plan and
the seat count; a one-way machine code for each active install; the activation
time, the last check time and the number of failed reuse attempts. It stores no
name, email address, IP address, city, region or hostname.

If a key is used on too many computers, the third failed attempt locks that
computer. The service then sends **one email** to the studio with the key prefix,
the machine code, the IP address, the approximate city and country, and the
network. Resend processes that email. The IP address and location are not written
to the database. The website stores the key-to-customer link (name and email) in
the owner portal.

Licence records are kept while the key is active and for 24 months after the last
check. Reuse records are kept for 24 months. Email
`wainwrightshandyman@gmail.com` to ask for a copy, a correction, or deletion of
your licence record. A key that is deleted stops working.

## Terminal install

```sh
mkdir -p /path/to/drive/FieldKit
targetdir="/path/to/drive/FieldKit"
python3 fieldkit_setup.py --cli --target "$targetdir" --license-key HK-XXXX-XXXX-XXXX-XXXX-XXXX --yes
```

The target folder must already exist. The installer writes a `FieldKit` folder
inside it and never overwrites an existing `FieldKit` folder.

In the installed folder:

```sh
python3 handykit.py --license-status
python3 handykit.py --activate HK-XXXX-XXXX-XXXX-XXXX-XXXX
python3 handykit.py --deactivate
```

After activation the app checks the licence every 7 days and keeps a 14-day
offline grace.

## Third-party notices

The installer and the app include `OFL.txt` (Archivo, Inter and Barlow) and
`THIRD-PARTY-NOTICES.txt` (fonts, Python, Hiren's BootCD PE, Ventoy). The licence
page links to both.

## Build the installer

The app source is not in this repository. Point the builder at a Field Kit app
folder. The builder writes `payload/`, `payload/manifest.json` and the light zip
in `dist/`:

```sh
python3 build_setup.py --source "/path/to/FieldKit"
```

Add `--with-iso` when the app folder also holds the Hiren's BootCD PE ISO.

## Rescue image — do not sell the full build

The light package contains the app only. It leaves out the optional Ventoy
folder and the ISO; Field Kit detects a Ventoy install or shows the download
guidance.

**Do not sell, bundle or redistribute a package that contains the Hiren's ISO or
the Ventoy tools.** Hiren's BootCD PE includes some tools that are free for
personal or non-commercial use only, Windows PE is Microsoft-licensed, and
Ventoy is GPLv3. The paid package is the light package only. A full package built
with `--with-iso` is for your own use; keep it off the store and off any stick you
give or sell to someone else.

## Safety

- No formatting, partitioning, or drive preparation.
- No changes outside the new install folder.
- System detection reads local data only and is written to `installed.json` in the new folder.
- The only network use is the licence activation and the weekly check.
- The setup server binds only `127.0.0.1` and requires a per-run session token.

## Tests

From the setup folder:

```sh
python3 -m unittest discover -s tests -v
```

The tests read the bundled payload and install it into temporary folders. They
check the manifest hashes, the copy-and-verify path, the no-overwrite folder
name, the key format, that a key is required, and that a failed activation
removes the new install. Rebuild the payload first; the tests compare it with
the manifest.

Python 3.9 or newer is required for the installed app and the wizard.
