"""The open Studio project: index, watcher and lore edits, shared by the UI."""

from __future__ import annotations

import re
import shutil

from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from scriptorium.index import LoreIndex
from scriptorium.lore import fileNameFor, newPage
from scriptorium.project import Project, Settings, discoverProjects
from scriptorium.schema import TYPES
from scriptorium.watcher import LoreWatcher
from scriptorium.yamlio import StudioError

CHANGES_HEAD = "## Changes by book"
_CHANGE_LINE = re.compile(r"^- *([A-Za-z0-9_-]+) *: ?(.*)$")


class LoreSession(QObject):
    """Holds one project. Call flushers before anything rebuilds the index."""

    projectChanged = pyqtSignal()
    indexChanged = pyqtSignal()

    def __init__(self, settings: Settings | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = settings or Settings()
        self.project: Project | None = None
        self.index: LoreIndex | None = None
        self._watcher: LoreWatcher | None = None
        self._flushers: list[Callable[[], None]] = []

    def projects(self) -> list[Path]:
        self.settings = Settings(self.settings.path)  # pick up changes made elsewhere
        root = self.settings.projectsRoot
        return discoverProjects(root) if root else []

    def addFlusher(self, fn: Callable[[], None]) -> None:
        self._flushers.append(fn)

    def flush(self) -> None:
        for fn in self._flushers:
            fn()

    def open(self, path: Path | None) -> None:
        self.flush()
        if self._watcher:
            self._watcher.deleteLater()
        self.project = self.index = self._watcher = None
        if path is not None:
            self.project = Project(path)
            self.index = LoreIndex(self.project)
            self._watcher = LoreWatcher(self.index, parent=self, beforeRebuild=self.flush)
            self._watcher.indexChanged.connect(self.indexChanged)
        self.projectChanged.emit()

    def projectFor(self, path: Path | None) -> Path | None:
        """The Studio project containing path (e.g. a novelWriter book)."""
        if path is None:
            return None
        for p in [path, *path.parents]:
            if (p / "project.yaml").is_file():
                return p
        return None

    def rebuild(self) -> None:
        if self.index:
            self.flush()
            self.index.rebuild()
            self.indexChanged.emit()

    def _op(self, fn: Callable[[LoreIndex], object]) -> object:
        if not self.index:
            raise StudioError("No project open")
        self.flush()
        self.index.rebuild()
        try:
            return fn(self.index)
        finally:
            self.indexChanged.emit()

    def newPage(self, type_: str) -> str:
        assert self.index is not None
        label = f"New {type_}"
        name, n = label, 1
        while name in self.index.byName or (
            self.index.root / "Lore" / TYPES[type_].folder / fileNameFor(name)
        ).exists():
            n += 1
            name = f"{label} {n}"
        page = newPage(self.index.root, type_, name)
        self.rebuild()
        return page.key

    def rename(self, key: str, newName: str) -> str:
        return str(self._op(lambda ix: ix.rename(key, newName)))

    def addRelationship(self, aKey: str, bKey: str, kind: str) -> None:
        self._op(lambda ix: ix.addRelationship(aKey, bKey, kind))

    def removeRelationship(self, aKey: str, bKey: str) -> None:
        self._op(lambda ix: ix.removeRelationship(aKey, bKey))

    def importPortrait(self, key: str, source: Path) -> str:
        """Copy an image into Lore/assets and return its 'assets/..' path."""
        assert self.index is not None
        page = self.index.pages[key]
        assets = self.index.root / "Lore" / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        stem = fileNameFor(page.name)[:-3]
        target = assets / f"{stem}{source.suffix.lower()}"
        n = 1
        while target.exists() and target.resolve() != source.resolve():
            n += 1
            target = assets / f"{stem}-{n}{source.suffix.lower()}"
        if target.resolve() != source.resolve():
            shutil.copy2(source, target)
        return f"assets/{target.name}"

    def assetPath(self, value: str | None) -> Path | None:
        if not value or not self.index:
            return None
        return self.index.root / "Lore" / value


def splitBody(body: str) -> tuple[str, dict[str, str], str]:
    """Split a page body into (notes, {book id: change}, rest).

    rest keeps any lines of the Changes section that are not '- ID: text'
    and everything after the next heading, so nothing is lost.
    """
    lines = body.split("\n")
    start = next((i for i, ln in enumerate(lines) if ln.strip() == CHANGES_HEAD), None)
    if start is None:
        return body, {}, ""
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines)
    )
    changes: dict[str, str] = {}
    extra: list[str] = []
    for ln in lines[start + 1:end]:
        if m := _CHANGE_LINE.match(ln):
            changes[m.group(1)] = m.group(2)
        elif ln.strip():
            extra.append(ln)
    rest = "\n".join(extra + lines[end:]) if end < len(lines) or extra else ""
    notes = "\n".join(lines[:start]).rstrip("\n")
    return notes, changes, rest


def joinBody(notes: str, changes: dict[str, str], rest: str) -> str:
    out = notes.rstrip("\n") + "\n\n" if notes.strip() else ""
    out += CHANGES_HEAD + "\n"
    for book, text in changes.items():
        if text.strip():
            out += f"- {book}: {text.strip()}\n"
    if rest.strip():
        out += rest.strip("\n") + "\n"
    return out
