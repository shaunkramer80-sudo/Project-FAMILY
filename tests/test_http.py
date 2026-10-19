"""Local-only HTTP smoke tests; no external server or public network."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from family.core import Ledger
from family.webapp import create_local_server


class LocalHTTPTests(unittest.TestCase):
    def test_http_status_and_html_localhost(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / 'ledger')
            server = create_local_server(ledger, 0)
            self.assertEqual(server.server_address[0], '127.0.0.1')
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def get(path):
                    conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=2)
                    try:
                        conn.request('GET', path)
                        response = conn.getresponse()
                        return response.status, dict(response.getheaders()), response.read()
                    finally:
                        conn.close()
                status, headers, body = get('/api/status')
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)['release'], 'HOLD')
                self.assertEqual(json.loads(body)['vault'], 'NO_PROMOTION')
                self.assertEqual(headers['Cache-Control'], 'no-store')
                status, headers, body = get('/')
                self.assertEqual(status, 200)
                self.assertIn(b'PROJECT FAMILY', body)
                self.assertIn(b'NO PROMOTION', body)
                status, headers, body = get('/not-a-real-path')
                self.assertEqual(status, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
