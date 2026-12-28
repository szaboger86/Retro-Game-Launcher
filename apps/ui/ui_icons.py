"""
Vonalas ikonok a menükhöz és a Beállítások kategóriáihoz

Kódból rajzolódnak, ezért a színük a témát követi, és nem kell hozzájuk sem
képfájl, sem SVG-támogatás (a QtSvg nincs a deb csomag függőségei között).
Minden ikon egy 24×24-es rácson megadott alakzatokból áll.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from apps.ui.theme import is_dark

_GRID = 24
_STROKE = 1.8
_SIZES = (16, 20, 24, 32, 48, 64)

_COLOR_DARK = QColor("#6fd3e0")
_COLOR_LIGHT = QColor("#1f6f84")

_ICON_PROPERTY = "ui_icon"


def _gear() -> list[tuple]:
    points = []

    for tooth in range(8):
        for offset, radius in ((-15, 7), (-9, 9.8), (9, 9.8), (15, 7)):
            angle = math.radians(tooth * 45 + offset)
            points += [12 + radius * math.cos(angle), 12 + radius * math.sin(angle)]

    return [("line", *points, *points[:2]), ("circle", 12, 12, 3)]


# ("line", x1, y1, x2, y2, ...)          törött vonal
# ("curve", x, y, (x1, y1, x2, y2, x3, y3), ...)  Bézier-görbék egymás után
# ("rect", x, y, szélesség, magasság, sugár)
# ("circle", x, y, sugár)   ("dot", x, y, sugár): kitöltött
# ("arc", x, y, sugár, kezdőszög, ívszög): fokban, 0 = jobbra, az óramutatóval szemben
_SHAPES: dict[str, list[tuple]] = {
    "folder-add": [
        ("line", 3, 19, 3, 5, 9, 5, 11.5, 8, 21, 8, 21, 19, 3, 19),
        ("line", 12, 10.8, 12, 16.2),
        ("line", 9.3, 13.5, 14.7, 13.5),
    ],
    "save": [
        ("line", 4, 4, 16.5, 4, 20, 7.5, 20, 20, 4, 20, 4, 4),
        ("line", 8, 4, 8, 9, 15, 9, 15, 4),
        ("line", 7.5, 20, 7.5, 13.5, 16.5, 13.5, 16.5, 20),
    ],
    "open": [
        ("line", 3, 19, 3, 5, 9, 5, 11.5, 8, 18.5, 8, 18.5, 11),
        ("line", 3, 19, 6.5, 11, 22, 11, 18.5, 19, 3, 19),
    ],
    "properties": [
        ("line", 3, 6, 12, 6),
        ("line", 17, 6, 21, 6),
        ("circle", 14.5, 6, 2.3),
        ("line", 3, 12, 5, 12),
        ("line", 10, 12, 21, 12),
        ("circle", 7.5, 12, 2.3),
        ("line", 3, 18, 13, 18),
        ("line", 18, 18, 21, 18),
        ("circle", 15.5, 18, 2.3),
    ],
    "trash": [
        ("line", 4, 6.5, 20, 6.5),
        ("line", 9, 6.5, 9, 3.5, 15, 3.5, 15, 6.5),
        ("line", 6, 6.5, 7, 20.5, 17, 20.5, 18, 6.5),
        ("line", 10, 10.5, 10, 16.5),
        ("line", 14, 10.5, 14, 16.5),
    ],
    "settings": _gear(),
    "exit": [
        ("line", 13, 4, 4, 4, 4, 20, 13, 20),
        ("line", 9.5, 12, 21, 12),
        ("line", 17, 8, 21, 12, 17, 16),
    ],
    "sound": [
        ("line", 3, 9.5, 7, 9.5, 12, 5, 12, 19, 7, 14.5, 3, 14.5, 3, 9.5),
        ("arc", 12, 12, 4, -45, 90),
        ("arc", 12, 12, 8, -45, 90),
    ],
    "book": [
        ("line", 12, 6.5, 9.5, 5, 3, 5, 3, 18.5, 9.5, 18.5, 12, 20, 14.5, 18.5, 21, 18.5, 21, 5, 14.5, 5, 12, 6.5),
        ("line", 12, 6.5, 12, 20),
    ],
    "gamepad": [
        ("rect", 2, 7, 20, 11.5, 5.5),
        ("line", 8, 10.2, 8, 15.2),
        ("line", 5.5, 12.7, 10.5, 12.7),
        ("dot", 15, 14.2, 1.3),
        ("dot", 18, 11.3, 1.3),
    ],
    "wand": [
        ("line", 3.5, 20.5, 14, 10),
        ("line", 17.5, 2.5, 17.5, 5.5),
        ("line", 17.5, 9.5, 17.5, 12.5),
        ("line", 12.5, 7.5, 15.5, 7.5),
        ("line", 19.5, 7.5, 22.5, 7.5),
        ("dot", 8, 6, 1.2),
        ("dot", 18.5, 17, 1.2),
    ],
    "log": [
        ("line", 14, 3, 5, 3, 5, 21, 19, 21, 19, 8, 14, 3, 14, 8, 19, 8),
        ("line", 8.5, 12.5, 15.5, 12.5),
        ("line", 8.5, 16.5, 15.5, 16.5),
    ],
    "info": [
        ("circle", 12, 12, 9),
        ("line", 12, 11, 12, 16.5),
        ("dot", 12, 7.6, 1.2),
    ],
    "palette": [
        (
            "curve", 12, 3,
            (6.5, 3, 3, 7, 3, 12),
            (3, 17, 7, 21, 11.5, 21),
            (14.5, 21, 14, 18.5, 13.5, 17.5),
            (12.8, 15.8, 14, 14.5, 15.5, 14.5),
            (18.5, 14.5, 21, 14, 21, 11),
            (21, 6, 17, 3, 12, 3),
        ),
        ("dot", 7.3, 12.2, 1.3),
        ("dot", 9.3, 7.8, 1.3),
        ("dot", 14, 7, 1.3),
        ("dot", 17.3, 10.2, 1.3),
    ],
    "wine": [
        ("curve", 7, 3, (5.5, 9, 7, 14, 12, 14), (17, 14, 18.5, 9, 17, 3)),
        ("line", 7, 3, 17, 3),
        ("line", 6.6, 8, 17.4, 8),
        ("line", 12, 14, 12, 21),
        ("line", 8, 21, 16, 21),
    ],
}


def _draw(painter: QPainter, shape: tuple, color: QColor) -> None:
    kind, *values = shape

    if kind == "line":
        painter.drawPolyline([QPointF(x, y) for x, y in zip(values[::2], values[1::2])])
    elif kind == "curve":
        path = QPainterPath(QPointF(values[0], values[1]))

        for segment in values[2:]:
            path.cubicTo(*segment)

        painter.drawPath(path)
    elif kind == "rect":
        x, y, width, height, radius = values
        painter.drawRoundedRect(QRectF(x, y, width, height), radius, radius)
    elif kind == "circle":
        x, y, radius = values
        painter.drawEllipse(QPointF(x, y), radius, radius)
    elif kind == "arc":
        x, y, radius, start, span = values
        painter.drawArc(
            QRectF(x - radius, y - radius, 2 * radius, 2 * radius), start * 16, span * 16
        )
    elif kind == "dot":
        x, y, radius = values
        path = QPainterPath()
        path.addEllipse(QPointF(x, y), radius, radius)
        painter.fillPath(path, color)


def _pixmap(name: str, size: int, color: QColor) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / _GRID, size / _GRID)
    painter.setPen(
        QPen(color, _STROKE, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    )

    for shape in _SHAPES[name]:
        _draw(painter, shape, color)

    painter.end()
    return pixmap


def ui_icon(name: str) -> QIcon:
    """Az ikon az aktuális téma színeivel."""

    palette = QApplication.palette()
    normal = _COLOR_DARK if is_dark(palette) else _COLOR_LIGHT
    # A kijelölt menüpont / kategória háttere türkiz: ott a szöveg színével látszik jól.
    highlighted = palette.color(QPalette.ColorRole.HighlightedText)
    disabled = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
    icon = QIcon()

    for size in _SIZES:
        icon.addPixmap(_pixmap(name, size, normal), QIcon.Mode.Normal)
        icon.addPixmap(_pixmap(name, size, highlighted), QIcon.Mode.Active)
        icon.addPixmap(_pixmap(name, size, highlighted), QIcon.Mode.Selected)
        icon.addPixmap(_pixmap(name, size, disabled), QIcon.Mode.Disabled)

    return icon


def set_action_icon(action: QAction, name: str) -> None:
    action.setProperty(_ICON_PROPERTY, name)
    action.setIcon(ui_icon(name))
    # Akkor is látszódjon, ha az asztali környezet a menüikonokat kikapcsolná.
    action.setIconVisibleInMenu(True)


def refresh_action_icons(window) -> None:
    """Témaváltás után az ablak menüikonjai az új téma színeivel."""

    for action in window.findChildren(QAction):
        name = action.property(_ICON_PROPERTY)

        if name:
            action.setIcon(ui_icon(name))
