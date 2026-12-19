"""Shared Studio geometry in Qt logical pixels. Colours live in native theme files."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Metrics:
    gap: int = 6
    inset: int = 10
    radius: int = 5
    control: int = 30
    toolbar: int = 42
    row: int = 26
    icon: int = 22
    references: int = 364
    compact: int = 1180


UI = Metrics()
ASSETS = Path(__file__).parent / "assets"
THEMES = {"Light": "scriptorium_light", "Dark": "scriptorium_dark", "Sepia": "scriptorium_sepia"}


def controlStyle() -> str:
    """Only Studio controls inherit these rules. Respect the active Qt palette."""
    return f"""
    QDockWidget::title {{ background: palette(alternate-base); color: palette(window-text);
        padding: 5px 10px; text-align: left; }}
    QToolBar {{ border: none; spacing: 5px; padding: 3px; }}
    QComboBox, QLineEdit {{ selection-background-color: palette(highlight); }}
    QPushButton, QToolButton {{ border: 1px solid transparent;
        border-radius: {UI.radius}px; padding: 3px 6px; min-height: {UI.control - 10}px; }}
    QPushButton:enabled:hover, QToolButton:enabled:hover {{ background: palette(alternate-base);
        border-color: palette(mid); }}
    QPushButton:pressed, QToolButton:checked {{ background: palette(highlight); color: palette(highlighted-text); }}
    QLineEdit, QComboBox {{ min-height: {UI.control - 10}px; padding: 3px;
        border: 1px solid palette(midlight); border-radius: {UI.radius}px; background: palette(base); }}
    QLineEdit:focus, QComboBox:focus, QPushButton:focus, QToolButton:focus {{ border-color: palette(highlight); }}
    QListWidget, QTreeWidget {{ border: none; background: palette(base); }}
    QListWidget::item {{ min-height: {UI.row}px; padding-left: 4px; }}
    QMenu {{ background: palette(base); color: palette(text); border: 1px solid palette(mid); }}
    QMenu::item {{ padding: 5px 24px; }}
    QMenu::item:selected {{ background: palette(highlight); color: palette(highlighted-text); }}
    QScrollBar:vertical {{ width: 10px; background: transparent; margin: 0; }}
    QScrollBar::handle:vertical {{ background: palette(mid); border-radius: 3px; margin: 2px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: palette(highlight); }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    """


def menuStyle(palette):
    """Use explicit colours so Windows dark mode cannot override light menu labels."""
    fg = palette.windowText().color().name()
    bg = palette.window().color().name()
    active = palette.highlight().color().name()
    selected = palette.highlightedText().color().name()
    return f"""
    QMenuBar {{ background: {bg}; color: {fg}; padding: 2px; }}
    QMenuBar::item {{ background: {bg}; color: {fg}; padding: 4px 8px; border-radius: 4px; }}
    QMenuBar::item:selected, QMenuBar::item:pressed {{
        background: {active}; color: {selected}; }}
    QMenu {{ background: {bg}; color: {fg}; }}
    QMenu::item:selected {{ background: {active}; color: {selected}; }}
    """
