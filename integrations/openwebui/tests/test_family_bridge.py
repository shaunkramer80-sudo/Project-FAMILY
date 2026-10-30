import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'family_bridge.py'
spec = importlib.util.spec_from_file_location('family_bridge', SOURCE)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.ready = patch.object(bridge.Path, 'read_text', return_value='{"context_ready": true}')
        self.ready.start()
        self.addCleanup(self.ready.stop)

    def args(self, apply=False, state_dir='unused'):
        return SimpleNamespace(kb_id='family-kb', apply=apply, state_dir=state_dir)

    def test_refuses_plaintext_remote_and_credentials_in_url(self):
        for value in ['http://example.com', 'https://u:p@example.com',
                      'https://example.com/a', 'https://example.com?secret=x',
                      'ftp://localhost']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                bridge.validate_url(value)
        self.assertEqual(bridge.validate_url('http://127.0.0.1:8080/'),
                         'http://127.0.0.1:8080')

    def test_default_sync_is_dry_run_and_scoped(self):
        cmd = bridge.sync_command('family-kb')
        self.assertIn('--dry-run', cmd)
        self.assertIn(bridge.CONTEXT_PATH, cmd)
        self.assertIn('--concurrency', cmd)
        self.assertNotIn('--dry-run', bridge.sync_command('family-kb', True))

    def test_dry_run_has_no_model_write(self):
        calls = []
        def api(url, key, path, body=None):
            calls.append((path, body))
            return {'data': [{'id': bridge.BASE_MODEL}]} if path == '/api/models' else []
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'test-only',
                                    'GITHUB_TOKEN': 'test-only'}, clear=True), \
             patch.object(bridge.shutil, 'which', return_value='/bin/oikb'), \
             patch.object(bridge, 'api', side_effect=api), \
             patch.object(bridge.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as sync:
            self.assertEqual(bridge.run(self.args())['status'], 'PREVIEW_OK')
            self.assertTrue(all(body is None for _, body in calls))
            self.assertIn('--dry-run', sync.call_args.args[0])

    def test_missing_base_model_does_not_download_or_sync(self):
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'test-only',
                                    'GITHUB_TOKEN': 'test-only'}, clear=True), \
             patch.object(bridge.shutil, 'which', return_value='/bin/oikb'), \
             patch.object(bridge, 'api', return_value={'data': []}), \
             patch.object(bridge.subprocess, 'run') as sync:
            with self.assertRaisesRegex(ValueError, 'no model will be downloaded'):
                bridge.run(self.args(True))
            sync.assert_not_called()

    def test_failed_sync_never_changes_models(self):
        calls = []
        def api(url, key, path, body=None):
            calls.append((path, body))
            return {'data': [{'id': bridge.BASE_MODEL}]} if path == '/api/models' else []
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'test-only',
                                    'GITHUB_TOKEN': 'test-only'}, clear=True), \
             patch.object(bridge.shutil, 'which', return_value='/bin/oikb'), \
             patch.object(bridge, 'api', side_effect=api), \
             patch.object(bridge.subprocess, 'run', return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(RuntimeError, 'no model settings changed'):
                bridge.run(self.args(True))
            self.assertTrue(all(body is None for _, body in calls))

    def test_additive_import_preserves_tools_and_unrelated_models(self):
        current = {'id': bridge.MODEL_ID, 'meta': {'toolIds': ['existing-tool']},
                   'params': {'temperature': 0.4}}
        unrelated = {'id': 'other-personal-model'}
        calls = []
        def api(url, key, path, body=None):
            calls.append((path, body))
            if path == '/api/models':
                return {'data': [{'id': bridge.BASE_MODEL}]}
            if path == '/api/v1/models/export':
                return [current, unrelated]
            if path.startswith('/api/v1/models/export?'):
                return [next(b['models'][0] for p, b in calls if p.endswith('/import'))]
            return {'ok': True}
        with tempfile.TemporaryDirectory() as folder, \
             patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'test-only',
                                    'GITHUB_TOKEN': 'test-only'}, clear=True), \
             patch.object(bridge.shutil, 'which', return_value='/bin/oikb'), \
             patch.object(bridge, 'api', side_effect=api), \
             patch.object(bridge.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
            result = bridge.run(self.args(True, folder))
            self.assertEqual(result['status'], 'PRESET_SAVED')
            writes = [(p, b) for p, b in calls if b is not None]
            self.assertEqual(len(writes), 1)
            path, body = writes[0]
            self.assertEqual(path, '/api/v1/models/import')
            self.assertEqual(len(body['models']), 1)
            self.assertEqual(body['models'][0]['meta']['toolIds'], ['existing-tool'])
            self.assertEqual(body['models'][0]['params']['temperature'], 0.4)
            backup = next(Path(folder).glob('family-preset-before-*.json'))
            with backup.open() as f:
                self.assertEqual(json.load(f), current)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)

    def test_readback_failure_is_not_reported_as_success(self):
        def api(url, key, path, body=None):
            if path == '/api/models':
                return {'data': [{'id': bridge.BASE_MODEL}]}
            return []
        with tempfile.TemporaryDirectory() as folder, \
             patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'test-only',
                                    'GITHUB_TOKEN': 'test-only'}, clear=True), \
             patch.object(bridge.shutil, 'which', return_value='/bin/oikb'), \
             patch.object(bridge, 'api', side_effect=api), \
             patch.object(bridge.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
            with self.assertRaisesRegex(RuntimeError, 'NOT verified'):
                bridge.run(self.args(True, folder))

    def test_policy_does_not_claim_enforced_cap(self):
        with (SOURCE.parent / 'cost_policy.json').open() as f:
            policy = json.load(f)
        self.assertEqual(policy['status'], 'PREPARED_NOT_INSTALLED')
        self.assertEqual(policy['default_session_minutes'], 60)
        self.assertFalse(policy['paid_model_api_calls_enabled_by_this_bridge'])
        self.assertFalse(policy['model_downloads_enabled_by_this_bridge'])
        self.assertEqual(bridge.preset('kb')['base_model_id'], bridge.BASE_MODEL)

    def test_unapproved_context_blocks_before_network_or_writes(self):
        with patch.object(bridge.Path, 'read_text', return_value='{"context_ready": false}'), \
             patch.object(bridge, 'api') as api, \
             patch.object(bridge.subprocess, 'run') as sync:
            with self.assertRaisesRegex(ValueError, 'awaits explicit approval'):
                bridge.run(self.args(True))
            api.assert_not_called()
            sync.assert_not_called()

if __name__ == '__main__':
    unittest.main()
