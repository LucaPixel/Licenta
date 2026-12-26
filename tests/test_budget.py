import unittest

from context.budget import select_under_budget

@unittest.skip("V6: select_under_budget")
class BudgetTests(unittest.TestCase):
    def test_greedy_trap(self):
        items = [dict(path="a", tokens=6, score=12), dict(path="b", tokens=5, score=9),
                 dict(path="c", tokens=5, score=9)]
        chosen = select_under_budget(items, 10)
        self.assertCountEqual([x["path"] for x in chosen], ["b", "c"])

    def test_no_reuse(self):
        item = dict(path="a", tokens=1, score=5)
        self.assertEqual(select_under_budget([item], 10), [item])

    def test_no_fit(self):
        item = dict(path="a", tokens=5, score=10)
        for budget in (0, 4):
            with self.subTest(budget=budget):
                self.assertEqual(select_under_budget([item], budget), [])

    def test_tie_prefers_shorter(self):
        items = [dict(path="long", tokens=8, score=9), dict(path="short", tokens=5, score=9)]
        self.assertEqual(select_under_budget(items, 8), [items[1]])
