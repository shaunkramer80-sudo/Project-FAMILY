import unittest
from hypotheses import evaluate,forecasts

def row(i,day,value=10,opp=2,long=10):
    return dict(game_id=str(i),game_date=day,team_id='t',player_id='p',player='Fixture',
       category='rushing',statistics={'YDS':str(value),'CAR':str(opp),'LONG':str(long)})
def hist():return [row(i,f'2026-10-{i:02d}T12:00:00Z') for i in range(1,6)]

class HypothesisTests(unittest.TestCase):
    def test_cutoff_gate(self):
        r=evaluate(hist(),[row(9,'2026-10-31T20:20:36.305627Z')])
        self.assertEqual(r['graded'],[]);self.assertEqual(len(r['rejected']),1)
    def test_old_game_gate(self):
        r=evaluate(hist(),[row(1,'2026-11-01T12:00:00Z')])
        self.assertEqual(r['rejected'][0]['reason'],'already_in_training')
    def test_missing_not_zero(self):
        r=evaluate(hist(),[]);self.assertEqual(r['summary']['H3']['n'],0)
        self.assertEqual(len(r['ungraded']),1)
    def test_short_history(self):self.assertEqual(forecasts(hist()[:4]),[])
    def test_formula(self):
        f=forecasts(hist())[0]['hypotheses'];self.assertEqual(f['H3']['prediction'],10)
        self.assertEqual(f['H2']['prediction'],1);self.assertFalse(f['H1']['signal'])
    def test_signal_volume(self):
        h=hist();h[-1]['statistics']['CAR']='4';h[-2]['statistics']['CAR']='4'
        f=forecasts(h)[0]['hypotheses']['H1'];self.assertTrue(f['signal']);self.assertEqual(f['prediction'],4)
    def test_first_observed_only(self):
        a=row(8,'2026-11-01T12:00:00Z',value=100);b=row(9,'2026-11-02T12:00:00Z',value=2)
        r=evaluate(hist(),[b,a]);self.assertEqual({x['game_id'] for x in r['graded']},{'8'})
        self.assertEqual(next(x for x in r['graded'] if x['hypothesis']=='H3')['error'],90)
    def test_shuffle(self):self.assertEqual(forecasts(hist()),forecasts(hist()[::-1]))

if __name__=='__main__':unittest.main()
