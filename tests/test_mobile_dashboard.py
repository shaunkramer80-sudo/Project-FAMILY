"""Phase 1 mobile UI regression tests."""
import unittest
from family.webapp import render
from family.core import Ledger
from pathlib import Path
import tempfile

class MobileDashboardTests(unittest.TestCase):
    def test_mobile_sections_and_navigation(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = render(Ledger(Path(tmp)).summary())
        for expected in ('viewport-fit=cover', 'Command Center', 'YOUR NEXT STEP',
                         'FORTRESS', 'NO PROMOTION', 'Home</a>', 'Systems</a>',
                         'Checks</a>', 'Activity</a>', 'PROJECT DIAMOND'):
            self.assertIn(expected, html)
        self.assertIn('href="#gates"', html)
        self.assertNotIn('type="submit"', html)

    def test_render_escapes_untrusted_gate_values(self):
        state = {'integrity':'PASS_LOCAL_CHAIN_ONLY','release':'HOLD',
                 'vault':'NO_PROMOTION','events':0,
                 'gates':[{'name':'<script>alert(1)</script>',
                           'owner':'<img src=x>', 'state':'UNVERIFIED'}]}
        html = render(state)
        self.assertNotIn('<script>alert(1)</script>', html)
        self.assertNotIn('<img src=x>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_integrity_failure_is_prominent(self):
        state = {'integrity':'FAIL','release':'HOLD',
                 'vault':'NO_PROMOTION', 'events':None,'gates':[]}
        html = render(state)
        self.assertIn('PROBLEM — CHECK LEDGER', html)
        self.assertIn('UNKNOWN', html)
