"""RED TEAM: captured provider bytes may establish identity, never clearance.

Every provider response below is fabricated for software checks. No private
ticket data, real injury data, or protected holdout is in these fixtures.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from family.tickets import TicketStore
from family.ticket_binding import bind_player, load_source_set


DECISION = "2026-10-20T16:20:00Z"
EVENT_ID = "900001"
PLAYER_ID = "900002"
AWAY_ID = "201"
HOME_ID = "202"
ROOT_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"


def synthetic_team(ident, place):
    return {"id": ident, "displayName": place + " Team", "location": place}


def synthetic_scoreboard():
    status = {"type": {"state": "pre", "completed": False}}
    return {"leagues": [{"id": "46", "abbreviation": "NBA", "slug": "nba"}],
            "events": [{"id": EVENT_ID, "date": "2026-10-20T19:00:00Z",
                        "status": deepcopy(status), "competitions": [
                            {"id": EVENT_ID, "date": "2026-10-20T19:00:00Z",
                             "status": deepcopy(status), "competitors": [
                                 {"id": AWAY_ID, "homeAway": "away", "type": "team",
                                  "team": synthetic_team(AWAY_ID, "Example Away")},
                                 {"id": HOME_ID, "homeAway": "home", "type": "team",
                                  "team": synthetic_team(HOME_ID, "Example Home")}]}]}]}


def synthetic_roster():
    return {"status": "success", "timestamp": "2026-10-20T16:18:59Z",
            "team": synthetic_team(AWAY_ID, "Example Away"),
            "athletes": [{"id": PLAYER_ID, "displayName": "Example Player",
                          "fullName": "Example Player", "status": {"name": "Active"},
                          "injuries": []}]}


def synthetic_receipt():
    return {"as_of": "2026-10-20T10:00:00Z", "source": {"file": "synthetic-receipt.json"},
            "tickets": [{"id": "synthetic-ticket", "title": "Synthetic binding check",
                         "stake": "10.00", "potential_return": "20.00", "status": "OPEN",
                         "legs": [{"name": "Example Player", "team": "Example Away Team",
                                   "event": "at Example Home", "time_et": "3:00 PM",
                                   "market": "OVER 4.5 ASSISTS", "status": "OPEN"}]}]}


class TicketBindingRedTeamTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.sources = self.root / "sources"
        self.sources.mkdir()
        self.manifest = self.sources / "receipts.json"
        self.scoreboard = synthetic_scoreboard()
        self.roster = synthetic_roster()
        self.rows = [self.write_source("scoreboard.json", self.scoreboard,
                                      ROOT_URL + "/scoreboard?dates=20261020"),
                     self.write_source("roster.json", self.roster,
                                      ROOT_URL + "/teams/201/roster")]
        self.write_manifest()
        self.ticket_file = self.root / "receipt.json"
        self.ticket_file.write_text(json.dumps(synthetic_receipt()))
        self.store = TicketStore(self.root / "store")
        self.store.import_file(self.ticket_file)
        self.snapshot = self.store.snapshot()

    def tearDown(self):
        self.temp.cleanup()

    def write_source(self, name, data, url):
        raw = json.dumps(data, sort_keys=True).encode()
        (self.sources / name).write_bytes(raw)
        return {"name": name, "url": url, "http_status": 200,
                "content_type": "application/json;charset=UTF-8",
                "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                "request_started_at": "2026-10-20T16:18:00Z",
                "captured_at": "2026-10-20T16:19:00Z", "last_modified": None,
                "server_date": "Tue, 20 Oct 2026 16:19:00 GMT"}

    def rewrite_source(self, index, data):
        old = self.rows[index]
        replacement = self.write_source(old["name"], data, old["url"])
        self.rows[index] = replacement
        self.write_manifest()

    def write_manifest(self):
        self.manifest.write_text(json.dumps(self.rows, indent=2))

    def bind(self, **kwargs):
        args = dict(ticket_id="synthetic-ticket", leg=1, event_id=EVENT_ID,
                    player_id=PLAYER_ID, decision_at=DECISION)
        args.update(kwargs)
        return bind_player(self.snapshot, self.manifest, **args)

    def test_valid_link_checks_source_bytes_but_keeps_medical_and_admission_holds(self):
        result = self.bind()
        self.assertEqual(result["identity_state"], "LINKED_FROM_CAPTURED_PROVIDER_DATA")
        self.assertIs(result["source_bytes_verified"], True)
        self.assertEqual(result["admission"], "HOLD")
        self.assertEqual(result["original_placement_evidence"], "NOT_ESTABLISHED")
        self.assertEqual(result["medical_availability"], "UNKNOWN")
        self.assertEqual(result["evidence_timing"], "POST_RECEIPT_MONITORING")
        self.assertIn("DATE_FROM_RECEIPT_CONTEXT", [a["code"] for a in result["assumptions"]])
        self.assertEqual(result["bundle"]["observations"], [])
        self.assertEqual(len(result["bundle"]["bindings"]), 1)
        binding = result["bundle"]["bindings"][0]
        self.assertEqual(binding["subject"]["id"], PLAYER_ID)
        self.assertEqual(binding["event"]["id"], EVENT_ID)
        self.assertIsNone(binding["source"]["published_at"])
        self.assertEqual(result["assessment"]["release"], "HOLD")
        self.assertFalse(result["assessment"]["automatic_clearance"])
        self.assertEqual(result["assessment"]["coverage"]["accepted_observations"], 0)

    def test_unknown_publication_is_not_filled_from_generation_or_http_clocks(self):
        self.rows[0]["last_modified"] = "Tue, 20 Oct 2026 16:18:00 GMT"
        self.rows[1]["published_at"] = "2026-10-20T16:18:00Z"
        self.write_manifest()
        result = self.bind()
        self.assertIsNone(result["binding"]["source"]["published_at"])
        self.assertEqual(result["bundle"]["observations"], [])
        self.assertTrue(result["assessment"]["rejected_bindings"])

    def test_altered_source_with_original_receipt_fails_hash_check(self):
        (self.sources / "roster.json").write_text('{"status":"forged"}')
        with self.assertRaises(ValueError):
            self.bind()

    def test_source_size_or_digest_mismatch_fails(self):
        original = deepcopy(self.rows)
        for key, value in [("bytes", self.rows[0]["bytes"] + 1), ("sha256", "0" * 64)]:
            with self.subTest(key=key):
                self.rows = deepcopy(original)
                self.rows[0][key] = value
                self.write_manifest()
                with self.assertRaises(ValueError):
                    self.bind()

    def test_sources_cannot_escape_by_parent_or_absolute_path(self):
        outside = self.root / "outside.json"
        outside.write_bytes((self.sources / "scoreboard.json").read_bytes())
        for name in ["../outside.json", str(outside)]:
            with self.subTest(name=name):
                self.rows[0]["name"] = name
                self.write_manifest()
                with self.assertRaises(ValueError):
                    self.bind()

    def test_symlink_file_and_directory_are_rejected(self):
        original_name = self.rows[0]["name"]
        file_link = self.sources / "linked.json"
        file_link.symlink_to(self.sources / original_name)
        directory_link = self.sources / "linked-directory"
        directory_link.symlink_to(self.sources, target_is_directory=True)
        for name in ["linked.json", "linked-directory/" + original_name]:
            with self.subTest(name=name):
                self.rows[0]["name"] = name
                self.write_manifest()
                with self.assertRaises(ValueError):
                    self.bind()

    def test_cached_sources_are_rechecked_after_file_change(self):
        loaded = load_source_set(self.manifest)
        (self.sources / "roster.json").write_text('{"status":"forged-after-load"}')
        with self.assertRaises(ValueError):
            bind_player(self.snapshot, loaded, ticket_id="synthetic-ticket", leg=1,
                        event_id=EVENT_ID, player_id=PLAYER_ID, decision_at=DECISION)

    def test_caller_cannot_inject_decoded_verified_flags(self):
        with self.assertRaises(ValueError):
            bind_player(self.snapshot, {"verified": True, "scoreboard": self.scoreboard,
                                        "roster": self.roster}, ticket_id="synthetic-ticket",
                        leg=1, event_id=EVENT_ID, player_id=PLAYER_ID, decision_at=DECISION)

    def test_provider_urls_and_exact_endpoint_scopes_are_required(self):
        wrong_urls = [
            ROOT_URL.replace("https://", "http://") + "/scoreboard?dates=20261020",
            ROOT_URL.replace("site.api.espn.com", "site.api.espn.com.evil.test") + "/scoreboard?dates=20261020",
            ROOT_URL + "/scoreboard?dates=20261020&limit=100",
            ROOT_URL + "/scoreboard?dates=20261020&dates=20261021",
            ROOT_URL + "/scoreboard?dates=20261021",
        ]
        for url in wrong_urls:
            with self.subTest(url=url):
                self.rows[0]["url"] = url
                self.write_manifest()
                with self.assertRaises(ValueError):
                    self.bind()

    def test_roster_endpoint_id_must_match_body_team(self):
        self.rows[1]["url"] = ROOT_URL + "/teams/999/roster"
        self.write_manifest()
        with self.assertRaises(ValueError):
            self.bind()

    def test_failed_http_or_capture_order_is_not_usable(self):
        baseline = deepcopy(self.rows)
        mutations = [{"http_status": 403}, {"captured_at": "2026-10-20T16:21:00Z"},
                     {"captured_at": "2026-10-20T16:19:00"},
                     {"request_started_at": "2026-10-20T16:19:01Z"},
                     {"captured_at": None}]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.rows = deepcopy(baseline)
                self.rows[0].update(mutation)
                self.write_manifest()
                with self.assertRaises(ValueError):
                    self.bind()

    def test_duplicate_source_receipts_are_not_last_write_wins(self):
        self.rows.append(deepcopy(self.rows[0]))
        self.write_manifest()
        with self.assertRaises(ValueError):
            self.bind()

    def test_missing_or_duplicate_requested_event_is_rejected(self):
        original = deepcopy(self.scoreboard)
        for mode in ["missing", "duplicate"]:
            with self.subTest(mode=mode):
                data = deepcopy(original)
                if mode == "missing":
                    data["events"][0]["id"] = "999999"
                else:
                    data["events"].append(deepcopy(data["events"][0]))
                self.rewrite_source(0, data)
                with self.assertRaises(ValueError):
                    self.bind()

    def test_wrong_competition_or_multiple_competitions_is_rejected(self):
        original = deepcopy(self.scoreboard)
        for mode in ["wrong-id", "multiple", "wrong-time"]:
            with self.subTest(mode=mode):
                data = deepcopy(original)
                comp = data["events"][0]["competitions"][0]
                if mode == "wrong-id": comp["id"] = "999999"
                elif mode == "multiple": data["events"][0]["competitions"].append(deepcopy(comp))
                else: comp["date"] = "2026-10-20T19:30:00Z"
                self.rewrite_source(0, data)
                with self.assertRaises(ValueError):
                    self.bind()

    def test_wrong_league_or_event_state_cannot_bind(self):
        original = deepcopy(self.scoreboard)
        for mode in ["wrong-league", "in-progress", "completed"]:
            with self.subTest(mode=mode):
                data = deepcopy(original)
                if mode == "wrong-league": data["leagues"][0]["abbreviation"] = "NHL"
                elif mode == "in-progress": data["events"][0]["status"]["type"]["state"] = "in"
                else: data["events"][0]["competitions"][0]["status"]["type"]["completed"] = True
                self.rewrite_source(0, data)
                with self.assertRaises(ValueError):
                    self.bind()

    def test_ambiguous_or_inconsistent_team_identifiers_fail(self):
        original = deepcopy(self.scoreboard)
        for mode in ["duplicate-id", "body-mismatch", "home-away-duplicate"]:
            with self.subTest(mode=mode):
                data = deepcopy(original)
                competitors = data["events"][0]["competitions"][0]["competitors"]
                if mode == "duplicate-id":
                    competitors[1]["id"] = AWAY_ID
                    competitors[1]["team"]["id"] = AWAY_ID
                elif mode == "body-mismatch": competitors[1]["id"] = "999"
                else: competitors[1]["homeAway"] = "away"
                self.rewrite_source(0, data)
                with self.assertRaises(ValueError):
                    self.bind()

    def test_player_id_cannot_be_repaired_by_matching_name(self):
        self.roster["athletes"][0]["id"] = "999999"
        self.rewrite_source(1, self.roster)
        with self.assertRaises(ValueError):
            self.bind()

    def test_duplicate_roster_id_or_display_name_is_ambiguous(self):
        original = deepcopy(self.roster)
        for mode in ["duplicate-id", "duplicate-name"]:
            with self.subTest(mode=mode):
                data = deepcopy(original)
                second = deepcopy(data["athletes"][0])
                if mode == "duplicate-name": second["id"] = "999999"
                data["athletes"].append(second)
                self.rewrite_source(1, data)
                with self.assertRaises(ValueError):
                    self.bind()

    def test_changed_exact_player_or_ticket_team_or_opponent_cannot_fuzzy_match(self):
        for field, value in [("name", "Example Player Jr."), ("team", "Example Home Team"),
                             ("event", "at Another Home"), ("event", "vs Example Home"),
                             ("time_et", "3:30 PM")]:
            with self.subTest(field=field, value=value):
                self.snapshot = self.store.snapshot()
                self.snapshot["tickets"][0]["legs"][0][field] = value
                with self.assertRaises(ValueError):
                    self.bind()

    def test_exact_full_opponent_label_away_is_accepted_without_fuzzy_aliases(self):
        saved = self.snapshot["tickets"][0]["legs"][0]
        saved["event"] = "at Example Home Team"
        result = self.bind()
        self.assertEqual(result["identity_state"], "LINKED_FROM_CAPTURED_PROVIDER_DATA")
        self.assertEqual(result["event"]["home_team_id"], HOME_ID)
        self.assertEqual(result["provider_labels"]["saved_opponent"], "at Example Home Team")
        for label in ["at Example", "at Example Home Teem", "at Example-Home Team",
                      "at EXAMPLE HOME TEAM", "vs Example Home Team"]:
            with self.subTest(label=label):
                saved["event"] = label
                with self.assertRaises(ValueError):
                    self.bind()

    def test_exact_full_opponent_label_home_preserves_vs_side_and_exact_identity(self):
        self.roster["team"] = synthetic_team(HOME_ID, "Example Home")
        self.rows[1]["url"] = ROOT_URL + "/teams/202/roster"
        self.rewrite_source(1, self.roster)
        saved = self.snapshot["tickets"][0]["legs"][0]
        saved["team"] = "Example Home Team"
        saved["event"] = "vs Example Away Team"
        result = self.bind()
        self.assertEqual(result["identity_state"], "LINKED_FROM_CAPTURED_PROVIDER_DATA")
        self.assertEqual(result["subject"]["team_id"], HOME_ID)
        self.assertEqual(result["provider_labels"]["saved_opponent"], "vs Example Away Team")
        for label in ["vs Example", "vs Example Away Teem", "vs Example-Away Team",
                      "vs EXAMPLE AWAY TEAM", "at Example Away Team"]:
            with self.subTest(label=label):
                saved["event"] = label
                with self.assertRaises(ValueError):
                    self.bind()

    def test_roster_team_must_equal_event_team_and_accepted_team(self):
        self.roster["team"]["id"] = HOME_ID
        self.rewrite_source(1, self.roster)
        with self.assertRaises(ValueError):
            self.bind()

    def test_event_date_must_agree_with_receipt_context(self):
        self.snapshot["tickets"][0]["source_as_of"] = "2026-10-19T10:00:00Z"
        with self.assertRaises(ValueError):
            self.bind()

    def test_explicit_event_date_cannot_conflict_with_scoreboard(self):
        self.snapshot["tickets"][0]["legs"][0]["event_date"] = "2026-10-21"
        with self.assertRaises(ValueError):
            self.bind()

    def test_after_tipoff_or_unzoned_decision_is_rejected(self):
        for decision in ["2026-10-20T19:00:00Z", "2026-10-20T16:20:00"]:
            with self.subTest(decision=decision), self.assertRaises(ValueError):
                self.bind(decision_at=decision)

    def test_roster_active_and_absent_injury_flags_never_produce_availability(self):
        result = self.bind()
        self.assertEqual(result["bundle"]["observations"], [])
        self.assertEqual(result["assessment"]["coverage"]["availability_legs"], 0)
        self.roster["athletes"][0]["status"] = {"name": "Inactive"}
        self.roster["athletes"][0]["injuries"] = [{"status": "Out"}]
        self.rewrite_source(1, self.roster)
        changed = self.bind()
        self.assertEqual(changed["bundle"]["observations"], [])
        self.assertEqual(changed["admission"], "HOLD")

    def test_inputs_source_files_and_ticket_ledger_remain_unchanged(self):
        original_snapshot = deepcopy(self.snapshot)
        paths = [self.store.path, self.manifest, self.sources / "scoreboard.json",
                 self.sources / "roster.json"]
        before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        self.bind()
        self.assertEqual(self.snapshot, original_snapshot)
        self.assertEqual(before, {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})

    def test_malformed_source_body_is_value_error(self):
        for body in [None, [], "wrong", {}]:
            with self.subTest(body=body):
                self.rewrite_source(0, body)
                with self.assertRaises(ValueError):
                    self.bind()

    def test_invalid_identifiers_and_failed_chain_marker_cannot_bind(self):
        for kwargs in [{"event_id": None}, {"player_id": []}, {"leg": True},
                       {"leg": 2}, {"ticket_id": "not-in-ledger"}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.bind(**kwargs)
        self.snapshot["integrity"] = "FAIL"
        with self.assertRaises(ValueError):
            self.bind()


if __name__ == "__main__":
    unittest.main()
