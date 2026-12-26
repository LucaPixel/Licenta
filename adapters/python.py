import ast
from pathlib import PurePosixPath
import posixpath
import re
import shlex

from adapters.base import BaseAdapter, MissingItem, relative, tokens
from analyzers.missing_item_analyzer import declares_package, imports_module


def _command_paths(tokens: list[str]) -> list[str]:
    """Recunoaște argumentele de tip fișier dintr-o singură comandă."""
    if not tokens:
        return []

    program, *args = tokens
    if program in ("python", "python3"):
        while args and args[0] in ("-u", "-B", "-O", "-OO", "-E", "-I", "-s", "-S"):
            args = args[1:]

        if args[:1] == ["-m"] and len(args) >= 2:
            # python -m pip și python -m pytest au aceleași argumente ca pip și pytest.
            program, args = args[1], args[2:]
        elif args and not args[0].startswith("-") and args[0].endswith(".py"):
            return [args[0]]
        else:
            return []

    paths = []
    if program in ("pip", "pip3") and args[:1] == ["install"]:
        for index, arg in enumerate(args[1:], start=1):
            if arg.startswith("-r") and len(arg) > 2:
                paths.append(arg[2:])
            elif arg in ("-r", "--requirement") and index + 1 < len(args):
                path = args[index + 1]
                if path and not path.startswith("-"):
                    paths.append(path)
            elif arg.startswith("--requirement="):
                path = arg.split("=", 1)[1]
                if path:
                    paths.append(path)

    elif program == "pytest":
        for arg in args:
            # tests/test_app.py::test_login devine tests/test_app.py.
            path = arg.split("::", 1)[0]
            if not path.startswith("-") and path.endswith(".py"):
                paths.append(path)

    return paths


def _requirements(path: str, text: str):
    """Rezolvă fiecare includere față de fișierul care o declară."""
    for line in text.splitlines():
        try:
            args = shlex.split(line, comments=True)
        except ValueError:
            continue
        if not args:
            continue
        if args[0] in ("-r", "--requirement") and len(args) > 1:
            target = args[1]
        elif args[0].startswith("--requirement="):
            target = args[0].split("=", 1)[1]
        elif args[0].startswith("-r") and len(args[0]) > 2:
            target = args[0][2:]
        else:
            continue
        if target and not target.startswith("-"):
            child = relative(target, posixpath.dirname(path))
            if child:
                yield child


def _python_imports(path: str, text: str, files: set[str]):
    """Caută module locale, fără a importa sau executa codul proiectului."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return

    directory = PurePosixPath(path).parent
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue

        roots = [directory, PurePosixPath("."), PurePosixPath("src")]
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        else:
            if node.level:
                if node.level > len(directory.parts):
                    continue
                roots = [directory.parents[node.level - 2] if node.level > 1 else directory]
            # „from pkg import util” poate indica și pkg/util.py.
            prefix = node.module or ""
            modules = [prefix] if prefix else []
            modules.extend(
                f"{prefix}.{item.name}" if prefix else item.name
                for item in node.names if item.name != "*"
            )

        for module in modules:
            for root in roots:
                base = (root / module.replace(".", "/")).as_posix()
                candidates = [base + "/__init__.py", base + ".py"]
                match = next((name for name in candidates if name in files), None)
                if match:
                    if match != path:
                        yield match
                    break


class PythonAdapter(BaseAdapter):
    name = "python"
    programs = ("python", "python3", "pip", "pip3", "pytest")
    manifests = ("requirements*.txt", "requirements*.in", "pyproject.toml")
    sources = (".py",)

    def direct(self, argv, files):
        return _command_paths(argv)

    def dependencies(self, path, text, files):
        if path.endswith(".py"):
            return _python_imports(path, text, files)
        return self.includes(path, text)

    def includes(self, path, text):
        return _requirements(path, text)

    def missing(self, message, line, config):
        match = re.search(r"""ModuleNotFoundError:\s*No module named ['"]([\w.]+)['"]""", message)
        if match:
            name = match[1].split(".")[0]
            package = config["module_packages"].get(name, name)
            return MissingItem(self.name, "dependency", match[1], line, package)

    def roots(self, commands, files):
        for command in commands:
            args = tokens(command["command"])
            if command.get("status") != "failed" and re.match(
                    r"^(?:python3?\s+-m\s+)?pip3?\s+install\s+", command["command"]):
                yield from self.direct(args, files)

    def declares(self, path, text, package):
        return declares_package(path, text, package)

    def usage(self, path, text, item):
        return imports_module(text, item.missing_item.split(".")[0])
