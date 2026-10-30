import copy
import json
import sys
import types
import unittest
from pathlib import Path
sys.modules['family_worker.runner']=types.SimpleNamespace(GitHub=object,MAX_DAILY_JOBS=8,http=None,APP='https://example.invalid')
from dispatcher import next_stage,mission_state,make_job,validate_mission


class DispatcherTests(unittest.TestCase):
    def setUp(self):self.m=json.loads((Path(__file__).parent/'missions'/'q1-foundation-v1.json').read_text())
    def test_first_only(self):self.assertEqual(next_stage(self.m,{})['id'],'01-data-contract')
    def test_running_blocks_second_start(self):self.assertIsNone(next_stage(self.m,{'q1-foundation-v1-reiley':{'status':'running'}}))
    def test_failed_stage_not_retried(self):
        r={'q1-foundation-v1-reiley':{'status':'failed'}}
        self.assertIsNone(next_stage(self.m,r));self.assertEqual(mission_state(self.m,r),'BLOCKED_ON_FAILED_STAGE')
    def test_pass_handoff(self):
        r={'q1-foundation-v1-reiley':{'status':'completed','files':['README.md']}}
        stage=next_stage(self.m,r);self.assertEqual(stage['id'],'02-validator')
        job=make_job(self.m,stage,r);self.assertEqual(job['context_paths'],stage.get('context_paths',[])+['family_worker/projects/q1-foundation-v1-reiley/README.md'])
    def test_missing_output_stops(self):
        with self.assertRaises(ValueError):make_job(self.m,self.m['tasks'][1],{'q1-foundation-v1-reiley':{'status':'completed','files':[]}})
    def test_no_release_from_completed_reports(self):
        r={t['job_id']:{'status':'completed'} for t in self.m['tasks']}
        self.assertEqual(mission_state(self.m,r),'REVIEW_READY_NOT_RELEASED');self.assertIsNone(next_stage(self.m,r))
    def test_reject_dependency_cycle(self):
        self.m['tasks'][0]['depends_on']=['02-validator']
        with self.assertRaises(ValueError):validate_mission(self.m)


if __name__=='__main__':unittest.main()
