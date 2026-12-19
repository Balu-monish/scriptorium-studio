"""Non-destructive editing views. Never rewrite manuscript text."""
import re
from PyQt6.QtCore import QObject, Qt, QTimer, QEvent
from PyQt6.QtGui import QActionGroup, QColor, QFont, QTextCharFormat
from PyQt6.QtWidgets import QMenu, QTextBrowser, QToolButton
from novelwriter import CONFIG, SHARED
from scriptorium.names import MATCHER, HANDLE, DIRECTIVE
from novelwriter.formats.toqdoc import ToQTextDocument

PAIR = re.compile(r"(?<!\\)(\*\*|~~|==|(?<!\w)_)(?=\S)(.+?)(?<!\s)\1(?!\w)")
TAG = re.compile(r"(?<!\\)\[(u|sup|sub|b|i|s)\](.+?)\[/\1\]")
LINK = re.compile(r"(?<!\\)\[([^\]]+)\]\([^)]+\)")


def markers(text):
    if match := re.match(r"^(?:#{1,4}!? |>>? )", text):
        yield match.span()
    if match := re.search(r" <<?$", text):
        yield match.span()
    for pattern, group in ((PAIR, 2), (TAG, 2), (LINK, 1)):
        for match in pattern.finditer(text):
            yield match.start(), match.start(group)
            yield match.end(group), match.end()
    for match in re.finditer(r"\\(?=[*#_~])", text):
        yield match.span()


class Reading(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.editor = main.docEditor
        self.mode = "Source"
        self.last = self.editor.textCursor().block()
        self.editor.document().syntaxHighlighter.reading = self
        self.editor.cursorPositionChanged.connect(self.moved)
        self.button = QToolButton(main.sideBar)
        self.button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.button)
        self.button.setMenu(menu)
        self.button.setAutoRaise(True)
        self.button.setMinimumHeight(30)
        self.styleButton()
        main.sideBar.outerBox.insertWidget(5, self.button)
        self.group = QActionGroup(menu)
        self.actions = {}
        for name, description in (("Source", "Always show syntax"),
                                  ("Live Preview", "Reveal syntax on the current line"),
                                  ("Clean", "Read without syntax")):
            action = menu.addAction(name)
            action.setToolTip(description)
            action.setCheckable(True)
            self.group.addAction(action)
            action.triggered.connect(lambda _, n=name: self.choose(n))
            self.actions[name] = action
        self.preview = QTextBrowser(main.docPanes)
        self.preview.setOpenLinks(False)
        self.preview.setOpenExternalLinks(False)
        self.preview.setFrameShape(QTextBrowser.Shape.NoFrame)
        main.docPanes.installEventFilter(self)
        self.preview.hide()
        self.refresh = QTimer(self)
        self.refresh.setSingleShot(True)
        self.refresh.timeout.connect(self.render)
        self.editor.textChanged.connect(self.changed)
        self.editor.reading = self
        self.editor.installEventFilter(self)
        main.studio.bookChanged.connect(self.bookChanged)
        self.choose("Source")

    def styleButton(self):
        palette = self.main.palette()
        fg = palette.windowText().color().name()
        hover = palette.alternateBase().color().name()
        self.button.setStyleSheet(
            f"QToolButton {{ color: {fg}; border: 0; font-weight: bold; }}"
            f"QToolButton:hover {{ background: {hover}; border-radius: 4px; }}"
            "QToolButton::menu-indicator { image: none; }"
        )

    def bookChanged(self):
        self.choose("Live Preview" if self.main.studio.bookId else "Source")

    def eventFilter(self, obj, event):
        if obj is self.editor and event.type() == QEvent.Type.PaletteChange:
            self.styleButton()
            self.changed()
        if obj is self.editor and event.type() == QEvent.Type.FocusIn and self.mode == "Clean":
            self.choose("Live Preview")
        if obj is self.main.docPanes and event.type() == QEvent.Type.Resize and self.mode == "Clean":
            self.preview.setGeometry(obj.rect())
        return False

    def changed(self):
        if self.mode == "Clean":
            self.refresh.start(60)

    def choose(self, name):
        clean = name == "Clean"
        if clean and not self.editor.docHandle:
            self.actions[self.mode].setChecked(True)
            self.button.setToolTip("Open a document to read it")
            return
        previous = self.mode
        self.mode = name
        self.actions[name].setChecked(True)
        self.button.setText({"Source": "</>", "Live Preview": "Aa", "Clean": "A"}[name])
        self.button.setToolTip("Manuscript view - " + name)
        self.button.setAccessibleName(self.button.toolTip())
        if previous != name:
            self.editor.document().syntaxHighlighter.rehighlight()
        if clean:
            self.render()
        if clean or previous == "Clean":
            self.preview.setGeometry(self.main.docPanes.rect())
            self.preview.raise_()
            self.preview.setVisible(clean)
            (self.preview if clean else self.editor).setFocus()

    def moved(self):
        block = self.editor.textCursor().block()
        if block == self.last:
            return
        old, self.last = self.last, block
        if self.mode == "Live Preview":
            hl = self.editor.document().syntaxHighlighter
            for b in (old, block):
                if b.isValid():
                    hl.rehighlightBlock(b)

    def startsMention(self, text):
        match = HANDLE.match(text)
        return bool(match and not DIRECTIVE.match(text) and match[1].casefold() in MATCHER.handles)

    def format(self, hl, text, offsets):
        if self.mode != "Live Preview" or hl.currentBlock() == self.editor.textCursor().block():
            return
        hidden = QTextCharFormat()
        hidden.setForeground(QColor(Qt.GlobalColor.transparent))
        hidden.setFontPointSize(1)
        hidden.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        hidden.setFontLetterSpacing(1)
        spans = list(markers(text))
        if "@" in text:
            spans.extend((m.start(), m.start()+1) for m in HANDLE.finditer(text)
                         if m[1].casefold() in MATCHER.handles)
        for a, b in spans:
            start, end = (offsets[a], offsets[b]) if offsets else (a, b)
            hl.setFormat(start, end-start, hidden)

    def render(self):
        if self.mode != "Clean":
            return
        if not self.editor.docHandle:
            self.preview.clear()
            return
        text = self.editor.toPlainText()
        try:
            doc = ToQTextDocument(SHARED.project)
            doc.setLanguage(None, SHARED.project.data.isRTL)
            doc.setTextFont(CONFIG.textFont)
            doc.setFixedHeadings(True)
            doc.setLineHeight(CONFIG.lineHeight)
            doc.setTheme(self.main.docViewer._docTheme)
            doc.initDocument()
            doc.setKeywords(False)
            doc.setText(self.editor.docHandle, text or "\n")
            doc.tokenizeText()
            doc.doConvert()
            doc.closeDocument()
            doc.document.setDocumentMargin(30)
            self.preview.setPalette(self.editor.palette())
            self.preview.setDocument(doc.document)
            self.converted = doc
            bar = self.editor.verticalScrollBar()
            target = self.preview.verticalScrollBar()
            target.setValue(round(target.maximum()*bar.value()/max(1, bar.maximum())))
        except Exception:
            self.preview.setPlainText("Preview unavailable. Choose Source to return to the manuscript.")
