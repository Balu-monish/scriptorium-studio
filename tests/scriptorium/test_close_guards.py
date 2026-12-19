"""Save and close guards (hook 4).

A refused close must leave a working window, quitting anyway must close it, and
nothing unsaved must never refuse. The 19 Dec full-suite crash came from a
refused close: the window stayed alive and the next test built a second GuiMain.
"""

import pytest

from novelwriter import CONFIG, SHARED
from novelwriter.core.document import ProjectDocument

from tests.scriptorium.test_w4 import _openBook, _openScene, studio  # noqa: F401 (fixture)


@pytest.mark.gui
def test_nothing_unsaved_never_refuses(qtbot, nwGUI, studio, monkeypatch):  # noqa: F811
    """A failed project save with no unsaved edits quits without asking, like novelWriter."""
    monkeypatch.setattr(CONFIG, "askBeforeExit", False)
    _openBook(nwGUI, studio, "B1")
    assert SHARED.hasProject and not nwGUI.docEditor.docChanged

    def ask(*args, **kwargs):
        raise AssertionError(f"asked: {args}")

    monkeypatch.setattr(SHARED, "question", ask)
    monkeypatch.setattr(nwGUI, "saveProject", lambda *a, **k: False)
    assert nwGUI.closeMain() is True


@pytest.mark.gui
def test_unsaved_refuses_then_quit_anyway(qtbot, nwGUI, studio, monkeypatch):  # noqa: F811
    """Unsaved work refuses once (the window keeps working), then "quit anyway" closes it."""
    monkeypatch.setattr(CONFIG, "askBeforeExit", False)
    _openBook(nwGUI, studio, "B1")
    handle = _openScene(qtbot, nwGUI, studio, "B1", "### Scene\n\nWords that cannot be saved.")
    assert nwGUI.docEditor.docChanged
    monkeypatch.setattr(ProjectDocument, "writeDocument", lambda *a, **k: False)
    monkeypatch.setattr(SHARED, "error", lambda *a, **k: None)

    asked = []
    monkeypatch.setattr(SHARED, "question", lambda *a, **k: asked.append(a) or False)
    assert nwGUI.closeMain() is False
    assert len(asked) == 1
    assert SHARED.hasProject
    assert nwGUI.docEditor.docHandle == handle and nwGUI.docEditor.docChanged

    # The refused window still behaves: the document stays open and a project close is refused too
    assert nwGUI.docPanes.openDocument(handle) is True
    assert nwGUI.closeProject(True) is False
    assert SHARED.hasProject

    monkeypatch.setattr(SHARED, "question", lambda *a, **k: True)
    assert nwGUI.closeMain() is True
    assert not SHARED.hasProject
    assert nwGUI.docEditor.docHandle is None


@pytest.mark.gui
def test_next_window_after_quit_anyway(qtbot, nwGUI, studio):  # noqa: F811
    """A second main window in the same process opens and closes a book normally."""
    _openBook(nwGUI, studio, "B1")
    assert SHARED.hasProject
    assert nwGUI.closeMain() is True
    assert not SHARED.hasProject
