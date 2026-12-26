from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from config.feature_flags import FeatureFlags
from main import analyze_job, main

ROOT = Path(__file__).resolve().parents[1]
FLAGS = FeatureFlags(missing_information=True)


def example(repo, label):
    log = (ROOT / "sample_logs" / (label + ".log")).read_text(encoding="utf-8")
    return analyze_job(ROOT / "sample_repositories" / repo, log, FLAGS)


class MultistackTests(unittest.TestCase):
    def test_main_all(self):
        with patch("sys.argv", ["main.py", "--demo", "all"]), patch("sys.stdout", new_callable=StringIO) as out:
            main()
        self.assertIn("8/8", out.getvalue())

    def test_java_source_and_manifest(self):
        result = example("maven_demo", "maven")
        self.assertEqual(result["b"]["package"], "com.fasterxml.jackson.core:jackson-databind")
        self.assertEqual(result["b"]["ranking"]["src/main/java/demo/App.java"]["reason"], "usage")
        self.assertEqual(result["a"]["src/main/java/demo/App.java"]["distance"], 1)

    def test_csproj_reference(self):
        result = example("dotnet_demo", "dotnet")
        self.assertEqual(result["a"]["Core/Core.csproj"]["parent"], "Api/Api.csproj")
        self.assertEqual(result["b"]["package"], "Newtonsoft.Json")
        self.assertEqual(result["b"]["ranking"]["Api/Program.cs"]["reason"], "usage")

    def test_node_require(self):
        result = example("node_demo", "node")
        self.assertEqual(result["a"]["src/router.js"]["distance"], 2)
        self.assertEqual(result["b"]["ranking"]["src/router.js"]["reason"], "usage")

    def test_mixed_scope(self):
        result = example("mixed_demo", "mixed")
        self.assertEqual(result["technologies"], ["node", "python"])
        self.assertEqual(result["b"]["active"], ["ui/package.json"])
        self.assertEqual(result["b"]["declared_in"], ["tools/package.json"])
        self.assertTrue(result["b"]["mismatch_detected"])

    def test_docker_context(self):
        result = example("docker_demo", "docker")
        self.assertIn("service/version.txt", result["a"])
        self.assertNotIn("infra/version.txt", result["a"])
        self.assertEqual(result["b"]["target"], "service/settings.json")

    def test_legacy_references(self):
        result = example("legacy_demo", "legacy")
        self.assertEqual(result["a"]["employee.cpy"]["distance"], 2)
        self.assertEqual(result["b"]["target"], "payroll.cfg")

    def test_unmapped_namespace(self):
        result = analyze_job(ROOT / "sample_repositories/maven_demo",
                             "Run mvn test\npackage org.private.api does not exist", FLAGS)
        self.assertIsNone(result["b"]["mismatch_detected"])

    def test_malformed_manifest_and_traversal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text("not JSON")
            result = analyze_job(root, "Run npm test\nError: Cannot find module 'express'", FLAGS)
            self.assertIsNone(result["b"]["mismatch_detected"])
            self.assertEqual(result["b"]["unreadable"], ["package.json"])
            self.assertEqual(analyze_job(root, "Run node ../outside.js", FLAGS)["a"], {})

    def test_scoped_package_and_modes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text('{"devDependencies": {"@org/tool":"1"}}')
            log = "Run npm test\nCannot find module '@org/tool/parser'"
            b = analyze_job(root, log, replace(FLAGS, execution_relevance=False))
            self.assertFalse(b["b"]["mismatch_detected"])
            self.assertEqual(b["a"], {})
            a = analyze_job(root, log, replace(FLAGS, missing_information=False))
            self.assertIn("package.json", a["a"])
            self.assertIsNone(a["b"])

    def test_unknown_error_keeps_a(self):
        result = analyze_job(ROOT / "sample_repositories/node_demo", "Run npm start\nERROR: stop", FLAGS)
        self.assertEqual(set(result["a"]), set(result["ab"]))
        self.assertFalse(result["b"]["ranking"])

    def test_npm_ranks_only_selected_script(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                '{"scripts":{"start":"node api.js","test":"node test.js"}}')
            for path in ("api.js", "test.js"):
                (root / path).write_text("")
            isolated = analyze_job(root, "Run npm start", FLAGS)
            self.assertEqual(set(isolated["a"]), {"package.json", "api.js"})
            both = analyze_job(root, "Run npm start\nRun npm test", FLAGS)
            self.assertEqual(both["a"]["api.js"]["order"], 1)
            self.assertEqual(both["a"]["test.js"]["order"], 2)
            self.assertEqual(len(both["a"]["api.js"]["origins"]), 1)
