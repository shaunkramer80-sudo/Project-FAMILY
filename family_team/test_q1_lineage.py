import copy
import unittest
from family_team.q1_lineage import build_features

class LineageTests(unittest.TestCase):
    def setUp(self):
        self.t={'game_id':'future','player_id':'p1','prediction_at':'2024-09-15T10:00:00Z','kickoff_at':'2024-09-15T17:00:00Z'}
        self.r={'source_game_id':'past','player_id':'p1','season':2024,'quarter':1,'protected':False,
                'game_completed_at':'2024-09-08T20:00:00Z','published_at':'2024-09-09T00:00:00Z',
                'captured_at':'2024-09-10T00:00:00Z','source_url':'https://example.org/fixture',
                'snaps':10,'routes':None,'targets':0}
    def result(self,row=None):return build_features(self.t,[self.r if row is None else row],1)
    def test_missing_routes_not_imputed_zero(self):
        f=self.result()['features']; self.assertIsNone(f['routes']['mean']);self.assertEqual(f['routes']['missing_games'],1)
        self.assertEqual(f['targets']['mean'],0)
    def test_reject_target_game_leakage(self):
        self.r['source_game_id']='future';self.assertEqual(self.result()['status'],'HOLD')
    def test_post_prediction_publication_rejected(self):
        self.r['published_at']='2024-09-16T00:00:00Z';self.assertEqual(self.result()['eligible_games'],0)
    def test_future_capture_rejected(self):
        self.r['captured_at']='2024-09-15T11:00:00Z';self.assertEqual(self.result()['status'],'HOLD')
    def test_naive_clock_rejected(self):
        self.r['captured_at']='2024-09-10T00:00:00';self.assertEqual(self.result()['status'],'HOLD')
    def test_protected_year_rejected(self):
        self.r['season']=2025;self.assertEqual(self.result()['eligible_games'],0)
    def test_explicit_protection_rejected(self):
        self.r['protected']=True;self.assertEqual(self.result()['eligible_games'],0)
    def test_player_join_checked(self):
        self.r['player_id']='another';self.assertEqual(self.result()['status'],'HOLD')
    def test_duplicate_games_do_not_inflate_sample(self):
        r=build_features(self.t,[self.r,self.r],1);self.assertEqual(r['eligible_games'],1);self.assertEqual(r['status'],'HOLD')
    def test_boolean_is_not_a_quarter(self):
        self.r['quarter']=True;self.assertEqual(self.result()['status'],'HOLD')
    def test_inconsistent_counts_held(self):
        self.r.update(routes=2,targets=3);self.assertEqual(self.result()['status'],'HOLD')
    def test_inputs_unchanged_and_no_prediction_claimed(self):
        before=copy.deepcopy(self.r);r=self.result();self.assertEqual(self.r,before)
        self.assertIsNone(r['forecast']);self.assertEqual(r['source_authenticity'],'NOT_VERIFIED')
    def test_too_short_history_held(self):
        self.assertEqual(build_features(self.t,[self.r])['status'],'HOLD')
    def test_missing_targets_cannot_create_a_baseline(self):
        self.r['targets']=None;self.assertEqual(self.result()['status'],'HOLD')

if __name__=='__main__':unittest.main()
