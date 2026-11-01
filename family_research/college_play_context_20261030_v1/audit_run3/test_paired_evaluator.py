import unittest
from paired_evaluator import score, chronological_split, probability_metrics


def row(i='a',**kw):
    return dict(dict(case_id=i,event_start='2026-10-02T12:00:00Z',
      forecast_created_at='2026-10-01T12:00:00Z',actual_known_at='2026-10-02T15:00:00Z',
      predicted_yards=8,baseline_yards=3,actual_yards=10),**kw)


class EvaluatorTests(unittest.TestCase):
    def test_exact_arithmetic_and_losses(self):
        r=score([row(),row('b',predicted_yards=0,baseline_yards=9)])
        self.assertEqual(r['summary'],dict(count=2,model_mae=6,baseline_mae=4,wins=1,ties=0,losses=1))
        self.assertEqual([c['difference'] for c in r['cases']],[-5,9])
    def test_duplicate(self):
        with self.assertRaises(ValueError):score([row(),row()])
    def test_missing_masks_both(self):
        for key in ['predicted_yards','baseline_yards','actual_yards']:
            r=score([row(**{key:None})]);self.assertEqual(r['summary']['count'],0)
            self.assertEqual(r['excluded'][0]['reason'],'missing_paired_value')
    def test_late_including_equal(self):
        self.assertEqual(score([row(forecast_created_at=row()['event_start'])])['excluded'][0]['reason'],'late_forecast')
    def test_premature_outcome(self):
        self.assertEqual(score([row(actual_known_at='2026-10-01T00:00:00Z')])['excluded'][0]['reason'],'premature_outcome')
    def test_naive(self):
        with self.assertRaises(ValueError):score([row(event_start='2026-10-02T12:00:00')])
    def test_invalid_numbers(self):
        for x in [True,float('nan'),float('inf'),'8']:
            with self.subTest(x=x),self.assertRaises(ValueError):score([row(predicted_yards=x)])
    def test_empty(self):self.assertIsNone(score([])['summary']['model_mae'])
    def test_ties_negative_outcome(self):
        self.assertEqual(score([row(predicted_yards=-2,baseline_yards=-2,actual_yards=-5)])['summary']['ties'],1)
    def test_utc_same_day(self):
        a,b=chronological_split([row('a',event_start='2026-10-01T23:00:00-02:00'),row('b',event_start='2026-10-02T22:00:00Z')],'2026-10-02')
        self.assertEqual(a,[]);self.assertEqual(len(b),2)
    def test_retrospective_requires_strict_history(self):
        r=row(history_latest_event=row()['event_start'])
        self.assertEqual(score([r],'retrospective')['summary']['count'],0)
    def test_probability_edges(self):
        r=probability_metrics([dict(probability=0,binary_actual=1),dict(probability=1,binary_actual=1)])
        self.assertEqual(r['brier'],.5);self.assertEqual(r['bins'][0]['n'],1);self.assertEqual(r['bins'][9]['n'],1)
    def test_probability_invalid(self):
        for p,y in [(1.1,1),(-.1,0),(.5,True),(.5,2)]:
            with self.subTest(p=p,y=y),self.assertRaises(ValueError):probability_metrics([dict(probability=p,binary_actual=y)])
    def test_shuffle(self):self.assertEqual(score([row('b'),row('a')]),score([row('a'),row('b')]))


if __name__=='__main__':unittest.main()
