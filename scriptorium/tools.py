"""Tools menu (W7): commit, history and restore, run backup, export the open book."""

from __future__ import annotations

import datetime as dt

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QProcess, QTimer, pyqtSignal
from PyQt6.QtGui import QFontDatabase, QTextCursor
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
    QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy, QToolBar, QToolButton, QVBoxLayout, QWidget,
)
from ruamel.yaml.comments import CommentedMap

from scriptorium import history
from scriptorium.project import Settings
from scriptorium.session import UNSAVED
from scriptorium.yamlio import StudioError

if TYPE_CHECKING:
    from scriptorium.controller import StudioController
    from scriptorium.sidepanel import LorePanel

SHA_ROLE = 256
EXPORT_FORMATS = {"DOCX": ".docx", "PDF": ".pdf", "ODT": ".odt"}
OUTPUT_LINES = 20


# Export (W7.4)


def exportOpenBook(controller: StudioController, fmt: str) -> Path:
    """Build the open book through novelWriter's build tool into <project>/Exports/."""
    from novelwriter import SHARED
    from novelwriter.enum import nwBuildFmt
    from novelwriter.manuscript.buildsettings import BuildCollection, BuildSettings
    from novelwriter.manuscript.docbuild import DocumentBuilder

    project = controller.session.project
    bookId = controller.bookId
    if project is None or bookId is None or not SHARED.hasProject:
        raise StudioError("Open a book first")
    book = project.book(bookId)
    title = str(book.get("title") or bookId) if book else bookId
    out = project.path / "Exports" / f"{bookId} - {title}{EXPORT_FORMATS[fmt]}"
    out.parent.mkdir(parents=True, exist_ok=True)
    controller.main.docPanes.saveDocument()
    builds = BuildCollection(SHARED.project)
    build = builds.getBuild(builds.defaultBuild) or BuildSettings()  # novelWriter's own default build if set
    builder = DocumentBuilder(SHARED.project, build)
    builder.queueAll()
    for _ in builder.iterBuildDocument(out, getattr(nwBuildFmt, fmt)):
        QApplication.processEvents()
    if builder.error or not out.is_file():
        raise StudioError(f"Export failed: {builder.error or 'no file written'}")
    return out


# Backup (W7.3)


class BackupRunner(QProcess):
    """Runs settings 'backup-command' (a list: program, arguments) and keeps the last result."""

    done = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.finished.connect(self._finished)
        self.errorOccurred.connect(self._failed)
        self._started: dt.datetime | None = None

    @staticmethod
    def command() -> list[str]:
        cmd = Settings().data.get("backup-command")
        return [str(c) for c in cmd] if isinstance(cmd, list) and cmd else []

    @staticmethod
    def lastResult() -> str:
        last = Settings().data.get("backup-last")
        if not isinstance(last, dict):
            return "No backup run yet"
        state = "OK" if last.get("ok") else f"FAILED (exit {last.get('exit')})"
        return f"Last backup {last.get('time')}: {state}"

    def run(self) -> bool:
        cmd = self.command()
        if not cmd:
            self.done.emit("No backup job set: add backup-command to studio-settings.yaml")
            return False
        if self.state() != QProcess.ProcessState.NotRunning:
            self.done.emit("A backup is already running")
            return False
        self._started = dt.datetime.now()
        self.start(cmd[0], cmd[1:])
        return True

    def _save(self, ok: bool, code: int, output: str) -> None:
        settings = Settings()
        last = CommentedMap()
        last["time"] = (self._started or dt.datetime.now()).strftime("%Y-%m-%d %H:%M")
        last["ok"] = ok
        last["exit"] = code
        last["output"] = "\n".join(output.strip().splitlines()[-OUTPUT_LINES:])
        settings.data["backup-last"] = last
        settings.save()
        self.done.emit(self.lastResult())

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        output = bytes(self.readAll().data()).decode("utf-8", "replace")
        self._save(status == QProcess.ExitStatus.NormalExit and code == 0, code, output)

    def _failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._save(False, -1, f"Could not start {self.program()}")


# History and restore (W7.2)


