import unittest
from family.information_board import grade_market

class InformationSourceBoundaryTests(unittest.TestCase):
    def row(self):return {'family_probability':None,'family_edge':None,'favorite_moneyline':-500,
                         'market_no_vig_win_probability':.8,'external_espn_win_probability':.733}
    def test_favorite_can_be_red_despite_high_win_percentage(self):
        r=grade_market(self.row());self.assertEqual(r['color'],'RED');self.assertAlmostEqual(r['price_break_even'],5/6)
    def test_external_never_relabelled_family(self):
        row=self.row();row['family_probability']=.733
        with self.assertRaisesRegex(ValueError,'relabel'):grade_market(row)
    def test_missing_external_keeps_market_source_label(self):
        row=self.row();row['external_espn_win_probability']=None
        r=grade_market(row);self.assertEqual(r['percentage_source'],'MARKET_NO_VIG');self.assertIsNone(r['external_price_gap_pp'])
    def test_malformed_probability_not_silently_clipped(self):
        row=self.row();row['external_espn_win_probability']=98.7
        with self.assertRaisesRegex(ValueError,'Invalid external'):grade_market(row)
