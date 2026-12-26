import unittest

from analyzers.workflow_analyzer import extract_direct_files, extract_executed_commands


class DirectFilesTests(unittest.TestCase):
    def test_paths(self):
        cases = [
            ("python app.py data.py", ["app.py"]),
            ('python3 -u "my folder/app.py"', ["my folder/app.py"]),
            ("pip install -r a.txt -r b.txt", ["a.txt", "b.txt"]),
            ("python -m pip install --requirement config/dev.txt", ["config/dev.txt"]),
            ("pip install --requirement=dev.txt", ["dev.txt"]),
            ("pytest tests/a.py::test_a tests/b.py", ["tests/a.py", "tests/b.py"]),
            ("python -m pytest -q missing.py", ["missing.py"]),
        ]
        for command, expected in cases:
            with self.subTest(command=command):
                files = extract_direct_files([{"command": command}])
                self.assertEqual([item["path"] for item in files], expected)

    def test_no_explicit_files(self):
        commands = ["", "pip install flask", "python --version", "python -m pytest",
                    "pip install -r", 'python -c "print(1)"', "echo app.py", 'python "app.py']
        self.assertEqual(extract_direct_files([{"command": cmd} for cmd in commands]), [])

    def test_preserves_repeated_paths_and_metadata(self):
        log = ("Run python app.py\nProcess completed with exit code 0\n"
               "Run python app.py\n##[error]Process completed with exit code 1")
        commands = extract_executed_commands(log)
        files = extract_direct_files(commands)
        self.assertEqual(files, [dict(item, path="app.py") for item in commands])
        self.assertNotIn("path", commands[0])
