"""Registrul comun pentru A și B. Un repository poate avea mai multe ecosisteme."""
import posixpath

from adapters.base import relative, tokens
from adapters.docker import DockerAdapter
from adapters.generic import GenericAdapter
from adapters.node import NodeAdapter
from adapters.projects import DotNetAdapter, MavenAdapter
from adapters.python import PythonAdapter

GENERIC = GenericAdapter()
ADAPTERS = (PythonAdapter(), MavenAdapter(), DotNetAdapter(), NodeAdapter(), DockerAdapter())
BY_NAME = {a.name: a for a in (*ADAPTERS, GENERIC)}


def command_adapter(argv):
    program = argv[0].removeprefix("./") if argv else ""
    return next((a for a in ADAPTERS if program in a.programs), GENERIC)


def file_adapter(path):
    if path.endswith((".txt", ".in")):
        return BY_NAME["python"]
    return next((a for a in ADAPTERS if a.supports(path)), GENERIC)


def detect_technologies(files, commands):
    found = {a.name for a in ADAPTERS if any(a.supports(path) for path in files)}
    for command in commands:
        adapter = command_adapter(tokens(command["command"]))
        if adapter is not GENERIC:
            found.add(adapter.name)
    return sorted(found) or [GENERIC.name]


def docker_context(argv):
    folder = posixpath.normpath(argv[-1])
    return "" if folder == "." else relative(folder)
