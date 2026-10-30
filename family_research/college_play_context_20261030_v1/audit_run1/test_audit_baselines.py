import copy
import unittest
from audit_baselines import evaluate, normalize


def row(day,value=10,game=None):
    return dict(game_id=game or str(day),team_id='t',player_id='p',category='rushing',
        player='Example',game_date=f'2026-09-{day:02d}T12:00:00Z',statistics={'YDS':str(value)})


class AuditTests(unittest.TestCase):
    def test_future_does_not_change_earlier_case(self):
        a=[row(1,3),row(2,6),row(3,9),row(4,12)]
        b=evaluate(a+[row(5,999)])
        self.assertEqual(evaluate(a)['cases'][0],b['cases'][0])
        self.assertEqual(b['cases'][0]['estimates']['last3_mean'],6)

    def test_conflicting_duplicate_fails(self):
        with self.assertRaises(ValueError):normalize([row(1,3),row(1,4)])

    def test_exact_duplicate_not_new_case(self):
        a=row(1)
        self.assertEqual(normalize([a,copy.deepcopy(a)])[2],1)

    def test_same_time_not_used_as_history(self):
        a=[row(1),row(2),row(3),row(3,100,game='same-time')]
        self.assertEqual(evaluate(a)['cases'],[])

    def test_negative_yards_retained_and_missing_not_zero(self):
        a=[row(1,-10),row(3,0),row(5,10),row(8,20)]
        c=evaluate(a)['cases'][0]
        self.assertEqual(c['estimates']['last3_mean'],0)
        self.assertEqual(c['prior_game_ids'],['1','3','5'])

    def test_nonfinite_and_naive_date_excluded(self):
        a=row(2);a['game_date']='2026-09-02T12:00:00'
        result=evaluate([row(1,'NaN'),a])
        self.assertEqual(result['excluded']['invalid_date_or_yards'],2)

    def test_input_order_does_not_change_results(self):
        a=[row(i,i*5) for i in range(1,7)]
        self.assertEqual(evaluate(a),evaluate(list(reversed(a))))


if __name__=='__main__':unittest.main()
