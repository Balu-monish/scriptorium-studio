"""Home screen, project dashboard, hours and fixed lore views in one window (W6)."""

from __future__ import annotations

import datetime as dt

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QToolBar, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from scriptorium import views
from scriptorium.graphview import GraphView
from scriptorium.project import Project
from scriptorium.stats import ProjectStat, ToolingLog, projectStats, weeks
from scriptorium.yamlio import StudioError

if TYPE_CHECKING:
    from scriptorium.controller import StudioController
    from scriptorium.sidepanel import LorePanel

KEY_ROLE = Qt.ItemDataRole.UserRole
REFRESH_MS = 3000
BAR = 20  # characters in the widest hours bar


def _words(n: int | None) -> str:
    return "" if n is None else f"{n:,}"


def _pct(p: float | None) -> str:
    return "" if p is None else f"{round(p * 100)}%"


def _tree(headers: list[str]) -> QTreeWidget:
    t = QTreeWidget()
    t.setHeaderLabels(headers)
    t.setRootIsDecorated(False)
    t.setAlternatingRowColors(True)
    t.setUniformRowHeights(True)
    return t


class Dashboard(QWidget):
    """A separate window. Numbers come from novelWriter's files and the lore index."""

    def __init__(self, controller: StudioController, panel: LorePanel | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Studio Dashboard")
        self.resize(900, 600)
        self.controller = controller
        self.session = controller.session
        self.panel = panel
        self.today = dt.date.today  # tests replace this
        self.stat: ProjectStat | None = None
        self._graphDirty = True

        self.tabs = QTabWidget(self)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs)

        self.home = _tree(["Project", "Books", "Words", "Goal", "Progress"])
        self.home.itemActivated.connect(self._homeActivated)
        self.tabs.addTab(self._wrap(self.home, "Double-click a project to open it."), "Home")

        dash = QWidget()
        dl = QVBoxLayout(dash)
        self.totals = QLabel()
        self.totals.setWordWrap(True)
        dl.addWidget(self.totals)
        self.books = QTreeWidget()
        self.books.setHeaderLabels(["Book", "Type", "Words", "Goal", "Progress", "Deadline", "Words/day needed"])
        self.books.setAlternatingRowColors(True)
        self.books.setToolTip("Double-click a book to set its word goal and deadline")
        self.books.itemActivated.connect(self._bookActivated)
        dl.addWidget(self.books, 1)
        self.tabs.addTab(dash, "Dashboard")

        hours = QWidget()
        hl = QVBoxLayout(hours)
        hl.addWidget(QLabel("Last 4 weeks, all projects (writing from novelWriter sessions, tooling as logged)"))
        self.weeks = _tree(["Week of", "Writing h", "Tooling h", ""])
        self.weeks.setMaximumHeight(130)
        hl.addWidget(self.weeks)
        add = QHBoxLayout()
        add.addWidget(QLabel("Log tooling hours today:"))
        self.toolHours = QDoubleSpinBox()
        self.toolHours.setRange(0.25, 24)
        self.toolHours.setSingleStep(0.25)
        self.toolHours.setValue(1)
        self.toolNote = QLineEdit()
        self.toolNote.setPlaceholderText("What for (optional)")
        self.toolAdd = QPushButton("Add")
        self.toolAdd.clicked.connect(self.addTooling)
        add.addWidget(self.toolHours)
        add.addWidget(self.toolNote, 1)
        add.addWidget(self.toolAdd)
        hl.addLayout(add)
        self.hoursStatus = QLabel()
        hl.addWidget(self.hoursStatus)
        hl.addWidget(QLabel("Writing sessions in this project, newest first"))
        self.sessions = _tree(["Date", "Book", "Minutes", "Words"])
        hl.addWidget(self.sessions, 1)
        self.tabs.addTab(hours, "Hours")

        self.characters = _tree(["Name", "Role", "Faction", "Home", "Appears in"])
        self.unfinished = _tree(["Name", "Type", "Empty key fields"])
        self.places = _tree(["Place", "Climate", "Controlled by"])
        self.places.setRootIsDecorated(True)
        self.timeline = _tree(["When", "Event", "Where", "Who"])
        for title, w in (("Characters", self.characters), ("Unfinished", self.unfinished),
                         ("Places", self.places), ("Timeline", self.timeline)):
            w.itemActivated.connect(self._loreActivated)
            self.tabs.addTab(self._wrap(w, "Double-click to open the page."), title)
        self.graph = GraphView()
        self.graph.pageChosen.connect(self.openLore)
        self.tabs.addTab(self._wrap(self.graph, "Double-click a dot to open the page. Wheel zooms."), "Graph")
        self.tabs.currentChanged.connect(self._tabChanged)

        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refreshStats)
        self.session.projectChanged.connect(self.refresh)
        self.session.indexChanged.connect(self.refreshLore)
        controller.bookChanged.connect(self.refreshStats)

    @staticmethod
    def _wrap(w: QWidget, hint: str) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(w, 1)
        tip = QLabel(hint)
        tip.setEnabled(False)
        lay.addWidget(tip)
        return box

    # Showing and refreshing

    def showEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().showEvent(event)
        self.refresh()
        self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._timer.stop()
        super().hideEvent(event)

    def refresh(self) -> None:
        self.refreshStats()
        self.refreshLore()

    def refreshStats(self) -> None:
        self._fillHome()
        project = self.session.project
        self.stat = projectStats(project, self._live(), self.today()) if project else None
        self._fillDashboard()
        self._fillHours()

    def refreshLore(self) -> None:
        index = self.session.index
        for t in (self.characters, self.unfinished, self.places, self.timeline):
            t.clear()
        self._graphDirty = True
        if index is None:
            self.graph.setIndex(None)
            return
        for r in views.characters(index):
            self._row(self.characters, r.key, r.name, *r.cells)
        for r in views.unfinished(index):
            self._row(self.unfinished, r.key, r.name, *r.cells)
        parents: list[QTreeWidgetItem] = []
        for depth, r in views.placesByRegion(index):
            it = QTreeWidgetItem([r.name, *r.cells])
            it.setData(0, KEY_ROLE, r.key)
            del parents[depth:]
            if parents:
                parents[-1].addChild(it)
            else:
                self.places.addTopLevelItem(it)
            parents.append(it)
        self.places.expandAll()
        for r in views.timeline(index):
            self._row(self.timeline, r.key, r.cells[0], r.name, *r.cells[1:])
        if self.tabs.currentWidget() is self.graph.parent():
            self._updateGraph()

    def _tabChanged(self) -> None:
        if self.tabs.currentWidget() is self.graph.parent():
            self._updateGraph()

    def _updateGraph(self) -> None:
        if self._graphDirty:
            self.graph.setIndex(self.session.index)
            self._graphDirty = False

    def _live(self) -> dict[str, int]:
        """Words of the book open in the editor, including saves not yet in its project file."""
        from novelwriter import SHARED

        bookId = self.controller.bookId
        if not bookId or not SHARED.hasProject:
            return {}
        try:
            return {bookId: SHARED.project.tree.sumCounts()[0]}
        except Exception:  # noqa: BLE001 (novelWriter internals; fall back to the file)
            return {}

    @staticmethod
    def _row(tree: QTreeWidget, key: str, *cells: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([str(c) for c in cells])
        it.setData(0, KEY_ROLE, key)
        tree.addTopLevelItem(it)
        return it

    # Home

    def _fillHome(self) -> None:
        self.home.clear()
        current = self.session.project.path if self.session.project else None
        for path in self.session.projects():
            try:
                project = Project(path)
            except StudioError as e:
                it = QTreeWidgetItem([path.name, "", "", "", "⚠ " + str(e)])
                self.home.addTopLevelItem(it)
                continue
            live = self._live() if project.path == current else None
            st = projectStats(project, live, self.today())
            it = QTreeWidgetItem([st.title, str(len(st.books)), _words(st.words), _words(st.goal), _pct(st.progress)])
            it.setData(0, KEY_ROLE, str(project.path))
            if project.path == current:
                font = it.font(0)
                font.setBold(True)
                it.setFont(0, font)
            self.home.addTopLevelItem(it)

    def _homeActivated(self, item: QTreeWidgetItem) -> None:
        if path := item.data(0, KEY_ROLE):
            self.controller.selectProject(Path(path))
            self.tabs.setCurrentIndex(1)

    # Dashboard

    def _fillDashboard(self) -> None:
        self.books.clear()
        st = self.stat
        if st is None:
            self.totals.setText("No project open.")
            return
        goal = f" of {_words(st.goal)} ({_pct(st.progress)})" if st.goal else ""
        self.totals.setText(f"<b>{st.title}</b>: {_words(st.words)} words{goal} in {len(st.books)} books")
        parents: list[QTreeWidgetItem] = []
        for b in st.books:
            it = QTreeWidgetItem([
                f"{b.id} – {b.title}", b.type, _words(b.words), _words(b.goal), _pct(b.progress),
                b.deadline.isoformat() if b.deadline else "", _words(b.pace),
            ])
            it.setData(0, KEY_ROLE, b.id)
            if b.deadline and b.deadline < self.today() and b.goal and b.words < b.goal:
                it.setText(6, f"{_words(b.pace)} (overdue)")
            del parents[b.depth:]
            if parents:
                parents[-1].addChild(it)
            else:
                self.books.addTopLevelItem(it)
            parents.append(it)
        self.books.expandAll()
        for c in range(self.books.columnCount()):
            self.books.resizeColumnToContents(c)

    def _bookActivated(self, item: QTreeWidgetItem) -> None:
        from scriptorium.newproject import BookGoalDialog

        project = self.session.project
        bookId = item.data(0, KEY_ROLE)
        if project is None or not bookId:
            return
        if BookGoalDialog(project, str(bookId), self).exec():
            self.refreshStats()

    # Hours

    def _tooling(self) -> ToolingLog | None:
        root = self.session.settings.projectsRoot
        if root is None or not root.is_dir():
            return None
        try:
            return ToolingLog(root)
        except StudioError as e:
            self.hoursStatus.setText(str(e))
            return None

    def _fillHours(self) -> None:
        self.weeks.clear()
        self.sessions.clear()
        allSessions = []
        for path in self.session.projects():
            try:
                allSessions += projectStats(Project(path), None, self.today()).sessions
            except StudioError:
                continue
        log = self._tooling()
        tooling = [(d, h) for d, h, _ in log.entries] if log else []
        rows = weeks(allSessions, tooling, self.today())
        top = max([max(w, t) for _, w, t in rows] + [0.01])
        for monday, w, t in rows:
            bar = "█" * round(w / top * BAR) + " │ " + "▒" * round(t / top * BAR)
            self.weeks.addTopLevelItem(QTreeWidgetItem([monday.isoformat(), f"{w:.1f}", f"{t:.1f}", bar]))
        if self.stat:
            for s in reversed(self.stat.sessions):
                self.sessions.addTopLevelItem(QTreeWidgetItem([
                    s.start.strftime("%Y-%m-%d %H:%M"), s.book, str(round(s.hours * 60)), _words(s.words),
                ]))

    def addTooling(self) -> None:
        log = self._tooling()
        if log is None:
            self.hoursStatus.setText("Set the Projects root first")
            return
        try:
            log.add(self.today(), self.toolHours.value(), self.toolNote.text())
        except StudioError as e:
            self.hoursStatus.setText(str(e))
            return
        self.hoursStatus.setText(f"Logged {self.toolHours.value():g} h of tooling")
        self.toolNote.clear()
        self._fillHours()

    # Lore

    def _loreActivated(self, item: QTreeWidgetItem) -> None:
        if key := item.data(0, KEY_ROLE):
            self.openLore(str(key))

    def openLore(self, key: str) -> None:
        if self.panel is None or self.session.index is None or key not in self.session.index.pages:
            return
        self.panel.show()
        self.panel.openFull(key)
        if win := self.panel.window():
            win.activateWindow()


def attach(bar: QToolBar, controller: StudioController, panel: LorePanel) -> Dashboard:
    """Add the Dashboard button to the Studio bar (called from hook 2's attachMain)."""
    dash = Dashboard(controller, panel, bar.window())
    button = QPushButton("Dashboard")
    button.setToolTip("Home screen, word counts and goals, hours, lore views and graph")
    button.clicked.connect(lambda: (dash.show(), dash.raise_(), dash.activateWindow()))
    bar.addSeparator()
    bar.addWidget(button)
    dash.button = button  # type: ignore[attr-defined]
    return dash
