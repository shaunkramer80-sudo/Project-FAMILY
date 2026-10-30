import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('context_runner',Path(__file__).parents[1]/'runner.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


class ContextTests(unittest.TestCase):
    def test_python_dependency_is_read_as_data(self):
        job={'id':'x','mode':'report','task':'Review supplied code','context_paths':['family_worker/projects/x/module.py']}
        runner.validate_job(job,'x.json')
        class Source:
            def read(self,path):return "raise RuntimeError('must not execute')"
        prepared,receipts=runner.attach_context(Source(),job)
        self.assertIn('must not execute',prepared['task']);self.assertEqual(len(receipts),1)
    def test_dependency_cannot_escape_project(self):
        for path in ['family_worker/projects/x/../../secret.py','family_worker/control.json','family_worker/projects/x/.secret']:
            with self.assertRaises(runner.Failure):runner.validate_job({'id':'x','mode':'report','task':'Review supplied code','context_paths':[path]},'x.json')
    def test_dependency_context_remains_bounded(self):
        class Source:
            def read(self,path):return 'x'*24001
        with self.assertRaises(runner.Failure):runner.attach_context(Source(),{'task':'Review','context_paths':['family_worker/projects/x/module.py']})


if __name__=='__main__':unittest.main()
