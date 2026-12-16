"""Syntax corner: searchable drop-downs of novelWriter syntax; click inserts at the cursor."""

from __future__ import annotations

import re

from dataclasses import dataclass

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut, QTextCursor
from PyQt6.QtWidgets import (
    QDockWidget, QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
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


E = Entry
CATALOGUE: dict[str, list[Entry]] = {
    "Structure": [
        E("Part", "# ", "line", "# ", words="partition act heading", example="# Part One"),
        E("Chapter", "## ", "line", "## ", words="heading", example="## The Long Road"),
        E("Scene", "### ", "line", "### ", words="heading", example="### At the gate"),
        E("Section", "#### ", "line", "#### ", words="heading", example="#### Later"),
        E("Novel title", "#! ", "line", "#! ", words="cover title heading", example="#! The Ashen Cycle"),
        E("Unnumbered chapter", "##! ", "line", "##! ", words="prologue epilogue heading",
          example="##! Prologue"),
        E("Hard scene break", "###! ", "line", "###! ", words="alternative scene heading",
          example="###! Meanwhile"),
    ],
    "Text style": [
        E("Italic", "_text_", "wrap", "_", "_", "emphasis italics", "_whispered_"),
        E("Bold", "**text**", "wrap", "**", "**", "strong", "**never**"),
        E("Strikethrough", "~~text~~", "wrap", "~~", "~~", "strike delete", "~~old~~"),
        E("Highlight", "==text==", "wrap", "==", "==", "mark", "==check this=="),
        E("Underline", "[u]text[/u]", "wrap", "[u]", "[/u]", "", "[u]signed[/u]"),
        E("Superscript", "[sup]text[/sup]", "wrap", "[sup]", "[/sup]", "", "1[sup]st[/sup]"),
        E("Subscript", "[sub]text[/sub]", "wrap", "[sub]", "[/sub]", "", "H[sub]2[/sub]O"),
        E("Line break", "[br]", "insert", "[br]", words="newline forced break"),
        E("Literal asterisk", "\\*", "insert", "\\*", words="escape symbol"),
    ],
    "Layout & spacing": [
        E("Centre", ">> text <<", "line", ">> ", " <<", "center middle align", ">> * * * <<"),
        E("Right", ">> text", "line", ">> ", "", "align right", ">> — Source"),
        E("Left", "text <<", "line", "", " <<", "align left", "Verse line <<"),
        E("Indent left", "> text", "line", "> ", "", "indentation margin quote", "> A letter"),
        E("Indent right", "text <", "line", "", " <", "indentation margin"),
        E("Indent both", "> text <", "line", "> ", " <", "indentation margin quote block"),
        E("Blank line", "[vspace]", "block", "[vspace]", words="space gap vertical"),
        E("Several blank lines", "[vspace:3]", "block", "[vspace:3]", words="space gap vertical"),
        E("Page break", "[new page]", "block", "[new page]", words="new page"),
    ],
    "Comments & notes": [
        E("Private comment", "% text", "line", "% ", words="note remark hidden"),
        E("Synopsis", "%Synopsis: ", "line", "%Synopsis: ", words="summary outline"),
        E("Short description", "%Short: ", "line", "%Short: ", words="description summary"),
        E("Story beat", "%Story.Beat: ", "line", "%Story.Beat: ", words="structure plot"),
        E("Note", "%Note.Term: ", "line", "%Note.Term: ", words="consistency todo"),
        E("Ignore text", "%~ text", "line", "%~ ", words="hide exclude cut"),
        E("Footnote", "[footnote:key]", "footnote", words="reference endnote"),
    ],
    "Tags & references": [
        E("Define tag", "@tag: ", "line", "@tag: ", words="name identifier"),
        E("Point of view", "@pov: ", "line", "@pov: ", words="pov narrator"),
        E("Focus", "@focus: ", "line", "@focus: ", words="character"),
        E("Characters", "@char: ", "line", "@char: ", words="cast people"),
        E("Location", "@location: ", "line", "@location: ", words="place setting"),
        E("Plot", "@plot: ", "line", "@plot: ", words="subplot thread"),
        E("Timeline", "@time: ", "line", "@time: ", words="when date"),
        E("Object", "@object: ", "line", "@object: ", words="item prop"),
        E("Entity", "@entity: ", "line", "@entity: ", words="organisation group"),
        E("Mentioned", "@mention: ", "line", "@mention: ", words="referenced absent"),
        E("Link to scene", "@story: ", "line", "@story: ", words="chapter reference"),
    ],
    "Lists & links": [
        E("Bullet", "* item", "line", "* ", words="list point"),
        E("Numbered", "#. item", "line", "#. ", words="list number ordered"),
        E("Link", "[text](url)", "wrap", "[", "](https://)", "url web hyperlink"),
        E("Literal hash", "\\#", "insert", "\\#", words="escape symbol"),
    ],
    "Word counts": [
        E("Words in text", "[field:textWords]", "insert", "[field:textWords]", words="count"),
        E("All words", "[field:allWords]", "insert", "[field:allWords]", words="count"),
        E("Characters", "[field:textChars]", "insert", "[field:textChars]", words="count letters"),
        E("Paragraphs", "[field:paragraphCount]", "insert", "[field:paragraphCount]", words="count"),
        E("Headings", "[field:titleCount]", "insert", "[field:titleCount]", words="count"),
    ],
    "Studio": [
        E("Lore names", "automatic", "help", words="highlight character",
          example="Names and aliases from Lore are highlighted as you type."),
        E("Pin a profile", "Ctrl+click", "help", words="side panel card",
          example="Ctrl+click a highlighted name to pin its card."),
        E("Grammar help", "right-click", "help", words="harper suggestion ignore",
          example="Right-click a blue underline for suggestions, Ignore or Add word."),
    ],
}


def matches(entry: Entry, query: str) -> bool:
    q = query.casefold().strip()
    hay = f"{entry.label} {entry.shown} {entry.words}".casefold()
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
    elif entry.kind == "insert":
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


class SyntaxPanel(QDockWidget):

    inserted = pyqtSignal(str)

    def __init__(self, main: QMainWindow, editor: QPlainTextEdit, below: QDockWidget | None = None) -> None:
        super().__init__("Syntax", main)
        self.setObjectName("ScriptoriumSyntaxPanel")
        self.editor = editor
        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(6, 4, 6, 6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(f"Search syntax  ({SHORTCUT})")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.insertTop)
        lay.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setMouseTracking(True)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemExpanded.connect(self._expanded)
        lay.addWidget(self.tree, 1)
        self.hint = QLabel("Click to insert at the cursor; selected text gets wrapped.")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.setWidget(body)

        mono = QFont("Consolas")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        for cat, entries in CATALOGUE.items():
            top = QTreeWidgetItem([cat, str(len(entries))])
            top.setFirstColumnSpanned(False)
            for e in entries:
                it = QTreeWidgetItem([e.label, e.shown])
                it.setData(0, ROLE, e)
                it.setFont(1, mono)
                tip = e.example or f"Inserts {e.shown}"
                it.setToolTip(0, tip)
                it.setToolTip(1, tip)
                top.addChild(it)
            self.tree.addTopLevelItem(top)
        self.tree.resizeColumnToContents(0)

        main.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        if below is not None:
            main.splitDockWidget(below, self, Qt.Orientation.Vertical)
        self._shortcut = QShortcut(QKeySequence(SHORTCUT), main)
        self._shortcut.activated.connect(self.focusSearch)

    def focusSearch(self) -> None:
        self.show()
        self.raise_()
        self.search.setFocus()
        self.search.selectAll()

    def _expanded(self, item: QTreeWidgetItem) -> None:
        if self.search.text().strip():
            return
        for i in range(self.tree.topLevelItemCount()):
            other = self.tree.topLevelItem(i)
            if other is not item and other is not None:
                other.setExpanded(False)

    def filter(self, text: str) -> None:
        q = text.strip()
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
            top.setHidden(bool(q) and shown == 0)
            top.setExpanded(bool(q) and shown > 0)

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
        if self.search.text().strip() and (hits := self.visibleEntries()):
            self.insert(hits[0])

    def insert(self, entry: Entry) -> bool:
        ok = apply(self.editor, entry)
        self.hint.setText(f"Inserted {entry.shown}" if ok else (entry.example or "Nothing to insert"))
        if ok:
            self.inserted.emit(entry.label)
        return ok

    def _clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        entry = item.data(0, ROLE)
        if entry is None:
            item.setExpanded(not item.isExpanded())
        else:
            self.insert(entry)
