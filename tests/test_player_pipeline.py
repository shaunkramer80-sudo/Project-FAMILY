import copy, datetime as dt, json, math, sqlite3, tempfile, unittest
from pathlib import Path
from family.player_pipeline import load_rows, make_features, metrics, split_dates

def fixture():
    return [dict(league='NBA',player_id='p',team='A',event_id=str(i),opponent='B',
                 date=(dt.date(2025,1,1)+dt.timedelta(days=i*2)).isoformat(),
                 stat=float(i%5+18),minutes=30.,threshold=20,source_capture='c'+str(i)) for i in range(30)]

class PlayerPipelineTests(unittest.TestCase):
    def test_target_outcome_and_minutes_do_not_enter_own_features(self):
        rows=fixture(); original=make_features(rows)[0]
        modified=copy.deepcopy(rows); modified[15]['stat']=999.;modified[15]['minutes']=1.
        changed=make_features(modified)[0]
        a=next(r for r in original if r['event_id']=='15'); b=next(r for r in changed if r['event_id']=='15')
        for key in ('features','frequency','opportunity_poisson','prior_refs'): self.assertEqual(a[key],b[key])
        self.assertEqual(a['outcome'],0)
        self.assertEqual(b['outcome'],1)

    def test_future_mutation_preserves_earlier_features(self):
        rows=fixture();a=make_features(rows)[0]
        rows[-1]['stat']=999;rows[-1]['minutes']=1
        b=make_features(rows)[0]
        self.assertEqual(a[:-1],b[:-1])

    def test_same_day_and_previous_day_are_not_used(self):
        rows=fixture(); target=copy.deepcopy(rows[-1]);target['event_id']='later'; target['date']=rows[-1]['date']
        near=copy.deepcopy(rows[-1]);near['event_id']='near';near['date']=(dt.date.fromisoformat(target['date'])-dt.timedelta(days=1)).isoformat()
        result=make_features(rows+[near,target])[0]
        case=next(r for r in result if r['event_id']=='later')
        self.assertTrue(all(dt.date.fromisoformat(p['date'])<=dt.date.fromisoformat(case['date'])-dt.timedelta(days=2) for p in case['prior_refs']))

    def test_team_change_resets_history(self):
        rows=fixture(); rows[-1]['team']='TRADE'
        modeled,rejected=make_features(rows)
        self.assertFalse(any(r['event_id']=='29' for r in modeled))
        self.assertEqual(next(r for r in rejected if r['event_id']=='29')['prior_n'],0)

    def test_split_never_splits_date_and_orders_partitions(self):
        split=split_dates(fixture())
        self.assertEqual(list(split.values()).count('train'),18)
        self.assertLess(max(d for d,s in split.items() if s=='train'),min(d for d,s in split.items() if s=='validation'))
        self.assertLess(max(d for d,s in split.items() if s=='validation'),min(d for d,s in split.items() if s=='test'))

    def test_frequency_and_poisson_known_numeric_case(self):
        rows=fixture()
        for r in rows:r['stat']=20.;r['minutes']=30.
        case=make_features(rows)[0][0]
        self.assertAlmostEqual(case['frequency'],11/12)
        self.assertAlmostEqual(case['opportunity_poisson'],1-sum(math.exp(-20)*20**i/math.factorial(i) for i in range(20)),places=12)

    def test_scores_and_confidence_selectivity(self):
        m=metrics([1,0],[.9,.2])
        self.assertAlmostEqual(m['brier'],.025)
        self.assertEqual(m['confidence90_n'],1);self.assertEqual(m['accuracy'],1.)

    def test_duplicate_observation_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'data.sqlite';c=sqlite3.connect(p)
            c.execute('CREATE TABLE boxscore_observations(event_id TEXT)');c.execute("INSERT INTO boxscore_observations VALUES ('e')")
            c.execute('CREATE TABLE game_observations(capture_key TEXT,league TEXT,player_id TEXT,event_id TEXT,event_date TEXT,season TEXT,season_type TEXT,historical_team TEXT,opponent TEXT,stats_json TEXT)')
            v=('c','NBA','p','e','2025-01-01','2025','REGULAR','A','B',json.dumps({'PTS':'20','MIN':'30'}))
            c.executemany('INSERT INTO game_observations VALUES (?,?,?,?,?,?,?,?,?,?)',[v,v]);c.commit();c.close()
            with self.assertRaisesRegex(ValueError,'Duplicate'):load_rows(p)

if __name__=='__main__':unittest.main()
