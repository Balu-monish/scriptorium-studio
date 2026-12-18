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
        _nameFormat.setForeground(QColor(0xC0, 0x7A, 0x1E))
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

    from scriptorium.controller import StudioController
    from scriptorium.dashboard import attach as attachDashboard
    from scriptorium.maps import attach as attachMaps
    from scriptorium.session import LoreSession
    from scriptorium.sidepanel import LorePanel
    from scriptorium.studiobar import StudioBar
    from scriptorium.syntaxpanel import SyntaxPanel
    from scriptorium.tools import attach as attachTools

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
