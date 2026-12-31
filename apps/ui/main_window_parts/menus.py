# Fájl / Súgó menük

# Térkép a main_window -hoz:

# apps/
# └── ui/
#    ├── main_window.py              # marad a MainWindow osztály központja
#    └── main_window/
#        ├── __init__.py
#     *  ├── menus.py                # Fájl / Súgó menük
#        ├── toolbar.py              # eszköztár, Új játék gomb
#        ├── statusbar.py            # állapotsor frissítése
#        ├── game_list.py            # lista feltöltése, kijelölés, lista UI
#        └── game_actions.py         # hozzáadás, szerkesztés, törlés, indítás





from PySide6.QtGui import QAction

from apps.ui.main_window_parts.game_actions import import_dos_folder
from apps.ui.trial_dialog import open_trial_dialog
from apps.ui.ui_icons import set_action_icon


def setup_menus(window):
    """A főablak menüsorának felépítése."""

    menubar = window.menuBar()

    # ---- Fájl menü -------
    file_menu = menubar.addMenu("Fájl")

    dos_folder_action = file_menu.addAction("DOS-játékok felvétele mappából...")
    set_action_icon(dos_folder_action, "folder-add")
    dos_folder_action.triggered.connect(lambda: import_dos_folder(window))

    file_menu.addSeparator()

    save_games_action = file_menu.addAction("Játéklista mentése...")
    set_action_icon(save_games_action, "save")
    save_games_action.triggered.connect(window._export_games)

    load_games_action = file_menu.addAction("Játéklista betöltése...")
    set_action_icon(load_games_action, "open")
    load_games_action.triggered.connect(window._import_games)

    file_menu.addSeparator()

    properties_action = QAction("Tulajdonságok...", window)
    set_action_icon(properties_action, "properties")
    properties_action.triggered.connect(window._properties_selected_game)
    file_menu.addAction(properties_action)

    file_menu.addSeparator()

    clear_games_action = file_menu.addAction("Játéklista törlése...")
    set_action_icon(clear_games_action, "trash")
    clear_games_action.triggered.connect(window._clear_games)

    file_menu.addSeparator()

    # Beállítások:
    settings_action = QAction("Beállítások...", window)
    set_action_icon(settings_action, "settings")
    settings_action.triggered.connect(window._open_settings)
    file_menu.addAction(settings_action)

    file_menu.addSeparator()

    # Kilépés:
    exit_action = QAction("Kilépés", window)
    set_action_icon(exit_action, "exit")
    exit_action.triggered.connect(window.close)
    file_menu.addAction(exit_action)


    # ----- Eszközök menü ------

    tools_menu = menubar.addMenu("Eszközök")

    trial_action = QAction("Játék kipróbálása...", window)
    set_action_icon(trial_action, "gamepad")
    trial_action.setToolTip(
        "Ismeretlen játék tesztelése külön Wine-prefixben; a gyűjteménybe csak akkor "
        "kerül, ha működik"
    )
    trial_action.triggered.connect(lambda: open_trial_dialog(window))
    tools_menu.addAction(trial_action)

    audio_release_action = QAction("Hangkimenet felszabadítása...", window)
    set_action_icon(audio_release_action, "sound")
    audio_release_action.setToolTip(
        "Kiírja és bezárja a hangkimenetet foglaló programokat (pl. a játék után futva "
        "maradt MIDI-szintetizátort, ami miatt az mpv néma marad)"
    )
    audio_release_action.triggered.connect(window._show_audio_release)
    tools_menu.addAction(audio_release_action)
    tools_menu.setToolTipsVisible(True)


    # ----- Súgó menü ------

    help_menu = menubar.addMenu("Súgó")

    help_topics_action = QAction("Játékinfók és tippek", window)
    set_action_icon(help_topics_action, "book")
    help_topics_action.setShortcut("F1")
    help_topics_action.triggered.connect(window._show_help)
    help_menu.addAction(help_topics_action)

    supported_games_action = QAction("Támogatott játékok...", window)
    set_action_icon(supported_games_action, "gamepad")
    supported_games_action.triggered.connect(window._show_supported_games)
    help_menu.addAction(supported_games_action)

    first_run_action = QAction("Első lépések (varázsló)...", window)
    set_action_icon(first_run_action, "wand")
    first_run_action.triggered.connect(window._show_first_run)
    help_menu.addAction(first_run_action)

    help_menu.addSeparator()

    log_action = QAction("Napló megnyitása", window)
    set_action_icon(log_action, "log")
    log_action.triggered.connect(window._show_log)
    help_menu.addAction(log_action)

    help_menu.addSeparator()

    about_action = QAction("Névjegy", window)
    set_action_icon(about_action, "info")
    about_action.triggered.connect(window._show_about)
    help_menu.addAction(about_action)
