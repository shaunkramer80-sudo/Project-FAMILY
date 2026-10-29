"""Unit tests for :mod:`task_request`."""

import unittest

from task_request import build_task


class TestBuildTask(unittest.TestCase):
    def test_valid_code_request(self):
        data = build_task("print('hello')", "job1", mode="code", title="Test")
        self.assertEqual(data["id"], "job1")
        self.assertEqual(data["mode"], "code")
        self.assertEqual(data["title"], "Test")
        self.assertEqual(data["task"], "print('hello')")

    def test_valid_report_request(self):
        data = build_task("Report content", "report_job", mode="report")
        self.assertEqual(data["mode"], "report")

    def test_invalid_job_id(self):
        with self.assertRaises(ValueError):
            build_task("valid task", "InvalidID!", mode="code")
        with self.assertRaises(ValueError):
            build_task("valid task", "../traverse", mode="code")

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            build_task("valid task", "job2", mode="invalid")

    def test_task_length_bounds(self):
        # Too short
        with self.assertRaises(ValueError):
            build_task("short", "job3", mode="code")
        # Too long
        long_task = "a" * 8001
        with self.assertRaises(ValueError):
            build_task(long_task, "job4", mode="code")
        # Exactly 10 chars
        build_task("a" * 10, "job5", mode="code")
        # Exactly 8000 chars
        build_task("b" * 8000, "job6", mode="code")


if __name__ == "__main__":
    unittest.main()
