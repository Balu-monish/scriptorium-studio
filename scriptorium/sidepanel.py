"""Lore dock: card (follows the cursor or pinned), lore list, full form, scene cast."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDockWidget, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton, QStackedWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from scriptorium.loreform import LoreForm, portraitPixmap
from scriptorium.names import MATCHER
from scriptorium.schema import TYPES
from scriptorium.session import UNSAVED, LoreSession

KEY_ROLE = Qt.ItemDataRole.UserRole
CURSOR_DELAY_MS = 150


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
            it = QListWidgetItem(p.name if want else f"{p.name}  ·  {p.type}")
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
        lay.setContentsMargins(6, 6, 6, 6)
        head = QHBoxLayout()
        self.follow = QCheckBox("Follow cursor")
        self.follow.setChecked(True)
        self.follow.setToolTip("Show the card for the name under the cursor. Ctrl+click a name to pin it.")
        head.addWidget(self.follow)
        head.addStretch(1)
        self.pinLabel = QLabel()
        head.addWidget(self.pinLabel)
        self.unpin = QPushButton("Unpin")
        self.unpin.clicked.connect(lambda: self.pin(None))
        head.addWidget(self.unpin)
        lay.addLayout(head)
        self._label = QLabel()
        self._label.setWordWrap(True)
        lay.addWidget(self._label)

        self.form = LoreForm(self.session)
        self.card = LoreForm(self.session, compact=True)
        self.list = LoreList(self.session)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.card)
        self.stack.addWidget(self.form)
        lay.addWidget(self.stack, 1)

        lay.addWidget(QLabel("Scene cast"))
        self.cast = QListWidget()
        self.cast.setMaximumHeight(110)
        self.cast.itemClicked.connect(lambda it: self.pin(it.data(KEY_ROLE)))
        lay.addWidget(self.cast)
        self.statusLine = QLabel()
        self.statusLine.setWordWrap(True)
        lay.addWidget(self.statusLine)
        self.setWidget(body)

        self.list.pageChosen.connect(self.openFull)
        self.form.closed.connect(self._formClosed)
        self.card.closed.connect(lambda: (self.pin(None), self.stack.setCurrentWidget(self.list)))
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

    def openFull(self, key: str) -> None:
        self.form.openPage(key)
        self.stack.setCurrentWidget(self.form)

    def showCard(self, key: str) -> None:
        if self.card.key != key:
            self.card.openPage(key)
        self.stack.setCurrentWidget(self.card)

    def pin(self, key: str | None) -> None:
        self.pinned = key
        if key:
            self.showCard(key)
        self._updatePin()

    def _updatePin(self) -> None:
        page = self.session.index.pages.get(self.pinned) if self.pinned and self.session.index else None
        self.pinLabel.setText(f"📌 {page.name}" if page else "")
        self.unpin.setVisible(page is not None)

    def _formClosed(self) -> None:
        if self.card.key:
            self.card.openPage(self.card.key)
            self.stack.setCurrentWidget(self.card)
        else:
            self.stack.setCurrentWidget(self.list)

    def _projectChanged(self) -> None:
        self.pinned = None
        self.card.key = self.card.page = None
        self.form.key = self.form.page = None
        self.stack.setCurrentWidget(self.list)
        self._lastScene = None
        self._updatePin()
        self.onCursorMoved()

    def _indexChanged(self) -> None:
        if self.pinned and self.session.index and self.pinned not in self.session.index.pages:
            self.pinned = None
        if self.card.key and self.stack.currentWidget() is self.card:
            self.card.openPage(self.card.key)
        self._updatePin()
        self._lastScene = None
        self._cursorSettled()

    # Cursor: readout, follow mode, scene cast

    def onCursorMoved(self) -> None:
        cursor = self._editor.textCursor()
        block = cursor.block()
        name = MATCHER.at(block.text(), cursor.positionInBlock())
        line = f"Line {block.blockNumber() + 1}, col {cursor.positionInBlock() + 1}"
        self._label.setText(f"{line} · {name or '—'}")
        self._cursorTimer.start()

    def currentName(self) -> str | None:
        cursor = self._editor.textCursor()
        return MATCHER.at(cursor.block().text(), cursor.positionInBlock())

    def _cursorSettled(self) -> None:
        index = self.session.index
        if index is None:
            self.cast.clear()
            return
        name = self.currentName()
        key = index.byName.get(name) if name else None
        if (
            key and self.follow.isChecked() and not self.pinned
            and self.stack.currentWidget() is not self.form
        ):
            self.showCard(key)
        self._updateCast()

    def sceneRange(self) -> tuple[int, int]:
        """Block numbers of the scene around the cursor (heading to next heading)."""
        doc = self._editor.document()
        block = self._editor.textCursor().block()
        start = block
        while start.isValid() and not start.text().startswith("#"):
            prev = start.previous()
            if not prev.isValid():
                break
            start = prev
        end = block.next()
        while end.isValid() and not end.text().startswith("#"):
            end = end.next()
        last = end.blockNumber() - 1 if end.isValid() else (doc.blockCount() - 1 if doc else 0)
        return start.blockNumber(), last

    def sceneCast(self) -> list[str]:
        index = self.session.index
        doc = self._editor.document()
        if index is None or doc is None:
            return []
        first, last = self.sceneRange()
        keys: list[str] = []
        block = doc.findBlockByNumber(first)
        while block.isValid() and block.blockNumber() <= last:
            text = block.text()
            if not text.startswith(("@", "%")):
                for _, _, name in MATCHER.find(text):
                    key = index.byName.get(name)
                    if key and key not in keys:
                        keys.append(key)
            block = block.next()
        return keys

    def _updateCast(self) -> None:
        keys = self.sceneCast()
        current = [self.cast.item(i).data(KEY_ROLE) for i in range(self.cast.count())]
        if keys == current or self.session.index is None:
            return
        self.cast.clear()
        for key in keys:
            page = self.session.index.pages[key]
            it = QListWidgetItem(f"{page.name}  ·  {page.type}")
            it.setData(KEY_ROLE, key)
            self.cast.addItem(it)
