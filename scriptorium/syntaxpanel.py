"""Syntax corner: searchable drop-downs of novelWriter syntax; expand commands to preview examples."""

from __future__ import annotations

import re
import json
from scriptorium.project import Settings

from dataclasses import dataclass

from PyQt6.QtCore import QEvent, QSettings, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut, QTextCursor
from PyQt6.QtWidgets import (
    QDockWidget, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget, QFrame, QPushButton, QSizePolicy, QComboBox, QToolButton, QApplication, QMenu,
)

ROLE = Qt.ItemDataRole.UserRole
SHORTCUT = "Ctrl+Shift+Y"
_HEADING = re.compile(r"^#{1,4}!? ")


@dataclass(frozen=True)
class Entry:
    label: str
    shown: str          # syntax as displayed
    kind: str           # wrap | line | block | insert | footnote | help
    before: str = ""
    after: str = ""
    words: str = ""     # search synonyms
    example: str = ""
    result: str = ""


E = Entry
CATALOGUE: dict[str, list[Entry]] = {
    "Structure": [
        E("Part", "# ", "line",
          before="# ",
          words="partition act heading",
          example="# Part One",
          result="Part heading · Part One"),
        E("Chapter", "## ", "line",
          before="## ",
          words="heading",
          example="## The Long Road",
          result="Chapter heading · The Long Road"),
        E("Scene", "### ", "line",
          before="### ",
          words="heading",
          example="### At the gate",
          result="Scene heading · At the gate"),
        E("Section", "#### ", "line",
          before="#### ",
          words="heading",
          example="#### Later",
          result="Section heading · Later"),
        E("Novel title", "#! ", "line",
          before="#! ",
          words="cover title heading",
          example="#! The Ashen Cycle",
          result="Novel title · The Ashen Cycle"),
        E("Unnumbered chapter", "##! ", "line",
          before="##! ",
          words="prologue epilogue heading",
          example="##! Prologue",
          result="Chapter heading without a number"),
        E("Hard scene break", "###! ", "line",
          before="###! ",
          words="alternative scene heading",
          example="###! Meanwhile",
          result="Start a new scene with a hard break."),
    ],
    "Text style": [
        E("Italic", "_text_", "wrap",
          before="_",
          after="_",
          words="emphasis italics",
          example="_whispered_",
          result="<em>whispered</em>"),
        E("Bold", "**text**", "wrap",
          before="**",
          after="**",
          words="strong",
          example="**never**",
          result="<strong>never</strong>"),
        E("Strikethrough", "~~text~~", "wrap",
          before="~~",
          after="~~",
          words="strike delete",
          example="~~old~~",
          result="<s>old</s>"),
        E("Highlight", "==text==", "wrap",
          before="==",
          after="==",
          words="mark",
          example="==check this==",
          result="<span style=\"background-color:#E9CA93;color:#272724\">check this</span>"),
        E("Underline", "[u]text[/u]", "wrap",
          before="[u]",
          after="[/u]",
          example="[u]signed[/u]",
          result="<u>signed</u>"),
        E("Superscript", "[sup]text[/sup]", "wrap",
          before="[sup]",
          after="[/sup]",
          example="1[sup]st[/sup]",
          result="1<sup>st</sup>"),
        E("Subscript", "[sub]text[/sub]", "wrap",
          before="[sub]",
          after="[/sub]",
          example="H[sub]2[/sub]O",
          result="H<sub>2</sub>O"),
        E("Line break", "[br]", "insert",
          before="[br]",
          words="newline forced break",
          example="One[br]Two",
          result="One<br>Two"),
        E("Literal asterisk", "\\*", "insert",
          before="\\*",
          words="escape symbol",
          example="\\*",
          result="Literal *"),
    ],
    "Layout & spacing": [
        E("Centre", ">> text <<", "line",
          before=">> ",
          after=" <<",
          words="center middle align",
          example=">> The crossing <<",
          result="<div style=\"text-align:center\">The crossing</div>"),
        E("Right", ">> text", "line",
          before=">> ",
          words="align right",
          example=">> Mira",
          result="<div style=\"text-align:right\">Mira</div>"),
        E("Left", "text <<", "line",
          after=" <<",
          words="align left",
          example="Verse line <<",
          result="Verse line"),
        E("Indent left", "> text", "line",
          before="> ",
          words="indentation margin quote",
          example="> A letter",
          result="Indent the left margin of this line."),
        E("Indent right", "text <", "line",
          after=" <",
          words="indentation margin",
          example="A letter <",
          result="Indent the right margin of this line."),
        E("Indent both", "> text <", "line",
          before="> ",
          after=" <",
          words="indentation margin quote block",
          example="> A letter <",
          result="Inset the line on both sides."),
        E("Blank line", "[vspace]", "block",
          before="[vspace]",
          words="space gap vertical",
          example="[vspace]",
          result="Leave one blank line."),
        E("Several blank lines", "[vspace:3]", "block",
          before="[vspace:3]",
          words="space gap vertical",
          example="[vspace:3]",
          result="Leave three blank lines."),
        E("Page break", "[new page]", "block",
          before="[new page]",
          words="new page",
          example="[new page]",
          result="Start the next passage on a new page."),
    ],
    "Comments & notes": [
        E("Private comment", "% text", "line",
          before="% ",
          words="note remark hidden",
          example="% Check the crossing time",
          result="Private reminder for the author."),
        E("Synopsis", "%Synopsis: ", "line",
          before="%Synopsis: ",
          words="summary outline",
          example="%Synopsis: Mira boards the ferry.",
          result="Summarise the scene."),
        E("Short description", "%Short: ", "line",
          before="%Short: ",
          words="description summary",
          example="%Short: A late crossing",
          result="Provide a brief description."),
        E("Story beat", "%Story.Beat: ", "line",
          before="%Story.Beat: ",
          words="structure plot",
          example="%Story.Beat: The key is lost",
          result="Record a turning point."),
        E("Note", "%Note.Term: ", "line",
          before="%Note.Term: ",
          words="consistency todo",
          example="%Note.Term: Ashwoman",
          result="Track a term for consistency."),
        E("Ignore text", "%~ text", "line",
          before="%~ ",
          words="hide exclude cut",
          example="%~ Earlier draft",
          result="Exclude this text from the passage."),
        E("Footnote", "[footnote:key]", "footnote",
          words="reference endnote",
          example="The ferry[footnote:fn1]\n\n%Footnote.fn1: Last boat at dusk.",
          result="Connect a note to its marker with the same key."),
    ],
    "Tags & references": [
        E("Define tag", "@tag: ", "line",
          before="@tag: ",
          words="name identifier",
          example="@tag: Mira",
          result="Define the tag Mira."),
        E("Point of view", "@pov: ", "line",
          before="@pov: ",
          words="pov narrator",
          example="@pov: Mira",
          result="Use Mira’s point of view."),
        E("Focus", "@focus: ", "line",
          before="@focus: ",
          words="character",
          example="@focus: Kael",
          result="Identify Kael as the focus."),
        E("Characters", "@char: ", "line",
          before="@char: ",
          words="cast people",
          example="@char: Mira, Kael",
          result="List the characters present."),
        E("Location", "@location: ", "line",
          before="@location: ",
          words="place setting",
          example="@location: Emberfall",
          result="Set the location to Emberfall."),
        E("Plot", "@plot: ", "line",
          before="@plot: ",
          words="subplot thread",
          example="@plot: Crossing",
          result="Connect the scene to a plot thread."),
        E("Timeline", "@time: ", "line",
          before="@time: ",
          words="when date",
          example="@time: Dusk",
          result="Associate a timeline tag."),
        E("Object", "@object: ", "line",
          before="@object: ",
          words="item prop",
          example="@object: Key",
          result="Reference the key."),
        E("Entity", "@entity: ", "line",
          before="@entity: ",
          words="organisation group",
          example="@entity: River Guild",
          result="Link the River Guild."),
        E("Mentioned", "@mention: ", "line",
          before="@mention: ",
          words="referenced absent",
          example="@mention: John",
          result="Mention a character who is absent."),
        E("Link to scene", "@story: ", "line",
          before="@story: ",
          words="chapter reference",
          example="@story: Arrival",
          result="Reference the scene tagged Arrival."),
    ],
    "Lists & links": [
        E("Bullet", "* item", "line",
          before="* ",
          words="list point",
          example="* Ferry ticket",
          result="• Ferry ticket"),
        E("Numbered", "#. item", "line",
          before="#. ",
          words="list number ordered",
          example="#. First crossing",
          result="1. First crossing"),
        E("Link", "[text](url)", "wrap",
          before="[",
          after="](https://)",
          words="url web hyperlink",
          example="[Map](https://example.org)",
          result="<span style=\"text-decoration:underline\">Map</span> · external link"),
        E("Literal hash", "\\#", "insert",
          before="\\#",
          words="escape symbol",
          example="\\#",
          result="Literal #"),
    ],
    "Word counts": [
        E("Words in text", "[field:textWords]", "insert",
          before="[field:textWords]",
          words="count",
          example="[field:textWords]",
          result="Word count for the text."),
        E("All words", "[field:allWords]", "insert",
          before="[field:allWords]",
          words="count",
          example="[field:allWords]",
          result="Total word count."),
        E("Characters", "[field:textChars]", "insert",
          before="[field:textChars]",
          words="count letters",
          example="[field:textChars]",
          result="Character count in the text."),
        E("Paragraphs", "[field:paragraphCount]", "insert",
          before="[field:paragraphCount]",
          words="count",
          example="[field:paragraphCount]",
          result="Number of paragraphs."),
        E("Headings", "[field:titleCount]", "insert",
          before="[field:titleCount]",
          words="count",
          example="[field:titleCount]",
          result="Number of headings."),
    ],
    "Studio": [
        E("Lore names", "automatic", "help",
          words="highlight character mention alias @john1",
          example="@john1 waited at the gate.",
          result="Add john1 as a Lore alias. Clean shows the profile name."),
        E("Pin a profile", "Ctrl+click", "help",
          words="side panel card",
          example="Ctrl + click Mira",
          result="Pin the highlighted character’s profile in Studio."),
        E("Grammar help", "right-click", "help",
          words="harper suggestion ignore",
          example="Right-click a blue underline",
          result="Review suggestions or add a word in Studio."),
    ],
}


