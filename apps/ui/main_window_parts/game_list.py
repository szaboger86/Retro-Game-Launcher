# apps/ui/main_window_parts/game_list.py
# -------------------------------------

# lista feltöltése, kijelölés, lista UI

# Térkép a main_window -hoz:

# apps/
# └── ui/
#    ├── main_window.py              # marad a MainWindow osztály központja
#    └── main_window/
#        ├── __init__.py
#        ├── menus.py                # Fájl / Súgó menük
#        ├── toolbar.py              # eszköztár, Új játék gomb
#        ├── statusbar.py            # állapotsor frissítése
#   *    ├── game_list.py            # Játéklista betöltése és táblázat frissítése
#        └── game_actions.py         # hozzáadás, szerkesztés, törlés, indítás



from functools import cmp_to_key

from PySide6.QtCore import QCollator, QItemSelectionModel, QLocale, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QListWidgetItem, QMenu, QPushButton, QTableWidgetItem

from apps.core.app_settings import VIEW_LIST, load_settings, save_settings
from apps.core.game_store import DEMO_LABEL, display_name, is_demo, load_games
from apps.ui.main_window_parts.game_helpers import game_type_label
from apps.ui.main_window_parts.game_card_delegate import GAME_ROLE
from apps.ui.main_window_parts.game_thumbnail import game_thumbnail


SORT_NAME_COLUMN = 0
SORT_TYPE_COLUMN = 1
SORTABLE_COLUMNS = (SORT_NAME_COLUMN, SORT_TYPE_COLUMN)


def _game_name(game) -> str:
    return str(game.get("name", "") or "").strip() or "Névtelen játék"


def _game_type_text(game) -> str:
    # A demó jelölése nem a névben van: a rácsnézetben vízjel a borítón,
    # a listanézetben (ahol nincs ikon) a típus oszlopban.
    type_text = game_type_label(game.get("type", ""))

    if is_demo(game):
        type_text = f"{type_text} · {DEMO_LABEL}"

    return type_text


def _sort_games(games: list, column: int, descending: bool) -> list:
    """
    A játékok rendezése a listanézet oszlopa szerint.

    A rendszer nyelvi szabályai szerint (ékezetek, számok: „Doom 2” a „Doom 10” előtt).
    Azonos névnél mindig a teljes verzió áll elöl, utána a demó; típus szerinti
    rendezésnél a típuson belül név szerint ABC a sorrend.
    """

    collator = QCollator(QLocale.system())
    collator.setNumericMode(True)
    collator.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    text_key = cmp_to_key(collator.compare)

    # Stabil rendezések egymás után: előbb a másodlagos kulcs(ok), végül az elsődleges.
    games = sorted(games, key=is_demo)

    if column == SORT_TYPE_COLUMN:
        games = sorted(games, key=lambda game: text_key(_game_name(game)))
        primary = _game_type_text
    else:
        primary = _game_name

    return sorted(games, key=lambda game: text_key(primary(game)), reverse=descending)


def reload_games(window):
    """
    Újratölti és megjeleníti a felvett játékokat.
    """

    settings = load_settings()
    window.games = _sort_games(
        load_games(), settings["list_sort_column"], settings["list_sort_descending"]
    )
    _fill_views(window)


