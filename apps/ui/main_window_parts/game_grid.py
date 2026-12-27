"""
Miniatűr (rács) nézet csoportosítással

Egyetlen QListWidget (ikonmód): csoportosításkor a csoportok előtt teljes szélességű
fejlécsor áll (név, darabszám, ▸/▾), a fejlécre kattintva a csoport összecsukódik.
A fejléc a sor teljes szélességét kitölti, ezért a kártyák mindig új sorban kezdődnek.

A rács sorai így nem esnek egybe a window.games indexeivel: minden kártya a saját
játékindexét hordozza (GAME_INDEX_ROLE), a külső kód a game_index-es metódusokat használja.
"""

from __future__ import annotations

from functools import cmp_to_key

from PySide6.QtCore import QCollator, QLocale, QSize, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem

from apps.ui.main_window_parts.game_card_delegate import (
    CARD_HEIGHT,
    CARD_MARGIN,
    COLLAPSED_ROLE,
    GAME_ROLE,
    GROUP_COUNT_ROLE,
    GROUP_ROLE,
)
from apps.ui.main_window_parts.game_helpers import game_type_label


GROUP_NONE = "none"
GROUP_TYPE = "type"
GROUP_LETTER = "letter"

# (azonosító, felirat) a csoportosítás választójához
GROUP_MODES = (
    (GROUP_NONE, "Nincs"),
    (GROUP_TYPE, "Típus szerint"),
    (GROUP_LETTER, "Kezdőbetű szerint"),
)

GAME_INDEX_ROLE = Qt.ItemDataRole.UserRole + 10

HEADER_HEIGHT = 38

_OTHER_LETTER = "#"


def group_key(game: dict, mode: str) -> str:
    """A játék csoportjának neve a választott csoportosítás szerint."""

    if mode == GROUP_TYPE:
        return game_type_label(game.get("type", ""))

    if mode == GROUP_LETTER:
        name = str(game.get("name", "") or "").strip()
        first = name[:1].upper()
        return first if first.isalpha() else _OTHER_LETTER

    return ""


def _ordered_groups(keys: list[str]) -> list[str]:
    collator = QCollator(QLocale.system())
    collator.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    # A "#" (számmal / jellel kezdődők) csoport elöl.
    return sorted(set(keys), key=lambda key: (key != _OTHER_LETTER, cmp_to_key(collator.compare)(key)))


class GameGrid(QListWidget):
    """Kártyás rácsnézet, csoportfejlécekkel."""

    group_toggled = Signal(str, bool)  # a csoport neve, össze van-e csukva

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setMouseTracking(True)
        self.setFrameShape(QListWidget.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(CARD_HEIGHT + 2 * CARD_MARGIN + 8)

    # --- feltöltés -------------------------------------------------------

    def fill(self, games: list[dict], make_item, mode: str, collapsed: set[str]) -> None:
        """
        A játékok kártyái (make_item(game) -> QListWidgetItem) a window.games sorrendjében;
        csoportosításkor csoportonként, a csoporton belül ugyanebben a sorrendben.
        """

        self.clear()

        if mode not in (GROUP_TYPE, GROUP_LETTER):
            for index, game in enumerate(games):
                self._add_card(make_item(game), index)
            return

        keys = [group_key(game, mode) for game in games]

        for key in _ordered_groups(keys):
            members = [index for index, game_key in enumerate(keys) if game_key == key]
            is_collapsed = key in collapsed

            header = QListWidgetItem(key)
            header.setData(GROUP_ROLE, key)
            header.setData(GROUP_COUNT_ROLE, len(members))
            header.setData(COLLAPSED_ROLE, is_collapsed)
            header.setFlags(Qt.ItemFlag.ItemIsEnabled)
            header.setToolTip("Kattints a csoport összecsukásához / kinyitásához.")
            self.addItem(header)

            for index in members:
                self._add_card(make_item(games[index]), index)
                self.setRowHidden(self.count() - 1, is_collapsed)

    def _add_card(self, item: QListWidgetItem, game_index: int) -> None:
        item.setData(GAME_INDEX_ROLE, game_index)
        self.addItem(item)

    # --- csoportok -------------------------------------------------------

    def toggle_group(self, key: str) -> None:
        header_row = self._header_row(key)

        if header_row < 0:
            return

        header = self.item(header_row)
        collapsed = not bool(header.data(COLLAPSED_ROLE))
        header.setData(COLLAPSED_ROLE, collapsed)

        row = header_row + 1

        while row < self.count() and self.item(row).data(GROUP_ROLE) is None:
            self.setRowHidden(row, collapsed)

            # Az összecsukott csoport kártyája nem maradhat kijelölve.
            if collapsed and self.item(row).isSelected():
                self.setCurrentRow(-1)
                self.clearSelection()

            row += 1

        self.group_toggled.emit(key, collapsed)

    def _header_row(self, key: str) -> int:
        for row in range(self.count()):
            if self.item(row).data(GROUP_ROLE) == key:
                return row

        return -1

    def header_size(self) -> QSize:
        # A teljes sorszélesség: így a fejléc előtt és után is új sor kezdődik.
        return QSize(max(self.viewport().width() - 2 * self.spacing() - 2, 1), HEADER_HEIGHT)

    # --- játékindexek ----------------------------------------------------

    def game_index_for_row(self, row: int) -> int:
        item = self.item(row) if 0 <= row < self.count() else None

        if item is None or item.data(GAME_INDEX_ROLE) is None:
            return -1

        return int(item.data(GAME_INDEX_ROLE))

    def current_game_index(self) -> int:
        """A kijelölt kártya játékindexe (-1: nincs, vagy összecsukott csoportban van)."""

        row = self.currentRow()

        if row < 0 or self.isRowHidden(row) or not self.item(row).isSelected():
            return -1

        return self.game_index_for_row(row)

    def set_current_game_index(self, game_index: int) -> None:
        for row in range(self.count()):
            if self.game_index_for_row(row) == game_index:
                if not self.isRowHidden(row):
                    self.setCurrentRow(row)
                return

    def game_index_at(self, position) -> int:
        item = self.itemAt(position)
        return self.game_index_for_row(self.row(item)) if item is not None else -1

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)

        # A fejlécek szélessége a nézethez igazodik.
        if any(self.item(row).data(GROUP_ROLE) is not None for row in range(self.count())):
            self.scheduleDelayedItemsLayout()
