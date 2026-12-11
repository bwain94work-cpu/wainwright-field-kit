"""Tests for the Field Kit Setup payload and installer."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import fieldkit_setup as setup  # noqa: E402

KEY = "HK-ABCD-EFGH-JKMN-PQRS-TUVW"


def fake_activation(install_root, key, server=""):
    return {"activated": True, "message": "Licence activated for this computer."}


class ManifestTests(unittest.TestCase):
    def test_every_manifest_entry_matches_a_payload_file(self):
        payload = setup.Payload()
        self.assertGreater(len(payload.files), 0)
        for item in payload.files:
            path = payload.app_root / str(item["path"])
            with self.subTest(path=item["path"]):
                self.assertTrue(path.is_file())
                self.assertEqual(path.stat().st_size, item["size"])
                self.assertEqual(setup.sha256_file(path), item["sha256"])

    def test_payload_is_ready(self):
        status = setup.Payload().status()
        self.assertTrue(status["ready"], status)
        self.assertEqual(status["missing_count"], 0)
        self.assertEqual(status["bad_count"], 0)

    def test_missing_file_marks_payload_not_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload_dir = root / "payload"
            payload_dir.mkdir()
            manifest = json.loads((BASE / "payload" / "manifest.json").read_text(encoding="utf-8"))
            manifest["files"] = [{"path": "missing.py", "size": 1, "sha256": "0" * 64}]
            (payload_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            status = setup.Payload(root).status()
            self.assertFalse(status["ready"])
            self.assertEqual(status["missing_count"], 1)


class GuideTests(unittest.TestCase):
    def test_each_os_gets_matching_steps(self):
        from fieldkit_setup import install_guide

        windows = " ".join(step["text"] for step in install_guide("windows"))
        macos = " ".join(step["text"] for step in install_guide("macos"))
        linux = " ".join(step["text"] for step in install_guide("linux"))
        self.assertIn("START-WINDOWS.bat", windows)
        self.assertIn("START-MAC.command", macos)
        self.assertIn("run_handykit.sh", linux)
        self.assertIn("python.org", windows)
        self.assertIn("python.org", macos)


class InstallTests(unittest.TestCase):
    def test_install_copies_every_file_and_writes_records(self):
        payload = setup.Payload()
        expected = sum(1 for item in payload.files if not setup._is_iso(item))
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(setup, "activate_install", side_effect=fake_activation):
                result = payload.install(tmp, license_key=KEY)
            final = Path(result["install_path"])
            self.assertEqual(final.name, "FieldKit")
            self.assertEqual(result["files"], expected)
            self.assertTrue((final / "installed.json").is_file())
            self.assertTrue((final / "START-HERE.txt").is_file())
            self.assertTrue((final / "manifest.json").is_file())
            record = json.loads((final / "installed.json").read_text(encoding="utf-8"))
            self.assertEqual(record["install_path"], str(final))
            self.assertTrue((final / record["manifest"]).is_file())
            self.assertFalse(record["include_iso"])
            self.assertEqual(record["license_key"], "HK-ABCD-…-TUVW")
            self.assertTrue(record["license_active"])
            self.assertTrue(result["license_active"])

    def test_second_install_does_not_overwrite_the_first(self):
        payload = setup.Payload()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(setup, "activate_install", side_effect=fake_activation):
                first = Path(payload.install(tmp, license_key=KEY)["install_path"])
                marker = first / "KEEP.txt"
                marker.write_text("keep me", encoding="utf-8")
                second = Path(payload.install(tmp, license_key=KEY)["install_path"])
            self.assertEqual(second.name, f"FieldKit-{payload.version}")
            self.assertTrue(marker.is_file())


class LicenseGateTests(unittest.TestCase):
    def test_key_format_is_normalised(self):
        self.assertEqual(setup.normalize_license_key("hkabcd efgh-jkmn pqrs tuvw"), KEY)
        self.assertEqual(setup.normalize_license_key("HK-ABCD-EFGH-JKMN-PQRS"), "")
        self.assertEqual(setup.normalize_license_key(""), "")
        self.assertEqual(setup.normalize_license_key("XX-ABCD-EFGH-JKMN-PQRS-TUVW"), "")

    def test_install_refuses_without_a_key(self):
        payload = setup.Payload()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(setup.SetupError):
                payload.install(tmp)
            self.assertFalse((Path(tmp) / "FieldKit").exists())

    def test_failed_activation_removes_the_new_install(self):
        payload = setup.Payload()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(
                setup, "activate_install", side_effect=setup.SetupError("Licence activation failed: seat limit.")
            ):
                with self.assertRaises(setup.SetupError):
                    payload.install(tmp, license_key=KEY)
            self.assertFalse((Path(tmp) / "FieldKit").exists())


if __name__ == "__main__":
    unittest.main()
