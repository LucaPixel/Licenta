import json
from fnmatch import fnmatchcase
from pathlib import Path


RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "rules.json"
RULES = json.loads(RULES_PATH.read_text(encoding="utf-8"))


def scan_repository(repo_path: Path) -> dict[str, list[dict]]:
    """Grupează fișierele permise după tip, cu căi relative la repository."""
    if not repo_path.exists():
        raise FileNotFoundError(f"Repository directory does not exist: {repo_path}")
    if not repo_path.is_dir():
        raise NotADirectoryError(f"Repository path is not a directory: {repo_path}")

    grouped = {category: [] for category in RULES["file_types"]}
    grouped[RULES["default_type"]] = []

    for folder, directories, filenames in repo_path.walk():
        # Modificăm lista în loc ca să evităm complet directoarele ignorate.
        directories[:] = [
            name for name in directories
            if name not in RULES["ignore_directories"]
            and not (folder / name).is_junction()
        ]

        for name in filenames:
            if any(fnmatchcase(name, pattern) for pattern in RULES["ignore_files"]):
                continue

            path = folder / name
            if path.is_symlink() or not path.is_file():
                continue

            relative = path.relative_to(repo_path).as_posix()
            category = classify_file(relative)
            grouped[category].append({
                "path": relative,
                "name": name,
                "extension": path.suffix,
                "size": path.stat().st_size,
            })

    for entries in grouped.values():
        entries.sort(key=lambda entry: entry["path"])
    return grouped


def classify_file(path: str) -> str:
    """V2. Clasifică o cale relativă folosind regulile din config/rules.json."""
    relative = Path(path).as_posix()
    name = Path(path).name
    # Ordinea contează: test_app.py se potrivește și cu *.py.
    for category, patterns in RULES["file_types"].items():
        for pattern in patterns:
            candidate = relative if "/" in pattern else name
            if fnmatchcase(candidate, pattern):
                return category
    return RULES["default_type"]
