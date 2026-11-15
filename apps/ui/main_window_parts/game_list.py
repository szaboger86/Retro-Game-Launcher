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



from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QListWidgetItem, QMenu, QPushButton, QTableWidgetItem

from apps.core.app_settings import VIEW_LIST, load_settings
from apps.core.game_store import DEMO_LABEL, display_name, is_demo, load_games
from apps.ui.main_window_parts.game_helpers import game_type_label
from apps.ui.main_window_parts.game_card_delegate import GAME_ROLE


def reload_games(window):
    """
    Újratölti és megjeleníti a felvett játékokat.
    """

    window.games = sorted(
        load_games(),
        # Azonos névnél a teljes verzió kerül előre, utána a demó.
        key=lambda game: (str(game.get("name", "")).casefold(), is_demo(game)),
    )

    window.games_table.setRowCount(0)
    window.games_grid.clear()

    window.empty_label.setVisible(len(window.games) == 0)
    window.games_stack.setVisible(len(window.games) > 0)
    apply_view_mode(window)
    window.delete_button.setEnabled(len(window.games) > 0)

    for game in window.games:
        row = window.games_table.rowCount()
        window.games_table.insertRow(row)

        name = str(game.get("name", "") or "").strip() or "Névtelen játék"
        game_type = game.get("type", "")
        # A demó jelölése nem a névben van: a rácsnézetben vízjel a borítón,
        # a listanézetben (ahol nincs ikon) a típus oszlopban.
        type_text = game_type_label(game_type)

        if is_demo(game):
            type_text = f"{type_text} · {DEMO_LABEL}"

        name_item = QTableWidgetItem(name)
        type_item = QTableWidgetItem(type_text)

        launch_button = QPushButton("Indítás")
        launch_button.setFixedWidth(80)
        launch_button.clicked.connect(
            lambda checked=False, selected_game=game: window._launch_game(selected_game)
        )

        window.games_table.setItem(row, 0, name_item)
        window.games_table.setItem(row, 1, type_item)
        window.games_table.setCellWidget(row, 2, launch_button)

        grid_item = QListWidgetItem(name)
        grid_item.setData(GAME_ROLE, game)
        description = str(game.get("description", "") or "").strip()
        tooltip = f"{display_name(game)}\n{type_text}"
        grid_item.setToolTip(f"{tooltip}\n\n{description}" if description else tooltip)
        window.games_grid.addItem(grid_item)

    window._update_status_bar()





def apply_view_mode(window):
    """A beállított nézetet (rács / lista) jeleníti meg; a kijelölést átviszi."""

    row = current_row(window)
    list_mode = load_settings()["view_mode"] == VIEW_LIST
    window.games_stack.setCurrentIndex(0 if list_mode else 1)

    if hasattr(window, "view_list_button"):
        window.view_list_button.setChecked(list_mode)
        window.view_grid_button.setChecked(not list_mode)

    if row >= 0:
        window.games_table.selectRow(row)
        window.games_grid.setCurrentRow(row)


def current_row(window) -> int:
    """A kijelölt játék sora az aktív nézetben (-1, ha nincs kijelölés)."""

    if window.games_stack.currentWidget() is window.games_grid:
        return window.games_grid.currentRow()

    return window.games_table.currentRow()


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
        item = view.itemAt(position)
        row = view.row(item) if item is not None else -1
    else:
        view = window.games_table
        row = view.rowAt(position.y())

    if row < 0 or row >= len(window.games):
        return

    if view is window.games_grid:
        view.setCurrentRow(row)
    else:
        view.selectRow(row)

    menu = QMenu(window)

    properties_action = QAction("Tulajdonságok...", window)
    properties_action.triggered.connect(window._properties_selected_game)
    menu.addAction(properties_action)

    menu.exec(view.viewport().mapToGlobal(position))
