"""Lore dock: project picker, lore list, form editor, cursor readout."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDockWidget, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QPushButton, QStackedWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from scriptorium.loreform import LoreForm, portraitPixmap
from scriptorium.names import MATCHER
from scriptorium.schema import TYPES
from scriptorium.session import LoreSession

KEY_ROLE = Qt.ItemDataRole.UserRole


class LoreList(QWidget):

    def __init__(self, session: LoreSession, form: LoreForm, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.session = session
        self.form = form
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
            self.form.openPage(key)

    def _new(self) -> None:
        want = self.typeBox.currentData()
        if want:
            self.newPage(want)
            return
        menu = QMenu(self)
        for t in TYPES.values():
            menu.addAction(f"New {t.name}", lambda n=t.name: self.newPage(n))
        menu.exec(self.newButton.mapToGlobal(self.newButton.rect().bottomLeft()))

    def newPage(self, type_: str) -> None:
        key = self.session.newPage(type_)
        self.form.openPage(key)
        name = self.form.fields["name"]
        assert isinstance(name, QLineEdit)
        name.setFocus()
        name.selectAll()


class LorePanel(QDockWidget):

    def __init__(self, main: QMainWindow, editor: QTextEdit, session: LoreSession | None = None) -> None:
        super().__init__("Lore", main)
        self.setObjectName("ScriptoriumLorePanel")
        self._editor = editor
        self.session = session or LoreSession(parent=self)

        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(6, 6, 6, 6)
        self.projectBox = QComboBox()
        self.projectBox.currentIndexChanged.connect(self._projectPicked)
        lay.addWidget(self.projectBox)
        self._label = QLabel()
        self._label.setWordWrap(True)
        lay.addWidget(self._label)
        self.form = LoreForm(self.session)
        self.list = LoreList(self.session, self.form)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.form)
        lay.addWidget(self.stack, 1)
        self.statusLine = QLabel()
        self.statusLine.setWordWrap(True)
        lay.addWidget(self.statusLine)
        self.setWidget(body)

        self.form.closed.connect(lambda: self.stack.setCurrentWidget(self.list))
        self.form.status.connect(self.statusLine.setText)
        self.session.projectChanged.connect(lambda: self.stack.setCurrentWidget(self.list))
        self.form.opened.connect(lambda: self.stack.setCurrentWidget(self.form))

        main.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        main.installEventFilter(self)
        if app := QApplication.instance():
            app.aboutToQuit.connect(self.session.flush)
        editor.cursorPositionChanged.connect(self.onCursorMoved)
        self.refreshProjects()
        self.onCursorMoved()

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.Close:
            self.session.flush()
        return False

    def refreshProjects(self, select: Path | None = None) -> None:
        current = select or (self.session.project.path if self.session.project else None)
        self.projectBox.blockSignals(True)
        self.projectBox.clear()
        self.projectBox.addItem("(no project)", None)
        for p in self.session.projects():
            self.projectBox.addItem(p.name, str(p))
        idx = self.projectBox.findData(str(current)) if current else 0
        self.projectBox.setCurrentIndex(max(idx, 0))
        self.projectBox.blockSignals(False)
        self._projectPicked()

    def _projectPicked(self) -> None:
        data = self.projectBox.currentData()
        path = Path(data) if data else None
        if (self.session.project.path if self.session.project else None) != path:
            self.session.open(path)

    def followNovelProject(self, path: Path | None) -> None:
        """Select the Studio project that contains an opened novelWriter project."""
        if found := self.session.projectFor(path):
            self.refreshProjects(found.resolve())

    def onCursorMoved(self) -> None:
        cursor = self._editor.textCursor()
        block = cursor.block()
        name = MATCHER.at(block.text(), cursor.positionInBlock())
        line = f"Line {block.blockNumber() + 1}, col {cursor.positionInBlock() + 1}"
        self._label.setText(f"{line} · {name or '—'}")

    def currentName(self) -> str | None:
        cursor = self._editor.textCursor()
        return MATCHER.at(cursor.block().text(), cursor.positionInBlock())
