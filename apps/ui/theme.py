"""
Retro Game Launcher - sötét és világos téma

Fusion stílus + saját paletta. A kártyák (game_card_delegate.py) a paletta
alapján rajzolnak, ezért a téma váltásakor maguktól átszíneződnek.
"""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

THEME_DARK = "dark"
THEME_LIGHT = "light"

ACCENT = QColor("#4fb3c8")


def _dark_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#2b343a"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#e6ebee"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#222a2f"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#2b343a"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#11171a"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#e6ebee"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#e6ebee"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#323d44"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e6ebee"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#ff5555"))
    palette.setColor(QPalette.ColorRole.Link, ACCENT)
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2f7f93"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#8a979e"))

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#6f7c83"))

    return palette


def _light_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#eef1f3"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1c2428"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#f3f5f6"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#ffffdc"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#1c2428"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1c2428"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#e2e7ea"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#1c2428"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#cc0000"))
    palette.setColor(QPalette.ColorRole.Link, QColor("#1f6f84"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#3a9bb3"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#7a868c"))

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#9aa5aa"))

    return palette


def apply_theme(theme: str) -> None:
    app = QApplication.instance()

    if app is None:
        return

    app.setStyle("Fusion")
    app.setPalette(_light_palette() if theme == THEME_LIGHT else _dark_palette())

    # A saját stílusleírású widgetek (címek, gombok) a Qt-nál megtartják a régi
    # palettát, ha menet közben váltunk; a stílusleírás újraalkalmazása frissíti őket.
    for widget in app.allWidgets():
        stylesheet = widget.styleSheet()

        if stylesheet:
            widget.setStyleSheet("")
            widget.setStyleSheet(stylesheet)


def is_dark(palette: QPalette) -> bool:
    return palette.color(QPalette.ColorRole.Window).lightness() < 128
