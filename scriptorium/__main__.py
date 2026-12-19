"""Start the UI worktree with python -m scriptorium."""

import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPixmap, QIcon, QPainter
from PyQt6.QtWidgets import QSplashScreen

import novelwriter

from scriptorium.branding import NAME
from scriptorium.design import ASSETS


class StudioSplash(QSplashScreen):
    def __init__(self):
        image = QPixmap(420, 204)
        image.fill(QColor("#F5F4F1"))
        with QPainter(image) as painter:
            QIcon(str(ASSETS / "Scriptorium.ico")).paint(painter, 170, 22, 80, 80)
        super().__init__(image)
        self.showStatus("")

    def showStatus(self, message):
        if message.startswith("Starting "):
            message = "Starting…"
        elif message == "novelWriter is ready ...":
            message = "Ready"
        self.showMessage(f"\n\n\n\n{NAME}\n{message}", Qt.AlignmentFlag.AlignCenter, QColor("#194F4D"))


def main():
    # Startup precedes the main window hook. Limit the override to this entry point.
    original = novelwriter.NSplashScreen
    try:
        novelwriter.NSplashScreen = StudioSplash
        novelwriter.main(sys.argv[1:])
    finally:
        novelwriter.NSplashScreen = original


if __name__ == "__main__":
    main()
