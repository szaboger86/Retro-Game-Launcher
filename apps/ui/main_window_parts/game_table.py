"""
Lista nézet: a sorok a rácsnézet kártyáihoz hasonlóan jelennek meg.

Minden sor egy lapos kártya; a kijelölt és a rámutatott sor ragyogó türkiz keretet
kap és kissé megemelkedik (a színek és a ragyogás közösek a game_card_delegate.py-jal).

A kártyákat a táblázat rajzolja a cellák alá, mert a keret több oszlopon átnyúlik,
a ragyogás pedig a szomszédos sorokra is; a cellák csak az ikont és a szöveget adják.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QRectF
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QWidget,
)

from apps.ui.main_window_parts.game_card_delegate import (
    GLOW_ALPHA,
    HOVER_GLOW_ALPHA,
    card_background,
    card_outline,
    highlight_color,
    paint_glow,
    paint_shadow,
)

ROW_HEIGHT = 54
ROW_RADIUS = 10
SIDE_MARGIN = 16
LIFT_SIDE = 4
CONTENT_PADDING = 12

# A kártya (felső, alsó) margója a soron belül: kiemelve kicsit nagyobb és feljebb van.
_REST_MARGINS = (8, 4)
_LIFTED_MARGINS = (4, 6)


class _RowDelegate(QStyledItemDelegate):
    """Csak a tartalmat rajzolja; a kijelölés és a hover hátterét a táblázat adja."""

    def paint(self, painter, option, index) -> None:
        top, bottom = self.parent().row_margins(index.row())
        left = SIDE_MARGIN + CONTENT_PADDING if index.column() == 0 else 0
        option.rect = option.rect.adjusted(left, top, 0, -bottom)
        super().paint(painter, option, index)

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        option.state &= ~(
            QStyle.StateFlag.State_Selected
            | QStyle.StateFlag.State_HasFocus
            | QStyle.StateFlag.State_MouseOver
        )


class GameTable(QTableWidget):
    """Játéklista kártyaszerű sorokkal."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self._hovered_row = -1
        self._glow = True
        self.setShowGrid(False)
        self.setMouseTracking(True)
        self.setItemDelegate(_RowDelegate(self))

        # A Qt saját kijelölési sávja eltakarná a kártyát. Csak ez az egy szín egyedi,
        # a többi továbbra is a témát követi.
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 0, 0, 0))
        self.setPalette(palette)
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.model().rowsRemoved.connect(lambda *_: self._set_hovered_row(-1))

    def set_row_button(self, row: int, column: int, button: QWidget) -> None:
        """Gomb a sorba; a sorral együtt emelkedik, és fölötte is él a sor kiemelése."""

        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.addWidget(button)

        for widget in (holder, button):
            widget.setMouseTracking(True)
            widget.installEventFilter(self)

        self.setCellWidget(row, column, holder)
        self._place_button(row, column)

    # --- kiemelt sorok ---------------------------------------------------

    def set_glow(self, enabled: bool) -> None:
        """Ragyogó, kiemelkedő kijelölés; kikapcsolva egyszerű színes keret."""

        if enabled != self._glow:
            self._glow = enabled
            self._refresh_highlight()

    def _is_selected(self, row: int) -> bool:
        return self.selectionModel().isRowSelected(row)

    def _is_highlighted(self, row: int) -> bool:
        return row == self._hovered_row or self._is_selected(row)

    def _is_lifted(self, row: int) -> bool:
        return self._glow and self._is_highlighted(row)

    def row_margins(self, row: int) -> tuple[int, int]:
        return _LIFTED_MARGINS if self._is_lifted(row) else _REST_MARGINS

    def _set_hovered_row(self, row: int) -> None:
        if row != self._hovered_row:
            self._hovered_row = row
            self._refresh_highlight()

    def _refresh_highlight(self) -> None:
        for row in range(self.rowCount()):
            for column in range(self.columnCount()):
                self._place_button(row, column)

        # A ragyogás a szomszédos sorokra is átnyúlik, ezért a teljes nézet frissül.
        self.viewport().update()

    def _place_button(self, row: int, column: int) -> None:
        holder = self.cellWidget(row, column)

        if holder is not None:
            top, bottom = self.row_margins(row)
            holder.layout().setContentsMargins(
                CONTENT_PADDING, top, SIDE_MARGIN + CONTENT_PADDING, bottom
            )

    def _hover_at_cursor(self, global_position) -> None:
        position = self.viewport().mapFromGlobal(global_position)
        inside = self.viewport().rect().contains(position)
        self._set_hovered_row(self.rowAt(position.y()) if inside else -1)

    def selectionChanged(self, selected, deselected) -> None:
        super().selectionChanged(selected, deselected)
        self._refresh_highlight()

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.MouseMove:
            self._hover_at_cursor(event.globalPosition().toPoint())
        elif event.type() == QEvent.Type.Leave:
            self._set_hovered_row(-1)

        return super().viewportEvent(event)

    def eventFilter(self, watched, event) -> bool:
        # A gomb fölött a táblázat nem kap egéreseményt.
        if event.type() in (QEvent.Type.Enter, QEvent.Type.MouseMove):
            self._hover_at_cursor(event.globalPosition().toPoint())

        return super().eventFilter(watched, event)

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        super().scrollContentsBy(dx, dy)

        # Görgetéskor másik sor kerül az álló egér alá.
        if self._hovered_row >= 0:
            self._hover_at_cursor(self.cursor().pos())

        self.viewport().update()

    # --- rajzolás --------------------------------------------------------

    def _card_rect(self, row: int) -> QRect:
        top, bottom = self.row_margins(row)
        side = SIDE_MARGIN - (LIFT_SIDE if self._is_lifted(row) else 0)
        return QRect(
            side,
            self.rowViewportPosition(row) + top,
            self.viewport().width() - 2 * side,
            self.rowHeight(row) - top - bottom,
        )

    def paintEvent(self, event) -> None:
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()

        # Egy sorral túl is, mert a képen kívüli sor ragyogása belóghat.
        height = self.viewport().height()
        rows = [
            row
            for row in range(self.rowCount())
            if -ROW_HEIGHT <= self.rowViewportPosition(row) + self.rowHeight(row)
            and self.rowViewportPosition(row) <= height + ROW_HEIGHT
        ]
        highlighted = [row for row in rows if self._is_highlighted(row)]

        for row in rows:
            if row not in highlighted:
                self._paint_card(painter, row, palette)

        # Előbb minden ragyogás, hogy egymás melletti kijelölt sorok kártyáját ne fedje.
        for row in highlighted if self._glow else ():
            card = self._card_rect(row)
            alpha = GLOW_ALPHA if self._is_selected(row) else HOVER_GLOW_ALPHA
            paint_shadow(painter, card, palette, ROW_RADIUS)
            paint_glow(painter, card, highlight_color(palette), alpha, ROW_RADIUS)

        for row in highlighted:
            self._paint_card(painter, row, palette)

        painter.end()
        super().paintEvent(event)

    def _paint_card(self, painter: QPainter, row: int, palette: QPalette) -> None:
        border, width = card_outline(
            palette, self._is_selected(row), row == self._hovered_row, self._glow
        )
        inset = width / 2
        painter.setPen(QPen(border, width))
        painter.setBrush(card_background(palette, self._is_highlighted(row)))
        painter.drawRoundedRect(
            QRectF(self._card_rect(row)).adjusted(inset, inset, -inset, -inset),
            ROW_RADIUS - inset,
            ROW_RADIUS - inset,
        )
