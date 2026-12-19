"""Session layout, recovery and in-window forms."""
from hashlib import sha256
import json
from PyQt6.QtCore import Qt, QObject, QEvent, QSaveFile, QIODevice, QByteArray
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (QDockWidget, QScrollArea, QWidget, QLabel, QPushButton,
                             QHBoxLayout, QTabWidget, QApplication)
from novelwriter import SHARED
from scriptorium.design import controlStyle, UI


class StudioTools(QObject):
    def __init__(self, m):
        super().__init__(m)
        self.m = m
        self.ed = m.docEditor
        self.ed.studioTools = self
        self.store = m.library.prefs
        self.openForms = {}
        self.dock = QDockWidget("Studio tools", m)
        self.dock.setObjectName("StudioToolsDock")
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.collapse)
        self.dock.setWidget(self.tabs)
        m.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.hide()
        self.railState = None
        self.dock.visibilityChanged.connect(self.dockChanged)
        self.refreshStyle()
        self.bar = QWidget()
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(8, 3, 8, 3)
        self.info = QLabel()
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        row.addWidget(self.info, 1)
        self.restore = QPushButton("Recover draft")
        self.restore.clicked.connect(self.recover)
        row.addWidget(self.restore)
        self.retry = QPushButton("Retry save")
        self.retry.clicked.connect(self.ed.saveText)
        row.addWidget(self.retry)
        dismiss = QPushButton("Dismiss")
        dismiss.clicked.connect(self.bar.hide)
        row.addWidget(dismiss)
        self.bar.hide()
        m.docPanes.outerBox.insertWidget(0, self.bar)
        self.ed.docTextChanged.connect(self.saved)
        self.startLayout = m.saveState(5)
        self.session = m.studio.session
        self.session.projectChanged.connect(self.projectChanged)
        m.studio.bookChanged.connect(self.reopen)
        menu = m.studioWorkspace.menu
        menu.addSeparator()
        menu.addAction("Workspace preferences").triggered.connect(self.preferences)
        layouts = menu.addMenu("Layout")
        layouts.addAction("Save current layout").triggered.connect(self.remember)
        layouts.addAction("Restore saved layout").triggered.connect(self.reopen)
        layouts.addAction("Reset layout").triggered.connect(self.reset)
        menu.addAction("Check for recovery draft").triggered.connect(self.checkDraft)
        m.reading.preview.installEventFilter(self)
        self.fromFocus = None
        SHARED.focusModeChanged.connect(self.focus)
        from scriptorium.preferences import setup
        setup(self)

    def refreshStyle(self):
        palette = self.m.palette()
        fg = palette.windowText().color().name()
        bg = palette.window().color().name()
        selected = palette.base().color().name()
        border = palette.highlight().color().name()
        self.dock.setStyleSheet("")
        self.dock.setPalette(palette)
        self.dock.setStyleSheet(controlStyle() + f"""
            QTabWidget::pane {{ border: 0; }}
            QTabBar::tab {{ background: {bg}; color: {fg}; padding: 6px 8px; }}
            QTabBar::tab:selected {{ background: {selected}; border-bottom: 2px solid {border}; }}
            QScrollArea {{ border: none; }}
            QDialog, QScrollArea > QWidget > QWidget {{ background: {bg}; color: {fg}; }}
        """)

    def dockChanged(self, visible):
        if not visible and self.dock.isHidden() and self.railState is not None and not SHARED.focusMode:
            if self.m.library.saved is None:
                self.restoreRail()

    def restoreRail(self):
        if self.railState is not None:
            state, self.railState = self.railState, None
            self.m.restoreState(state, 5)

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape
                and SHARED.focusMode and isinstance(obj, QWidget) and obj.window() is self.m
                and not QApplication.activePopupWidget()):
            self.m.toggleFocusMode()
            return True
        return False

    def focus(self, active):
        if active:
            self.fromFocus = self.dock.isVisible()
            self.dock.hide()
        elif self.fromFocus:
            self.dock.show()
            self.fromFocus = None

    def key(self):
        path = self.m.studio._novelPath()
        if path and self.session.project and self.session.project.path in path.parents:
            return "layout/" + sha256(str(path).casefold().encode()).hexdigest()
        return None

    def remember(self):
        m = self.m
        key = self.key()
        if not key or SHARED.focusMode or m.library.saved is not None:
            return
        lore = m.lorePanel
        state = self.railState if self.railState is not None else m.saveState(5)
        values = dict(docks=bytes(state.toBase64()).decode(), mode=m.reading.mode,
                      scope=lore.scope.currentIndex(), cast=lore.castToggle.isChecked(),
                      pinned=lore.pinned, syntax=m.syntaxPanel.view.currentText(),
                      zoom=self.ed.font().pointSizeF(), handle=self.ed.docHandle,
                      scroll=self.ed.verticalScrollBar().value(), split=m.splitMain.sizes(),
                      tree=(m.studioWorkspace._treeWasShown if m.studioWorkspace._compact
                            else not m.treePane.isHidden()))
        if not values["tree"] and values["split"] and values["split"][0] == 0:
            values["split"] = [275, max(400, m.width()-600)]
        self.store.setValue(key, json.dumps(values))
        self.store.sync()

    def reopen(self):
        key = self.key()
        m = self.m
        self.checkDraft()
        if not key or SHARED.focusMode:
            return
        try:
            v = json.loads(self.store.value(key, "{}"))
            if not v:
                mode = self.store.value("ui/defaultMode", "Live Preview")
                if mode in m.reading.actions and mode != m.reading.mode:
                    m.reading.choose(mode)
                return
            self.railState = None
            m.restoreState(QByteArray.fromBase64(v["docks"].encode()), 5)
            if not self.tabs.count():
                self.dock.hide()
            if m.studioWorkspace._compact:
                m.studioWorkspace._treeWasShown = v["tree"]
            else:
                m.treePane.setVisible(v["tree"])
                m.splitMain.setSizes(v["split"])
            lore = m.lorePanel
            lore.scope.setCurrentIndex(v["scope"])
            lore.castToggle.setChecked(v["cast"])
            lore.pin(v["pinned"] if self.session.index and v["pinned"] in self.session.index.pages else None)
            m.syntaxPanel.view.setCurrentText(v["syntax"])
            if v["zoom"] > 0 and self.ed.font().pointSizeF() != v["zoom"]:
                self.ed._setZoom(v["zoom"])
            if v["mode"] in m.reading.actions:
                m.reading.choose(v["mode"])
            if v["handle"] == self.ed.docHandle:
                self.ed.verticalScrollBar().setValue(v["scroll"])
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            self.reset()

    def reset(self):
        m = self.m
        if SHARED.focusMode:
            m.toggleFocusMode()
        if m.library.saved is not None:
            m.library.dismiss()
        self.railState = None
        m.restoreState(self.startLayout, 5)
        m.treePane.setVisible(not m.studioWorkspace._compact)
        m.studioWorkspace._treeWasShown = True
        m.resizeDocks([m.lorePanel], [UI.references], Qt.Orientation.Horizontal)
        m.syntaxPanel.view.setCurrentIndex(0)
        m.lorePanel.scope.setCurrentIndex(0)
        m.lorePanel.castToggle.setChecked(True)
        if key := self.key():
            self.store.remove(key)
            self.store.sync()

    def flushLore(self):
        self.session.flush()
        for form in (self.m.lorePanel.card, self.m.lorePanel.form):
            if form.page and form.page.dirty:
                self.m.lorePanel.show()
                self.m.lorePanel.statusLine.setText("Unsaved Lore changes. Resolve them before switching.")
                return False
        return True

    def beforeClose(self):
        # Unsaved Lore edits never block closing the book: the Lore session keeps them,
        # refuses to follow a project switch, and the window close waits until they are
        # resolved (sidepanel.py). flushLore only brings the unsaved form to the front.
        self.flushLore()
        self.remember()
        self.bar.hide()
        return True

    def draftPath(self):
        path = self.m.studio._novelPath()
        if path and self.ed.docHandle:
            digest = sha256((str(path).casefold()+"/"+self.ed.docHandle).encode()).hexdigest()
            return self.session.settings.path.parent / "studio-recovery" / (digest+".txt")
        return None

    def failedSave(self, text):
        path = self.draftPath()
        if not path:
            return
        try:
            path.parent.mkdir(exist_ok=True)
            file = QSaveFile(str(path))
            data = text.encode("utf-8")
            if not (file.open(QIODevice.OpenModeFlag.WriteOnly) and file.write(data) == len(data) and file.commit()):
                raise OSError(file.errorString())
            self.info.setText("Save failed. A local recovery draft is available.")
        except OSError:
            self.info.setText("Save failed. No recovery copy could be written. Keep this document open.")
        self.retry.show()
        self.restore.hide()
        self.bar.show()

    def saved(self, *_):
        path = self.draftPath()
        if path and path.exists():
            try:
                if path.read_text(encoding="utf-8") == self.ed.getText():
                    path.unlink()
            except OSError:
                return
        self.bar.hide()

    def checkDraft(self):
        self.bar.hide()
        path = self.draftPath()
        if path and path.is_file():
            self.info.setText("A recovery draft exists for this document. Recovery is undoable.")
            self.restore.show()
            self.retry.hide()
            self.bar.show()

    def recover(self):
        path = self.draftPath()
        if not path or self.ed.isReadOnly() or self.ed.docChanged:
            self.info.setText("Save your current edits before recovering a draft.")
            return
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            self.info.setText(str(error))
            return
        self.m.reading.choose("Source")
        c = self.ed.textCursor()
        c.select(QTextCursor.SelectionType.Document)
        c.insertText(text)
        self.ed.setTextCursor(c)
        self.bar.hide()
        self.ed.setFocus()

    def collapse(self, i):
        if i >= 0:
            self.tabs.removeTab(i)
        if not self.tabs.count():
            self.dock.hide()

    def projectChanged(self):
        if "Preferences" in self.openForms:
            self.openForms["Preferences"].widget().reloadProject()
        for key in list(self.openForms):
            if key != "Preferences":
                self.drop(key)

    def drop(self, key):
        widget = self.openForms.pop(key, None)
        if widget:
            self.collapse(self.tabs.indexOf(widget))
            widget.deleteLater()

    def showForm(self, name, create):
        if SHARED.focusMode:
            self.m.toggleFocusMode()
        if self.m.library.saved is not None:
            self.m.library.dismiss()
        if self.railState is None:
            self.railState = self.m.saveState(5)
            self.m.lorePanel.hide()
            self.m.syntaxPanel.hide()
        if name not in self.openForms:
            form = create()
            form.setWindowFlags(Qt.WindowType.Widget)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(form)
            self.openForms[name] = scroll
            if hasattr(form, "finished"):
                form.finished.connect(lambda result: self.done(name, result))
        page = self.openForms[name]
        if self.tabs.indexOf(page) < 0:
            self.tabs.addTab(page, name)
        self.tabs.setCurrentWidget(page)
        self.dock.show()
        self.dock.raise_()
        self.m.resizeDocks([self.dock], [360], Qt.Orientation.Horizontal)
        page.widget().show()
        return page.widget()

    def done(self, name, result):
        self.drop(name)
        if result:
            self.m.studioBar.refreshBooks()

    def preferences(self):
        from scriptorium.preferences import Preferences
        return self.showForm("Preferences", lambda: Preferences(self))
