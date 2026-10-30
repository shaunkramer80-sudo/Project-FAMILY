import json
import unittest
from pathlib import Path
from family_worker.runner import validate_job, attach_context, Failure
from family_team.dispatcher import make_job

class SprintJobTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(__file__).resolve().parent.parent
        self.m=json.loads((self.root/'family_team/missions/family-intent-sprint-v1.json').read_text())
    def test_all_four_jobs_get_own_intent_and_fit_budget(self):
        receipts={t['job_id']:{'status':'completed','files':['README.md']} for t in self.m['tasks']}
        class Sources:
            def read(inner,path):
                p=self.root/path
                return p.read_text() if p.exists() else 'Dependency evidence, not proof of approval.'
        for task in self.m['tasks']:
            job=make_job(self.m,task,receipts)
            validate_job(job,job['id']+'.json')
            self.assertIn('family_team/role_contexts/'+task['role_id']+'.md',job['context_paths'])
            self.assertEqual(job['max_requests'],1)
            prepared,proof=attach_context(Sources(),job)
            self.assertIn('REILEY connects GENESIS',prepared['task'])
            self.assertEqual(len(proof),len(job['context_paths']))
    def test_request_limit_cannot_be_escalated(self):
        task=self.m['tasks'][0]; job=make_job(self.m,task,{})
        for value in (3,True,0):
            job['max_requests']=value
            with self.assertRaises(Failure):validate_job(job,job['id']+'.json')
    def test_no_other_oracle_context(self):
        job={'id':'oracle-test','mode':'report','task':'Test this prediction carefully.',
             'role_id':'vernon','context_paths':['family_team/role_contexts/jonny.md']}
        with self.assertRaises(ValueError):validate_job(job,'oracle-test.json')

if __name__=='__main__':unittest.main()