def matches(entry: Entry, query: str) -> bool:
    q = query.casefold().strip()
    hay = f"{entry.label} {entry.shown} {entry.words} {entry.example}".casefold()
    return all(w in hay for w in q.split())


def apply(editor: QPlainTextEdit, entry: Entry) -> bool:
    """Insert entry at the editor cursor as one undo step. Returns False if nothing was inserted."""
    if entry.kind == "help" or editor.isReadOnly():
        return False
    c = editor.textCursor()
    c.beginEditBlock()
    if entry.kind == "wrap":
        text = c.selectedText()
        c.insertText(entry.before + text + entry.after)
        if not text:
            c.movePosition(QTextCursor.MoveOperation.Left, n=len(entry.after))
    elif entry.kind in ("insert", "snippet"):
        c.insertText(entry.before)
    elif entry.kind == "line":
        block = c.block()
        line = block.text()
        if entry.before.startswith("#") and entry.before != "#. ":
            line = _HEADING.sub("", line)
        if entry.before and line.startswith(entry.before):
            entry_before = ""
        else:
            entry_before = entry.before
        new = entry_before + line + (entry.after if entry.after and not line.endswith(entry.after) else "")
        pos = c.positionInBlock() - (len(block.text()) - len(line))
        c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        c.insertText(new)
        c.setPosition(block.position() + max(0, min(len(entry_before) + pos, len(new) - len(entry.after))))
    elif entry.kind == "block":
        c.clearSelection()
        if c.block().text().strip():
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            c.insertText("\n\n")
        c.insertText(entry.before + "\n\n")
    elif entry.kind == "footnote":
        key = _footnoteKey(editor)
        c.clearSelection()
        c.insertText(f"[footnote:{key}]")
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        c.insertText(f"\n\n%Footnote.{key}: ")
    c.endEditBlock()
    editor.setTextCursor(c)
    editor.setFocus()
    return True


