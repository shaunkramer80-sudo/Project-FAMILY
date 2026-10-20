"""Bulk isolation checks with real synthetic adapter inputs, never live wagers."""
from copy import deepcopy
from collections import Counter
import hashlib
import json
import unittest

import test_ticket_binding as binding_fixtures
from family.tickets import TicketStore
from family.ticket_batch import batch_bind


class TicketBatchRedTeamTests(unittest.TestCase):
    def setUp(self):
        self.fixture = binding_fixtures.TicketBindingRedTeamTests(
            "test_valid_link_checks_source_bytes_but_keeps_medical_and_admission_holds")
        self.fixture.setUp()
        receipt = binding_fixtures.synthetic_receipt()
        receipt["tickets"][0]["legs"].append({"name": "Unknown Hockey Player",
                                               "market": "OVER 2.5 SHOTS",
                                               "status": "UNKNOWN"})
        second = deepcopy(receipt["tickets"][0])
        second["id"] = "synthetic-ticket-2"
        second["legs"] = [deepcopy(receipt["tickets"][0]["legs"][0])]
        receipt["tickets"].append(second)
        path = self.fixture.root / "batch-receipt.json"
        path.write_text(json.dumps(receipt))
        self.store = TicketStore(self.fixture.root / "batch-store")
        self.store.import_file(path)
        self.snapshot = self.store.snapshot()

    def tearDown(self):
        self.fixture.tearDown()

    def target(self, ticket_id="synthetic-ticket", leg=1, **changes):
        result = {"ticket_id": ticket_id, "leg": leg,
                  "event_id": binding_fixtures.EVENT_ID,
                  "player_id": binding_fixtures.PLAYER_ID,
                  "sources": str(self.fixture.manifest)}
        result.update(changes)
        return result

    def run_batch(self, targets):
        return batch_bind(self.snapshot, targets, decision_at=binding_fixtures.DECISION)

    def assert_every_leg(self, result):
        keys = {(row["ticket_id"], row["leg"]) for row in result["legs"]}
        self.assertEqual(keys, {("synthetic-ticket", 1), ("synthetic-ticket", 2),
                                ("synthetic-ticket-2", 1)})
        self.assertEqual(len(result["legs"]), 3)

    def test_mixed_success_and_failure_preserve_every_portfolio_leg(self):
        result = self.run_batch([self.target(),
                                 self.target("synthetic-ticket-2", player_id="999999")])
        self.assert_every_leg(result)
        rows = {(r["ticket_id"], r["leg"]): r for r in result["legs"]}
        self.assertEqual(rows[("synthetic-ticket", 1)]["outcome"], "MATCHED_IDENTITY_HOLD")
        self.assertEqual(rows[("synthetic-ticket-2", 1)]["outcome"], "REJECTED")
        self.assertEqual(rows[("synthetic-ticket", 2)]["outcome"], "NOT_TARGETED")
        self.assertEqual(len(result["attempts"]), 2)

    def test_duplicate_target_references_reject_both_without_overwriting(self):
        duplicate = self.target(player_id="999999")
        result = self.run_batch([self.target(), duplicate])
        self.assert_every_leg(result)
        self.assertEqual(len(result["attempts"]), 2)
        self.assertTrue(all(a["outcome"] == "REJECTED" for a in result["attempts"]))
        matched = [r for r in result["legs"] if r["outcome"] == "MATCHED_IDENTITY_HOLD"]
        self.assertEqual(matched, [])

    def test_unknown_ticket_and_leg_are_surfaced_without_inventing_rows(self):
        result = self.run_batch([self.target("missing-ticket"), self.target(leg=99)])
        self.assert_every_leg(result)
        self.assertEqual(len(result["attempts"]), 2)
        self.assertTrue(all(a["outcome"] == "REJECTED" for a in result["attempts"]))
        self.assertTrue(all(r["outcome"] == "NOT_TARGETED" for r in result["legs"]))

    def test_empty_targets_leave_unsupported_and_missing_legs_visible(self):
        result = self.run_batch([])
        self.assert_every_leg(result)
        self.assertEqual(result["attempts"], [])
        self.assertTrue(all(r["outcome"] == "NOT_TARGETED" for r in result["legs"]))

    def test_malformed_targets_do_not_abort_valid_work(self):
        result = self.run_batch([None, {"ticket_id": [], "leg": 1}, self.target()])
        self.assert_every_leg(result)
        self.assertEqual(len(result["attempts"]), 3)
        outcomes = [a["outcome"] for a in result["attempts"]]
        self.assertEqual(outcomes.count("REJECTED"), 2)
        self.assertEqual(outcomes.count("MATCHED_IDENTITY_HOLD"), 1)

    def test_category_counts_reconcile_with_recorded_attempts(self):
        result = self.run_batch([self.target(), self.target("synthetic-ticket-2", player_id="999999"),
                                 self.target("missing-ticket")])
        self.assert_every_leg(result)
        rejected = [a for a in result["attempts"] if a["outcome"] == "REJECTED"]
        self.assertEqual(len(rejected), 2)
        summary = result["summary"]
        expected = dict(Counter(a["category"] for a in result["attempts"]))
        self.assertEqual(summary["attempt_category_counts"], expected)
        self.assertEqual(sum(summary["attempt_category_counts"].values()), 3)
        self.assertEqual(summary["rejected_target_count"], len(rejected))
        self.assertEqual(summary["portfolio_leg_count"], 3)
        self.assertEqual(summary["matched_leg_count"] + summary["rejected_leg_count"] +
                         summary["not_targeted_leg_count"], summary["portfolio_leg_count"])

    def test_bulk_preserves_inputs_sources_and_actual_ledger_bytes(self):
        targets = [self.target(), self.target("synthetic-ticket-2", player_id="999999")]
        before_snapshot, before_targets = deepcopy(self.snapshot), deepcopy(targets)
        paths = [self.store.path, self.fixture.manifest,
                 self.fixture.sources / "scoreboard.json", self.fixture.sources / "roster.json"]
        before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        self.run_batch(targets)
        self.assertEqual(self.snapshot, before_snapshot)
        self.assertEqual(targets, before_targets)
        self.assertEqual(before, {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})

    def test_bulk_identity_matches_do_not_create_release_or_medical_clearance(self):
        result = self.run_batch([self.target(), self.target("synthetic-ticket-2")])
        self.assert_every_leg(result)
        self.assertEqual(result["release"], "HOLD")
        self.assertFalse(result["automatic_clearance"])
        self.assertEqual(sum(r["outcome"] == "MATCHED_IDENTITY_HOLD" for r in result["legs"]), 2)
        self.assertEqual(self.store.snapshot()["totals"]["confirmed_cash_returned"], "0.00")


if __name__ == "__main__":
    unittest.main()
