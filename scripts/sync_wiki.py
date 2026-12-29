#!/usr/bin/env python3
"""Convert the MyST documentation under docs/ into Forgejo wiki pages.

The wiki is a flat git repository: every page is a root-level ``<Name>.md``
file, ``Home.md`` is the default page and ``_Sidebar.md`` is the sidebar.
This script performs a small, predictable MyST subset translation with no
Sphinx or third-party dependency so it can run inside the wiki sync workflow.
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import posixpath
import re
import shutil
import sys
from pathlib import Path
from typing import Any

PAGE_MAP: dict[str, str] = {
    "index": "Home",
    "standard": "Standard",
    "implementation": "Implementation",
    "usage": "Usage",
    "deviations": "Deviations",
    "examples": "Examples",
    "changelog": "Changelog",
    "api/index": "API",
    "api/device": "API-Device",
    "api/core": "API-Core",
    "api/rpc": "API-Rpc",
    "api/portmapper": "API-Portmapper",
    "api/errors": "API-Errors",
}

API_MODULES = {"device", "core", "rpc", "portmapper", "errors"}

DIRECTIVE_RE = re.compile(r"^```\{([A-Za-z_]+)\}(?:\s+(.*))?$")
OPTION_RE = re.compile(r"^:([a-z-]+):\s*(.*)$")
FENCE_OPEN_RE = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,})(?P<info>.*)$")
FENCE_CLOSE_RE = re.compile(r"^[ \t]*```[ \t]*$")
INDENTED_DIRECTIVE_RE = re.compile(r"^[ \t]+```\{")
ROLE_RE = re.compile(r"\{([A-Za-z_]+)\}`([^`\n]*)`")
BRACE_RE = re.compile(r"\{([A-Za-z_]+)\}")
ANY_ROLE_RE = re.compile(r"\{[A-Za-z_]+\}")

INLINE_RST_ROLE_RE = re.compile(r":(?:class|meth|func|attr|mod):`([^`]+)`")
INLINE_LITERAL_RE = re.compile(r"``([^`]+)``")

SECTION_HEADERS = {"Args", "Attributes", "Raises", "Returns"}

AUTOCLASS_OPTIONS = {
    "members",
    "undoc-members",
    "show-inheritance",
    "exclude-members",
}


def error_at(path: Path, lineno: int, message: str) -> SystemExit:
    return SystemExit(f"{path}:{lineno}: {message}")


def resolve_docname(target: str, current_doc: str) -> str:
    target = target.strip()
    if target.startswith("/"):
        target = target[1:]
    if target.endswith(".md"):
        target = target[:-3]
    return posixpath.normpath(posixpath.join(posixpath.dirname(current_doc), target))


def parse_directive_body(raw: list[str]) -> tuple[dict[str, str], list[str]]:
    options: dict[str, str] = {}
    index = 0
    while index < len(raw):
        line = raw[index]
        match = OPTION_RE.match(line)
        if match:
            options[match.group(1)] = match.group(2).strip()
            index += 1
        elif not line.strip():
            index += 1
        else:
            break
    return options, raw[index:]


def _inline(text: str) -> str:
    def replace_role(match: re.Match[str]) -> str:
        target = match.group(1).strip().lstrip("~")
        target = target.rstrip("()")
        return f"`{target.rsplit('.', 1)[-1]}`"

    text = INLINE_RST_ROLE_RE.sub(replace_role, text)
    return INLINE_LITERAL_RE.sub(lambda m: f"`{m.group(1)}`", text)


def _render_returns(body: list[str]) -> list[str]:
    indents = [len(line) - len(line.lstrip()) for line in body if line.strip()]
    if not indents:
        return []
    base = min(indents)
    paragraphs: list[str] = []
    current: list[str] = []
    for line in body:
        stripped = line[base:].strip() if line.strip() else ""
        if stripped:
            current.append(stripped)
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    rendered: list[str] = []
    for paragraph in paragraphs:
        if rendered:
            rendered.append("")
        rendered.append(_inline(paragraph))
    return rendered


def _render_entries(body: list[str]) -> list[str]:
    nonblank = [line for line in body if line.strip()]
    if not nonblank:
        return []
    entry_indent = min(len(line) - len(line.lstrip()) for line in nonblank)
    entries: list[str] = []
    current: str | None = None
    for line in body:
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= entry_indent:
            if current is not None:
                entries.append(current)
            current = line.strip()
        elif current is None:
            current = line.strip()
        else:
            current = f"{current} {line.strip()}"
    if current is not None:
        entries.append(current)

    rendered: list[str] = []
    for entry in entries:
        name, _, description = entry.partition(":")
        name = name.strip()
        description = description.strip()
        if description:
            rendered.append(f"- `{name}`: {_inline(description)}")
        else:
            rendered.append(f"- `{name}`")
    return rendered


def doc_to_md(doc: str | None) -> str:
    if not doc:
        return ""
    lines = inspect.cleandoc(doc).splitlines()
    out: list[str] = []
    index = 0

    def is_header(position: int) -> bool:
        line = lines[position]
        return (
            bool(line)
            and line == line.strip()
            and line.endswith(":")
            and line[:-1] in SECTION_HEADERS
        )

    while index < len(lines):
        if is_header(index):
            header = lines[index][:-1]
            index += 1
            body: list[str] = []
            while index < len(lines):
                line = lines[index]
                if is_header(index) or (line.strip() and not line[0].isspace()):
                    break
                body.append(line)
                index += 1
            while body and not body[0].strip():
                body.pop(0)
            while body and not body[-1].strip():
                body.pop()
            out.append(f"**{header}:**")
            rendered = (
                _render_returns(body) if header == "Returns" else _render_entries(body)
            )
            if rendered:
                out.append("")
                out.extend(rendered)
            out.append("")
        else:
            out.append(_inline(lines[index]) if lines[index].strip() else "")
            index += 1

    compact: list[str] = []
    for line in out:
        if not line and compact and not compact[-1]:
            continue
        compact.append(line)
    while compact and not compact[-1]:
        compact.pop()
    return "\n".join(compact)


def resolve_object(name: str, path: Path, lineno: int) -> Any:
    parts = name.split(".")
    for length in range(len(parts), 0, -1):
        module_name = ".".join(parts[:length])
        try:
            obj: Any = importlib.import_module(module_name)
        except ImportError:
            continue
        for attr in parts[length:]:
            obj = getattr(obj, attr, None)
            if obj is None:
                raise error_at(
                    path, lineno, f"cannot resolve {name!r}: missing {attr!r}"
                )
        return obj
    raise error_at(path, lineno, f"cannot import {name!r}")


def format_signature(obj: Any) -> inspect.Signature:
    try:
        return inspect.signature(obj, eval_str=True)
    except Exception:
        try:
            return inspect.signature(obj)
        except (TypeError, ValueError):
            return inspect.Signature()


def function_declaration(func: Any, name: str, drop_first: bool) -> str:
    signature = format_signature(func)
    parameters = list(signature.parameters.values())
    if drop_first and parameters and parameters[0].name in ("self", "cls"):
        parameters = parameters[1:]
    signature = signature.replace(parameters=parameters)
    prefix = "async def " if inspect.iscoroutinefunction(func) else "def "
    return f"{prefix}{name}{signature}"


def render_function(func: Any, name: str, drop_first: bool) -> list[str]:
    lines = ["```python", function_declaration(func, name, drop_first), "```"]
    doc = doc_to_md(getattr(func, "__doc__", None))
    if doc:
        lines.append("")
        lines.append(doc)
    return lines


def render_class(cls: Any, options: dict[str, str]) -> list[str]:
    signature = format_signature(cls)
    parameters = inspect.Signature(signature.parameters.values())
    lines = ["```python", f"class {cls.__name__}{parameters}", "```"]

    bases = [base for base in cls.__bases__ if base is not object]
    if bases:
        rendered_bases = ", ".join(f"`{base.__name__}`" for base in bases)
        lines.extend(["", f"*Bases:* {rendered_bases}"])

    doc = doc_to_md(getattr(cls, "__doc__", None))
    if doc:
        lines.append("")
        lines.append(doc)

    excluded = {
        name for name in re.split(r"[,\s]+", options.get("exclude-members", "")) if name
    }
    for name, member in vars(cls).items():
        if name.startswith("_") or name in excluded:
            continue
        if isinstance(member, property):
            annotation = format_signature(member.fget).return_annotation
            if annotation is inspect.Signature.empty:
                declaration = f"{name}: property"
            else:
                declaration = f"{name}: {inspect.formatannotation(annotation)}"
            lines.extend(["", f"### `{name}`", "", "```python", declaration, "```"])
            doc = doc_to_md(member.__doc__ or getattr(member.fget, "__doc__", None))
        elif inspect.isfunction(member) or inspect.ismethod(member):
            lines.extend(["", f"### `{name}`", ""])
            lines.extend(render_function(member, name, drop_first=True))
            continue
        else:
            continue
        if doc:
            lines.extend(["", doc])
    return lines


class Converter:
    def __init__(
        self,
        docs_dir: Path,
        repo_root: Path,
        titles: dict[str, str],
        toctrees: dict[str, list[str]],
    ) -> None:
        self.docs_dir = docs_dir
        self.repo_root = repo_root.resolve()
        self.titles = titles
        self.toctrees = toctrees

    def resolve_doc(self, target: str, docname: str, path: Path, lineno: int) -> str:
        resolved = resolve_docname(target, docname)
        if resolved not in PAGE_MAP:
            raise error_at(path, lineno, f"unknown document target {target!r}")
        return resolved

    def rewrite_roles(self, line: str, docname: str, path: Path, lineno: int) -> str:
        result: list[str] = []
        position = 0
        length = len(line)
        while position < length:
            char = line[position]
            if char == "`":
                ticks = 1
                while position + ticks < length and line[position + ticks] == "`":
                    ticks += 1
                closing = line.find("`" * ticks, position + ticks)
                if closing == -1:
                    result.append(line[position:])
                    break
                result.append(line[position : closing + ticks])
                position = closing + ticks
            elif char == "{":
                match = ROLE_RE.match(line, position)
                if not match:
                    raise error_at(path, lineno, f"unexpected role syntax in {line!r}")
                role, target = match.group(1), match.group(2)
                if role == "doc":
                    resolved = self.resolve_doc(target, docname, path, lineno)
                    result.append(f"[{self.titles[resolved]}]({PAGE_MAP[resolved]})")
                elif role == "mod":
                    result.append(f"`{target}`")
                else:
                    raise error_at(path, lineno, f"unsupported role {{{role}}}")
                position = match.end()
            else:
                result.append(char)
                position += 1
        return "".join(result)

    def handle_directive(
        self,
        name: str,
        argument: str,
        options: dict[str, str],
        body: list[str],
        docname: str,
        path: Path,
        lineno: int,
    ) -> list[str]:
        if name == "toctree":
            entries: list[str] = []
            rendered: list[str] = []
            for entry in body:
                entry = entry.strip()
                if not entry:
                    continue
                resolved = self.resolve_doc(entry, docname, path, lineno)
                entries.append(resolved)
                rendered.append(f"- [{self.titles[resolved]}]({PAGE_MAP[resolved]})")
            self.toctrees[docname] = entries
            return rendered

        if name == "literalinclude":
            if not argument:
                raise error_at(path, lineno, "literalinclude needs a path")
            if set(options) - {"language"}:
                unknown = ", ".join(sorted(set(options) - {"language"}))
                raise error_at(
                    path, lineno, f"unsupported literalinclude options: {unknown}"
                )
            target = (path.parent / argument.strip("\"'")).resolve()
            if not target.is_relative_to(self.repo_root):
                raise error_at(
                    path, lineno, f"literalinclude escapes repository: {argument}"
                )
            if not target.is_file():
                raise error_at(path, lineno, f"literalinclude missing file: {argument}")
            language = options.get("language", "text")
            content = target.read_text(encoding="utf-8").splitlines()
            return [f"```{language}", *content, "```"]

        if name == "autoclass":
            if not argument:
                raise error_at(path, lineno, "autoclass needs a target")
            unknown = set(options) - AUTOCLASS_OPTIONS
            if unknown:
                raise error_at(
                    path,
                    lineno,
                    f"unsupported autoclass options: {', '.join(sorted(unknown))}",
                )
            obj = resolve_object(argument, path, lineno)
            if not inspect.isclass(obj):
                raise error_at(path, lineno, f"{argument} is not a class")
            return render_class(obj, options)

        if name == "autofunction":
            if not argument:
                raise error_at(path, lineno, "autofunction needs a target")
            if options:
                raise error_at(
                    path,
                    lineno,
                    f"unsupported autofunction options: {', '.join(sorted(options))}",
                )
            obj = resolve_object(argument, path, lineno)
            if not callable(obj):
                raise error_at(path, lineno, f"{argument} is not callable")
            func_name = argument.rsplit(".", 1)[-1]
            return render_function(obj, func_name, drop_first=False)

        if name == "autodata":
            if not argument:
                raise error_at(path, lineno, "autodata needs a target")
            if options:
                raise error_at(
                    path,
                    lineno,
                    f"unsupported autodata options: {', '.join(sorted(options))}",
                )
            obj = resolve_object(argument, path, lineno)
            attr = argument.rsplit(".", 1)[-1]
            return ["```python", f"{attr} = {obj!r}", "```"]

        if name == "autosummary":
            if set(options) - {"nosignatures"}:
                unknown = ", ".join(sorted(set(options) - {"nosignatures"}))
                raise error_at(
                    path, lineno, f"unsupported autosummary options: {unknown}"
                )
            rendered: list[str] = []
            for entry in body:
                entry = entry.strip()
                if not entry:
                    continue
                parts = entry.split(".")
                display = parts[-1]
                target_doc = "api/index"
                if (
                    len(parts) >= 4
                    and parts[:2] == ["scietex", "vxi11"]
                    and parts[2] in API_MODULES
                ):
                    candidate = f"api/{parts[2]}"
                    if candidate in PAGE_MAP:
                        target_doc = candidate
                rendered.append(f"- [{display}]({PAGE_MAP[target_doc]})")
            return rendered

        raise error_at(path, lineno, f"unsupported directive {{{name}}}")

    def convert(self, docname: str, text: str) -> str:
        path = self.docs_dir / f"{docname}.md"
        lines = text.splitlines()
        out: list[str] = []
        in_fence = False
        index = 0
        while index < len(lines):
            line = lines[index]
            lineno = index + 1
            if in_fence:
                out.append(line)
                if FENCE_CLOSE_RE.match(line):
                    in_fence = False
                index += 1
                continue

            if INDENTED_DIRECTIVE_RE.match(line):
                raise error_at(path, lineno, "directive must start at column 0")

            directive = DIRECTIVE_RE.match(line)
            if directive:
                name = directive.group(1)
                argument = (directive.group(2) or "").strip()
                index += 1
                raw: list[str] = []
                while index < len(lines) and not FENCE_CLOSE_RE.match(lines[index]):
                    raw.append(lines[index])
                    index += 1
                if index >= len(lines):
                    raise error_at(path, lineno, f"unterminated {{{name}}} directive")
                index += 1
                options, body = parse_directive_body(raw)
                out.extend(
                    self.handle_directive(
                        name,
                        argument,
                        options,
                        body,
                        docname,
                        path,
                        lineno,
                    )
                )
                continue

            if FENCE_OPEN_RE.match(line) and line.lstrip().startswith("```"):
                out.append(line)
                in_fence = True
                index += 1
                continue

            out.append(self.rewrite_roles(line, docname, path, lineno))
            index += 1

        return "\n".join(out) + "\n"


def validate_page(page_name: str, text: str, source: Path) -> None:
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.startswith("```{"):
            raise error_at(source, lineno, f"unconverted directive in {page_name}")
        if not in_fence:
            if line.lstrip().startswith("```"):
                in_fence = True
                continue
            if ANY_ROLE_RE.search(line):
                raise error_at(source, lineno, f"unconverted role in {page_name}")
        elif FENCE_CLOSE_RE.match(line):
            in_fence = False


def build_sidebar(titles: dict[str, str], toctrees: dict[str, list[str]]) -> str:
    lines = ["- [Home](Home)"]

    def walk(docname: str, indent: int, seen: set[str]) -> None:
        for child in toctrees.get(docname, []):
            if child in seen:
                continue
            seen.add(child)
            lines.append(" " * indent + f"- [{titles[child]}]({PAGE_MAP[child]})")
            walk(child, indent + 2, seen)

    walk("index", 0, {"index"})
    return "\n".join(lines) + "\n"


def first_heading(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    raise SystemExit(f"{path}: no level-1 heading found")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs-dir", default="docs")
    parser.add_argument("--src-dir", default="src")
    parser.add_argument("--out", default="build/wiki")
    args = parser.parse_args(argv)

    docs_dir = Path(args.docs_dir)
    src_dir = Path(args.src_dir).resolve()
    out_dir = Path(args.out)
    repo_root = Path(__file__).resolve().parents[1]

    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    titles: dict[str, str] = {}
    sources: dict[str, str] = {}
    for docname in PAGE_MAP:
        path = docs_dir / f"{docname}.md"
        if not path.is_file():
            raise SystemExit(f"{path}: missing documentation source")
        titles[docname] = first_heading(path)
        sources[docname] = path.read_text(encoding="utf-8")

    toctrees: dict[str, list[str]] = {}
    converter = Converter(docs_dir, repo_root, titles, toctrees)
    pages: dict[str, str] = {}
    for docname, page_name in PAGE_MAP.items():
        text = converter.convert(docname, sources[docname])
        validate_page(page_name, text, docs_dir / f"{docname}.md")
        pages[page_name] = text

    pages["_Sidebar"] = build_sidebar(titles, toctrees)

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    for page_name, text in pages.items():
        with open(
            out_dir / f"{page_name}.md", "w", encoding="utf-8", newline="\n"
        ) as fh:
            fh.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
