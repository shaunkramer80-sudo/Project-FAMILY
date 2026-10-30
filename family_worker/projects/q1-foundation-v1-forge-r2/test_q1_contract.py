import unittest
from q1_contract import validate

class TestQ1Contract(unittest.TestCase):
    def test_valid_record(self):
        record={
            'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00+00:00',
            'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':10,'routes':5,'targets':3,'active_status':'active'
        }
        res=validate(record)
        self.assertTrue(res['eligible'])
        self.assertEqual(res['missing'],[])
        self.assertEqual(res['errors'],[])

    def test_missing_fields(self):
        record={'player_id':'p1'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('game_id',res['missing'])
        self.assertIn('source_url',res['missing'])
        # missing fields should not appear in errors
        self.assertNotIn('game_id',res['errors'])

    def test_non_dict_input(self):
        res=validate(None)
        self.assertFalse(res['eligible'])
        self.assertIn('Record must be a dictionary',res['errors'])

    def test_invalid_quarter(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':2,'snaps':10,'routes':5,'targets':3,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('quarter must be integer 1',res['errors'])

    def test_invalid_source_url(self):
        record={'player_id':'p1','game_id':'g1','source_url':'http://bad.com','captured_at':'2024-01-01T10:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':10,'routes':5,'targets':3,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('source_url must be an HTTPS URL with a host and no credentials',res['errors'])

    def test_negative_counts(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':-1,'routes':5,'targets':3,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('snaps must be a nonnegative integer',res['errors'])

    def test_targets_exceed_routes(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':10,'routes':2,'targets':5,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('targets cannot exceed routes',res['errors'])

    def test_routes_exceed_snaps(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':5,'routes':10,'targets':3,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('routes cannot exceed snaps',res['errors'])

    def test_active_status_unknown(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':10,'routes':5,'targets':3,'active_status':'unknown'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('active_status',res['missing'])

    def test_captured_after_kickoff(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T12:00:00+00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':10,'routes':5,'targets':3,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('captured_at cannot be after kickoff_at',res['errors'])

    def test_incomplete_timestamp(self):
        record={'player_id':'p1','game_id':'g1','source_url':'https://example.com','captured_at':'2024-01-01T10:00:00',
                'kickoff_at':'2024-01-01T11:00:00+00:00','quarter':1,'snaps':10,'routes':5,'targets':3,'active_status':'active'}
        res=validate(record)
        self.assertFalse(res['eligible'])
        self.assertIn('captured_at must be a timezone-aware ISO8601 timestamp',res['errors'])

if __name__=='__main__':
    unittest.main()
