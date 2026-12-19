"""Inline project picker. Only resume books which already exist."""
from pathlib import Path
from hashlib import sha256
from scriptorium import vault
from PyQt6.QtWidgets import QFileDialog
from PyQt6.QtCore import QSettings, Qt, QSize, QRect
from PyQt6.QtGui import QPixmap, QIcon, QPainter, QFont, QColor, QImageReader
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QListWidget, QListWidgetItem, QLineEdit)
from scriptorium.books import isBookProject
from scriptorium.project import Project
from scriptorium.yamlio import StudioError
from scriptorium.design import controlStyle


class Library(QWidget):
    def __init__(self, main):
        super().__init__(main.mainWidget)
        self.main = main
        self.controller = main.studio
        self.session = self.controller.session
        self.prefs = QSettings(str(self.session.settings.path.with_name("studio-resume.ini")),
                               QSettings.Format.IniFormat)
        self.controller.bookChanged.connect(self.remember)
        from PyQt6.QtGui import QActionGroup
        delays = main.studioWorkspace.menu.addMenu("Lore follow delay")
        group = QActionGroup(delays)
        values = (0, 150, 300, 500)
        saved = self.prefs.value("follow-delay", "150")
        delay = next((v for v in values if str(v) == str(saved)), 150)
        main.lorePanel._cursorTimer.setInterval(delay)
        for ms in values:
            action = delays.addAction(f"{ms} ms" if ms else "Immediate")
            group.addAction(action)
            action.setCheckable(True)
            action.setChecked(ms == delay)
            action.triggered.connect(lambda _, v=ms: self.setDelay(v))
        self.hide()
        main.outerBox.insertWidget(0, self, 1)
        self.setStyleSheet(controlStyle())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 30, 40, 30)
        title = QLabel("Your projects")
        font = title.font()
        font.setPointSize(21)
        font.setBold(True)
        title.setFont(font)
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        self.covers = QPushButton("Covers")
        self.covers.setCheckable(True)
        self.covers.setChecked(self.prefs.value("library/covers", True, type=bool))
        self.covers.toggled.connect(self.changeView)
        heading.addWidget(self.covers)
        for caption, fn in (("New project", self.newProject), ("Back up", self.backup),
                            ("Restore copy", self.restore), ("Show folder", self.reveal)):
            button = QPushButton(caption)
            button.clicked.connect(fn)
            heading.addWidget(button)
        outer.addLayout(heading)
        self.createBox = QWidget()
        form = QHBoxLayout(self.createBox)
        self.projectTitle = QLineEdit()
        self.projectTitle.setPlaceholderText("Project title")
        self.projectTitle.setAccessibleName("Project title")
        self.projectTitle.returnPressed.connect(self.createProject)
        form.addWidget(self.projectTitle, 1)
        for label, fn in (("Create", self.createProject), ("Cancel", self.createBox.hide)):
            button = QPushButton(label)
            button.clicked.connect(fn)
            form.addWidget(button)
        outer.addWidget(self.createBox)
        self.createBox.hide()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a project")
        self.search.setClearButtonEnabled(True)
        outer.addWidget(self.search)
        self.rows = QListWidget()
        self.rows.setSpacing(5)
        outer.addWidget(self.rows)
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        outer.addWidget(self.message)
        buttons = QHBoxLayout()
        outer.addLayout(buttons)
        for label, fn in (("Back to editor", self.dismiss), ("Other projects", self.other),
                          ("Open project", self.resume)):
            button = QPushButton(label)
            button.clicked.connect(fn)
            buttons.addWidget(button)
            if label == "Other projects":
                buttons.addStretch()
        self.rows.itemActivated.connect(self.resume)
        self.search.returnPressed.connect(self.resume)
        self.search.textChanged.connect(self.filter)
        main.studioWorkspace.menu.addAction("Project library").triggered.connect(self.present)
        self.saved = None

    def setDelay(self, value):
        self.main.lorePanel._cursorTimer.setInterval(value)
        self.prefs.setValue("follow-delay", value)
        self.prefs.sync()

    def key(self, project):
        return sha256(str(project.path).casefold().encode()).hexdigest()

    def remember(self):
        if self.session.project and self.controller.bookId:
            self.prefs.setValue(self.key(self.session.project), self.controller.bookId)
            self.prefs.sync()

    def filter(self, text):
        shown = []
        for i in range(self.rows.count()):
            row = self.rows.item(i)
            row.setHidden(text.casefold() not in row.text().casefold())
            if not row.isHidden():
                shown.append(row)
        self.rows.setCurrentItem(shown[0] if shown else None)
        self.message.setText("" if shown else "No matching projects")

    def changeView(self, enabled):
        self.prefs.setValue("library/covers", enabled)
        self.prefs.sync()
        current = self.selectedPath()
        query = self.search.text()
        self.present()
        self.search.setText(query)
        for i in range(self.rows.count()):
            item = self.rows.item(i)
            if not item.isHidden() and item.data(Qt.ItemDataRole.UserRole)[0] == str(current):
                self.rows.setCurrentItem(item)

    def cover(self, project):
        width, height = 144, 198
        scale = max(1.0, self.devicePixelRatioF())
        for name in ("cover.png", "cover.jpg", "cover.jpeg"):
            file = project.path/name
            if file.is_file() and not file.is_symlink():
                reader = QImageReader(str(file))
                reader.setAutoTransform(True)
                reader.setScaledSize(reader.size().scaled(round(width*scale), round(height*scale),
                                                        Qt.AspectRatioMode.KeepAspectRatio))
                image = reader.read()
                if not image.isNull():
                    return QIcon(QPixmap.fromImage(image))
        pix = QPixmap(round(width*scale), round(height*scale))
        pix.setDevicePixelRatio(scale)
        tones = ("#285350", "#394859", "#69493C", "#495244")
        pix.fill(QColor(tones[sum(map(ord, project.title)) % len(tones)]))
        with QPainter(pix) as paint:
            paint.setPen(QColor("#B8A783"))
            paint.drawLine(9, 0, 9, height)
            paint.drawLine(23, 28, 54, 28)
            font = QFont("Georgia")
            font.setPixelSize(18)
            paint.setFont(font)
            paint.setPen(QColor("#FFF9EB"))
            flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWrapAnywhere
            rect = QRect(22, 43, 112, 113)
            title = project.title[:100]
            while len(title) > 1 and paint.boundingRect(rect, flags, title).height() > rect.height():
                title = title[:-2].rstrip() + "\u2026"
            paint.drawText(rect, flags, title)
            font.setPixelSize(11)
            paint.setFont(font)
            n = len(project.books)
            paint.drawText(22, 178, f"{n} book" if n == 1 else f"{n} books")
        return QIcon(pix)

    def newProject(self):
        self.createBox.show()
        self.projectTitle.setFocus()

    def rootFolder(self):
        root = self.session.settings.projectsRoot
        if not root or not root.is_dir():
            chosen = QFileDialog.getExistingDirectory(self, "Choose your Projects folder")
            if not chosen:
                return None
            root = Path(chosen)
            self.session.settings.projectsRoot = root
        return root

    def createProject(self):
        try:
            root = self.rootFolder()
            if not root:
                return
            path = vault.create(root, self.projectTitle.text())
            self.createBox.hide()
            self.projectTitle.clear()
            self.dismiss()
            self.main.studioBar.selectProject(path)
            if self.session.project and self.session.project.path == path:
                self.main.studioBar.openNewBook()
        except (StudioError, OSError, ValueError) as exc:
            self.message.setText(str(exc))

    def selectedPath(self):
        row = self.rows.currentItem()
        if row and not row.isHidden():
            return Path(row.data(Qt.ItemDataRole.UserRole)[0])
        self.message.setText("Select a project first.")
        return None

    def reveal(self):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        if path := self.selectedPath():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def backup(self):
        path = self.selectedPath()
        if not path:
            return
        target = QFileDialog.getExistingDirectory(self, "Choose a backup location")
        if not target:
            return
        try:
            if self.session.project and self.session.project.path == path:
                if not self.main.toolsPanel.flushLore():
                    raise StudioError("Resolve unsaved Lore edits first.")
                if self.controller._novelPath():
                    self.main.docPanes.saveDocument()
                    if self.main.docEditor.docChanged or not self.main.saveProject():
                        raise StudioError("Save the project successfully before backing up.")
            dest = vault.backup(path, Path(target))
            self.message.setText(f"Verified backup in {dest}")
        except (OSError, ValueError, StudioError) as exc:
            self.message.setText(str(exc))

    def restore(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a Studio backup")
        if not folder:
            return
        try:
            root = self.rootFolder()
            if root:
                dest = vault.restore(Path(folder), root)
                self.main.studioBar.refresh()
                self.present()
                self.search.setText(dest.name)
                self.message.setText(f"Restored a separate copy in {dest}")
        except (OSError, ValueError, StudioError) as exc:
            self.message.setText(str(exc))

    def present(self):
        from novelwriter import SHARED
        if SHARED.focusMode:
            self.main.toggleFocusMode()
        self.main.toolsPanel.dock.hide()
        self.setStyleSheet("")
        self.setPalette(self.main.palette())
        self.setStyleSheet(controlStyle() + "QListWidget::item { padding: 10px 12px; }")
        self.rows.clear()
        covers = self.covers.isChecked()
        self.rows.setViewMode(QListWidget.ViewMode.IconMode if covers else QListWidget.ViewMode.ListMode)
        self.rows.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.rows.setMovement(QListWidget.Movement.Static)
        self.rows.setIconSize(QSize(144, 198) if covers else QSize(0, 0))
        self.rows.setGridSize(QSize(212, 232 + 4*self.rows.fontMetrics().height()) if covers else QSize())
        self.rows.setWordWrap(covers)
        self.search.clear()
        self.message.clear()
        for path in self.session.projects():
            try:
                project = Project(path)
                existing = [b for b in project.books if isBookProject(project.bookFolder(str(b["id"])))]
                last = self.prefs.value(self.key(project))
                book = next((b for b in existing if str(b["id"]) == last), None)
                if not book and len(existing) == 1:
                    book = existing[0]
                hint = "Continue  /  " + str(book["title"]) if book else "Choose a book"
                suffix = "    /    " + path.name if path.name != project.title else ""
                row = QListWidgetItem(project.title + suffix + ("\n" if covers else "    -    ") + hint)
                if covers:
                    row.setIcon(self.cover(project))
                row.setData(Qt.ItemDataRole.UserRole, (str(project.path), str(book["id"]) if book else ""))
                row.setToolTip(str(path))
                self.rows.addItem(row)
            except (OSError, StudioError, UnicodeError) as exc:
                self.message.setText(str(exc))
        if not self.rows.count():
            if not self.message.text():
                self.message.setText("Choose New project to start writing, or Other projects to open an existing book.")
        else:
            self.rows.setCurrentRow(0)
        if self.saved is None:
            m = self.main
            self.saved = [(w, not w.isHidden()) for w in
                          (m.sideBar, m.mainStack, m.studioBar, m.lorePanel, m.syntaxPanel, m.toolsPanel.dock)]
            for w, _ in self.saved:
                w.hide()
        self.show()
        self.search.setFocus()

    def dismiss(self):
        self.hide()
        for w, visible in self.saved or []:
            w.setVisible(visible)
        self.saved = None
        if self.main.reading.mode == "Clean":
            self.main.reading.preview.setFocus()
        else:
            self.main.docEditor.setFocus()

    def other(self):
        self.dismiss()
        self.main.showWelcomeDialog()

    def resume(self, *_):
        from pathlib import Path
        row = self.rows.currentItem()
        if not row or row.isHidden():
            return
        path, book = row.data(Qt.ItemDataRole.UserRole)
        try:
            project = Project(Path(path))
            if book and (not project.book(book) or not isBookProject(project.bookFolder(book))):
                self.present()
                self.message.setText("Book unavailable. Choose another book.")
                return
            self.dismiss()
            self.main.studioBar.selectProject(project.path)
            if not self.session.project or self.session.project.path != project.path:
                return
            if book and (self.controller.bookId != book or self.controller._novelPath() is None):
                self.controller._detectBook()
                if not self.controller.selectBook(book):
                    self.present()
                    self.message.setText("Could not resume this book.")
                    return
            if not book:
                self.main.studioBar.bookBox.setFocus()
        except (OSError, StudioError, UnicodeError) as exc:
            self.present()
            self.message.setText(str(exc))
