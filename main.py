"""
Retro Game Launcher

Az alkalmazás belépési pontja.
Ez a fájl csak elindítja a PySide6 alkalmazást és megnyitja a főablakot.

Megjegyzés:
A Debian csomag verziója jelenleg még kézzel van kezelve a GitHub Actions
workflow fájlokban.

Frissítéskor ellenőrizendő:
- .github/workflows/build-deb.yml
- .github/workflows/publish-apt-repo.yml
- packaging/debian/control.template, ha később kézzel is módosítjuk

"""

import sys

from PySide6.QtWidgets import QApplication

from apps.core.app_settings import load_settings
from apps.core.game_store import migrate_from_installed_data
from apps.ui.main_window import MainWindow
from apps.ui.theme import apply_theme
from apps.core.logger import setup_logging, get_logger

def launch_by_name(name: str) -> int:
    """
    Parancssori indítás: `main.py --launch "Játék neve"`. A parancsikonok
    (menü, asztal) ezt hívják, így ugyanaz a logika fut, mint a programból:
    ISO felcsatolása, gamescope, Wine-környezet.
    """

    from apps.core.game_store import load_games
    from apps.ui.main_window_parts.game_actions import launch_game
    from PySide6.QtWidgets import QMessageBox

    app = QApplication(sys.argv)  # noqa: F841 - a figyelmeztető ablakokhoz kell

    for game in load_games():
        if str(game.get("name", "")).strip().casefold() == name.strip().casefold():
            launch_game(None, game, use_desktop_entry=False)
            return 0

    QMessageBox.warning(None, "Retro Game Launcher", f"Nem található ilyen játék: {name}")
    return 1


def main():
    """
    QApplication létrehozása és a főablak indítása.
    """

    # Naplózás:
    setup_logging()
    logger = get_logger(__name__)
    logger.info("Retro Game Launcher indítása")

    if len(sys.argv) >= 3 and sys.argv[1] == "--launch":
        return launch_by_name(" ".join(sys.argv[2:]))


    # Qt alkalmazáspéldány létrehozása.
    app = QApplication(sys.argv)

    # Fejlesztői példány első indításakor a telepített program listájának másolata.
    if migrate_from_installed_data():
        logger.info("A telepített program játéklistája átmásolva a fejlesztői adatmappába")

    # Téma (sötét / világos) a beállítások szerint.
    apply_theme(load_settings()["theme"])

    # Főablak létrehozása.
    window = MainWindow()

    # Főablak megjelenítése.
    window.show()

    # Qt eseményciklus indítása.
    # Ez addig fut, míg az app be nem záródik.
    exit_code = app.exec()

    logger.info("Retro Game Launcher bezárása")

    return exit_code



if __name__ == "__main__":
    raise SystemExit(main())
