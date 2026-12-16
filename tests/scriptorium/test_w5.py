"""Scriptorium W5: grammar (QW5.1, QW5.2), in the real app."""

from __future__ import annotations

import statistics
import time

from pathlib import Path

import pytest

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCharFormat, QTextCursor

from novelwriter import SHARED
from novelwriter.guimain import GuiMain

from scriptorium.grammar import GrammarFile
from scriptorium.project import Project
from tests.scriptorium.test_w4 import _openBook, _openScene, studio  # noqa: F401 (fixture)

pytestmark = pytest.mark.gui
WAVE = QTextCharFormat.UnderlineStyle.WaveUnderline


def _wave(editor, block: int, pos: int) -> bool:
    for r in editor.document().findBlockByNumber(block).layout().formats():
        if r.start <= pos < r.start + r.length and r.format.underlineStyle() == WAVE:
            return True
    return False


def _settle(qtbot, nwGUI: GuiMain) -> None:
    qtbot.waitUntil(lambda: nwGUI.studio.grammar.isIdle(), timeout=10000)
    qtbot.wait(50)


def testW5_UnderlinesAsYouType(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """QW5.1: 'color', 'Their going', 'a apple' are flagged."""
    _openBook(nwGUI, studio, "B1")
    assert SHARED.project.data.spellCheck  # Studio turns spelling on for new books
    editor = nwGUI.docEditor
    _openScene(qtbot, nwGUI, studio, "B1", "### Scene\n\nTheir going to the market.\n\nShe ate a apple. The color was red.\n")
    assert not _wave(editor, 2, 0)  # not drawn synchronously
    _settle(qtbot, nwGUI)
    assert _wave(editor, 2, 0)      # Their
    assert _wave(editor, 4, 8)      # a (apple)
    assert not _wave(editor, 4, 22)  # color: spelling is Hunspell's job while spell check is on
    assert not SHARED.spelling.checkWord("color")

    editor.toggleSpellCheck(False)
    _settle(qtbot, nwGUI)
    assert _wave(editor, 4, 22)      # Harper shows spelling when Hunspell is off

    # typing a new mistake gets underlined after a short pause
    c = editor.textCursor()
    c.movePosition(QTextCursor.MoveOperation.End)
    editor.setTextCursor(c)
    qtbot.keyClicks(editor, "He ate a orange.")
    last = editor.document().blockCount() - 1
    text = editor.document().findBlockByNumber(last).text()
    _settle(qtbot, nwGUI)
    assert _wave(editor, last, text.index(" a orange") + 1)


def testW5_IgnoreRemembered(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """QW5.2: dialect in dialogue; Ignore works and is remembered."""
    _openBook(nwGUI, studio, "B1")
    editor = nwGUI.docEditor
    _openScene(qtbot, nwGUI, studio, "B1", "### Scene\n\n“We're gonna win,” she said.\n\nThey were gonna run.\n")
    _settle(qtbot, nwGUI)
    assert _wave(editor, 2, 8) and _wave(editor, 4, 10)

    c = QTextCursor(editor.document().findBlockByNumber(2))
    c.setPosition(c.block().position() + 8)
    found = nwGUI.studio.hitAt(c)
    assert found and found[1][2] == "Miscellaneous"
    menu = nwGUI.studio.grammarMenu(c, found)
    labels = [a.text() for a in menu.actions()]
    assert "going to" in labels
    ignore = next(a for a in menu.actions() if a.text().startswith("Ignore"))
    ignore.trigger()
    assert not _wave(editor, 2, 8) and not _wave(editor, 4, 10)
    assert "gonna" in (studio / "grammar.yaml").read_text(encoding="utf-8")

    # remembered: a fresh load of the project keeps it ignored, in every book
    assert ("gonna", "Miscellaneous", "`gonna` is very informal.") in GrammarFile(Project(studio)).ignored()
    _openBook(nwGUI, studio, "B2")
    _openScene(qtbot, nwGUI, studio, "B2", "### Scene\n\nWe're gonna go.\n")
    _settle(qtbot, nwGUI)
    assert not _wave(nwGUI.docEditor, 2, 7)
    nwGUI.studioBar.selectProject(None)
    nwGUI.studioBar.selectProject(studio)
    assert ("gonna", "Miscellaneous", "`gonna` is very informal.") in nwGUI.studio.grammar._ignored


def testW5_SuggestionAndAddWord(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    _openBook(nwGUI, studio, "B1")
    editor = nwGUI.docEditor
    editor.toggleSpellCheck(False)
    _openScene(qtbot, nwGUI, studio, "B1", "### Scene\n\nShe ate a apple near Zorblat.\n")
    _settle(qtbot, nwGUI)
    c = QTextCursor(editor.document().findBlockByNumber(2))
    c.setPosition(c.block().position() + 8)
    menu = nwGUI.studio.grammarMenu(c, nwGUI.studio.hitAt(c))
    next(a for a in menu.actions() if a.text() == "an").trigger()
    assert editor.document().findBlockByNumber(2).text() == "She ate an apple near Zorblat."

    _settle(qtbot, nwGUI)
    pos = editor.document().findBlockByNumber(2).text().index("Zorblat")
    assert _wave(editor, 2, pos)
    c.setPosition(c.block().position() + pos + 1)
    menu = nwGUI.studio.grammarMenu(c, nwGUI.studio.hitAt(c))
    next(a for a in menu.actions() if a.text().startswith("Add")).trigger()
    assert not _wave(editor, 2, pos)
    assert "Zorblat" in GrammarFile(Project(studio)).words()
    assert SHARED.spelling.checkWord("Zorblat")


def testW5_LanguagePerProject(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """W5.2: the project's language drives Harper and the books' spelling."""
    (studio / "project.yaml").write_text(
        (studio / "project.yaml").read_text(encoding="utf-8").replace("en-GB", "en-US"), encoding="utf-8"
    )
    _openBook(nwGUI, studio, "B1")
    assert nwGUI.studio.grammar.dialect == "en-US"
    assert SHARED.project.data.spellLang == "en_US"
    assert SHARED.spelling.checkWord("color") and not SHARED.spelling.checkWord("colour")
    nwGUI.docEditor.toggleSpellCheck(False)
    _openScene(qtbot, nwGUI, studio, "B1", "### Scene\n\nThe colour was red. The color was blue.\n")
    _settle(qtbot, nwGUI)
    assert _wave(nwGUI.docEditor, 2, 5) and not _wave(nwGUI.docEditor, 2, 25)


def testW5_CheckScene(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """W5.3: list every issue in the scene at the cursor; click to go there."""
    _openBook(nwGUI, studio, "B1")
    editor = nwGUI.docEditor
    _openScene(qtbot, nwGUI, studio, "B1",
               "### One\n\nShe ate a apple.\n\n### Two\n\nTheir going to the market. Mira saw the colr of Emberfall.\n"
               "% a note with a apple\n")
    c = editor.textCursor()
    c.setPosition(editor.document().findBlockByNumber(6).position())
    editor.setTextCursor(c)
    bar = nwGUI.studioBar
    bar.openCheck()
    dlg = bar.checkDialog
    texts = [(i.text, i.source) for i in dlg.issues]
    assert ("Their", "harper") in texts
    assert ("colr", "spelling") in texts
    assert all(i.block == 6 for i in dlg.issues)       # nothing from scene One or the note
    assert not any(i.text in ("Mira", "Emberfall") for i in dlg.issues)
    assert dlg.summary.text().startswith(f"{len(dlg.issues)} issue")
    row = next(n for n, i in enumerate(dlg.issues) if i.text == "colr")
    dlg._go(dlg.list.item(row))
    assert editor.textCursor().selectedText() == "colr"
    dlg.close()


def testW5_TypingWhileCheckingBigDocument(qtbot, nwGUI: GuiMain, studio: Path):  # noqa: F811
    """Harper works through 100k words in the background without slowing typing."""
    import random

    _openBook(nwGUI, studio, "B1")
    rnd = random.Random(3)
    vocab = "the a of and to in was she he they it that with for on at by from ash road apple their going".split()
    paras = ["### Scene"] + [" ".join(rnd.choice(vocab) for _ in range(100)) + "." for _ in range(1000)]
    text = "\n\n".join(paras)
    _openScene(qtbot, nwGUI, studio, "B1", text)
    editor = nwGUI.docEditor
    c = editor.textCursor()
    c.setPosition(len(text) // 2)
    c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    editor.setTextCursor(c)
    editor.setFocus()
    assert not nwGUI.studio.grammar.isIdle()
    here = c.blockNumber()
    t0 = time.perf_counter()
    qtbot.waitUntil(lambda: _wave(editor, here, editor.document().findBlockByNumber(here).text().find(" a ") + 1)
                    or nwGUI.studio.grammar.isIdle(), timeout=5000)
    print(f"\nparagraph at the cursor checked after {time.perf_counter() - t0:.2f} s")
    times = []
    for ch in " Mira ate a apple on the road" * 8:
        t0 = time.perf_counter()
        qtbot.keyClick(editor, ch if ch != " " else Qt.Key.Key_Space)
        times.append(1000 * (time.perf_counter() - t0))
        qtbot.wait(5)  # let queued Harper results be drawn between keys
    p95 = statistics.quantiles(times, n=20)[18]
    print(f"\nwhile checking: keys {len(times)}; p95 {p95:.2f} ms; max {max(times):.2f} ms")
    assert p95 < 50 and max(times) < 50
    t0 = time.perf_counter()
    g = nwGUI.studio.grammar
    qtbot.waitUntil(lambda: g.isIdle(), timeout=60000)
    print(f"background check finished {time.perf_counter() - t0:.1f} s after typing; cache {len(g._cache)}")
