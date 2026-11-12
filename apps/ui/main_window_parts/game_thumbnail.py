"""Miniatűr a rácsnézethez: a játék ikonja, ennek hiányában színes monogram."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

THUMB_SIZE = 96

_PALETTE = ["#3b6fb5", "#2f8f6b", "#b5762f", "#7a4fb5", "#b5473b", "#2f8f9a", "#8f8f2f"]


def _initials(name: str) -> str:
    words = [word for word in str(name).split() if word[:1].isalnum()]

    if not words:
        return "?"

    if len(words) == 1:
        return words[0][:2].upper()

    return (words[0][0] + words[1][0]).upper()


def monogram_color(name: str) -> QColor:
    return QColor(_PALETTE[sum(ord(char) for char in str(name)) % len(_PALETTE)])


def monogram_text(name: str) -> str:
    return _initials(name)


def game_cover_pixmap(game: dict) -> QPixmap | None:
    """A játék ikon-/borítóképe, vagy None, ha nincs (ilyenkor monogram kell)."""

    icon_path = str(game.get("icon_path", "") or "")

    if icon_path and Path(icon_path).is_file():
        pixmap = QPixmap(icon_path)

        if not pixmap.isNull():
            return pixmap

    return None


def game_thumbnail(game: dict) -> QIcon:
    icon_path = str(game.get("icon_path", "") or "")

    if icon_path and Path(icon_path).is_file():
        icon = QIcon(icon_path)

        if not icon.isNull():
            return icon

    name = str(game.get("name", ""))
    color = QColor(_PALETTE[sum(ord(char) for char in name) % len(_PALETTE)])

    pixmap = QPixmap(THUMB_SIZE, THUMB_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(0, 0, THUMB_SIZE, THUMB_SIZE, 14, 14)
    painter.setPen(QColor("white"))
    font = QFont()
    font.setPixelSize(36)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(QRect(0, 0, THUMB_SIZE, THUMB_SIZE), Qt.AlignmentFlag.AlignCenter, _initials(name))
    painter.end()

    return QIcon(pixmap)
