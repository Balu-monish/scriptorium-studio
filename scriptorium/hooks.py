"""Entry points called from novelWriter. See HOOKS.md."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtGui import QColor, QTextCharFormat

from scriptorium.names import MATCHER

if TYPE_CHECKING:
    from PyQt6.QtGui import QSyntaxHighlighter

    from novelwriter.guimain import GuiMain

_nameFormat: QTextCharFormat | None = None
_harperFormat: QTextCharFormat | None = None
_harper = None  # W1 demo: synchronous; W5 moves this off the typing path


def enableHarper(dialect: str | None = "en-GB") -> None:
    global _harper, _harperFormat
    if dialect is None:
        _harper = None
        return
    from scriptorium_harper import Checker

    _harper = Checker(dialect)
    _harperFormat = QTextCharFormat()
    _harperFormat.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
    _harperFormat.setUnderlineColor(QColor(0x2A, 0x6F, 0xDB))


def _merge(hl: QSyntaxHighlighter, a: int, b: int, fmt: QTextCharFormat) -> None:
    for x in range(a, b):
        cFmt = hl.format(x)
        cFmt.merge(fmt)
        hl.setFormat(x, 1, cFmt)


def _fmt() -> QTextCharFormat:
    global _nameFormat
    if _nameFormat is None:
        _nameFormat = QTextCharFormat()
        _nameFormat.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
        _nameFormat.setUnderlineColor(QColor(0xC0, 0x7A, 0x1E))
        _nameFormat.setForeground(QColor(0xC0, 0x7A, 0x1E))
    return _nameFormat


def highlightBlock(hl: QSyntaxHighlighter, text: str, offset: int, utf16Map: list[int] | None) -> None:
    """HOOK 1: mark lore names in one block (called by GuiDocHighlighter)."""
    spans = [(s, e, _fmt()) for s, e, _ in MATCHER.find(text[offset:])]
    if _harper is not None and _harperFormat is not None:
        spans += [(s, e, _harperFormat) for s, e, *_ in _harper.check(text[offset:])]
    for start, end, fmt in spans:
        a, b = start + offset, end + offset
        if utf16Map:
            a, b = utf16Map[a], utf16Map[b]
        _merge(hl, a, b, fmt)


def attachMain(main: GuiMain) -> None:
    """HOOK 2: add Studio widgets to the main window (called by GuiMain)."""
    from PyQt6.QtCore import Qt

    from scriptorium.controller import StudioController
    from scriptorium.session import LoreSession
    from scriptorium.sidepanel import LorePanel
    from scriptorium.studiobar import StudioBar

    session = LoreSession(parent=main)
    controller = StudioController(main, session)
    panel = LorePanel(main, main.docEditor, session)
    bar = StudioBar(controller, main)
    main.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
    controller.pinRequested.connect(panel.pin)
    controller.message.connect(panel.statusLine.setText)
    panel.jumpRequested.connect(controller.jumpTo)
    main.studio = controller
    main.studioBar = bar
    main.lorePanel = panel
