import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from features import build_examples, fit, predict, american_decimal, market_value


def fixture():
    rows=[]
    for season in (2023,2024):
        for week in range(1,9):
            for team,opponent,pid in [('A','B','id-A'),('B','A','id-B')]:
                rows.append({'season':str(season),'week':str(week),'recent_team':team,
                             'opponent_team':opponent,'player_id':pid,
                             'player_display_name':'Same Name','position':'WR','season_type':'REG',
                             'targets':'5','receiving_yards':'50','receiving_air_yards':'60',
                             'carries':'0','rushing_yards':'0','passing_yards':'0','attempts':'0'})
    return rows


class FeatureTests(unittest.TestCase):
    def test_only_earlier_games(self):
        cases,_=build_examples(fixture())
        for case in cases:
            self.assertEqual(6,len(case['prior_weeks']))
            self.assertLess(max(case['prior_weeks']),case['week'])
            self.assertLess(max(case['opponent_prior_weeks']),case['week'])
    def test_current_and_future_outcomes_do_not_change_earlier_features(self):
        a=fixture();b=copy.deepcopy(a)
        for r in b:
            if int(r['week'])>=7:r['receiving_yards']='9999'
        x,_=build_examples(a);y,_=build_examples(b)
        self.assertEqual([e['x'] for e in x if e['week']==7],[e['x'] for e in y if e['week']==7])
    def test_missing_appearance_does_not_become_zero(self):
        rows=[r for r in fixture() if not (r['season']=='2024' and r['week']=='3' and r['player_id']=='id-A')]
        cases,rejected=build_examples(rows)
        self.assertNotIn('2024:7:A:id-A',[r['id'] for r in cases])
        self.assertIn({'id':'2024:7:A:id-A','reason':'MISSING_PLAYER_ROW_IN_PRIOR_TEAM_GAME'},rejected)
    def test_observed_zero_is_retained(self):
        rows=fixture()
        for r in rows:
            if r['week']=='3':r['receiving_yards']='0'
        cases,_=build_examples(rows)
        self.assertAlmostEqual(250/6,next(r for r in cases if r['id']=='2024:7:A:id-A')['x'][0])
    def test_no_name_join(self):
        cases,_=build_examples(fixture())
        self.assertEqual({'id-A','id-B'},{r['player_id'] for r in cases})
    def test_no_cross_team_history(self):
        rows=fixture()
        for r in rows:
            if r['player_id']=='id-A' and int(r['week'])<=3:r['recent_team']='OLD'
        cases,_=build_examples(rows)
        self.assertFalse(any(r['player_id']=='id-A' for r in cases))
    def test_holdout_rejected(self):
        for season in (2020,2025,2026):
            rows=fixture();rows[0]['season']=str(season)
            with self.assertRaises(ValueError):build_examples(rows)
    def test_duplicate_identity_fails(self):
        rows=fixture();rows.append(copy.deepcopy(rows[0]))
        with self.assertRaises(ValueError):build_examples(rows)
    def test_missing_feature_fails_case(self):
        rows=fixture()
        for r in rows:
            if r['week']=='3':r['receiving_air_yards']=''
        cases,rejected=build_examples(rows)
        self.assertFalse(cases)
        self.assertIn('MISSING_PRIOR_STAT',{r['reason'] for r in rejected})
    def test_fit_rejects_test_outcomes(self):
        cases,_=build_examples(fixture())
        with self.assertRaises(ValueError):fit(cases)
    def test_constant_fit_is_finite(self):
        cases,_=build_examples(fixture());train=[r for r in cases if r['season']==2023]
        model=fit(train)
        self.assertAlmostEqual(50,predict(model,train[0]['x']))
        self.assertTrue(all(math.isfinite(x) for x in model['coefficients']))
    def test_input_is_not_mutated(self):
        rows=fixture();saved=copy.deepcopy(rows);build_examples(rows);self.assertEqual(saved,rows)
    def test_price_math(self):
        self.assertEqual(2,american_decimal(100));self.assertAlmostEqual(1.5,american_decimal(-200))
        self.assertAlmostEqual(-.1,market_value(.6,-200)['expected_profit_per_unit_if_probability_correct'])
    def test_invalid_prices_and_probabilities(self):
        for value in (0,99,float('nan'),True):
            with self.assertRaises(ValueError):american_decimal(value)
        for value in (-.1,1.1,float('nan'),True):
            with self.assertRaises(ValueError):market_value(value,100)


if __name__=='__main__':unittest.main()
