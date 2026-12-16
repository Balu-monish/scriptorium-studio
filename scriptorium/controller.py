"""Connects the Studio project to novelWriter: books, names, spelling, clicks."""

from __future__ import annotations

import re

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QMouseEvent, QTextCursor

from scriptorium.books import createBook, isBookProject, spellLang
from scriptorium.names import MATCHER, POSSESSIVE
from scriptorium.session import LoreSession
from scriptorium.yamlio import StudioError

if TYPE_CHECKING:
    from novelwriter.guimain import GuiMain

APPEARANCE_DELAY_MS = 3000
_WORD = re.compile(r"[\w'’-]+")


class StudioController(QObject):

    bookChanged = pyqtSignal()
    pinRequested = pyqtSignal(str)
    message = pyqtSignal(str)

    def __init__(self, main: GuiMain, session: LoreSession) -> None:
        super().__init__(main)
        from novelwriter import SHARED

        self.main = main
        self.editor = main.docEditor
        self.session = session
        self.bookId: str | None = None
        self._names: frozenset[str] = frozenset()
        self._busy = False

        self._appear = QTimer(self)
        self._appear.setSingleShot(True)
        self._appear.setInterval(APPEARANCE_DELAY_MS)
        self._appear.timeout.connect(self._rescanAppearances)

        session.projectChanged.connect(self._namesChanged)
        session.indexChanged.connect(self._namesChanged)
        SHARED.indexAvailable.connect(self._novelProjectOpened)
        SHARED.spellLanguageChanged.connect(self._spellLanguageChanged)
        self.editor.docTextChanged.connect(lambda *_: self._appear.start())
        if viewport := self.editor.viewport():
            viewport.installEventFilter(self)
        main.installEventFilter(self)
        MATCHER.setNames([])

    def _detach(self) -> None:
        """Stop listening to novelWriter's global signals once the window closes."""
        from novelwriter import SHARED

        for signal, slot in (
            (SHARED.indexAvailable, self._novelProjectOpened),
            (SHARED.spellLanguageChanged, self._spellLanguageChanged),
        ):
            try:
                signal.disconnect(slot)
            except TypeError:
                pass
        self._appear.stop()

    def _spellLanguageChanged(self, *_: object) -> None:
        self._addSpellWords()

    # Projects and books

    def selectProject(self, path: Path | None) -> None:
        current = self.session.project.path if self.session.project else None
        if path is not None:
            path = path.resolve()
        if path == current:
            return
        self.session.open(path)
        novel = self._novelPath()
        if novel and self.session.projectFor(novel) != path:
            self._busy = True
            try:
                self.main.closeProject(isYes=True)
            finally:
                self._busy = False
        self._detectBook()

    def selectBook(self, bookId: str | None) -> bool:
        project = self.session.project
        if project is None or bookId is None or bookId == self.bookId:
            return False
        try:
            folder = project.bookFolder(bookId)
            created = not isBookProject(folder)
            if created:
                folder = createBook(project, bookId)
        except StudioError as e:
            self.message.emit(str(e))
            return False
        self._busy = True
        try:
            ok = self.main.openProject(folder)
        finally:
            self._busy = False
        if ok:
            from novelwriter import SHARED

            if created:
                SHARED.project.data.setSpellLang(spellLang(project.language))
                SHARED.updateSpellCheckLanguage(reload=True)
            self.bookId = bookId
            self._addSpellWords()
            self.bookChanged.emit()
        return ok

    def _novelPath(self) -> Path | None:
        from novelwriter import SHARED

        if not SHARED.hasProject:
            return None
        path = SHARED.project.storage.storagePath
        return Path(path).resolve() if path else None

    def _detectBook(self) -> None:
        old = self.bookId
        self.bookId = None
        novel = self._novelPath()
        project = self.session.project
        if novel and project:
            for b in project.books:
                folder = project.bookFolder(str(b["id"]))
                if folder and folder.resolve() == novel:
                    self.bookId = str(b["id"])
        if self.bookId != old:
            self.bookChanged.emit()

    def _novelProjectOpened(self) -> None:
        if self._busy:
            return
        novel = self._novelPath()
        found = self.session.projectFor(novel)
        if found is not None and (self.session.project is None or self.session.project.path != found.resolve()):
            self.session.open(found.resolve())
        self._detectBook()
        self._addSpellWords()

    # Names: highlighting and spelling

    def _namesChanged(self) -> None:
        index = self.session.index
        names = frozenset(index.names()) if index else frozenset()
        if names == self._names:
            return
        self._removeSpellWords(self._names - names)
        self._names = names
        MATCHER.setNames(sorted(names))
        if self.editor.docHandle:
            self.editor._qDocument.syntaxHighlighter.rehighlight()
        self._addSpellWords()

    @staticmethod
    def _spellForms(names: frozenset[str]) -> set[str]:
        out = set()
        for name in names:
            for word in _WORD.findall(name):
                out.add(word)
                out.update(word + p for p in POSSESSIVE)
        return out

    def _removeSpellWords(self, names: frozenset[str]) -> None:
        """Forget names of a closed project. Enchant keeps session words across
        dictionary reloads, so they are removed one by one (private novelWriter API).
        """
        from novelwriter import SHARED

        if not names or SHARED._spelling is None:
            return
        spell = SHARED.spelling
        backend = getattr(spell, "_enchant", None)
        keep = set(spell._userDict) | self._spellForms(self._names - names)
        for word in self._spellForms(names) - keep:
            if hasattr(backend, "remove_from_session"):
                backend.remove_from_session(word)
        spell._cache.clear()

    def _addSpellWords(self) -> None:
        from novelwriter import SHARED

        if not SHARED.hasProject or not self._names:
            return
        spell = SHARED.spelling
        for word in self._spellForms(self._names):
            spell.addWord(word, save=False)
        if self.editor.docHandle:
            self.editor.spellCheckDocument()

    def _rescanAppearances(self) -> None:
        if self.session.index:
            self.session.index.rescanAppearances()
            self.session.indexChanged.emit()

    # Ctrl+click and jumping

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        if obj is self.main and event is not None and event.type() == QEvent.Type.Close:
            # novelWriter may refuse the close; detach only if it went through
            QTimer.singleShot(0, lambda: None if self.main.isVisible() else self._detach())
            return False
        if (
            isinstance(event, QMouseEvent)
            and event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
            and self.session.index is not None
        ):
            cursor = self.editor.cursorForPosition(event.position().toPoint())
            text = cursor.block().text()
            if not text.startswith("@"):
                name = MATCHER.at(text, cursor.positionInBlock())
                if name and (key := self.session.index.byName.get(name)):
                    self.pinRequested.emit(key)
                    return True
        return False

    def jumpTo(self, bookId: str, handle: str, name: str) -> None:
        if bookId != self.bookId and not self.selectBook(bookId):
            return
        if not self.main.docPanes.openDocument(handle):
            self.message.emit(f"Could not open document {handle}")
            return
        doc = self.editor.document()
        if doc is None:
            return
        block = doc.begin()
        while block.isValid():
            if not block.text().startswith(("@", "%")):
                for start, end, found in MATCHER.find(block.text()):
                    if found == name:
                        cursor = QTextCursor(block)
                        cursor.setPosition(block.position() + start)
                        cursor.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
                        self.editor.setTextCursor(cursor)
                        self.editor.setFocus()
                        return
            block = block.next()
