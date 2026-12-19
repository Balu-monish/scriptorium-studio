"""Studio display identity, independent of file formats and settings paths."""

from PyQt6.QtCore import QEvent, QTranslator
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtWidgets import QApplication, QStyle

from scriptorium.design import ASSETS
from novelwriter import CONFIG
from novelwriter.dialogs.about import GuiAbout
from novelwriter.tools.welcome import GuiWelcome

NAME = "Scriptorium Studio"

_COPY = {
    "Project file does not appear to be a novelWriterXML file.": "Unrecognized project file format.",
    "novelWriter is ready ...": f"{NAME} is ready",
    "Do you want to exit novelWriter?": f"Do you want to exit {NAME}?",
    "Ask before exiting novelWriter": "Ask before exiting",
    "Some changes will not be applied until novelWriter has been restarted.":
        "Restart the application to apply all changes.",
    "You are now running novelWriter version {0}.": "Editor engine updated to version {0}.",
    "novelWriter Project File": "Project File",
    "novelWriter Project File or Zip File": "Project File or Zip File",
}


class _StudioDisplay(QTranslator):
    """Translate only known interface strings. Leave user content untouched."""

    def translate(self, context, sourceText, disambiguation=None, n=-1):
        return _COPY.get(sourceText)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, (GuiWelcome, GuiAbout)):
            obj.nwLogo.hide()
            obj.nwLabel.setText(NAME)
            font = obj.nwLabel.font()
            font.setFamily("Georgia")
            font.setBold(False)
            font.setPixelSize(24)
            obj.nwLabel.setFont(font)
            if isinstance(obj, GuiWelcome):
                obj.nwInfo.hide()
                delegate = obj.tabOpen.itemDelegate
                delegate._icon = obj.windowIcon().pixmap(delegate._icon.size())
            else:
                obj.setWindowTitle("Credits and licenses")
        return False


def applyBranding(main):
    """Install once per application, including when a main window is recreated."""
    app = QApplication.instance()
    if app.findChild(_StudioDisplay) is None:
        display = _StudioDisplay(app)
        app.installTranslator(display)
        app.installEventFilter(display)
    CONFIG.appName = NAME
    QGuiApplication.setApplicationDisplayName(NAME)
    main.setWindowTitle(NAME)
    main.nwIcon = QIcon(str(ASSETS / "Scriptorium.ico"))
    if main.nwIcon.isNull():
        main.nwIcon = main.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
    main.setWindowIcon(main.nwIcon)
    QApplication.setWindowIcon(main.nwIcon)
    menu = main.mainMenu
    menu.aAboutNW.setText("Credits and licenses")
    menu.aAboutQt.setText("Framework credits")
    menu.aIssue.setText("Report an issue (online)")
    menu.aQuestion.setText("Ask a question (online)")
    menu.aWebsite.setText("Editor website (online)")
