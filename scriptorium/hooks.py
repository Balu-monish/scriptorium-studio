"""Entry points called from novelWriter. See HOOKS.md."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtGui import QColor, QTextCharFormat

from scriptorium import maps
from scriptorium.names import MATCHER

if TYPE_CHECKING:
    from PyQt6.QtGui import QSyntaxHighlighter

    from novelwriter.guimain import GuiMain
    from scriptorium.grammar import GrammarService

GRAMMAR: GrammarService | None = None
maps.prepare()  # web view setup for Maps (W8): must happen before novelWriter creates the QApplication
_nameFormat: QTextCharFormat | None = None


def _fmt() -> QTextCharFormat:
    global _nameFormat
    if _nameFormat is None:
        _nameFormat = QTextCharFormat()
        _nameFormat.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
        _nameFormat.setUnderlineColor(QColor(0xC0, 0x7A, 0x1E))
    return _nameFormat


def _merge(hl: QSyntaxHighlighter, a: int, b: int, fmt: QTextCharFormat) -> None:
    for x in range(a, b):
        cFmt = hl.format(x)
        cFmt.merge(fmt)
        hl.setFormat(x, 1, cFmt)


def highlightBlock(hl: QSyntaxHighlighter, text: str, offset: int, utf16Map: list[int] | None) -> None:
    """HOOK 1: mark lore names and grammar issues in one block (called by GuiDocHighlighter)."""
    body = text[offset:]
    spans = [(s, e, _fmt()) for s, e, _ in MATCHER.find(body)]
    if GRAMMAR is not None and not text.startswith("%"):
        hits = GRAMMAR.lintsFor(hl, body)
        if hits:
            spans += [(s, e, GRAMMAR.format()) for s, e, *_ in hits]
    for start, end, fmt in spans:
        a, b = start + offset, end + offset
        if utf16Map:
            a, b = utf16Map[a], utf16Map[b]
        _merge(hl, a, b, fmt)


def attachMain(main: GuiMain) -> None:
    """HOOK 2: add Studio widgets to the main window (called by GuiMain)."""
    from PyQt6.QtCore import Qt

    from scriptorium.branding import applyBranding
    from scriptorium.controller import StudioController
    from scriptorium.dashboard import attach as attachDashboard
    from scriptorium.maps import attach as attachMaps
    from scriptorium.session import LoreSession
    from scriptorium.sidepanel import LorePanel
    from scriptorium.studiobar import StudioBar
    from scriptorium.syntaxpanel import SyntaxPanel
    from scriptorium.tools import attach as attachTools

    applyBranding(main)
    session = LoreSession(parent=main)
    controller = StudioController(main, session)
    panel = LorePanel(main, main.docEditor, session)
    bar = StudioBar(controller, main)
    main.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
    controller.pinRequested.connect(panel.pin)
    controller.message.connect(panel.statusLine.setText)
    panel.jumpRequested.connect(controller.jumpTo)
    syntax = SyntaxPanel(main, main.docEditor, below=panel)
    main.dashboard = attachDashboard(bar, controller, panel)
    main.studioTools = attachTools(bar, controller, panel)
    main.studioMaps = attachMaps(controller, main.studioTools, panel)
    main.studio = controller
    main.studioBar = bar
    main.lorePanel = panel
    main.syntaxPanel = syntax
    from scriptorium.workspace import StudioWorkspace
    main.studioWorkspace = StudioWorkspace(main)
    from scriptorium.library import Library
    main.library = Library(main)
    from scriptorium.reading import Reading
    main.reading = Reading(main)
    from scriptorium.studio_tools import StudioTools
    main.toolsPanel = StudioTools(main)
    useBookmarkStatusShape()


def useBookmarkStatusShape() -> None:
    """Draw the STAR status shape as a bookmark. The stored key stays STAR, so projects stay compatible."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QPainterPath, QPolygonF

    from novelwriter.core import status
    from novelwriter.enum import nwStatusShape

    path = QPainterPath()
    path.addPolygon(QPolygonF([
        QPointF(9, 3), QPointF(39, 3), QPointF(39, 45),
        QPointF(24, 34), QPointF(9, 45), QPointF(9, 3),
    ]))
    status._SHAPES._cache[nwStatusShape.STAR] = path


