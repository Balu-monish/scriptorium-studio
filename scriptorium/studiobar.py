"""Top bar: project and book drop-downs, new book, arrange books."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QToolBar, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from scriptorium.books import isBookProject
from scriptorium.controller import StudioController
from scriptorium.project import BOOK_TYPES, Project
from scriptorium.yamlio import StudioError

ID_ROLE = Qt.ItemDataRole.UserRole


def suggestId(project: Project, type_: str) -> str:
    prefix = {"main": "B", "spin-off": "S", "prequel": "P", "short": "T"}[type_]
    n = 1
    while project.book(f"{prefix}{n}"):
        n += 1
    return f"{prefix}{n}"


class NewBookDialog(QDialog):

    def __init__(self, project: Project, parentId: str | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New book")
        self.project = project
        form = QFormLayout(self)
        self.type = QComboBox()
        self.type.addItems(BOOK_TYPES)
        self.parentBox = QComboBox()
        self.parentBox.addItem("(none)", None)
        for depth, b in project.tree():
            self.parentBox.addItem("    " * depth + f"{b['id']} – {b['title']}", str(b["id"]))
        if parentId:
            self.parentBox.setCurrentIndex(self.parentBox.findData(parentId))
        self.bookId = QLineEdit(suggestId(project, "main"))
        self.title = QLineEdit()
        self.title.setPlaceholderText("Title")
        self.type.currentTextChanged.connect(lambda t: self.bookId.setText(suggestId(project, t)))
        self.type.currentTextChanged.connect(
            lambda t: self.parentBox.setCurrentIndex(0) if t == "main" else None
        )
        form.addRow("Type", self.type)
        form.addRow("Parent", self.parentBox)
        form.addRow("Id", self.bookId)
        form.addRow("Title", self.title)
        self.error = QLabel()
        self.error.setStyleSheet("color: red;")
        form.addRow(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _ok(self) -> None:
        try:
            title = self.title.text().strip()
            if not title:
                raise StudioError("A title is needed")
            self.project.addBook(
                self.bookId.text().strip(), title, self.type.currentText(), self.parentBox.currentData()
            )
        except StudioError as e:
            self.error.setText(str(e))
            return
        self.accept()


class ArrangeBooksDialog(QDialog):
    """Drag books to reorder them or to put them under another book."""

    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Arrange books")
        self.project = project
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Drag to reorder, or drop onto a book to make it the parent."))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        items: dict[str, QTreeWidgetItem] = {}
        for _, b in project.tree():
            it = QTreeWidgetItem([f"{b['id']} – {b['title']}  ({b.get('type') or 'main'})"])
            it.setData(0, ID_ROLE, str(b["id"]))
            items[str(b["id"])] = it
            parentId = b.get("parent")
            if parentId and parentId in items:
                items[parentId].addChild(it)
            else:
                self.tree.addTopLevelItem(it)
        self.tree.expandAll()
        lay.addWidget(self.tree)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def layout_(self) -> list[tuple[str, str | None]]:
        out: list[tuple[str, str | None]] = []

        def walk(it: QTreeWidgetItem, parent: str | None) -> None:
            bookId = it.data(0, ID_ROLE)
            out.append((bookId, parent))
            for i in range(it.childCount()):
                child = it.child(i)
                if child is not None:
                    walk(child, bookId)
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top is not None:
                walk(top, None)
        return out

    def _ok(self) -> None:
        self.project.arrange(self.layout_())
        self.accept()


class CheckDialog(QDialog):
    """Every grammar and spelling issue in the current scene (W5.3)."""

    def __init__(self, controller: StudioController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Check scene")
        self.setModal(False)
        self.resize(560, 420)
        self.controller = controller
        self.issues = []
        lay = QVBoxLayout(self)
        self.summary = QLabel()
        lay.addWidget(self.summary)
        self.list = QListWidget()
        self.list.itemClicked.connect(self._go)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        again = QPushButton("Check again")
        again.clicked.connect(self.run)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        row.addStretch(1)
        row.addWidget(again)
        row.addWidget(close)
        lay.addLayout(row)

    def run(self) -> None:
        panel = getattr(self.controller.main, "lorePanel", None)
        if panel is None or not self.controller.editor.docHandle:
            self.summary.setText("Open a scene first.")
            return
        first, last = panel.sceneRange()
        self.issues = self.controller.checkBlocks(first, last)
        self.list.clear()
        for i, issue in enumerate(self.issues):
            hint = f" → {issue.suggestions[0]}" if issue.suggestions and issue.suggestions[0] else ""
            it = QListWidgetItem(
                f"Line {issue.block + 1}: “{issue.text}” — {issue.message}{hint}  [{issue.kind}]"
            )
            it.setData(ID_ROLE, i)
            self.list.addItem(it)
        n = len(self.issues)
        self.summary.setText(f"{n} issue{'s' if n != 1 else ''} in lines {first + 1}–{last + 1}")

    def _go(self, item: QListWidgetItem) -> None:
        issue = self.issues[item.data(ID_ROLE)]
        self.controller.select(issue.block, issue.start, issue.end)


class StudioBar(QToolBar):

    def __init__(self, controller: StudioController, parent: QWidget | None = None) -> None:
        super().__init__("Studio", parent)
        self.setObjectName("ScriptoriumStudioBar")
        self.setMovable(False)
        self.controller = controller
        self.session = controller.session
        self.addWidget(QLabel(" Project "))
        self.projectBox = QComboBox()
        self.projectBox.setMinimumContentsLength(14)
        self.projectBox.activated.connect(self._projectPicked)
        self.addWidget(self.projectBox)
        self.addWidget(QLabel("  Book "))
        self.bookBox = QComboBox()
        self.bookBox.setMinimumContentsLength(22)
        self.bookBox.activated.connect(self._bookPicked)
        self.addWidget(self.bookBox)
        self.newBook = QPushButton("New book…")
        self.newBook.clicked.connect(self.openNewBook)
        self.addWidget(self.newBook)
        self.arrange = QPushButton("Books…")
        self.arrange.clicked.connect(self.openArrange)
        self.addWidget(self.arrange)
        self.addSeparator()
        self.checkButton = QPushButton("Check scene")
        self.checkButton.setToolTip("List every grammar and spelling issue in the scene at the cursor")
        self.checkButton.clicked.connect(self.openCheck)
        self.addWidget(self.checkButton)
        self.checkDialog: CheckDialog | None = None
        self.session.projectChanged.connect(self.refresh)
        controller.bookChanged.connect(self.refreshBooks)
        self.refresh()

    def refresh(self) -> None:
        self.projectBox.clear()
        self.projectBox.addItem("(no project)", None)
        for p in self.session.projects():
            self.projectBox.addItem(p.name, str(p.resolve()))
        current = self.session.project.path if self.session.project else None
        self.projectBox.setCurrentIndex(max(self.projectBox.findData(str(current)), 0) if current else 0)
        self.refreshBooks()

    def refreshBooks(self) -> None:
        self.bookBox.clear()
        project = self.session.project
        has = project is not None
        self.newBook.setEnabled(has)
        self.arrange.setEnabled(has)
        self.bookBox.setEnabled(has)
        if project is None:
            return
        self.bookBox.addItem("(choose a book)", None)
        for depth, b in project.tree():
            folder = project.bookFolder(str(b["id"]))
            mark = "" if isBookProject(folder) else "  (new)"
            self.bookBox.addItem("    " * depth + f"{b['id']} – {b['title']}{mark}", str(b["id"]))
        if self.controller.bookId:
            self.bookBox.setCurrentIndex(max(self.bookBox.findData(self.controller.bookId), 0))

    def selectProject(self, path: Path | None) -> None:
        self.controller.selectProject(path)
        self.refresh()

    def _projectPicked(self) -> None:
        data = self.projectBox.currentData()
        self.selectProject(Path(data) if data else None)

    def _bookPicked(self) -> None:
        if bookId := self.bookBox.currentData():
            self.controller.selectBook(bookId)
        self.refreshBooks()

    def openNewBook(self) -> None:
        project = self.session.project
        if project is None:
            return
        dlg = NewBookDialog(project, self.controller.bookId, self)
        if dlg.exec():
            self.refreshBooks()

    def openCheck(self) -> None:
        if self.checkDialog is None:
            self.checkDialog = CheckDialog(self.controller, self)
        self.checkDialog.show()
        self.checkDialog.raise_()
        self.checkDialog.run()

    def openArrange(self) -> None:
        if self.session.project and ArrangeBooksDialog(self.session.project, self).exec():
            self.refreshBooks()
