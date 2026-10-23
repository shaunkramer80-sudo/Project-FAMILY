"""PWA endpoints stay local; no sensitive offline cache."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from family.core import Ledger
from family.webapp import create_local_server

class PWATests(unittest.TestCase):
    def test_manifest_icon_worker_and_security(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = create_local_server(Ledger(Path(tmp)), 0)
            self.assertEqual(server.server_address[0], "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def get(path):
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                    try:
                        conn.request("GET", path)
                        response = conn.getresponse()
                        return response.status, dict(response.getheaders()), response.read()
                    finally:
                        conn.close()
                status, headers, body = get("/")
                self.assertEqual(status, 200)
                self.assertIn(b'rel="manifest"', body)
                self.assertIn(b'serviceWorker.register', body)
                self.assertIn("no-store", headers["Cache-Control"])
                status, headers, body = get("/manifest.webmanifest")
                manifest = json.loads(body)
                self.assertEqual(status, 200)
                self.assertEqual(manifest["display"], "standalone")
                self.assertEqual(manifest["start_url"], "/")
                self.assertIn("no-store", headers["Cache-Control"])
                status, headers, body = get("/icon.svg")
                self.assertEqual(status, 200)
                self.assertIn(b"<svg", body)
                status, headers, body = get("/sw.js")
                self.assertEqual(status, 200)
                self.assertIn(b"fetch(event.request)", body)
                self.assertNotIn(b"caches.open", body)
                status, headers, body = get("/api/status")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["vault"], "NO_PROMOTION")
                self.assertEqual(json.loads(body)["release"], "HOLD")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
