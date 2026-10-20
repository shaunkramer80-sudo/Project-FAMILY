"""CLI integration against synthetic source bytes and the real ticket store."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from family.tickets import TicketStore


class BindingCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = TicketStore(self.root / "tickets")
        source = self.root / "ticket.json"
        source.write_text(json.dumps({"as_of": "2026-10-20T10:00:00Z", "source": {"id": "SYNTHETIC"},
            "tickets": [{"id": "DEMO", "title": "Synthetic only", "stake": "1.00",
                         "potential_return": "2.00", "legs": [{"name": "Example Player",
                         "team": "Example Away", "event": "at ExampleHome", "time_et": "3:00 PM",
                         "market": "OVER 4.5 ASSISTS"}]}]}))
        self.store.import_file(source)
        pre = {"type": {"state": "pre", "completed": False}}
        teams = [{"id": "9002", "homeAway": "away", "team": {"id": "9002",
                  "displayName": "Example Away", "location": "ExampleAway"}},
                 {"id": "9003", "homeAway": "home", "team": {"id": "9003",
                  "displayName": "Example Home", "location": "ExampleHome"}}]
        board = {"leagues": [{"id": "46", "slug": "nba", "abbreviation": "NBA"}],
                 "events": [{"id": "9001", "date": "2026-10-20T19:00Z", "status": pre,
                             "competitions": [{"id": "9001", "date": "2026-10-20T19:00Z",
                             "status": pre, "competitors": teams}]}]}
        roster = {"status": "success", "timestamp": "2026-10-20T11:00:00Z",
                  "team": {"id": "9002", "displayName": "Example Away", "location": "ExampleAway"},
                  "athletes": [{"id": "9004", "fullName": "Example Player", "displayName": "Example Player",
                                "injuries": [], "status": {"name": "Active"}}]}
        receipts = []
        for name, data, endpoint in [("board.json", board, "scoreboard?dates=20261020"),
                                     ("roster.json", roster, "teams/9002/roster")]:
            raw = json.dumps(data).encode()
            (self.root / name).write_bytes(raw)
            receipts.append({"name": name, "url": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/" + endpoint,
                             "http_status": 200, "content_type": "application/json", "bytes": len(raw),
                             "sha256": hashlib.sha256(raw).hexdigest(), "captured_at": "2026-10-20T11:00:01Z"})
        self.manifest = self.root / "sources.json"
        self.manifest.write_text(json.dumps(receipts))

    def run_cli(self):
        return subprocess.run([sys.executable, "-m", "family", "ticket-bind", "--sources", str(self.manifest),
                               "--store", str(self.store.path.parent), "--ticket", "DEMO", "--leg", "1",
                               "--event", "9001", "--player", "9004", "--decision-at", "2026-10-20T16:00:00Z"],
                              text=True, capture_output=True, check=False)

    def test_cli_builds_identity_but_does_not_create_clearance_or_change_ledger(self):
        before = hashlib.sha256(self.store.path.read_bytes()).hexdigest()
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["identity_state"], "LINKED_FROM_CAPTURED_PROVIDER_DATA")
        self.assertEqual(data["event"]["id"], "9001")
        self.assertEqual(data["subject"]["id"], "9004")
        self.assertIsNone(data["binding"]["source"]["published_at"])
        self.assertEqual(data["admission"], "HOLD")
        self.assertEqual(data["medical_availability"], "UNKNOWN")
        self.assertEqual(data["bundle"]["observations"], [])
        self.assertEqual(before, hashlib.sha256(self.store.path.read_bytes()).hexdigest())

    def test_cli_tampered_source_is_a_controlled_error_without_ledger_change(self):
        before = hashlib.sha256(self.store.path.read_bytes()).hexdigest()
        with (self.root / "roster.json").open("ab") as stream:
            stream.write(b" ")
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(before, hashlib.sha256(self.store.path.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
