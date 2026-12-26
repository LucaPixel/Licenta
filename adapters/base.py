"""Contractul dintre adaptoare și analizor. Toate căile sunt relative la repository."""
from dataclasses import dataclass
import posixpath
import re
import shlex
from fnmatch import fnmatchcase


def relative(path: str, folder: str = "") -> str | None:
    path = path.replace("\\", "/")
    if not path or path.startswith("/") or ":" in path or "\0" in path:
        return None
    name = posixpath.normpath(posixpath.join(folder, path))
    if name in (".", "..") or name.startswith(("/", "../")):
        return None
    return name


def tokens(command: str) -> list[str]:
    try:
        # Păstrăm separatorii Windows inclusiv în căile fără ghilimele.
        return shlex.split(command.replace("\\", "/"))
    except ValueError:
        return []


def option(args, *names):
    for i, arg in enumerate(args):
        key, sep, value = arg.partition("=")
        if key in names:
            return value if sep else next(iter(args[i+1:]), None)
    return None


@dataclass(frozen=True)
class MissingItem:
    ecosystem: str
    resource_type: str
    missing_item: str
    line: int
    package: str | None = None


class BaseAdapter:
    """Metodele opționale fără dovezi întorc liste goale sau None."""
    name = "generic"
    programs = ()
    manifests = ()
    sources = ()

    def manifest(self, path):
        return any(fnmatchcase(posixpath.basename(path), p) for p in self.manifests)

    def supports(self, path):
        return self.manifest(path) or path.endswith(self.sources)

    def direct(self, argv, files):
        return []

    def dependencies(self, path, text, files):
        return []

    def missing(self, message, line, config):
        return None

    def roots(self, commands, files):
        return []

    def includes(self, path, text):
        return []

    def declares(self, path, text, package):
        return False

    def usage(self, path, text, item):
        return False

    def evidence(self, path, text, item):
        if self.manifest(path) and item.package and self.declares(path, text, item.package):
            return "declaration"
        if path.endswith(self.sources) and self.usage(path, text, item):
            return "usage"
        if path.endswith((".md", ".rst")) and re.search(
                rf"\b{re.escape(item.missing_item)}\b", text, re.I):
            return "text_mention"
        return None
