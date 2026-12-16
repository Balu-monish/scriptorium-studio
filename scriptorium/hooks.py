"""Entry points called from novelWriter. See HOOKS.md."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtGui import QColor, QTextCharFormat

from scriptorium.names import MATCHER

if TYPE_CHECKING:
    from PyQt6.QtGui import QSyntaxHighlighter

    from novelwriter.guimain import GuiMain

_nameFormat: QTextCharFormat | None = None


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
    hits = MATCHER.find(text[offset:])
    if not hits:
        return
    fmt = _fmt()
    for start, end, _ in hits:
        a, b = start + offset, end + offset
        if utf16Map:
            a, b = utf16Map[a], utf16Map[b]
        for x in range(a, b):
            cFmt = hl.format(x)
            cFmt.merge(fmt)
            hl.setFormat(x, 1, cFmt)


def attachMain(main: GuiMain) -> None:
    """HOOK 2: add Studio widgets to the main window (called by GuiMain)."""
    from scriptorium.sidepanel import LorePanel

    main.lorePanel = LorePanel(main, main.docEditor)
