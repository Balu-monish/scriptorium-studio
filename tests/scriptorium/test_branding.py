"""Check Studio branding with the real Qt dialogs."""

import pytest

from novelwriter.dialogs.about import GuiAbout
from novelwriter.tools.welcome import GuiWelcome
from scriptorium.__main__ import StudioSplash, main
from scriptorium.branding import NAME


@pytest.mark.gui
def testStudioIdentity(nwGUI, qtbot):
    assert nwGUI.windowTitle() == NAME
    nwGUI._updateWindowTitle("My novelWriter journal")
    assert nwGUI.windowTitle() == f"My novelWriter journal - {NAME}"
    assert nwGUI.tr("Do you want to exit novelWriter?") == f"Do you want to exit {NAME}?"
    assert nwGUI.tr("Keep this") == "Keep this"
    for action in nwGUI.mainMenu.helpMenu.actions():
        assert all(word not in action.text() for word in ("novelWriter", "GitHub", "Qt"))
    for dialog in (GuiWelcome(nwGUI), GuiAbout(nwGUI)):
        qtbot.addWidget(dialog)
        dialog.show()
        assert dialog.nwLogo.isHidden()
        assert dialog.nwLabel.text() == NAME
        if isinstance(dialog, GuiAbout):
            assert "GPL" in dialog.nwLicence.text()
            assert dialog.txtCredits.toPlainText()
        else:
            assert dialog.nwInfo.isHidden()
        dialog.hide()


@pytest.mark.gui
def testStudioSplash(qapp, qtbot, monkeypatch):
    import novelwriter

    original = novelwriter.NSplashScreen

    def start(args):
        splash = novelwriter.NSplashScreen()
        qtbot.addWidget(splash)
        assert isinstance(splash, StudioSplash)
        splash.showStatus("Starting novelWriter ...")
        assert NAME in splash.message()
        assert "novelWriter" not in splash.message()
        splash.showStatus("novelWriter is ready ...")
        assert "novelWriter" not in splash.message()

    monkeypatch.setattr(novelwriter, "main", start)
    main()
    assert novelwriter.NSplashScreen is original
