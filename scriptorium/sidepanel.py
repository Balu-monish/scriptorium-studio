"""Lore dock: card (follows the cursor or pinned), lore list, full form, scene cast."""

from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDockWidget, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton, QStackedWidget, QTextEdit,
    QVBoxLayout, QWidget, QToolButton, QSizePolicy,
)

from scriptorium.loreform import LoreForm, portraitPixmap
from scriptorium.names import MATCHER, DIRECTIVE, column, units
from scriptorium.schema import TYPES
from scriptorium.session import UNSAVED, LoreSession

KEY_ROLE = Qt.ItemDataRole.UserRole
CURSOR_DELAY_MS = 150


def profileLabel(index, page):
    if page.name not in index.duplicates:
        return page.name
    slug = next((s for s, value in index.matcher.lookup.items() if index.byName.get(value) == page.key), None)
    return f"{page.name} (@{slug})" if slug else f"{page.name} ({page.key})"


class LoreList(QWidget):

    pageChosen = pyqtSignal(str)

    def __init__(self, session: LoreSession, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.session = session
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.typeBox = QComboBox()
        self.typeBox.addItem("All", None)
        for t in TYPES.values():
            self.typeBox.addItem(t.folder.capitalize(), t.name)
        self.typeBox.currentIndexChanged.connect(self.refresh)
        self.newButton = QPushButton("New")
        self.newButton.clicked.connect(self._new)
        row.addWidget(self.typeBox, 1)
        row.addWidget(self.newButton)
        lay.addLayout(row)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search names and aliases")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.itemActivated.connect(self._open)
        self.list.itemClicked.connect(self._open)
        lay.addWidget(self.list, 1)
        session.indexChanged.connect(self.refresh)
        session.projectChanged.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        ix = self.session.index
        self.newButton.setEnabled(ix is not None)
        if ix is None:
            return
        want = self.typeBox.currentData()
        q = self.search.text().strip().casefold()
        pages = sorted(ix.pages.values(), key=lambda p: (p.type, p.name.casefold()))
        for p in pages:
            if want and p.type != want:
                continue
            if q and not any(q in n.casefold() for n in [p.name, *p.aliases]):
                continue
            label = profileLabel(ix, p)
            it = QListWidgetItem(label if want else f"{label}  ·  {p.type}")
            it.setData(KEY_ROLE, p.key)
            if p.aliases:
                it.setToolTip(", ".join(p.aliases))
            pix = portraitPixmap(self.session.assetPath(p.get("portrait")), 32)
            if not pix.isNull():
                it.setIcon(QIcon(pix))
            self.list.addItem(it)
        for key, err in sorted(ix.errors.items()):
            if want and f"/{TYPES[want].folder}/" not in f"/{key}":
                continue
            it = QListWidgetItem(f"⚠ {Path(key).name}")
            it.setForeground(QColor("red"))
            it.setToolTip(err)
            self.list.addItem(it)

    def _open(self, item: QListWidgetItem) -> None:
        if key := item.data(KEY_ROLE):
            self.pageChosen.emit(key)

    def _new(self) -> None:
        want = self.typeBox.currentData()
        if want:
            self.newPage(want)
            return
        menu = QMenu(self)
        for t in TYPES.values():
            menu.addAction(f"New {t.name}", lambda n=t.name: self.newPage(n))
        menu.exec(self.newButton.mapToGlobal(self.newButton.rect().bottomLeft()))

    def newPage(self, type_: str) -> str:
        key = self.session.newPage(type_)
        self.pageChosen.emit(key)
        return key


class LorePanel(QDockWidget):

    jumpRequested = pyqtSignal(str, str, str)

    def __init__(self, main: QMainWindow, editor: QTextEdit, session: LoreSession | None = None) -> None:
        super().__init__("Lore", main)
        self.setObjectName("ScriptoriumLorePanel")
        self._editor = editor
        self.session = session or LoreSession(parent=self)
        self.pinned: str | None = None
        self._lastScene: tuple[int, int] | None = None

        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(10, 7, 10, 7)
        head = QHBoxLayout()
        self.follow = QCheckBox("Follow")
        self.follow.setChecked(True)
        self.follow.setToolTip("Follow the latest mention. Browse to pause. Ctrl+click a name to pin it.")
        head.addWidget(self.follow)
        self.pinLabel = QLabel()
        self.pinLabel.setTextFormat(Qt.TextFormat.PlainText)
        self.pinLabel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        head.addWidget(self.pinLabel, 2)
        self.unpin = QPushButton("Unpin")
        self.unpin.clicked.connect(lambda: self.pin(None))
        self.browsed = None
        self.mentions = []
        self.mentionIndex = -1
        self.back = QToolButton()
        self.forward = QToolButton()
        for button, step, title in ((self.back, -1, "Previous mention"), (self.forward, 1, "Next mention")):
            button.setArrowType(Qt.ArrowType.LeftArrow if step < 0 else Qt.ArrowType.RightArrow)
            button.setAccessibleName(title)
            button.setToolTip(title)
            button.setEnabled(False)
            button.clicked.connect(lambda _, d=step: self.browse(d))
            head.addWidget(button)
        head.addWidget(self.unpin)
        self.follow.toggled.connect(self.trackingChanged)
        self.jump = QToolButton()
        self.jump.setText("Go to")
        self.jump.setToolTip("Go to mention in manuscript")
        self.jump.setAccessibleName("Go to mention")
        self.jump.clicked.connect(self.goToMention)
        head.addWidget(self.jump)
        lay.addLayout(head)
        self._label = QLabel()
        self._label.setWordWrap(True)
        lay.addWidget(self._label)
        self.resolve = QComboBox()
        self.resolve.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.resolve.setAccessibleName("Choose the intended Lore profile")
        self.resolve.activated.connect(self.bindMention)
        self.resolve.hide()
        lay.addWidget(self.resolve)
        self.unclear = None

        self.form = LoreForm(self.session)
        self.card = LoreForm(self.session, compact=True)
        self.list = LoreList(self.session)
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.card)
        self.stack.addWidget(self.form)
        lay.addWidget(self.stack, 1)

        self.castToggle = QToolButton()
        self.castToggle.setText("Scene cast")
        self.castToggle.setCheckable(True)
        self.castToggle.setChecked(True)
        self.castToggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.castToggle.setArrowType(Qt.ArrowType.DownArrow)
        self.castToggle.setAccessibleName("Show scene cast")
        castRow = QHBoxLayout()
        castRow.addWidget(self.castToggle)
        castRow.addStretch()
        self.scope = QComboBox()
        self.scope.addItems(["Scene", "Chapter"])
        self.scope.setAccessibleName("Mention scope")
        self.scope.setToolTip("Chapter includes scenes in the current document")
        self.scope.currentIndexChanged.connect(self.scopeChanged)
        castRow.addWidget(self.scope)
        lay.addLayout(castRow)
        self.cast = QListWidget()
        self.cast.setMaximumHeight(96)
        self.cast.setMinimumHeight(44)
        self.castToggle.toggled.connect(self.cast.setVisible)
        self.castToggle.toggled.connect(lambda on: self.castToggle.setArrowType(
            Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow))
        self.cast.itemClicked.connect(lambda it: self.selectMention(it.data(KEY_ROLE)))
        self.cast.itemActivated.connect(lambda it: self.selectMention(it.data(KEY_ROLE)))
        lay.addWidget(self.cast)
        self.statusLine = QLabel()
        self.statusLine.setWordWrap(True)
        lay.addWidget(self.statusLine)
        self.setWidget(body)

        self.list.pageChosen.connect(self.openFull)
        self.form.closed.connect(self._formClosed)
        self.card.closed.connect(self._closeCard)
        self.card.moreRequested.connect(self.openFull)
        for f in (self.form, self.card):
            f.status.connect(self.statusLine.setText)
            f.jumpRequested.connect(self.jumpRequested)
        self.session.projectChanged.connect(self._projectChanged)
        self.session.indexChanged.connect(self._indexChanged)

        self._cursorTimer = QTimer(self)
        self._cursorTimer.setSingleShot(True)
        self._cursorTimer.setInterval(CURSOR_DELAY_MS)
        self._cursorTimer.timeout.connect(self._cursorSettled)

        main.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        main.installEventFilter(self)
        if app := QApplication.instance():
            app.aboutToQuit.connect(self.session.flush)
        editor.cursorPositionChanged.connect(self.onCursorMoved)
        self._updatePin()
        self.onCursorMoved()
        self.stack.currentChanged.connect(lambda *_: self.updateArrows())
        editor.document().contentsChange.connect(self._documentEdited)

    def _documentEdited(self, pos, removed, added):
        if removed or added:
            self._cursorTimer.start()

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.Close and not self.session.flush():
            event.ignore()  # keep the window open until the unsaved lore edit is resolved
            self.showUnsaved()
            return True
        return False

    def showUnsaved(self) -> None:
        """Bring the form with an unsaved edit to the front."""
        for f in (self.form, self.card):
            if f.unsaved:
                self.show()
                self.raise_()
                self.stack.setCurrentWidget(f)
                self.statusLine.setText(UNSAVED)
                return

    # Card, pin and full form

    def _closeCard(self):
        self.pinned = self.browsed = None
        self._updatePin()
        self._cursorTimer.stop()
        self.stack.setCurrentWidget(self.list)

    def openFull(self, key: str) -> None:
        self.form.openPage(key)
        self.stack.setCurrentWidget(self.form)

    def showCard(self, key: str) -> None:
        if self.card.key != key:
            if self.card.page and self.card.page.dirty:
                self.card.flush()
                if self.card.page and self.card.page.dirty:
                    return
            self.card.openPage(key)
        self.stack.setCurrentWidget(self.card)

    def pin(self, key: str | None) -> None:
        if key:
            self.showCard(key)
            if self.card.key != key:
                return
        self.pinned = key
        self._updatePin()
        if key:
            self._cursorSettled()
        if not key:
            if self.browsed and self.session.index and self.browsed in self.session.index.pages:
                self.showCard(self.browsed)
            self._cursorTimer.start()

    def _updatePin(self) -> None:
        page = self.session.index.pages.get(self.pinned) if self.pinned and self.session.index else None
        self.pinLabel.setText(f"Pinned - {profileLabel(self.session.index, page)}" if page else "")
        self.pinLabel.setToolTip(f"Pinned: {page.name}" if page else "")
        self.follow.setVisible(page is None)

        self.unpin.setVisible(page is not None)
        self.cast.setToolTip("Select a profile to pin it" if page else "Select a profile to pause Follow")
        self.updateArrows()

    def _formClosed(self) -> None:
        self._cursorTimer.start()
        if self.card.key:
            self.card.openPage(self.card.key)
            self.stack.setCurrentWidget(self.card)
        else:
            self.stack.setCurrentWidget(self.list)

    def _projectChanged(self) -> None:
        self.pinned = self.browsed = None
        self.resolve.hide()
        self.unclear = None
        self.follow.blockSignals(True)
        self.follow.setChecked(True)
        self.follow.blockSignals(False)
        self.cast.clear()
        self.mentions = []
        self.mentionIndex = -1
        self.card.key = self.card.page = None
        self.form.key = self.form.page = None
        self.stack.setCurrentWidget(self.list)
        self._lastScene = None
        self._updatePin()
        self.onCursorMoved()

    def _indexChanged(self) -> None:
        self.cast.clear()
        if self.browsed and self.session.index and self.browsed not in self.session.index.pages:
            self.browsed = None
            self.follow.setChecked(True)
        if self.pinned and self.session.index and self.pinned not in self.session.index.pages:
            self.pinned = None
        if self.card.key and self.stack.currentWidget() is self.card and not (self.card.page and self.card.page.dirty):
            self.card.openPage(self.card.key)
        self._updatePin()
        self._lastScene = None
        self._cursorSettled()

    # Cursor: readout, follow mode, scene cast

    def onCursorMoved(self) -> None:
        cursor = self._editor.textCursor()
        block = cursor.block()
        name = MATCHER.at(block.text(), column(block.text(), cursor.positionInBlock()))
        line = f"Line {block.blockNumber() + 1}, col {cursor.positionInBlock() + 1}"
        self._label.setText(f"{line} · {name or '—'}")
        self._cursorTimer.start()

    def currentName(self) -> str | None:
        cursor = self._editor.textCursor()
        return MATCHER.at(cursor.block().text(), column(cursor.block().text(), cursor.positionInBlock()))

    def _cursorSettled(self) -> None:
        index = self.session.index
        if index is None:
            self.cast.clear()
            return
        cursor = self._editor.textCursor()
        hits = self.sceneMentions()
        pos, latest = next(((pos, key) for pos, key in reversed(hits) if pos <= cursor.position()), (-1, None))
        candidate = next((a for a in reversed(self.ambiguities) if pos < a[0] <= cursor.position()), None)
        if self.pinned or not self.follow.isChecked() or self.stack.currentWidget() is self.form:
            candidate = None
        self.offerChoice(candidate)
        if candidate:
            latest = None
        first = {}
        for pos, key in hits:
            first.setdefault(key, pos)
        self.mentions = [(pos, key) for key, pos in first.items()]
        selected = self.pinned or (latest if self.follow.isChecked() else self.browsed)
        self.mentionIndex = next((i for i, (_, key) in enumerate(self.mentions) if key == selected), -1)
        self.updateArrows()
        if (self.card.isAncestorOf(QApplication.focusWidget()) or
                (self.card.page and self.card.page.dirty)):
            self._updateCast()
            return
        key = self.mentions[self.mentionIndex][1] if self.mentionIndex >= 0 else None
        if (
            key and self.follow.isChecked() and not self.pinned
            and self.stack.currentWidget() is not self.form
        ):
            self.showCard(key)
        elif not key and self.follow.isChecked() and not self.pinned and self.stack.currentWidget() is self.card:
            self.stack.setCurrentWidget(self.list)
        self._updateCast()

    def offerChoice(self, candidate):
        self.unclear = candidate
        self.resolve.clear()
        if not candidate:
            self.resolve.hide()
            return
        _, _, name, _ = candidate
        index = self.session.index
        self.resolve.addItem(f"Which {name}? Choose a profile")
        for key in dict.fromkeys(index.duplicates[name]):
            page = index.pages[key]
            slug = next((s for s, value in MATCHER.lookup.items() if index.byName.get(value) == key), None)
            label = f"{page.name} ({page.type})"
            if slug:
                self.resolve.addItem(f"{label} - @{slug}", (key, slug))
            else:
                self.resolve.addItem(f"{key} - add a unique alias", (key, None))
        self.resolve.show()

    def bindMention(self, row):
        choice = self.resolve.itemData(row)
        if not choice or not self.unclear:
            return
        key, slug = choice
        if not slug:
            self.openFull(key)
            self.resolve.hide()
            return
        start, end, name, revision = self.unclear
        doc = self._editor.document()
        cursor = self._editor.textCursor()
        # Rehighlighting can change Qt's revision even when the words did not change.
        if doc.revision() != revision:
            self._cursorSettled()
            if not self.unclear or self.unclear[:3] != (start, end, name):
                return
        if (end >= doc.characterCount() or not self.session.index
                or self.session.index.byName.get(MATCHER.lookup.get(slug)) != key
                or self._editor.isReadOnly() or getattr(getattr(self._editor, "reading", None), "mode", "") == "Clean"):
            self._cursorSettled()
            return
        cursor.setPosition(start)
        cursor.setPosition(end, cursor.MoveMode.KeepAnchor)
        if cursor.selectedText().casefold() == name.casefold():
            cursor.insertText("@" + slug)
            self._editor.setFocus()
        self._cursorSettled()

    def updateArrows(self):
        active = not self.pinned and self.stack.currentWidget() is not self.form
        self.jump.setEnabled(self.mentionIndex >= 0 and self.stack.currentWidget() is self.card)
        self.back.setEnabled(active and self.mentionIndex > 0)
        self.forward.setEnabled(active and self.mentionIndex + 1 < len(self.mentions))

    def browse(self, step):
        target = self.mentionIndex + step
        if not self.pinned and 0 <= target < len(self.mentions):
            self.selectMention(self.mentions[target][1])

    def trackingChanged(self, enabled):
        self.browsed = None if enabled else self.card.key
        self._cursorSettled()

    def selectMention(self, key):
        if self.stack.currentWidget() is self.form:
            return
        if self.pinned:
            self.pin(key)
            return
        if self.session.index and key in self.session.index.pages:
            self.showCard(key)
            if self.card.key != key:
                return
            self.browsed = key
            self.follow.setChecked(False)
            self._cursorSettled()

    def goToMention(self):
        self._cursorSettled()
        if self.mentionIndex < 0:
            return
        pos, key = self.mentions[self.mentionIndex]
        if self.card.key != key or self.stack.currentWidget() is not self.card:
            return
        cursor = self._editor.textCursor()
        cursor.setPosition(pos)
        self._editor.setTextCursor(cursor)
        self._editor.setFocus()
        if hasattr(self._editor, "docHandle"):
            self._editor.ensureCursorVisible(centre=True)
        else:
            self._editor.ensureCursorVisible()

    def scopeChanged(self, chapter):
        self.castToggle.setText("Chapter cast" if chapter else "Scene cast")
        self._cursorSettled()

    def sceneRange(self) -> tuple[int, int]:
        """Block numbers of the scene around the cursor (heading to next heading)."""
        doc = self._editor.document()
        block = self._editor.textCursor().block()
        boundary = re.compile(r"^#{1,2}!? " if self.scope.currentIndex() else r"^#{1,3}!? ")
        start = block
        while start.isValid() and not boundary.match(start.text()):
            prev = start.previous()
            if not prev.isValid():
                break
            start = prev
        end = block.next()
        while end.isValid() and not boundary.match(end.text()):
            end = end.next()
        last = end.blockNumber() - 1 if end.isValid() else (doc.blockCount() - 1 if doc else 0)
        return start.blockNumber(), last

    def sceneMentions(self) -> list[tuple[int, str]]:
        index = self.session.index
        doc = self._editor.document()
        if index is None or doc is None:
            return []
        first, last = self.sceneRange()
        self.ambiguities = []
        hits = []
        block = doc.findBlockByNumber(first)
        while block.isValid() and block.blockNumber() <= last:
            text = block.text()
            if not text.startswith("%") and not DIRECTIVE.match(text):
                for start, _, name in MATCHER.find(text):
                    if name in index.duplicates:
                        pos = block.position() + units(text[:start])
                        self.ambiguities.append((pos, pos + units(name), name, doc.revision()))
                    elif key := index.byName.get(name):
                        hits.append((block.position() + units(text[:start]), key))
            block = block.next()
        return hits

    def sceneCast(self) -> list[str]:
        return list(dict.fromkeys(key for _, key in self.sceneMentions()))

    def _updateCast(self) -> None:
        keys = list(dict.fromkeys(key for _, key in self.mentions))
        current = [self.cast.item(i).data(KEY_ROLE) for i in range(self.cast.count())]
        if keys == current or self.session.index is None:
            return
        self.cast.clear()
        for key in keys:
            page = self.session.index.pages[key]
            it = QListWidgetItem(f"{profileLabel(self.session.index, page)}  ·  {page.type}")
            it.setData(KEY_ROLE, key)
            self.cast.addItem(it)
