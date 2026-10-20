"""RED TEAM: admission cannot turn stale or mismatched records into clearance.

All rows are synthetic, with reserved example.test source locators.  These are
software rejection checks, not authenticated injury reports or forecast tests.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from family.tickets import TicketStore
from family.ticket_evidence import assess, contract_fingerprint


DECISION = "2026-10-20T12:00:00Z"
DEFAULT_BUNDLE = object()


def receipt():
    return {"as_of": "2026-10-20T09:00:00Z", "source": {"file": "synthetic-slip.json"},
            "tickets": [{"id": "synthetic-T1", "title": "Synthetic test only",
                         "stake": "10.00", "potential_return": "25.00", "status": "OPEN",
                         "legs": [{"name": "Synthetic Player", "market": "OVER 19.5 POINTS",
                                   "status": "OPEN"}]}]}


def source(source_id="synthetic-report-1"):
    return {"id": source_id, "locator": "https://example.test/" + source_id,
            "sha256": "a" * 64, "published_at": "2026-10-20T10:00:00Z",
            "captured_at": "2026-10-20T10:01:00Z"}


def evidence_bundle(snapshot):
    ticket = snapshot["tickets"][0]
    target = {"ticket_id": ticket["id"], "leg": 1,
              "contract_sha256": contract_fingerprint(ticket, 1),
              "event": {"provider": "example", "id": "game-001", "league": "NBA",
                        "home_team_id": "team-A", "away_team_id": "team-B",
                        "starts_at": "2026-10-20T18:00:00Z"},
              "subject": {"kind": "PLAYER", "provider": "example", "id": "player-001",
                          "team_id": "team-A"}}
    binding = {**deepcopy(target), "source": source("synthetic-binding-1")}
    observation = {**deepcopy(target), "id": "synthetic-observation-1",
                   "evidence_type": "AVAILABILITY", "evidence_class": "OFFICIAL_REPORT",
                   "value": "AVAILABLE", "source": source(), "conflicts": []}
    return {"schema": "FAMILY_TICKET_EVIDENCE_V1", "bindings": [binding],
            "observations": [observation]}


def accepted(result):
    return [o for leg in result["legs"] for o in leg["accepted_observations"]]


class TicketEvidenceRedTeamTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = TicketStore(self.root / "store")
        self.file = self.root / "receipt.json"
        self.file.write_text(json.dumps(receipt()))
        self.store.import_file(self.file)
        self.snapshot = self.store.snapshot()
        self.bundle = evidence_bundle(self.snapshot)

    def tearDown(self):
        self.temp.cleanup()

    def run_assessment(self, bundle=DEFAULT_BUNDLE, snapshot=None, **kwargs):
        return assess(self.snapshot if snapshot is None else snapshot,
                      self.bundle if bundle is DEFAULT_BUNDLE else bundle,
                      decision_at=kwargs.pop("decision_at", DECISION), **kwargs)

    def assert_not_admitted(self, result):
        self.assertEqual(accepted(result), [])
        self.assertEqual(result["release"], "HOLD")
        self.assertFalse(result["automatic_clearance"])
        self.assertTrue(result["rejected_observations"] or result["rejected_bindings"]
                        or result["legs"][0]["reasons"])

    def test_valid_attachment_preserves_source_without_release_or_approval(self):
        result = self.run_assessment()
        self.assertEqual(len(accepted(result)), 1)
        self.assertEqual(accepted(result)[0], self.bundle["observations"][0])
        self.assertEqual(result["release"], "HOLD")
        self.assertFalse(result["automatic_clearance"])
        self.assertEqual(result["vault"], "NO_PROMOTION")
        self.assertEqual(result["independent_reviews"], "NOT_RECEIVED")
        self.assertEqual(result["legs"][0]["coverage"]["AVAILABILITY"], 1)
        self.assertEqual(result["legs"][0]["coverage"]["ROLE"], 0)

    def test_exact_line_change_invalidates_binding_and_observation(self):
        changed = deepcopy(self.snapshot)
        changed["tickets"][0]["legs"][0]["market"] = "OVER 20.5 POINTS"
        self.assert_not_admitted(self.run_assessment(snapshot=changed))

    def test_fingerprint_includes_ticket_and_exact_leg_but_excludes_result_status(self):
        ticket = deepcopy(self.snapshot["tickets"][0])
        original = contract_fingerprint(ticket, 1)
        ticket["legs"][0]["status"] = "WON"
        ticket["status"] = "WON"
        ticket["cash_returned"] = "25.00"
        ticket["updates"] = [{"observation": "result only"}]
        self.assertEqual(contract_fingerprint(ticket, 1), original)
        ticket["id"] = "synthetic-T2"
        self.assertNotEqual(contract_fingerprint(ticket, 1), original)

    def test_wrong_event_team_player_namespace_or_date_cannot_join_by_name(self):
        changes = [("event", "id", "game-002"), ("event", "league", "NHL"),
                   ("event", "provider", "another-provider"),
                   ("event", "home_team_id", "team-C"),
                   ("event", "away_team_id", "team-C"),
                   ("event", "starts_at", "2026-10-21T18:00:00Z"),
                   ("subject", "id", "another-player"),
                   ("subject", "team_id", "team-B"),
                   ("subject", "provider", "another-provider")]
        for container, field, value in changes:
            with self.subTest(container=container, field=field):
                data = deepcopy(self.bundle)
                data["observations"][0][container][field] = value
                data["observations"][0]["name"] = "Synthetic Player"
                self.assert_not_admitted(self.run_assessment(data))

    def test_absent_or_ambiguous_identifiers_are_not_inferred(self):
        for container, field in [("event", "id"), ("event", "provider"),
                                 ("subject", "id"), ("subject", "provider"),
                                 ("subject", "team_id")]:
            for value in [None, "", "UNKNOWN", [], ["one", "two"]]:
                with self.subTest(container=container, field=field, value=value):
                    data = deepcopy(self.bundle)
                    data["observations"][0][container][field] = value
                    self.assert_not_admitted(self.run_assessment(data))

    def test_null_crosswalk_in_binding_cannot_be_repaired_by_display_name(self):
        data = deepcopy(self.bundle)
        data["bindings"][0]["subject"]["id"] = None
        data["bindings"][0]["subject"]["name"] = "Synthetic Player"
        self.assert_not_admitted(self.run_assessment(data))

    def test_same_team_event_or_outsider_subject_is_not_a_valid_binding(self):
        for mismatch in ["same-team", "outsider", "unsupported-league"]:
            with self.subTest(mismatch=mismatch):
                data = deepcopy(self.bundle)
                for row in data["bindings"] + data["observations"]:
                    if mismatch == "same-team":
                        row["event"]["away_team_id"] = row["event"]["home_team_id"]
                    elif mismatch == "outsider":
                        row["subject"]["team_id"] = "team-outside-event"
                    else:
                        row["event"]["league"] = "NFL"
                self.assert_not_admitted(self.run_assessment(data))

    def test_source_requires_publication_capture_digest_and_identity(self):
        for field, value in [("published_at", None), ("captured_at", None),
                             ("published_at", "2026-10-20T10:00:00"),
                             ("captured_at", "2026-10-20T10:01:00"),
                             ("sha256", "not-a-hash"), ("id", ""), ("locator", "")]:
            for kind in ["bindings", "observations"]:
                with self.subTest(field=field, kind=kind):
                    data = deepcopy(self.bundle)
                    data[kind][0]["source"][field] = value
                    self.assert_not_admitted(self.run_assessment(data))

    def test_report_and_modification_clocks_do_not_replace_unknown_publication(self):
        data = deepcopy(self.bundle)
        data["observations"][0]["source"].update(
            published_at=None, report_at="2026-10-20T10:00:00Z",
            modified_at="2026-10-20T10:00:00Z")
        self.assert_not_admitted(self.run_assessment(data))

    def test_post_cutoff_capture_or_publication_rejected(self):
        for pub, capture in [("2026-10-20T10:00:00Z", "2026-10-20T12:00:01Z"),
                             ("2026-10-20T12:00:01Z", "2026-10-20T12:00:02Z"),
                             ("2026-10-20T11:00:00Z", "2026-10-20T10:00:00Z")]:
            with self.subTest(pub=pub, capture=capture):
                data = deepcopy(self.bundle)
                data["observations"][0]["source"].update(published_at=pub, captured_at=capture)
                self.assert_not_admitted(self.run_assessment(data))

    def test_recapturing_old_report_does_not_refresh_it(self):
        data = deepcopy(self.bundle)
        data["observations"][0]["source"].update(published_at="2026-10-18T10:00:00Z",
                                               captured_at="2026-10-20T11:59:00Z")
        self.assert_not_admitted(self.run_assessment(data))

    def test_started_event_or_unzoned_decision_rejected(self):
        self.assert_not_admitted(self.run_assessment(decision_at="2026-10-20T18:00:00Z"))
        with self.assertRaises(ValueError):
            self.run_assessment(decision_at="2026-10-20T12:00:00")

    def test_equivalent_zoned_event_times_match_without_rewriting_original(self):
        data = deepcopy(self.bundle)
        data["observations"][0]["event"]["starts_at"] = "2026-10-20T14:00:00-04:00"
        before = deepcopy(data)
        result = self.run_assessment(data, decision_at="2026-10-20T08:00:00-04:00")
        self.assertEqual(len(accepted(result)), 1)
        self.assertEqual(data, before)
        self.assertEqual(accepted(result)[0]["event"]["starts_at"],
                         "2026-10-20T14:00:00-04:00")

    def test_duplicate_target_binding_is_not_last_write_wins(self):
        data = deepcopy(self.bundle)
        duplicate = deepcopy(data["bindings"][0])
        duplicate["subject"]["id"] = "another-player"
        data["bindings"].append(duplicate)
        self.assert_not_admitted(self.run_assessment(data))

    def test_duplicate_observation_ids_reject_all_conflicting_rows(self):
        data = deepcopy(self.bundle)
        duplicate = deepcopy(data["observations"][0])
        duplicate["value"] = "OUT"
        data["observations"].append(duplicate)
        result = self.run_assessment(data)
        self.assert_not_admitted(result)
        self.assertEqual(len(result["rejected_observations"]), 2)

    def test_conflict_and_hypothesis_cannot_become_admitted_facts(self):
        data = deepcopy(self.bundle)
        data["observations"][0]["conflicts"] = ["NARRATIVE_VS_BOX_STARTING_BACKCOURT"]
        self.assert_not_admitted(self.run_assessment(data))
        data = deepcopy(self.bundle)
        data["observations"][0].update(evidence_type="ROLE", evidence_class="HYPOTHESIS",
                                       value="Unverified replacement forecast")
        self.assert_not_admitted(self.run_assessment(data))

    def test_roles_keep_direct_and_relayed_classes_and_reject_future_observed_start(self):
        data = deepcopy(self.bundle)
        data["observations"] = []
        for idx, evidence_class in enumerate(["DIRECT_COACH", "TEAM_RELAYED", "OBSERVED_START"]):
            row = deepcopy(self.bundle["observations"][0])
            row.update(id=f"role-{idx}", evidence_type="ROLE", evidence_class=evidence_class,
                       value="Synthetic dated role statement")
            data["observations"].append(row)
        result = self.run_assessment(data)
        self.assertEqual([row["evidence_class"] for row in accepted(result)],
                         ["DIRECT_COACH", "TEAM_RELAYED"])
        self.assertEqual(len(result["rejected_observations"]), 1)
        self.assertEqual(result["rejected_observations"][0]["record"]["evidence_class"],
                         "OBSERVED_START")
        self.assertIn("FUTURE_START_CANNOT_BE_OBSERVED_PREGAME",
                      result["rejected_observations"][0]["reasons"])
        self.assertEqual(result["release"], "HOLD")

    def test_distinct_ids_with_contradictory_availability_cannot_bypass_conflict_gate(self):
        data = deepcopy(self.bundle)
        second = deepcopy(data["observations"][0])
        second.update(id="synthetic-observation-2", value="OUT")
        data["observations"].append(second)
        result = self.run_assessment(data)
        self.assert_not_admitted(result)
        self.assertEqual(len(result["rejected_observations"]), 2)
        self.assertTrue(all("CONFLICTING_AVAILABILITY_OBSERVATIONS" in r["reasons"]
                            for r in result["rejected_observations"]))

    def test_free_text_medical_status_is_not_usable_availability(self):
        for value in ["Probably feels fine", "READY!", "healthy-ish"]:
            with self.subTest(value=value):
                data = deepcopy(self.bundle)
                data["observations"][0]["value"] = value
                self.assert_not_admitted(self.run_assessment(data))

    def test_source_hash_declaration_is_not_source_verification(self):
        result = self.run_assessment()
        self.assertEqual(result["source_authenticity"], "NOT_VERIFIED")

    def test_unrecognized_kind_and_class_fail_closed(self):
        for field, value in [("evidence_type", "PROJECTION"), ("evidence_class", "RUMOR")]:
            with self.subTest(field=field):
                data = deepcopy(self.bundle)
                data["observations"][0][field] = value
                self.assert_not_admitted(self.run_assessment(data))

    def test_missing_evidence_yields_unknown_coverage_for_every_leg(self):
        data = {"schema": "FAMILY_TICKET_EVIDENCE_V1", "bindings": [], "observations": []}
        result = self.run_assessment(data)
        self.assertEqual(len(result["legs"]), 1)
        self.assertEqual(result["legs"][0]["coverage"], {"AVAILABILITY": 0, "ROLE": 0})
        self.assertEqual(result["legs"][0]["binding_status"], "MISSING")
        self.assertTrue(result["legs"][0]["missing_evidence"])
        self.assert_not_admitted(result)

    def test_unknown_availability_does_not_provide_usable_coverage(self):
        data = deepcopy(self.bundle)
        data["observations"][0]["value"] = "UNKNOWN"
        result = self.run_assessment(data)
        self.assertEqual(result["legs"][0]["coverage"]["AVAILABILITY"], 0)
        self.assertEqual(result["release"], "HOLD")
        self.assertFalse(result["automatic_clearance"])

    def test_invalid_policy_bounds_are_explicit_errors(self):
        for value in [0, -1, True, float("nan"), float("inf"), "24", None, 10 ** 400]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_assessment(max_age_hours=value)

    def test_input_objects_and_actual_store_are_unchanged_by_assessment(self):
        self.store.observe("synthetic-T1", "WON", leg=1,
                           observed_at="2026-10-20T10:30:00Z", source="synthetic result observation")
        snapshot = self.store.snapshot()
        before_snapshot, before_bundle = deepcopy(snapshot), deepcopy(self.bundle)
        before_bytes = hashlib.sha256(self.store.path.read_bytes()).hexdigest()
        self.run_assessment(snapshot=snapshot)
        self.assertEqual(snapshot, before_snapshot)
        self.assertEqual(self.bundle, before_bundle)
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), before_bytes)
        self.assertEqual(self.store.snapshot()["tickets"][0]["status"], "OPEN")
        self.assertEqual(self.store.snapshot()["totals"]["confirmed_cash_returned"], "0.00")

    def test_decision_cannot_precede_ticket_source(self):
        snapshot = deepcopy(self.snapshot)
        snapshot["tickets"][0]["source_as_of"] = "2026-10-20T12:00:01Z"
        data = evidence_bundle(snapshot)
        self.assert_not_admitted(self.run_assessment(data, snapshot=snapshot))

    def test_malformed_rows_are_retained_as_rejections(self):
        for bad in [None, True, [], "bad", {}, {"id": ["not", "hashable"]}]:
            for kind in ["bindings", "observations"]:
                with self.subTest(bad=bad, kind=kind):
                    data = deepcopy(self.bundle)
                    data[kind] = [bad]
                    result = self.run_assessment(data)
                    self.assert_not_admitted(result)
                    rejected_key = "rejected_" + kind
                    self.assertEqual(result[rejected_key][0]["record"], bad)

    def test_nested_malformed_fields_do_not_crash_or_attach(self):
        bad_fields = [("event", None), ("event", []), ("subject", True),
                      ("subject", []), ("source", []), ("source", "bad"),
                      ("ticket_id", []), ("leg", True), ("leg", "1"),
                      ("contract_sha256", []), ("conflicts", None)]
        for field, value in bad_fields:
            with self.subTest(field=field, value=value):
                data = deepcopy(self.bundle)
                data["observations"][0][field] = value
                self.assert_not_admitted(self.run_assessment(data))

    def test_fingerprint_invalid_leg_indices_are_deliberate_errors(self):
        for value in [0, -1, 2, True, "1", None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                contract_fingerprint(self.snapshot["tickets"][0], value)

    def test_failed_local_chain_marker_cannot_supply_a_ticket_snapshot(self):
        snapshot = deepcopy(self.snapshot)
        snapshot["integrity"] = "FAIL"
        with self.assertRaises(ValueError):
            self.run_assessment(snapshot=snapshot)

    def test_bad_envelopes_raise_value_errors_not_incidental_exceptions(self):
        for bad in [None, [], "bad", {}, {"schema": "wrong", "bindings": [], "observations": []},
                    {"schema": "FAMILY_TICKET_EVIDENCE_V1", "bindings": {}, "observations": []}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.run_assessment(bad)


if __name__ == "__main__":
    unittest.main()
