# apps/ui/main_window_parts/game_actions.py
# -------------------------------------------


# hozzáadás, szerkesztés, törlés, indítás

# Térkép a main_window -hoz:

# apps/
# └── ui/
#    ├── main_window.py              # marad a MainWindow osztály központja
#    └── main_window/
#        ├── __init__.py
#        ├── menus.py                # Fájl / Súgó menük
#        ├── toolbar.py              # eszköztár, Új játék gomb
#        ├── statusbar.py            # állapotsor frissítése
#        ├── game_list.py            # lista feltöltése, kijelölés, lista UI
#     *  └── game_actions.py         # hozzáadás, szerkesztés, törlés, indítás




import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


from PySide6.QtCore import QProcess, QProcessEnvironment
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QMessageBox,
    QWizard
)

from apps.core.desktop_writer import (
    create_menu_desktop_launcher,
    create_desktop_icon_launcher,
)

from apps.core.game_store import (
    APP_DATA_DIR,
    export_games_to_file,
    display_name,
    import_games_from_file,
    is_demo,
    load_games,
    same_identity,
    save_games,
)

from apps.ui.add_game_wizard import DOS_FOLDER_RESULT, AddGameWizard
from apps.ui.dos_import_dialog import DosImportDialog
from apps.ui.game_properties_dialog import GamePropertiesDialog

from apps.core import cnc_ddraw, kwin_rules
from apps.core import log_filter as _log_filter_module
from apps.core import midi_reset as _midi_reset_module
from apps.core import midi_service
from apps.core.app_settings import load_settings
from apps.core.covers import effective_icon
from apps.core.game_config import apply_config_values
from apps.core.game_logs import KIND_LAUNCH, delete_game_logs, dxvk_log_level, move_game_logs, new_log_path
from apps.core.logger import get_logger
from apps.core.wine_game_finder import find_uninstaller


from apps.core.iso_mount import (
    all_disc_mount_points,
    disc_exists,
    game_discs,
    link_cdrom_drive,
    mount_iso,
    disc_changes_dir,
    mount_point_for,
    resolve_on_disc,
    writable_disc,
    unmount_iso,
)
from apps.core.wine_settings import (
    kill_orphaned_prefix_processes,
    prefix_has_wineserver,
    WINE_PREFIXES_DIR,
    WineSetupError,
    game_slug,
    keep_folder_on_rename,
    apply_wine_settings,
    build_wine_command,
    mark_drive_as_cdrom,
    uses_umu,
    wine_env_for_game,
    wine_launcher,
    wine_prefix_path,
)
from apps.core.wine_game_finder import find_game_candidates, snapshot_exe_files
from apps.ui.game_exe_picker import choose_game_exe
from apps.ui.main_window_parts.game_helpers import format_size
from apps.ui.main_window_parts.game_list import current_row, selected_rows
from apps.ui.runner_dialog import ensure_wine_runner_gui
from apps.ui.wine_install_dialog import WineInstallDialog

logger = get_logger(__name__)

LOG_FILTER_SCRIPT = Path(_log_filter_module.__file__).resolve()
MIDI_RESET_SCRIPT = Path(_midi_reset_module.__file__).resolve()

