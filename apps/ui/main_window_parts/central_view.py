# Central-view.py
# -----------------

# --- Térkép:

# apps/
# └── ui/
#    ├── main_window.py              # marad a MainWindow osztály központja
#    └── main_window/
#        ├── __init__.py
#        ├── menus.py                # Fájl / Súgó menük
#        ├── toolbar.py              # eszköztár, Új játék gomb
#        ├── statusbar.py            # állapotsor frissítése
#        ├── game_list.py            # lista feltöltése, kijelölés, lista UI
#        └── game_actions.py         # hozzáadás, szerkesztés, törlés, indítás

#     *  ├── central_view            # fő launcher nézet felépítése ( táblázat, gombok, layout)
#        ├──
#        ├──
#        └──




# --- Feladata:

# Retro Game Launcher cím
# Még nincs felvett játék. felirat
# Új játék hozzáadása gomb
# ALT+Enter / exit tipp
# Felvett játékok cím
# játéktáblázat
# Eltávolítás gomb




from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QStackedWidget,
    QComboBox,
)
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QButtonGroup

from apps.core.app_settings import VIEW_GRID, VIEW_LIST, load_settings, save_settings
from apps.ui.main_window_parts.game_card_delegate import GameCardDelegate

from apps.ui.main_window_parts.game_helpers import game_type_label
from apps.ui.main_window_parts.game_grid import GROUP_MODES, GameGrid
from apps.ui.main_window_parts.game_list import (
    remember_group_state,
    select_all_games,
    set_group_mode,
    sort_games_by,
)


def _set_view_mode(window, mode: str) -> None:
    from apps.ui.main_window_parts.game_list import apply_view_mode

    settings = load_settings()
    settings["view_mode"] = mode
    save_settings(settings)
    apply_view_mode(window)


