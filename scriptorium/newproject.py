"""New project, Projects folder, and a book's goal and deadline (W9 hardening, QW9.3)."""

from __future__ import annotations

import datetime as dt

from pathlib import Path

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QWidget,
)
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from scriptorium.project import BAD_NAME, Project
from scriptorium.schema import TYPES
from scriptorium.yamlio import StudioError, dumpYaml, writeText

LANGUAGES = ("en-GB", "en-US", "en-CA", "en-AU")
FOLDERS = ("World", "Notes", "Books", "Lore/assets", *(f"Lore/{t.folder}" for t in TYPES.values()))
MAX_GOAL = 5_000_000


def createProject(root: Path, title: str, language: str = "en-GB", goal: int | None = None) -> Path:
    """Make <root>/<title> as in PLAN §3, with its own git repo and a first commit."""
    from scriptorium import history

    title = title.strip()
    if not title:
        raise StudioError("A title is needed")
    if BAD_NAME.search(title) or title.endswith((".", " ")):
        raise StudioError('A title cannot contain < > : " / \\ | ? * or end with a dot')
    if not root.is_dir():
        raise StudioError(f"The Projects folder {root} does not exist")
    path = root / title
    if path.exists():
        raise StudioError(f"{path} already exists")
    meta = CommentedMap()
    meta["title"] = title
    meta["language"] = language
    meta["status"] = "drafting"
    meta["goal-words"] = goal or None
    books = CommentedMap()
    books["books"] = CommentedSeq()
    for folder in FOLDERS:
        (path / folder).mkdir(parents=True, exist_ok=True)
    writeText(path / "project.yaml", dumpYaml(meta, "null"), "\n", root)
    writeText(path / "books.yaml", dumpYaml(books, "null"), "\n", root)
    for folder in FOLDERS:  # keep empty folders in git
        writeText(path / folder / ".keep", "", "\n", root)
    history.commitAll(path, f"New project {title}")
    return path


def setBookGoal(project: Project, bookId: str, goal: int | None, deadline: dt.date | None) -> None:
    book = project.book(bookId)
    if book is None:
        raise StudioError(f"No book {bookId}")
    if goal is not None and not 0 < goal <= MAX_GOAL:
        raise StudioError(f"A goal must be between 1 and {MAX_GOAL:,} words")
    if goal:
        book["goal-words"] = goal
    elif "goal-words" in book:
        del book["goal-words"]
    if deadline:
        book["deadline"] = deadline
    elif "deadline" in book:
        del book["deadline"]
    project.save()


class NewProjectDialog(QDialog):

    def __init__(self, root: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New project")
        self.root = root
        self.path: Path | None = None
        form = QFormLayout(self)
        form.addRow(QLabel(f"A series or shared world, in {root}"))
        self.title = QLineEdit()
        self.title.setPlaceholderText("e.g. The Ember Cycle")
        self.language = QComboBox()
        self.language.addItems(LANGUAGES)
        self.language.setEditable(True)
        self.goal = QSpinBox()
        self.goal.setRange(0, MAX_GOAL)
        self.goal.setSingleStep(10000)
        self.goal.setSpecialValueText("No series goal")
        form.addRow("Title", self.title)
        form.addRow("Language", self.language)
        form.addRow("Series goal (words)", self.goal)
        self.error = QLabel()
        self.error.setStyleSheet("color: red")
        form.addRow(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _ok(self) -> None:
        try:
            self.path = createProject(
                self.root, self.title.text(), self.language.currentText().strip() or "en-GB", self.goal.value() or None
            )
        except StudioError as e:
            self.error.setText(str(e))
            return
        self.accept()


class BookGoalDialog(QDialog):

    def __init__(self, project: Project, bookId: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        book = project.book(bookId) or {}
        self.setWindowTitle(f"Goal for {bookId} – {book.get('title', '')}")
        self.project = project
        self.bookId = bookId
        form = QFormLayout(self)
        self.goal = QSpinBox()
        self.goal.setRange(0, MAX_GOAL)
        self.goal.setSingleStep(5000)
        self.goal.setSpecialValueText("No goal")
        try:
            self.goal.setValue(int(book.get("goal-words") or 0))
        except (TypeError, ValueError):
            self.goal.setValue(0)
        self.hasDeadline = QCheckBox("Deadline")
        self.deadline = QDateEdit()
        self.deadline.setCalendarPopup(True)
        self.deadline.setDisplayFormat("yyyy-MM-dd")
        current = book.get("deadline")
        if isinstance(current, dt.date):
            self.deadline.setDate(QDate(current.year, current.month, current.day))
            self.hasDeadline.setChecked(True)
        else:
            self.deadline.setDate(QDate.currentDate().addMonths(6))
        self.deadline.setEnabled(self.hasDeadline.isChecked())
        self.hasDeadline.toggled.connect(self.deadline.setEnabled)
        form.addRow("Word goal", self.goal)
        form.addRow(self.hasDeadline, self.deadline)
        self.error = QLabel()
        self.error.setStyleSheet("color: red")
        form.addRow(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _ok(self) -> None:
        d = self.deadline.date()
        deadline = dt.date(d.year(), d.month(), d.day()) if self.hasDeadline.isChecked() else None
        try:
            setBookGoal(self.project, self.bookId, self.goal.value() or None, deadline)
        except StudioError as e:
            self.error.setText(str(e))
            return
        self.accept()