def _discard_cancelled_add(game_data, prefix_existed: bool) -> None:
    """
    A felvételkor megszakított Wine-előkészítés / telepítés után a játék nem kerül a
    listába, és minden maradványa törlődik: a most létrehozott prefix, a felcsatolt
    lemez, a lemezváltozások és a telepítési napló (a korábban is létező prefix marad).
    """

    name = display_name(game_data)
    logger.info("Megszakított felvétel, a maradványok törlése: %s", name)

    try:
        subprocess.run(["wineserver", "-k"], env=wine_env_for_game(game_data),
                       check=False, capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        pass

    kill_orphaned_prefix_processes(game_data)

    for mount_dir in all_disc_mount_points(game_slug(game_data), len(game_discs(game_data))):
        unmount_iso(mount_dir)

    leftovers = [disc_changes_dir(game_slug(game_data))]

    if not prefix_existed:
        leftovers.insert(0, wine_prefix_path(game_data))

    for folder in leftovers:
        try:
            if folder.is_dir() and not os.path.ismount(folder):
                shutil.rmtree(folder)
                logger.info("Törölve: %s", folder)
        except OSError as error:
            logger.warning("A maradvány törlése nem sikerült (%s): %s", folder, error)

    try:
        delete_game_logs(game_data)
    except OSError as error:
        logger.warning("A telepítési napló törlése nem sikerült: %s", error)


def run_wine_installer_and_find_game(window, game_data, installer_path):
    """
    A háttérszálas párbeszédablakban előkészíti a prefixet és lefuttatja a
    telepítőt, majd megkeresi a telepített játék .exe-jét. Ha sikerül, a
    game_data["executable_path"] a játék .exe-je lesz (a telepítő útvonala az
    "installer_path" mezőbe kerül).

    Ha nem sikerül játékot választani, a telepítő marad a listában, és a
    Tulajdonságok ablakban később újra lehet keresni.
    """

    if not ensure_wine_runner_gui(window, game_data):
        return

    prefix = wine_prefix_path(game_data)

    dialog = WineInstallDialog(game_data, installer_path, window)
    dialog.exec()

    if dialog.fatal:
        QMessageBox.critical(
            window,
            "Wine",
            f"A Wine-prefix nem jött létre, ezért a telepítő nem indult el:\n\n{dialog.error}",
        )
        return

    if dialog.error:
        QMessageBox.warning(
            window,
            "Wine",
            f"A telepítés közben hiba történt:\n\n{dialog.error}",
        )

    if dialog.was_cancelled:
        return "cancelled"

    candidates = find_game_candidates(
        prefix, dialog.files_before, installer_path, game_data.get("wine_settings")
    )
    chosen = choose_game_exe(window, prefix, candidates)

    if not chosen:
        QMessageBox.information(
            window,
            "Játék indítófájlja",
            "Nem választottál indítófájlt, ezért a telepítő került a listába.\n\n"
            "A Tulajdonságok ablakban a \"Játék .exe újrakeresése\" gombbal később "
            "megkereshető a játék.",
        )
        return

    game_data["installer_path"] = installer_path
    game_data["executable_path"] = chosen
    # A telepített játék a prefixből indul: a "lemezről futó" jelölés maradványa
    # (disc_executable) indításkor felülírná az új indítófájlt, és a telepítő indulna újra.
    game_data.pop("disc_executable", None)

    _offer_addons_after_install(window, game_data, installer_path)
    _offer_crack_after_install(window, game_data, installer_path)

    # A mentett, módosított fájlok (pl. a játék mappájában a .cfg) visszakerülnek.
    try:
        from apps.core.game_files import restore_game_folder_files

        restored = restore_game_folder_files(game_data)

        if restored:
            logger.info("%d mentett játékfájl visszamásolva a telepítés után.", restored)
    except OSError as error:
        logger.warning("A mentett játékfájlok visszamásolása nem sikerült: %s", error)


def _offer_addons_after_install(window, game_data, installer_path):
    """
    A profil "addons" kiegészítőit (pl. Worms 2 -> Worms2 Plus) az alapjáték után
    ugyanabba a prefixbe telepíti. A telepítőt a játék ISO-jának mappájában keresi;
    ha nincs ott, tallózni lehet. Mindig rákérdez, magától nem telepít.
    """

    from apps.core.game_addons import addons_for, find_addon_file, search_dirs

    dirs = search_dirs(game_data, installer_path)

    for addon in addons_for(game_data.get("wine_settings")):
        found = find_addon_file(addon, dirs)
        intro = f"A játék profilja szerint a(z) {addon.label} kiegészítőt is érdemes feltelepíteni."

        if addon.description:
            intro += f"\n\n{addon.description}"

        if found is not None:
            answer = QMessageBox.question(
                window,
                addon.label,
                f"{intro}\n\nMegtaláltam a telepítőjét:\n{found}\n\nTelepítsem most?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )

            if answer != QMessageBox.StandardButton.Yes:
                continue
        else:
            box = QMessageBox(window)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle(addon.label)
            box.setText(
                f"{intro}\n\nA telepítőjét ({addon.pattern}) nem találtam a játék "
                "lemezképe mellett. Megkeresed?"
            )
            browse = box.addButton("Tallózás...", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Kihagyás", QMessageBox.ButtonRole.RejectRole)
            box.exec()

            if box.clickedButton() is not browse:
                continue

            selected, _ = QFileDialog.getOpenFileName(
                window,
                f"{addon.label} telepítője",
                str(dirs[0]) if dirs else str(Path.home()),
                f"{addon.label} ({addon.pattern});;Windows-programok (*.exe);;Minden fájl (*)",
            )

            if not selected:
                continue

            found = Path(selected)

        dialog = WineInstallDialog(game_data, str(found), window)
        dialog.exec()

        if dialog.error:
            QMessageBox.warning(
                window,
                addon.label,
                f"A(z) {addon.label} telepítése közben hiba történt:\n\n{dialog.error}",
            )
        elif not dialog.was_cancelled:
            installed = game_data.setdefault("addons_installed", [])

            if addon.label not in installed:
                installed.append(addon.label)


def _offer_crack_after_install(window, game_data, installer_path):
    """
    Ha a telepítő ISO-ban van crack/javítás mappa (a játék fájljaival egyező szerkezetű),
    megkérdezi, hogy bemásolja-e a játékba. Csak kérdez, magától nem nyúl a játékhoz.
    """

    from apps.core import crack_installer

    if not str(installer_path).lower().endswith((".iso", ".img")):
        return

    drive = wine_prefix_path(game_data) / "drive_c"
    target = crack_installer.default_target(game_data, drive)

    if target is None:
        return

    slug = game_slug(game_data)

    try:
        with crack_installer.open_source(installer_path, "", slug) as base:
            found = crack_installer.detect_subfolder(base, target)

            if found is None:
                return

            items = crack_installer.plan_copy(base / found, target)
            changed = [item for item in items if not item.identical and item.exists]

            if not changed:
                return

            names = "\n".join(f"  {item.relative.as_posix()}" for item in changed[:8])
            answer = QMessageBox.question(
                window,
                "Crack / javítófájlok",
                f"A lemezképen találtam egy \"{found}\" mappát, amiben a játék fájljainak "
                f"módosított változatai vannak:\n\n{names}\n\n"
                "Bemásoljam őket a játékba? Az eredeti fájlok megmaradnak (.orig), "
                "és a Tulajdonságok ablakban visszaállíthatók.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            crack_installer.apply_copy(items, target)
            game_data["crack"] = {"source": str(installer_path), "subfolder": found, "target": ""}
    except (crack_installer.CrackError, OSError) as error:
        logger.warning("A crack bemásolása nem sikerült: %s", error)
        QMessageBox.warning(window, "Crack / javítófájlok", f"A másolás nem sikerült:\n\n{error}")


_FOLDER_TAKEN_MESSAGE = (
    "Ezt a nevet nem lehet használni, mert a hozzá tartozó Wine-prefixet egy másik "
    "(esetleg átnevezett) játék használja."
)


def _folder_taken(game: dict, others: list[dict]) -> bool:
    """Igaz, ha egy másik Wine-os játék ugyanazt a prefixet használná."""

    return game.get("type") == "wine" and any(
        other.get("type") == "wine" and wine_prefix_path(other) == wine_prefix_path(game)
        for other in others
    )


def _duplicate_name_message(game: dict) -> str:
    edition = "demó" if is_demo(game) else "teljes"
    other = "teljes verzióként" if is_demo(game) else "demóként"

    return (
        f"Ilyen nevű játék már szerepel a launcherben {edition} verzióként.\n\n"
        f"{display_name(game)}\n\n"
        f"Ugyanezzel a névvel {other} még felveheted (Demó verzió jelölőnégyzet)."
    )


def open_add_game_dialog(window):
    """
    Megnyitja az új játék hozzáadása ablakot.
    """

    wizard = AddGameWizard(window)
    result = wizard.exec()

    if result == DOS_FOLDER_RESULT:
        import_dos_folder(window)
        return

    if result != QWizard.Accepted:
        return

    game_data = wizard.get_game_data()

    games = load_games()

    new_path = str(game_data.get("executable_path", "")).strip()

    for existing_game in games:
        existing_path = str(existing_game.get("executable_path", "")).strip()

        if new_path and existing_path and new_path == existing_path:
            QMessageBox.warning(
                window,
                "Duplikált játék",
                "Ez az indítófájl már szerepel a launcherben.\n\n"
                f"{game_data.get('executable_path', '')}",
            )
            return

        # Azonos név csak eltérő kiadással (teljes / demó) engedett.
        if same_identity(game_data, existing_game):
            QMessageBox.warning(
                window,
                "Duplikált játék",
                _duplicate_name_message(game_data),
            )
            return


    # Egy átnevezett játék még a régi neve szerinti prefixet használhatja.
    if _folder_taken(game_data, games):
        QMessageBox.warning(window, "Foglalt név", _FOLDER_TAKEN_MESSAGE)
        return

    is_installer = bool(game_data.pop("is_installer", False))

    if game_data.get("type") == "wine":
        if not ensure_wine_runner_gui(window, game_data):
            return

        installer_path = game_data["executable_path"] if is_installer else None
        prefix_existed = (wine_prefix_path(game_data) / "system.reg").exists()

        # Mindkét esetben háttérszálon fut, hogy a felület ne fagyjon le.
        if installer_path:
            if run_wine_installer_and_find_game(window, game_data, installer_path) == "cancelled":
                _discard_cancelled_add(game_data, prefix_existed)
                return
        else:
            prepare_dialog = WineInstallDialog(game_data, None, window)
            prepare_dialog.exec()

            if prepare_dialog.was_cancelled:
                _discard_cancelled_add(game_data, prefix_existed)
                return

            if prepare_dialog.fatal:
                QMessageBox.critical(
                    window,
                    "Wine-beállítások",
                    "A játék bekerült a listába, de a Wine-prefix nem jött létre:\n\n"
                    f"{prepare_dialog.error}\n\n"
                    "A hiba javítása után az első indításkor a launcher újra megpróbálja.",
                )
            elif prepare_dialog.error:
                QMessageBox.warning(
                    window,
                    "Wine-beállítások",
                    "A játék felvétele sikerült, de a Wine automatikus beállítása "
                    "nem teljesen sikerült:\n\n"
                    f"{prepare_dialog.error}\n\n"
                    "A játékot ettől még el tudod indítani, de egyes beállítások "
                    "hiányozhatnak. A részletek a naplóban (Súgó > Napló megnyitása) vannak.",
                )

    create_menu_icon = wizard.should_create_menu_icon()
    create_desktop_icon = wizard.should_create_desktop_icon()

    # Telepítős játéknál csak akkor, ha a telepítés után megvan a játék indítófájlja
    # (különben még az ISO / a telepítő az, és a parancsikon azt indítaná).
    if is_installer:
        executable = str(game_data.get("executable_path", "") or "")

        if not executable or executable.lower().endswith(".iso") or not Path(executable).exists():
            if create_menu_icon or create_desktop_icon:
                logger.info("A parancsikonok kimaradtak: a telepített játék indítófájlja még nincs meg.")
                QMessageBox.information(
                    window,
                    "Parancsikonok",
                    "A parancsikonok most nem készültek el, mert a játék indítófájlja még "
                    "nincs kiválasztva. A Tulajdonságok ablakban később bekapcsolhatók.",
                )

            create_menu_icon = create_desktop_icon = False

    if create_menu_icon:
        desktop_path = _create_shortcut_safely(
            window, create_menu_desktop_launcher, game_data, "Menü parancsikon létrehozása sikertelen",
        )

        if desktop_path is not None:
            game_data["desktop_path"] = str(desktop_path)

    if create_desktop_icon:
        desktop_icon_path = _create_shortcut_safely(
            window, create_desktop_icon_launcher, game_data, "Asztali parancsikon létrehozása sikertelen",
        )

        if desktop_icon_path is not None:
            game_data["desktop_icon_path"] = str(desktop_icon_path)

    if create_menu_icon or create_desktop_icon:
        subprocess.run(
            ["update-desktop-database", str(Path.home() / ".local/share/applications")],
            check=False,
        )

    games.append(game_data)
    save_games(games)

    window._reload_games()


def import_dos_folder(window):
    """DOS-os játékok felvétele egy egész gyűjtőmappából (minden almappa egy játék)."""

    dialog = DosImportDialog(window)

    if dialog.exec() != QDialog.Accepted:
        return

    new_games = dialog.new_games()

    if not new_games:
        return

    games = load_games()
    games.extend(new_games)
    save_games(games)
    logger.info("DOS-játékok felvéve mappából: %s", ", ".join(game["name"] for game in new_games))

    window._reload_games()

    QMessageBox.information(
        window,
        "DOS-játékok felvéve",
        f"{len(new_games)} DOS-os játék bekerült a listába.",
    )


def selected_game(window):
    """
    Visszaadja a táblázatban kijelölt játék adatát.
    """

    row = current_row(window)

    if row < 0:
        return None

    if row >= len(window.games):
        return None

    return window.games[row]





def _remove_stale_shortcut(old_path, new_path) -> None:
    """
    Ha a parancsikon fájlneve megváltozott (átnevezés, demó jelölés), a régi
    fájlt törli, hogy ne maradjon két indító ugyanarra a játékra.
    """

    old_text = str(old_path or "").strip()

    if not old_text:
        return

    old = Path(old_text).expanduser()

    if old == Path(new_path) or not old.is_file():
        return

    try:
        old.unlink()
    except OSError as error:
        logger.warning("A régi parancsikon törlése nem sikerült (%s): %s", old, error)


def _create_shortcut_safely(window, creator, game, title):
    """
    Parancsikon-létrehozás hibatűrően: ISO-s játéknál, ha az indítófájl még nincs
    felcsatolva, felcsatolja és újra próbálja. Hiba esetén figyelmeztet, de nem
    szakítja meg a mentést. Visszaadja az útvonalat, vagy None-t.
    """

    arguments = dict(
        name=game["name"],
        executable_path=game["executable_path"],
        icon_path=effective_icon(game),
        launcher_type=game.get("type", "native"),
        wine_settings=game.get("wine_settings"),
        demo=is_demo(game),
    )

    try:
        try:
            return creator(**arguments)
        except FileNotFoundError:
            if not game.get("iso_path"):
                raise

            _mount_game_iso_if_needed(game)
            return creator(**arguments)
    except (OSError, ValueError) as error:
        logger.warning("%s: %s", title, error)
        QMessageBox.warning(
            window,
            title,
            f"A parancsikon most nem hozható létre:\n\n{error}\n\n"
            "A többi módosítás (pl. az ikon) elmentődik.",
        )
        return None


def properties_selected_game(window):
    """
    Megnyitja a kijelölt játék Tulajdonságok ablakát.

    Módosítható:
    - név
    - elérési út
    - ikon

    Nem módosítható:
    - indítás típusa

    Opcionálisan létrehozható:
    - asztali parancsikon
    - alkalmazásmenü parancsikon
    """

    game = window._selected_game()

    if game is None:
        QMessageBox.information(
            window,
            "Nincs kijelölés",
            "Nincs kijelölt játék.",
        )
        return

    if not game:
        QMessageBox.information(
            window,
            "Nincs szerkeszthető játék",
            "Ez nem valódi játékbejegyzés.",
        )
        return

    row = current_row(window)

    if row < 0 or row >= len(window.games):
        QMessageBox.information(
            window,
            "Nincs kijelölés",
            "Nincs kijelölt játék.",
        )
        return

    dialog = GamePropertiesDialog(game, parent=window)

    if dialog.exec() != QDialog.Accepted:
        return

    updated_game = dialog.data()

    for index, other_game in enumerate(window.games):
        if index != row and same_identity(updated_game, other_game):
            QMessageBox.warning(window, "Duplikált játék", _duplicate_name_message(updated_game))
            return

    keep_folder_on_rename(game, updated_game)

    others = [other for index, other in enumerate(window.games) if index != row]

    if _folder_taken(updated_game, others):
        QMessageBox.warning(window, "Foglalt név", _FOLDER_TAKEN_MESSAGE)
        return

    # Csak az elfogadott (nem ütköző) átnevezésnél követi a naplómappa az új nevet.
    move_game_logs(game, updated_game)

    if dialog.should_create_menu_shortcut():
        desktop_path = _create_shortcut_safely(
            window, create_menu_desktop_launcher, updated_game,
            "Menü parancsikon létrehozása sikertelen",
        )

        if desktop_path is not None:
            _remove_stale_shortcut(game.get("desktop_path"), desktop_path)
            updated_game["desktop_path"] = str(desktop_path)
    else:
        menu_shortcut_path = str(game.get("desktop_path", "") or "").strip()

        if menu_shortcut_path:
            try:
                menu_shortcut = Path(menu_shortcut_path).expanduser()

                if menu_shortcut.exists():
                    menu_shortcut.unlink()

                updated_game["desktop_path"] = ""
            except OSError as error:
                QMessageBox.warning(
                    window,
                    "Menü parancsikon törlése sikertelen",
                    f"Nem sikerült törölni az alkalmazásmenü parancsikont:\n\n{error}",
                )
                return




    if dialog.should_create_desktop_shortcut():
        desktop_icon_path = _create_shortcut_safely(
            window, create_desktop_icon_launcher, updated_game,
            "Asztali parancsikon létrehozása sikertelen",
        )

        if desktop_icon_path is not None:
            _remove_stale_shortcut(game.get("desktop_icon_path"), desktop_icon_path)
            updated_game["desktop_icon_path"] = str(desktop_icon_path)

    window.games[row] = updated_game
    save_games(window.games)

    subprocess.run(
        ["update-desktop-database", str(Path.home() / ".local/share/applications")],
        check=False,
    )

    window._reload_games()

    window.statusBar().showMessage(
        f"Tulajdonságok mentve: {display_name(updated_game)}",
        5000,
    )











def delete_desktop_file(window, file_path, error_title):
    """
    Töröl egy .desktop fájlt, ha létezik.
    """

    if not file_path:
        return True

    desktop_file = Path(file_path)

    if not desktop_file.exists():
        return True

    try:
        desktop_file.unlink()
        return True

    except OSError as error:
        QMessageBox.warning(
            window,
            error_title,
            f"A .desktop fájlt nem sikerült törölni:\n\n{error}",
        )

    return False


def _wine_data_size_text(prefix: Path) -> str:
    total = 0

    for current, _dirs, files in os.walk(prefix, followlinks=False):
        for filename in files:
            try:
                total += (Path(current) / filename).lstat().st_size
            except OSError:
                pass

    return format_size(total)


def remove_wine_data(window, game):
    """
    Megkérdezi, hogy a játék Wine-prefixét (telepített játék, mentések, beállítások)
    is törölje-e, és ha igen, leállítja a prefix folyamatait, leválasztja az ISO-t,
    majd törli a mappákat. Alapból Nem, mert ez végleges.
    """

    prefix = _deletable_prefix(game)

    if prefix is None:
        return

    answer = QMessageBox.question(
        window,
        "Wine-prefix törlése",
        f"A játék Wine-prefixe ({_wine_data_size_text(prefix)}) a telepített játékot, "
        "a mentéseket és a Wine-beállításokat tartalmazza.\n\n"
        "Törölhető is, ekkor újrafelvételkor tiszta lappal indul a játék. "
        "Ez végleges, nem visszavonható.\n\nTörlöd a prefixet is?",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )

    if answer != QMessageBox.Yes:
        return

    _delete_wine_data(window, game, prefix)


def _deletable_prefix(game) -> Path | None:
    """A Wine-os játék törölhető prefixe (csak a launcher saját prefix-mappájában), vagy None."""

    if str(game.get("type", "")).lower() != "wine":
        return None

    prefix = wine_prefix_path(game)

    if not prefix.is_dir() or prefix.resolve().parent != WINE_PREFIXES_DIR.resolve():
        return None

    return prefix


def release_game_discs(games) -> None:
    """
    Kilépéskor leválasztja a játékokhoz felcsatolt ISO-kat (hogy ne maradjanak a
    Dolphinban). Ahol a játék prefixében még fut a wineserver, ott a lemezt nem bántja.
    """

    for game in games:
        discs = game_discs(game)

        if not discs:
            continue

        mount_points = all_disc_mount_points(game_slug(game), len(discs))

        if not any(
            point.with_name(point.name + ".loop").exists() or os.path.ismount(point)
            for point in mount_points
        ):
            continue

        if game.get("type") == "wine" and prefix_has_wineserver(game):
            logger.info("A játék még fut, a lemeze felcsatolva marad: %s", display_name(game))
            continue

        for mount_point in mount_points:
            try:
                unmount_iso(mount_point)
            except (OSError, subprocess.SubprocessError) as error:
                logger.warning("A lemez leválasztása nem sikerült (%s): %s", mount_point, error)


def _delete_wine_data(window, game, prefix: Path) -> None:
    """Leállítja a prefix folyamatait, leválasztja az ISO-kat, és törli a játék Wine-mappáit."""

    try:
        subprocess.run(
            ["wineserver", "-k"],
            env=wine_env_for_game(game),
            check=False,
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass

    # A wineserver nélkül maradt árva folyamatokat a "wineserver -k" nem éri el,
    # pedig foglalják a lemezt.
    kill_orphaned_prefix_processes(game)

    mount_dirs = all_disc_mount_points(game_slug(game), len(game_discs(game)))

    for mount_dir in mount_dirs:
        unmount_iso(mount_dir)

    for target in (prefix, *mount_dirs, disc_changes_dir(game_slug(game))):
        try:
            if target.is_dir() and not os.path.ismount(target):
                shutil.rmtree(target)
        except OSError as error:
            logger.warning("A mappa törlése nem sikerült (%s): %s", target, error)
            QMessageBox.warning(
                window, "Törlési hiba", f"Nem sikerült törölni:\n\n{target}\n\n{error}"
            )


_DETACHED_PROCESSES: list = []


def _own_uninstaller(game) -> Path | None:
    """A Wine-os játék saját eltávolítója a prefixben (nincs: None; más típusnál sincs)."""

    if str(game.get("type", "")).lower() != "wine":
        return None

    prefix = wine_prefix_path(game)

    if not prefix.is_dir():
        return None

    return find_uninstaller(prefix, game.get("executable_path") or None)


def _ask_uninstall_mode(window, name, uninstaller) -> str | None:
    """"uninstaller", "list" vagy None (mégse)."""

    box = QMessageBox(window)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle("Játék eltávolítása")
    box.setText(f"Eltávolítod ezt a játékot?\n\n{name}")
    box.setInformativeText(
        f"A játéknak van saját eltávolító programja ({uninstaller.name}). "
        "Elindítsam? Ha lefutott, a launcher listájából is törlöm.\n\n"
        "A \"Csak a listából\" a játék fájljait nem törli."
    )
    run_button = box.addButton("Eredeti eltávolító indítása", QMessageBox.AcceptRole)
    list_button = box.addButton("Csak a listából", QMessageBox.DestructiveRole)
    box.addButton("Mégse", QMessageBox.RejectRole)
    box.setDefaultButton(run_button)
    box.exec()

    if box.clickedButton() is run_button:
        return "uninstaller"

    if box.clickedButton() is list_button:
        return "list"

    return None


def _run_own_uninstaller(window, game, uninstaller) -> bool:
    """
    Lefuttatja a játék eredeti eltávolítóját a játék prefixében és megvárja
    (az Inno Setup eltávolító egy ideiglenes másolattal fut tovább, ezért a
    prefix összes Wine-folyamatát megvárjuk). Igaz, ha mehet tovább a listából
    való törlés.
    """

    from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

    dialog = QDialog(window)
    dialog.setWindowTitle("Eredeti eltávolító fut")
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(
        "Az eredeti eltávolító program fut a Wine-ablakban.\n"
        "Fejezd be ott az eltávolítást, ez az ablak utána magától bezárul."
    ))
    skip_button = QPushButton("Nem várom meg")
    layout.addWidget(skip_button)
    skip_button.clicked.connect(dialog.reject)

    environment = QProcessEnvironment()

    for key, value in wine_env_for_game(game).items():
        environment.insert(key, value)

    process = QProcess(dialog)
    process.setProcessEnvironment(environment)
    process.setWorkingDirectory(str(uninstaller.parent))
    process.finished.connect(lambda *_: dialog.accept())
    process.errorOccurred.connect(lambda *_: dialog.accept())
    launcher = shlex.join(wine_launcher(game))
    process.start("sh", ["-c", f'{launcher} "$1"; wineserver -w', "sh", str(uninstaller)])
    logger.info("Az eredeti eltávolító indul: %s", uninstaller)

    result = dialog.exec()

    if process.state() != QProcess.NotRunning:
        # A Wine-folyamat tovább fut; a QProcess nem semmisülhet meg (leállítaná).
        process.setParent(None)
        _DETACHED_PROCESSES.append(process)
        process.finished.connect(lambda *_: _DETACHED_PROCESSES.remove(process))

    executable = game.get("executable_path")

    if result == QDialog.Accepted and executable and Path(executable).exists():
        answer = QMessageBox.question(
            window,
            "Az eltávolítás nem fejeződött be",
            "A játék fájljai még megvannak (az eltávolítást megszakítottad?).\n\n"
            "Mégis törlöd a játékot a launcher listájából?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        return answer == QMessageBox.Yes

    return True


def delete_selected_game(window):
    """
    Eltávolítja a kijelölt játékot a launcher listából,
    és törli a hozzá tartozó .desktop fájlokat is.
    Mindkét nézetben több kijelölt játéknál egyszerre távolítja el őket.
    """

    rows = selected_rows(window)

    if len(rows) > 1:
        delete_selected_games(window, rows)
        return

    game = window._selected_game()

    if game is None:
        QMessageBox.information(
            window,
            "Nincs kijelölés",
            "Nincs kijelölt játék.",
        )
        return

    if not game:
        QMessageBox.information(
            window,
            "Nincs törölhető játék",
            "Ez nem valódi játékbejegyzés.",
        )
        return

    name = display_name(game)
    desktop_path = game.get("desktop_path", "")
    desktop_icon_path = game.get("desktop_icon_path", "")

    uninstaller = _own_uninstaller(game)
    logger.info("Játék eltávolítása: %s (saját eltávolító: %s)", name, uninstaller or "nincs")

    if uninstaller is not None:
        choice = _ask_uninstall_mode(window, name, uninstaller)
        logger.info("Eltávolítási mód: %s", choice or "mégse")

        if choice is None:
            return

        if choice == "uninstaller":
            if not _run_own_uninstaller(window, game, uninstaller):
                return
    else:
        answer = QMessageBox.question(
            window,
            "Játék eltávolítása",
            f"Biztosan eltávolítod ezt a játékot?\n\n{name}\n\n"
            "Nem találtam a játéknak saját Uninstall programját, így csak a "
            "Retro-Game-Launcher-ből fogom eltávolítani.\n"
            "A launcher listából és a menübejegyzések közül is törlődni fog.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if answer != QMessageBox.Yes:
            return

    row = current_row(window)

    if row < 0 or row >= len(window.games):
        QMessageBox.information(
            window,
            "Nincs kijelölés",
            "Nincs kijelölt játék.",
        )
        return

    if not window._delete_desktop_file(
        desktop_path,
        "Menübejegyzés törlési hiba",
    ):
        return

    if not window._delete_desktop_file(
        desktop_icon_path,
        "Asztali ikon törlési hiba",
    ):
        return

    window.games.pop(row)
    save_games(window.games)

    remove_wine_data(window, game)

    # A játék naplói a játékkal együtt mennek.
    delete_game_logs(game)

    subprocess.run(
        ["update-desktop-database", str(Path.home() / ".local/share/applications")],
        check=False,
    )

    window._reload_games()
    logger.info("Játék eltávolítva: %s", name)

    QMessageBox.information(
        window,
        "Játék eltávolítva",
        f"A játék eltávolítva:\n\n{name}",
    )



def delete_selected_games(window, rows: list[int]) -> None:
    """
    Több játék egyszerre: egy megerősítés, a Wine-prefixekről is egy kérdés. A játékok
    saját eltávolítója (Uninstall) itt nem fut, csak a launcherből és a menüből törlődnek.
    """

    games = [window.games[row] for row in rows]
    names = [display_name(game) for game in games]
    shown = "\n".join(f"• {name}" for name in names[:15])

    if len(names) > 15:
        shown += f"\n… és még {len(names) - 15} játék"

    has_uninstaller = any(_own_uninstaller(game) is not None for game in games)
    uninstaller_note = (
        "\n\nA játékok saját eltávolítója (Uninstall) ilyenkor nem fut; ha arra is szükség "
        "van, azokat a játékokat egyenként távolítsd el."
        if has_uninstaller
        else ""
    )

    answer = QMessageBox.question(
        window,
        "Játékok eltávolítása",
        f"Biztosan eltávolítod ezt a(z) {len(games)} játékot?\n\n{shown}\n\n"
        "A launcher listájából és a menübejegyzések, asztali ikonok közül törlődnek; "
        f"a játékfájlok megmaradnak.{uninstaller_note}",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )

    if answer != QMessageBox.Yes:
        return

    prefixes = [(game, prefix) for game in games if (prefix := _deletable_prefix(game)) is not None]
    delete_prefixes = False

    if prefixes:
        total = 0

        for _game, prefix in prefixes:
            for current, _dirs, files in os.walk(prefix, followlinks=False):
                for filename in files:
                    try:
                        total += (Path(current) / filename).lstat().st_size
                    except OSError:
                        pass

        delete_prefixes = QMessageBox.question(
            window,
            "Wine-prefixek törlése",
            f"A kijelöltek közül {len(prefixes)} Wine-os játéknak van saját prefixe "
            f"(összesen {format_size(total)}): a telepített játék, a mentések és a "
            "Wine-beállítások.\n\nEz végleges, nem visszavonható.\n\nTörlöd a prefixeket is?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) == QMessageBox.Yes

    removed = []

    for game in games:
        # Ha a menübejegyzés nem törölhető, a játék a listában marad (a hibát a függvény jelzi).
        if not window._delete_desktop_file(game.get("desktop_path", ""), "Menübejegyzés törlési hiba"):
            continue

        if not window._delete_desktop_file(game.get("desktop_icon_path", ""), "Asztali ikon törlési hiba"):
            continue

        removed.append(game)

    if not removed:
        return

    window.games = [game for game in window.games if not any(game is gone for gone in removed)]
    save_games(window.games)

    for game in removed:
        prefix = _deletable_prefix(game)

        if delete_prefixes and prefix is not None:
            _delete_wine_data(window, game, prefix)

        delete_game_logs(game)
        logger.info("Játék eltávolítva (többes eltávolítás): %s", display_name(game))

    subprocess.run(
        ["update-desktop-database", str(Path.home() / ".local/share/applications")],
        check=False,
    )

    window._reload_games()

    QMessageBox.information(
        window,
        "Játékok eltávolítva",
        f"{len(removed)} játék eltávolítva a launcherből."
        + (f"\n\n{len(games) - len(removed)} játékot nem sikerült eltávolítani." if len(removed) < len(games) else ""),
    )


def clear_games(window):
    """
    Törli a teljes játéklistát.

    A játékfájlokat nem törli, csak a launcher saját listáját üríti.
    """

    if not window.games:
        QMessageBox.information(
            window,
            "Üres játéklista",
            "A játéklista már üres.",
        )
        return

    answer = QMessageBox.question(
        window,
        "Játéklista törlése",
        "Biztosan törlöd a teljes játéklistát?\n\n"
        "Ez csak a launcher listáját üríti ki, a játékfájlokat nem törli.",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )

    if answer != QMessageBox.Yes:
        return

    save_games([])
    window._reload_games()

    QMessageBox.information(
        window,
        "Játéklista törölve",
        "A játéklista törlése sikerült.",
    )

















def launch_game_from_row(window, row):
    """
    Elindítja a táblázat adott sorában lévő játékot.
    """

    if row < 0 or row >= len(window.games):
        return

    window._launch_game(window.games[row])


def _mount_game_iso_if_needed(game) -> Path | None:
    """
    Ha a játékhoz ISO tartozik, felcsatolja és R: meghajtóként a prefixbe köti
    (lemezellenőrzés). Visszaadja a mappát, ahol a lemez tartalma látszik (udisks-nál
    /media/<felhasználó>/<címke>, nem a launcher mounts/ mappája), vagy None-t.
    """

    iso_path = game.get("iso_path")

    if not iso_path or not disc_exists(iso_path):
        return None

    mount_dir = None

    try:
        mount_point = mount_point_for(game_slug(game))
        disc_dir = mount_iso(iso_path, mount_point)
        mount_dir = disc_dir

        # Lemezről futó játéknál írható réteg a lemez fölé (lásd iso_mount.writable_disc):
        # a régi játékok gyakran írásra nyitják meg a saját fájljaikat a CD-n.
        if game.get("disc_executable"):
            mount_dir = writable_disc(disc_dir, mount_point, game_slug(game))

        # A meghajtó beállítása a prefixbe ír: nem létező prefixnél kihagyjuk, hogy ne
        # jöjjön létre egy alapértelmezett, profil nélküli prefix.
        if (wine_prefix_path(game) / "system.reg").exists():
            link_cdrom_drive(wine_prefix_path(game), mount_dir, device_source=disc_dir)
            mark_drive_as_cdrom(game)
    except Exception as error:
        logger.warning("Az ISO felcsatolása indításkor nem sikerült: %s", error)

    return mount_dir


def _ensure_wine_prefix(window, game) -> bool:
    """
    Ha a Wine-prefix még nem létezik (pl. a játéklista betöltése után, mert a
    prefixek nem részei a listának), indítás előtt a profil szerint létrehozza.
    Nélküle a Wine egy alapértelmezett, 64 bites prefixet hozna létre a profil
    (architektúra, winetricks, Windows-verzió) nélkül. Hamis, ha megszakították,
    vagy ha a prefix nem jött létre (pl. nincs Wine vagy hiányzik a 32 bites része).
    """

    if (wine_prefix_path(game) / "system.reg").exists():
        return True

    if window is not None:
        dialog = WineInstallDialog(game, None, window)
        dialog.exec()

        if dialog.was_cancelled:
            return False

        if dialog.fatal:
            QMessageBox.critical(
                window,
                "Wine-prefix",
                f"A játék nem indítható, mert a Wine-prefix nem jött létre:\n\n{dialog.error}",
            )
            return False

        if dialog.error:
            QMessageBox.warning(
                window,
                "Wine-prefix",
                f"A prefix előkészítése nem sikerült teljesen:\n\n{dialog.error}\n\n"
                "A játék ettől még megpróbál elindulni.",
            )

        return True

    try:
        apply_wine_settings(game)
    except WineSetupError as error:
        logger.warning("A Wine-prefix nem jött létre, a játék nem indul: %s", error)
        return False
    except Exception as error:
        logger.warning("A prefix előkészítése nem sikerült: %s", error)

    return True


def _offer_reinstall(window, game) -> bool:
    """
    Wine-os játék, aminek az indítófájlja hiányzik (pl. rendszer-újratelepítés és a
    játéklista betöltése után, a prefix nélkül): megkérdezi, hogy telepítse-e. Ismert
    telepítőnél (installer_path) azt használja, különben a felhasználó tallózza be
    (ISO vagy .exe), ahogy a játék felvételekor. A prefixet a profil szerint hozza
    létre. Igaz, ha foglalkozott a játékkal (akkor sem jön hibaüzenet, ha nemet mondtak).
    """

    if window is None:
        return False

    name = display_name(game, default="játék")
    installer = str(game.get("installer_path", "") or "").strip()
    known = bool(installer) and Path(installer).expanduser().is_file()

    if known:
        detail = f"Telepítő: {installer}"
    else:
        detail = "A telepítőt (ISO vagy .exe) a következő lépésben kell megadnod."

    answer = QMessageBox.question(
        window,
        "Nincs telepítve a játék",
        f"Nincs telepítve a játék: {name}.\n\nTelepítsem?\n\n{detail}\n\n"
        "A Wine-prefixet a profil szerint hozom létre, a mentett beállítások "
        "(pl. felbontás) a telepítés után visszakerülnek.",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.Yes,
    )

    if answer != QMessageBox.Yes:
        return True

    if not known:
        start_dir = Path(installer).expanduser().parent if installer else Path.home()

        if not start_dir.is_dir():
            start_dir = Path.home()

        chosen, _selected_filter = QFileDialog.getOpenFileName(
            window,
            "A játék telepítőjének kiválasztása",
            str(start_dir),
            "Telepítők (*.iso *.img *.exe);;Minden fájl (*)",
        )

        if not chosen:
            return True

        installer = chosen

        if chosen.lower().endswith(".iso"):
            # Lemezellenőrzéshez a játék később újra felcsatolhatja.
            game["iso_path"] = chosen
            discs = game_discs(game)

            # Több lemeznél az új választás lesz az 1. lemez, a többi marad.
            if game.get("iso_paths") and chosen not in discs:
                game["iso_paths"] = [chosen, *game["iso_paths"][1:]]

    run_wine_installer_and_find_game(window, game, installer)

    save_games(window.games)
    window._reload_games()

    if game.get("executable_path") and Path(game["executable_path"]).exists():
        QMessageBox.information(
            window,
            "Telepítés kész",
            "A telepítés lefutott. Indíthatod a játékot.",
        )

    return True


def _popen_with_game_log(game, command, cwd=None, env=None):
    """
    Elindítja a játékot; a kimenete a játék új indítási naplójába kerül, vagy ha a
    naplózás ki van kapcsolva, sehova (nem a launcher konzoljára).
    """

    log_path = new_log_path(game, KIND_LAUNCH)
    log_filter = None

    # „MIDI csak játék közben”: a szintetizátor most indul, és a játék kilépésekor leáll.
    midi_only_while_playing = bool(load_settings().get("midi_only_while_playing", True))

    if midi_only_while_playing:
        midi_service.ensure_running_for_game()

    if log_path is not None:
        try:
            log_path.write_text(
                f"# {game.get('name', '')} - indítás, "
                f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"# Parancs: {' '.join(str(part) for part in command)}\n",
                encoding="utf-8",
            )

            # A kimenet a szűrőn át kerül a naplóba (színkódok nélkül, az ismétlődő sorok
            # összevonva). Saját munkamenetben fut, így a launcher bezárása után is naplóz.
            log_filter = subprocess.Popen(
                [sys.executable, "-I", str(LOG_FILTER_SCRIPT), str(log_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            logger.warning("A játék naplója nem indítható: %s", error)
            log_filter = None

    target = log_filter.stdin if log_filter is not None else subprocess.DEVNULL

    try:
        process = subprocess.Popen(command, env=env, cwd=cwd, stdout=target, stderr=subprocess.STDOUT)
    finally:
        # A szűrő bemenetét csak a játék tartja nyitva: ha kilép, a szűrő is befejezi.
        if log_filter is not None:
            log_filter.stdin.close()

    _watch_for_stuck_midi(process.pid, game, stop_after=midi_only_while_playing)


def _watch_for_stuck_midi(pid: int, game: dict | None = None, stop_after: bool = False) -> None:
    """
    A játék kilépése után elengedi a beragadt MIDI-hangokat (apps/core/midi_reset.py),
    ha fut a FluidSynth; stop_after esetén utána le is állítja (ha nem fut más játék).
    Külön munkamenetben fut, így a launcher bezárása után is.
    """

    if not midi_service.is_running():
        return

    try:
        subprocess.Popen(
            [
                sys.executable, "-I", str(MIDI_RESET_SCRIPT), "--wait-pid", str(pid),
                # Wine-os játéknál a prefix új programjait is figyeli (pl. menüből indított demó).
                *(["--prefix", str(wine_prefix_path(game))] if game and game.get("type") == "wine" else []),
                *(["--stop-after"] if stop_after else []),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as error:
        logger.warning("A MIDI-hangok figyelője nem indult el: %s", error)


def _ensure_kwin_fullscreen_rule(window, game, executable_path: str) -> None:
    """
    KDE Waylanden a Wine/gamescope ablaka nem indul teljes képernyőn (lásd
    apps/core/kwin_rules.py). Ha a profil kéri, egyszer rákérdez, és ablakszabályt hoz létre.
    """

    settings = game.get("wine_settings") or {}

    if (
        not settings.get("kwin_fullscreen")
        or not settings.get("fullscreen")
        or settings.get("kwin_rule_declined")
        or not kwin_rules.available()
    ):
        return

    wm_class = kwin_rules.window_class(settings, executable_path)

    if kwin_rules.has_rule(wm_class):
        return

    answer = QMessageBox.question(
        window,
        "Teljes képernyő KDE alatt",
        f"KDE alatt a(z) {game.get('name', '')} ablaka magától nem kerül teljes képernyőre "
        "(csak Alt+Enter vagy Super+F után).\n\n"
        "Létrehozzak egy KDE-ablakszabályt, ami ezt minden indításnál elvégzi? "
        f"(Ablakosztály: {wm_class}; a Rendszerbeállítások > Ablakkezelés > "
        "Ablakszabályok alatt bármikor törölhető.)",
    )

    if answer != QMessageBox.StandardButton.Yes:
        settings["kwin_rule_declined"] = True
        game["wine_settings"] = settings

        if getattr(window, "games", None) is not None:
            save_games(window.games)

        return

    try:
        kwin_rules.add_fullscreen_rule(wm_class, str(game.get("name", "")))
    except (kwin_rules.KWinRuleError, OSError, subprocess.SubprocessError) as error:
        logger.warning("A KWin-szabály létrehozása nem sikerült: %s", error)
        QMessageBox.warning(window, "Teljes képernyő KDE alatt", str(error))


def _ensure_kwin_frame_rule(window, game) -> None:
    """Ha a játéknál be van kapcsolva az ablakkeret, egyszer rákérdez, és ablakszabályt hoz létre."""

    settings = game.get("wine_settings") or {}

    if (
        window is None
        or not settings.get("kwin_frame")
        or settings.get("fullscreen")
        or settings.get("kwin_frame_declined")
        or not kwin_rules.frame_available()
        or kwin_rules.has_frame_rule()
    ):
        return

    answer = QMessageBox.question(
        window,
        "Ablakkeret KDE alatt",
        "Létrehozzak egy KDE-ablakszabályt, ami keretet ad a játék ablakának?\n\n"
        "A szabály a launcher minden virtuális asztalos játékára érvényes, és a "
        "Rendszerbeállítások > Ablakkezelés > Ablakszabályok alatt bármikor törölhető.",
    )

    if answer != QMessageBox.StandardButton.Yes:
        settings["kwin_frame_declined"] = True

        if game in (getattr(window, "games", None) or []):
            save_games(window.games)

        return

    try:
        kwin_rules.add_frame_rule()
    except (kwin_rules.KWinRuleError, OSError, subprocess.SubprocessError) as error:
        logger.warning("A KWin-szabály létrehozása nem sikerült: %s", error)
        QMessageBox.warning(window, "Ablakkeret KDE alatt", str(error))


def _umu_ready(window, game) -> bool:
    """
    A umu-val (Proton) futó játéknál ellenőrzi, hogy a umu-run működik-e. A Proton-prefixet
    a rendszer Wine-ja nem indíthatja helyette, ezért hiba esetén a játék nem indul.
    """

    from apps.core import umu

    if not uses_umu(game) or umu.available():
        return True

    reason = umu.unavailable_reason()
    logger.warning("A játék umu-val futna, de a umu-run nem használható: %s", reason)

    if window is not None:
        QMessageBox.warning(
            window,
            "umu-launcher",
            "Ez a játék a umu-val (Proton) fut, de a umu-run most nem használható:\n\n"
            f"{reason}",
        )

    return False


def launch_game(window, game, use_desktop_entry=True):
    """
    Elindítja a megadott játékot.

    A use_desktop_entry=False kikapcsolja a menübejegyzés (gtk-launch) használatát.
    Ezt a parancssori indítás (--launch) használja, mert a bejegyzés maga hívja
    a launchert, és különben végtelen ciklus lenne.
    """

    logger.debug("Játék indítási adatai: %s", game)

    if not game:
        return

    desktop_path = game.get("desktop_path", "")
    executable_path = game.get("executable_path", "")

    game_type = str(game.get("type", "native")).lower()

    dos_extensions = (".exe", ".bat", ".com")

    if (
        game_type == "native"
        and executable_path
        and executable_path.lower().endswith(dos_extensions)
    ):
        QMessageBox.warning(
            window,
            "Nem megfelelő indítási típus",
            "Ez DOS-os indítófájlnak tűnik, de a játék típusa natívra van állítva.\n\n"
            "Állítsd át a játék típusát DOSBox-ra, majd próbáld újra.",
        )
        return

    # A prefixet az ISO felcsatolása előtt kell létrehozni: a lemez beállítása már
    # a prefixbe ír, és egy alapértelmezett, profil nélküli prefixet hozna létre.
    if game_type == "wine" and not ensure_wine_runner_gui(window, game):
        return

    if game_type == "wine" and not _umu_ready(window, game):
        return

    if game_type == "wine" and not _ensure_wine_prefix(window, game):
        return

    # Egy korábbi, összeomlott indítás (pl. gamescope) árva Wine-folyamatai foglalnák a
    # lemezt, és a prefixben is zavarnának.
    if game_type == "wine":
        kill_orphaned_prefix_processes(game)

    disc_root = None

    if game_type == "wine" and game.get("disc_executable"):
        # Játék CD: az indítófájl a lemezen van, ezért előbb fel kell csatolni. A mentett
        # útvonal a launcher mounts/ mappájára mutat, de az udisks a /media alá csatol:
        # az indítófájlt a ténylegesen felcsatolt lemezen keressük.
        mount_dir = _mount_game_iso_if_needed(game)

        if mount_dir is not None:
            disc_root = Path(mount_dir)
            on_disc = resolve_on_disc(Path(mount_dir), str(game["disc_executable"]))

            if on_disc is not None:
                executable_path = str(on_disc)

    # A Wine-os és DOSBox-os játékot a launcher mindig maga indítja (nem a menübejegyzésen
    # át), hogy a kimenete a játék naplójába kerüljön, és a profil beállításai érvényesek legyenek.
    if (
        use_desktop_entry
        and game_type not in ("wine", "dosbox")
        and desktop_path
        and Path(desktop_path).exists()
    ):
        subprocess.Popen(["gtk-launch", Path(desktop_path).stem])
        return

    if executable_path and Path(executable_path).exists():
        working_dir = str(Path(executable_path).parent)

        if game_type == "dosbox":
            _popen_with_game_log(game, ["dosbox", executable_path, "-exit"], cwd=working_dir)
            return

        if game_type == "wine":
            if executable_path.lower().endswith(".iso"):
                QMessageBox.warning(
                    window,
                    "A telepítés nem fejeződött be",
                    "Ennél a játéknál még az ISO van indítófájlként megadva.\n\n"
                    "A Tulajdonságok ablakban a \"Játék .exe újrakeresése\" gombbal "
                    "add meg a telepített játék .exe-jét.",
                )
                return

            _mount_game_iso_if_needed(game)
            apply_config_values(game)

            try:
                cnc_ddraw.ensure_for_game(game, executable_path, disc_root)
            except (cnc_ddraw.CncDdrawError, OSError) as error:
                logger.warning("A cnc-ddraw előkészítése nem sikerült: %s", error)
                QMessageBox.warning(
                    window,
                    "cnc-ddraw",
                    "A játék teljes képernyős skálázójának (cnc-ddraw) előkészítése nem "
                    f"sikerült, a játék nélküle indul:\n\n{error}",
                )

            _ensure_kwin_fullscreen_rule(window, game, executable_path)
            _ensure_kwin_frame_rule(window, game)
            command = build_wine_command(game, executable_path)

            # A játék kimenete (Wine-hibák, DXVK, gamescope) a játék saját, időbélyeges
            # indítási naplójába kerül (Tulajdonságok > Naplók), így összeomlásnál utólag is
            # látszik az ok. Ha a játéknál ki van kapcsolva a naplózás, a kimenet eldobódik.
            env = wine_env_for_game(game)
            env.setdefault("WINEDEBUG", "err+all,fixme-all")
            # A profil saját DXVK_LOG_LEVEL-je (env) elsőbbséget élvez.
            env.setdefault("DXVK_LOG_LEVEL", dxvk_log_level(game))
            _popen_with_game_log(game, command, cwd=working_dir, env=env)
            return

        if game_type == "native":
            subprocess.Popen([executable_path], cwd=working_dir)
            return


    if game_type == "wine" and _offer_reinstall(window, game):
        return

    QMessageBox.warning(
        window,
        "Ismeretlen indítási típus",
        f"Nem támogatott vagy nem indítható játék:\n\n{game_type}",
    )





def export_games(window):
    """
    Játéklista mentése kiválasztott JSON fájlba.
    """

    file_path, _selected_filter = QFileDialog.getSaveFileName(
        window,
        "Játéklista mentése",
        str(Path.home() / "retro-game-launcher-games.json"),
        "JSON fájl (*.json)",
    )

    if not file_path:
        return

    try:
        export_games_to_file(file_path)

    except OSError as error:
        QMessageBox.warning(
            window,
            "Mentési hiba",
            f"A játéklista mentése nem sikerült:\n\n{error}",
        )
        return

    QMessageBox.information(
        window,
        "Játéklista elmentve",
        f"A játéklista mentése sikerült:\n\n{file_path}\n\n"
        "A Wine-os játékok beállítófájljai (pl. Crysis: game.cfg, játékosprofilok) "
        "is bekerültek; a játékmentések nem.",
    )


def import_games(window):
    """
    Játéklista betöltése kiválasztott JSON fájlból.
    """

    file_path, _selected_filter = QFileDialog.getOpenFileName(
        window,
        "Játéklista betöltése",
        str(Path.home()),
        "JSON fájl (*.json)",
    )

    if not file_path:
        return

    answer = QMessageBox.question(
        window,
        "Játéklista betöltése",
        "A betöltés felülírja a jelenlegi játéklistát.\n\n"
        "Biztosan folytatod?",
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )

    if answer != QMessageBox.Yes:
        return

    try:
        import_games_from_file(file_path)

    except (OSError, ValueError, json.JSONDecodeError) as error:
        QMessageBox.warning(
            window,
            "Betöltési hiba",
            f"A játéklista betöltése nem sikerült:\n\n{error}",
        )
        return

    window._reload_games()

    QMessageBox.information(
        window,
        "Játéklista betöltve",
        "A játéklista betöltése sikerült.\n\n"
        "A Wine-prefixek (telepített játékok) nem részei a listának: a Wine-os "
        "játékok prefixe az első indításkor a profil szerint újra létrejön, a mentett "
        "beállítófájlok (pl. game.cfg) ekkor visszakerülnek. "
        "Telepítős játékot ilyenkor újra kell telepíteni.",
    )