def _footnoteKey(editor: QPlainTextEdit) -> str:
    text = editor.toPlainText()
    n = 1
    while f"[footnote:fn{n}]" in text or f"%Footnote.fn{n}:" in text:
        n += 1
    return f"fn{n}"


class _SyntaxTree(QTreeWidget):
    enterPressed = pyqtSignal(QTreeWidgetItem, int)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        preferred = self.fontMetrics().horizontalAdvance("Unnumbered chapter") + 2 * self.indentation() + 10
        self.setColumnWidth(0, min(preferred, self.viewport().width() * 2 // 3))

    def keyPressEvent(self, event) -> None:
        item = self.currentItem()
        if item and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.enterPressed.emit(item, 0)
            return
        super().keyPressEvent(event)


class SyntaxPanel(QDockWidget):

    inserted = pyqtSignal(str)

    def __init__(self, main: QMainWindow, editor: QPlainTextEdit, below: QDockWidget | None = None) -> None:
        super().__init__("Syntax", main)
        self.setObjectName("ScriptoriumSyntaxPanel")
        self.editor = editor
        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search syntax and examples")
        self.search.setPlaceholderText("Search syntax and examples")
        self.search.setToolTip(f"Search syntax ({SHORTCUT})")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.insertTop)
        row = QHBoxLayout()
        row.addWidget(self.search, 1)
        self.prefs = QSettings(str(Settings().path.with_name("studio-syntax.ini")), QSettings.Format.IniFormat)
        self.pins = self._load("pins", [])
        self.recent = self._load("recent", [])
        self.snippets = self._load("snippets", {})
        self.view = QComboBox()
        self.view.setMinimumContentsLength(8)
        self.view.addItems(["All", "Pinned", "Recent", "Snippets"])
        self.view.setAccessibleName("Syntax collection")
        self.view.currentIndexChanged.connect(self._switch)
        row.addWidget(self.view)
        options = self.optionsButton = QToolButton()
        options.setText("...")
        options.setAccessibleName("Syntax options")
        options.setToolTip(f"Syntax options. Search with {SHORTCUT}")
        options.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(options)
        options.setMenu(menu)
        menu.addAction("New snippet").triggered.connect(self.newSnippet)
        self.doubleClick = menu.addAction("Double-click inserts")
        self.doubleClick.setCheckable(True)
        self.doubleClick.setChecked(self.prefs.value("double", True, type=bool))
        self.doubleClick.toggled.connect(self._doubleChanged)
        menu.addAction("Clear recent commands").triggered.connect(self.clearRecent)
        menu.addSeparator()
        menu.addAction(f"Search   {SHORTCUT}").triggered.connect(self.focusSearch)
        row.addWidget(options)
        lay.addLayout(row)
        self.form = QWidget()
        form = QVBoxLayout(self.form)
        form.setContentsMargins(0, 0, 0, 0)
        self.titleEdit = QLineEdit()
        self.titleEdit.setMaxLength(60)
        self.titleEdit.setPlaceholderText("Snippet name")
        self.titleEdit.setAccessibleName("Snippet name")
        self.bodyEdit = QPlainTextEdit()
        self.bodyEdit.setMinimumHeight(40)
        self.bodyEdit.setPlaceholderText("Reusable text or syntax")
        self.bodyEdit.setAccessibleName("Snippet text")
        form.addWidget(self.titleEdit)
        form.addWidget(self.bodyEdit, 1)
        actions = QHBoxLayout()
        form.addLayout(actions)
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.endForm)
        self.save = QPushButton("Save snippet")
        self.save.clicked.connect(self.saveSnippet)
        actions.addWidget(self.cancel)
        actions.addWidget(self.save)
        lay.addWidget(self.form, 1)
        self.form.hide()
        self.tree = _SyntaxTree()
        self.tree.setAccessibleName("Syntax commands")
        self.tree.setFrameShape(QTreeWidget.Shape.NoFrame)
        self.tree.setIndentation(self.fontMetrics().height())
        self.tree.setStyleSheet("QTreeWidget::item { padding: 4px 0; }")
        self.tree.setVerticalScrollMode(QTreeWidget.ScrollMode.ScrollPerPixel)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setMouseTracking(True)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.setHorizontalScrollMode(QTreeWidget.ScrollMode.ScrollPerPixel)
        self.tree.itemDoubleClicked.connect(self._double)
        self.tree.viewport().installEventFilter(self)
        self._resizeTimer = QTimer(self)
        self._resizeTimer.setSingleShot(True)
        self._resizeTimer.timeout.connect(self._fitExamples)
        self._revealTimer = QTimer(self)
        self._revealTimer.setSingleShot(True)
        self._revealTimer.timeout.connect(self._reveal)
        self._examples = []
        self.tree.enterPressed.connect(self._keyboard)
        self.tree.itemExpanded.connect(self._expanded)
        lay.addWidget(self.tree, 1)
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.setWidget(body)

        self._catalogue = {e.label: e for group in CATALOGUE.values() for e in group}
        self._buildTree()

        main.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        if below is not None:
            main.splitDockWidget(below, self, Qt.Orientation.Vertical)
        self._shortcut = QShortcut(QKeySequence(SHORTCUT), main)
        self._shortcut.activated.connect(self.focusSearch)

    def _buildTree(self):
        self._revealTimer.stop()
        self._examples.clear()
        self.tree.clear()
        groups = CATALOGUE
        view = self.view.currentText()
        if view == "Snippets":
            groups = {view: [Entry(name, "Snippet", "snippet", before=value, example=value,
                                   result="Inserts the saved text.")
                             for name, value in self.snippets.items()]}
        elif view != "All":
            names = self.pins if view == "Pinned" else self.recent
            groups = {view: [self._catalogue[n] for n in names if n in self._catalogue]}
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        for cat, entries in groups.items():
            top = QTreeWidgetItem([cat, str(len(entries))])
            heading = self.tree.font()
            heading.setBold(True)
            top.setFont(0, heading)
            top.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for e in entries:
                it = QTreeWidgetItem([e.label, e.shown])
                it.setData(0, ROLE, e)
                it.setFont(1, mono)
                tip = e.example or f"Inserts {e.shown}"
                it.setToolTip(0, tip)
                it.setToolTip(1, tip)
                top.addChild(it)
                preview = QTreeWidgetItem()
                preview.setFlags(Qt.ItemFlag.ItemIsEnabled)
                preview.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"Example: {e.example}")
                it.addChild(preview)
            self.tree.addTopLevelItem(top)
            for j, entry in enumerate(entries):
                preview = top.child(j).child(0)
                preview.setFirstColumnSpanned(True)
                self._buildExample(preview, entry, mono)
        self._resizeTimer.start(0)
        self.tree.setColumnWidth(1, self.tree.header().minimumSectionSize())
        self.filter(self.search.text())

    def _buildExample(self, item, entry: Entry, mono: QFont) -> None:
        box = QFrame()
        box.setAutoFillBackground(True)
        box.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 5, 6, 8)
        layout.setSpacing(5)
        for text, rich in (("Example", False), (entry.example, False), (entry.result, True)):
            label = QLabel()
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
            label.setText(text)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            if text == entry.example:
                label.setFont(mono)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(label)
        actions = QHBoxLayout()
        actions.setSpacing(2)
        layout.insertLayout(0, actions)
        if entry.kind != "help":
            button = QPushButton("Insert")
            button.setAutoDefault(False)
            button.setAccessibleName(f"Insert {entry.label}")
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.clicked.connect(lambda _checked=False, e=entry: self.insert(e))
            actions.addWidget(button)
        copy = QToolButton()
        copy.setText("Copy")
        copy.setAccessibleName(f"Copy example for {entry.label}")
        copy.setToolTip("Copy example text")
        copy.clicked.connect(lambda _: self.copyExample(entry))
        actions.addWidget(copy)
        if entry.kind == "snippet":
            actions = QHBoxLayout()
            actions.setSpacing(2)
            layout.insertLayout(1, actions)
            edit = QToolButton()
            edit.setText("Edit")
            edit.clicked.connect(lambda _: self.newSnippet(entry.label))
            actions.addWidget(edit)
            remove = QToolButton()
            remove.setText("Remove")
            remove.clicked.connect(lambda _: self.removeSnippet(entry.label, remove))
            actions.addWidget(remove)
        else:
            pin = QToolButton()
            pin.setText("Unpin" if entry.label in self.pins else "Pin")
            pin.clicked.connect(lambda _: self.togglePin(entry.label, pin))
            actions.addWidget(pin)
        self.tree.setItemWidget(item, 0, box)
        self._examples.append((item, box))

    def _fitExamples(self) -> None:
        width = max(80, self.tree.viewport().width() - 3 * self.tree.indentation() - 6)
        for item, box in self._examples:
            if item.parent().isExpanded():
                height = box.layout().totalHeightForWidth(width)
                item.setSizeHint(0, QSize(1, max(height, box.minimumSizeHint().height()) + 6))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and obj is self.tree.viewport():
            self._resizeTimer.start(0)
        return super().eventFilter(obj, event)

    def focusSearch(self) -> None:
        self.show()
        self.raise_()
        if self.form.isVisible():
            self.bodyEdit.setFocus()
            return
        self.search.setFocus()
        self.search.selectAll()

    def _reveal(self):
        item = self._revealItem
        if item.isExpanded() and not item.isHidden() and item.parent().isExpanded():
            self.tree.scrollToItem(item, QTreeWidget.ScrollHint.PositionAtTop)

    def _expanded(self, item: QTreeWidgetItem) -> None:
        if item.parent() is not None:
            self._fitExamples()
            self._revealItem = item
            self._revealTimer.start(QApplication.doubleClickInterval()+30)
            return
        if self.search.text().strip() or self.view.currentIndex():
            return
        for i in range(self.tree.topLevelItemCount()):
            other = self.tree.topLevelItem(i)
            if other is not item and other is not None:
                other.setExpanded(False)

    def filter(self, text: str) -> None:
        q = text.strip()
        total = 0
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            assert top is not None
            shown = 0
            for j in range(top.childCount()):
                child = top.child(j)
                assert child is not None
                hit = not q or matches(child.data(0, ROLE), q)
                child.setHidden(not hit)
                shown += hit
            total += shown
            top.setText(1, str(shown))
            top.setHidden(shown == 0)
            top.setExpanded(bool(q or self.view.currentIndex()) and shown > 0)
        if not q and not total:
            self.hint.setText({"Pinned": "Open an example in All and choose Pin.",
                               "Recent": "Inserted commands appear here.",
                               "Snippets": "Choose New snippet in the options menu."}.get(self.view.currentText(), ""))
        elif not q:
            action = "Double-click or press Enter" if self.doubleClick.isChecked() else "Press Enter"
            self.hint.setText(f"Click for examples. {action} to insert.")
        elif not total:
            self.hint.setText("No matches. Try a command name or symbol.")
        else:
            count = "1 match" if total == 1 else f"{total} matches"
            self.hint.setText(f"{count} · Enter inserts the first result.")

    def visibleEntries(self) -> list[Entry]:
        out = []
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top is None or top.isHidden():
                continue
            for j in range(top.childCount()):
                child = top.child(j)
                if child is not None and not child.isHidden():
                    out.append(child.data(0, ROLE))
        return out

    def insertTop(self) -> None:
        if self.form.isHidden() and self.search.text().strip() and (hits := self.visibleEntries()):
            if hits[0].kind == "help":
                for item, _ in self._examples:
                    if item.parent().data(0, ROLE) == hits[0]:
                        item.parent().setExpanded(True)
                        self.tree.scrollToItem(item.parent())
                        break
            else:
                self.insert(hits[0])


    def insert(self, entry: Entry) -> bool:
        reading = getattr(self.editor, "reading", None)
        if reading and reading.mode == "Clean":
            self.hint.setText("Choose Source or Live Preview to insert syntax.")
            return False
        ok = apply(self.editor, entry)
        if ok:
            self.hint.setText(f"Inserted {entry.label}")
        else:
            self.hint.setText("Read-only document" if self.editor.isReadOnly() else entry.example)
        if ok:
            if entry.kind != "snippet":
                self.recent = [entry.label] + [n for n in self.recent if n != entry.label][:9]
                self._store("recent", self.recent)
                if self.view.currentText() == "Recent":
                    self._resizeTimer.stop()
                    self._buildTree()
            self.inserted.emit(entry.label)
        return ok

    def _clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        if item.childCount():
            item.setExpanded(not item.isExpanded())

    def _activate(self, item: QTreeWidgetItem, _col: int) -> None:
        entry = item.data(0, ROLE)
        if entry is not None:
            if entry.kind == "help":
                item.setExpanded(True)
            else:
                self.insert(entry)

    def _keyboard(self, item: QTreeWidgetItem, col: int) -> None:
        if item.parent() is None:
            self._clicked(item, col)
        elif not item.isHidden() and not item.parent().isHidden():
            self._activate(item, col)

    def _load(self, key, default):
        try:
            data = json.loads(self.prefs.value(key, "null"))
            if isinstance(data, type(default)) and all(isinstance(n, str) for n in data):
                if not isinstance(data, dict) or all(isinstance(v, str) for v in data.values()):
                    return data
        except (ValueError, TypeError):
            pass
        return default

    def _store(self, key, value):
        self.prefs.setValue(key, json.dumps(value))
        self.prefs.sync()
        if self.prefs.status() != QSettings.Status.NoError:
            self.hint.setText("Could not save syntax preferences. Check folder permissions.")
            return False
        return True

    def _doubleChanged(self, enabled):
        self.prefs.setValue("double", enabled)
        self.prefs.sync()
        self.filter(self.search.text())

    def _double(self, item, col):
        self._revealTimer.stop()
        if self.doubleClick.isChecked():
            self._activate(item, col)
        else:
            item.setExpanded(True)

    def _switch(self):
        self.search.clear()
        self._buildTree()

    def clearRecent(self):
        self.recent.clear()
        self._store("recent", self.recent)
        if self.view.currentText() == "Recent":
            self._buildTree()

    def copyExample(self, entry):
        QApplication.clipboard().setText(entry.example)
        self.hint.setText("Example copied.")

    def togglePin(self, name, button):
        if name in self.pins:
            self.pins.remove(name)
            button.setText("Pin")
        else:
            self.pins.append(name)
            button.setText("Unpin")
        self._store("pins", self.pins)
        if self.view.currentText() == "Pinned":
            self._buildTree()

    def newSnippet(self, name=None):
        if not self.form.isHidden():
            self.titleEdit.setFocus()
            return
        self.original = name if isinstance(name, str) else None
        self.titleEdit.setText(self.original or "")
        self.bodyEdit.setPlainText(self.snippets.get(self.original, ""))
        self.tree.hide()
        self.search.setEnabled(False)
        self.view.setEnabled(False)
        self.form.show()
        self.hint.setText("Stored locally across projects. Insert as plain text.")
        self.titleEdit.setFocus()

    def endForm(self):
        self.form.hide()
        self.view.setEnabled(True)
        self.search.setEnabled(True)
        self.tree.show()
        self.bodyEdit.clear()
        self.filter(self.search.text())

    def saveSnippet(self):
        name = self.titleEdit.text().strip()
        text = self.bodyEdit.toPlainText()
        if not name or not text.strip():
            self.hint.setText("Enter a name and some text.")
            return
        if any(n != self.original and n.casefold() == name.casefold() for n in self.snippets):
            self.hint.setText("That name is already in use.")
            return
        data = dict(self.snippets)
        data.pop(self.original, None)
        data[name] = text
        if not self._store("snippets", data):
            return
        self.snippets = data
        self.endForm()
        if self.view.currentText() == "Snippets":
            self._switch()
        else:
            self.view.setCurrentText("Snippets")
        self.hint.setText("Snippet saved.")

    def removeSnippet(self, name, button):
        if button.text() != "Confirm":
            button.setText("Confirm")
            self.hint.setText("Click Confirm to remove this snippet.")
            timer = QTimer(button)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda: button.setText("Remove"))
            timer.start(4000)
            return
        data = dict(self.snippets)
        data.pop(name, None)
        if self._store("snippets", data):
            self.snippets = data
            self._buildTree()
