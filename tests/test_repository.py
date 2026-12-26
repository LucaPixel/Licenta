from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analyzers.repository_analyzer import scan_repository, classify_file


class ScannerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def add_file(self, name):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes("ț".encode())

    def test_empty(self):
        groups = scan_repository(self.root)
        self.assertEqual(set(groups), {"source", "test", "workflow", "docker", "dependency", "other"})
        self.assertTrue(all(entries == [] for entries in groups.values()))

    def test_file_as_root(self):
        self.add_file("app.py")
        with self.assertRaises(NotADirectoryError):
            scan_repository(self.root / "app.py")

    def test_mixed_repository(self):
        expected = {"test": "tests/test_app.py", "source": "src/app.py",
                    "other": "README.md", "dependency": "requirements.txt",
                    "docker": "Dockerfile", "workflow": ".github/workflows/ci.yml"}
        for path in expected.values():
            self.add_file(path)
        groups = scan_repository(self.root)
        for category, path in expected.items():
            self.assertEqual([item["path"] for item in groups[category]], [path])

    def test_missing_root(self):
        with self.assertRaises(FileNotFoundError):
            scan_repository(self.root / "absent")

    def test_duplicates_and_unicode(self):
        self.add_file("z/app.py")
        self.add_file("a b/app.py")
        entries = scan_repository(self.root)["source"]
        self.assertEqual([x["path"] for x in entries], ["a b/app.py", "z/app.py"])
        self.assertEqual(entries[0]["size"], 2)
        self.assertEqual(entries[0]["extension"], ".py")
        self.assertEqual(entries[0]["name"], "app.py")

    def test_exclusions_preserve_workflows(self):
        workflow = ".github/workflows/test.yml"
        for name in [workflow, ".env", "src/.env.local", "src/key.pem", ".git/config",
                     "node_modules/a.js", "src/__pycache__/a.pyc", ".venv/site.py"]:
            self.add_file(name)
        self.assertEqual([x["path"] for group in scan_repository(self.root).values() for x in group], [workflow])

    def test_link_does_not_duplicate_content(self):
        self.add_file("source.py")
        try:
            (self.root / "link.py").symlink_to(self.root / "source.py")
        except OSError as error:
            self.skipTest(str(error))
        self.assertEqual([x["path"] for group in scan_repository(self.root).values() for x in group], ["source.py"])


class ClassificationTests(unittest.TestCase):
    def test_file_roles(self):
        for path, role in {
            ".github/workflows/build.yaml": "workflow", "config/build.yml": "other",
            "api/requirements-dev.txt": "dependency", "pyproject.toml": "dependency",
            "docker/Dockerfile": "docker", ".dockerignore": "docker",
            "tests/test_login.py": "test", "src/app.py": "source", "notes.md": "other",
        }.items():
            with self.subTest(path=path):
                self.assertEqual(classify_file(path), role)
