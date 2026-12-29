"""
Retro Game Launcher

Az alkalmazás belépési pontja.
Ez a fájl csak elindítja a PySide6 alkalmazást és megnyitja a főablakot.

Megjegyzés:
A Debian csomag verziója jelenleg még kézzel van kezelve.

Frissítéskor ellenőrizendő:
- packaging/deb/build_deb.sh
- packaging/debian/control.template, ha később kézzel is módosítjuk

"""

import os
import sys
from pathlib import Path


def _apply_data_option() -> None:
    """
    `--data installed|preview|dev|<mappa>`: melyik adatmappát használja a program.

    - installed: a telepített stabil program adatai (~/.local/share/retro-game-launcher)
    - preview: a telepített előzetes program adatai (~/.local/share/retro-game-launcher-preview)
    - dev: a forráskódos példány adatai (a projekt dev-data mappája; ez az alapértelmezés)
    - <mappa>: tetszőleges adatmappa

    Az `apps` modulok importálása előtt kell lefutnia, mert az adatmappa importáláskor
    dől el. A kapcsolót kiveszi az argumentumok közül.
    """

    value = None

    for index, argument in enumerate(sys.argv[1:], start=1):
        if argument == "--data" and index + 1 < len(sys.argv):
            value = sys.argv[index + 1]
            del sys.argv[index:index + 2]
            break

        if argument.startswith("--data="):
            value = argument.split("=", 1)[1]
            del sys.argv[index]
            break

    if value is None:
        return

    if value in ("installed", "preview"):
        folder = "retro-game-launcher" + ("-preview" if value == "preview" else "")
        os.environ["RETRO_GAME_LAUNCHER_DATA_DIR"] = str(Path.home() / ".local" / "share" / folder)
    elif value == "dev":
        os.environ.pop("RETRO_GAME_LAUNCHER_DATA_DIR", None)
    else:
        os.environ["RETRO_GAME_LAUNCHER_DATA_DIR"] = str(Path(value).expanduser().resolve())


def _leave_program_dir() -> None:
    """
    A munkakönyvtár a saját mappa legyen, ne a program mappája.

    A telepített indító a /usr/share/retro-game-launcher* mappába lép, és ezt minden
    elindított program örökli. A umu (pressure-vessel) a /usr alatti mappát nem tudja a
    konténerbe vinni, ezért a umu-run „bwrap: Can't chdir” hibával leáll. A program
    minden saját fájlját a __file__ alapján keresi, így a munkakönyvtárra nincs szüksége.
    """

    try:
        os.chdir(Path.home())
    except OSError:
        pass


_apply_data_option()
_leave_program_dir()

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from apps.core.app_settings import load_settings
from apps.ui.main_window import MainWindow
from apps.ui.theme import apply_theme
from apps.version_info import APP_ID
from apps.core.logger import setup_logging, get_logger

def launch_by_name(name: str) -> int:
    """
    Parancssori indítás: `main.py --launch "Játék neve"`. A parancsikonok
    (menü, asztal) ezt hívják, így ugyanaz a logika fut, mint a programból:
    ISO felcsatolása, gamescope, Wine-környezet.
    """

    from apps.core.game_store import display_name, is_demo, load_games
    from apps.ui.main_window_parts.game_actions import launch_game
    from PySide6.QtWidgets import QMessageBox

    app = QApplication(sys.argv)  # noqa: F841 - a figyelmeztető ablakokhoz kell

    wanted = name.strip().casefold()
    games = load_games()

    # Először a megjelenített névre ("Shadow Warrior (Demó)") keres, utána a puszta
    # névre; ez utóbbinál a teljes verzió élvez elsőbbséget.
    candidates = [game for game in games if display_name(game).casefold() == wanted]
    candidates += sorted(
        (game for game in games if str(game.get("name", "")).strip().casefold() == wanted),
        key=is_demo,
    )

    if candidates:
        launch_game(None, candidates[0], use_desktop_entry=False)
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

    # Egyszerre csak egy főablak (különben a két példány felülírná egymás játéklistáját).
    from apps.single_instance import InstanceServer, notify_running_instance

    if notify_running_instance():
        logger.info("A launcher már fut: a meglévő ablak kerül előtérbe.")
        return 0

    instance_server = InstanceServer(app)

    # A .desktop fájl nevével egyezik, így a (Wayland-es) ablakkeret és a tálca megtalálja az ikont.
    QGuiApplication.setDesktopFileName(APP_ID)

    # Téma (sötét / világos) a beállítások szerint.
    apply_theme(load_settings()["theme"])

    # Első indításkor a varázsló jön elsőként, a főablak csak a befejezése (vagy a
    # Mégse) után. Amíg nincs főablak, a varázsló bezárása nem léptetheti ki az alkalmazást.
    from apps.ui.first_run_wizard import maybe_show_first_run

    app.setQuitOnLastWindowClosed(False)
    maybe_show_first_run(None)
    app.setQuitOnLastWindowClosed(True)

    # A régi, közvetlenül wine-t / dosbox-ot hívó parancsikonok átírása a launcheren át
    # indulóra, hogy a menüből indított játék is naplózzon.
    from apps.core.desktop_writer import refresh_game_shortcuts
    from apps.core.game_store import load_games

    refreshed = refresh_game_shortcuts(load_games())

    if refreshed:
        logger.info("%d régi parancsikon frissítve (a launcheren át indulnak)", refreshed)

    # Főablak létrehozása.
    window = MainWindow()
    instance_server.set_window(window)

    # Főablak megjelenítése.
    window.show()

    # Qt eseményciklus indítása.
    # Ez addig fut, míg az app be nem záródik.
    exit_code = app.exec()

    logger.info("Retro Game Launcher bezárása")

    return exit_code



if __name__ == "__main__":
    raise SystemExit(main())
