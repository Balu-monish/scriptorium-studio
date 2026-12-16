"""Scriptorium W4: editor integration and book tree (QW4.1-QW4.9), in the real app."""

from __future__ import annotations

import shutil
import statistics
import time

from pathlib import Path

import pytest

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import QLineEdit, QPushButton

from novelwriter import SHARED
from novelwriter.guimain import GuiMain

from scriptorium.books import documentOrder, importBook
from scriptorium.names import MATCHER
from scriptorium.project import Project, Settings
from scriptorium.studiobar import ArrangeBooksDialog, NewBookDialog
from tests.scriptorium.test_w2 import EMBERFALL, KAEL, MIRA, ORDER, PROJECT, _write

pytestmark = pytest.mark.gui

BOOKS = """\
books:
  - id: B1
    title: Ember
    type: main
    parent: null
    order: 1
  - id: S1
    title: Kael's Road
    type: spin-off
    parent: B1
    order: 1
  - id: B2
    title: Ash
    type: main
    parent: null
    order: 2
"""

SAMPLE = Path(__file__).resolve().parents[2] / "sample"


def _project(root: Path, name: str = "MySeries") -> Path:
    p = root / name
    _write(p / "project.yaml", PROJECT.replace("MySeries", name))
    _write(p / "books.yaml", BOOKS)
    _write(p / "Lore/characters/Mira.md", MIRA)
    _write(p / "Lore/characters/Kael.md", KAEL)
    _write(p / "Lore/factions/Order of the Grey Lamp.md", ORDER)
    _write(p / "Lore/places/Emberfall.md", EMBERFALL)
    for b in ("B1 - Ember", "S1 - Kael's Road", "B2 - Ash"):
        (p / "Books" / b).mkdir(parents=True)
    return p


@pytest.fixture
def studio(tmp_path: Path, studioSettings: Path) -> Path:
    root = tmp_path / "Projects"
    proj = _project(root)
    Settings(studioSettings).projectsRoot = root
    return proj


def _isName(editor, block: int, pos: int) -> bool:
    for r in editor.document().findBlockByNumber(block).layout().formats():
        if r.start <= pos < r.start + r.length:
            if r.format.underlineStyle() == QTextCharFormat.UnderlineStyle.DotLine:
                return True
    return False


def _openBook(nwGUI: GuiMain, proj: Path, bookId: str) -> None:
    nwGUI.studioBar.selectProject(proj)
    assert nwGUI.studio.selectBook(bookId)
    assert nwGUI.studio.bookId == bookId


def _openScene(qtbot, nwGUI: GuiMain, proj: Path, bookId: str, text: str) -> str:
    project = Project(proj)
    handle = documentOrder(project.bookFolder(bookId))[-1]
    assert nwGUI.docPanes.openDocument(handle)
    nwGUI.docEditor.setPlainText(text)
    qtbot.wait(50)
    return handle


def _ctrlClick(qtbot, editor, block: int, col: int) -> None:
    cursor = QTextCursor(editor.document().findBlockByNumber(block))
    cursor.setPosition(cursor.block().position() + col)
    rect = editor.cursorRect(cursor)
    pos = rect.center()
    pos.setX(rect.right() + 3)
    qtbot.mouseClick(editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pos)


def testW4_ProjectAndBookTree(qtbot, nwGUI: GuiMain, studio: Path):
    """W4.1: project and book drop-downs; new book; arrange by drag."""
    bar = nwGUI.studioBar
    bar.refresh()
    names = [bar.projectBox.itemText(i) for i in range(bar.projectBox.count())]
    assert names == ["(no project)", "MySeries"]
    bar.selectProject(studio)
    books = [bar.bookBox.itemText(i) for i in range(bar.bookBox.count())]
    assert books == [
        "(choose a book)", "B1 – Ember  (new)", "    S1 – Kael's Road  (new)", "B2 – Ash  (new)",
    ]
    _openBook(nwGUI, studio, "B1")
    assert (studio / "Books/B1 - Ember/nwProject.nwx").is_file()
    assert Path(SHARED.project.storage.storagePath).resolve() == (studio / "Books/B1 - Ember").resolve()
    assert SHARED.project.data.spellLang == "en_GB"
    assert bar.bookBox.currentText() == "B1 – Ember"

    dlg = NewBookDialog(bar.session.project, "B1", bar)
    dlg.type.setCurrentText("prequel")
    dlg.parentBox.setCurrentIndex(dlg.parentBox.findData("B1"))
    dlg.title.setText("Before")
    dlg._ok()
    assert dlg.result() == 1
    assert Project(studio).book("P1")["parent"] == "B1"

    dlg = ArrangeBooksDialog(bar.session.project, bar)
    s1 = dlg.tree.topLevelItem(0).takeChild(0)   # S1 out from under B1
    dlg.tree.topLevelItem(1).addChild(s1)         # ...and under B2
    dlg._ok()
    p = Project(studio)
    assert p.book("S1")["parent"] == "B2"
    assert [b["id"] for b in p.children(None)] == ["B1", "B2"]


