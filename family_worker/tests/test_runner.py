import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('family_worker_runner', Path(__file__).parents[1] / 'runner.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

class FakeGitHub:
    queue = []
    receipts = []
    published = False
    writes = []
    def __init__(self, token): pass
    def read(self, path):
        if path == 'family_worker/control.json': return '{"enabled":true}'
        return json.dumps({'id':'job1','mode':'code','task':'Make a simple tested module'})
    def listing(self, path):
        return self.receipts if path.endswith('receipts') else self.queue
    def put(self, path, text, message): self.writes.append((path, text))
    def publish(self, job_id, files, report):
        type(self).published = True
        return 'commit-sha', 'https://github.com/example/result'

class RunnerTests(unittest.TestCase):
    def setUp(self):
        FakeGitHub.queue=[]; FakeGitHub.receipts=[]; FakeGitHub.published=False; FakeGitHub.writes=[]
    def test_job_valid(self):
        self.assertEqual('job1', runner.validate_job({'id':'job1','mode':'report','task':'Write a status report'}, 'job1.json'))
    def test_job_rejects_unsafe_id(self):
        with self.assertRaises(runner.Failure):
            runner.validate_job({'id':'../job','mode':'code','task':'A sufficiently long task'}, '../job.json')
    def test_result_rejects_host_paths(self):
        for path in ('../../worker.py','/tmp/a.py','.github/workflows/a.py','test_worker_acceptance.py'):
            with self.subTest(path=path), self.assertRaises(runner.Failure):
                runner.validate_result({'summary':'ok','files':{path:'pass'}}, 'report')
    def test_result_rejects_bad_python(self):
        with self.assertRaises(runner.Failure):
            runner.validate_result({'summary':'ok','files':{'test_x.py':'def (:'}}, 'code')
    def test_code_requires_tests(self):
        with self.assertRaises(runner.Failure):
            runner.validate_result({'summary':'ok','files':{'x.py':'x=1'}}, 'code')
    def test_result_size_is_bounded(self):
        with self.assertRaises(runner.Failure):
            runner.validate_result({'summary':'ok','files':{'README.md':'x'*(runner.MAX_BYTES+1)}}, 'report')
    def test_model_requests_are_bounded(self):
        response={'choices':[{'message':{'content':'not json'}}]}
        with patch.object(runner,'http',return_value=response) as http:
            with self.assertRaises(runner.Failure):
                runner.generate({'task':'Build a tested module','mode':'code'}, 'not-a-secret')
            self.assertEqual(2,http.call_count)
    def test_sandbox_has_no_network_or_credentials(self):
        cmd=runner.sandbox_command('/tmp/safe-job','safe-test')
        self.assertIn('--read-only',cmd)
        self.assertEqual('none',cmd[cmd.index('--network')+1])
        self.assertIn('ALL',cmd)
        self.assertNotIn('/var/run/docker.sock',' '.join(cmd))
        self.assertNotIn('--env',cmd)
        self.assertIn('--memory',cmd)
    def test_idle_does_not_call_model(self):
        with patch.object(runner,'GitHub',FakeGitHub), patch.dict(runner.os.environ,{'FAMILY_GITHUB_TOKEN':'fake','OPEN_WEBUI_API_KEY':'fake'}), patch.object(runner,'generate') as model:
            runner.run(); model.assert_not_called()
    def test_daily_limit_does_not_call_model(self):
        today=runner.datetime.now(runner.timezone.utc).date().isoformat()
        FakeGitHub.receipts=[{'name':today+'_job'+str(i)+'.json'} for i in range(runner.MAX_DAILY_JOBS)]
        with patch.object(runner,'GitHub',FakeGitHub), patch.dict(runner.os.environ,{'FAMILY_GITHUB_TOKEN':'fake','OPEN_WEBUI_API_KEY':'fake'}), patch.object(runner,'generate') as model:
            runner.run(); model.assert_not_called()
    def test_recorded_failure_is_not_automatically_retried(self):
        FakeGitHub.queue=[{'name':'job1.json','type':'file','path':'family_worker/queue/job1.json'}]
        FakeGitHub.receipts=[{'name':'2026-01-01_job1.json','type':'file'}]
        with patch.object(runner,'GitHub',FakeGitHub), patch.dict(runner.os.environ,{'FAMILY_GITHUB_TOKEN':'fake','OPEN_WEBUI_API_KEY':'fake'}), patch.object(runner,'generate') as model:
            runner.run(); model.assert_not_called()
    def test_failed_tests_prevent_publishing(self):
        FakeGitHub.queue=[{'name':'job1.json','type':'file','path':'family_worker/queue/job1.json'}]
        generated={'summary':'Generated','files':{'test_x.py':'pass'}}
        with patch.object(runner,'GitHub',FakeGitHub), patch.dict(runner.os.environ,{'FAMILY_GITHUB_TOKEN':'fake','OPEN_WEBUI_API_KEY':'fake'}), patch.object(runner,'generate',return_value=(generated,1)), patch.object(runner,'test_files',side_effect=runner.Failure('tests failed')):
            with self.assertRaises(SystemExit): runner.run()
        self.assertFalse(FakeGitHub.published)
        self.assertIn('"status": "failed"', FakeGitHub.writes[-2][1])
    def test_success_records_actual_test_before_publish(self):
        FakeGitHub.queue=[{'name':'job1.json','type':'file','path':'family_worker/queue/job1.json'}]
        generated={'summary':'Generated','files':{'test_x.py':'pass'}}
        with patch.object(runner,'GitHub',FakeGitHub), patch.dict(runner.os.environ,{'FAMILY_GITHUB_TOKEN':'fake','OPEN_WEBUI_API_KEY':'fake'}), patch.object(runner,'generate',return_value=(generated,1)), patch.object(runner,'test_files',return_value={'passed':True,'count':2,'log':'ok'}), patch.object(runner,'publish_chat',return_value='https://example/chat'):
            runner.run()
        self.assertTrue(FakeGitHub.published)
        result=json.loads(FakeGitHub.writes[-2][1])
        self.assertEqual('completed',result['status']);self.assertEqual(2,result['tests']['count'])

if __name__=='__main__': unittest.main()
