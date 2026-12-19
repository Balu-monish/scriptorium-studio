"""Connects the Studio project to novelWriter: books, names, spelling, clicks."""

from __future__ import annotations

import re

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QContextMenuEvent, QMouseEvent, QTextCursor
from PyQt6.QtWidgets import QMenu

import scriptorium.hooks as hooks

from scriptorium.books import createBook, isBookProject, spellLang
from scriptorium.grammar import GrammarService, Issue, words
from scriptorium.names import DIRECTIVE, MATCHER, POSSESSIVE, column, units
from scriptorium.session import UNSAVED, LoreSession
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

        self.grammar = GrammarService(self)
        self.grammar.focusBlock = lambda: self.editor.textCursor().blockNumber()
        hooks.GRAMMAR = self.grammar

        self._appear = QTimer(self)
        self._appear.setSingleShot(True)
        self._appear.setInterval(APPEARANCE_DELAY_MS)
        self._appear.timeout.connect(self._rescanAppearances)

        session.projectChanged.connect(self._projectChanged)
        session.indexChanged.connect(self._namesChanged)
        self.editor.spellCheckStateChanged.connect(self._spellStateChanged)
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
        self.grammar.stop()
        if hooks.GRAMMAR is self.grammar:
            hooks.GRAMMAR = None

    def _spellLanguageChanged(self, *_: object) -> None:
        self._addSpellWords()

    # Projects and books

    def selectProject(self, path: Path | None) -> None:
        current = self.session.project.path if self.session.project else None
        if path is not None:
            path = path.resolve()
        if path == current:
            return
        # The Studio tools show an unsaved Lore form first; the session then refuses to switch
        tools = getattr(getattr(self, "main", None), "toolsPanel", None)
        if tools is not None and not tools.flushLore():
            return
        if not self.session.open(path):
            self.message.emit(UNSAVED)
            return
        novel = self._novelPath()
        if novel and self.session.projectFor(novel) != path:
            self._busy = True
            try:
                if not self.main.closeProject(isYes=True):
                    return
            finally:
                self._busy = False
        self.session.open(path)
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
            self._bookOpened(created)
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
        from novelwriter import SHARED

        if self._busy:
            return
        if not SHARED.hasProject:
            # novelWriter loads the index (and says so) before it marks the project open
            QTimer.singleShot(0, self._novelProjectOpenedLater)
            return
        novel = self._novelPath()
        found = self.session.projectFor(novel)
        if found is not None and (self.session.project is None or self.session.project.path != found.resolve()):
            if not self.session.open(found.resolve()):
                self.message.emit(UNSAVED)
        self._detectBook()
        if self.bookId:
            self._bookOpened(False)
        self._addSpellWords()

    def _novelProjectOpenedLater(self) -> None:
        from novelwriter import SHARED

        if SHARED.hasProject and not self._busy:
            self._novelProjectOpened()

    def _projectChanged(self) -> None:
        self.grammar.setProject(self.session.project)
        self._namesChanged()
        self._rehighlight()

    def _rehighlight(self) -> None:
        if self.editor.docHandle:
            self.editor._qDocument.syntaxHighlighter.rehighlight()

    def _spellStateChanged(self, state: bool) -> None:
        if self.grammar.spellingByHunspell != state:
            self.grammar.spellingByHunspell = state
            self._rehighlight()

    def _bookOpened(self, created: bool) -> None:
        """Apply the project's language to the open book (W5.2)."""
        from novelwriter import SHARED

        project = self.session.project
        if project is None or not SHARED.hasProject:
            return
        data = SHARED.project.data
        lang = spellLang(project.language)
        if data.spellLang != lang:
            data.setSpellLang(lang)
            SHARED.updateSpellCheckLanguage(reload=True)
        if created:
            self.editor.toggleSpellCheck(True)
        self._spellStateChanged(data.spellCheck)

    # Names: highlighting and spelling

    def _namesChanged(self) -> None:
        index = self.session.index
        names = frozenset(index.names()) if index else frozenset()
        if names == self._names:
            MATCHER.bind(index)
            return
        self._removeSpellWords(self._names - names)
        self._names = names
        self.grammar.extraWords = self._spellForms(names)
        MATCHER.setNames(sorted(names))
        MATCHER.bind(index)
        self._rehighlight()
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
        keep = set(spell._userDict) | self._spellForms(self._names - names) | self.grammar.words()
        for word in self._spellForms(names) - keep:
            if hasattr(backend, "remove_from_session"):
                backend.remove_from_session(word)
        spell._cache.clear()

    def _addSpellWords(self) -> None:
        from novelwriter import SHARED

        if not SHARED.hasProject or not self._names:
            return
        spell = SHARED.spelling
        for word in self._spellForms(self._names) | self.grammar.words():
            spell.addWord(word, save=False)
        if self.editor.docHandle:
            self.editor.spellCheckDocument()

    def _rescanAppearances(self) -> None:
        if self.session.index:
            self.session.index.rescanAppearances()
            self.session.indexChanged.emit()

    # Ctrl+click and jumping

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        if isinstance(event, QContextMenuEvent) and obj is self.editor.viewport():
            return self._grammarMenu(event)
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
            if not DIRECTIVE.match(text):
                name = MATCHER.at(text, column(text, cursor.positionInBlock()))
                if name and name not in self.session.index.duplicates and (key := self.session.index.byName.get(name)):
                    self.pinRequested.emit(key)
                    return True
        return False

    # Grammar: menu, ignore, add word, check scene

    def hitAt(self, cursor: QTextCursor) -> tuple[str, tuple] | None:
        """(paragraph text, Harper hit) under the cursor, if any."""
        text = cursor.block().text()
        if text.startswith(("%", "@", "#")):
            return None
        offset = 2 if text.startswith("* ") else 3 if text.startswith("#. ") else 0
        body = text[offset:]
        pos = cursor.positionInBlock() - offset
        for h in self.grammar.checkNow([body])[0]:
            if h[0] <= pos < h[1] or h[0] == h[1] == pos:
                return body, (h[0] + offset, h[1] + offset, *h[2:])
        return None

    def _grammarMenu(self, event: QContextMenuEvent) -> bool:
        cursor = self.editor.cursorForPosition(event.pos())
        found = self.hitAt(cursor)
        if found is None:
            return False
        self.grammarMenu(cursor, found).exec(event.globalPos())
        return True

    def grammarMenu(self, cursor: QTextCursor, found: tuple[str, tuple]) -> QMenu:
        _, (start, end, kind, message, suggestions) = found
        blockNo = cursor.block().blockNumber()
        flagged = cursor.block().text()[start:end]
        menu = QMenu(self.editor)
        if title := menu.addAction(message):
            title.setEnabled(False)
        for sugg in suggestions[:6]:
            label = "(remove)" if sugg == "" else f"Insert “{sugg[1:]}”" if sugg.startswith("+") else sugg
            menu.addAction(label, lambda s=sugg: self.applySuggestion(blockNo, start, end, s))
        menu.addSeparator()
        menu.addAction(f"Ignore “{flagged}” (remembered for this project)",
                       lambda: self.ignore(flagged, kind, message))
        if len(words(flagged)) == 1 and words(flagged)[0][2] == flagged:
            menu.addAction(f"Add “{flagged}” to the project dictionary", lambda: self.addWord(flagged))
        return menu

    def applySuggestion(self, blockNo: int, start: int, end: int, sugg: str) -> None:
        doc = self.editor.document()
        if doc is None:
            return
        block = doc.findBlockByNumber(blockNo)
        cursor = QTextCursor(block)
        if sugg.startswith("+"):
            cursor.setPosition(block.position() + end)
            cursor.insertText(sugg[1:])
            return
        cursor.setPosition(block.position() + start)
        cursor.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(sugg)

    def ignore(self, text: str, kind: str, message: str) -> None:
        self.grammar.ignore(text, kind, message)
        self._rehighlight()

    def addWord(self, word: str) -> None:
        from novelwriter import SHARED

        self.grammar.addWord(word)
        if SHARED.hasProject:
            SHARED.spelling.addWord(word, save=False)
            if self.editor.docHandle:
                self.editor.spellCheckDocument()
        self._rehighlight()

    def checkBlocks(self, first: int, last: int) -> list[Issue]:
        """Every Harper and spelling issue in blocks first..last (W5.3)."""
        from novelwriter import SHARED

        doc = self.editor.document()
        if doc is None:
            return []
        rows: list[tuple[int, int, str]] = []
        block = doc.findBlockByNumber(first)
        while block.isValid() and block.blockNumber() <= last:
            text = block.text()
            if text.strip() and not text.startswith(("%", "@", "#")):
                offset = 2 if text.startswith("* ") else 3 if text.startswith("#. ") else 0
                rows.append((block.blockNumber(), offset, text[offset:]))
            block = block.next()
        issues: list[Issue] = []
        hunspell = SHARED.hasProject and SHARED.project.data.spellCheck
        known = self._spellForms(self._names) | self.grammar.words()
        for (n, offset, body), hits in zip(rows, self.grammar.checkNow([r[2] for r in rows])):
            found = [
                Issue(n, s + offset, e + offset, body[s:e], kind, msg, tuple(sg), "harper")
                for s, e, kind, msg, sg in hits
            ]
            if hunspell:
                for s, e, w in words(body):
                    if w not in known and not SHARED.spelling.checkWord(w):
                        found.append(Issue(
                            n, s + offset, e + offset, w, "Spelling", "Not in the dictionary",
                            tuple(SHARED.spelling.suggestWords(w)[:5]), "spelling",
                        ))
            issues += sorted(found, key=lambda i: i.start)
        return issues

    def select(self, blockNo: int, start: int, end: int) -> None:
        doc = self.editor.document()
        if doc is None:
            return
        block = doc.findBlockByNumber(blockNo)
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + start)
        cursor.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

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
            if not block.text().startswith("%") and not DIRECTIVE.match(block.text()):
                for a, b, found in MATCHER.find(block.text()):
                    if found == name:
                        cursor = QTextCursor(block)
                        start, end = units(block.text()[:a]), units(block.text()[:b])
                        cursor.setPosition(block.position() + start)
                        cursor.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
                        self.editor.setTextCursor(cursor)
                        self.editor.setFocus()
                        return
            block = block.next()
