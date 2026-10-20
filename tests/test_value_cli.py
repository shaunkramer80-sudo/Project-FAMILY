"""Subprocess boundary checks for synthetic value inputs; no real wagers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ValueCLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.input = self.root / "synthetic.json"
        self.data = self.root / "never_created"
        self.repo = Path(__file__).resolve().parents[1]

    def run_cli(self, command, *args, raw=None, payload=None):
        if raw is not None:
            self.input.write_text(raw)
        elif payload is not None:
            self.input.write_text(json.dumps(payload))
        env = dict(os.environ)
        env["PYTHONPATH"] = str(self.repo) + os.pathsep + env.get("PYTHONPATH", "")
        return subprocess.run([sys.executable, "-m", "family", "--data", str(self.data),
                               command, "--file", str(self.input), *args],
                              cwd=self.root, env=env, capture_output=True,
                              text=True, check=False)

    def signal_rows(self):
        rows = []
        for i, (group, outcome) in enumerate([
                ("A", 1), ("A", 1), ("A", 1), ("A", 0),
                ("B", 0), ("B", 0), ("B", 0), ("B", 1)]):
            rows.append({"record_id": f"TRAIN{i}", "season": 2023,
                         "cluster_id": f"TRAIN_EVENT{i}", "group": group,
                         "outcome": outcome})
        rows.extend([
            {"record_id": "TEST_A", "season": 2024, "cluster_id": "EVENT_A", "group": "A", "outcome": 1},
            {"record_id": "TEST_B", "season": 2024, "cluster_id": "EVENT_B", "group": "B", "outcome": 0},
            {"record_id": "UNSEEN", "season": 2024, "cluster_id": "EVENT_C", "group": "C", "outcome": 1},
            {"record_id": "MISSING", "season": 2024, "cluster_id": "EVENT_D", "group": "A", "outcome": None},
        ])
        return rows

    def parlay_payload(self):
        return {"scenario_id": "SYNTHETIC_CLI", "outcome_scope": "SYNTHETIC_BINARY_LEGS",
                "stake": 10, "decimal_odds": 2.4, "dependence": "INDEPENDENCE_SCENARIO",
                "legs": [{"leg_id": "A", "baseline_probability": 0.6, "candidate_probability": 0.7},
                         {"leg_id": "B", "baseline_probability": 0.6, "candidate_probability": 0.65}]}

    def assert_controlled_error(self, result):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("ERROR:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.data.exists())

    def test_signal_flags_reach_model_and_missing_cases_stay_visible(self):
        result = self.run_cli("signal-value", "--train-season", "2023", "--test-season", "2024",
                              "--bootstrap-samples", "23", "--seed", "31",
                              "--outcome-scope", "SYNTHETIC_ROLE_SUCCESS", payload=self.signal_rows())
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["schema"], "FAMILY_SIGNAL_VALUE_V1")
        self.assertEqual(data["parameters"]["outcome_scope"], "SYNTHETIC_ROLE_SUCCESS")
        self.assertEqual(data["bootstrap"]["resamples"], 23)
        self.assertEqual(data["bootstrap"]["seed"], 31)
        self.assertEqual(data["fit"]["train_count"], 8)
        self.assertEqual(data["evaluation"]["scored_record_ids"], ["TEST_A", "TEST_B"])
        self.assertAlmostEqual(data["evaluation"]["baseline"]["brier"], 0.25)
        self.assertAlmostEqual(data["evaluation"]["candidate"]["brier"], 0.0625)
        self.assertEqual(len(data["rows"]), len(self.signal_rows()))
        self.assertEqual(data["release"], "HOLD")
        self.assertEqual(data["guardians"]["schema"], "FAMILY_VALUE_GUARDIANS_V1")
        self.assertEqual(len(data["guardians"]["roster"]), 8)
        self.assertEqual(data["guardians"]["independent_signoff"], "NOT_ESTABLISHED")
        self.assertFalse(self.data.exists())
        self.assertFalse((self.root / "runtime").exists())

    def test_signal_defaults_are_unbound_and_cannot_clear(self):
        result = self.run_cli("signal-value", "--train-season", "2023", "--test-season", "2024",
                              payload=self.signal_rows())
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["parameters"]["outcome_scope"], "UNBOUND_BINARY_OUTCOME")
        self.assertEqual(data["bootstrap"]["requested_resamples"], 1000)
        self.assertEqual(data["bootstrap"]["seed"], 20261020)
        self.assertIsNone(data["ticket_leg_probability"])
        self.assertFalse(data["automatic_clearance"])

    def test_parlay_total_quote_and_stake_are_used_without_writing(self):
        result = self.run_cli("parlay-value", payload=self.parlay_payload())
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["schema"], "FAMILY_PARLAY_VALUE_V1")
        self.assertAlmostEqual(data["baseline"]["joint_probability"], 0.36)
        self.assertAlmostEqual(data["candidate"]["joint_probability"], 0.455)
        self.assertAlmostEqual(data["candidate"]["expected_profit"], 0.92)
        self.assertAlmostEqual(data["baseline"]["expected_profit"], -1.36)
        self.assertEqual(data["release"], "HOLD")
        self.assertTrue(data["scenario_only"])
        self.assertEqual(data["guardians"]["release"], "HOLD")
        self.assertTrue(data["guardians"]["gaps"])
        self.assertFalse(self.data.exists())
        self.assertFalse((self.root / "runtime").exists())

    def test_default_unknown_dependence_does_not_manufacture_point_value(self):
        payload = self.parlay_payload()
        del payload["dependence"]
        del payload["outcome_scope"]
        result = self.run_cli("parlay-value", payload=payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["dependence"], "UNKNOWN")
        self.assertEqual(data["outcome_scope"], "UNBOUND_BINARY_OUTCOME")
        self.assertIsNone(data["candidate"]["joint_probability"])
        self.assertIsNone(data["candidate"]["expected_profit"])
        self.assertAlmostEqual(data["candidate"]["joint_probability_bounds"]["lower"], 0.35)
        self.assertAlmostEqual(data["candidate"]["joint_probability_bounds"]["upper"], 0.65)

    def test_wrong_top_level_shapes_have_controlled_errors(self):
        for command, payload, flags in [
            ("signal-value", {"records": []}, ("--train-season", "2023", "--test-season", "2024")),
            ("parlay-value", [], ()),
        ]:
            with self.subTest(command=command):
                self.assert_controlled_error(self.run_cli(command, *flags, payload=payload))

    def test_ambiguous_nonfinite_and_malformed_json_have_controlled_errors(self):
        for raw in ['{broken', '{"stake":1,"stake":2}', '{"stake":NaN}',
                    '{"stake":Infinity}', '{"stake":1e10000}', '[' * 2000 + '0' + ']' * 2000]:
            with self.subTest(raw=raw):
                self.assert_controlled_error(self.run_cli("parlay-value", raw=raw))

    def test_missing_file_and_directory_input_have_controlled_errors(self):
        self.assert_controlled_error(self.run_cli("parlay-value"))
        self.input.mkdir()
        self.assert_controlled_error(self.run_cli("parlay-value"))

    def test_oversized_file_is_rejected_before_runtime_creation(self):
        self.input.write_bytes(b" " * 10_000_001)
        result = self.run_cli("parlay-value")
        self.assert_controlled_error(result)
        self.assertIn("exceeds 10 MB", result.stderr)

    def test_bad_global_parameters_fail_cleanly(self):
        result = self.run_cli("signal-value", "--train-season", "2024", "--test-season", "2023",
                              payload=self.signal_rows())
        self.assert_controlled_error(result)
        payload = self.parlay_payload()
        payload["decimal_odds"] = 1
        self.assert_controlled_error(self.run_cli("parlay-value", payload=payload))


if __name__ == "__main__":
    unittest.main()
