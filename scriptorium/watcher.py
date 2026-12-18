"""Rebuild a LoreIndex when lore files change on disk."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QFileSystemWatcher, QObject, QTimer, pyqtSignal

from scriptorium.index import LoreIndex
from scriptorium.schema import TYPES


class LoreWatcher(QObject):

    indexChanged = pyqtSignal()

    def __init__(
        self, index: LoreIndex, delayMs: int = 300, parent: QObject | None = None,
        beforeRebuild: Callable[[], object] | None = None,
    ) -> None:
        super().__init__(parent)
        self.index = index
        self._before = beforeRebuild
        self._fs = QFileSystemWatcher(self)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delayMs)
        self._timer.timeout.connect(self._rebuild)
        self._fs.directoryChanged.connect(self._timer.start)
        self._fs.fileChanged.connect(self._timer.start)
        self._watch()

    def _watch(self) -> None:
        lore = self.index.root / "Lore"
        paths = [lore] + [lore / t.folder for t in TYPES.values()]
        paths += [p for d in paths[1:] if d.is_dir() for p in d.glob("*.md")]
        wanted = {str(p) for p in paths if p.exists()}
        current = set(self._fs.files()) | set(self._fs.directories())
        if gone := current - wanted:
            self._fs.removePaths(list(gone))
        if new := wanted - current:
            self._fs.addPaths(list(new))

    def _rebuild(self) -> None:
        if self._before:
            self._before()
        self.index.rebuild()
        self._watch()
        self.indexChanged.emit()
