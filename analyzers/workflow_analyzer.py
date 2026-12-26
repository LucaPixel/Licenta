import re
from adapters.base import relative, tokens
from analyzers.technology_detector import command_adapter, docker_context


def extract_executed_commands(log: str) -> list[dict]:
    commands = []

    for line_number, raw_line in enumerate(log.splitlines(), start=1):
        # Eliminăm culorile ANSI și timestampurile GitHub Actions.
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw_line)
        line = re.sub(r"^\d{4}-\d{2}-\d{2}T\S+Z\s+", "", line).strip()

        # Acceptăm atât "Run ...", cât și "##[group]Run ...".
        match = re.match(r"^(?:##\[group\])?Run\s+(.+)$", line)
        if match:
            commands.append({
                "command": match.group(1),
                "status": "unknown",
                "exit_code": None,
                "line": line_number,
                "order": len(commands) + 1,
            })
            continue

        # Asociem primul cod de ieșire cu ultima comandă din logul secvențial.
        exit_match = re.fullmatch(
            r"(?:##\[error\]\s*)?Process completed with exit code (-?\d+)\.?", line
        )
        if exit_match and commands and commands[-1]["exit_code"] is None:
            exit_code = int(exit_match.group(1))
            commands[-1]["exit_code"] = exit_code
            commands[-1]["status"] = "success" if exit_code == 0 else "failed"

    return commands


def extract_direct_files(commands: list[dict], files: set[str] | None = None) -> list[dict]:
    """A2. Un singur job, cu căi relative la rădăcina repository-ului."""
    result = []
    for command in commands:
        argv = tokens(command["command"])
        if not argv:
            continue
        adapter = command_adapter(argv)
        for ref in adapter.direct(argv, files or set()):
            path = relative(ref)
            if path:
                item = {**command, "path": path}
                if adapter.name == "docker":
                    item["build_context"] = docker_context(argv)
                result.append(item)
    return result
