import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish_snapshot as sync


class SnapshotPublishTests(unittest.TestCase):
    def test_preview_rebuilds_sources_without_network_or_credentials(self):
        with patch.object(sync, 'api') as api, patch.dict(os.environ, {}, clear=True):
            receipt = sync.publish()
        api.assert_not_called()
        self.assertFalse(receipt['writes'])
        self.assertEqual(4, len(receipt['source_sha256']))
        self.assertEqual(0, receipt['inference_calls'])

    def test_missing_key_or_unapproved_host_never_connects(self):
        for env in ({}, {'OPEN_WEBUI_API_KEY': 'fake',
                         'OPEN_WEBUI_URL': 'https://elsewhere.invalid'}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True), \
                    patch.object(sync, 'api') as api:
                with self.assertRaises(ValueError):
                    sync.publish(True)
                api.assert_not_called()

    def test_additive_update_preserves_tools_settings_and_private_backup(self):
        current = {'id': sync.MODEL_ID, 'base_model_id': sync.BASE_MODEL,
                   'params': {'system': 'old', 'temperature': 0.37, 'num_ctx': 16000},
                   'meta': {'toolIds': ['github-existing'], 'custom': 'kept'}}
        calls = []

        def api(url, key, path, body=None):
            calls.append((path, body))
            if path == '/api/models':
                return {'data': [{'id': sync.BASE_MODEL}]}
            if body is not None:
                return {'ok': True}
            if len(calls) == 2:
                return [current, {'id': 'unrelated'}]
            return [copy.deepcopy(calls[2][1]['models'][0])]

        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}, clear=True), \
                patch.object(sync, 'api', side_effect=api):
            receipt = sync.publish(True, backup_dir=tmp)
            backups = list(Path(tmp).iterdir())
            self.assertEqual(current, json.loads(backups[0].read_text()))
            self.assertEqual(0o600, backups[0].stat().st_mode & 0o777)
        self.assertEqual('PRESET_SAVED_AND_READ_BACK', receipt['status'])
        self.assertEqual('/api/v1/models/import', calls[2][0])
        record = calls[2][1]['models'][0]
        self.assertEqual(1, len(calls[2][1]['models']))
        self.assertEqual(16000, record['params']['num_ctx'])
        self.assertEqual(['github-existing'], record['meta']['toolIds'])
        self.assertIn('SOURCE: PROJECT_FAMILY_MASTER_HANDOFF.txt', record['params']['system'])

    def test_missing_base_model_does_not_write(self):
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}, clear=True), \
                patch.object(sync, 'api', return_value={'data': []}) as api:
            with self.assertRaises(ValueError):
                sync.publish(True)
            self.assertEqual(1, api.call_count)

    def test_new_preset_is_not_exported_by_id_until_it_exists(self):
        calls = []
        def api(url, key, path, body=None):
            calls.append((path, body))
            if path == '/api/models':
                return {'data': [{'id': sync.BASE_MODEL}]}
            if path == '/api/v1/models/export':
                return []
            if body is not None:
                return True
            if len(calls) < 4:
                raise RuntimeError('Open WebUI HTTP 403: requested ID does not exist')
            record = copy.deepcopy(calls[2][1]['models'][0])
            record['meta']['server_added_default'] = True
            return [record]
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}, clear=True), \
                patch.object(sync, 'api', side_effect=api):
            result = sync.publish(True)
        self.assertEqual('PRESET_SAVED_AND_READ_BACK', result['status'])
        self.assertEqual('/api/v1/models/export', calls[1][0])
        self.assertEqual('/api/v1/models/export?ids=' + sync.MODEL_ID, calls[3][0])

    def test_changed_user_base_model_is_preserved(self):
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}, clear=True), \
                patch.object(sync, 'api', side_effect=[
                    {'data': [{'id': sync.BASE_MODEL}]},
                    [{'id': sync.MODEL_ID, 'base_model_id': 'user-choice'}]]) as api:
            with self.assertRaises(ValueError):
                sync.publish(True)
            self.assertEqual(2, api.call_count)

    def test_failed_readback_never_reports_success(self):
        with patch.dict(os.environ, {'OPEN_WEBUI_API_KEY': 'fake'}, clear=True), \
                patch.object(sync, 'api', side_effect=[
                    {'data': [{'id': sync.BASE_MODEL}]}, [], {}, []]):
            with self.assertRaisesRegex(RuntimeError, 'NOT verified'):
                sync.publish(True)


if __name__ == '__main__':
    unittest.main()
