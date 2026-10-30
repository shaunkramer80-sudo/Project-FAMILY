import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from review import run, ReviewFailure, MODEL, BASE_MODEL, MAX_OUTPUT_TOKENS


class ReviewTests(unittest.TestCase):
    def trial(self, mode="ok", attempt="1", corrupt=False):
        calls = []
        secret = "SENTINEL_DO_NOT_OUTPUT"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packet = b"Review the supplied report honestly."
            (root / "REQUEST.txt").write_bytes(packet)
            (root / "REQUEST.sha256").write_text("bad" if corrupt else hashlib.sha256(packet).hexdigest())
            def api(path, key, body=None):
                calls.append((path, body))
                self.assertEqual(key, secret)
                if body is None:
                    return [{"id": MODEL, "base_model_id": "wrong" if mode == "wrong_model" else BASE_MODEL}]
                if mode == "http":
                    raise ReviewFailure("API HTTP 401")
                return {"model": BASE_MODEL, "choices": [{"finish_reason": "length" if mode == "partial" else "stop", "message": {"content": "" if mode == "empty" else "REVISION NEEDED: preserve uncertainty."}}]}
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                status = run(root, {"OPEN_WEBUI_API_KEY": secret, "GITHUB_RUN_ATTEMPT": attempt}, api)
            receipt = json.loads((root / "output/RECEIPT.json").read_text())
            all_output = stream.getvalue() + "".join(p.read_text() for p in (root / "output").iterdir())
            self.assertNotIn(secret, all_output)
        return status, receipt, calls

    def test_success_one_call_and_bounded_no_tools(self):
        status, receipt, calls = self.trial()
        self.assertEqual(status, 0)
        self.assertEqual(receipt["status"], "COMPLETED")
        posts = [body for _, body in calls if body is not None]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["max_tokens"], MAX_OUTPUT_TOKENS)
        self.assertEqual(posts[0]["tools"], [])
        self.assertFalse(posts[0]["features"]["web_search"])

    def test_wrong_model_blocks_inference(self):
        _, receipt, calls = self.trial("wrong_model")
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(len(calls), 1)

    def test_rerun_disabled(self):
        _, receipt, calls = self.trial(attempt="2")
        self.assertEqual(receipt["inference_attempts"], 0)
        self.assertEqual(calls, [])

    def test_packet_hash_required(self):
        _, receipt, calls = self.trial(corrupt=True)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(calls, [])

    def test_empty_answer_no_retry(self):
        status, receipt, calls = self.trial("empty")
        self.assertEqual(status, 1)
        self.assertEqual(receipt["inference_attempts"], 1)
        self.assertEqual(len(calls), 2)

    def test_http_error_no_retry(self):
        status, receipt, calls = self.trial("http")
        self.assertEqual(status, 1)
        self.assertEqual(receipt["error"], "API HTTP 401")
        self.assertEqual(len(calls), 2)

    def test_truncated_answer_not_success(self):
        status, receipt, _ = self.trial("partial")
        self.assertEqual(status, 1)
        self.assertEqual(receipt["status"], "PARTIAL")


if __name__ == "__main__":
    unittest.main()
