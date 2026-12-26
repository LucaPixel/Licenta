from pathlib import Path


def extract_relevant_content(path: Path, source_line: int, radius: int = 3) -> dict:
    """V4. Returnează start_line, end_line și content fără newline final.

    Liniile din fișier sunt numerotate de la 1, cu ambele capete incluse.
    source_line provine din traceback, nu din poziția mesajului în log.
    """
    raise NotImplementedError("V4: extragerea contextului")
