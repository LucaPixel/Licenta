from pathlib import Path


def select_repository_context(analysis: dict, repo_path: Path, workflow: str) -> dict:
    """Coordonează analiza locală pentru un workflow cunoscut.

    Returnează error_type și selected_files (path, score, content, reasons).
    Folosește versiunea proiectului asociată rulării eșuate.
    """
    raise NotImplementedError("Integrarea selectorului")
