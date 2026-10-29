import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import family_bridge as bridge


class ApiTransportTests(unittest.TestCase):
    def test_client_identifies_itself_and_uses_supported_key_header(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = io.BytesIO(b'{"ok": true}')
        with patch.object(bridge, 'build_opener', return_value=opener):
            self.assertEqual({'ok': True}, bridge.api('https://example.invalid', 'test-secret', '/api/models'))
        request = opener.open.call_args.args[0]
        self.assertEqual('Project-FAMILY-GitHub-Bridge/1.0', request.get_header('User-agent'))
        self.assertEqual('test-secret', request.get_header('X-api-key'))
        self.assertIsNone(request.get_header('Authorization'))

    def error_message(self, data):
        error = HTTPError('https://example.invalid', 403, 'Forbidden',
                          {'Content-Type': 'text/plain'}, io.BytesIO(data))
        with patch.object(bridge, 'build_opener') as factory:
            factory.return_value.open.side_effect = error
            with self.assertRaises(RuntimeError) as raised:
                bridge.api('https://example.invalid', 'test-secret', '/api/models')
            return str(raised.exception)

    def test_error_does_not_echo_unrecognized_body_or_credentials(self):
        message = self.error_message(json.dumps({'detail': 'test-secret private data'}).encode())
        self.assertNotIn('test-secret', message)
        self.assertNotIn('private data', message)
        self.assertIn('UNRECOGNIZED_JSON_ERROR', message)

    def test_distinguishes_gateway_block_from_app_configuration(self):
        self.assertIn('GATEWAY_ERROR_1010', self.error_message(b'error code: 1010\n'))
        self.assertIn('API_KEYS_DISABLED', self.error_message(json.dumps(
            {'detail': 'Use of API key is not enabled in the environment.'}).encode()))


if __name__ == '__main__':
    unittest.main()
