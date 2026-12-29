"""Miniatűr a rácsnézethez: a játék ikonja, ennek hiányában színes monogram."""

from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

from apps.core.covers import effective_icon
from apps.core.game_store import DEMO_LABEL, is_demo

THUMB_SIZE = 96

# Betöltött képek (útvonal, módosítási idő) szerint: a rácsnézet minden újrarajzoláskor
# kéri a borítót, a nagy (pl. 1024 px-es) PNG-t ne kelljen mindig újra kibontani.
_PIXMAP_CACHE: dict[tuple[str, float], QPixmap] = {}
_PIXMAP_CACHE_LIMIT = 256
_MAX_PIXMAP_SIDE = 512


def _load_pixmap(path: str) -> QPixmap | None:
    try:
        cache_key = (path, os.path.getmtime(path))
    except OSError:
        return None

    pixmap = _PIXMAP_CACHE.get(cache_key)

    if pixmap is None:
        pixmap = QPixmap(path)

        if pixmap.isNull():
            return None

        if max(pixmap.width(), pixmap.height()) > _MAX_PIXMAP_SIDE:
            pixmap = pixmap.scaled(
                _MAX_PIXMAP_SIDE,
                _MAX_PIXMAP_SIDE,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

        if len(_PIXMAP_CACHE) >= _PIXMAP_CACHE_LIMIT:
            _PIXMAP_CACHE.clear()

        _PIXMAP_CACHE[cache_key] = pixmap

    return pixmap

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


def paint_demo_ribbon(painter: QPainter, rect: QRect) -> None:
    """
    Ferde sárga "DEMÓ" szalag (corner ribbon) a borító jobb felső sarkában.
    Sötét körvonal és árnyék választja el a hasonló színű logóktól is.
    """

    text = DEMO_LABEL.upper()
    size = min(rect.width(), rect.height())
    band_height = max(12.0, size * 0.14)
    distance = band_height * 1.35  # a szalag közepe ennyire van a saroktól (merőlegesen)
    length = (distance + band_height) * 2.0 + band_height * 2

    font = QFont()
    font.setBold(True)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 110)
    font.setPixelSize(max(8, int(band_height * 0.62)))

    band = QRectF(-length / 2, distance - band_height / 2, length, band_height)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setClipRect(rect)
    painter.translate(rect.right() + 1, rect.top())
    painter.rotate(45)

    # Árnyék
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 90))
    painter.drawRect(band.translated(0, 2))

    # Szalag
    painter.setBrush(QColor("#f5c518"))
    painter.setPen(QPen(QColor("#5a4300"), 1))
    painter.drawRect(band)

    # Belső szaggatott díszcsík, mint a régi szalagokon
    inner_pen = QPen(QColor(90, 67, 0, 120), 1, Qt.PenStyle.DashLine)
    painter.setPen(inner_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(band.left(), band.top() + 2.5), QPointF(band.right(), band.top() + 2.5))
    painter.drawLine(QPointF(band.left(), band.bottom() - 2.5), QPointF(band.right(), band.bottom() - 2.5))

    painter.setFont(font)
    painter.setPen(QColor("#2b2000"))
    painter.drawText(band, Qt.AlignmentFlag.AlignCenter, text)
    painter.restore()


def game_cover_pixmap(game: dict) -> QPixmap | None:
    """A játék ikon-/borítóképe, vagy None, ha nincs (ilyenkor monogram kell)."""

    # A saját kép, ennek hiányában a programmal szállított borító (apps/core/covers.py).
    icon_path = effective_icon(game)

    if icon_path:
        return _load_pixmap(icon_path)

    return None


def game_thumbnail(game: dict) -> QIcon:
    icon_path = effective_icon(game)

    if icon_path:
        pixmap = _load_pixmap(icon_path)

        if pixmap is not None:
            return QIcon(pixmap)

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

    if is_demo(game):
        painter = QPainter(pixmap)
        paint_demo_ribbon(painter, QRect(0, 0, THUMB_SIZE, THUMB_SIZE))
        painter.end()

    return QIcon(pixmap)
