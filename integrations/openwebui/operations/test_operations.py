import asyncio
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock


class Config:
    @staticmethod
    async def get(key, default=None):
        return default


for name, attrs in {
    'open_webui.models.config': {'Config': Config},
    'open_webui.models.files': {'Files': object(), 'FileForm': object},
    'open_webui.storage.provider': {'Storage': object()},
}.items():
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    sys.modules[name] = mod

spec = importlib.util.spec_from_file_location('family_operations', Path(__file__).with_name('family_operations.py'))
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


class OperationsTests(unittest.IsolatedAsyncioTestCase):
    def test_missing_and_nonfinite_not_zero(self):
        result = ops.numeric_summary([{'v':'0'},{'v':''},{'v':'nan'},{'v':'4'}], 'v')[0]
        self.assertEqual((result['row_count'],result['numeric_count'],result['missing_count'],result['mean']), (4,2,2,2))

    def test_group_denominators(self):
        r = ops.numeric_summary([{'team':'A','v':'2'},{'team':'B','v':''},{'team':'A','v':'8'}], 'v','team')
        self.assertEqual(r[0]['mean'],5)
        self.assertIsNone(r[1]['mean'])
        self.assertEqual(r[1]['numeric_count'],0)

    def test_branch_is_not_directory(self):
        self.assertEqual(ops.safe_path(ops.BRIDGE+'/README.md'),'README.md')
        with self.assertRaises(ValueError): ops.safe_path('../config')

    async def test_auto_branch_fallback(self):
        tool = ops.Tools()
        tool._git = AsyncMock(side_effect=[ValueError('SOURCE_HTTP_404'),{'content':'aGk=', 'type':'file','size':2}])
        obj, branch, path = await tool._read('README.md')
        self.assertEqual(branch,ops.BRIDGE)
        self.assertEqual(path,'README.md')
        self.assertIn('ref=main',tool._git.call_args_list[0].args[0])
        self.assertNotIn('contents/codex/',tool._git.call_args_list[1].args[0])

    async def test_no_auth_never_calls_repository(self):
        tool=ops.Tools();tool._git=AsyncMock()
        r=json.loads(await tool.save_report('report.csv','a,b\n1,2\n'))
        self.assertEqual(r['status'],'BLOCKED');tool._git.assert_not_called()

    async def test_credentials_not_published(self):
        tool=ops.Tools();tool._git=AsyncMock()
        r=json.loads(await tool.save_report('report.txt','ghp_'+'a'*30,{'id':'test'}))
        self.assertEqual(r['status'],'BLOCKED');tool._git.assert_not_called()

    async def test_historical_event_not_fetched(self):
        tool=ops.Tools()
        r=json.loads(await tool.game_details('nfl','99999999'))
        self.assertEqual(r['status'],'BLOCKED')
        r=json.loads(await tool.current_games('nfl','20250101'))
        self.assertEqual(r['status'],'BLOCKED')

    async def test_missing_column_returns_schema(self):
        tool=ops.Tools()
        tool._read=AsyncMock(return_value=({'content':'eCx5CjEsMgo=','size':8},'main','a.csv'))
        r=json.loads(await tool.analyze_csv('a.csv','snap_count'))
        self.assertEqual(r['status'],'BLOCKED')
        self.assertEqual(r['columns'],['x','y'])


if __name__=='__main__': unittest.main()
