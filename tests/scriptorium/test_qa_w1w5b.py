"""Regression tests for QA 2026-12-16-768781b..97aeea2 (W1-W5b findings)."""

from __future__ import annotations

from pathlib import Path

import pytest

from PyQt6.QtWidgets import QMainWindow, QTextEdit

from scriptorium.index import LoreIndex
from scriptorium.lore import LorePage
from scriptorium.project import Project, Settings
from scriptorium.session import UNSAVED, joinBody, splitBody
from scriptorium.sidepanel import LorePanel
from tests.scriptorium import test_w2
from tests.scriptorium.test_w2 import KAEL, _write
from tests.scriptorium.test_w3 import _open, _page

proj = test_w2.proj  # fixture

pytestmark = pytest.mark.gui

TWO_B1 = KAEL + "\n## Changes by book\n- B1: first\n- B1: second\n- B2: later\n"


@pytest.fixture
def panel(qtbot, proj: Path, studioSettings: Path):
    Settings(studioSettings).projectsRoot = proj.parent
    main = QMainWindow()
    editor = QTextEdit()
    main.setCentralWidget(editor)
    qtbot.addWidget(main)
    p = LorePanel(main, editor)
    p.session.open(proj.resolve())
    main.show()
    yield p
    p.form._reloadFromDisk()  # drop any edit a test left unsaved
    p.session.open(None)


def _conflict(qtbot, panel: LorePanel, proj: Path) -> None:
    """An edit in the form, then an outside change to the same file before it saves."""
    _open(qtbot, panel, "Kael")
    notes = panel.form.fields["notes"]
    notes.moveCursor(notes.textCursor().MoveOperation.End)
    qtbot.keyClicks(notes, " Pending.")
    _write(proj / "Lore/characters/Kael.md", KAEL + "Outside line.\n")
    assert not panel.session.flush()
    assert panel.form._conflict


# [High] Switching projects discards unresolved lore edits


def testQA_SwitchProjectKeepsUnsavedEdit(qtbot, panel: LorePanel, proj: Path):
    _conflict(qtbot, panel, proj)
    assert panel.session.open(None) is False
    assert panel.session.project is not None and panel.session.project.path == proj.resolve()
    assert panel.form.page is not None and "Pending." in panel.form.page.body
    assert panel.stack.currentWidget() is panel.form
    # Keep mine resolves it; then switching works and the edit is on disk
    assert panel.form.flush(force=True)
    assert "Pending." in _page(proj, "Lore/characters/Kael.md").body
    assert panel.session.open(None) is True


def testQA_OtherPageKeepsUnsavedEdit(qtbot, panel: LorePanel, proj: Path):
    _conflict(qtbot, panel, proj)
    assert panel.form.openPage("Lore/characters/Mira.md") is False
    assert panel.form.key == "Lore/characters/Kael.md"
    panel.form.closePage()
    assert panel.form.key == "Lore/characters/Kael.md"
    # an index rebuild (file watcher) keeps the user's version too
    panel.session.indexChanged.emit()
    panel.form.openPage("Lore/characters/Kael.md")
    assert "Pending." in panel.form.page.body


def testQA_CloseVetoedWhileUnsaved(qtbot, panel: LorePanel, proj: Path):
    _conflict(qtbot, panel, proj)
    panel.stack.setCurrentWidget(panel.list)
    main = panel.parent()
    main.close()
    assert main.isVisible()
    assert panel.stack.currentWidget() is panel.form
    assert panel.statusLine.text() == UNSAVED
    panel.form._reloadFromDisk()  # Load file: outside version wins, nothing pending
    main.close()
    assert not main.isVisible()
    assert "Outside line." in _page(proj, "Lore/characters/Kael.md").body


def testQA_ControllerRefusesProjectSwitch(qtbot, panel: LorePanel, proj: Path):
    from scriptorium.controller import StudioController

    _conflict(qtbot, panel, proj)
    messages: list[str] = []
    fake = type("C", (), {"session": panel.session, "message": None})()
    fake.message = type("S", (), {"emit": messages.append})()
    StudioController.selectProject(fake, None)  # type: ignore[arg-type]
    assert messages == [UNSAVED]
    assert panel.session.project is not None


# [High] Editing notes silently removes an earlier change for the same book


def testQA_DuplicateBookChangesKept():
    notes, changes, rest = splitBody("Notes\n\n## Changes by book\n- B1: first\n- B1: second\n")
    assert changes == [("B1", "first"), ("B1", "second")]
    assert joinBody(notes, changes, rest) == "Notes\n\n## Changes by book\n- B1: first\n- B1: second\n"


