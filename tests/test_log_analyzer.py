from pathlib import Path
import unittest

from analyzers.log_analyzer import analyze_log

LOGS = Path(__file__).resolve().parents[1] / "sample_logs"


class LogTests(unittest.TestCase):
    def test_empty(self):
        result = analyze_log("")
        self.assertEqual(result["total_lines"], 0)
        self.assertIsNone(result["error_line"])
        self.assertEqual(result["context"], [])

    def test_success(self):
        result = analyze_log((LOGS / "success.log").read_text())
        self.assertEqual(result["status"], "no_error_detected")
        self.assertEqual(result["errors"], [])

    def test_traceback(self):
        result = analyze_log((LOGS / "import_error.log").read_text())
        self.assertEqual(result["error_line"], 5)
        self.assertEqual(result["affected_files"], ["src/app.py"])
        self.assertEqual(result["error_type"], "dependency_error")
        self.assertEqual(len(result["errors"]), 2)

    def test_categories(self):
        cases = {
            "ImportError: missing name": "dependency_error",
            "AssertionError: expected 42": "test_failure",
            "IndentationError: unexpected indent": "syntax_error",
            "Permission denied": "permission_error",
            "Connection refused": "network_error",
            "COPY failed: missing file": "docker_build_error",
            "make: command not found": "environment_error",
            "##[error]Process completed with exit code 127": "unknown_error",
        }
        for message, category in cases.items():
            with self.subTest(message=message):
                self.assertEqual(analyze_log(message)["error_type"], category)

    def test_clean_message_preserves_position(self):
        result = analyze_log("start\r\n2026-12-12T10:00:00Z \x1b[31mERROR: stop\x1b[0m")
        self.assertEqual(result["error_message"], "ERROR: stop")
        self.assertEqual(result["error_line"], 2)

    def test_specific_over_generic(self):
        result = analyze_log("ERROR: job failed\nSyntaxError: invalid syntax")
        self.assertEqual(result["error_line"], 2)
        self.assertEqual(result["status"], "failed")

    def test_overlapping_windows_keep_repeated_text(self):
        lines = ["same", "ERROR: a", "same", "ERROR: b", "end"]
        self.assertEqual(analyze_log("\n".join(lines))["context"], lines)

    def test_disjoint_windows(self):
        lines = ["ERROR: start", "1", "2", "3", "omit", "5", "6", "7", "ERROR: end"]
        self.assertEqual(analyze_log("\n".join(lines))["context"], lines[:4] + lines[5:])

    def test_unique_traceback_paths(self):
        log = 'File "src/α.py", line 7\nFile "src/α.py", line 9\nSyntaxError: invalid'
        self.assertEqual(analyze_log(log)["affected_files"], ["src/α.py"])