def testW4_HighlightNewCharacterLive(qtbot, nwGUI: GuiMain, studio: Path):
    """QW4.1 and QW4.2."""
    _openBook(nwGUI, studio, "B1")
    editor = nwGUI.docEditor
    _openScene(qtbot, nwGUI, studio, "B1",
               "### Scene\n\nTavin met the Ashwoman's brother. Mira’s Kael.\n")
    assert not _isName(editor, 2, 0)
    assert _isName(editor, 2, 14) and _isName(editor, 2, 23)   # the Ashwoman + 's
    assert _isName(editor, 2, 34) and _isName(editor, 2, 38)   # Mira + ’s

    panel = nwGUI.lorePanel
    t0 = time.perf_counter()
    panel.list.newPage("character")
    name = panel.form.fields["name"]
    assert isinstance(name, QLineEdit)
    name.setText("Tavin")
    name.editingFinished.emit()
    qtbot.waitUntil(lambda: _isName(editor, 2, 0), timeout=2000)
    assert time.perf_counter() - t0 < 2


def testW4_CtrlClickPinsAndCardEdits(qtbot, nwGUI: GuiMain, studio: Path):
    """W4.3, QW4.3: Ctrl+click an alias pins the profile; editing the card saves."""
    _openBook(nwGUI, studio, "B1")
    editor = nwGUI.docEditor
    panel = nwGUI.lorePanel
    _openScene(qtbot, nwGUI, studio, "B1", "### Scene\n\nShe saw the Ashwoman there.\n")
    _ctrlClick(qtbot, editor, 2, 10)
    mira = panel.session.index.byName["Mira"]
    assert panel.pinned == mira
    assert panel.stack.currentWidget() is panel.card and panel.card.key == mira
    assert "Mira" in panel.pinLabel.text()

    role = panel.card.fields["role"]
    qtbot.keyClicks(role, "healer")
    qtbot.wait(600)
    assert "role: healer" in (studio / "Lore/characters/Mira.md").read_text(encoding="utf-8")

    # pinned: moving the cursor over another name does not replace the card
    cursor = editor.textCursor()
    cursor.setPosition(editor.document().findBlockByNumber(2).position() + 1)
    editor.setTextCursor(cursor)
    qtbot.wait(250)
    assert panel.card.key == mira
    panel.pin(None)
    assert not panel.unpin.isVisible()


def testW4_FollowAndSceneCast(qtbot, nwGUI: GuiMain, studio: Path):
    """W4.5, QW4.4."""
    _openBook(nwGUI, studio, "B1")
    editor = nwGUI.docEditor
    panel = nwGUI.lorePanel
    _openScene(qtbot, nwGUI, studio, "B1",
               "### One\n\nMira walked to Emberfall.\n\n### Two\n\nKael waited.\n% Mira in a note\n"
               "The Order of the Grey Lamp watched Kael.\n")
    ix = panel.session.index

    def moveTo(block: int, col: int) -> None:
        c = editor.textCursor()
        c.setPosition(editor.document().findBlockByNumber(block).position() + col)
        editor.setTextCursor(c)
        qtbot.wait(250)

    moveTo(2, 2)
    assert [panel.cast.item(i).data(Qt.ItemDataRole.UserRole) for i in range(panel.cast.count())] == [
        ix.byName["Mira"], ix.byName["Emberfall"],
    ]
    assert panel.card.key == ix.byName["Mira"]          # follow mode
    moveTo(6, 1)
    assert panel.sceneCast() == [ix.byName["Kael"], ix.byName["Order of the Grey Lamp"]]
    assert panel.card.key == ix.byName["Kael"]
    panel.follow.setChecked(False)
    moveTo(8, 20)
    assert panel.card.key == ix.byName["Kael"]


def testW4_SpellCheckKnowsLore(qtbot, nwGUI: GuiMain, studio: Path):
    """W4.7, QW4.6."""
    _openBook(nwGUI, studio, "B1")
    spell = SHARED.spelling
    assert spell.spellLanguage == "en_GB"
    for w in ("Kael", "Kael's", "Ashwoman", "Emberfall", "Mira’s"):
        assert spell.checkWord(w), w
    assert not spell.checkWord("Kaelx")
    assert not spell.checkWord("color")
    assert "Kael" not in SHARED.spelling._userDict  # session only, not written to the book


def testW4_SameLoreAcrossBooks(qtbot, nwGUI: GuiMain, studio: Path):
    """QW4.8: a character made while in B1 is highlighted in B2 and the spin-off."""
    _openBook(nwGUI, studio, "B1")
    panel = nwGUI.lorePanel
    panel.list.newPage("character")
    panel.form.fields["name"].setText("Tavin")
    panel.form.fields["name"].editingFinished.emit()
    for book in ("B2", "S1"):
        _openBook(nwGUI, studio, book)
        _openScene(qtbot, nwGUI, studio, book, "### Scene\n\nTavin and Mira.\n")
        assert _isName(nwGUI.docEditor, 2, 0) and _isName(nwGUI.docEditor, 2, 10), book


