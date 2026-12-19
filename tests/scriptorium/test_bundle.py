import pytest
from PyQt6.QtCore import Qt
from tests.scriptorium.test_w4 import studio, _openBook, _openScene
from scriptorium.books import documentOrder


@pytest.mark.gui
def test_layout(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    _openBook(w, studio, "B1")
    _openScene(qtbot, w, studio, "B1", "### One\n\nMira waited.")
    w.syntaxPanel.hide()
    w.lorePanel.scope.setCurrentIndex(1)
    w.reading.choose("Source")
    w.toolsPanel.remember()
    w.syntaxPanel.show()
    w.lorePanel.scope.setCurrentIndex(0)
    w.toolsPanel.reopen()
    assert w.syntaxPanel.isHidden() and w.lorePanel.scope.currentIndex() == 1
    w.toggleFocusMode()
    qtbot.keyClick(w.docEditor, Qt.Key.Key_Escape)
    from novelwriter import SHARED
    assert not SHARED.focusMode
    w.studioBar.selectProject(None)
    _openBook(w, studio, "B1")
    assert w.syntaxPanel.isHidden() and w.reading.mode == "Source"
    w.toolsPanel.reset()
    assert w.syntaxPanel.isVisible()
    qtbot.wait(300)


@pytest.mark.gui
def test_recovery(nwGUI, studio, qtbot, monkeypatch):
    w = nwGUI
    w.show()
    _openBook(w, studio, "B1")
    handle = _openScene(qtbot, w, studio, "B1", "### One\n\nMira waited.")
    e = w.docEditor
    e.insertPlainText("Unsaved")
    text = e.getText()
    from novelwriter import SHARED
    other = next(x for x in documentOrder(w.studio.session.project.bookFolder("B1")) if x != handle)
    with monkeypatch.context() as mp:
        mp.setattr(type(e._nwDocument), "writeDocument", lambda *a, **k: False)
        mp.setattr(type(SHARED), "error", lambda *a, **k: None)
        assert not w.docPanes.openDocument(other)
        assert e.docHandle == handle and e.getText() == text
        assert not w.closeProject(isYes=True)
        assert w.toolsPanel.draftPath().read_text(encoding="utf-8") == text
    e.setPlainText("other")
    e.setDocumentChanged(False)
    w.toolsPanel.checkDraft()
    w.toolsPanel.recover()
    assert e.getText() == text
    assert e.saveText()
    assert not w.toolsPanel.draftPath().exists()



def test_vault(studio, tmp_path):
    from scriptorium.vault import create, backup, restore, inventory
    from scriptorium.yamlio import StudioError
    root = studio.parent
    project = create(root, "A new series")
    assert (project/"project.yaml").is_file()
    for title in ("../escape", "", "NUL", "A new series"):
        with pytest.raises(StudioError):
            create(root, title)
    old = inventory(studio)
    with pytest.raises(StudioError):
        backup(studio, studio)
    bundle = backup(studio, tmp_path)
    copy = restore(bundle, root)
    assert copy != studio and inventory(copy) == old
    (bundle/"project/project.yaml").write_text("bad", encoding="utf-8")
    with pytest.raises(StudioError):
        restore(bundle, root)
    assert inventory(studio) == old


@pytest.mark.gui
def test_inline(nwGUI, studio, qtbot):
    w = nwGUI
    w.show()
    w.resize(1200, 800)
    w.library.present()
    w.library.newProject()
    w.library.projectTitle.setText("New library book")
    w.library.createProject()
    qtbot.wait(120)
    tools = w.toolsPanel
    form = tools.openForms["New book"].widget()
    assert not form.isWindow() and form.isVisible()
    form.title.setText("The long crossing")
    tools.collapse(0)
    w.studioBar.openNewBook()
    assert form.title.text() == "The long crossing"
    form._ok()
    assert w.studio.session.project.book("B1")
    w.studioBar.openArrange()
    assert tools.openForms["Manage books"].widget().tree.topLevelItemCount() == 1
    qtbot.wait(250)



@pytest.mark.gui
def test_preferences(nwGUI, studio, qtbot):
    from PyQt6.QtGui import QKeySequence
    from scriptorium.preferences import packs
    from scriptorium.project import Project
    w = nwGUI
    w.show()
    w.resize(1024, 720)
    _openBook(w, studio, "B1")
    tools = w.toolsPanel
    root = tools.session.settings.path.parent
    folder = root/"studio-languages"
    folder.mkdir()
    (folder/"test.json").write_text('{"language":"Sample","strings":{"Books":"Volumes"}}')
    tools.languages = packs(root)
    form = tools.preferences()
    form.pack.setCurrentText("Sample")
    form.shortcut.setKeySequence(QKeySequence("Ctrl+S"))
    form.apply()
    assert "assigned" in form.note.text()
    form.shortcut.setKeySequence(QKeySequence("Ctrl+Alt+Shift+Y"))
    form.motion.setChecked(True)
    form.large.setChecked(True)
    form.projectLanguage.setCurrentText("en-US")
    form.apply()
    assert w.studioWorkspace.booksButton.text() == "Volumes", form.note.text()
    assert Project(studio).language == "en-US"
    assert w.syntaxPanel._shortcut.key() == form.shortcut.keySequence()
    assert not w.isAnimated()
    qtbot.wait(300)
    form.defaults()
    form.apply()
    assert w.studioWorkspace.booksButton.text() == "Books"
    assert Project(studio).language == "en-US"


def test_external_project_edit(studio):
    from scriptorium.project import Project
    from scriptorium.yamlio import StudioError
    p = Project(studio)
    file = studio/"project.yaml"
    changed = file.read_bytes() + b"\n# edited elsewhere\n"
    file.write_bytes(changed)
    p.meta.data["language"] = "en-US"
    with pytest.raises(StudioError):
        p.meta.save()
    assert file.read_bytes() == changed
