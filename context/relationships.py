from collections import deque
from pathlib import Path
import re

from adapters.base import relative as _relative
from analyzers.repository_analyzer import scan_repository
from analyzers.technology_detector import BY_NAME, GENERIC, file_adapter
from analyzers.workflow_analyzer import extract_direct_files


def _dependencies(path, root, files, context, script):
    if path not in files:
        return []
    try:
        # Fișierele necunoscute se inspectează numai ca text, fără execuție.
        with (root / path).open("rb") as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000 or b"\x00" in raw:
            return []
        text = raw.decode("utf-8-sig")
        adapter = file_adapter(path)
        if context is not None:
            refs = BY_NAME["docker"].dependencies(path, text, files, context)
        elif adapter.name == "node" and adapter.manifest(path):
            refs = adapter.dependencies(path, text, files, script)
        else:
            refs = adapter.dependencies(path, text, files)
        children = [ref for ref in refs if ref and ref != path]
        if adapter.name == "python" and path.endswith(".txt") and not children:
            children.extend(GENERIC.dependencies(path, text, files))
        return list(dict.fromkeys(children))
    except (OSError, ValueError):
        return []


def discover_dependencies(direct_files: list[dict], repo_path: Path, files: set[str] | None = None) -> dict:
    """A3. BFS din toate referințele A2. Prima vizită dă distanța minimă.

    origins păstrează separat câte un drum minim pentru fiecare referință
    de intrare. Memorăm vecinii pentru fiecare cale și context de build.
    """
    if not direct_files:
        return {}
    if files is None:
        files = {item["path"] for group in scan_repository(repo_path).values()
                 for item in group}
    queue = deque()
    visited = set()
    result = {}
    graph = {}

    # Introducem toate sursele înainte să explorăm primul nivel.
    for index, item in enumerate(direct_files):
        source = _relative(item["path"])
        if source:
            queue.append((index, source, source, None, 0))
            visited.add((index, source))

    while queue:
        index, source, path, parent, distance = queue.popleft()
        command = direct_files[index]
        origin = {
            "source": source,
            "parent": parent,
            "distance": distance,
            "status": command.get("status", "unknown"),
            "order": command.get("order"),
        }
        if path not in result:
            result[path] = {
                **origin,
                "type": "direct" if distance == 0 else "indirect",
                "origins": [],
            }
        context = command.get("build_context") if distance == 0 else None
        script = None
        if distance == 0 and BY_NAME["node"].manifest(path):
            script = BY_NAME["node"].script_name(command.get("command", ""))
        key = (path, context, script)
        if key not in graph:
            graph[key] = _dependencies(path, repo_path, files, context, script)
        result[path]["origins"].append(origin)

        for child in graph[key]:
            if (index, child) not in visited:
                visited.add((index, child))
                queue.append((index, source, child, path, distance + 1))

    return result


def find_dependency_files(repo_path: Path, workflow: str) -> list[str]:
    """Compatibilitate cu exemplele YAML cu pași pip pe o singură linie."""
    path = _relative(workflow)
    if not path or path not in {f["path"] for group in scan_repository(repo_path).values()
                                for f in group}:
        return []
    text = (repo_path / path).read_text(encoding="utf-8-sig")
    commands = []
    for line in text.splitlines():
        match = re.match(r"\s*(?:-\s*)?run:\s*(.+)", line)
        if match:
            command = match[1].strip().strip("'\"")
            if re.match(r"(?:python3?\s+-m\s+)?pip3?\s+install\s+", command):
                commands.append({"command": command})
    return list(discover_dependencies(extract_direct_files(commands), repo_path))
