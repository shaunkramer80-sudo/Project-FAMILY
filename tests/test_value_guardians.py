import copy
import math
import unittest

from family.value_guardians import guardian_report


class ValueGuardianTests(unittest.TestCase):
    def test_all_eight_and_protected_reporting(self):
        result = guardian_report()
        self.assertEqual([x['name'] for x in result['roster']],
                         ['ROCKY', 'STAN', 'LULU', 'RUBY', 'CHILI', 'PONYO', 'GOYA', 'HOP'])
        self.assertTrue(all(x['direct_reporting'] == ['SHAUN', 'CLINT'] for x in result['roster']))
        self.assertEqual(result['gap_counts']['NO_VALUE_REPORTS'], 1)
        self.assertEqual(result['release'], 'HOLD')

    def test_missing_price_and_false_clearance_are_visible(self):
        value = {'release': 'CLEAR', 'automatic_clearance': True, 'outcome_scope': 'ROLE',
                 'gaps': ['MISSING_PROBABILITY']}
        before = copy.deepcopy(value)
        out = guardian_report(parlay_reports=[value])
        for key in ['QUOTED_ODDS_UNKNOWN', 'STAKE_UNKNOWN', 'UNEXPECTED_RELEASE_DECLARATION',
                    'OUTCOME_SCOPE_NOT_ACCEPTED_TICKET_LEG', 'JOINT_PROBABILITY_NOT_VALIDATED']:
            self.assertIn(key, out['gap_counts'])
        self.assertEqual(value, before)

    def test_declared_complete_does_not_create_approval(self):
        result = guardian_report(parlay_reports=[{'release':'HOLD','automatic_clearance':False,
             'outcome_scope':'EXACT_TICKET_LEG_OUTCOME','decimal_odds':2.0,'stake':10.0,'gaps':[]}])
        self.assertEqual(result['independent_signoff'], 'NOT_ESTABLISHED')
        self.assertIn('JOINT_PROBABILITY_NOT_VALIDATED', result['gap_counts'])

    def test_unscored_rows_remain_gaps(self):
        result = guardian_report(signal_report={'release':'HOLD','automatic_clearance':False,
            'rows':[{'status':'SCORED'},{'status':'UNKNOWN_OUTCOME'},{'status':'REJECTED'}]})
        self.assertEqual(result['gap_counts']['UNSCORED_OR_REJECTED_ROW'], 2)

    def test_invalid_or_nonfinite_reports_rejected(self):
        for value in [False, [], 'text']:
            with self.assertRaises(ValueError): guardian_report(signal_report=value)
        with self.assertRaises(ValueError): guardian_report(parlay_reports={'one':1})
        with self.assertRaises(ValueError): guardian_report(signal_report={'x':math.inf})
        for gaps in [None, 3, 'unknown']:
            with self.assertRaises(ValueError): guardian_report(parlay_reports=[{'gaps':gaps}])
