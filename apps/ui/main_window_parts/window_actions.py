# apps/ui/main_window_parts/window_actions.py
# ------------------------------------------

# Térkép a main_window -hoz:

# apps/
# └── ui/
# *  ├── main_window.py                 # marad a MainWindow osztály központja
#    └── main_window_parts/
#           ├── __init__.py
#           ├── menus.py                # Fájl / Súgó menük
#           ├── toolbar.py              # eszköztár, Új játék gomb
#           ├── statusbar.py            # állapotsor frissítése
#           ├── game_list.py            # lista feltöltése, kijelölés, lista UI
#           └── game_actions.py         # hozzáadás, szerkesztés, törlés, indítás








from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from apps.core.game_store import APP_DATA_DIR
from apps.version_info import APP_DISPLAY_NAME, CHANNEL_LABEL, CURRENT_STATE
from apps.ui.log_dialog import LogDialog
from apps.ui.supported_games_dialog import SupportedGamesDialog

# Beállítások ablak:
def open_settings(window):
    """Beállítások ablak megnyitása; mentés után frissíti a játéklista nézetét."""

    from apps.ui.main_window_parts.game_list import apply_view_mode, refresh_grid
    from apps.ui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(window)
    accepted = dialog.exec()
    games_changed = dialog.wine_page.games_changed
    # Bezárás után ne maradjon a főablak gyerekeként (az időzítője tovább futna, és a
    # kilépéskori felszabadításnál szegmentálási hibát okozott, 2026-11-20).
    dialog.deleteLater()

    # A MIDI-gombok (indítás / leállítás) mentés nélkül is változtathattak az állapoton.
    from apps.ui.main_window_parts.statusbar import update_midi_status

    update_midi_status(window)

    if games_changed:
        # Wine-prefix átnevezése a games.json-t módosította; a régi lista ne írja felül.
        from apps.ui.main_window_parts.game_list import reload_games

        reload_games(window)

    if accepted:
        from apps.core.app_settings import load_settings
        from apps.ui.theme import apply_theme
        from apps.ui.ui_icons import refresh_action_icons

        apply_theme(load_settings()["theme"])
        refresh_action_icons(window)
        refresh_grid(window)
        apply_view_mode(window)


def show_about(window):
    """
    Névjegy ablak megjelenítése.
    Megjegyzés: új bekezdéshez használj dupla sortörést: \\n\\n
    """

    about_text = (
        f"{APP_DISPLAY_NAME}\n\n"
        f"Verzió: {CURRENT_STATE} ({CHANNEL_LABEL})\n"
        f"Adatmappa: {APP_DATA_DIR}\n\n"
        "Egyszerű indítófelület DOSBox, Wine és natív Linux játékokhoz.\n\n"
        "Fejlesztés kezdete: 2026.05.25\n\n"
    )

    QMessageBox.about(
        window,
        "Névjegy",
        about_text,
    )


# Első indítási varázsló:
def show_first_run(window):
    """Az első lépések varázsló megnyitása (a Súgó menüből bármikor)."""

    from apps.ui.first_run_wizard import run_first_run_wizard

    run_first_run_wizard(window)


# Súgó ablak (szerkeszthető játékinfók):
def show_help(window):
    """
    A szerkeszthető súgó megnyitása. Egyetlen példány él; ha már nyitva van,
    előtérbe hozzuk.
    """

    from apps.ui.help_window import HelpWindow

    help_window = getattr(window, "_help_window", None)

    if help_window is None:
        help_window = HelpWindow(window)
        help_window.setWindowFlag(Qt.WindowType.Window, True)
        window._help_window = help_window

    help_window.show()
    help_window.raise_()
    help_window.activateWindow()


# Napló ablak:
def show_log(window):
    """
    Napló ablak megjelenítése.
    """

    dialog = LogDialog(window)
    dialog.exec()


def show_supported_games(window):
    """
    Az eddig sikeresen kipróbált játékok (Súgó > Támogatott játékok).
    """

    dialog = SupportedGamesDialog(window)
    dialog.exec()
