"""B1–B3: extragem modulul lipsă și indicii din fișierele eligibile."""
import ast
from pathlib import Path
import re
import tomllib



def extract_missing_item(analysis: dict) -> dict | None:
    """Compatibilitate cu primul analizor de importuri Python."""
    from adapters.python import PythonAdapter
    for error in analysis["errors"]:
        item = PythonAdapter().missing(error["message"], error["line"], {"module_packages": {}})
        if item:
            return {"missing_item": item.missing_item, "module": item.package, "line": item.line}
    return None


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def declares_package(path: str, text: str, package: str) -> bool:
    """Recunoaște declarații uzuale, inclusiv versiuni și extras."""
    if Path(path).name == "pyproject.toml":
        project = tomllib.loads(text).get("project", {})
        lines = project.get("dependencies", []) if isinstance(project, dict) else []
    else:
        lines = text.splitlines()
    for line in lines:
        match = re.match(r"^\s*([\w.-]+)(?=\s|$|[\[<>=!~;@])", line)
        if match and _canonical(match[1]) == _canonical(package):
            return True
    return False


def imports_module(text: str, module: str) -> bool:
    """Caută importuri absolute fără să execute fișierul."""
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == module for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            if node.module.split(".")[0] == module:
                return True
    return False
