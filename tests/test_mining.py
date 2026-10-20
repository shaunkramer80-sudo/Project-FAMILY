"""Synthetic guard tests plus archived factual-count fixture checks, not sports accuracy."""
import copy
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import threading
from urllib.request import urlopen

from family.mining import (THRESHOLDS, ARCHIVE_SHA256, OFFLINE_LAUNCHER,
                           patterns_from_groups, import_report, verified_extract, date_block_contrasts)
from family.media import caption_cues, register
from family.identity import college_links
from family_edge.domain import FamilyError, digest
from family_edge.storage import Repository
from family.core import Ledger
from family.webapp import create_local_server
from family.mining import status_report

ROOT = Path(__file__).resolve().parents[1]


def synthetic_groups():
    out = []
    for sport, position, stat in THRESHOLDS:
        for tier in ("SILVER", "GOLD", "PLATINUM"):
            for phase in ("DISCOVERY", "LATER_EVALUATION"):
                for b, hits in (("HIGH_PRIOR_OPPORTUNITY", 8), ("LOW_PRIOR_OPPORTUNITY", 5)):
                    out.append(dict(sport=sport, position=position, stat=stat, tier=tier, phase=phase,
                                    bin=b, n=10, hits=hits, hit_rate=hits / 10))
    return out


def synthetic_report():
    value = {"schema": "FAMILY_HISTORICAL_MINE_V1", "source_archive_sha256": ARCHIVE_SHA256,
             "scope": ["NFL", "NBA", "NHL", "CFB"], "patterns": patterns_from_groups(synthetic_groups()),
             "ROI": None, "fortress": "HOLD", "vault": "NO_PROMOTION", "test_only": True}
    value["id"] = "history-mine:" + digest(value)
    return value


class MiningGuardTests(unittest.TestCase):
    def test_missing_store_status_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing"
            self.assertEqual(status_report(path), {"status": "NOT_RUN", "records": 0})
            self.assertFalse(path.exists())

    def test_preserved_genuine_groups_reproduce_exact_counts(self):
        groups = json.loads((ROOT / "research/GROUP_COUNTS_FROM_ARCHIVE.json").read_text())
        signals = patterns_from_groups(groups)
        rb = next(r for r in signals if r["sport"] == "NFL" and r["position"] == "RB" and r["threshold"] == 40)
        self.assertEqual((rb["epochs"]["LATER_EVALUATION"]["high"]["hits"], rb["epochs"]["LATER_EVALUATION"]["high"]["n"]), (130, 157))
        self.assertEqual(len(signals), 21)

    def test_http_reads_genuine_mining_store(self):
        report = json.loads((ROOT / "reports/FL01_HISTORICAL_MINING.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "genesis"; import_report(Repository(store), report)
            server = create_local_server(Ledger(Path(tmp) / "ledger"), mining_store=store)
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/status", timeout=5) as response:
                    status = json.load(response)
                self.assertEqual(status["mining"]["historical_games"], 7369)
                with urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=5) as response:
                    self.assertIn("7,369 games", response.read().decode())
            finally:
                server.shutdown(); thread.join(); server.server_close()

    def test_all_predeclared_groups_and_misses_retained(self):
        rows = patterns_from_groups(synthetic_groups())
        self.assertEqual(len(rows), 21)
        self.assertEqual(rows[0]["epochs"]["DISCOVERY"]["high"]["misses"], 2)
        self.assertTrue(all(r["current_player_probability"] is None for r in rows))

    def test_missing_group_rejected(self):
        with self.assertRaises(FamilyError): patterns_from_groups(synthetic_groups()[:-1])

    def test_duplicate_group_rejected(self):
        groups = synthetic_groups()
        with self.assertRaises(FamilyError): patterns_from_groups(groups + groups[:1])

    def test_invalid_count_rejected(self):
        groups = synthetic_groups(); groups[0]["hits"] = 11
        with self.assertRaises(FamilyError): patterns_from_groups(groups)

    def test_rate_mismatch_rejected(self):
        groups = synthetic_groups(); groups[0]["hit_rate"] = .99
        with self.assertRaises(FamilyError): patterns_from_groups(groups)

    def test_contrary_direction_is_not_deleted(self):
        groups = synthetic_groups(); groups[0].update(hits=1, hit_rate=.1)
        rows = patterns_from_groups(groups)
        self.assertEqual(len(rows), 21)
        self.assertFalse(rows[0]["positive_direction_repeated"])

    def test_unknown_archive_cannot_execute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / "bad.zip").write_bytes(b"not trusted")
            with self.assertRaises(FamilyError): verified_extract(root / "bad.zip", root / "extracted")
            self.assertFalse((root / "extracted").exists())

    def test_repository_exact_readback_and_duplicate_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repository(tmp); report = synthetic_report()
            first = import_report(repo, report); second = import_report(repo, report)
            self.assertEqual((first["before"], first["after"], second["after"]), (0, 1, 1))
            self.assertEqual(repo.get("patterns", report["id"]), report)
            self.assertEqual(hashlib.sha256((Path(tmp) / "raw" / first["raw_sha256"]).read_bytes()).hexdigest(), first["raw_sha256"])

    def test_report_tamper_rejected(self):
        report = synthetic_report(); report["patterns"][0]["threshold"] = 999
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FamilyError): import_report(Repository(tmp), report)

    def test_release_and_probability_forgery_rejected(self):
        for field, value in (("fortress", "RELEASED"), ("ROI", 1)):
            r = synthetic_report(); r[field] = value
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(FamilyError): import_report(Repository(tmp), r)

    def test_replay_cannot_open_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "network.py"; p.write_text("import socket\nsocket.create_connection(('example.com',443))\n")
            r = subprocess.run([sys.executable, "-c", OFFLINE_LAUNCHER, tmp, "network.py"], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Historical replay network disabled", r.stderr)

    def test_current_legacy_module_pins_unchanged(self):
        pins = json.loads((ROOT / "research/LEGACY_SOURCE_PINS.json").read_text())
        for name, sha in pins["files"].items():
            if not name.startswith("family_edge/"):
                continue
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), sha, name)

    def test_private_model_pins_when_available(self):
        pins = json.loads((ROOT / "research/LEGACY_SOURCE_PINS.json").read_text())["files"]
        models = {name: sha for name, sha in pins.items() if name.startswith("b24_patterns/")}
        if not all((ROOT / name).is_file() for name in models):
            self.skipTest("Private frozen model artifacts are local checkpoint dependencies, not exported source")
        for name, sha in models.items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), sha, name)

    def test_date_blocks_reproduce_and_keep_shared_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "rows.csv"
            with p.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["sport", "position", "stat", "tier", "phase", "opportunity_bin", "date", "hit"])
                w.writeheader()
                for day in ("2024-01-01", "2024-01-08"):
                    for group, hit in (("HIGH_PRIOR_OPPORTUNITY", 1), ("LOW_PRIOR_OPPORTUNITY", 0)):
                        w.writerow(dict(sport="NFL", position="RB", stat="rushing_yards", tier="GOLD",
                                        phase="SYNTHETIC", opportunity_bin=group, date=day, hit=hit))
            a = date_block_contrasts(p)
            self.assertEqual(a, date_block_contrasts(p))
            self.assertEqual(next(iter(a.values()))["date_blocks"], 2)
            self.assertEqual(next(iter(a.values()))["high_minus_low_date_block_95_interval"], [1.0, 1.0])


