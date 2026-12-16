"""Scriptorium W1 feasibility tests (QW1.1, QW1.2, QW1.4)."""

from __future__ import annotations

import random
import statistics
import time

from pathlib import Path

import pytest

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCharFormat, QTextCursor

from novelwriter.core.project import NWProject
from novelwriter.guimain import GuiMain

from scriptorium.names import DEMO_NAMES, MATCHER, NameMatcher
from tests.helpers import C, MockRnd, buildTestProject


def testNames_Matcher():
    m = NameMatcher(["Mira", "Kael", "the Ashwoman", "Mi"])
    assert m.find("Mira met Kael.") == [(0, 4, "Mira"), (9, 13, "Kael")]
    assert m.find("Miranda and Kaels") == []
    assert m.find("Mira's hand") == [(0, 6, "Mira")]
    assert m.find("Ask the Ashwoman") == [(4, 16, "the Ashwoman")]
    assert m.find("Mi said") == [(0, 2, "Mi")]
    assert m.find("The Ashwoman's hands") == [(0, 14, "the Ashwoman")]
    assert m.at("x Mira y", 3) == "Mira"
    assert m.at("x Mira y", 0) is None
    assert NameMatcher().find("Mira") == []


def _isName(editor, block: int, pos: int) -> bool:
    fmts = editor.document().findBlockByNumber(block).layout().formats()
    for r in fmts:
        if r.start <= pos < r.start + r.length:
            if r.format.underlineStyle() == QTextCharFormat.UnderlineStyle.DotLine:
                return True
    return False


@pytest.mark.gui
def testW1_HighlightAndPanel(qtbot, nwGUI: GuiMain, projPath: Path, mockRnd: MockRnd):
    buildTestProject(NWProject(), projPath)
    nwGUI.openProject(projPath)
    assert nwGUI.docPanes.openDocument(C.hSceneDoc)
    editor = nwGUI.docEditor
    MATCHER.setNames(DEMO_NAMES)
    editor.setPlainText("### Scene\n\nMira found Kael by the gate. Miranda did not.\n")
    qtbot.wait(50)

    # QW1.1
    assert _isName(editor, 2, 0)        # Mira
    assert _isName(editor, 2, 11)       # Kael
    assert not _isName(editor, 2, 29)   # Miranda

    # QW1.2
    panel = nwGUI.lorePanel
    cursor = editor.textCursor()
    cursor.setPosition(editor.document().findBlockByNumber(2).position() + 12)
    editor.setTextCursor(cursor)
    assert panel.currentName() == "Kael"
    assert "Kael" in panel._label.text()
    cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    editor.setTextCursor(cursor)
    assert panel.currentName() is None
    assert "Line 3" in panel._label.text()


def _underline(editor, block: int, pos: int):
    for r in editor.document().findBlockByNumber(block).layout().formats():
        if r.start <= pos < r.start + r.length:
            return r.format.underlineStyle()
    return None


def testHarper_Binding():
    from scriptorium_harper import Checker

    c = Checker("en-GB")
    assert [h[:2] for h in c.check("The color was red.")] == [(4, 9)]
    assert "colour" in c.check("The color was red.")[0][4]
    assert c.check("Their going to the market.")[0][:2] == (0, 5)
    assert c.check("She ate a apple.")[0][:2] == (8, 9)
    assert c.check("The colour was red.") == []


@pytest.mark.gui
def testW1_HarperUnderline(qtbot, nwGUI: GuiMain, projPath: Path, mockRnd: MockRnd):
    """QW1.3: Harper underlines one sentence in the editor."""
    import scriptorium.hooks as hooks

    hooks.enableHarper("en-GB")
    try:
        buildTestProject(NWProject(), projPath)
        nwGUI.openProject(projPath)
        assert nwGUI.docPanes.openDocument(C.hSceneDoc)
        editor = nwGUI.docEditor
        editor.setPlainText("### Scene\n\nTheir going to buy the color red.\n")
        qtbot.wait(50)
        wave = QTextCharFormat.UnderlineStyle.WaveUnderline
        assert _underline(editor, 2, 0) == wave    # Their
        assert _underline(editor, 2, 24) == wave   # color
        assert _underline(editor, 2, 7) != wave    # going
    finally:
        hooks.enableHarper(None)


def _bigText(names: list[str], words: int) -> str:
    rnd = random.Random(1)
    vocab = "the a of and to in was she he they it that with for on at by from ash road fire river".split()
    paras, count = ["### Scene"], 0
    while count < words:
        para = [rnd.choice(names) if rnd.random() < 0.03 else rnd.choice(vocab) for _ in range(100)]
        paras.append(" ".join(para) + ".")
        count += 100
    return "\n\n".join(paras)


@pytest.mark.gui
def testW1_SpeedTest(qtbot, nwGUI: GuiMain, projPath: Path, mockRnd: MockRnd):
    """QW1.4: 300 names, 100k words, fast typing: keystroke < 50 ms."""
    names = DEMO_NAMES + [f"Name{i:03d}son" for i in range(300 - len(DEMO_NAMES))]
    MATCHER.setNames(names)
    try:
        buildTestProject(NWProject(), projPath)
        nwGUI.openProject(projPath)
        assert nwGUI.docPanes.openDocument(C.hSceneDoc)
        editor = nwGUI.docEditor

        text = _bigText(names, 100_000)
        t0 = time.perf_counter()
        editor.setPlainText(text)
        loadMs = 1000 * (time.perf_counter() - t0)

        cursor = editor.textCursor()
        cursor.setPosition(len(text) // 2)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        editor.setTextCursor(cursor)
        editor.setFocus()
        qtbot.wait(50)

        typed = " Mira and Name150son walked on through the ash" * 6
        times = []
        for ch in typed:
            t0 = time.perf_counter()
            qtbot.keyClick(editor, ch if ch != " " else Qt.Key.Key_Space)
            times.append(1000 * (time.perf_counter() - t0))

        last = editor.document().lastBlock()
        hit = MATCHER.find(last.text())[0]
        assert _isName(editor, last.blockNumber(), hit[0])

        p95 = statistics.quantiles(times, n=20)[18]
        print(f"\nload {loadMs:.0f} ms; keys {len(times)}; "
              f"mean {statistics.mean(times):.2f} ms; p95 {p95:.2f} ms; max {max(times):.2f} ms")
        assert p95 < 50
        assert max(times) < 50
    finally:
        MATCHER.setNames([])