def sort_games_by(window, column: int, order: Qt.SortOrder) -> None:
    """
    Oszlopfejlécre kattintás: a lista újrarendezése; a kijelölt játék kijelölve marad.
    A választás a beállításokba kerül, így a következő indításkor is ez a sorrend.
    """

    settings = load_settings()

    if column not in SORTABLE_COLUMNS:
        # A Művelet oszlop nem rendezhető: a jelző marad a régi helyén.
        header = window.games_table.horizontalHeader()
        header.blockSignals(True)
        header.setSortIndicator(
            settings["list_sort_column"],
            Qt.SortOrder.DescendingOrder if settings["list_sort_descending"] else Qt.SortOrder.AscendingOrder,
        )
        header.blockSignals(False)
        return

    descending = order == Qt.SortOrder.DescendingOrder
    settings["list_sort_column"] = column
    settings["list_sort_descending"] = descending
    save_settings(settings)

    row = current_row(window)
    current_game = window.games[row] if 0 <= row < len(window.games) else None
    selected_games = [window.games[index] for index in selected_rows(window)]

    window.games = _sort_games(window.games, column, descending)
    _fill_views(window)

    if current_game is None:
        return

    def new_row(game) -> int:
        return next(index for index, other in enumerate(window.games) if other is game)

    window.games_grid.set_current_game_index(new_row(current_game))
    window.games_grid.select_game_indexes([new_row(game) for game in selected_games])
    window.games_table.setCurrentCell(new_row(current_game), 0)
    selection = window.games_table.selectionModel()

    for game in selected_games:
        selection.select(
            window.games_table.model().index(new_row(game), 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )


def _fill_views(window):
    """A táblázat és a rács feltöltése a window.games sorrendjében."""

    settings = load_settings()
    header = window.games_table.horizontalHeader()
    header.blockSignals(True)
    header.setSortIndicator(
        settings["list_sort_column"],
        Qt.SortOrder.DescendingOrder if settings["list_sort_descending"] else Qt.SortOrder.AscendingOrder,
    )
    header.blockSignals(False)

    window.games_table.setRowCount(0)

    window.empty_label.setVisible(len(window.games) == 0)
    window.games_stack.setVisible(len(window.games) > 0)
    apply_view_mode(window)
    window.delete_button.setEnabled(len(window.games) > 0)

    for game in window.games:
        row = window.games_table.rowCount()
        window.games_table.insertRow(row)

        name = _game_name(game)
        type_text = _game_type_text(game)

        name_item = QTableWidgetItem(name)
        # Ikon a név előtt: a saját kép / szállított borító, DOS-nál az általános DOS-ikon,
        # ennek hiányában színes monogram (mint a rácsnézetben).
        name_item.setIcon(game_thumbnail(game))
        type_item = QTableWidgetItem(type_text)

        launch_button = QPushButton("Indítás")
        launch_button.setFixedWidth(80)
        launch_button.clicked.connect(
            lambda checked=False, selected_game=game: window._launch_game(selected_game)
        )

        window.games_table.setItem(row, 0, name_item)
        window.games_table.setItem(row, 1, type_item)
        window.games_table.set_row_button(row, 2, launch_button)

    _fill_grid(window)
    window._update_status_bar()


def _grid_item(game) -> QListWidgetItem:
    grid_item = QListWidgetItem(_game_name(game))
    grid_item.setData(GAME_ROLE, game)
    description = str(game.get("description", "") or "").strip()
    tooltip = f"{display_name(game)}\n{_game_type_text(game)}"
    grid_item.setToolTip(f"{tooltip}\n\n{description}" if description else tooltip)
    return grid_item


def _fill_grid(window) -> None:
    """A rácsnézet feltöltése a beállított csoportosítással (összecsukott csoportokkal)."""

    settings = load_settings()
    mode = settings["grid_group_by"]
    collapsed = set(settings["grid_collapsed_groups"].get(mode) or [])
    window.games_grid.fill(window.games, _grid_item, mode, collapsed)


def refresh_grid(window) -> None:
    """
    A rácsnézet újraépítése a beállított csoportosítással (pl. a Beállítások ablak
    után); a kijelölés megmarad.
    """

    game_index = window.games_grid.current_game_index()
    selected = window.games_grid.selected_game_indexes()
    _fill_grid(window)

    if game_index >= 0:
        window.games_grid.set_current_game_index(game_index)
        window.games_grid.select_game_indexes(selected)

    window._update_status_bar()


def remember_group_state(window, key: str, collapsed: bool) -> None:
    """Egy csoport összecsukott / nyitott állapotának mentése (a következő indításra is)."""

    settings = load_settings()
    mode = settings["grid_group_by"]
    groups = set(settings["grid_collapsed_groups"].get(mode) or [])

    if collapsed:
        groups.add(key)
    else:
        groups.discard(key)

    # Új szótár: a beállítások alapértéke (DEFAULT_SETTINGS) ne módosuljon.
    settings["grid_collapsed_groups"] = {**settings["grid_collapsed_groups"], mode: sorted(groups)}
    save_settings(settings)
    window._update_status_bar()





def apply_view_mode(window):
    """A beállított nézetet (rács / lista) jeleníti meg; a kijelölést átviszi."""

    row = current_row(window)
    rows = selected_rows(window)
    settings = load_settings()
    list_mode = settings["view_mode"] == VIEW_LIST
    window.games_table.set_glow(settings["glow_selection"])
    window.games_grid.set_glow(settings["glow_selection"])
    window.games_stack.setCurrentIndex(0 if list_mode else 1)

    if hasattr(window, "view_list_button"):
        window.view_list_button.setChecked(list_mode)
        window.view_grid_button.setChecked(not list_mode)

    if row >= 0:
        window.games_table.selectRow(row)
        window.games_grid.set_current_game_index(row)

        if len(rows) > 1:
            selection = window.games_table.selectionModel()

            for other in rows:
                selection.select(
                    window.games_table.model().index(other, 0),
                    selection.SelectionFlag.Select | selection.SelectionFlag.Rows,
                )

            window.games_grid.select_game_indexes(rows)


def current_row(window) -> int:
    """A kijelölt játék sora az aktív nézetben (-1, ha nincs kijelölés)."""

    if window.games_stack.currentWidget() is window.games_grid:
        return window.games_grid.current_game_index()

    # Listanézetben több sor is kijelölhető: az aktuális sor, ha ki van jelölve,
    # különben az első kijelölt (Ctrl+kattintással az aktuálisat is ki lehet venni).
    rows = selected_rows(window)

    if not rows:
        return -1

    current = window.games_table.currentRow()
    return current if current in rows else rows[0]


def selected_rows(window) -> list[int]:
    """
    A kijelölt játékok sorai növekvő sorrendben (egérrel húzva, Ctrl/Shift+kattintással
    vagy Ctrl+A-val több is lehet, mindkét nézetben).
    """

    if window.games_stack.currentWidget() is window.games_grid:
        return [row for row in window.games_grid.selected_game_indexes() if row < len(window.games)]

    selection = window.games_table.selectionModel()

    if selection is None:
        return []

    return sorted(
        index.row() for index in selection.selectedRows() if 0 <= index.row() < len(window.games)
    )


def select_all_games(window) -> None:
    """Ctrl+A: az aktív nézetben az összes játék kijelölése (a rácson a látható kártyák)."""

    if window.games_stack.currentWidget() is window.games_grid:
        window.games_grid.setFocus()
        window.games_grid.select_all_games()
        return

    window.games_table.setFocus()
    window.games_table.selectAll()


def setup_game_list_context_menu(window):
    """
    Jobbklikkes menü beállítása a játéklistához.
    """

    window.games_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    window.games_table.customContextMenuRequested.connect(
        lambda position: show_game_list_context_menu(window, position)
    )

    window.games_grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    window.games_grid.customContextMenuRequested.connect(
        lambda position: show_game_list_context_menu(window, position)
    )





def show_game_list_context_menu(window, position):
    """
    Jobbklikkes menü megjelenítése a játéklista (aktív nézet) adott elemén.
    """

    if window.games_stack.currentWidget() is window.games_grid:
        view = window.games_grid
        row = view.game_index_at(position)
    else:
        view = window.games_table
        row = view.rowAt(position.y())

    if row < 0 or row >= len(window.games):
        return

    menu = QMenu(window)
    rows = selected_rows(window)

    # Több kijelölt sor egyikén: a kijelölés marad, és az összes kijelölt törölhető.
    if len(rows) > 1 and row in rows:
        delete_action = QAction(f"Minden törlése ({len(rows)} játék)...", window)
        delete_action.triggered.connect(window._delete_selected_game)
        menu.addAction(delete_action)
        menu.exec(view.viewport().mapToGlobal(position))
        return

    if view is window.games_grid:
        view.set_current_game_index(row)
    else:
        view.selectRow(row)

    properties_action = QAction("Tulajdonságok...", window)
    properties_action.triggered.connect(window._properties_selected_game)
    menu.addAction(properties_action)

    menu.exec(view.viewport().mapToGlobal(position))
