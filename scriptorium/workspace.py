"""Studio-specific controls, isolated from manuscript storage and parsing."""
from PyQt6.QtCore import QObject, Qt, QSize, QTimer, QEvent
from PyQt6.QtGui import QActionGroup, QIcon, QPixmap
from PyQt6.QtWidgets import QMenu, QComboBox, QToolButton, QWidget, QScrollArea, QFrame, QSizePolicy

from novelwriter import CONFIG, SHARED
from novelwriter.enum import nwTheme
from scriptorium.design import ASSETS, THEMES, UI, controlStyle, menuStyle


class StudioWorkspace(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.menu = QMenu("Studio", main.mainMenu)
        main.mainMenu.insertMenu(main.mainMenu.helpMenu.menuAction(), self.menu)
        for area in (self.menu, main.studioBar, main.lorePanel, main.syntaxPanel):
            area.setStyleSheet(controlStyle())
        self.appearance = self.menu.addMenu("Appearance")
        self.themeGroup = QActionGroup(self.appearance)
        for label in (*THEMES, "System"):
            action = self.appearance.addAction(label)
            action.setCheckable(True)
            self.themeGroup.addAction(action)
            action.triggered.connect(lambda checked, name=label: self.chooseTheme(name))
        self.appearance.aboutToShow.connect(self.reflectTheme)
        self.applyPalette()
        self.reflectTheme()
        self.configureToolbar()
        self.configureLayout()

    def applyPalette(self):
        for area in (self.menu, self.main.studioBar, self.main.lorePanel, self.main.syntaxPanel):
            area.setStyleSheet("")
            area.setPalette(self.main.palette())
            area.setStyleSheet(controlStyle())
        self.main.mainMenu.setStyleSheet(menuStyle(self.main.palette()))
        if tools := getattr(self.main, "toolsPanel", None):
            tools.refreshStyle()
        if reading := getattr(self.main, "reading", None):
            reading.styleButton()
            reading.changed()
        highlighter = self.main.docEditor.document().syntaxHighlighter
        highlighter.initHighlighter()
        highlighter.rehighlight()

    def reflectTheme(self):
        selected = CONFIG.darkTheme if CONFIG.themeMode == nwTheme.DARK else CONFIG.lightTheme
        for action in self.themeGroup.actions():
            active = (action.text() == "System" if CONFIG.themeMode == nwTheme.AUTO
                      else THEMES.get(action.text()) == selected)
            action.setChecked(active)

    def chooseTheme(self, name):
        if name == "System":
            CONFIG.themeMode = nwTheme.AUTO
        elif name == "Dark":
            CONFIG.darkTheme = THEMES[name]
            CONFIG.themeMode = nwTheme.DARK
        else:
            CONFIG.lightTheme = THEMES[name]
            CONFIG.themeMode = nwTheme.LIGHT
        self.main.refreshThemeColors(syntax=True, force=True)
        self.applyPalette()
        self.refreshIcons()
        self.reflectTheme()



    def configureToolbar(self):
        bar = self.main.studioBar
        bar.setMinimumHeight(UI.toolbar)
        bar.setIconSize(QSize(UI.icon, UI.icon))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for combo, length in ((bar.projectBox, 12), (bar.bookBox, 16)):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(length)
            combo.setMaximumWidth(250)
            combo.currentTextChanged.connect(combo.setToolTip)
            combo.setToolTip(combo.currentText())
        self.booksMenu = QMenu("Books", bar)
        self.bookCommands = []
        for button, label in ((bar.newBook, "New book"), (bar.arrange, "Manage books"),
                              (bar.addChapterButton, "Add chapter")):
            action = self.booksMenu.addAction(label)
            action.triggered.connect(button.click)
            self.bookCommands.append((action, button))
        self.booksMenu.aboutToShow.connect(self.syncBooks)
        self.booksButton = QToolButton(bar)
        self.booksButton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.booksButton.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.booksButton.setIconSize(bar.iconSize())
        bar.checkButton.setIconSize(bar.iconSize())
        self.booksButton.setMenu(self.booksMenu)
        self.booksButton.setText("Books")
        self.booksButton.setAccessibleName("Book actions")
        oldActions = [a for a in bar.actions() if bar.widgetForAction(a) in
                      (bar.newBook, bar.arrange, bar.addChapterButton)]
        bar.insertWidget(oldActions[0], self.booksButton)
        for old in oldActions:
            old.setVisible(False)
        self.refAction = bar.addAction("References")
        self.refAction.triggered.connect(self.toggleReferences)
        self.focusAction = bar.addAction("Focus")
        self.focusAction.triggered.connect(self.main.toggleFocusMode)
        self.menu.addSeparator()
        for dock in (self.main.lorePanel, self.main.syntaxPanel):
            self.menu.addAction(dock.toggleViewAction())
        self.menu.addAction(self.focusAction)
        self.refreshIcons()

    def syncBooks(self):
        for action, button in self.bookCommands:
            action.setEnabled(button.isEnabled())

    def refreshIcons(self):
        colour = self.main.palette().windowText().color().name()

        def icon(name):
            svg = (ASSETS / (name + ".svg")).read_text(encoding="utf-8").replace("currentColor", colour)
            image = QPixmap()
            image.loadFromData(svg.encode(), "SVG")
            return QIcon(image)

        self.booksButton.setIcon(icon("book-series"))
        self.main.studioBar.checkButton.setIcon(icon("check-scene"))
        self.refAction.setIcon(icon("panel-right"))
        self.appearance.setIcon(icon("contrast"))
        for (action, _), name in zip(self.bookCommands, ("file-plus", "book", "folder-plus")):
            action.setIcon(icon(name))

    def toggleReferences(self):
        if getattr(self.main, "toolsPanel", None) and self.main.toolsPanel.dock.isVisible():
            self.main.toolsPanel.dock.hide()
            return
        panels = self.main.lorePanel, self.main.syntaxPanel
        visible = any(not dock.isHidden() for dock in panels)
        if visible:
            self._shown = tuple(not dock.isHidden() for dock in panels)
        for dock, show in zip(panels, getattr(self, "_shown", (True, True))):
            dock.setVisible(not visible and show)


    def configureLayout(self):
        main = self.main
        # A hidden Story page otherwise sets the minimum width of the entire stack.
        story = main.storyView
        story.outerBox.removeItem(story.topBox)
        strip = QWidget()
        strip.setLayout(story.topBox)
        scroller = QScrollArea(story)
        scroller.setFrameShape(QFrame.Shape.NoFrame)
        scroller.setWidgetResizable(True)
        scroller.setWidget(strip)
        scroller.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroller.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        scroller.setFixedHeight(strip.sizeHint().height() + scroller.horizontalScrollBar().sizeHint().height())
        story.outerBox.insertWidget(0, scroller)
        self.storyControls = scroller
        self._focusState = None
        self._compact = None
        self._treeWasShown = False
        self.layoutTimer = QTimer(self)
        self.layoutTimer.setSingleShot(True)
        self.layoutTimer.timeout.connect(self.adapt)
        main.lorePanel.session.projectChanged.connect(lambda *_: self.layoutTimer.start(0))
        main.installEventFilter(self)
        SHARED.focusModeChanged.connect(self.focusChanged)
        self.layoutTimer.start(0)

    def eventFilter(self, watched, event):
        if watched is self.main:
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
                self.layoutTimer.start(0)
            elif event.type() == QEvent.Type.PaletteChange:
                self.main.mainMenu.setStyleSheet(menuStyle(self.main.palette()))
                self.refreshIcons()
        return False

    def adapt(self):
        main = self.main
        if SHARED.focusMode or self._focusState is not None:
            return
        compact = main.width() < UI.compact and main.lorePanel.session.index is not None
        if self._compact == compact:
            return
        self._compact = compact
        if compact:
            self._treeWasShown = not main.treePane.isHidden()
            main.treePane.hide()
        elif self._treeWasShown:
            main.treePane.show()
        main.resizeDocks([main.lorePanel], [336 if compact else UI.references], Qt.Orientation.Horizontal)

    def focusChanged(self, active):
        main = self.main
        controls = main.studioBar, main.lorePanel, main.syntaxPanel
        if active and self._focusState is None:
            self._focusState = tuple(not w.isHidden() for w in controls)
            for widget in controls:
                widget.hide()
        elif not active and self._focusState is not None:
            for widget, shown in zip(controls, self._focusState):
                widget.setVisible(shown)
            self._focusState = None
            self.layoutTimer.start(0)
