import copy
import unittest
from college_history import build_features, normalize, number


def row(day=1, yards='10', category='rushing', game=None, team='t'):
    key = {'rushing': 'CAR', 'receiving': 'REC', 'passing': 'C/ATT'}[category]
    return dict(game_id=game or str(day), team_id=team, player_id='p', player='Fixture',
                category=category, game_date=f'2026-09-{day:02}T12:00:00Z',
                statistics={'YDS': yards, key: '20/30' if category == 'passing' else '2'})


class HistoryTests(unittest.TestCase):
    cutoff = '2026-10-01T00:00:00Z'

    def features(self, rows, cutoff=None):
        return build_features(rows, cutoff or self.cutoff)['features']

    def test_exact_duplicate_does_not_add_evidence(self):
        r = row()
        result = normalize([r, copy.deepcopy(r)], self.cutoff)
        self.assertEqual(result['exact_duplicates_ignored'], 1)
        self.assertEqual(result['observed_rows'], 1)

    def test_conflicting_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            normalize([row(yards='1'), row(yards='2')], self.cutoff)

    def test_shuffle_invariance(self):
        rows = [row(1, '10'), row(2, '20'), row(3, '30')]
        self.assertEqual(self.features(rows), self.features(rows[::-1]))
        self.assertEqual(self.features(rows)[0]['observed_count'], 3)

    def test_future_values_cannot_change_snapshot(self):
        base = [row(1), row(2)]
        future = row(5, 'not a number')
        self.assertEqual(self.features(base, '2026-09-03T12:00:00Z'),
                         self.features(base + [future], '2026-09-03T12:00:00Z'))

    def test_exact_cutoff_not_prior(self):
        self.assertEqual(self.features([row(1)], row(1)['game_date']), [])

    def test_naive_timestamps_rejected(self):
        with self.assertRaises(ValueError):
            self.features([row()], '2026-10-01T00:00:00')
        r = row(); r['game_date'] = '2026-09-01T12:00:00'
        with self.assertRaises(ValueError): self.features([r])

    def test_negative_yards_and_zero_retained(self):
        f = self.features([row(1, '-10'), row(2, '0'), row(3, '4')])[0]
        self.assertEqual(f['last3_mean_yards'], -2)
        self.assertEqual(f['last3_median_yards'], 0)

    def test_missing_yards_not_zero_or_skipped(self):
        f = self.features([row(1, '10'), row(2, None), row(3, '30')])[0]
        self.assertIsNone(f['last3_mean_yards'])
        self.assertEqual(f['missing']['last3_yards'], 1)
        self.assertEqual(f['history'][1]['values']['YDS'], None)

    def test_absent_games_not_invented(self):
        f = self.features([row(1), row(9)])[0]
        self.assertEqual(f['observed_count'], 2)
        self.assertTrue(f['missing']['history_shorter_than_three'])

    def test_passing_denominator_and_raw_strings(self):
        f = self.features([row(category='passing')])[0]
        self.assertEqual(f['last_opportunities'], 30)
        self.assertEqual(f['history'][0]['values']['C'], 20)
        self.assertEqual(f['history'][0]['raw_statistics']['C/ATT'], '20/30')

    def test_nonfinite_boolean_counts_rejected(self):
        for value in ('NaN', 'inf', '-inf', True):
            with self.subTest(value=value), self.assertRaises(ValueError): number(value)
        r = row(); r['statistics']['CAR'] = '1.5'
        with self.assertRaises(ValueError): self.features([r])

    def test_different_team_same_game_not_deduplicated(self):
        f = self.features([row(team='a'), row(team='b')])[0]
        self.assertEqual(f['observed_count'], 2)
        self.assertEqual(f['team_ids'], ['a', 'b'])

    def test_missing_opportunity_and_no_fake_target(self):
        r = row(category='receiving'); del r['statistics']['REC']
        f = self.features([r])[0]
        self.assertIsNone(f['last_opportunities'])
        self.assertNotIn('targets', f['history'][0]['values'])

    def test_input_not_mutated(self):
        rows = [row(category='passing')]; original = copy.deepcopy(rows)
        self.features(rows)
        self.assertEqual(rows, original)

    def test_equivalent_timezone_cutoff(self):
        self.assertEqual(self.features([row()], '2026-09-01T07:00:00-05:00'), [])


if __name__ == '__main__': unittest.main()
