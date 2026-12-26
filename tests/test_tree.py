import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from main import main


class TreeTests(unittest.TestCase):
    def run_cli(self, *args: str) -> str:
        output = StringIO()
        with patch("sys.argv", ["main.py", *args]), redirect_stdout(output):
            main()
        return output.getvalue()

    def test_run_without_arguments_shows_mixed_tree(self):
        output = self.run_cli()
        self.assertIn("Python + TypeScript", output)
        self.assertIn("#1 [success] python backend/check.py", output)
        self.assertIn("#2 [failed] npm --prefix ui run build", output)
        self.assertIn("ui/src/order.ts  d=2", output)
        self.assertIn("backend/limits.py  d=2", output)

    def test_bfs_mixed_by_default(self):
        output = self.run_cli("--bfs")
        self.assertIn("#1 [success] python backend/check.py", output)
        self.assertIn("backend/limits.py  d=2  contrib.=0.0625", output)
        self.assertIn("#2 [failed] npm --prefix ui run build", output)
        self.assertIn("ui/src/order.ts  d=2  contrib.=0.2500", output)
        self.assertIn("ui/src/fields.ts  d=3  contrib.=0.1250", output)
        self.assertNotIn("tools/package.json", output)
        self.assertNotIn("auth.py", output)

    def test_bfs_mixed_with_missing_information(self):
        output = self.run_cli("--bfs", "--mode", "ab")
        self.assertIn("zod (node)", output)
        self.assertIn("ui/src/order.ts  usage", output)
        self.assertIn("tools/package.json  alternative_declaration", output)

    def test_bfs_shared_dependency(self):
        output = self.run_cli("--bfs", "python", "--mode", "a")
        self.assertIn("└── auth.py  d=0  contrib.=0.2500  A=0.5625", output)
        self.assertIn("├── auth.py  d=1  contrib.=0.5000  A=0.5625", output)
        self.assertIn("└── config.py  d=2", output)
        self.assertNotIn("unused.py", output)

    def test_demo_tree_keeps_b(self):
        output = self.run_cli("--demo", "node", "--tree")
        self.assertIn("└── src/router.js  d=2", output)
        self.assertIn("A+B - Clasament combinat", output)

    def test_empty_tree(self):
        output = self.run_cli("--tree", "--repo", "sample_repositories/demo",
                              "--log", "sample_logs/success.log")
        self.assertIn("Nu am identificat fișiere directe.", output)
