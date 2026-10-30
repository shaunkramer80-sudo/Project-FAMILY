from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import math
import unittest
from opportunity_projection import project_receiving, poisson_at_least_one, market_ev

class IndependentOpportunityAcceptance(unittest.TestCase):
    def test_accounting_product_is_only_an_expectation(self):
        self.assertAlmostEqual(60., project_receiving(25., .3, .8, 10.))
    def test_missing_is_not_zero(self):
        for values in ((None,.3,.8,10),(25,None,.8,10),(25,.3,None,10),(25,.3,.8,None)):
            self.assertIsNone(project_receiving(*values))
        self.assertIsNone(poisson_at_least_one(None))
        self.assertIsNone(market_ev(None,2.))
    def test_invalid_and_nonfinite_inputs(self):
        for values in ((-1,.3,.8,10),(25,1.1,.8,10),(25,.3,-.1,10),(25,.3,.8,float('nan')),(True,.3,.8,10)):
            with self.assertRaises(ValueError):project_receiving(*values)
    def test_poisson_is_a_declared_benchmark(self):
        self.assertEqual(0.,poisson_at_least_one(0.))
        self.assertAlmostEqual(-math.expm1(-.2),poisson_at_least_one(.2))
        for value in (-1,float('nan'),True):
            with self.assertRaises(ValueError):poisson_at_least_one(value)
    def test_push_probability_arithmetic(self):
        value=market_ev(.5,2.,.1)
        self.assertAlmostEqual(.1,value['expected_profit_per_unit'])
        self.assertAlmostEqual(.45,value['break_even_win_probability'])
        for values in ((.9,2.,.2),(.5,1.,0.),(float('nan'),2.,0.),(True,2.,0.)):
            with self.assertRaises(ValueError):market_ev(*values)

if __name__=='__main__':unittest.main()
