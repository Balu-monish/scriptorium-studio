"""Lore side panel. W1: a placeholder that follows the cursor."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDockWidget, QLabel, QMainWindow, QTextEdit

from scriptorium.names import MATCHER


class LorePanel(QDockWidget):

    def __init__(self, main: QMainWindow, editor: QTextEdit) -> None:
        super().__init__("Lore", main)
        self.setObjectName("ScriptoriumLorePanel")
        self._editor = editor
        self._label = QLabel(self)
        self._label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._label.setWordWrap(True)
        self._label.setMargin(8)
        self.setWidget(self._label)
        main.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        editor.cursorPositionChanged.connect(self.onCursorMoved)
        self.onCursorMoved()

    def onCursorMoved(self) -> None:
        cursor = self._editor.textCursor()
        block = cursor.block()
        name = MATCHER.at(block.text(), cursor.positionInBlock())
        line = f"Line {block.blockNumber() + 1}, col {cursor.positionInBlock() + 1}"
        self._label.setText(f"{line}\n\n{name or '—'}")

    def currentName(self) -> str | None:
        cursor = self._editor.textCursor()
        return MATCHER.at(cursor.block().text(), cursor.positionInBlock())
