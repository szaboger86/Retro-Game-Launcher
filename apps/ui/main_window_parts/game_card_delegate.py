"""
Kártyás megjelenés a rácsnézethez.

Minden játék egy kártya: felül borító (vagy színes monogram), alatta a név,
lent a futtató jelvénye. Kijelölve: ragyogó türkiz keret, hover: ugyanez vékonyabban, halványabban.
Mindkét esetben a kártya kissé megnő és megemelkedik, árnyékkal alatta.
A Beállításokban kikapcsolható (glow_selection): akkor csak egyszerű színes keret van.
A színek a paletta alapján számolódnak, ezért a sötét és a világos téma is jó.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from apps.core.game_store import is_demo
from apps.ui.main_window_parts.game_helpers import game_type_label
from apps.ui.main_window_parts.game_thumbnail import (
    game_cover_pixmap,
    monogram_color,
    monogram_text,
    paint_demo_ribbon,
)
from apps.ui.theme import ACCENT, is_dark

GAME_ROLE = Qt.ItemDataRole.UserRole
# Csoportfejléc a rácsban (game_grid.py): a csoport neve, darabszáma, össze van-e csukva.
GROUP_ROLE = Qt.ItemDataRole.UserRole + 20
GROUP_COUNT_ROLE = Qt.ItemDataRole.UserRole + 21
COLLAPSED_ROLE = Qt.ItemDataRole.UserRole + 22

CARD_WIDTH = 210
CARD_HEIGHT = 300
CARD_MARGIN = 20  # ebben a sávban fér el a kiemelt kártya növekedése, ragyogása, árnyéka
COVER_HEIGHT = 170
RADIUS = 12

# Kijelölés: élénk türkiz keret, körülötte kifelé halványuló ragyogás.
SELECTION_DARK = QColor("#6ff5f2")
SELECTION_LIGHT = QColor("#0fa3ba")
SELECTION_WIDTH = 5
GLOW_ALPHA = 230
# Rámutatáskor (hover) ugyanez, visszafogottabban.
HOVER_WIDTH = 3
HOVER_GLOW_ALPHA = 130
GLOW_SIZE = 12

# Kiemelkedés (kijelölve és hoverkor). Felül LIFT_TOP + GLOW_SIZE, alul
# LIFT_BOTTOM + SHADOW_OFFSET + GLOW_SIZE nem lehet több a CARD_MARGIN-nál.
LIFT_SIDE = 4
LIFT_TOP = 8
LIFT_BOTTOM = 2
SHADOW_OFFSET = 6
SHADOW_ALPHA = 150

_BADGE_COLORS = {
    "wine": "#c0505a",
    "dosbox": "#c9962f",
    "native": "#3f9a6b",
    "linux": "#3f9a6b",
}


def lifted_rect(card: QRect) -> QRect:
    """A kiemelt kártya helye: kicsit nagyobb, és feljebb csúszik."""

    return card.adjusted(-LIFT_SIDE, -LIFT_TOP, LIFT_SIDE, LIFT_BOTTOM)


def info_button_rect(card: QRect) -> QRect:
    # Bal felső sarok: a jobb felsőben a demó szalag van.
    return QRect(card.left() + 8, card.top() + 8, 26, 26)


def _wrap_lines(text: str, font: QFont, width: int, max_lines: int) -> list[str]:
    """Szószerinti sortörés; az utolsó megengedett sor végét "..."-ra rövidíti."""

    metrics = QFontMetrics(font)
    words = text.split()
    lines: list[str] = []
    current = ""

    for index, word in enumerate(words):
        candidate = f"{current} {word}".strip()

        if metrics.horizontalAdvance(candidate) <= width:
            current = candidate
            continue

        if current:
            lines.append(current)

        current = word

        if len(lines) == max_lines - 1:
            current = " ".join(words[index:])
            break

    if current:
        lines.append(current)

    lines = lines[:max_lines]
    lines[-1:] = [metrics.elidedText(lines[-1], Qt.TextElideMode.ElideRight, width)] if lines else []

    return lines


def highlight_color(palette: QPalette) -> QColor:
    """A kijelölt / rámutatott játék keretének és ragyogásának színe."""

    return SELECTION_DARK if is_dark(palette) else SELECTION_LIGHT


def card_outline(palette: QPalette, selected: bool, hovered: bool, glow: bool) -> tuple[QColor, int]:
    """A kártya keretének színe és vastagsága."""

    if not (selected or hovered):
        return card_border(palette), 1

    if glow:
        return highlight_color(palette), SELECTION_WIDTH if selected else HOVER_WIDTH

    if selected:
        return ACCENT, 2

    return QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), 110), 1


def card_background(palette: QPalette, highlighted: bool) -> QColor:
    base = palette.color(QPalette.ColorRole.Window)

    if is_dark(palette):
        return base.lighter(135 if highlighted else 115)

    return base.darker(104) if highlighted else QColor("#ffffff")


def card_border(palette: QPalette) -> QColor:
    return QColor(255, 255, 255, 28) if is_dark(palette) else QColor(0, 0, 0, 40)


def paint_shadow(painter: QPainter, card: QRect, palette: QPalette, radius: int = RADIUS) -> None:
    """Árnyék a megemelt kártya alatt."""

    alpha = SHADOW_ALPHA if is_dark(palette) else SHADOW_ALPHA // 2
    paint_glow(painter, card.translated(0, SHADOW_OFFSET), QColor("black"), alpha, radius)


def paint_glow(
    painter: QPainter, card: QRect, color: QColor, alpha: int, radius: int = RADIUS
) -> None:
    """Kifelé halványuló ragyogás a kártya körül, a margón belül maradva."""

    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)

    # Kívülről befelé egymásra rajzolt, kitöltött rétegek: a körvonalakkal ellentétben
    # a sarkoknál sem marad köztük rés. Minden réteg annyit ad hozzá, hogy az
    # összesített fedettség az adott távolságban a kívánt (opacity) legyen.
    covered = 0.0

    for distance in range(GLOW_SIZE, 0, -1):
        opacity = alpha / 255 * (1 - (distance - 1) / GLOW_SIZE) ** 1.5
        layer = QColor(color)
        layer.setAlphaF(1 - (1 - opacity) / (1 - covered))
        covered = opacity
        painter.setBrush(layer)
        painter.drawRoundedRect(
            QRectF(card).adjusted(-distance, -distance, distance, distance),
            radius + distance,
            radius + distance,
        )

    painter.restore()


class GameCardDelegate(QStyledItemDelegate):
    info_clicked = Signal(int)  # a játék sora a rácsban
    group_clicked = Signal(str)  # a csoportfejléc neve

    def __init__(self, parent=None):
        super().__init__(parent)
        self.glow = True  # ragyogó, kiemelkedő kijelölés (GameGrid.set_glow)

    def sizeHint(self, option, index) -> QSize:
        if index.data(GROUP_ROLE) is not None:
            view = self.parent()

            if hasattr(view, "header_size"):
                return view.header_size()

            return QSize(option.rect.width(), 38)

        return QSize(CARD_WIDTH + 2 * CARD_MARGIN, CARD_HEIGHT + 2 * CARD_MARGIN)

    def _paint_group_header(self, painter: QPainter, option, index) -> None:
        """Csoportfejléc: ▸/▾, a csoport neve, darabszám, alatta vékony vonal."""

        palette = option.palette
        rect = option.rect.adjusted(CARD_MARGIN, 4, -CARD_MARGIN, -2)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        collapsed = bool(index.data(COLLAPSED_ROLE))
        count = int(index.data(GROUP_COUNT_ROLE) or 0)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if hovered:
            hover = QColor(ACCENT)
            hover.setAlpha(40)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(hover)
            painter.drawRoundedRect(QRectF(rect), 6, 6)

        text_color = palette.color(QPalette.ColorRole.Text)

        arrow_font = QFont(option.font)
        arrow_font.setPointSizeF(option.font.pointSizeF() + 2)
        painter.setFont(arrow_font)
        painter.setPen(ACCENT)
        arrow_rect = QRect(rect.left() + 6, rect.top(), 20, rect.height())
        painter.drawText(arrow_rect, Qt.AlignmentFlag.AlignCenter, "▸" if collapsed else "▾")

        title_font = QFont(option.font)
        title_font.setBold(True)
        title_font.setPointSizeF(option.font.pointSizeF() + 2)
        painter.setFont(title_font)
        painter.setPen(text_color)
        title = str(index.data(GROUP_ROLE))
        title_rect = QRect(arrow_rect.right() + 6, rect.top(), rect.width() - 40, rect.height())
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)

        count_font = QFont(option.font)
        painter.setFont(count_font)
        muted = QColor(text_color)
        muted.setAlpha(150)
        painter.setPen(muted)
        title_width = QFontMetrics(title_font).horizontalAdvance(title)
        count_rect = QRect(title_rect.left() + title_width + 10, rect.top(), 200, rect.height())
        painter.drawText(count_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"({count})")

        line = QColor(text_color)
        line.setAlpha(45)
        painter.setPen(QPen(line, 1))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())

        painter.restore()

    def paint(self, painter: QPainter, option, index) -> None:
        if index.data(GROUP_ROLE) is not None:
            self._paint_group_header(painter, option, index)
            return

        view = self.parent()
        opacity = view.card_opacity(index) if hasattr(view, "card_opacity") else 1.0

        if opacity >= 1:
            self._paint_card(painter, option, index)
            return

        # Áttűnés közben a kártya egyetlen kész képként halványul: így a rétegei nem
        # látszanak át egymáson, és nem kell minden képkockán újrarajzolni a borítót.
        pixmap = view.fade_cache.get(index.row())

        if pixmap is None:
            ratio = painter.device().devicePixelRatioF()
            pixmap = QPixmap(option.rect.size() * ratio)
            pixmap.setDevicePixelRatio(ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            card_option = QStyleOptionViewItem(option)
            card_option.rect = QRect(QPoint(0, 0), option.rect.size())
            card_painter = QPainter(pixmap)
            self._paint_card(card_painter, card_option, index)
            card_painter.end()
            view.fade_cache[index.row()] = pixmap

        painter.save()
        painter.setOpacity(opacity)
        painter.drawPixmap(option.rect.topLeft(), pixmap)
        painter.restore()

    def _paint_card(self, painter: QPainter, option, index) -> None:
        game = index.data(GAME_ROLE) or {}
        palette = option.palette

        card = option.rect.adjusted(CARD_MARGIN, CARD_MARGIN, -CARD_MARGIN, -CARD_MARGIN)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        highlighted = hovered or selected
        background = card_background(palette, highlighted)
        border, width = card_outline(palette, selected, hovered, self.glow)
        lifted = highlighted and self.glow

        if lifted:
            card = lifted_rect(card)
            paint_shadow(painter, card, palette)
            paint_glow(painter, card, border, GLOW_ALPHA if selected else HOVER_GLOW_ALPHA)

        card_path = QPainterPath()
        card_path.addRoundedRect(QRectF(card), RADIUS, RADIUS)

        painter.fillPath(card_path, background)

        # Borító vagy monogram, a kártya lekerekített tetejére vágva.
        cover_height = COVER_HEIGHT + (card.height() - CARD_HEIGHT) // 2
        cover_rect = QRect(card.left(), card.top(), card.width(), cover_height)
        cover_clip = QPainterPath()
        cover_clip.addRect(QRectF(cover_rect))

        painter.save()
        painter.setClipPath(card_path.intersected(cover_clip))
        self._paint_cover(painter, cover_rect, game)

        if is_demo(game):
            paint_demo_ribbon(painter, cover_rect)

        painter.restore()

        # Név
        name = str(game.get("name", "") or "").strip() or "Névtelen játék"
        name_font = QFont(option.font)
        name_font.setBold(True)
        name_font.setPointSizeF(option.font.pointSizeF() + 2)
        painter.setFont(name_font)
        painter.setPen(palette.color(QPalette.ColorRole.Text))
        name_rect = QRect(card.left() + 10, cover_rect.bottom() + 8, card.width() - 20, 28)
        elided = QFontMetrics(name_font).elidedText(
            name, Qt.TextElideMode.ElideRight, name_rect.width()
        )
        painter.drawText(name_rect, Qt.AlignmentFlag.AlignCenter, elided)

        # Leírás: legfeljebb két sor, a végén "..." ha hosszabb
        description = str(game.get("description", "") or "").strip()

        if description:
            description_font = QFont(option.font)
            description_font.setPointSizeF(max(option.font.pointSizeF() - 1, 7))
            painter.setFont(description_font)
            muted = QColor(palette.color(QPalette.ColorRole.Text))
            muted.setAlpha(170)
            painter.setPen(muted)

            line_height = QFontMetrics(description_font).height()
            lines = _wrap_lines(description, description_font, card.width() - 24, 3)

            for number, line in enumerate(lines):
                line_rect = QRect(
                    card.left() + 12,
                    name_rect.bottom() + 2 + number * line_height,
                    card.width() - 24,
                    line_height,
                )
                painter.drawText(line_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, line)

        # Futtató jelvénye
        self._paint_badge(painter, option, card, game)

        # Keret (a kijelölés színes, vastagabb)
        # Kiemelve 1 px-lel kijjebb: a kártya sötét széle ne látsszon ki a sarkoknál.
        inset = width / 2 - (1 if lifted else 0)
        painter.setPen(QPen(border, width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            QRectF(card).adjusted(inset, inset, -inset, -inset), RADIUS - inset, RADIUS - inset
        )

        # Info gomb: csak hoverre vagy kijelölve
        if hovered or selected:
            self._paint_info_button(painter, card)

        painter.restore()

    def _paint_cover(self, painter: QPainter, rect: QRect, game: dict) -> None:
        pixmap = game_cover_pixmap(game)

        if pixmap is not None:
            # A teljes kép látszik (nincs levágás), sötét háttéren.
            painter.fillRect(rect, QColor(24, 30, 34))
            scaled = pixmap.scaled(
                rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = rect.left() + (rect.width() - scaled.width()) // 2
            y = rect.top() + (rect.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
            return

        name = str(game.get("name", ""))
        color = monogram_color(name)
        painter.fillRect(rect, color.darker(125))

        font = QFont()
        font.setPixelSize(46)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("white"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, monogram_text(name))

    def _paint_badge(self, painter: QPainter, option, card: QRect, game: dict) -> None:
        game_type = str(game.get("type", "")).lower()
        label = game_type_label(game_type)
        color = QColor(_BADGE_COLORS.get(game_type, "#7a868c"))

        font = QFont(option.font)
        font.setPointSizeF(max(option.font.pointSizeF() - 1, 7))
        painter.setFont(font)

        text_width = QFontMetrics(font).horizontalAdvance(label)
        badge = QRect(card.left() + 12, card.bottom() - 30, text_width + 20, 20)

        painter.setPen(QPen(color, 1))
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), 36))
        painter.drawRoundedRect(badge, 10, 10)
        painter.setPen(color.lighter(125) if is_dark(option.palette) else color.darker(120))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_info_button(self, painter: QPainter, card: QRect) -> None:
        rect = info_button_rect(card)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 26, 30, 190))
        painter.drawEllipse(rect)

        font = QFont()
        font.setBold(True)
        font.setPixelSize(15)
        painter.setFont(font)
        painter.setPen(QColor("white"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "i")

    def editorEvent(self, event, model, option, index) -> bool:
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
            and index.data(GROUP_ROLE) is not None
        ):
            self.group_clicked.emit(str(index.data(GROUP_ROLE)))
            return True

        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
        ):
            card = option.rect.adjusted(CARD_MARGIN, CARD_MARGIN, -CARD_MARGIN, -CARD_MARGIN)
            position = event.position().toPoint()

            # Kattintáskor az egér a kártyán áll, tehát az kiemelt helyzetben látszik.
            if info_button_rect(lifted_rect(card) if self.glow else card).contains(position):
                self.info_clicked.emit(index.row())
                return True

        return super().editorEvent(event, model, option, index)