def startLibrary(main: GuiMain) -> bool:
    """HOOK 2: at start-up, show the Studio library instead of novelWriter's welcome dialog.

    GuiMain sets main._studioStartup when it opened no project from the command line.
    Only that first call is replaced: the menu and the library still reach the dialog.
    """
    if not getattr(main, "_studioStartup", False):
        return False
    main._studioStartup = False
    if not main.studio.session.projects():
        return False
    main.library.present()
    return True


# HOOK 3: Studio text rules for counting and export (see publication.py)

def countText(project, text: str, counts: tuple[int, int, int]) -> tuple[int, int, int]:
    """Count a Studio book's text without private scene titles and with @handles as names."""
    from novelwriter.text.counting import standardCounter

    from scriptorium.publication import countSource

    source = countSource(project, text)
    return counts if source is text else standardCounter(source)


def liveCountText(text: str) -> str:
    """The text the live word counter should count for the open document."""
    from novelwriter import SHARED

    from scriptorium.publication import countSource

    return countSource(SHARED.project, text) if SHARED.hasProject else text


def exportText(project, text: str) -> str:
    from scriptorium.publication import exportText as expand

    return expand(project, text)


def exportRules(project, isNovel: bool):
    """Rules for one document export, or None outside Studio books."""
    from scriptorium.publication import ExportRules

    return ExportRules.forProject(project, isNovel)


def blockText(hl: QSyntaxHighlighter, text: str) -> str:
    """HOOK 1: a block that starts with a resolved lore mention is prose, not an @ keyword line."""
    reading = getattr(hl, "reading", None)
    if reading is not None and text.startswith("@") and reading.startsMention(text):
        from scriptorium.publication import ProseLine

        return ProseLine(text)
    return text


def readingFormat(hl: QSyntaxHighlighter, text: str, utf16Map: list[int] | None) -> None:
    """HOOK 1: hide markup in Live Preview reading mode."""
    if (reading := getattr(hl, "reading", None)) is not None:
        reading.format(hl, text, utf16Map)


# HOOK 4: save, recovery and close guards

def keepDocument(main: GuiMain) -> bool:
    """True while the open document holds edits that could not be saved (so it must stay open)."""
    if getattr(main, "_studioDiscard", False):
        return False
    editor = main.docEditor
    return bool(editor.docHandle and editor.docChanged)


def canCloseProject(main: GuiMain) -> bool:
    """Refuse to close the project while a document holds edits that could not be saved.

    Unsaved Lore edits do not refuse: the Lore session keeps them (see StudioTools.beforeClose).
    """
    if getattr(main, "_studioDiscard", False):
        return True
    if keepDocument(main):
        return False
    tools = getattr(main, "toolsPanel", None)
    return tools is None or tools.beforeClose()


def canQuit(main: GuiMain) -> bool:
    """Save before quitting. If work is still unsaved, ask whether to quit anyway.

    Nothing unsaved never refuses. Confirming discards the unsaved work, so the
    project and the window then close normally.
    """
    from novelwriter import SHARED

    if not SHARED.hasProject:
        return True
    main.docPanes.saveDocument()
    if canCloseProject(main):
        return True
    if not SHARED.question([
        "Some changes could not be saved.",
        "Quit anyway? The unsaved changes will be lost.",
    ]):
        return False
    main._studioDiscard = True
    return True


def documentOpened(main: GuiMain) -> None:
    """Offer a recovery draft for the document that was just opened."""
    if (tools := getattr(main, "toolsPanel", None)) is not None:
        tools.checkDraft()


def saveFailed(editor, text: str) -> None:
    """Keep a local recovery draft of a document novelWriter could not save."""
    if (tools := getattr(editor, "studioTools", None)) is not None:
        tools.failedSave(text)


# HOOK 5: Studio colour themes

def themeFiles() -> list:
    """Studio theme files (scriptorium/assets/themes/)."""
    from scriptorium.design import ASSETS

    return sorted((ASSETS / "themes").glob("*.toml"))


def studioThemes() -> list:
    """List the Studio themes with novelWriter's own, before it loads the configured theme.

    While novelWriter's stock defaults are configured, make the Studio themes the
    defaults here, so the first theme load already uses them (no second repaint at
    start-up). A theme the user chose is kept.
    """
    from novelwriter import CONFIG

    from scriptorium.design import THEMES

    if (CONFIG.lightTheme, CONFIG.darkTheme) == ("default_light", "default_dark"):
        CONFIG.lightTheme, CONFIG.darkTheme = THEMES["Light"], THEMES["Dark"]
    return themeFiles()