class HistoryDialog(QDialog):
    """Versions of the scene open in the editor or the lore page open in the panel."""

    def __init__(self, controller: StudioController, panel: LorePanel | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("History")
        self.resize(820, 560)
        self.controller = controller
        self.panel = panel
        lay = QVBoxLayout(self)
        self.target = QComboBox()
        self.target.currentIndexChanged.connect(self.refresh)
        lay.addWidget(self.target)
        row = QHBoxLayout()
        self.versions = QListWidget()
        self.versions.currentItemChanged.connect(self._showDiff)
        self.versions.setMaximumWidth(300)
        self.diffView = QPlainTextEdit()
        self.diffView.setReadOnly(True)
        self.diffView.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        row.addWidget(self.versions)
        row.addWidget(self.diffView, 1)
        lay.addLayout(row, 1)
        bottom = QHBoxLayout()
        self.status = QLabel()
        bottom.addWidget(self.status, 1)
        self.restoreButton = QPushButton("Restore this version")
        self.restoreButton.clicked.connect(self.restoreSelected)
        bottom.addWidget(self.restoreButton)
        lay.addLayout(bottom)
        self._fillTargets()

    def _fillTargets(self) -> None:
        project = self.controller.session.project
        self.target.clear()
        if project is None:
            return
        editor = self.controller.editor
        handle = editor.docHandle
        bookId = self.controller.bookId
        folder = project.bookFolder(bookId) if bookId else None
        if handle and folder:
            rel = (folder / "content" / f"{handle}.md").relative_to(project.path).as_posix()
            from novelwriter import SHARED

            item = SHARED.project.tree[handle] if SHARED.hasProject else None
            self.target.addItem(f"Scene: {item.itemName if item else handle}", ("scene", rel, handle))
        if self.panel is not None:
            for f in (self.panel.form, self.panel.card):
                if f.key and self.target.findText(f"Lore: {f.page.name if f.page else f.key}") < 0:
                    self.target.addItem(f"Lore: {f.page.name if f.page else f.key}", ("lore", f.key, None))

    def refresh(self) -> None:
        self.versions.clear()
        self.diffView.clear()
        data = self.target.currentData()
        project = self.controller.session.project
        if not data or project is None:
            self.status.setText("Open a scene or a lore page first")
            self.restoreButton.setEnabled(False)
            return
        found = history.fileHistory(project.path, data[1])
        for v in found:
            it = QListWidgetItem(f"{v.when:%Y-%m-%d %H:%M}  {v.message.splitlines()[0] if v.message else ''}")
            it.setData(SHA_ROLE, v.sha)
            self.versions.addItem(it)
        self.status.setText(f"{len(found)} versions" if found else "No saved versions yet: use Tools → Commit now")
        self.restoreButton.setEnabled(bool(found))
        if found:
            self.versions.setCurrentRow(0)

    def _showDiff(self, item: QListWidgetItem | None) -> None:
        data = self.target.currentData()
        project = self.controller.session.project
        if item is None or not data or project is None:
            self.diffView.clear()
            return
        old = history.fileAt(project.path, item.data(SHA_ROLE), data[1])
        current = project.path / data[1]
        new = current.read_bytes() if current.exists() else None
        text = history.diff(old, new, "that version", "now")
        self.diffView.setPlainText(text or "No differences from now.")

    def restoreSelected(self, confirm: bool = True) -> bool:
        item = self.versions.currentItem()
        data = self.target.currentData()
        project = self.controller.session.project
        if item is None or not data or project is None:
            return False
        if confirm and QMessageBox.question(
            self, "Restore",
            "Replace the current text with this version? The current text is saved in the history first.",
        ) != QMessageBox.StandardButton.Yes:
            return False
        kind, rel, handle = data
        if kind == "lore":
            if not self.controller.session.flush():
                # an unresolved edit would overwrite the restored text on Keep mine
                self.status.setText(UNSAVED)
                if self.panel is not None:
                    self.panel.showUnsaved()
                return False
        else:
            self.controller.main.docPanes.saveDocument()
        try:
            written = history.restore(project.path, item.data(SHA_ROLE), rel)
        except StudioError as e:
            self.status.setText(str(e))
            return False
        if kind == "scene" and self.controller.editor.docHandle == handle:
            self._replaceEditorText(written.decode("utf-8").replace("\r\n", "\n"))
        elif kind == "lore":
            self.controller.session.rebuild()
            if self.panel is not None and self.panel.form.key == rel:
                self.panel.form.openPage(rel)
        self.status.setText("Restored. The text before the restore is in the history.")
        self.refresh()
        return True

    def _replaceEditorText(self, text: str) -> None:
        """Replace the open scene in one undo step, then save it."""
        editor = self.controller.editor
        cursor = QTextCursor(editor.document())
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        cursor.endEditBlock()
        self.controller.main.docPanes.saveDocument()


# The menu and automatic commits (W7.1)


class Tools(QToolButton):

    message = pyqtSignal(str)

    def __init__(self, controller: StudioController, panel: LorePanel | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.panel = panel
        self.setText("Tools")
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)
        self.newProjectAction = menu.addAction("New project…", self.newProject)
        self.rootAction = menu.addAction("Projects folder…", self.chooseProjectsRoot)
        menu.addSeparator()
        self.commitAction = menu.addAction("Commit now", self.commitNow)
        self.historyAction = menu.addAction("History…", self.openHistory)
        menu.addSeparator()
        self.backupAction = menu.addAction("Run backup", self.runBackup)
        menu.addSeparator()
        self.exportActions = {
            f: menu.addAction(f"Export book as {f}", lambda f=f: self.export(f)) for f in EXPORT_FORMATS
        }
        self.setMenu(menu)
        menu.aboutToShow.connect(self._updateMenu)
        self.backup = BackupRunner(self)
        self.backup.done.connect(self.message)
        self.historyDialog: HistoryDialog | None = None
        self._open: Path | None = None
        controller.session.projectChanged.connect(self._projectChanged)
        self._projectChanged()
        if app := QApplication.instance():
            app.aboutToQuit.connect(self.sessionEnd)

    def _updateMenu(self) -> None:
        has = self.controller.session.project is not None
        self.commitAction.setEnabled(has)
        self.historyAction.setEnabled(has)
        self.backupAction.setToolTip(BackupRunner.lastResult())
        self.backupAction.setText(f"Run backup   ({BackupRunner.lastResult()})")
        for a in self.exportActions.values():
            a.setEnabled(bool(has and self.controller.bookId))

    def commit(self, path: Path | None, message: str, quiet: bool = False) -> str | None:
        if path is None:
            return None
        try:
            sha = history.commitAll(path, message)
        except Exception as e:  # noqa: BLE001 (never let history break writing)
            self.message.emit(f"Commit failed: {e}")
            return None
        if sha or not quiet:
            self.message.emit(f"Committed {sha[:7]}" if sha else "Nothing to commit")
        return sha

    def commitNow(self) -> str | None:
        session = self.controller.session
        session.flush()
        self.controller.main.docPanes.saveDocument()
        project = session.project
        return self.commit(project.path if project else None, f"Commit from Studio, {dt.datetime.now():%Y-%m-%d %H:%M}")

    def sessionEnd(self) -> str | None:
        """Automatic commit when Studio closes (novelWriter has saved the book by then)."""
        return self.commit(self._open, f"Session end, {dt.datetime.now():%Y-%m-%d %H:%M}", quiet=True)

    def _projectChanged(self) -> None:
        old = self._open
        project = self.controller.session.project
        self._open = project.path if project else None
        if old is not None and old != self._open:
            # after the switch finishes, so novelWriter has saved and closed the old book
            QTimer.singleShot(0, lambda: self.commit(old, f"Session end, {dt.datetime.now():%Y-%m-%d %H:%M}", True))

    def chooseProjectsRoot(self, path: Path | None = None) -> Path | None:
        """Where the projects live (first run of the exe, or after moving them, e.g. to V:)."""
        from PyQt6.QtWidgets import QFileDialog

        if path is None:
            current = Settings().projectsRoot
            chosen = QFileDialog.getExistingDirectory(self, "Projects folder", str(current or Path.home()))
            if not chosen:
                return None
            path = Path(chosen)
        if not path.is_dir():
            self.message.emit(f"{path} is not a folder")
            return None
        settings = self.controller.session.settings = Settings()
        settings.projectsRoot = path
        self.controller.session.projectChanged.emit()  # the Studio bar re-reads the project list
        self.message.emit(f"Projects folder: {path}")
        return path

    def newProject(self) -> Path | None:
        from scriptorium.newproject import NewProjectDialog

        root = Settings().projectsRoot
        if root is None or not root.is_dir():
            root = self.chooseProjectsRoot()
            if root is None:
                return None
        dlg = NewProjectDialog(root, self.window())
        if not dlg.exec() or dlg.path is None:
            return None
        self.openProject(dlg.path)
        return dlg.path

    def openProject(self, path: Path) -> None:
        bar = getattr(self.controller.main, "studioBar", None)
        if bar is not None:
            bar.refresh()
            bar.selectProject(path)
        else:
            self.controller.selectProject(path)
        self.message.emit(f"Created {path.name}. Next: New book…")

    def openHistory(self) -> HistoryDialog:
        self.historyDialog = HistoryDialog(self.controller, self.panel, self.window())
        self.historyDialog.refresh()
        self.historyDialog.show()
        return self.historyDialog

    def runBackup(self) -> bool:
        return self.backup.run()

    def export(self, fmt: str) -> Path | None:
        try:
            out = exportOpenBook(self.controller, fmt)
        except StudioError as e:
            self.message.emit(str(e))
            return None
        self.message.emit(f"Exported {out.name} to Exports")
        return out


def attach(bar: QToolBar, controller: StudioController, panel: LorePanel) -> Tools:
    """Add the Tools menu to the Studio bar (called from hook 2's attachMain)."""
    from scriptorium import APP_NAME, __version__

    tools = Tools(controller, panel, bar)
    tools.message.connect(controller.message)
    bar.addWidget(tools)
    spacer = QWidget()
    spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    bar.addWidget(spacer)
    tools.versionLabel = QLabel(f"{APP_NAME} {__version__}  ")
    tools.versionLabel.setEnabled(False)
    bar.addWidget(tools.versionLabel)
    return tools
