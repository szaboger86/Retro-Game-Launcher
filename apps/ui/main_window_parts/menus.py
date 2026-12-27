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


def setup_menus(window):
    """A főablak menüsorának felépítése."""

    menubar = window.menuBar()

    # ---- Fájl menü -------
    file_menu = menubar.addMenu("Fájl")

    dos_folder_action = file_menu.addAction("DOS-játékok felvétele mappából...")
    dos_folder_action.triggered.connect(lambda: import_dos_folder(window))

    file_menu.addSeparator()

    save_games_action = file_menu.addAction("Játéklista mentése...")
    save_games_action.triggered.connect(window._export_games)

    load_games_action = file_menu.addAction("Játéklista betöltése...")
    load_games_action.triggered.connect(window._import_games)

    file_menu.addSeparator()

    properties_action = QAction("Tulajdonságok...", window)
    properties_action.triggered.connect(window._properties_selected_game)
    file_menu.addAction(properties_action)

    file_menu.addSeparator()

    clear_games_action = file_menu.addAction("Játéklista törlése...")
    clear_games_action.triggered.connect(window._clear_games)

    file_menu.addSeparator()

    # Beállítások:
    settings_action = QAction("Beállítások...", window)
    settings_action.triggered.connect(window._open_settings)
    file_menu.addAction(settings_action)

    file_menu.addSeparator()

    # Kilépés:
    exit_action = QAction("Kilépés", window)
    exit_action.triggered.connect(window.close)
    file_menu.addAction(exit_action)


    # ----- Eszközök menü ------

    tools_menu = menubar.addMenu("Eszközök")

    audio_release_action = QAction("Hangkimenet felszabadítása...", window)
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
    help_topics_action.setShortcut("F1")
    help_topics_action.triggered.connect(window._show_help)
    help_menu.addAction(help_topics_action)

    supported_games_action = QAction("Támogatott játékok...", window)
    supported_games_action.triggered.connect(window._show_supported_games)
    help_menu.addAction(supported_games_action)

    first_run_action = QAction("Első lépések (varázsló)...", window)
    first_run_action.triggered.connect(window._show_first_run)
    help_menu.addAction(first_run_action)

    help_menu.addSeparator()

    log_action = QAction("Napló megnyitása", window)
    log_action.triggered.connect(window._show_log)
    help_menu.addAction(log_action)

    help_menu.addSeparator()

    about_action = QAction("Névjegy", window)
    about_action.triggered.connect(window._show_about)
    help_menu.addAction(about_action)
