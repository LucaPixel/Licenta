import unittest

from context.relevance_scorer import calculate_execution_relevance


class ExecutionRelevanceTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "alpha": 0.5,
            "bonus_weight": 0.25,
            "status_weights": {"failed": 1.0, "unknown": 0.5, "success": 0.25},
        }
        self.direct = dict(source="auth.py", distance=0, status="success", order=1)
        self.indirect = dict(source="app.py", distance=1, status="failed", order=2)

    def test_auth_example(self):
        result = calculate_execution_relevance([self.direct, self.indirect], self.config)
        self.assertAlmostEqual(result["maximum"], 0.5)
        self.assertAlmostEqual(result["remaining_sum"], 0.25)
        self.assertAlmostEqual(result["capped_remaining"], 0.25)
        self.assertAlmostEqual(result["bonus"], 0.0625)
        self.assertAlmostEqual(result["score"], 0.5625)
        self.assertEqual(result["contributions"][1]["source"], "app.py")
        self.assertAlmostEqual(result["contributions"][1]["contribution"], 0.5)
        self.assertNotIn("contribution", self.indirect)

    def test_empty_and_single(self):
        empty = calculate_execution_relevance([], self.config)
        self.assertEqual(empty["contributions"], [])
        self.assertAlmostEqual(empty["score"], 0)
        single = calculate_execution_relevance([self.indirect], self.config)
        self.assertAlmostEqual(single["score"], 0.5)

    def test_maximum_per_command(self):
        longer = dict(self.indirect, source="other.py", distance=2)
        for origins in ([longer, self.indirect], [self.indirect, longer]):
            result = calculate_execution_relevance(origins, self.config)
            self.assertEqual(len(result["contributions"]), 1)
            self.assertEqual(result["contributions"][0]["source"], "app.py")
            self.assertAlmostEqual(result["score"], 0.5)

    def test_equal_maxima_from_distinct_commands(self):
        origins = [self.indirect, dict(self.indirect, order=3)]
        self.assertAlmostEqual(calculate_execution_relevance(origins, self.config)["score"], 0.625)

    def test_capped_bonus(self):
        self.config["status_weights"]["success"] = 0.2
        origins = [dict(self.direct, order=i) for i in range(1, 11)]
        result = calculate_execution_relevance(origins, self.config)
        self.assertAlmostEqual(result["remaining_sum"], 1.8)
        self.assertAlmostEqual(result["capped_remaining"], 0.2)
        self.assertAlmostEqual(result["score"], 0.25)

    def test_raw_score_and_bonus_limits(self):
        origins = [dict(self.indirect, distance=0, order=i) for i in (1, 2)]
        for weight in (0, 0.25, 1):
            config = dict(self.config, bonus_weight=weight)
            self.assertAlmostEqual(calculate_execution_relevance(origins, config)["score"], 1 + weight)

    def test_invalid_config(self):
        for changes in ({"alpha": 0}, {"alpha": 1}, {"alpha": float("nan")},
                        {"bonus_weight": -1}, {"bonus_weight": 1.1},
                        {"status_weights": {}}, {"status_weights": {"failed": True}},
                        {"status_weights": {"failed": 2}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                calculate_execution_relevance([], dict(self.config, **changes))

    def test_invalid_origins(self):
        for field in self.direct:
            incomplete = self.direct.copy()
            del incomplete[field]
            with self.subTest(missing=field), self.assertRaisesRegex(ValueError, field):
                calculate_execution_relevance([incomplete], self.config)
        for changes in ({"distance": -1}, {"distance": 1.5}, {"distance": True},
                        {"source": " "}, {"order": 0}, {"order": None}, {"status": "other"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                calculate_execution_relevance([dict(self.direct, **changes)], self.config)
