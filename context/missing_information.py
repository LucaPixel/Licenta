"""B1–B5. Căutăm discrepanțe în declarații sau referințe la fișiere absente."""
from dataclasses import asdict
import json
from pathlib import Path
import posixpath
import re

from adapters.base import relative, tokens
from analyzers.repository_analyzer import scan_repository
from analyzers.technology_detector import ADAPTERS, GENERIC, docker_context
from analyzers.workflow_analyzer import extract_direct_files
from config.feature_flags import FeatureFlags


CONFIG_PATH = Path(__file__).resolve().parents[1] / "config/missing_information.json"


def load_missing_config() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    for value in [config["execution_share"], *config["weights"].values()]:
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError("Ponderile B trebuie să fie între 0 și 1.")
    return config


def _first_missing(log, config):
    for line, raw in enumerate(log.splitlines(), start=1):
        message = re.sub(r"\x1b\[[0-9;]*m", "", raw)
        for adapter in (*ADAPTERS, GENERIC):
            item = adapter.missing(message, line, config)
            if item:
                return adapter, item
    return None, None


def _workflow_roots(adapter, text, files):
    runs = re.findall(r"^\s*(?:-\s*)?run:\s*(.+)$", text, re.MULTILINE)
    for run in runs:
        for path in adapter.roots([{"command": run.strip().strip("'\"")}], files):
            if name := relative(path):
                yield name


def _file_evidence(adapter, item, before, files, read):
    """Căile inexistente rămân în raport. Clasăm doar fișiere disponibile."""
    direct = extract_direct_files(before, files)
    target = relative(item.missing_item)
    evidence = {}
    confirmed_path = False
    if adapter.name == "docker":
        for cmd in reversed(before):
            argv = tokens(cmd["command"])
            if argv and argv[0] == "docker" and "build" in argv:
                folder = docker_context(argv)
                if folder is not None and target:
                    target = relative(target, folder)
                    for path in adapter.direct(argv, files):
                        root = relative(path)
                        text = read(root) if root else None
                        if text and target in adapter.dependencies(root, text, files, folder):
                            evidence[root] = "installation_reference"
                            confirmed_path = True
                break
    elif target:
        for ref in direct:
            path = ref["path"]
            if path == target:
                confirmed_path = True
            if path in files and item.missing_item in (read(path) or ""):
                evidence[path] = "usage"
                if adapter is GENERIC:
                    confirmed_path = True
    if target in files:
        evidence[target] = "active_declaration"
    # Unele fișiere sunt generate în CI sau ignorate la scanare.
    mismatch = (target not in files) if confirmed_path and target else None
    if mismatch:
        for path in evidence:
            evidence[path] = "missing_declaration"
    return evidence, mismatch, target


def analyze_missing_information(log: str, root: Path, commands: list[dict],
                                config: dict, flags: FeatureFlags, inventory=None) -> dict:
    adapter, item = _first_missing(log, config)
    if not item:
        return {"item": None, "ranking": {}, "mismatch_detected": None}

    before = [cmd for cmd in commands if cmd.get("line", 0) < item.line]
    if inventory is None:
        inventory = scan_repository(root)
    files = {f["path"] for group in inventory.values() for f in group}
    unreadable = set()

    def read(path):
        if path in files:
            try:
                with (root / path).open("rb") as stream:
                    raw = stream.read(2_000_001)
                if len(raw) <= 2_000_000 and b"\0" not in raw:
                    return raw.decode("utf-8-sig")
            except (OSError, UnicodeError):
                pass
        unreadable.add(path)
        return None

    roots = {p for ref in adapter.roots(before, files) if (p := relative(ref))}
    active = set()
    declarations = set()
    evidence = {}
    target = None
    mismatch = None
    if item.resource_type == "file":
        active = roots
        evidence, mismatch, target = _file_evidence(adapter, item, before, files, read)
        if mismatch is True and not evidence:
            # Fără un fișier sursă care să explice lipsa, păstrăm numai indicația din log.
            mismatch = None
    else:
        # În B urmărim declarațiile active separat de originile folosite de A.
        pending = list(roots)
        while pending:
            path = pending.pop()
            if path in active:
                continue
            active.add(path)
            text = read(path)
            if text is None:
                continue
            try:
                pending.extend(p for p in adapter.includes(path, text) if p)
            except ValueError:
                unreadable.add(path)

        for path in sorted(files):
            if not (path in active or adapter.supports(path) or path.endswith((".md", ".rst"))):
                continue
            text = read(path)
            if text is None:
                continue
            try:
                if path in active and item.package:
                    reason = "declaration" if adapter.declares(path, text, item.package) else None
                else:
                    reason = adapter.evidence(path, text, item)
            except (SyntaxError, ValueError):
                unreadable.add(path)
                continue
            if reason == "declaration":
                declarations.add(path)
                reason = "active_declaration" if path in active else "alternative_declaration"
            if reason:
                evidence[path] = reason
        if active & declarations:
            mismatch = False
        elif roots and item.package and not active.intersection(unreadable):
            mismatch = True
            for path in roots:
                evidence[path] = "missing_declaration"

    for entry in inventory.get("workflow", []):
        path = entry["path"]
        if roots and roots.intersection(_workflow_roots(adapter, read(path) or "", files)):
            evidence[path] = "installation_reference"

    # B5. Flagurile controlează contribuția fiecărui tip de dovadă.
    enabled = {
        "usage": flags.use_usage_detection,
        "active_declaration": flags.use_declaration_detection,
        "alternative_declaration": flags.use_declaration_detection,
        "missing_declaration": flags.use_inconsistency_detection,
    }
    ranking = {}
    for path, reason in evidence.items():
        if enabled.get(reason, True):
            ranking[path] = {"score": config["weights"][reason], "reason": reason}
    details = asdict(item)
    if item.ecosystem == "python":
        details["module"] = item.missing_item.split(".")[0]
    return {
        "item": details, "package": item.package, "target": target,
        "active": sorted(active), "declared_in": sorted(declarations),
        "unreadable": sorted(unreadable), "mismatch_detected": mismatch,
        "ranking": dict(sorted(ranking.items(), key=lambda pair: (-pair[1]["score"], pair[0]))),
    }


def combine_rankings(a: dict, b: dict, share: float, maximum_a: float) -> dict:
    """Uniunea candidaților. A se normalizează prin maximul teoretic activ."""
    scores = {}
    for path in a.keys() | b.keys():
        score_a = a.get(path, {}).get("score", 0) / maximum_a
        score_b = b.get(path, {}).get("score", 0)
        scores[path] = share * score_a + (1 - share) * score_b
    return dict(sorted(scores.items(), key=lambda pair: (-pair[1], pair[0])))