def testQA_DuplicateBookChangesSurviveFormEdit(qtbot, panel: LorePanel, proj: Path):
    _write(proj / "Lore/characters/Kael.md", TWO_B1)
    panel.session.rebuild()
    _open(qtbot, panel, "Kael")
    form = panel.form
    assert form.fields["changes.B1"].text() == "first"
    assert form.fields["changes.B1.2"].text() == "second"
    notes = form.fields["notes"]
    notes.moveCursor(notes.textCursor().MoveOperation.End)
    qtbot.keyClicks(notes, " Edited.")
    qtbot.keyClicks(form.fields["changes.B1.2"], "!")
    assert form.flush()
    body = _page(proj, "Lore/characters/Kael.md").body
    assert "Brother. Edited." in body
    assert "- B1: first\n- B1: second!\n- B2: later\n" in body


# [High] A malformed aliases field stops the entire lore index loading


@pytest.mark.parametrize("bad", ["aliases: 42", "aliases: Kay", "relationships: 7"])
def testQA_MalformedListFieldIsPerFileError(proj: Path, bad: str):
    path = proj / "Lore/characters/Kael.md"
    field = bad.split(":")[0]
    text = KAEL.replace("aliases: []", "").replace("relationships:", "").replace("---\nBrother", f"{bad}\n---\nBrother")
    _write(path, text)
    before = path.read_bytes()
    ix = LoreIndex(Project(proj))
    assert "Lore/characters/Kael.md" in ix.errors
    assert f"{field} must be a list" in ix.errors["Lore/characters/Kael.md"]
    assert "Lore/characters/Mira.md" in ix.pages
    assert path.read_bytes() == before
    with pytest.raises(Exception, match="must be a list"):
        LorePage(path, proj)


# Found while testing: a 'null' file made every later dump write 'null'


def testQA_NullStyleDoesNotLeak():
    from ruamel.yaml.comments import CommentedMap

    from scriptorium.yamlio import dumpYaml

    data = CommentedMap(a=None)
    assert dumpYaml(data, "null") == "a: null\n"
    assert dumpYaml(data) == "a:\n"
    assert dumpYaml(data, "~") == "a: ~\n"
    assert dumpYaml(data) == "a:\n"


# Developer verification 18 Dec: novelWriter's own Open Project was not followed


def _twoSeries(nwGUI, tmp_path: Path, studioSettings: Path) -> tuple[Path, Path]:
    from tests.scriptorium.test_w4 import _openBook, _project

    root = tmp_path / "Projects"
    a, b = _project(root), _project(root, "Other")
    Settings(studioSettings).projectsRoot = root
    _openBook(nwGUI, b, "B1")  # makes Other's B1 novelWriter project
    _openBook(nwGUI, a, "B1")
    return a, b


def testQA_DV_NovelOpenProjectIsFollowed(qtbot, nwGUI, tmp_path: Path, studioSettings: Path):
    """novelWriter announces the index before it marks the project open; Studio must still follow."""
    _a, b = _twoSeries(nwGUI, tmp_path, studioSettings)
    nwGUI.closeProject(isYes=True)
    assert nwGUI.openProject(Project(b).bookFolder("B1"))
    qtbot.waitUntil(lambda: nwGUI.lorePanel.session.project is not None
                    and nwGUI.lorePanel.session.project.path.name == "Other", timeout=2000)
    assert nwGUI.studioBar.projectBox.currentText() == "Other"
    assert nwGUI.studio.bookId == "B1"


def testQA_DV_NovelOpenProjectDuringConflict(qtbot, nwGUI, tmp_path: Path, studioSettings: Path):
    a, b = _twoSeries(nwGUI, tmp_path, studioSettings)
    panel = nwGUI.lorePanel
    panel.form.openPage("Lore/characters/Kael.md")
    notes = panel.form.fields["notes"]
    notes.moveCursor(notes.textCursor().MoveOperation.End)
    qtbot.keyClicks(notes, " Pending.")
    _write(a / "Lore/characters/Kael.md", KAEL + "Outside line.\n")
    assert not panel.session.flush()
    messages: list[str] = []
    nwGUI.studio.message.connect(messages.append)
    nwGUI.closeProject(isYes=True)
    assert nwGUI.openProject(Project(b).bookFolder("B1"))
    qtbot.waitUntil(lambda: UNSAVED in messages, timeout=2000)
    assert panel.session.project.path == a.resolve()
    assert "Pending." in panel.form.page.body
    panel.form._reloadFromDisk()
