import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from family.core import Ledger, LedgerIntegrityError, CLASSIFICATIONS, GATES
from family.webapp import render


class FamilyFoundationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = Ledger(Path(self.tmp.name) / 'data')

    def test_init_does_not_erase_existing(self):
        self.assertTrue(self.ledger.init())
        self.assertFalse(self.ledger.init())
        self.assertEqual(self.ledger.read(), [])

    def test_default_fail_closed(self):
        s = self.ledger.summary()
        self.assertEqual(s['release'], 'HOLD')
        self.assertEqual(s['vault'], 'NO_PROMOTION')
        self.assertTrue(all(g['state'] == 'UNVERIFIED' for g in s['gates']))

    def test_no_jo_ethics_signer(self):
        ethics = next(g for g in self.ledger.summary()['gates'] if g['id'] == 'ethics')
        self.assertIn('UNRESOLVED', ethics['owner'])
        self.assertNotIn('JO', ethics['owner'])

    def test_source_and_digest_recorded_without_trust(self):
        path = Path(self.tmp.name) / 'evidence.txt'
        path.write_bytes(b'raw source bytes')
        r = self.ledger.record_evidence('local:evidence.txt', 'Source', local_file=path)
        self.assertEqual(len(r['payload']['source_sha256']), 64)
        self.assertEqual(r['payload']['verification'], 'UNVERIFIED')
        self.assertEqual(self.ledger.summary()['evidence_records'], 1)

    def test_multiple_events_hash_linked(self):
        self.ledger.record_evidence('source', 'what was observed')
        self.ledger.record_claim('could be true', 'ASSUMPTION')
        a, b = self.ledger.read()
        self.assertEqual(b['previous_hash'], a['hash'])
        self.assertEqual(b['sequence'], 2)

    def test_bad_hash_detection_blocks(self):
        self.ledger.record_evidence('source', 'original')
        f = self.ledger.path
        f.write_text(f.read_text().replace('original', 'fabricated'), encoding='utf-8')
        with self.assertRaises(LedgerIntegrityError):
            self.ledger.read()
        self.assertEqual(self.ledger.summary()['integrity'], 'FAIL')
        self.assertEqual(self.ledger.summary()['release'], 'HOLD')

    def test_fact_requires_evidence(self):
        with self.assertRaisesRegex(ValueError, 'FACT requires evidence'):
            self.ledger.record_claim('We won', 'FACT')

    def test_fact_still_unverified_with_evidence(self):
        src = self.ledger.record_evidence('replay', 'outcome')
        claim = self.ledger.record_claim('Outcome report exists', 'FACT', [src['sequence']])
        self.assertEqual(claim['payload']['verification'], 'UNVERIFIED')
        self.assertEqual(self.ledger.summary()['vault'], 'NO_PROMOTION')

    def test_fact_cannot_use_claim_as_evidence(self):
        self.ledger.record_claim('guess', 'ASSUMPTION')
        with self.assertRaises(ValueError):
            self.ledger.record_claim('fact?', 'FACT', [1])

    def test_bad_classification(self):
        with self.assertRaises(ValueError):
            self.ledger.record_claim('hopeful', 'CERTAIN')

    def test_classifications_complete(self):
        self.assertEqual(CLASSIFICATIONS, {'FACT', 'ASSUMPTION', 'KNOWN_UNKNOWN', 'DISPUTED', 'NOT_APPLICABLE', 'UNKNOWN_UNKNOWN'})

    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            self.ledger.record_evidence('x', 'y', observed_at='2026-10-19T12:01:00')

    def test_unknown_source_status(self):
        self.ledger.record_evidence('screenshot:not_uploaded', 'user statement')
        self.assertIsNone(self.ledger.read()[0]['payload']['source_sha256'])

    def test_web_view_does_not_claim_live_betting(self):
        html = render(self.ledger.summary())
        self.assertIn('NO PROMOTION', html)
        self.assertIn('research', html.lower())
        self.assertNotIn('OPERATIONAL', html)

    def test_gates_are_separate(self):
        self.assertEqual(len(GATES), len(set(g[0] for g in GATES)))
        self.assertGreaterEqual(len(GATES), 8)

    def test_gates_not_modifiable_by_fake_event(self):
        with self.assertRaises(ValueError):
            self.ledger.append('GATE_APPROVED', {'signer': 'CLINT'})
        self.assertEqual(self.ledger.summary()['release'], 'HOLD')

    def test_failed_init_on_tampered_data(self):
        self.ledger.record_evidence('src', 'original')
        self.ledger.path.write_text('not json\n')
        with self.assertRaises(LedgerIntegrityError):
            self.ledger.init()


if __name__ == '__main__':
    unittest.main()
