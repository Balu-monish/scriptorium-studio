"""Scriptorium W5b: Syntax corner panel."""

from __future__ import annotations

import pytest

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QMainWindow, QPlainTextEdit

from scriptorium.syntaxpanel import CATALOGUE, SyntaxPanel, apply, matches


def _entry(label):
    return next(e for es in CATALOGUE.values() for e in es if e.label == label)


@pytest.fixture
def ed(qtbot):
    win = QMainWindow()
    editor = QPlainTextEdit()
    win.setCentralWidget(editor)
    qtbot.addWidget(win)
    return win, editor


def _put(editor, text, start, end=None):
    editor.setPlainText(text)
    c = editor.textCursor()
    c.setPosition(start)
    if end is not None:
        c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(c)


def testW5b_Wrap(ed):
    _, editor = ed
    _put(editor, "a word here", 2, 6)
    apply(editor, _entry("Bold"))
    assert editor.toPlainText() == "a **word** here"
    _put(editor, "ab", 1)
    apply(editor, _entry("Italic"))
    assert editor.toPlainText() == "a__b"
    assert editor.textCursor().position() == 2  # between the markers
    editor.undo()
    assert editor.toPlainText() == "ab"  # one undo step


def testW5b_LinePrefixAndHeadingSwap(ed):
    _, editor = ed
    _put(editor, "one\nThe gate\nthree", 6)
    apply(editor, _entry("Scene"))
    assert editor.toPlainText() == "one\n### The gate\nthree"
    apply(editor, _entry("Chapter"))
    assert editor.toPlainText() == "one\n## The gate\nthree"
    apply(editor, _entry("Chapter"))  # not doubled
    assert editor.toPlainText() == "one\n## The gate\nthree"


def testW5b_Centre(ed):
    _, editor = ed
    _put(editor, "* * *", 0)
    apply(editor, _entry("Centre"))
    assert editor.toPlainText() == ">> * * * <<"
    apply(editor, _entry("Centre"))
    assert editor.toPlainText() == ">> * * * <<"


def testW5b_BlockAndFootnote(ed):
    _, editor = ed
    _put(editor, "Para one.", 3)
    apply(editor, _entry("Page break"))
    assert editor.toPlainText() == "Para one.\n\n[new page]\n\n"
    _put(editor, "A claim here.", 7)
    apply(editor, _entry("Footnote"))
    assert editor.toPlainText() == "A claim[footnote:fn1] here.\n\n%Footnote.fn1: "
    apply(editor, _entry("Footnote"))
    assert "[footnote:fn2]" in editor.toPlainText()


def testW5b_HelpAndReadOnly(ed):
    _, editor = ed
    _put(editor, "x", 0)
    assert not apply(editor, _entry("Pin a profile"))
    editor.setReadOnly(True)
    assert not apply(editor, _entry("Bold"))
    assert editor.toPlainText() == "x"


def testW5b_Search(ed, qtbot):
    win, editor = ed
    panel = SyntaxPanel(win, editor)
    assert matches(_entry("Centre"), "center")
    assert matches(_entry("Page break"), "page break")
    panel.search.setText("pov")
    assert [e.label for e in panel.visibleEntries()] == ["Point of view"]
    _put(editor, "Mira", 0)
    panel.insertTop()
    assert editor.toPlainText() == "@pov: Mira"
    panel.search.clear()
    assert len(panel.visibleEntries()) == sum(len(v) for v in CATALOGUE.values())


def testW5b_FilterFeedbackAndKeyboard(ed, qtbot):
    win, editor = ed
    panel = SyntaxPanel(win, editor)
    win.show()
    _put(editor, "Mira", 0, 4)
    panel.search.setText("zzzzzz")
    assert "No matches" in panel.hint.text()
    qtbot.keyClick(panel.search, Qt.Key.Key_Return)
    assert editor.toPlainText() == "Mira"
    panel.search.setText("bold")
    group = panel.tree.topLevelItem(1)
    assert group.text(1) == "1"
    panel.tree.setCurrentItem(group.child(1))
    with qtbot.waitSignal(panel.inserted) as signal:
        qtbot.keyClick(panel.tree, Qt.Key.Key_Return)
    assert signal.args == ["Bold"]
    assert editor.toPlainText() == "**Mira**"
    editor.undo()
    assert editor.toPlainText() == "Mira"
    panel.search.clear()
    assert group.text(1) == str(group.childCount())
    panel.tree.setCurrentItem(group)
    qtbot.keyClick(panel.tree, Qt.Key.Key_Enter)
    assert group.isExpanded()


def testW5b_OneOpenAtATime(ed):
    win, editor = ed
    panel = SyntaxPanel(win, editor)
    a, b = panel.tree.topLevelItem(0), panel.tree.topLevelItem(1)
    a.setExpanded(True)
    b.setExpanded(True)
    assert b.isExpanded() and not a.isExpanded()


@pytest.mark.gui
def testW5b_InRealWindow(qtbot, nwGUI):
    """Docked bottom-right, under the Lore panel."""
    panel = nwGUI.syntaxPanel
    assert nwGUI.dockWidgetArea(panel) == Qt.DockWidgetArea.RightDockWidgetArea
    assert nwGUI.dockWidgetArea(nwGUI.lorePanel) == Qt.DockWidgetArea.RightDockWidgetArea
    nwGUI.show()
    qtbot.wait(50)
    assert panel.geometry().top() > nwGUI.lorePanel.geometry().top()
    panel.focusSearch()
    assert panel.search.hasFocus() or not nwGUI.isActiveWindow()
