import json
import posixpath
import re

from adapters.base import BaseAdapter, MissingItem, option, relative, tokens


def imports(text):
    return re.findall(r"""(?:\bfrom\s*|\b(?:require|import)\s*\(?\s*)['"]([^'"]+)['"]""", text)


def package_name(name):
    parts = name.split("/")
    return "/".join(parts[:2]) if name.startswith("@") else parts[0]


class NodeAdapter(BaseAdapter):
    name = "node"
    programs = ("node", "npm", "npm.cmd", "npx", "ts-node", "tsx")
    manifests = ("package.json",)
    sources = (".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs")

    def direct(self, argv, files):
        if argv[0] in ("npm", "npm.cmd"):
            prefix = option(argv, "--prefix") or ""
            return [posixpath.join(prefix, "package.json")]
        return [arg for arg in argv[1:] if arg.endswith(self.sources)][:1]

    def script_name(self, command):
        argv = tokens(command)
        for index, name in enumerate(argv):
            if name in ("run", "run-script") and index + 1 < len(argv):
                return argv[index + 1]
            if name in ("test", "start", "restart", "stop"):
                return name
        return None

    def dependencies(self, path, text, files, script_name=None):
        folder = posixpath.dirname(path)
        if self.manifest(path):
            data = json.loads(text)
            if not isinstance(data, dict) or not isinstance(data.get("scripts", {}), dict):
                raise ValueError("Invalid package.json")
            if not script_name:
                return
            scripts = data.get("scripts", {})
            script = scripts.get(script_name)
            if isinstance(script, str):
                for token in tokens(script):
                    if token.endswith(self.sources) and (child := relative(token, folder)) in files:
                        yield child
            return
        for spec in imports(text):
            if not spec.startswith("."):
                continue
            for suffix in ("", *self.sources, *("/index" + ext for ext in self.sources)):
                child = relative(spec + suffix, folder)
                if child in files:
                    yield child
                    break

    def roots(self, commands, files):
        for command in reversed(commands):
            argv = tokens(command["command"])
            if argv and argv[0] in self.programs:
                for path in self.direct(argv, files):
                    if self.manifest(path):
                        return [path]
                    folder = posixpath.dirname(path)
                    while True:
                        manifest = relative("package.json", folder)
                        if manifest in files:
                            return [manifest]
                        if not folder:
                            break
                        folder = posixpath.dirname(folder)
        return []

    def missing(self, message, line, config):
        match = re.search(r"""Cannot find (?:module|package) ['"]([^'"]+)['"]""", message, re.I)
        if match:
            spec = match[1]
            if spec.startswith((".", "/")):
                return MissingItem(self.name, "file", spec, line)
            return MissingItem(self.name, "dependency", spec, line, package_name(spec))

    def declares(self, path, text, package):
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("Invalid package.json")
        for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
            group = data.get(key, {})
            if not isinstance(group, dict):
                raise ValueError("Invalid dependency group")
            if package in group:
                return True
        return False

    def usage(self, path, text, item):
        return any(package_name(spec) == item.package for spec in imports(text))
