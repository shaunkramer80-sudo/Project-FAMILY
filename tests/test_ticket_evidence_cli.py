"""End-to-end read-only boundary for the operational evidence command."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from family.tickets import TicketStore


class TicketEvidenceCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = self.root / "tickets"
        self.evidence = self.root / "evidence.json"
        self.evidence.write_text(json.dumps({"schema": "FAMILY_TICKET_EVIDENCE_V1",
                                             "bindings": [], "observations": []}))

    def run_cli(self, *extra):
        return subprocess.run([sys.executable, "-m", "family", "ticket-evidence",
                               "--store", str(self.store), "--file", str(self.evidence),
                               "--decision-at", "2026-10-20T16:00:00Z", *extra],
                              text=True, capture_output=True, check=False)

    def test_empty_store_is_read_only_and_cannot_release(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["release"], "HOLD")
        self.assertFalse(data["automatic_clearance"])
        self.assertEqual(data["legs"], [])
        self.assertFalse(self.store.exists())

    def test_real_ledger_assessment_keeps_every_leg_and_database_bytes(self):
        receipt = self.root / "receipt.json"
        receipt.write_text(json.dumps({"as_of": "2026-10-20T10:00:00Z",
            "source": {"id": "SYNTHETIC-CLI-RECEIPT"}, "tickets": [{
                "id": "DEMO", "title": "Synthetic two-leg receipt", "stake": "10.00",
                "potential_return": "20.00", "legs": [
                    {"name": "Synthetic player", "market": "OVER 9.5 points"},
                    {"name": "Synthetic team", "market": "Moneyline"}]}]}))
        ledger = TicketStore(self.store)
        ledger.import_file(receipt)
        before = hashlib.sha256(ledger.path.read_bytes()).hexdigest()
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["legs"]), 2)
        self.assertTrue(all(row["binding_status"] == "MISSING" for row in data["legs"]))
        self.assertEqual(data["release"], "HOLD")
        self.assertEqual(before, hashlib.sha256(ledger.path.read_bytes()).hexdigest())
        self.assertEqual(ledger.snapshot()["totals"]["confirmed_cash_returned"], "0.00")

    def test_malformed_input_is_a_controlled_error(self):
        self.evidence.write_text("{broken")
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.store.exists())

    def test_nan_age_policy_is_a_controlled_error(self):
        result = self.run_cli("--max-age-hours", "nan")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.store.exists())

    def test_oversized_bundle_fails_before_reading_ledger(self):
        self.evidence.write_bytes(b" " * 10_000_001)
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("exceeds 10 MB", result.stderr)
        self.assertFalse(self.store.exists())


if __name__ == "__main__":
    unittest.main()
