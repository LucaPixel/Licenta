import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from analyzers.workflow_analyzer import extract_direct_files, extract_executed_commands
from context.relationships import discover_dependencies


class DependencyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_requirements_cycle_and_shortcut(self):
        self.write("deps/a.txt", "-r b.txt\n--requirement=../base.txt")
        self.write("deps/b.txt", "-r ../base.txt\n-r a.txt")
        self.write("base.txt", "-r deps/a.txt\nrequests")
        result = discover_dependencies([{"path": "deps/a.txt"}], self.root)
        self.assertEqual(list(result), ["deps/a.txt", "deps/b.txt", "base.txt"])
        self.assertEqual(result["base.txt"]["distance"], 1)

    def test_python_from_a2(self):
        self.write("src/app.py", "import requests\nfrom auth import login")
        self.write("src/auth.py", "from . import utils")
        self.write("src/utils.py", "import auth")
        log = "Run python src/app.py\nProcess completed with exit code 1"
        direct = extract_direct_files(extract_executed_commands(log))
        result = discover_dependencies(direct, self.root)
        self.assertEqual(list(result), ["src/app.py", "src/auth.py", "src/utils.py"])
        info = result["src/utils.py"]
        self.assertEqual(info["distance"], 2)
        self.assertEqual(info["type"], "indirect")
        self.assertEqual(info["parent"], "src/auth.py")
        self.assertEqual(info["source"], "src/app.py")
        self.assertEqual(info["status"], "failed")

    def test_multiple_origins(self):
        self.write("a.txt", "-r b.txt")
        self.write("b.txt", "-r c.txt")
        direct = [{"path": "a.txt", "status": "success"},
                  {"path": "b.txt", "status": "failed"}]
        result = discover_dependencies(direct, self.root)
        self.assertEqual(result["b.txt"]["type"], "direct")
        self.assertEqual(result["b.txt"]["distance"], 0)
        self.assertEqual([(o["distance"], o["status"]) for o in result["c.txt"]["origins"]],
                         [(1, "failed"), (2, "success")])

    def test_missing_and_outside(self):
        self.write("a.txt", "-r ../outside.txt\n-r missing.txt")
        result = discover_dependencies([{"path": "a.txt"}, {"path": "../bad.py"}], self.root)
        self.assertEqual(list(result), ["a.txt", "missing.txt"])
        self.assertEqual(discover_dependencies([], self.root), {})
