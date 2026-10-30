import copy
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sync_full_record as full


class Client:
    def __init__(self, *args, **kwargs):
        self._http = SimpleNamespace(headers={'Authorization': 'test'})
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False


class FullRecordTests(unittest.TestCase):
    def modules(self):
        modules = {}
        for name in ('oikb', 'oikb.client', 'oikb.connectors', 'oikb.connectors.filesystem', 'oikb.sync'):
            modules[name] = ModuleType(name)
        modules['oikb.client'].OikbClient = Client
        modules['oikb.connectors.filesystem'].FilesystemConnector = lambda path: path
        modules['oikb.sync'].run_sync = lambda *a, **k: SimpleNamespace(
            errors=[], warnings=[], added=1, modified=0, unmodified=0)
        return modules

    def test_refuses_paid_embedding_before_creating_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root/'knowledge').mkdir(); (root/'knowledge/a.txt').write_text('source')
            with patch.object(full, 'ROOT', root), patch.dict(sys.modules, self.modules()), \
                    patch.dict(full.os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}), \
                    patch.object(full, 'api', return_value={'RAG_EMBEDDING_ENGINE': 'openai'}) as api:
                with self.assertRaisesRegex(RuntimeError, 'local embedding'):
                    full.run()
                self.assertEqual(1, api.call_count)

    def test_private_index_link_and_chat_are_verified_without_inference(self):
        calls = []
        original = {'id': full.MODEL_ID, 'params': {'system': 'existing'},
                    'meta': {'toolIds': ['existing-tool'], 'knowledge': None}}
        imported = None
        def api(url, key, path, body=None, **kwargs):
            nonlocal imported
            calls.append((path, copy.deepcopy(body)))
            if path.endswith('/retrieval/embedding'): return {'RAG_EMBEDDING_ENGINE': ''}
            if path.endswith('/knowledge/'): return {'items': []}
            if path.endswith('/knowledge/create'): return {'id': 'kb1'}
            if '/files?' in path: return {'items': [{'filename': 'a.txt'}]}
            if path.endswith('/query/collection'):
                return {'documents': [['FAMILY-FULL-RECORD-20261029-ROOTS-7C9D']]}
            if '/models/export' in path: return [copy.deepcopy(imported or original)]
            if path.endswith('/models/import'):
                imported = body['models'][0]; return True
            if path.endswith('/chats/?page=1'): return []
            if path.endswith('/chats/new'): return {'id': 'chat1'}
            if path.endswith('/chats/chat1'): return {'chat': {'models': [full.MODEL_ID]}}
            raise AssertionError(path)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'knowledge').mkdir();(root/'knowledge/a.txt').write_text('source')
            with patch.object(full, 'ROOT', root), patch.dict(sys.modules, self.modules()), \
                    patch.dict(full.os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}), patch.object(full, 'api', side_effect=api):
                full.run()
        create = next(body for path,body in calls if path.endswith('/knowledge/create'))
        self.assertEqual([], create['access_grants'])
        self.assertEqual(['existing-tool'], imported['meta']['toolIds'])
        self.assertEqual('kb1', imported['meta']['knowledge'][0]['id'])
        self.assertFalse(any('chat/completions' in path for path,body in calls))


if __name__ == '__main__':
    unittest.main()
