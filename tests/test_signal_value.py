"""Synthetic RED TEAM checks for train-only probability scoring, not forecasts."""
from copy import deepcopy
import json
import math
import unittest

from family.signal_value import evaluate_signal


def population():
    rows=[]
    for group, positives in [('A',73),('B',67)]:
        for index in range(100):
            rows.append({'record_id':f'train-{group}-{index}','season':2023,
                         'cluster_id':f'train-team-{index//10}','group':group,
                         'outcome':int(index<positives)})
    for index in range(100):
        rows.append({'record_id':f'test-A-{index}','season':2024,
                     'cluster_id':f'test-team-{index//10}','group':'A',
                     'outcome':int(index<73)})
    return rows


def evaluate(rows, **kwargs):
    parameters={'train_season':2023,'test_season':2024,'bootstrap_samples':80,'seed':17}
    parameters.update(kwargs)
    return evaluate_signal(rows,**parameters)


class SignalValueRedTeamTests(unittest.TestCase):
    def test_three_point_probability_gain_scores_better_with_same_accuracy(self):
        result=evaluate(population())
        self.assertAlmostEqual(result['fit']['baseline_probability'],.70)
        self.assertAlmostEqual(result['fit']['group_probabilities']['A'],.73)
        scores=result['evaluation']
        self.assertEqual(scores['scored_count'],100)
        self.assertAlmostEqual(scores['baseline']['accuracy'],.73)
        self.assertAlmostEqual(scores['candidate']['accuracy'],.73)
        self.assertAlmostEqual(scores['improvement']['accuracy'],0)
        self.assertAlmostEqual(scores['baseline']['brier'],.198)
        self.assertAlmostEqual(scores['candidate']['brier'],.1971)
        self.assertAlmostEqual(scores['improvement']['brier'],.0009)
        expected_baseline=-.73*math.log(.70)-.27*math.log(.30)
        expected_candidate=-.73*math.log(.73)-.27*math.log(.27)
        self.assertAlmostEqual(scores['baseline']['log_loss'],expected_baseline)
        self.assertAlmostEqual(scores['candidate']['log_loss'],expected_candidate)
        self.assertGreater(scores['improvement']['log_loss'],0)

    def test_test_outcomes_never_refit_training_probabilities(self):
        original=population()
        changed=deepcopy(original)
        for row in changed:
            if row['season']==2024:row['outcome']=1-row['outcome']
        first,second=evaluate(original),evaluate(changed)
        self.assertEqual(first['fit'],second['fit'])
        self.assertNotEqual(first['evaluation']['baseline']['brier'],second['evaluation']['baseline']['brier'])

    def test_unknown_outcome_and_unseen_group_remain_unscored_on_both_sides(self):
        data=population()+[
            {'record_id':'unknown-test','season':2024,'cluster_id':'u1','group':'A','outcome':None},
            {'record_id':'unseen-test','season':2024,'cluster_id':'u2','group':'C','outcome':1}]
        result=evaluate(data)
        by_id={r['record_id']:r for r in result['rows']}
        self.assertEqual(by_id['unknown-test']['status'],'UNKNOWN_OUTCOME')
        self.assertEqual(by_id['unseen-test']['status'],'UNSCORED_UNKNOWN_GROUP')
        self.assertEqual(result['evaluation']['scored_count'],100)
        self.assertNotIn('unseen-test',result['evaluation']['scored_record_ids'])
        self.assertEqual(len(result['rows']),len(data))

    def test_duplicate_ids_reject_every_copy_even_across_train_and_test(self):
        data=population()
        copied=deepcopy(data[0]);copied['season']=2024;copied['outcome']=1
        data.append(copied)
        result=evaluate(data)
        duplicates=[r for r in result['rows'] if r.get('record_id')==data[0]['record_id']]
        self.assertEqual(len(duplicates),2)
        self.assertTrue(all(r['status']=='REJECTED' for r in duplicates))
        self.assertNotIn(data[0]['record_id'],result['fit']['record_ids'])
        self.assertNotIn(data[0]['record_id'],result['evaluation']['scored_record_ids'])

    def test_other_seasons_are_retained_but_never_fit_or_score(self):
        data=population()+[{'record_id':'future','season':2025,'cluster_id':'team','group':'A','outcome':0}]
        result=evaluate(data)
        self.assertEqual(next(r for r in result['rows'] if r.get('record_id')=='future')['status'],'OTHER_SEASON')
        self.assertEqual(result['fit']['train_count'],200)
        self.assertEqual(result['evaluation']['scored_count'],100)

    def test_invalid_rows_are_retained_as_rejected_and_json_safe(self):
        bad=[None,[],{'record_id':['bad'],'season':2023,'cluster_id':'x','group':'A','outcome':1}]
        for index,value in enumerate([True,False,float('nan'),float('inf'),-1,2,'1',10**5000]):
            bad.append({'record_id':f'invalid-{index}','season':2024,'cluster_id':'x','group':'A','outcome':value})
        result=evaluate(population()+bad)
        self.assertEqual(len(result['rows']),300+len(bad))
        self.assertTrue(all(r['status']=='REJECTED' for r in result['rows'][-len(bad):]))
        json.dumps(result,allow_nan=False)

    def test_missing_training_data_does_not_generate_fallback_probabilities(self):
        rows=[r for r in population() if r['season']==2024]
        result=evaluate(rows)
        self.assertIsNone(result['fit']['baseline_probability'])
        self.assertEqual(result['evaluation']['scored_count'],0)
        self.assertIsNone(result['evaluation']['candidate']['brier'])
        self.assertTrue(all(r['status']=='UNSCORED_NO_TRAINING_DATA' for r in result['rows']))

    def test_bootstrap_is_deterministic_fixed_fit_and_team_clustered(self):
        data=population();first=evaluate(data);second=evaluate(deepcopy(data))
        self.assertEqual(first['bootstrap'],second['bootstrap'])
        self.assertTrue(first['bootstrap']['fixed_fit'])
        self.assertFalse(first['bootstrap']['refit_train'])
        self.assertEqual(first['bootstrap']['cluster_count'],10)
        self.assertEqual(first['bootstrap']['resamples'],80)

    def test_invalid_year_order_bootstrap_and_seed_are_explicit_errors(self):
        for kwargs in [{'train_season':2024,'test_season':2023},{'train_season':2023,'test_season':2023},
                       {'train_season':True},{'test_season':2024.0},{'bootstrap_samples':True},
                       {'bootstrap_samples':0},{'bootstrap_samples':10001},{'seed':True},{'seed':-1}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                evaluate(population(),**kwargs)

    def test_inputs_unchanged_extreme_log_losses_finite_and_release_held(self):
        data=[{'record_id':'train','season':2023,'cluster_id':'t','group':'A','outcome':1},
              {'record_id':'test','season':2024,'cluster_id':'u','group':'A','outcome':0}]
        before=deepcopy(data);result=evaluate(data)
        self.assertEqual(data,before)
        self.assertTrue(math.isfinite(result['evaluation']['candidate']['log_loss']))
        self.assertAlmostEqual(result['evaluation']['candidate']['brier'],1)
        self.assertEqual(result['bootstrap']['status'],'INSUFFICIENT_CLUSTERS')
        self.assertEqual(result['bootstrap']['resamples'],0)
        for interval in result['bootstrap']['improvement_intervals'].values():
            self.assertIsNone(interval['lower'])
            self.assertIsNone(interval['upper'])
        self.assertEqual(result['release'],'HOLD')


if __name__=='__main__':unittest.main()
