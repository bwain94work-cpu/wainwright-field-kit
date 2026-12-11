#!/usr/bin/env python3
"""Build the portable Field Kit setup package.

Copies an app source tree into payload/FieldKit, writes payload/manifest.json,
and creates a light zip. With --with-iso it also includes HirensBootCD and
builds the full zip. The setup code itself is not changed.

Usage:
  python3 build_setup.py --source "/path/to/FieldKit"
  python3 build_setup.py --source "/path/to/FieldKit" --with-iso
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_VERSION = "1.5.0"
DEFAULT_SOURCE = Path("/media/daddy/New Volume/Freebuff Projects/HandyKit")

# Runtime data and build residue must never travel with the installer.
IGNORE_NAMES = {
    ".handykit",
    ".flashkit",
    "__pycache__",
    ".git",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    ".DS_Store",
}
IGNORE_SUFFIXES = {".pyc", ".pyo", ".swp", ".tmp"}

# Screenshots of the app are for the README and the studio site. They are not
# runtime files, so the payload leaves them out.
ROOT_SKIP = {"handykit-look.png", "handykit-preview.png", "fieldkit-look.png", "fieldkit-preview.png", "phone-remote-qr.png"}


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def human_bytes(value: int | float) -> str:
    value = float(value or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def app_version(source: Path) -> str:
    init = source / "handykit" / "__init__.py"
    try:
        text = init.read_text(encoding="utf-8")
        match = re.search(r"__version__\s*=\s*[\"']([^\"']+)[\"']", text)
        return match.group(1) if match else "unknown"
    except OSError:
        return "unknown"


def ignore_factory(with_iso: bool):
    def ignore(directory: str, names: list[str]) -> set[str]:
        current = Path(directory)
        ignored: set[str] = set()
        for name in names:
            if name in IGNORE_NAMES or name.endswith(tuple(IGNORE_SUFFIXES)):
                ignored.add(name)
                continue
            if current == source_root and name in ROOT_SKIP:
                ignored.add(name)
                continue
            # The light package is the app only. The Ventoy tools and the ISO
            # are optional; the app detects an installed Ventoy or falls back
            # to its download guidance. The full package keeps both.
            if not with_iso and current == source_root and name in ("HirensBootCD", "tools"):
                ignored.add(name)
        return ignored

    return ignore


def build_payload(source: Path, with_iso: bool) -> dict:
    global source_root
    source_root = source
    payload = HERE / "payload"
    app_dest = payload / "FieldKit"
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(parents=True)

    if not (source / "handykit.py").is_file() or not (source / "handykit").is_dir():
        raise SystemExit(f"Not a Field Kit source tree: {source}")

    ignore = ignore_factory(with_iso)
    shutil.copytree(
        source,
        app_dest,
        ignore=ignore,
        ignore_dangling_symlinks=True,
    )

    files = []
    iso_paths = []
    for path in sorted(app_dest.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if path.name in IGNORE_NAMES or path.name.endswith(tuple(IGNORE_SUFFIXES)):
            continue
        rel = path.relative_to(app_dest).as_posix()
        size = path.stat().st_size
        entry = {"path": rel, "size": size, "sha256": sha256_file(path)}
        files.append(entry)
        if path.suffix.lower() == ".iso":
            iso_paths.append(rel)

    total = sum(item["size"] for item in files)
    manifest = {
        "format": 1,
        "version": build_version,
        "app_version": app_version(source),
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "has_iso": bool(iso_paths),
        "iso_paths": iso_paths,
        "file_count": len(files),
        "payload_bytes": total,
        "files": files,
    }
    manifest_path = payload / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {
        "manifest": manifest,
        "manifest_path": manifest_path,
        "app_root": app_dest,
        "payload": payload,
        "payload_bytes": total,
    }


def add_tree(zf: zipfile.ZipFile, root: Path, archive_root: str) -> None:
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        if "__pycache__" in path.parts or path.name.endswith(tuple(IGNORE_SUFFIXES)):
            continue
        arc = f"{archive_root}/{path.relative_to(root).as_posix()}"
        if path.suffix.lower() == ".iso":
            zf.write(path, arc, compress_type=zipfile.ZIP_STORED)
        else:
            zf.write(path, arc, compress_type=zipfile.ZIP_DEFLATED)


def build_zip(full: bool) -> tuple[Path, str]:
    dist = HERE / "dist"
    dist.mkdir(exist_ok=True)
    suffix = "Full-" if full else ""
    name = f"FieldKit-Setup-{suffix}{build_version}.zip"
    target = dist / name
    base = "FieldKit-Setup"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for entry in (
            "fieldkit_setup.py",
            "build_setup.py",
            "START-LINUX.sh",
            "START-WINDOWS.bat",
            "START-MAC.command",
            "README.md",
            "installer/",
            "tests/",
        ):
            path = HERE / entry
            if not path.exists():
                continue
            if path.is_file():
                zf.write(path, f"{base}/{entry}")
            else:
                add_tree(zf, path, f"{base}/{entry.rstrip('/')}")
        add_tree(zf, HERE / "payload", f"{base}/payload")
    return target, sha256_file(target)


def main() -> int:
    global build_version
    parser = argparse.ArgumentParser(description="Build the Field Kit portable setup package")
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--with-iso", action="store_true", help="Include HirensBootCD and build the full zip")
    parser.add_argument("--skip-zip", action="store_true")
    args = parser.parse_args()

    build_version = args.version
    source = Path(args.source).expanduser().resolve()
    if not source.is_dir():
        raise SystemExit(f"Source folder not found: {source}")

    if args.with_iso:
        iso_dir = source / "HirensBootCD"
        if not iso_dir.is_dir() or not any(iso_dir.glob("*.iso")):
            raise SystemExit("--with-iso was requested but the source has no HirensBootCD/*.iso")

    print(f"Source : {source}")
    print(f"Version: {build_version} (app reports {app_version(source)})")
    result = build_payload(source, args.with_iso)
    manifest = result["manifest"]
    print(
        f"Payload: {manifest['file_count']} files, "
        f"{human_bytes(manifest['payload_bytes'])}, ISO={manifest['has_iso']}"
    )
    print(f"Manifest: {result['manifest_path']}")

    if args.skip_zip:
        return 0

    target, digest = build_zip(args.with_iso)
    print(f"Zip    : {target}")
    print(f"Bytes  : {target.stat().st_size} ({human_bytes(target.stat().st_size)})")
    print(f"SHA256 : {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
