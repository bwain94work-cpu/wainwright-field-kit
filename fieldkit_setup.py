#!/usr/bin/env python3
"""Field Kit Setup 1.5 — portable installer with an online licence check.

Run this file from the setup folder:
  python3 fieldkit_setup.py
  sh START-LINUX.sh
  python3 fieldkit_setup.py --cli --target /path/to/drive --yes

It copies the bundled Field Kit payload to a target folder or mounted drive.
It never formats, erases, or overwrites an existing FieldKit folder. All app
files are checked against payload/manifest.json after copying. The Field Kit
licence key is checked online after the copy and is bound to this computer;
the installed app then checks the licence every 7 days and keeps a 14-day
offline grace.

Python 3.9+ standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import mimetypes
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SETUP_VERSION_FALLBACK = "1.5.0"
BASE = Path(__file__).resolve().parent
WEB = BASE / "installer"
PAYLOAD_DIR = BASE / "payload"
APP_PAYLOAD = PAYLOAD_DIR / "FieldKit"
MANIFEST_PATH = PAYLOAD_DIR / "manifest.json"
DEFAULT_PORT = 8794
TOKEN_HEADER = "X-FK-Setup-Token"
MAX_BODY = 64 * 1024
MAX_LOG = 300
LICENSE_KEY_RE = re.compile(r"^HK(?:-[0-9A-Z]{4}){5}$")
LICENSE_SERVER_DEFAULT = "https://handykit-license-en55up.freebuff.site"
LICENSE_TIMEOUT = 90


class SetupError(Exception):
    """A user-facing setup error."""


def human_bytes(value: int | float | None) -> str:
    value = float(value or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{value:.0f} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except (OSError, ValueError):
        return False


def _is_iso(entry: dict) -> bool:
    return str(entry.get("path", "")).lower().endswith(".iso")


def normalize_license_key(value: str | None) -> str:
    """Return HK-XXXX-XXXX-XXXX-XXXX-XXXX, or an empty string."""
    raw = re.sub(r"[^0-9A-Z]", "", (value or "").upper())
    if not raw.startswith("HK") or len(raw) != 22:
        return ""
    body = raw[2:]
    key = "HK-" + "-".join(body[index:index + 4] for index in range(0, 20, 4))
    return key if LICENSE_KEY_RE.match(key) else ""


def mask_key(key: str) -> str:
    return f"{key[:7]}-…-{key[-4:]}" if len(key) > 12 else key


def os_family() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def os_label() -> str:
    family = os_family()
    if family == "windows":
        try:
            build = int(platform.version().split(".")[-1])
        except (ValueError, IndexError):
            build = 0
        return "Windows 11" if build >= 22000 else (f"Windows 10 (build {build})" if build else "Windows")
    if family == "macos":
        version = platform.mac_ver()[0]
        return f"macOS {version}" if version else "macOS"
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return f"Linux {platform.release()}".strip()


def cpu_model() -> str:
    family = os_family()
    try:
        if family == "windows":
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if value:
                    return str(value).strip()
        elif family == "macos":
            out = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True, text=True, timeout=5, check=False,
            )
            if out.stdout.strip():
                return out.stdout.strip()
        else:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return platform.processor() or platform.machine() or "Processor"


def total_memory() -> int:
    family = os_family()
    try:
        if family == "windows":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_uint32),
                    ("dwMemoryLoad", ctypes.c_uint32),
                    ("ullTotalPhys", ctypes.c_uint64),
                    ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64),
                    ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64),
                    ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
        elif family == "macos":
            out = subprocess.run(
                ["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5, check=False
            )
            return int(out.stdout.strip() or 0)
        else:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        pass
    return 0


def install_guide(family: str) -> list[dict]:
    """Simple steps for the computer that will run the installed copy."""
    if family == "windows":
        return [
            {"title": "Install Python 3.9 or newer", "text": "If this PC does not have Python, open python.org/downloads/windows, run the installer and tick Add python.exe to PATH."},
            {"title": "Open the FieldKit folder", "text": "Open the new FieldKit folder in File Explorer."},
            {"title": "Start the kit", "text": "Double-click START-WINDOWS.bat. Keep the black terminal window open."},
            {"title": "Use the browser page", "text": "The page opens at 127.0.0.1. Choose Organizer, Duplicates or Archiver."},
        ]
    if family == "macos":
        return [
            {"title": "Install Python 3.9 or newer", "text": "If Python 3 is missing, open python.org/downloads/macos and run the installer."},
            {"title": "Open the FieldKit folder", "text": "Open the new FieldKit folder in Finder."},
            {"title": "Start the kit", "text": "Double-click START-MAC.command. If macOS blocks it, right-click and choose Open. If nothing opens, run: sh START-MAC.command in Terminal."},
            {"title": "Use the browser page", "text": "Terminal stays open and the page opens at 127.0.0.1."},
        ]
    return [
        {"title": "Check Python 3.9 or newer", "text": "Most Linux systems have python3. If not, install it with your package manager."},
        {"title": "Open the FieldKit folder", "text": "Open the new FieldKit folder in your file manager."},
        {"title": "Start the kit", "text": "Run: sh run_handykit.sh (or python3 handykit.py) in a terminal."},
        {"title": "Use the browser page", "text": "The page opens at 127.0.0.1. Keep the terminal open."},
    ]


def detect_system() -> dict:
    family = os_family()
    name = os_label()
    try:
        free = shutil.disk_usage(Path.cwd()).free
    except OSError:
        free = 0
    memory = total_memory()
    return {
        "os": name,
        "family": family,
        "version": platform.version() or platform.release() or "",
        "architecture": platform.machine() or "unknown",
        "cpu": cpu_model(),
        "cores": int(os.cpu_count() or 1),
        "memory": memory,
        "memory_human": human_bytes(memory),
        "python": platform.python_version(),
        "hostname": platform.node() or "this computer",
        "free": free,
        "free_human": human_bytes(free),
        "guide": install_guide(family),
    }


def _start_steps(family: str) -> str:
    if family == "windows":
        return (
            "  1. Open the FieldKit folder in File Explorer.\n"
            "  2. Double-click START-WINDOWS.bat.\n"
            "  3. Keep the terminal window open while you work.\n"
            "  (Command line: py -3 handykit.py)\n"
        )
    if family == "macos":
        return (
            "  1. Open the FieldKit folder in Finder.\n"
            "  2. Double-click START-MAC.command. If macOS blocks it, right-click and choose Open.\n"
            "     If nothing opens, run: sh START-MAC.command in Terminal.\n"
            "  3. Keep Terminal open while you work.\n"
            "  (Command line: python3 handykit.py)\n"
        )
    return (
        "  1. Open a terminal in the FieldKit folder.\n"
        "  2. Run: sh run_handykit.sh\n"
        "  3. Keep the terminal open while you work.\n"
        f"  (Command line: python3 handykit.py)\n"
    )


def activate_install(install_root: Path, key: str, server: str = "") -> dict:
    """Activate the copied app online, so the key is bound to this computer."""
    launcher = Path(install_root) / "handykit.py"
    if not launcher.is_file():
        raise SetupError("The app launcher is missing, so the licence cannot be activated.")
    command = [sys.executable, str(launcher), "--activate", key, "--no-browser"]
    if server:
        command += ["--license-server", server]
    try:
        result = subprocess.run(
            command,
            cwd=str(install_root),
            capture_output=True,
            text=True,
            timeout=LICENSE_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise SetupError(
            "The licence server did not answer in time. Check the internet connection and run the setup again."
        ) from None
    except OSError as exc:
        raise SetupError(f"The app could not start to activate the licence: {exc}") from None
    if result.returncode != 0:
        combined = result.stdout + "\n" + result.stderr
        if "NOTICE OF RECORD" in combined:
            notice = combined[combined.index("NOTICE OF RECORD"):].strip()
            raise SetupError(
                f"Licence activation failed. {notice} "
                "This install is locked and is being removed. A new install needs a new key."
            )
        lines = [line.strip() for line in combined.splitlines() if line.strip()]
        detail = next((line for line in lines if line.lower().startswith("licence error:")), "")
        if not detail and lines:
            detail = lines[-1]
        detail = re.sub(r"^licence error:\s*", "", detail, flags=re.I)
        raise SetupError(f"Licence activation failed: {detail or 'the licence server refused the key.'}")
    return {"activated": True, "message": "Licence activated for this computer."}


def detect_targets() -> list[dict]:
    """Best-effort drive/folder list for Linux, Windows and macOS."""
    targets: list[dict] = []
    seen: set[str] = set()

    def add(path: Path, label: str = "", device: str = "", fstype: str = "", removable: bool = False, kind: str = "drive") -> None:
        try:
            if not path.is_dir():
                return
            key = str(path.resolve())
        except OSError:
            return
        if key in seen:
            return
        try:
            usage = shutil.disk_usage(key)
            writable = os.access(key, os.W_OK)
        except OSError:
            return
        seen.add(key)
        targets.append(
            {
                "path": key,
                "label": label or path.name or key,
                "device": device,
                "fstype": fstype,
                "free": usage.free,
                "total": usage.total,
                "used": usage.used,
                "percent": round(usage.used / usage.total * 100, 1) if usage.total else 0,
                "removable": bool(removable),
                "writable": bool(writable),
                "kind": kind,
            }
        )

    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            mask = kernel32.GetLogicalDrives()
            for index in range(26):
                if not (mask & (1 << index)):
                    continue
                letter = chr(ord("A") + index)
                root = f"{letter}:\\"
                if not os.path.exists(root):
                    continue
                drive_type = int(kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)))
                if drive_type in (4, 5):  # network, optical
                    continue
                free = ctypes.c_ulonglong()
                total = ctypes.c_ulonglong()
                if not kernel32.GetDiskFreeSpaceExW(
                    ctypes.c_wchar_p(root), ctypes.byref(free), ctypes.byref(total), None
                ):
                    continue
                label_buf = ctypes.create_unicode_buffer(261)
                fs_buf = ctypes.create_unicode_buffer(261)
                kernel32.GetVolumeInformationW(
                    ctypes.c_wchar_p(root), label_buf, 261, None, None, None, fs_buf, 261
                )
                target = Path(root)
                key = str(target)
                if key in seen:
                    continue
                seen.add(key)
                targets.append(
                    {
                        "path": key,
                        "label": label_buf.value or f"Drive {letter}:",
                        "device": root,
                        "fstype": fs_buf.value,
                        "free": int(free.value),
                        "total": int(total.value),
                        "used": max(0, int(total.value) - int(free.value)),
                        "percent": round((1 - free.value / total.value) * 100, 1) if total.value else 0,
                        "removable": drive_type == 2,
                        "writable": True,
                        "kind": "removable" if drive_type == 2 else "drive",
                    }
                )
        except Exception:
            pass
    elif sys.platform == "darwin":
        add(Path("/"), label="System disk", kind="drive")
        volumes = Path("/Volumes")
        try:
            for child in sorted(volumes.iterdir()):
                add(child, label=child.name, removable=True, kind="volume")
        except OSError:
            pass
    else:
        pseudo = {
            "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "ramfs", "squashfs",
            "overlay", "aufs", "cgroup", "cgroup2", "pstore", "securityfs",
            "debugfs", "tracefs", "configfs", "fusectl", "mqueue", "hugetlbfs",
            "autofs", "binfmt_misc", "efivarfs", "bpf", "rpc_pipefs", "nsfs",
        }
        mounts: list[tuple[str, str, str, str]] = []
        try:
            with open("/proc/self/mounts", "r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    parts = line.split()
                    if len(parts) < 4:
                        continue
                    device, mount, fstype, options = parts[0], parts[1], parts[2], parts[3]
                    mount = mount.replace("\\040", " ").replace("\\011", "\t").replace("\\134", "\\")
                    if fstype in pseudo or fstype.startswith("fuse."):
                        continue
                    if "rw" not in options.split(","):
                        continue
                    if not os.path.isdir(mount):
                        continue
                    mounts.append((device, mount, fstype, options))
        except OSError:
            pass
        for device, mount, fstype, _options in mounts:
            device_name = Path(device).name
            base_name = re.sub(r"p?\d+$", "", device_name)
            removable = False
            try:
                removable = Path(f"/sys/block/{base_name}/removable").read_text().strip() == "1"
            except OSError:
                pass
            label = "System" if mount == "/" else (Path(mount).name or mount)
            kind = "removable" if removable else "drive"
            add(Path(mount), label=label, device=device, fstype=fstype, removable=removable, kind=kind)

    # A normal folder is useful for a custom location or a local test. It is
    # shown after the mounted drives.
    try:
        add(Path.home(), label="Home folder", kind="folder")
    except OSError:
        pass

    targets.sort(key=lambda item: (0 if item.get("removable") else 1, -int(item.get("free") or 0)))
    return targets


class Payload:
    def __init__(self, root: Path = BASE) -> None:
        self.root = root
        self.payload_dir = root / "payload"
        self.app_root = self.payload_dir / "FieldKit"
        self.manifest_path = self.payload_dir / "manifest.json"
        if not self.manifest_path.is_file():
            raise SetupError(
                "The installer payload is missing. Run build_setup.py first:\n"
                "  python3 build_setup.py --source \"/path/to/FieldKit\""
            )
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SetupError(f"Cannot read payload/manifest.json: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("files"), list):
            raise SetupError("payload/manifest.json is not a valid Field Kit manifest.")
        self.manifest = data
        self.version = str(data.get("version") or SETUP_VERSION_FALLBACK)
        self.app_version = str(data.get("app_version") or "unknown")
        self.files: list[dict] = [item for item in data["files"] if isinstance(item, dict) and item.get("path")]
        self.has_iso = bool(data.get("has_iso")) or any(_is_iso(item) for item in self.files)
        self.iso_bytes = sum(int(item.get("size") or 0) for item in self.files if _is_iso(item))
        self.app_bytes = sum(int(item.get("size") or 0) for item in self.files if not _is_iso(item))
        self.payload_bytes = sum(int(item.get("size") or 0) for item in self.files)

    def status(self) -> dict:
        missing: list[str] = []
        bad: list[str] = []
        for item in self.files:
            rel = str(item["path"])
            path = self.app_root / rel
            if not path.is_file():
                missing.append(rel)
                continue
            try:
                if path.stat().st_size != int(item.get("size") or 0):
                    bad.append(rel)
            except OSError:
                missing.append(rel)
        ready = not missing and not bad
        return {
            "ready": ready,
            "missing": missing[:20],
            "bad": bad[:20],
            "missing_count": len(missing),
            "bad_count": len(bad),
        }

    def required_bytes(self, include_iso: bool) -> int:
        return sum(
            int(item.get("size") or 0)
            for item in self.files
            if include_iso or not _is_iso(item)
        )

    def iso_files(self) -> list[dict]:
        return [item for item in self.files if _is_iso(item)]

    def install_dir_for(self, target: Path) -> Path:
        base = target / "FieldKit"
        if not os.path.lexists(base):
            return base
        candidate = target / f"FieldKit-{self.version}"
        if not os.path.lexists(candidate):
            return candidate
        for index in range(2, 1000):
            candidate = target / f"FieldKit-{self.version}-{index}"
            if not os.path.lexists(candidate):
                return candidate
        raise SetupError("Cannot find a free FieldKit folder name in the target.")

    def inspect_target(self, raw_path: str, include_iso: bool = False) -> dict:
        raw = str(raw_path or "").strip()
        errors: list[str] = []
        warnings: list[str] = []
        if not raw:
            return {
                "ok": False, "errors": ["Choose a target folder or drive."],
                "warnings": [], "can_install": False,
            }
        try:
            target = Path(raw).expanduser().resolve()
        except (OSError, RuntimeError) as exc:
            return {"ok": False, "errors": [f"Invalid path: {exc}"], "warnings": [], "can_install": False}
        if not target.exists():
            return {"ok": False, "errors": [f"That folder does not exist: {target}"], "warnings": [], "can_install": False}
        if not target.is_dir():
            return {"ok": False, "errors": [f"That path is not a folder: {target}"], "warnings": [], "can_install": False}
        if not os.access(target, os.W_OK):
            errors.append("This folder is not writable. Choose another target.")
        if os.name == "nt":
            system_drive = os.environ.get("SystemDrive", "C:").rstrip("\\")
            if str(target).lower().rstrip("\\") == f"{system_drive.lower()}:":
                errors.append("Choose a folder or a different drive, not the system drive root.")
        else:
            if target == Path("/"):
                errors.append("Choose a folder or a drive, not the system root.")
            for forbidden in ("/boot", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/var"):
                try:
                    if target == Path(forbidden) or _inside(target, Path(forbidden)):
                        errors.append(f"{forbidden} is a system folder. Choose a removable drive or a normal folder.")
                        break
                except OSError:
                    pass
        try:
            usage = shutil.disk_usage(target)
            free = usage.free
            total = usage.total
        except OSError as exc:
            errors.append(f"Cannot read free space: {exc}")
            free = total = 0
        install_path = self.install_dir_for(target)
        needed = self.required_bytes(include_iso) + 1_000_000
        if free < needed:
            errors.append(
                f"Not enough free space. Need {human_bytes(needed)}, "
                f"this target has {human_bytes(free)}."
            )
        try:
            existing = [child.name for child in sorted(target.iterdir(), key=lambda p: p.name.casefold())]
        except OSError:
            existing = []
        existing_count = len(existing)
        existing_names = existing[:12]
        fieldkit_exists = (target / "FieldKit").exists()
        handykit_exists = (target / "HandyKit").exists()
        if fieldkit_exists:
            warnings.append(
                "A FieldKit folder already exists here. This install will use a new folder, "
                f"{install_path.name}, and will not overwrite the existing one."
            )
        if handykit_exists:
            warnings.append(
                "An older HandyKit folder is here. It is left unchanged; this install uses "
                f"{install_path.name}."
            )
        if existing_count > 12:
            warnings.append(f"The target has {existing_count} entries; only the first 12 are shown.")
        if include_iso and not self.has_iso:
            errors.append("This installer payload does not include a Hiren's BootCD PE ISO.")
        return {
            "ok": True,
            "target": str(target),
            "install_path": str(install_path),
            "install_folder": install_path.name,
            "free": free,
            "total": total,
            "free_human": human_bytes(free),
            "required": needed,
            "required_human": human_bytes(needed),
            "app_bytes": self.app_bytes,
            "iso_bytes": self.iso_bytes,
            "include_iso": bool(include_iso),
            "has_iso": self.has_iso,
            "existing": existing_names,
            "existing_count": existing_count,
            "fieldkit_exists": fieldkit_exists,
            "handykit_exists": handykit_exists,
            "warnings": warnings,
            "errors": errors,
            "can_install": not errors,
        }

    def _copy_one(self, item: dict, stage: Path, progress) -> int:
        rel = str(item["path"])
        src = self.app_root / rel
        dst = stage / rel
        if not src.is_file():
            raise SetupError(f"Payload file is missing: {rel}")
        expected_size = int(item.get("size") or 0)
        if src.stat().st_size != expected_size:
            raise SetupError(f"Payload file size changed: {rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if dst.stat().st_size != expected_size:
            raise SetupError(f"Copied file has the wrong size: {rel}")
        actual = sha256_file(dst)
        expected = str(item.get("sha256") or "").lower()
        if actual != expected:
            raise SetupError(f"Checksum failed after copying: {rel}")
        return expected_size

    def install(self, raw_target: str, include_iso: bool = False, progress=None,
                license_key: str = "", license_server: str = "") -> dict:
        progress = progress or (lambda percent, message, **extra: None)
        key = normalize_license_key(license_key)
        if not key:
            raise SetupError(
                "A Field Kit licence key is required. Enter the key as HK-XXXX-XXXX-XXXX-XXXX-XXXX."
            )
        status = self.status()
        if not status["ready"]:
            raise SetupError("The installer payload is incomplete. Rebuild it before installing.")
        info = self.inspect_target(raw_target, include_iso)
        if not info.get("can_install"):
            raise SetupError("; ".join(info.get("errors") or ["Target is not usable."]))
        target = Path(info["target"])
        final = Path(info["install_path"])
        if os.path.lexists(final):
            raise SetupError(f"The install folder already exists: {final}")
        stage = target / f".fieldkit-setup-{secrets.token_hex(6)}"
        if os.path.lexists(stage):
            raise SetupError("Could not reserve a staging folder. Try again.")
        stage.mkdir(parents=False, exist_ok=False)
        started = time.monotonic()
        total_bytes = self.required_bytes(include_iso)
        copied_bytes = 0
        copied_files = 0
        iso_included = False
        try:
            progress(0, "Checking the payload and target...", files_done=0, bytes_done=0, total=total_bytes)
            app_files = [item for item in self.files if include_iso or not _is_iso(item)]
            total_files = len(app_files)
            for index, item in enumerate(app_files, start=1):
                rel = str(item["path"])
                label = "Hiren's BootCD PE image" if _is_iso(item) else rel
                progress(
                    max(0.5, min(96.0, 100.0 * copied_bytes / max(1, total_bytes))),
                    f"Copying {label}",
                    files_done=copied_files,
                    bytes_done=copied_bytes,
                    total=total_bytes,
                )
                copied_bytes += self._copy_one(item, stage, progress)
                copied_files += 1
                if _is_iso(item):
                    iso_included = True
                progress(
                    max(0.5, min(98.0, 100.0 * copied_bytes / max(1, total_bytes))),
                    f"Verified {index} of {total_files} files",
                    files_done=copied_files,
                    bytes_done=copied_bytes,
                    total=total_bytes,
                )

            app_launcher = final / "handykit.py"
            run_script = final / "run_handykit.sh"
            system = detect_system()
            install_command = f'python3 "{app_launcher}"'
            start_note = (
                f"Field Kit {self.version}\n"
                f"App version: {self.app_version}\n"
                f"Installed: {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n"
                f"Target: {target}\n"
                f"Setup computer: {system['os']} · {system['cpu']} · {system['memory_human']} RAM · {system['python']}\n\n"
                f"Start Field Kit on this computer ({system['os']}):\n"
                + _start_steps(system["family"])
                + "\nThe computer that runs Field Kit needs Python 3.9 or newer.\n"
                "If Python is missing, install it from https://www.python.org/downloads/\n"
                "and tick 'Add python.exe to PATH' on Windows.\n\n"
                f"Licence: {mask_key(key)} is bound to this computer.\n"
                "The key is checked online at activation and every 7 days. The app keeps\n"
                "working for 14 days without a check; after that, connect once.\n"
                "To move Field Kit to another computer, run: python3 handykit.py --deactivate\n"
                "on this computer first, then activate the key on the new computer.\n"
                "Your files and settings stay on this computer. The only network use is the licence check.\n"
                "Its data folder (.handykit) is created on first run.\n"
                + ("Hiren's BootCD PE is included in HirensBootCD/.\n" if iso_included else "Hiren's BootCD PE is not included in this light package.\n")
            )
            (stage / "START-HERE.txt").write_text(start_note, encoding="utf-8")
            install_record = {
                "setup_version": self.version,
                "app_version": self.app_version,
                "target": str(target),
                "install_path": str(final),
                "include_iso": bool(iso_included),
                "license_key": mask_key(key),
                "system": system,
                "files": copied_files,
                "bytes": copied_bytes,
                "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "manifest": str(self.manifest_path.name),
            }
            (stage / "installed.json").write_text(
                json.dumps(install_record, indent=2) + "\n", encoding="utf-8"
            )
            # The install record names manifest.json; ship it so the record is
            # true and the installed copy can be checked again later.
            shutil.copy2(self.manifest_path, stage / "manifest.json")
            if os.path.lexists(final):
                raise SetupError(f"The install folder appeared while copying: {final}")
            stage.rename(final)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise

        verify = self.verify_install(final, include_iso)
        progress(
            99,
            "Activating the licence online...",
            files_done=verify["files"],
            bytes_done=verify["bytes"],
            total=total_bytes,
        )
        try:
            activation = activate_install(final, key, license_server)
        except SetupError as exc:
            shutil.rmtree(final, ignore_errors=True)
            if os.path.lexists(final):
                raise SetupError(
                    f"{exc} The new install folder could not be removed: {final}. "
                    "Delete it before you try again."
                ) from None
            raise SetupError(f"{exc} The new install folder was removed.") from None
        try:
            record_path = final / "installed.json"
            record = json.loads(record_path.read_text(encoding="utf-8"))
            record["license_active"] = True
            record["license_activated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            pass
        elapsed = round(time.monotonic() - started, 1)
        progress(
            100,
            "Installation complete. Every file matched the manifest and the licence is active.",
            files_done=verify["files"],
            bytes_done=verify["bytes"],
            total=total_bytes,
        )
        return {
            "install_path": str(final),
            "target": str(target),
            "setup_version": self.version,
            "app_version": self.app_version,
            "license_key": mask_key(key),
            "license_active": bool(activation.get("activated")),
            "license_message": activation.get("message"),
            "system_os": system["os"],
            "system_family": system["family"],
            "files": verify["files"],
            "bytes": verify["bytes"],
            "bytes_human": human_bytes(verify["bytes"]),
            "iso_included": iso_included,
            "elapsed": elapsed,
            "install_command": install_command,
            "run_hint": f'cd "{final}" && python3 handykit.py',
            "start_note": str(final / "START-HERE.txt"),
        }

    def verify_install(self, root: Path, include_iso: bool = False) -> dict:
        if not root.is_dir():
            raise SetupError(f"The installed folder is missing: {root}")
        files = 0
        total = 0
        errors: list[str] = []
        for item in self.files:
            if _is_iso(item) and not include_iso:
                continue
            rel = str(item["path"])
            path = root / rel
            if not path.is_file():
                errors.append(f"Missing after copy: {rel}")
                continue
            size = path.stat().st_size
            if size != int(item.get("size") or 0):
                errors.append(f"Wrong size: {rel}")
                continue
            if sha256_file(path) != str(item.get("sha256") or "").lower():
                errors.append(f"Checksum mismatch: {rel}")
                continue
            files += 1
            total += size
        if errors:
            raise SetupError("The installed copy did not verify: " + "; ".join(errors[:5]))
        return {"files": files, "bytes": total}


class SetupJob:
    def __init__(self, job_id: str, target: str) -> None:
        self.id = job_id
        self.target = target
        self.status = "running"
        self.percent = 0.0
        self.message = "Starting..."
        self.files_done = 0
        self.bytes_done = 0
        self.total = 0
        self.log: list[str] = []
        self.result: dict | None = None
        self.error = ""
        self.created = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "percent": round(self.percent, 1),
            "message": self.message,
            "files_done": self.files_done,
            "bytes_done": self.bytes_done,
            "total": self.total,
            "bytes_human": human_bytes(self.bytes_done),
            "total_human": human_bytes(self.total),
            "log": self.log[-15:],
            "result": self.result,
            "error": self.error,
            "target": self.target,
            "created": self.created,
        }


class ServerState:
    def __init__(self, payload: Payload, token: str) -> None:
        self.payload = payload
        self.token = token
        self.jobs: dict[str, SetupJob] = {}
        self.lock = threading.Lock()

    def new_job(self) -> SetupJob:
        job = SetupJob(secrets.token_hex(8), "")
        with self.lock:
            self.jobs[job.id] = job
            if len(self.jobs) > 40:
                for key in list(self.jobs)[:-20]:
                    self.jobs.pop(key, None)
        return job


class Handler(BaseHTTPRequestHandler):
    server_version = "FieldKitSetup/1.5"
    protocol_version = "HTTP/1.1"
    server: "SetupHTTPServer"

    def log_message(self, fmt: str, *args) -> None:
        # Keep the terminal quiet; the wizard is the UI. Errors still show in
        # the browser and in the JSON response.
        if os.environ.get("HANDYKIT_SETUP_VERBOSE"):
            super().log_message(fmt, *args)

    def _local_request(self) -> bool:
        try:
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return False
        except (IndexError, TypeError):
            return False
        host = self.headers.get("Host", "").split(":")[0].strip("[]").lower()
        return host in ("127.0.0.1", "localhost", "::1", "")

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        body = json.dumps(data, indent=2).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"ok": False, "error": message})

    def _token_ok(self) -> bool:
        supplied = self.headers.get(TOKEN_HEADER, "")
        return hmac.compare_digest(str(supplied), self.server.state.token)

    def _read_json(self) -> dict:
        content_type = self.headers.get("Content-Type", "")
        if "application/json" not in content_type:
            raise SetupError("Expected application/json.")
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > MAX_BODY:
            raise SetupError("Request body is too large.")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, ValueError) as exc:
            raise SetupError(f"Invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise SetupError("JSON body must be an object.")
        return data

    def do_GET(self) -> None:  # noqa: N802
        if not self._local_request():
            self._error(HTTPStatus.FORBIDDEN, "This setup server only accepts local requests.")
            return
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            try:
                html = (WEB / "wizard.html").read_text(encoding="utf-8")
            except OSError as exc:
                self._error(500, f"Wizard file is missing: {exc}")
                return
            html = html.replace("__FK_SETUP_TOKEN_VALUE__", self.server.state.token)
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path.startswith("/static/"):
            self._static(path[len("/static/"):])
            return
        if path == "/api/state":
            if not self._token_ok():
                self._error(HTTPStatus.FORBIDDEN, "Invalid setup session.")
                return
            self._json(200, self._state())
            return
        if path.startswith("/api/job/"):
            if not self._token_ok():
                self._error(HTTPStatus.FORBIDDEN, "Invalid setup session.")
                return
            job_id = path[len("/api/job/"):]
            with self.server.state.lock:
                job = self.server.state.jobs.get(job_id)
            if not job:
                self._error(404, "Job not found.")
                return
            self._json(200, {"ok": True, "job": job.snapshot()})
            return
        if path == "/api/health":
            self._json(200, {"ok": True, "setup": self.server.state.payload.version})
            return
        self._error(404, "Not found.")

    def _state(self) -> dict:
        payload = self.server.state.payload
        status = payload.status()
        return {
            "ok": True,
            "setup_version": payload.version,
            "app_version": payload.app_version,
            "has_iso": payload.has_iso,
            "iso_bytes": payload.iso_bytes,
            "iso_bytes_human": human_bytes(payload.iso_bytes),
            "app_bytes": payload.app_bytes,
            "app_bytes_human": human_bytes(payload.app_bytes),
            "payload_bytes": payload.payload_bytes,
            "payload_bytes_human": human_bytes(payload.payload_bytes),
            "payload_ready": status["ready"],
            "payload_error": None if status["ready"] else "Payload files are missing or have changed. Rebuild the setup package.",
            "targets": detect_targets(),
            "system": detect_system(),
            "license_required": True,
            "license_server": LICENSE_SERVER_DEFAULT,
            "home": str(Path.home()),
            "platform": sys.platform,
        }

    def _static(self, relative: str) -> None:
        rel = urllib.parse.unquote(relative)
        if not rel or rel.startswith("/") or ".." in Path(rel).parts:
            self._error(404, "Not found.")
            return
        path = (WEB / rel).resolve()
        if not _inside(path, WEB) or not path.is_file():
            self._error(404, "Not found.")
            return
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        try:
            body = path.read_bytes()
        except OSError:
            self._error(404, "Not found.")
            return
        self._send(200, body, content_type)

    def do_POST(self) -> None:  # noqa: N802
        if not self._local_request():
            self._error(HTTPStatus.FORBIDDEN, "This setup server only accepts local requests.")
            return
        if not self._token_ok():
            self._error(HTTPStatus.FORBIDDEN, "Invalid setup session.")
            return
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json()
        except SetupError as exc:
            self._error(400, str(exc))
            return
        if path == "/api/inspect":
            try:
                target = str(body.get("target", ""))
                include_iso = bool(body.get("include_iso", False))
                info = self.server.state.payload.inspect_target(target, include_iso)
            except SetupError as exc:
                self._error(400, str(exc))
                return
            self._json(200, {"ok": True, "inspect": info})
            return
        if path == "/api/install":
            target = str(body.get("target", ""))
            include_iso = bool(body.get("include_iso", False))
            license_key = normalize_license_key(str(body.get("license_key", "")))
            if not license_key:
                self._json(400, {
                    "ok": False,
                    "error": "Enter a valid Field Kit licence key: HK-XXXX-XXXX-XXXX-XXXX-XXXX.",
                })
                return
            license_server = str(body.get("license_server", "") or "").strip()
            info = self.server.state.payload.inspect_target(target, include_iso)
            if not info.get("can_install"):
                self._json(400, {"ok": False, "error": "; ".join(info.get("errors") or ["Target is not usable."]), "inspect": info})
                return
            job = self.server.state.new_job()
            job.target = str(info.get("target") or target)
            self._json(202, {"ok": True, "job_id": job.id, "inspect": info})
            thread = threading.Thread(
                target=self._run_job,
                args=(job, str(info["target"]), include_iso, license_key, license_server),
                daemon=True,
            )
            thread.start()
            return
        self._error(404, "Not found.")

    def _run_job(self, job: SetupJob, target: str, include_iso: bool,
                 license_key: str = "", license_server: str = "") -> None:
        def progress(percent: float, message: str, **extra) -> None:
            job.percent = float(percent)
            job.message = message
            job.files_done = int(extra.get("files_done", job.files_done) or 0)
            job.bytes_done = int(extra.get("bytes_done", job.bytes_done) or 0)
            job.total = int(extra.get("total", job.total) or 0)
            if not job.log or job.log[-1] != message:
                job.log.append(message)
                if len(job.log) > MAX_LOG:
                    job.log = job.log[-MAX_LOG:]

        try:
            result = self.server.state.payload.install(
                target, include_iso, progress,
                license_key=license_key, license_server=license_server,
            )
        except Exception as exc:
            job.status = "error"
            job.error = str(exc)
            job.message = str(exc)
            return
        job.status = "done"
        job.result = result
        job.percent = 100
        job.message = "Installation complete."


class SetupHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, state: ServerState):
        self.state = state
        super().__init__(address, handler)


def create_server(payload: Payload, token: str, port: int = DEFAULT_PORT) -> SetupHTTPServer:
    state = ServerState(payload, token)
    last_error: OSError | None = None
    candidates = [port] if port else [0]
    if port:
        candidates += list(range(port + 1, port + 11))
    for candidate in candidates:
        try:
            return SetupHTTPServer(("127.0.0.1", candidate), Handler, state)
        except OSError as exc:
            last_error = exc
            continue
    # Fall back to an ephemeral port rather than failing on a busy machine.
    try:
        return SetupHTTPServer(("127.0.0.1", 0), Handler, state)
    except OSError as exc:
        raise SetupError(f"Cannot open a local port: {last_error or exc}") from exc


def print_banner(payload: Payload) -> None:
    print("")
    print("  WAINWRIGHTSHANDYSTUDIOS · FIELD KIT SETUP")
    print(f"  Field Kit Setup {payload.version}  ·  app payload {payload.app_version}")
    print("  Local copy · online licence check · no formatting")
    print("")


def cli_main(payload: Payload, args: argparse.Namespace) -> int:
    print_banner(payload)
    system = detect_system()
    print(f"  This computer: {system['os']} · {system['cpu']} · {system['memory_human']} RAM")
    print(f"  Python {system['python']} · free here {system['free_human']}")
    print("")
    status = payload.status()
    if not status["ready"]:
        print("Payload is incomplete:")
        print("  missing:", ", ".join(status["missing"][:5]) or "none")
        print("  changed:", ", ".join(status["bad"][:5]) or "none")
        return 1
    target = args.target
    if not target:
        targets = detect_targets()
        print("Detected targets:")
        for index, item in enumerate(targets, start=1):
            removable = "USB/removable" if item.get("removable") else item.get("kind", "drive")
            print(
                f"  {index:2d}. {item['label']:<24} {item['path']}  "
                f"{human_bytes(item['free'])} free  [{removable}]"
            )
        if not sys.stdin.isatty():
            print("\nNo terminal input. Pass --target PATH --yes for a non-interactive install.")
            return 2
        answer = input("\nChoose a number, or type a target folder: ").strip()
        if not answer:
            print("No target chosen.")
            return 2
        if answer.isdigit() and 1 <= int(answer) <= len(targets):
            target = targets[int(answer) - 1]["path"]
        else:
            target = answer

    include_iso = bool(args.with_iso)
    if payload.has_iso:
        if args.with_iso:
            include_iso = True
        elif args.yes:
            include_iso = False
        else:
            answer = input(
                f"Include Hiren's BootCD PE ({payload.iso_bytes and human_bytes(payload.iso_bytes)})? [y/N] "
            ).strip().lower()
            include_iso = answer in ("y", "yes")
    else:
        include_iso = False
        if args.with_iso:
            print("This payload has no Hiren's ISO. Build it with --with-iso first.")
            return 2

    info = payload.inspect_target(target, include_iso)
    print("\nTarget check")
    print(f"  Target       : {info.get('target', target)}")
    print(f"  Install path : {info.get('install_path', '—')}")
    print(f"  Free space   : {info.get('free_human', '—')} of {info.get('total', 0) and human_bytes(info.get('total'))}")
    print(f"  Need         : {info.get('required_human', '—')}")
    print(f"  App / ISO    : {human_bytes(info.get('app_bytes', 0))} / "
          f"{human_bytes(info.get('iso_bytes', 0)) if include_iso else 'not included'}")
    if info.get("existing_count"):
        print(f"  Existing     : {info['existing_count']} entries  {', '.join(info.get('existing', []))}")
    for warning in info.get("warnings") or []:
        print(f"  Warning      : {warning}")
    for error in info.get("errors") or []:
        print(f"  Error        : {error}")
    if not info.get("can_install"):
        return 1

    key = normalize_license_key(args.license_key or "")
    if args.license_key and not key:
        print("\nThat licence key is not valid. It looks like HK-XXXX-XXXX-XXXX-XXXX-XXXX.")
        return 2
    if not key and sys.stdin.isatty():
        answer = input("\nLicence key (HK-XXXX-XXXX-XXXX-XXXX-XXXX): ").strip()
        key = normalize_license_key(answer)
    if not key:
        print(
            "\nA valid Field Kit licence key is required. The key is checked online "
            "during the install. The app then checks it every 7 days and keeps a "
            "14-day offline grace."
        )
        return 2

    if not args.yes:
        answer = input(f"\nType INSTALL to copy Field Kit into {info['install_path']}: ").strip()
        if answer != "INSTALL":
            print("Cancelled. Nothing was changed.")
            return 1

    def progress(percent: float, message: str, **extra) -> None:
        if sys.stdout.isatty():
            print(f"\r  {percent:5.1f}%  {message[:72]:<72}", end="", flush=True)
        elif percent in (0, 100) or percent % 10 < 1:
            print(f"  {percent:5.1f}%  {message}")

    try:
        result = payload.install(target, include_iso, progress, license_key=key)
    except SetupError as exc:
        print(f"\nInstall failed: {exc}")
        return 1
    if sys.stdout.isatty():
        print()
    print("\nInstalled, verified and activated.")
    print(f"  Path    : {result['install_path']}")
    print(f"  Licence : {result['license_key']} · active on this computer")
    print(f"  Files   : {result['files']}  ·  {result['bytes_human']}")
    print(f"  ISO     : {'included' if result['iso_included'] else 'not included'}")
    print(f"  Guide   : START-HERE.txt has steps for {result.get('system_os') or 'this computer'}")
    print(f"  Start   : {result['run_hint']}")
    print(f"  Notes   : {result['start_note']}")
    return 0


def web_main(payload: Payload, args: argparse.Namespace) -> int:
    token = secrets.token_urlsafe(24)
    server = create_server(payload, token, args.port)
    host, port = server.server_address[:2]
    url = f"http://127.0.0.1:{port}/"
    print_banner(payload)
    print(f"Open: {url}")
    print("The wizard is local-only. Press Ctrl+C to stop.")
    print("")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Field Kit portable setup")
    parser.add_argument("--cli", action="store_true", help="Use the terminal wizard instead of the web wizard")
    parser.add_argument("--target", help="CLI target folder or drive")
    parser.add_argument("--license-key", help="Field Kit licence key (HK-XXXX-XXXX-XXXX-XXXX-XXXX)")
    parser.add_argument("--with-iso", action="store_true", help="Include Hiren's ISO when the payload has it")
    parser.add_argument("--yes", action="store_true", help="CLI: skip prompts (use with --target)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--version", action="store_true", help="Print the setup and payload versions")
    args = parser.parse_args(argv)

    try:
        payload = Payload()
    except SetupError as exc:
        print(f"Setup cannot start: {exc}", file=sys.stderr)
        return 1
    if args.version:
        print(f"Field Kit Setup {payload.version}; app payload {payload.app_version}")
        return 0
    if args.cli:
        return cli_main(payload, args)
    return web_main(payload, args)


if __name__ == "__main__":
    raise SystemExit(main())
