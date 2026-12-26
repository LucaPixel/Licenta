from dataclasses import replace
from pathlib import Path
import unittest

from analyzers.workflow_analyzer import extract_executed_commands
from analyzers.missing_item_analyzer import declares_package, imports_module
from config.feature_flags import FeatureFlags
from context.missing_information import analyze_missing_information, combine_rankings, load_missing_config


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "sample_repositories/demo"
LOG = (ROOT / "sample_logs/execution.log").read_text(encoding="utf-8")
FLAGS = FeatureFlags(execution_relevance=False, missing_information=True)


def run_b(log=LOG, flags=FLAGS):
    return analyze_missing_information(log, DEMO, extract_executed_commands(log), load_missing_config(), flags)


class MissingInformationTests(unittest.TestCase):
    def test_demo(self):
        report = run_b()
        self.assertTrue(report["mismatch_detected"])
        self.assertEqual(report["item"]["module"], "requests")
        self.assertEqual(report["declared_in"], ["requirements-dev.txt"])
        self.assertEqual(list(report["ranking"]), ["requirements.txt", "requirements-dev.txt",
                          ".github/workflows/ci.yml", "src/app.py", "README.md"])

    def test_nested_lists(self):
        report = run_b(LOG.replace("-r requirements.txt", "-r requirements-dev.txt"))
        self.assertFalse(report["mismatch_detected"])
        self.assertEqual(len(report["active"]), 2)
        self.assertNotIn("requirements.txt", report["ranking"])

    def test_indirect_declaration(self):
        log = LOG.replace("-r requirements.txt", "-r requirements-dev.txt")
        self.assertFalse(run_b(log.replace("named 'requests'", "named 'flask'"))["mismatch_detected"])

    def test_insufficient_evidence(self):
        for log in (LOG.replace("requirements.txt", "missing.txt"),
                    "ModuleNotFoundError: No module named 'requests'"):
            self.assertIsNone(run_b(log)["mismatch_detected"])

    def test_no_error(self):
        self.assertEqual(run_b("3 passed")["ranking"], {})

    def test_exact_names(self):
        self.assertTrue(declares_package("dev.txt", "Requests[socks]>=2", "requests"))
        self.assertFalse(declares_package("dev.txt", "requests-mock\n# requests", "requests"))
        self.assertFalse(imports_module("# import requests", "requests"))
        self.assertTrue(imports_module("from requests import get", "requests"))

    def test_flags(self):
        flags = replace(FLAGS, use_declaration_detection=False, use_usage_detection=False,
                        use_inconsistency_detection=False)
        self.assertEqual(set(run_b(flags=flags)["ranking"]), {".github/workflows/ci.yml", "README.md"})

    def test_hybrid(self):
        a = {"src/app.py": {"score": 1.0}, "requirements.txt": {"score": 0.25}}
        scores = combine_rankings(a, run_b()["ranking"], 0.5, 1.25)
        self.assertEqual(list(scores.values()), [0.7, 0.6, 0.45, 0.4, 0.05])
