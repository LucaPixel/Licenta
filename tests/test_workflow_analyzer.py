import unittest
from pathlib import Path

from analyzers.workflow_analyzer import extract_executed_commands


class WorkflowAnalyzerTests(unittest.TestCase):
    def test_no_commands(self):
        for log in ("", "Run   \n##[endgroup]\noutput: Run pytest"):
            self.assertEqual(extract_executed_commands(log), [])

    def test_sample_log(self):
        path = Path(__file__).resolve().parents[1] / "sample_logs/import_error.log"
        self.assertEqual(extract_executed_commands(path.read_text(encoding="utf-8")), [
            {"command": "python -m pytest", "status": "failed", "exit_code": 1, "line": 1, "order": 1}
        ])

    def test_order_and_original_line_numbers(self):
        log = (
            "2026-03-10T10:00:01Z ##[group]Run pip install -r requirements.txt\n"
            "##[endgroup]\n\n"
            "\x1b[32mRun pytest\x1b[0m\n"
            "Run pytest\n"
        )
        result = extract_executed_commands(log)
        self.assertEqual([item["command"] for item in result],
                         ["pip install -r requirements.txt", "pytest", "pytest"])
        self.assertEqual([item["line"] for item in result], [1, 4, 5])
        self.assertEqual([item["order"] for item in result], [1, 2, 3])

    def test_success_log(self):
        path = Path(__file__).resolve().parents[1] / "sample_logs/success.log"
        result = extract_executed_commands(path.read_text(encoding="utf-8"))
        self.assertEqual(result[0]["exit_code"], 0)
        self.assertEqual(result[0]["status"], "success")

    def test_exit_codes_in_sequential_log(self):
        log = (
            "Process completed with exit code 9\n"
            "Run pip install flask\n"
            "Process completed with exit code 0\n"
            "Run python app.py\n"
            "Run pytest\n"
            "2026-03-10T10:00:01Z ##[error]Process completed with exit code 127.\n"
            "Process completed with exit code 0\n"
        )
        result = extract_executed_commands(log)
        self.assertEqual(
            [(item["status"], item["exit_code"]) for item in result],
            [("success", 0), ("unknown", None), ("failed", 127)],
        )
