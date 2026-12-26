import re


ERROR_PATTERNS = {
    "dependency_error": r"\b(?:ModuleNotFoundError|ImportError)\b|No matching distribution found"
                        r"|Cannot find (?:module|package)|package [\w.]+ does not exist"
                        r"|Could not find artifact|(?:CS0246|CS0234|NU1101):",
    "test_failure": r"\bAssertionError\b|^FAILED\s+\S+::",
    "syntax_error": r"\b(?:SyntaxError|IndentationError)\b",
    "permission_error": r"Permission denied|\bPermissionError\b",
    "network_error": r"Connection refused|\bConnectionRefusedError\b",
    "docker_build_error": r"COPY failed|failed to solve:",
    "missing_file": r"(?i:file not found:|no such file or directory:|missing artifact:)",
    "environment_error": r"command not found|is not recognized as (?:an internal|the name)",
}


def analyze_log(log: str) -> dict:
    """Identifică erorile probabile și păstrează numerele originale ale liniilor."""
    lines = log.splitlines()
    errors = []
    context_indices = set()

    for index, raw_line in enumerate(lines):
        # Eliminăm culorile ANSI și timestampurile GitHub Actions pentru analiză.
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw_line)
        line = re.sub(r"^\d{4}-\d{2}-\d{2}T\S+Z\s+", "", line).strip()

        error_type = None
        for category, pattern in ERROR_PATTERNS.items():
            if re.search(pattern, line, re.IGNORECASE):
                error_type = category
                break

        if error_type is None:
            if not re.search(
                r"^(?:##\[error\]|\[ERROR\]|\[FATAL\]|ERROR\b|FATAL\b|FAILED\b)"
                r"|\bexit code [1-9]\d*\b|\b[1-9]\d* failed\b"
                r"|\b\w+(?:Error|Exception):",
                line,
                re.IGNORECASE,
            ):
                continue
            error_type = "unknown_error"

        errors.append({"line": index + 1, "type": error_type, "message": line})

        # Păstrăm trei linii de fiecare parte, fără a dubla zonele suprapuse.
        start = max(0, index - 3)
        end = min(len(lines), index + 4)
        context_indices.update(range(start, end))

    # Preferăm prima eroare specifică în locul unui mesaj generic de terminare.
    primary = next((e for e in errors if e["type"] != "unknown_error"), None)
    if primary is None and errors:
        primary = errors[0]

    context = [lines[i] for i in sorted(context_indices)]
    affected_files = []
    for line in context:
        match = re.search(r'File "([^"]+)", line \d+', line)
        if match and match[1] not in affected_files:
            affected_files.append(match[1])

    return {
        "total_lines": len(lines),
        "status": "failed" if errors else "no_error_detected",
        "error_type": primary["type"] if primary else None,
        "error_line": primary["line"] if primary else None,
        "error_message": primary["message"] if primary else None,
        "errors": errors,
        "context": context,
        "affected_files": affected_files,
    }
