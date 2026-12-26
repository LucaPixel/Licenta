import posixpath
import re

from adapters.base import BaseAdapter, MissingItem, option, relative, tokens


class DockerAdapter(BaseAdapter):
    name = "docker"
    programs = ("docker",)
    manifests = ("Dockerfile", "Dockerfile.*", "*.Dockerfile")

    def direct(self, argv, files):
        if "build" not in argv:
            return []
        return [option(argv, "-f", "--file") or posixpath.join(argv[-1], "Dockerfile")]

    def roots(self, commands, files):
        for command in reversed(commands):
            argv = tokens(command["command"])
            if argv and argv[0] == "docker" and "build" in argv:
                return self.direct(argv, files)
        return []

    def dependencies(self, path, text, files, context=""):
        # Sursele COPY/ADD sunt relative la contextul de build.
        for line in text.splitlines():
            args = tokens(line)
            if not args or args[0].upper() not in ("COPY", "ADD") or "--from" in line:
                continue
            for src in args[1:-1]:
                if src.startswith("-") or "$" in src or "*" in src:
                    continue
                target = relative(src.strip('[],'), context)
                if target:
                    yield target

    def missing(self, message, line, config):
        match = re.search(r"""["']/?([^"']+)["']:\s*not found""", message)
        if not match:
            match = re.search(r"COPY failed:.*?(?:stat |file not found: )([^:\s]+)", message)
        if match:
            return MissingItem(self.name, "file", match[1], line)
