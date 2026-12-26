"""Citirea statică a fișierelor XML de build, fără Maven sau MSBuild instalate."""
import posixpath
import re
from xml.etree import ElementTree as ET

from adapters.base import BaseAdapter, MissingItem, option, relative, tokens


def project_xml(text):
    if "<!DOCTYPE" in text.upper():
        raise ValueError("DTD nesuportat")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError("XML invalid") from error
    for node in root.iter():
        node.tag = node.tag.split("}")[-1]
    return root


def resolve_package(name, mapping):
    # Namespace-ul și numele pachetului instalabil nu coincid întotdeauna.
    for prefix in sorted(mapping, key=len, reverse=True):
        if name == prefix or name.startswith(prefix + "."):
            return mapping[prefix]
    return None


class ProjectAdapter(BaseAdapter):
    def roots(self, commands, files):
        for command in reversed(commands):
            argv = tokens(command["command"])
            if argv and argv[0].removeprefix("./") in self.programs:
                return [p for p in self.direct(argv, files) if self.manifest(p)]
        return []

    def dependencies(self, path, text, files):
        if not self.manifest(path):
            yield from self.local_imports(text, files)
            return
        yield from self.includes(path, text)
        # Fișiere candidate pentru compilare, fără a evalua profiluri sau condiții.
        folder = posixpath.dirname(path)
        prefix = folder + "/" if folder else ""
        for source in sorted(files):
            if source.startswith(prefix) and source.endswith(self.sources):
                if self.name != "maven" or source.startswith(prefix + "src/"):
                    yield source


class MavenAdapter(ProjectAdapter):
    name = "maven"
    programs = ("mvn", "mvnw", "mvn.cmd", "mvnw.cmd")
    manifests = ("pom.xml", "*-pom.xml")
    sources = (".java",)

    def direct(self, argv, files):
        pom = option(argv, "-f", "--file") or "pom.xml"
        return [pom if pom.endswith(".xml") else posixpath.join(pom, "pom.xml")]

    def includes(self, path, text):
        root = project_xml(text)
        if root.tag != "project":
            raise ValueError("POM invalid")
        folder = posixpath.dirname(path)
        for node in root.findall("./modules/module"):
            if node.text:
                yield relative(posixpath.join(node.text.strip(), "pom.xml"), folder)
        parent = root.find("parent")
        if parent is not None:
            ref = parent.findtext("relativePath", "../pom.xml")
            if ref:
                yield relative(ref.strip(), folder)

    def local_imports(self, text, files):
        for name in re.findall(r"\bimport\s+([\w.]+)\s*;", text):
            suffix = name.replace(".", "/") + ".java"
            yield from sorted(f for f in files if f == suffix or f.endswith("/" + suffix))

    def missing(self, message, line, config):
        match = re.search(r"\bpackage\s+([\w.]+)\s+does not exist", message)
        if match:
            name = match[1]
            return MissingItem(self.name, "dependency", name, line,
                               resolve_package(name, config.get("java_packages", {})))
        match = re.search(r"Could not find artifact ([\w.-]+:[\w.-]+):", message)
        if match:
            return MissingItem(self.name, "dependency", match[1], line, match[1])

    def declares(self, path, text, package):
        root = project_xml(text)
        return any(f"{dep.findtext('groupId')}:{dep.findtext('artifactId')}" == package
                   for dep in root.findall("./dependencies/dependency"))

    def usage(self, path, text, item):
        return bool(re.search(r"\bimport\s+(?:static\s+)?" + re.escape(item.missing_item) + r"\.", text))


class DotNetAdapter(ProjectAdapter):
    name = "dotnet"
    programs = ("dotnet", "msbuild")
    manifests = ("*.csproj",)
    sources = (".cs",)

    def direct(self, argv, files):
        explicit = [p for p in argv[1:] if p.endswith((".csproj", ".sln"))]
        if explicit:
            return explicit
        projects = [f for f in files if "/" not in f and self.manifest(f)]
        return projects if len(projects) == 1 else []

    def includes(self, path, text):
        project = project_xml(text)
        if project.tag != "Project":
            raise ValueError("Proiect MSBuild invalid")
        for ref in project.iter("ProjectReference"):
            if target := ref.get("Include"):
                yield relative(target, posixpath.dirname(path))

    def dependencies(self, path, text, files):
        if path.endswith(".sln"):
            for ref in re.findall(r'"([^"]+\.csproj)"', text):
                yield relative(ref, posixpath.dirname(path))
            return
        yield from super().dependencies(path, text, files)

    def supports(self, path):
        return path.endswith(".sln") or super().supports(path)

    def local_imports(self, text, files):
        # C# poate referi clase din același namespace fără o directivă using.
        for name in sorted(set(re.findall(r"\bnew\s+(\w+)\s*\(", text))):
            yield from sorted(f for f in files if posixpath.basename(f) == name + ".cs")

    def missing(self, message, line, config):
        match = re.search(r"""CS(?:0246|0234):.*?['"]([\w.]+)['"]""", message)
        if match:
            name = match[1]
            return MissingItem(self.name, "dependency", name, line,
                               resolve_package(name, config.get("dotnet_packages", {})))
        match = re.search(r"NU1101: Unable to find package ([\w.-]+)", message)
        if match:
            name = match[1].rstrip(".")
            return MissingItem(self.name, "dependency", name, line, name)

    def declares(self, path, text, package):
        return any(node.get("Include", "").casefold() == package.casefold()
                   for node in project_xml(text).iter("PackageReference"))

    def usage(self, path, text, item):
        return bool(re.search(r"\busing\s+" + re.escape(item.missing_item) + r"(?:\.|;)", text))