def setup_central_view(window):
    """
    A fő launcher nézet létrehozása.
    """

    central_widget = QWidget()
    layout = QVBoxLayout(central_widget)
    layout.setContentsMargins(32, 32, 32, 32)
    layout.setSpacing(16)

    title_label = QLabel("Retro Game Launcher")
    title_label.setStyleSheet("font-size: 26px; font-weight: bold;")

    window.empty_label = QLabel("Még nincs felvett játék.")
    window.empty_label.setStyleSheet("font-size: 15px;")

    add_button = QPushButton("Új játék hozzáadása")
    add_button.setMinimumHeight(20)
    add_button.setFixedWidth(150)
    add_button.clicked.connect(window._open_add_game_dialog)

    games_title = QLabel("Felvett játékok")
    games_title.setStyleSheet("font-size: 18px; font-weight: bold;")

    fullscreen_hint = QLabel("Teljes képernyő: ALT+Enter")
    fullscreen_hint.setStyleSheet("font-size: 12px;")

    exit_hint = QLabel("Kilépéshez írd be: exit")
    exit_hint.setStyleSheet("font-size: 12px;")

    window.games_table = QTableWidget()
    window.games_table.setColumnCount(3)
    window.games_table.setHorizontalHeaderLabels(["Név", "Típus", "Művelet"])
    window.games_table.setMinimumHeight(220)

    window.games_table.verticalHeader().setVisible(False)
    # A név előtti ikon mérete; a sorok ehhez igazodnak.
    window.games_table.setIconSize(QSize(32, 32))
    window.games_table.verticalHeader().setDefaultSectionSize(40)
    window.games_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    window.games_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    # Több játék is kijelölhető (egérrel húzva, Ctrl/Shift+kattintással, Ctrl+A), így
    # egyszerre távolíthatók el. A rácsnézetben továbbra is egy a kijelölés.
    window.games_table.setSelectionMode(QAbstractItemView.ExtendedSelection)

    header = window.games_table.horizontalHeader()
    header.setSectionResizeMode(0, QHeaderView.Stretch)
    header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
    header.setSectionResizeMode(2, QHeaderView.ResizeToContents)

    # Rendezés az oszlopfejlécre kattintva (Név / Típus, újabb kattintásra fordított irány).
    # Nem a táblázat saját rendezése: a sorok a window.games indexeihez kötődnek, ezért
    # maga a lista rendeződik (a rácsnézet is ezt a sorrendet követi).
    for column in range(2):
        # Másik oszlopra váltáskor mindig növekvő sorrenddel kezd.
        window.games_table.horizontalHeaderItem(column).setData(
            Qt.ItemDataRole.InitialSortOrderRole, Qt.SortOrder.AscendingOrder
        )

    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    header.sortIndicatorChanged.connect(
        lambda column, order: sort_games_by(window, column, order)
    )

    window.games_table.cellDoubleClicked.connect(
        lambda row, _column: window._launch_game_from_row(row)
    )

    window.games_table.itemSelectionChanged.connect(window._update_status_bar)

    # Miniatúrás (rács) nézet: ugyanazokat a játékokat mutatja, ugyanabban a sorrendben,
    # csoportosítva is (összecsukható csoportfejlécekkel, game_grid.py).
    window.games_grid = GameGrid()

    card_delegate = GameCardDelegate(window.games_grid)
    card_delegate.info_clicked.connect(
        lambda row: (
            window.games_grid.set_current_game_index(window.games_grid.game_index_for_row(row)),
            window._properties_selected_game(),
        )
    )
    card_delegate.group_clicked.connect(window.games_grid.toggle_group)
    window.games_grid.group_toggled.connect(
        lambda key, collapsed: remember_group_state(window, key, collapsed)
    )
    window.games_grid.setItemDelegate(card_delegate)
    window.games_grid.itemDoubleClicked.connect(
        lambda item: (
            window._launch_game_from_row(window.games_grid.game_index_for_row(window.games_grid.row(item)))
            if window.games_grid.game_index_for_row(window.games_grid.row(item)) >= 0
            else None
        )
    )
    window.games_grid.itemSelectionChanged.connect(window._update_status_bar)

    window.games_stack = QStackedWidget()
    window.games_stack.addWidget(window.games_table)
    window.games_stack.addWidget(window.games_grid)

    window.delete_button = QPushButton("Eltávolítás")
    window.delete_button.setMinimumHeight(20)
    window.delete_button.setFixedWidth(180)
    window.delete_button.clicked.connect(window._delete_selected_game)

    select_all_shortcut = QShortcut(QKeySequence.StandardKey.SelectAll, window)
    select_all_shortcut.activated.connect(lambda: select_all_games(window))

    # Delete: a kijelölt játék(ok) eltávolítása (megerősítést kér), csak a játéklistán állva.
    delete_shortcut = QShortcut(QKeySequence.StandardKey.Delete, window.games_stack)
    delete_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    delete_shortcut.activated.connect(window._delete_selected_game)

    layout.addWidget(title_label)
    layout.addWidget(window.empty_label)

    hint_layout = QVBoxLayout()
    hint_layout.setContentsMargins(80, 0, 0, 0)
    hint_layout.setSpacing(1)
    hint_layout.addWidget(fullscreen_hint)
    hint_layout.addWidget(exit_hint)

    top_layout = QHBoxLayout()
    top_layout.setContentsMargins(0, 0, 0, 0)
    top_layout.setSpacing(12)
    top_layout.addWidget(add_button)
    top_layout.addLayout(hint_layout)
    top_layout.addStretch()

    layout.addLayout(top_layout)

    # Nézetváltó (Miniatűr / Lista): ugyanazt a beállítást váltja, mint a Beállítások ablak.
    window.view_grid_button = QPushButton("Miniatűr")
    window.view_list_button = QPushButton("Lista")

    view_group = QButtonGroup(window)
    view_group.setExclusive(True)

    # Csoportosítás (csak Miniatűr nézetben látszik, apply_view_mode).
    window.group_combo = QComboBox()

    for group_mode, label in GROUP_MODES:
        window.group_combo.addItem(label, group_mode)

    window.group_combo.setCurrentIndex(
        max(window.group_combo.findData(load_settings()["grid_group_by"]), 0)
    )
    window.group_combo.setToolTip(
        "A Miniatűr nézet csoportosítása. A csoport fejlécére kattintva összecsukható."
    )
    window.group_combo.currentIndexChanged.connect(
        lambda _index: set_group_mode(window, window.group_combo.currentData())
    )

    window.group_widget = QWidget()
    group_layout = QHBoxLayout(window.group_widget)
    group_layout.setContentsMargins(0, 0, 12, 0)
    group_layout.setSpacing(6)
    group_layout.addWidget(QLabel("Csoportosítás:"))
    group_layout.addWidget(window.group_combo)
    top_layout.addWidget(window.group_widget)

    for mode, button in ((VIEW_GRID, window.view_grid_button), (VIEW_LIST, window.view_list_button)):
        button.setCheckable(True)
        button.setStyleSheet(
            "QPushButton { padding: 4px 14px; border: 1px solid rgba(128, 128, 128, 110);"
            " border-radius: 4px; background: palette(button); }"
            "QPushButton:hover { border-color: #4fb3c8; }"
            "QPushButton:checked { border: 2px solid #4fb3c8; background: rgba(79, 179, 200, 55); }"
        )
        view_group.addButton(button)
        button.clicked.connect(lambda _checked=False, selected_mode=mode: _set_view_mode(window, selected_mode))
        top_layout.addWidget(button)

    layout.addWidget(games_title)
    layout.addWidget(window.games_stack, 1)
    layout.addWidget(window.delete_button)

    window.setCentralWidget(central_widget)

    window._reload_games()
