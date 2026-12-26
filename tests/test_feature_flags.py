import unittest
from itertools import product
from unittest.mock import patch

from config.feature_flags import FeatureFlags, load_feature_flags, parse_feature_flags
from context.relevance_scorer import calculate_relevance
from main import main


class FeatureFlagTests(unittest.TestCase):
    def test_all_combinations(self):
        config = {
            "alpha": 0.5, "bonus_weight": 0.25,
            "status_weights": {"success": 0.25, "failed": 1.0},
        }
        dependencies = {"auth.py": {"origins": [
            dict(source="auth.py", order=1, status="success", distance=0),
            dict(source="app.py", order=2, status="failed", distance=1),
        ]}}
        for enabled, distance, status, bonus in product((False, True), repeat=4):
            flags = parse_feature_flags({
                "strategies": {"execution_relevance": enabled},
                "execution": {
                    "use_distance": distance, "use_status": status,
                    "use_multiple_origins_bonus": bonus,
                },
            })
            with self.subTest(flags=flags):
                ranking = calculate_relevance(dependencies, config, flags)
                if not enabled:
                    self.assertEqual(ranking, {})
                    continue
                direct = 0.25 if status else 1.0
                indirect = 0.5 if distance else 1.0
                extra = 0.25 * min(direct, indirect) if bonus else 0.0
                self.assertAlmostEqual(ranking["auth.py"]["bonus"], extra)
                self.assertAlmostEqual(ranking["auth.py"]["score"], max(direct, indirect) + extra)

    def test_invalid_flags(self):
        execution = dict(use_distance=True, use_status=True, use_multiple_origins_bonus=True)
        for invalid in ({}, dict(execution, use_status="false"), dict(execution, use_distance=1),
                        dict(execution, unexpected=True)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_feature_flags({"strategies": {"execution_relevance": True}, "execution": invalid})

    def test_load_file(self):
        self.assertIsInstance(load_feature_flags(), FeatureFlags)

    def test_disabled_skips_pipeline(self):
        with patch("sys.argv", ["main.py"]), patch("builtins.print"), \
                patch("main.load_feature_flags", return_value=FeatureFlags(execution_relevance=False)), \
                patch("main.extract_executed_commands") as extract:
            main()
            extract.assert_not_called()
