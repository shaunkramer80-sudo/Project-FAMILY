import copy,json,tempfile,unittest
from pathlib import Path
from family.prospective_player import probability

class ProspectiveBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.model=Path(__file__).resolve().parents[1]/'reports/NBA_MODEL_FREEZE.json'
        self.rows=[{'event_id':str(i),'date':'2026-10-20','stat':float(i),'minutes':20.} for i in range(10)]
    def test_future_history_rejected(self):
        self.rows[-1]['date']='2026-10-27'
        with self.assertRaisesRegex(ValueError,'completion buffer'):probability(self.rows,'2026-10-28',self.model,'NBA')
    def test_duplicate_prior_rejected(self):
        self.rows[-1]['event_id']='0'
        with self.assertRaisesRegex(ValueError,'Duplicate'):probability(self.rows,'2026-10-28',self.model,'NBA')
    def test_short_history_abstains(self):
        with self.assertRaisesRegex(ValueError,'10 to 20'):probability(self.rows[:3],'2026-10-28',self.model,'NBA')
    def test_frozen_bytes_guard(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'changed.json';p.write_bytes(self.model.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError,'model bytes differ'):probability(self.rows,'2026-10-28',p,'NBA')