def testW4_NoCrossoverBetweenProjects(qtbot, nwGUI: GuiMain, studio: Path):
    """QW4.9."""
    other = studio.parent / "Other"
    _write(other / "project.yaml", "title: Other\nlanguage: en-GB\n")
    _write(other / "books.yaml", "books:\n  - id: B1\n    title: Alone\n    type: main\n    parent: null\n")
    _write(other / "Lore/places/Mira.md", "---\ntype: place\nname: Mira\n---\n")
    (other / "Books/B1 - Alone").mkdir(parents=True)
    nwGUI.studioBar.refresh()

    _openBook(nwGUI, studio, "B1")
    _openBook(nwGUI, other, "B1")
    assert Path(SHARED.project.storage.storagePath).resolve() == (other / "Books/B1 - Alone").resolve()
    _openScene(qtbot, nwGUI, other, "B1", "### Scene\n\nMira and Kael.\n")
    editor = nwGUI.docEditor
    assert _isName(editor, 2, 0) and not _isName(editor, 2, 9)
    _ctrlClick(qtbot, editor, 2, 1)
    page = nwGUI.lorePanel.session.index.pages[nwGUI.lorePanel.pinned]
    assert page.type == "place" and page.path.is_relative_to(other.resolve())
    assert not SHARED.spelling.checkWord("Kael")

    nwGUI.studioBar.selectProject(studio)
    assert not SHARED.hasProject   # the other project's book was closed


def testW4_AppearancesJump(qtbot, nwGUI: GuiMain, studio: Path):
    """W4.6: appearances by book with a jump to the first one."""
    _openBook(nwGUI, studio, "B1")
    project = Project(studio)
    order = documentOrder(project.bookFolder("B1"))
    first, last = order[-2], order[-1]   # chapter, scene
    nwGUI.docPanes.openDocument(first)
    nwGUI.docEditor.setPlainText("## Chapter\n\nIt began with the Ashwoman.\n")
    nwGUI.docPanes.saveDocument()
    nwGUI.docPanes.openDocument(last)
    nwGUI.docEditor.setPlainText("### Scene\n\nMira again.\n")
    nwGUI.docPanes.saveDocument()
    session = nwGUI.lorePanel.session
    nwGUI.studio._rescanAppearances()
    mira = session.index.byName["Mira"]
    assert session.index.appearances[mira] == {"B1": [first, last]}

    _openBook(nwGUI, studio, "B2")
    panel = nwGUI.lorePanel
    panel.pin(mira)
    btn = panel.card.fields["appear.B1"]
    assert isinstance(btn, QPushButton) and btn.text() == "First: Chapter 1"
    btn.click()
    assert nwGUI.studio.bookId == "B1"
    assert nwGUI.docEditor.docHandle == first
    assert nwGUI.docEditor.textCursor().selectedText() == "the Ashwoman"


def testW4_ImportBookKeepsCounts(qtbot, nwGUI: GuiMain, studio: Path, tmp_path: Path):
    """W4.8, QW4.7: move a stock novelWriter project into a book; counts match."""
    stock = tmp_path / "stock"
    shutil.copytree(SAMPLE, stock)
    assert nwGUI.openProject(stock)
    before = SHARED.project.tree.sumCounts()[:4]
    assert before[0] > 0
    nwGUI.closeProject(isYes=True)

    importBook(Project(studio), "B2", stock)
    _openBook(nwGUI, studio, "B2")
    assert SHARED.project.tree.sumCounts()[:4] == before
    assert len(documentOrder(stock)) == len(documentOrder(studio / "Books/B2 - Ash"))


def testW4_SpeedInRealApp(qtbot, nwGUI: GuiMain, studio: Path):
    """QW4.5: 300 lore pages, 100k words, fast typing."""
    for i in range(296):
        _write(studio / f"Lore/characters/Name{i:03d}son.md", f"---\ntype: character\nname: Name{i:03d}son\n---\n")
    _openBook(nwGUI, studio, "B1")
    assert len(nwGUI.lorePanel.session.index.pages) == 300
    names = nwGUI.lorePanel.session.index.names()
    import random
    rnd = random.Random(2)
    vocab = "the a of and to in was she he they it that with for on at by from ash road".split()
    paras = ["### Scene"]
    for _ in range(1000):
        paras.append(" ".join(rnd.choice(names) if rnd.random() < 0.03 else rnd.choice(vocab) for _ in range(100)) + ".")
    text = "\n\n".join(paras)
    _openScene(qtbot, nwGUI, studio, "B1", text)
    editor = nwGUI.docEditor
    c = editor.textCursor()
    c.setPosition(len(text) // 2)
    c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    editor.setTextCursor(c)
    editor.setFocus()
    qtbot.wait(300)
    times = []
    for ch in " Mira and Name150son walked on through the ash" * 6:
        t0 = time.perf_counter()
        qtbot.keyClick(editor, ch if ch != " " else Qt.Key.Key_Space)
        times.append(1000 * (time.perf_counter() - t0))
    p95 = statistics.quantiles(times, n=20)[18]
    print(f"\nreal app: keys {len(times)}; mean {statistics.mean(times):.2f} ms; "
          f"p95 {p95:.2f} ms; max {max(times):.2f} ms")
    assert p95 < 50 and max(times) < 50
    assert MATCHER.find("Name150son")
