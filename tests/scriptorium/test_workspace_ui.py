import pytest
from novelwriter import CONFIG, SHARED
from novelwriter.enum import nwTheme
from scriptorium.design import THEMES


@pytest.mark.gui
def test_studio_themes(nwGUI, qtbot):
    workspace = nwGUI.studioWorkspace
    original = CONFIG.lightTheme, CONFIG.darkTheme, CONFIG.themeMode
    try:
        for label in THEMES:
            workspace.chooseTheme(label)
            assert SHARED.theme.themeInfo.name == "Scriptorium " + label
            assert workspace.themeGroup.checkedAction().text() == label
        workspace.chooseTheme("System")
        assert CONFIG.themeMode == nwTheme.AUTO
    finally:
        CONFIG.lightTheme, CONFIG.darkTheme, CONFIG.themeMode = original
        nwGUI.refreshThemeColors(syntax=True, force=True)


@pytest.mark.gui
def test_bound_volume_icon(nwGUI):
    for size in (16, 32, 64):
        image = nwGUI.windowIcon().pixmap(size, size).toImage()
        assert not image.isNull()
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(size // 4, size // 3).alpha() > 0

@pytest.mark.gui
def test_workspace_bar(nwGUI, qtbot):
    workspace = nwGUI.studioWorkspace
    nwGUI.show()
    qtbot.wait(30)
    workspace.syncBooks()
    for action, button in workspace.bookCommands:
        assert action.isEnabled() == button.isEnabled()
        assert button.isHidden()
    assert workspace.booksButton.isVisible()
    assert not workspace.booksButton.icon().isNull()
    nwGUI.syntaxPanel.hide()
    workspace.toggleReferences()
    assert nwGUI.lorePanel.isHidden()
    workspace.toggleReferences()
    assert nwGUI.syntaxPanel.isHidden() and nwGUI.lorePanel.isVisible()


from tests.scriptorium.test_w4 import studio, _openBook, _openScene


@pytest.mark.gui
def test_workspace_layout(nwGUI, qtbot, studio):
    w = nwGUI
    w.show()
    _openBook(w, studio, 'B1')
    _openScene(qtbot, w, studio, 'B1', '### Scene\n\nMira waited.')
    w.lorePanel.pin(w.lorePanel.session.index.byName['Mira'])
    w.resize(1440, 900)
    qtbot.wait(100)
    tree = w.treePane.isVisible()
    w.resize(1024, 720)
    qtbot.wait(100)
    assert w.width() == 1024 and w.treePane.isHidden()
    assert w.lorePanel.isVisible() and w.syntaxPanel.isVisible()
    w.syntaxPanel.hide()
    pos = w.docEditor.textCursor().position()
    w.toggleFocusMode()
    qtbot.wait(80)
    assert SHARED.focusMode and w.studioBar.isHidden() and w.lorePanel.isHidden()
    w.toggleFocusMode()
    qtbot.wait(80)
    assert w.studioBar.isVisible() and w.lorePanel.isVisible() and w.syntaxPanel.isHidden()
    assert w.docEditor.textCursor().position() == pos
    w.resize(1440, 900)
    qtbot.wait(100)
    assert w.treePane.isVisible() == tree
