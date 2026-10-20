"""Synthetic recovery guard tests; genuine 908-test execution has a separate receipt."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile

from family.compatibility import pinned_archive, preserved_write, test_summary
from family_edge.domain import FamilyError


class RecoveryGuardTests(unittest.TestCase):
    def test_wrong_checkpoint_rejected_before_unpack(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.zip"
            path.write_bytes(b"not an approved checkpoint")
            with self.assertRaisesRegex(FamilyError, "Checkpoint hash mismatch"):
                pinned_archive(path, "0" * 64)

    def test_duplicate_members_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.zip"
            with warnings.catch_warnings(), zipfile.ZipFile(path, "w") as archive:
                warnings.simplefilter("ignore", UserWarning)
                archive.writestr("same.txt", "one")
                archive.writestr("same.txt", "two")
            with self.assertRaisesRegex(FamilyError, "Duplicate archive members"):
                pinned_archive(path, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_existing_changed_dependency_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frozen.json"
            path.write_bytes(b"existing")
            with self.assertRaises(FamilyError):
                preserved_write(path, b"different")
            self.assertEqual(path.read_bytes(), b"existing")

    def test_symlink_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaises(FamilyError):
                preserved_write(link / "frozen.json", b"synthetic")
            self.assertFalse((target / "frozen.json").exists())

    def test_exact_recovery_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "models" / "frozen.json"
            self.assertTrue(preserved_write(path, b"synthetic", check_only=True))
            self.assertFalse(path.exists())
            self.assertTrue(preserved_write(path, b"synthetic"))
            self.assertFalse(preserved_write(path, b"synthetic"))

    def test_missing_skipped_and_failed_test_output_cannot_pass(self):
        self.assertEqual(test_summary("Ran 908 tests in 1.0s\n\nOK\n", 0)["status"], "PASS")
        for text, code in (("Ran 908 tests in 1.0s\n", 0),
                           ("Ran 908 tests in 1.0s\n\nOK (skipped=1)\n", 0),
                           ("Ran 908 tests in 1.0s\n\nFAILED (failures=2, errors=1)\n", 1)):
            self.assertEqual(test_summary(text, code)["status"], "FAIL")
        self.assertEqual(test_summary("Ran 908 tests in 1.0s\nFAILED (failures=2, errors=1)\n", 1)["errors"], 1)
