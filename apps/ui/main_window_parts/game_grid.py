"""
Miniatűr (rács) nézet csoportosítással

Egyetlen QListWidget (ikonmód): csoportosításkor a csoportok előtt teljes szélességű
fejlécsor áll (név, darabszám, ▸/▾), a fejlécre kattintva a csoport összecsukódik;
a kártyái közben elhalványulnak, kinyitáskor fokozatosan jelennek meg.
A fejléc a sor teljes szélességét kitölti, ezért a kártyák mindig új sorban kezdődnek.

A rács sorai így nem esnek egybe a window.games indexeivel: minden kártya a saját
játékindexét hordozza (GAME_INDEX_ROLE), a külső kód a game_index-es metódusokat használja.
"""

from __future__ import annotations

from functools import cmp_to_key

from PySide6.QtCore import QCollator, QEasingCurve, QLocale, QSize, Qt, QVariantAnimation, Signal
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

# A kártya csoportjának neve (csoportosítás nélkül nincs).
CARD_GROUP_ROLE = Qt.ItemDataRole.UserRole + 11

HEADER_HEIGHT = 38
FADE_MS = 260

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

        self._fades: dict[str, QVariantAnimation] = {}  # a most nyíló / csukódó csoportok
        self.fade_cache: dict[int, object] = {}  # sor -> a kártya kész képe áttűnéskor

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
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

        self._stop_fades()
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
                self.item(self.count() - 1).setData(CARD_GROUP_ROLE, key)
                self.setRowHidden(self.count() - 1, is_collapsed)

    def _add_card(self, item: QListWidgetItem, game_index: int) -> None:
        item.setData(GAME_INDEX_ROLE, game_index)
        self.addItem(item)

    def set_glow(self, enabled: bool) -> None:
        """Ragyogó, kiemelkedő kijelölés; kikapcsolva egyszerű színes keret."""

        self.itemDelegate().glow = enabled
        self.viewport().update()

    # --- csoportok -------------------------------------------------------

    def toggle_group(self, key: str) -> None:
        header_row = self._header_row(key)

        if header_row < 0:
            return

        header = self.item(header_row)
        collapsed = not bool(header.data(COLLAPSED_ROLE))
        header.setData(COLLAPSED_ROLE, collapsed)

        if collapsed:
            self._deselect_group(key)
        else:
            self._set_group_hidden(key, False)

        self._start_fade(key, collapsed)
        self.group_toggled.emit(key, collapsed)

    def _group_rows(self, key: str) -> list[int]:
        return [
            row for row in range(self.count()) if self.item(row).data(CARD_GROUP_ROLE) == key
        ]

    def _deselect_group(self, key: str) -> None:
        # Az összecsukott csoport kártyája nem maradhat kijelölve (a többi csoporté igen).
        for row in self._group_rows(key):
            self.item(row).setSelected(False)

        if self.currentRow() in self._group_rows(key):
            selection = self.selectionModel()
            selection.setCurrentIndex(self.model().index(-1, 0), selection.SelectionFlag.NoUpdate)

    def _set_group_hidden(self, key: str, hidden: bool) -> None:
        for row in self._group_rows(key):
            self.setRowHidden(row, hidden)

    # --- áttűnés ---------------------------------------------------------

    def card_opacity(self, index) -> float:
        """A kártya átlátszósága; 1, ha a csoportja nem épp nyílik vagy csukódik."""

        fade = self._fades.get(index.data(CARD_GROUP_ROLE))
        return float(fade.currentValue()) if fade is not None else 1.0

    def _start_fade(self, key: str, collapsed: bool) -> None:
        # Gyors oda-vissza kattintáskor onnan folytatja, ahol az előző tartott.
        previous = self._fades.pop(key, None)
        start = float(previous.currentValue()) if previous is not None else float(collapsed)

        if previous is not None:
            previous.stop()
            previous.deleteLater()

        fade = QVariantAnimation(self)
        fade.setDuration(FADE_MS)
        fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        fade.setStartValue(start)
        fade.setEndValue(0.0 if collapsed else 1.0)
        fade.valueChanged.connect(lambda _value: self.viewport().update())
        fade.finished.connect(lambda: self._finish_fade(key, collapsed))
        self._fades[key] = fade
        self.fade_cache.clear()
        fade.start()

    def _finish_fade(self, key: str, collapsed: bool) -> None:
        self._fades.pop(key).deleteLater()
        self.fade_cache.clear()

        if collapsed:
            # Halványulás közben még rá lehetett kattintani egy kártyára.
            self._deselect_group(key)
            self._set_group_hidden(key, True)

        self.viewport().update()

    def _stop_fades(self) -> None:
        for fade in self._fades.values():
            fade.stop()
            fade.deleteLater()

        self._fades.clear()
        self.fade_cache.clear()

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

    def selected_game_indexes(self) -> list[int]:
        """A kijelölt (látható) kártyák játékindexei növekvő sorrendben."""

        indexes = []

        for row in range(self.count()):
            item = self.item(row)

            if item.isSelected() and not self.isRowHidden(row):
                index = self.game_index_for_row(row)

                if index >= 0:
                    indexes.append(index)

        return sorted(indexes)

    def current_game_index(self) -> int:
        """
        Az aktuális kijelölt kártya játékindexe; ha az aktuális nincs kijelölve, az első
        kijelölt (-1: nincs kijelölés, vagy összecsukott csoportban van).
        """

        selected = self.selected_game_indexes()

        if not selected:
            return -1

        row = self.currentRow()

        if 0 <= row < self.count() and not self.isRowHidden(row):
            current = self.game_index_for_row(row)

            if current in selected:
                return current

        return selected[0]

    def set_current_game_index(self, game_index: int) -> None:
        for row in range(self.count()):
            if self.game_index_for_row(row) == game_index:
                if not self.isRowHidden(row):
                    self.setCurrentRow(row)
                return

    def select_game_indexes(self, game_indexes: list[int]) -> None:
        """A megadott játékok kártyáinak kijelölése (a korábbi kijelölés helyett)."""

        wanted = set(game_indexes)
        self.clearSelection()

        for row in range(self.count()):
            if self.game_index_for_row(row) in wanted and not self.isRowHidden(row):
                self.item(row).setSelected(True)

    def select_all_games(self) -> None:
        """Az összes látható (nem összecsukott csoportban lévő) kártya kijelölése."""

        for row in range(self.count()):
            if self.game_index_for_row(row) >= 0 and not self.isRowHidden(row):
                self.item(row).setSelected(True)

    def game_index_at(self, position) -> int:
        item = self.itemAt(position)
        return self.game_index_for_row(self.row(item)) if item is not None else -1

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)

        # A fejlécek szélessége a nézethez igazodik.
        if any(self.item(row).data(GROUP_ROLE) is not None for row in range(self.count())):
            self.scheduleDelayedItemsLayout()
