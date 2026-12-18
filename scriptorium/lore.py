"""Lore pages: Markdown with YAML front matter, round-tripped unchanged."""

from __future__ import annotations

import re

from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap, CommentedSeq

from scriptorium.schema import BODY_TEMPLATE, TYPES
from scriptorium.yamlio import (
    StudioError, dumpYaml, joinFrontMatter, loadYaml, nullWordOf, readText, splitFrontMatter, writeText,
)

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def fileNameFor(name: str) -> str:
    clean = _BAD_CHARS.sub("", name).strip(" .")
    if not clean:
        raise StudioError(f"Name {name!r} cannot be used as a file name")
    return f"{clean}.md"


class LorePage:
    """One lore file. Saving an unchanged page rewrites nothing."""

    def __init__(self, path: Path, root: Path) -> None:
        self.path = path
        self.root = root
        self._raw, self._nl = readText(path)
        where = str(path)
        self._prefix, head, self._body = splitFrontMatter(self._raw, where)
        data = loadYaml(head, where)
        if not isinstance(data, CommentedMap):
            raise StudioError(f"{where}: front matter must be a mapping of fields")
        if data.get("type") not in TYPES:
            raise StudioError(f"{where}: unknown or missing type {data.get('type')!r}")
        if not data.get("name"):
            raise StudioError(f"{where}: missing name")
        for field in ("aliases", "relationships"):
            if data.get(field) is not None and not isinstance(data[field], list):
                raise StudioError(f"{where}: {field} must be a list, e.g. {field}: [a, b]")
        self.data = data
        self._null = nullWordOf(head)
        self._dirty = False

    @property
    def key(self) -> str:
        return self.path.relative_to(self.root).as_posix()

    @property
    def type(self) -> str:
        return str(self.data["type"])

    @property
    def name(self) -> str:
        return str(self.data["name"])

    @property
    def aliases(self) -> list[str]:
        return [str(a) for a in (self.data.get("aliases") or []) if a]

    @property
    def body(self) -> str:
        return self._body

    @body.setter
    def body(self, text: str) -> None:
        if text != self._body:
            self._body = text
            self._dirty = True

    @property
    def dirty(self) -> bool:
        return self._dirty

    def get(self, field: str, default: Any = None) -> Any:
        return self.data.get(field, default)

    def set(self, field: str, value: Any) -> None:
        if self.data.get(field) != value or field not in self.data:
            self.data[field] = value
            self._dirty = True

    def touch(self) -> None:
        """Mark changed after editing a nested value in place."""
        self._dirty = True

    def text(self) -> str:
        if not self._dirty:
            return self._raw
        return joinFrontMatter(self._prefix, dumpYaml(self.data, self._null), self._body)

    def save(self, path: Path | None = None, force: bool = False) -> None:
        """Write if changed. Refuses if the file changed on disk since loading,
        unless force is set.
        """
        target = path or self.path
        if not self._dirty and target == self.path:
            return
        if self.path.exists() and not force:
            current, _ = readText(self.path)
            if current != self._raw:
                raise StudioError(f"{self.path}: changed on disk since it was loaded; not saving")
        text = self.text()
        writeText(target, text, self._nl, self.root)
        self.path = target
        self._raw = text
        self._dirty = False


def newPage(root: Path, type_: str, name: str) -> LorePage:
    """Create a new page from the schema and return it loaded."""
    if type_ not in TYPES:
        raise StudioError(f"Unknown lore type {type_!r}")
    lt = TYPES[type_]
    path = root / "Lore" / lt.folder / fileNameFor(name)
    if path.exists():
        raise StudioError(f"{path} already exists")
    data = CommentedMap()
    for f in lt.fields:
        if f in lt.lists:
            seq = CommentedSeq()
            if f == "aliases":
                seq.fa.set_flow_style()
            data[f] = seq
        else:
            data[f] = None
    data["type"] = type_
    data["name"] = name
    path.parent.mkdir(parents=True, exist_ok=True)
    writeText(path, joinFrontMatter("", dumpYaml(data), BODY_TEMPLATE), "\n", root)
    return LorePage(path, root)