class MediaAndIdentityGuardTests(unittest.TestCase):
    def test_caption_timecodes_and_text_preserved(self):
        cues = caption_cues("WEBVTT\n\n00:01.200 --> 00:03.500\nActual words.\n")
        self.assertEqual((cues[0]["start_seconds"], cues[0]["end_seconds"], cues[0]["text"]), (1.2, 3.5, "Actual words."))

    def test_reversed_or_missing_captions_rejected(self):
        for text in ("00:03.000 --> 00:01.000\nBad", "No timed captions"):
            with self.assertRaises(FamilyError): caption_cues(text)

    def test_scan_intake_does_not_invent_ocr_or_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "synthetic-scan.bin"; p.write_bytes(b"TEST_ONLY")
            repo = Repository(Path(tmp) / "store")
            a = register(repo, p, "microfiche", "TEST_ONLY:scan")
            b = register(repo, p, "microfiche", "TEST_ONLY:scan")
            self.assertEqual(a, b)
            self.assertEqual(a["ocr"], "NOT_RUN")
            self.assertFalse(a["pregame_eligible"])
            self.assertEqual(len(repo.rows("genesis", "media_intake")), 1)

    def test_id_joins_ignore_identical_names_and_hold_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "players.csv"
            p.write_text("gsis_id,display_name,college_name,espn_id,rookie_season\nA,Same Name,School A,1,2020\nB,Same Name,School B,2,2020\nB,Other Name,School C,3,2020\n")
            cohort = [{"sport": "NFL", "season": 2024, "player_id": x, "name": "Same Name"} for x in ("A", "B", "C")]
            result = college_links(p, cohort)
            self.assertEqual(len(result["linked"]), 1)
            self.assertEqual(result["linked"][0]["college_name"], "School A")
            self.assertEqual({x["reason"] for x in result["held"]}, {"DUPLICATE_ID", "ID_MISSING"})

    def test_protected_nfl_cohort_rejected_before_join(self):
        with self.assertRaises(FamilyError):
            college_links(Path("not_opened.csv"), [{"sport": "NFL", "season": 2025, "player_id": "A"}])


if __name__ == "__main__": unittest.main()
