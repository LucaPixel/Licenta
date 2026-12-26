from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analyzers.log_analyzer import analyze_log
from context.relevance_scorer import calculate_relevance
from context.content_extractor import extract_relevant_content
from context.relationships import find_dependency_files
from context.context_selector import select_repository_context

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "sample_repositories/demo"
WORKFLOW = ".github/workflows/ci.yml"


@unittest.skip("V3: calculate_relevance")
class RankingTests(unittest.TestCase):
    analysis = {"error_type": "dependency_error", "affected_files": ["src/app.py"]}

    def test_same_name_in_other_directory(self):
        other = {"path": "docs/app.py", "type": "source"}
        self.assertEqual(calculate_relevance(other, self.analysis), 0)

    def test_multiple_indicators(self):
        file = dict(path="src/app.py", type="source", changed=True, keyword_match=True)
        self.assertEqual(calculate_relevance(file, self.analysis), 70)

    def test_workflow_reference_matters(self):
        base = dict(path="requirements.txt", type="dependency", referenced=True)
        dev = dict(path="requirements-dev.txt", type="dependency")
        self.assertGreater(calculate_relevance(base, self.analysis),
                           calculate_relevance(dev, self.analysis))


@unittest.skip("V4: extract_relevant_content")
class ExtractionTests(unittest.TestCase):
    def test_first_and_last_line(self):
        path = DEMO / "src/app.py"
        for number in (1, 2):
            with self.subTest(number=number):
                result = extract_relevant_content(path, number, radius=5)
                self.assertEqual((result["start_line"], result["end_line"]), (1, 2))
                self.assertEqual(result["content"], path.read_text(encoding="utf-8").rstrip())

    def test_zero_radius(self):
        result = extract_relevant_content(DEMO / "src/app.py", 2, radius=0)
        self.assertEqual(result["content"], "import requests")

    def test_invalid_line(self):
        for number in (0, -1, 3):
            with self.subTest(number=number), self.assertRaises(ValueError):
                extract_relevant_content(DEMO / "src/app.py", number)


class RelationshipTests(unittest.TestCase):
    def test_unused_list_is_excluded(self):
        self.assertEqual(find_dependency_files(DEMO, WORKFLOW), ["requirements.txt"])

    def test_nested_cyclic_includes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "deps").mkdir()
            (root / "ci.yml").write_text("jobs:\n  test:\n    steps:\n      - run: pip install -r deps/a.txt\n")
            (root / "deps/a.txt").write_text("-r b.txt\n")
            (root / "deps/b.txt").write_text("-r a.txt\n")
            self.assertEqual(find_dependency_files(root, "ci.yml"), ["deps/a.txt", "deps/b.txt"])


@unittest.skip("Integrare: select_repository_context")
class IntegrationTests(unittest.TestCase):
    def test_import_case(self):
        analysis = analyze_log((ROOT / "sample_logs/import_error.log").read_text())
        result = select_repository_context(analysis, DEMO, WORKFLOW)
        selected = {item["path"]: item for item in result["selected_files"]}
        for path in [WORKFLOW, "requirements.txt", "src/app.py"]:
            self.assertTrue(selected[path]["reasons"])
            self.assertTrue(selected[path]["content"])
        self.assertIn("import requests", selected["src/app.py"]["content"])

    def test_success_needs_no_context(self):
        result = select_repository_context(analyze_log("3 passed"), DEMO, WORKFLOW)
        self.assertEqual(result["selected_files"], [])
