"""Synthetic scenario arithmetic; a passing test is not validated betting value."""
from copy import deepcopy
import unittest

from family.parlay_value import evaluate_parlay


def scenario(mode='INDEPENDENCE_SCENARIO'):
    return {'scenario_id':'synthetic-only','outcome_scope':'UNBOUND_BINARY_OUTCOME',
            'dependence':mode,'stake':100.0,'decimal_odds':2.0,
            'legs':[{'leg_id':'A','baseline_probability':.70,'candidate_probability':.73},
                    {'leg_id':'B','baseline_probability':.70,'candidate_probability':.73}]}


class ParlayValueRedTeamTests(unittest.TestCase):
    def test_three_point_per_leg_uplift_compounds_and_ev_is_exact_scenario_math(self):
        result=evaluate_parlay(scenario())
        self.assertAlmostEqual(result['baseline']['joint_probability'],.49)
        self.assertAlmostEqual(result['candidate']['joint_probability'],.5329)
        self.assertAlmostEqual(result['comparison']['probability_lift_percentage_points'],4.29)
        self.assertAlmostEqual(result['baseline']['ev_per_unit_stake'],-.02)
        self.assertAlmostEqual(result['candidate']['ev_per_unit_stake'],.0658)
        self.assertAlmostEqual(result['baseline']['expected_profit'],-2)
        self.assertAlmostEqual(result['candidate']['expected_profit'],6.58)

    def test_unknown_dependence_never_silently_multiplies(self):
        data=scenario();del data['dependence']
        result=evaluate_parlay(data)
        self.assertIsNone(result['baseline']['joint_probability'])
        self.assertIsNone(result['candidate']['joint_probability'])
        self.assertAlmostEqual(result['baseline']['joint_probability_bounds']['lower'],.4)
        self.assertAlmostEqual(result['baseline']['joint_probability_bounds']['upper'],.7)
        self.assertAlmostEqual(result['candidate']['joint_probability_bounds']['lower'],.46)
        self.assertAlmostEqual(result['candidate']['joint_probability_bounds']['upper'],.73)
        self.assertIsNone(result['candidate']['ev_per_unit_stake'])

    def test_three_leg_probability_is_product_not_sum_of_uplifts(self):
        data=scenario();data['legs'].append({'leg_id':'C','baseline_probability':.70,'candidate_probability':.73})
        result=evaluate_parlay(data)
        self.assertAlmostEqual(result['baseline']['joint_probability'],.343)
        self.assertAlmostEqual(result['candidate']['joint_probability'],.389017)
        self.assertAlmostEqual(result['comparison']['probability_lift_percentage_points'],4.6017)

    def test_external_joint_must_satisfy_each_marginal_frechet_interval(self):
        data=scenario('JOINT_SCENARIO');data['joint_probability']={'baseline':.5,'candidate':.6}
        self.assertAlmostEqual(evaluate_parlay(data)['candidate']['joint_probability'],.6)
        for key,value in [('baseline',.39),('baseline',.71),('candidate',.45),('candidate',.74)]:
            with self.subTest(key=key,value=value):
                bad=deepcopy(data);bad['joint_probability'][key]=value
                with self.assertRaises(ValueError):evaluate_parlay(bad)

    def test_missing_probability_price_or_stake_remains_unknown_not_zero(self):
        data=scenario();data['legs'][1]['baseline_probability']=None
        result=evaluate_parlay(data)
        self.assertIsNone(result['baseline']['joint_probability'])
        self.assertIsNone(result['baseline']['expected_profit'])
        self.assertAlmostEqual(result['baseline']['joint_probability_bounds']['lower'],0)
        self.assertAlmostEqual(result['baseline']['joint_probability_bounds']['upper'],.7)
        data=scenario();data['decimal_odds']=None
        result=evaluate_parlay(data)
        self.assertIsNone(result['candidate']['ev_per_unit_stake'])
        self.assertIsNone(result['candidate']['expected_profit'])
        data=scenario();data['stake']=None
        result=evaluate_parlay(data)
        self.assertAlmostEqual(result['candidate']['ev_per_unit_stake'],.0658)
        self.assertIsNone(result['candidate']['expected_profit'])

    def test_duplicate_leg_or_contract_ids_are_rejected(self):
        for mode in ['leg','contract']:
            with self.subTest(mode=mode):
                data=scenario()
                if mode=='leg':data['legs'][1]['leg_id']='A'
                else:
                    for leg in data['legs']:leg['contract_sha256']='a'*64
                with self.assertRaises(ValueError):evaluate_parlay(data)

    def test_boolean_nonfinite_strings_and_out_of_range_values_reject(self):
        for value in [True,False,float('nan'),float('inf'),-.01,1.01,'0.7']:
            with self.subTest(value=value):
                data=scenario();data['legs'][0]['candidate_probability']=value
                with self.assertRaises(ValueError):evaluate_parlay(data)
        for key,value in [('stake',True),('stake',-1),('stake','100'),('decimal_odds',True),
                          ('decimal_odds',1),('decimal_odds',float('inf')),('decimal_odds','2')]:
            with self.subTest(key=key,value=value):
                data=scenario();data[key]=value
                with self.assertRaises(ValueError):evaluate_parlay(data)

    def test_unsupported_dependence_and_unrequested_joint_override_reject(self):
        data=scenario('ASSUME_INDEPENDENT')
        with self.assertRaises(ValueError):evaluate_parlay(data)
        for mode in ['UNKNOWN','INDEPENDENCE_SCENARIO']:
            with self.subTest(mode=mode):
                data=scenario(mode);data['joint_probability']={'baseline':.5,'candidate':.6}
                with self.assertRaises(ValueError):evaluate_parlay(data)

    def test_profit_overflow_is_a_controlled_error(self):
        data=scenario();data['stake']=1e308;data['decimal_odds']=1e308
        with self.assertRaises(ValueError):evaluate_parlay(data)

    def test_no_mutation_zero_stake_is_known_and_release_is_held(self):
        data=scenario();data['stake']=0;before=deepcopy(data)
        result=evaluate_parlay(data)
        self.assertEqual(data,before)
        self.assertEqual(result['candidate']['expected_profit'],0)
        self.assertEqual(result['release'],'HOLD')
        self.assertTrue(result['scenario_only'])


if __name__=='__main__':unittest.main()
