"""Referințe textuale candidate. Nu rulăm comenzile sau scripturile analizate."""
import posixpath
import re

from adapters.base import BaseAdapter, MissingItem, relative


class GenericAdapter(BaseAdapter):
    def direct(self, argv, files):
        if argv[0] in ("echo", "printf"):
            return []
        for arg in argv:
            value = arg.split("=", 1)[-1]
            path = relative(value)
            if path and (path in files or (not files and "/" in value)):
                yield path

    def dependencies(self, path, text, files):
        for ref in re.findall(r"""[\w./\\-]+\.[\w-]+""", text):
            for folder in (posixpath.dirname(path), ""):
                target = relative(ref, folder)
                if target != path and target in files:
                    yield target
                    break

    def missing(self, message, line, config):
        match = re.search(
            r"""(?:file not found|no such file or directory|missing (?:file|artifact|configuration))"""
            r"""[: ]+['"]?([\w./\\-]+)""", message, re.I)
        if match:
            return MissingItem(self.name, "file", match[1], line)
