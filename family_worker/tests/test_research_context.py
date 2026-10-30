import importlib.util
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('research_runner',Path(__file__).parents[1]/'runner.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)

class ContextTests(unittest.TestCase):
    def job(self,paths):
        return {'id':'x','mode':'report','task':'Inspect source coverage','context_paths':paths}
    def test_safe_context_is_attached_and_hashed(self):
        class GH:
            def read(self,p):return 'Known source data'
        job=self.job(['family_research/nfl_information_v1/DATA_BRIEF.md'])
        prepared,receipts=runner.attach_context(GH(),job)
        self.assertIn('Known source data',prepared['task'])
        self.assertNotIn('Known source data',job['task'])
        self.assertEqual(hashlib.sha256(b'Known source data').hexdigest(),receipts[0]['sha256'])
    def test_external_and_traversing_paths_blocked(self):
        for path in ('../../secret','family_worker/control.json','family_research/nfl_information_v1/../x.md','https://example.com/secret','family_research/nfl_information_v1/x.py'):
            with self.subTest(path=path),self.assertRaises(runner.Failure):
                runner.validate_job(self.job([path]),'x.json')
    def test_bad_types_and_too_many_paths_blocked(self):
        for paths in ('x',[{}],['family_research/nfl_information_v1/x.md']*5):
            with self.assertRaises(runner.Failure):runner.validate_job(self.job(paths),'x.json')
    def test_context_budget_fails_before_model(self):
        class GH:
            def read(self,p):return 'x'*(runner.MAX_CONTEXT_BYTES+1)
        with self.assertRaises(runner.Failure):runner.attach_context(GH(),self.job(['family_research/nfl_information_v1/x.md']))
    def test_report_can_skip_web_calls(self):
        response={'choices':[{'message':{'content':'{"summary":"ok","files":{"README.md":"Done"}}'}}]}
        with patch.object(runner,'http',return_value=response) as http:
            runner.generate(dict(self.job([]),use_web=False),'fake')
            self.assertFalse(http.call_args.args[2]['features']['web_search'])
            self.assertEqual('json_schema',http.call_args.args[2]['response_format']['type'])
            self.assertEqual(runner.OUTPUT_SCHEMA,http.call_args.args[2]['params']['format'])

if __name__=='__main__':unittest.main()
