import unittest
from family_edge.bridge_joint import joint_review
class JointBridgeTests(unittest.TestCase):
 def data(self):
  return dict(legs=[dict(selection_id=x,event_id='shared' if x!='c' else 'other',sport='NBA',market='moneyline') for x in 'abc'],scenarios=[dict(settlements=['WIN']*3,information_at='2026-01-01T00:00:00Z',outcome_aware=False,injury_scenario='usual'),dict(settlements=['LOSS']*3,information_at='2026-01-01T00:00:00Z',outcome_aware=False,injury_scenario='starter_absent')],weights=[.6,.4],issued_at='2026-01-02T00:00:00Z',cluster_ids=['g1','g2'])
 def test_common_failure_kept(self):
  r=joint_review(**self.data());self.assertEqual(r['no_losing_leg_mass'],.6);self.assertEqual(r['event_dependencies']['shared'],['a','b']);self.assertIsNone(r['settlement_adjusted_ev'])
 def test_unknown_is_not_win(self):
  d=self.data();d['scenarios'][0]['settlements'][0]='UNKNOWN';r=joint_review(**d);self.assertEqual(r['no_losing_leg_mass'],0)
 def test_future_rejected(self):
  d=self.data();d['scenarios'][0]['information_at']='2027-01-01T00:00:00Z'
  with self.assertRaises(ValueError):joint_review(**d)
 def test_outcome_aware_rejected(self):
  d=self.data();d['scenarios'][0]['outcome_aware']=True
  with self.assertRaises(ValueError):joint_review(**d)
 def test_duplicate_rejected(self):
  d=self.data();d['legs'][1]['selection_id']='a'
  with self.assertRaises(ValueError):joint_review(**d)
