import unittest
from family.scouting import profile_ids, roster_index, named_player_ids, is_play_clip, select_coverage_clips, stat_issues


class ScoutingTests(unittest.TestCase):
    def test_dual_threat_quarterback_does_not_erase_running_back(self):
        roster = {str(i): {'position': {'abbreviation': p}} for i, p in [(1,'QB'),(2,'RB'),(3,'WR'),(4,'TE')]}
        def row(i, value): return {'athlete': {'id': str(i)}, 'stats': [value]}
        stats = [{'name':'passing','labels':['C/ATT'],'athletes':[row(1,'20/30')]},
                 {'name':'rushing','labels':['CAR'],'athletes':[row(1,'20'),row(2,'15')]},
                 {'name':'receiving','labels':['REC'],'athletes':[row(2,'8'),row(3,'7'),row(4,'3')]}]
        self.assertEqual(profile_ids(stats, roster), ['1','2','3','4'])

    def test_wrong_season_and_conflicting_identity_are_rejected(self):
        with self.assertRaises(ValueError): roster_index({'season':{'year':2024}},2026)
        with self.assertRaises(ValueError):
            roster_index({'season':{'year':2026},'athletes':[{'items':[{'id':'1','name':'A'},{'id':'1','name':'B'}]}]},2026)

    def test_full_name_match_does_not_accept_surname_or_prefix(self):
        roster={'1':{'displayName':'Marcel Reed'}}
        self.assertEqual(named_player_ids({'headline':'Reed throws'},roster), [])
        self.assertEqual(named_player_ids({'headline':'Marcel Reeds throws'},roster), [])
        self.assertEqual(named_player_ids({'headline':'Marcel Reed throws'},roster), ['1'])

    def test_interviews_and_invalid_durations_are_not_play_clips(self):
        self.assertFalse(is_play_clip({'headline':'QB praises touchdown execution','duration':30}))
        self.assertFalse(is_play_clip({'headline':'Player touchdown','duration':float('nan')}))
        self.assertTrue(is_play_clip({'headline':'Player makes touchdown catch','duration':15}))

    def test_failed_plays_without_success_words_remain_eligible(self):
        for title in ['Runner stopped short', 'Quarterback sacked again', 'Incomplete at the goal line']:
            self.assertTrue(is_play_clip({'headline': title, 'duration': 15}))

    def test_stat_conflicts_are_flagged_without_mutating_the_source(self):
        bad = {'REC': '1', 'YDS': '6', 'LONG': '4'}
        self.assertTrue(stat_issues('receiving', bad))
        self.assertEqual(bad, {'REC': '1', 'YDS': '6', 'LONG': '4'})
        self.assertFalse(stat_issues('rushing', {'CAR': '3', 'YDS': '12', 'LONG': '9'}))
        self.assertFalse(stat_issues('rushing', {'CAR': '3', 'YDS': '-4', 'LONG': '-1'}))
        self.assertFalse(stat_issues('receiving', {'REC': '2', 'YDS': '12'}))

    def test_coverage_keeps_distinct_players_and_negative_events(self):
        def clip(i,p,title):return {'id':i,'headline':title,'duration':15,'team_ids':['t'],'event_date':'2026-11-07',
                                   'named_players':[{'id':p,'team_id':'t','position':'QB'}]}
        candidates=[clip('3','a','Player A touchdown pass'),clip('2','a','Player A touchdown run'),
                    clip('1','b','Player B interception')]
        result=select_coverage_clips(candidates,'t')
        self.assertEqual([c['id'] for c in result],['1','3'])


if __name__ == '__main__': unittest.main()
