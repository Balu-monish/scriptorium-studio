"""Studio preferences and optional, data-only interface translations."""
import json
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QAction, QKeySequence, QShortcut, QFont
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QKeySequenceEdit,
                             QLabel, QPushButton, QWidget)
from scriptorium.grammar import HARPER_DIALECTS
from scriptorium.syntaxpanel import SHORTCUT
from scriptorium.yamlio import StudioError


def packs(root):
    result = {"English": {}}
    for path in sorted((root/"studio-languages").glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                continue
            name, strings = raw.get("language"), raw.get("strings")
            if (isinstance(name, str) and name.strip() and name not in result and isinstance(strings, dict)
                    and all(isinstance(v, str) and v.strip() and "<" not in v and len(v) < 120
                           for v in strings.values())):
                result[name] = strings
        except (ValueError, OSError):
            continue
    return result


def setup(tools):
    m = tools.m
    tools.languages = packs(tools.session.settings.path.parent)
    tools.labels = []
    for obj, getter, setter in [
            (m.studioWorkspace.booksButton, "text", "setText"),
            (m.studioBar.checkButton, "text", "setText"),
            (m.studioWorkspace.refAction, "text", "setText"),
            (m.studioWorkspace.focusAction, "text", "setText"),
            (m.lorePanel.follow, "text", "setText"),
            (m.lorePanel.unpin, "text", "setText"),
            (m.lorePanel.jump, "text", "setText"),
            (m.lorePanel, "windowTitle", "setWindowTitle"),
            (m.syntaxPanel, "windowTitle", "setWindowTitle"),
            (m.syntaxPanel.search, "placeholderText", "setPlaceholderText"),
            (m.library.search, "placeholderText", "setPlaceholderText"),
            (tools.dock, "windowTitle", "setWindowTitle"),
            (tools.retry, "text", "setText"), (tools.restore, "text", "setText")]:
        tools.labels.append((getattr(obj, getter)(), getattr(obj, setter)))
    for action in m.studioWorkspace.menu.actions() + m.studioWorkspace.booksMenu.actions():
        if action.text() and not action.menu():
            tools.labels.append((action.text(), action.setText))
    for widget in m.library.findChildren(QPushButton) + m.library.findChildren(QLabel):
        if widget.text() and widget is not m.library.message:
            tools.labels.append((widget.text(), widget.setText))
    tools.defaultFonts = [(obj, QFont(obj.font())) for obj in
                          (m.library, m.studioBar, m.lorePanel, m.syntaxPanel, tools.dock)]
    m.studioBar.projectBox.setAccessibleName("Current project")
    m.studioBar.bookBox.setAccessibleName("Current book")
    m.library.rows.setAccessibleName("Projects")
    m.library.search.setAccessibleName("Find a project")
    applyOptions(tools)


def applyOptions(tools):
    store = tools.store
    m = tools.m
    strings = tools.languages.get(store.value("ui/pack", "English"), {})
    for label, setter in tools.labels:
        setter(strings.get(label, label))
    large = store.value("ui/large", False, type=bool)
    for widget, base in tools.defaultFonts:
        font = QFont(base)
        if large:
            if font.pointSizeF() > 0:
                font.setPointSizeF(font.pointSizeF()+2)
            else:
                font.setPixelSize(max(14, font.pixelSize()+3))
        widget.setFont(font)
    m.setAnimated(not store.value("ui/reducedMotion", False, type=bool))
    shortcut = store.value("ui/search", SHORTCUT)
    m.syntaxPanel._shortcut.setKey(QKeySequence(shortcut))
    m.syntaxPanel.search.setToolTip(f"Search syntax ({shortcut})")
    options = m.syntaxPanel.optionsButton
    options.setToolTip(f"Syntax options. Search with {shortcut}")
    options.menu().actions()[-1].setText(f"Search   {shortcut}")


def conflict(main, seq):
    modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier
    if seq.isEmpty() or not (seq[0].keyboardModifiers() & modifiers):
        return "Choose a shortcut with Ctrl, Alt or Meta."
    for action in main.findChildren(QAction):
        if any(seq.matches(key) != QKeySequence.SequenceMatch.NoMatch for key in action.shortcuts()):
            return "Already assigned to " + action.text().replace("&", "")
    for key in main.findChildren(QShortcut):
        if key is not main.syntaxPanel._shortcut and seq.matches(key.key()) != QKeySequence.SequenceMatch.NoMatch:
            return "Already assigned to another shortcut."
    return ""


class Preferences(QWidget):
    def __init__(self, tools):
        super().__init__()
        self.tools = tools
        self.store = tools.store
        layout = QFormLayout(self)
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.pack = QComboBox()
        self.pack.addItems(tools.languages.keys())
        self.pack.setCurrentText(self.store.value("ui/pack", "English"))
        layout.addRow("Studio interface", self.pack)
        self.large = QCheckBox("Larger Studio controls")
        self.large.setChecked(self.store.value("ui/large", False, type=bool))
        self.motion = QCheckBox("Reduce dock animation")
        self.motion.setChecked(self.store.value("ui/reducedMotion", False, type=bool))
        layout.addRow(self.large)
        layout.addRow(self.motion)
        self.shortcut = QKeySequenceEdit(tools.m.syntaxPanel._shortcut.key())
        self.shortcut.setMaximumSequenceLength(1)
        layout.addRow("Search syntax", self.shortcut)
        self.mode = QComboBox()
        self.mode.addItems(["Live Preview", "Source", "Clean"])
        self.mode.setCurrentText(self.store.value("ui/defaultMode", "Live Preview"))
        layout.addRow("New workspace view", self.mode)
        self.projectLanguage = QComboBox()
        layout.addRow("Current project language", self.projectLanguage)
        self.reloadProject()
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addRow(self.note)
        self.applyButton = QPushButton("Apply preferences")
        self.applyButton.clicked.connect(self.apply)
        layout.addRow(self.applyButton)
        reset = QPushButton("Reset interface defaults")
        reset.clicked.connect(self.defaults)
        layout.addRow(reset)

    def reloadProject(self):
        self.project = self.tools.session.project
        self.projectLanguage.clear()
        if self.project:
            self.projectLanguage.addItems(list(dict.fromkeys([self.project.language, *HARPER_DIALECTS])))
        self.projectLanguage.setEnabled(bool(self.project))

    def defaults(self):
        self.pack.setCurrentText("English")
        self.large.setChecked(False)
        self.motion.setChecked(False)
        self.mode.setCurrentIndex(0)
        self.shortcut.setKeySequence(QKeySequence(SHORTCUT))
        self.note.setText("Apply to reset interface settings. Project language is separate.")

    def apply(self):
        seq = self.shortcut.keySequence()
        issue = conflict(self.tools.m, seq)
        if issue and seq != self.tools.m.syntaxPanel._shortcut.key():
            self.note.setText(issue)
            return
        project = self.project
        if project is not None and project is self.tools.session.project:
            lang = self.projectLanguage.currentText()
            if lang != project.language:
                old = project.meta.data.get("language")
                project.meta.data["language"] = lang
                try:
                    project.meta.save()
                except (StudioError, OSError) as exc:
                    if old is None:
                        project.meta.data.pop("language", None)
                    else:
                        project.meta.data["language"] = old
                    self.note.setText(str(exc))
                    return
                self.tools.m.studio.grammar.setProject(project)
                if self.tools.m.studio.bookId:
                    self.tools.m.studio._bookOpened(False)
        for key, value in (("pack", self.pack.currentText()), ("large", self.large.isChecked()),
                           ("reducedMotion", self.motion.isChecked()), ("search", seq.toString()),
                           ("defaultMode", self.mode.currentText())):
            self.store.setValue("ui/"+key, value)
        self.store.sync()
        if self.store.status() != QSettings.Status.NoError:
            self.note.setText("Preferences could not be saved.")
            return
        applyOptions(self.tools)
        self.note.setText("Preferences applied.")
