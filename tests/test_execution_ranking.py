import unittest
from copy import deepcopy
from pathlib import Path

from analyzers.workflow_analyzer import extract_direct_files, extract_executed_commands
from context.relationships import discover_dependencies
from context.relevance_scorer import calculate_relevance


class ExecutionRankingTests(unittest.TestCase):
    config = {
        "alpha": 0.5,
        "bonus_weight": 0.25,
        "status_weights": {"failed": 1.0, "success": 0.25, "unknown": 0.5},
    }

    def test_empty(self):
        self.assertEqual(calculate_relevance({}, self.config), {})

    def test_multiple_origins_sorting_and_input_preservation(self):
        direct = dict(source="auth.py", distance=0, status="success", order=1)
        indirect = dict(source="app.py", distance=1, status="failed", order=2)
        dependencies = {
            "empty.py": {"origins": []},
            "other.py": {"origins": [indirect]},
            "auth.py": {"type": "direct", "origins": [direct, indirect]},
        }
        original = deepcopy(dependencies)
        ranking = calculate_relevance(dependencies, self.config)
        self.assertEqual(list(ranking), ["auth.py", "other.py", "empty.py"])
        self.assertAlmostEqual(ranking["auth.py"]["score"], 0.5625)
        self.assertAlmostEqual(ranking["auth.py"]["bonus"], 0.0625)
        self.assertEqual(ranking["auth.py"]["type"], "direct")
        self.assertEqual(len(ranking["auth.py"]["contributions"]), 2)
        self.assertEqual(dependencies, original)

    def test_pipeline_and_stable_ties(self):
        repo = Path(__file__).resolve().parents[1] / "sample_repositories/bfs_demo"
        log = "Run python app.py\n##[error]Process completed with exit code 1."
        commands = extract_executed_commands(log)
        dependencies = discover_dependencies(extract_direct_files(commands), repo)
        ranking = calculate_relevance(dependencies, self.config)
        self.assertEqual(list(ranking), list(dependencies))
        self.assertEqual([info["score"] for info in ranking.values()],
                         [1.0, 0.5, 0.5, 0.25, 0.25])
        self.assertEqual(ranking["config.py"]["parent"], "database.py")
        self.assertNotIn("unused.py", ranking)
