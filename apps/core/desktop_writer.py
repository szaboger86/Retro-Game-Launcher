"""
Retro Game Launcher - .desktop fájl generálás

Ez a modul felel azért, hogy a megadott játékadatokból
Linuxon használható .desktop indítófájl készüljön.
"""

import os
import re
import unicodedata
import sys
from pathlib import Path

import shutil

from apps.core.game_store import (
    APP_DATA_DIR,
    DATA_DIR_ENV,
    IS_DEV_INSTANCE,
    IS_SOURCE_RUN,
    USES_INSTALLED_DATA,
    display_name,
    set_demo,
)


APPLICATIONS_DIR = Path.home() / ".local" / "share" / "applications"

# A fejlesztői példány saját parancsikon-fájlneveket használ, hogy ne írja felül
# a telepített program ikonjait.
DESKTOP_SUFFIX = "-dev" if IS_DEV_INSTANCE else ""
DISPLAY_SUFFIX = " (dev)" if IS_DEV_INSTANCE else ""


def _slugify_name(name: str) -> str:
    """
    Biztonságos fájlnevet készít a játék nevéből.

    Példa:
    "Jazz Jackrabbit 2" -> "jazz-jackrabbit-2"
    """

    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    ascii_name = ascii_name.lower()
    ascii_name = re.sub(r"[^a-z0-9]+", "-", ascii_name)
    ascii_name = ascii_name.strip("-")

    return ascii_name or "retro-game"


def _desktop_filename(name: str, demo: bool) -> str:
    """A .desktop fájl neve; a demó külön fájlt kap, hogy ne írja felül a teljes verziót."""

    demo_suffix = "-demo" if demo else ""
    return f"{_slugify_name(name)}{demo_suffix}{DESKTOP_SUFFIX}.desktop"


def _shown_name(name: str, demo: bool) -> str:
    stub = {"name": name}
    set_demo(stub, demo)
    return display_name(stub, default=name)


def _quote_desktop_arg(value: str) -> str:
    """
    Idézőjelezés a .desktop Exec sorhoz.

    Azért kell, mert az útvonalakban lehet szóköz.
    """

    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def launcher_exec_prefix() -> str:
    """A launcher indítóparancsa: fejlesztői futtatásnál venv-python + main.py, telepítve a csomag parancsa."""

    # A telepített program adataihoz tartozó parancsikon a telepített programot hívja,
    # akkor is, ha a forráskódból szerkesztjük (különben a forráskódra mutatna).
    if IS_SOURCE_RUN and USES_INSTALLED_DATA and shutil.which("retro-game-launcher"):
        return "retro-game-launcher"

    main_py = Path(__file__).resolve().parents[2] / "main.py"

    if main_py.is_file():
        command = f"{_quote_desktop_arg(sys.executable)} {_quote_desktop_arg(str(main_py))}"

        # Egyedi adatmappa (környezeti változó) esetén a parancsikon is azt használja.
        if os.environ.get(DATA_DIR_ENV) and not USES_INSTALLED_DATA:
            command = f"env {DATA_DIR_ENV}={_quote_desktop_arg(str(APP_DATA_DIR))} {command}"

        return command

    return "retro-game-launcher"


def build_exec_command(
    executable_path: str,
    launcher_type: str,
    name: str = "",
    wine_settings: dict | None = None,
    demo: bool = False,
) -> str:
    executable_path = executable_path.strip()
    game_stub = {"name": name, "wine_settings": wine_settings or {}}
    set_demo(game_stub, demo)
    launcher_type = launcher_type.strip().lower()

    if launcher_type == "dosbox":
        return f"dosbox {_quote_desktop_arg(executable_path)} -exit"

    if launcher_type == "wine":
        from apps.core.iso_mount import MOUNTS_DIR
        from apps.core.wine_settings import build_wine_exec_string

        settings = wine_settings or {}
        on_mounted_disc = Path(executable_path).is_relative_to(MOUNTS_DIR)

        # Gamescope-os és lemezes (felcsatolandó ISO-s) játéknál a parancsikon magát
        # a launchert hívja, mert a bonyolult parancs (idézőjelek, ISO felcsatolás)
        # nem adható át megbízhatóan egy .desktop Exec sorban.
        if name and (settings.get("gamescope") or on_mounted_disc):
            return launcher_exec_prefix() + " --launch " + _quote_desktop_arg(display_name(game_stub))

        return build_wine_exec_string(game_stub, executable_path, _quote_desktop_arg)

    if launcher_type == "custom":
        return executable_path

    return _quote_desktop_arg(executable_path)



def create_menu_desktop_launcher(
    name: str,
    executable_path: str,
    icon_path: str,
    launcher_type: str,
    wine_settings: dict | None = None,
    demo: bool = False,
) -> Path:

    """
    .desktop indító létrehozása a felhasználói alkalmazásmenübe.

    Cél:
    ~/.local/share/applications/<jatek-neve>.desktop
    """

    clean_name = name.strip()
    clean_executable = executable_path.strip()
    clean_icon = icon_path.strip()

    if not clean_name:
        raise ValueError("Hiányzik a játék neve.")

    if not clean_executable:
        raise ValueError("Hiányzik az indítófájl vagy parancs.")

    if launcher_type != "Egyedi parancs":
        executable = Path(clean_executable)

        if not executable.exists():
            raise FileNotFoundError(f"Az indítófájl nem található: {clean_executable}")

    if clean_icon:
        icon = Path(clean_icon)

        if not icon.exists():
            raise FileNotFoundError(f"Az ikonfájl nem található: {clean_icon}")

    APPLICATIONS_DIR.mkdir(parents=True, exist_ok=True)

    desktop_filename = _desktop_filename(clean_name, demo)
    desktop_path = APPLICATIONS_DIR / desktop_filename

    exec_command = build_exec_command(
        clean_executable, launcher_type, name=clean_name, wine_settings=wine_settings, demo=demo
    )

    desktop_lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={_shown_name(clean_name, demo)}{DISPLAY_SUFFIX}",
        f"Exec={exec_command}",
        f"Path={Path(clean_executable).parent}",
        "Terminal=false",
        "Categories=Game;Emulator;",
        "NoDisplay=false",
        "StartupNotify=true",
        "X-KDE-SubstituteUID=false",
        "X-KDE-Username=",
    ]

    if clean_icon:
        desktop_lines.append(f"Icon={clean_icon}")

    desktop_content = "\n".join(desktop_lines) + "\n"

    desktop_path.write_text(desktop_content, encoding="utf-8")
    os.chmod(desktop_path, 0o755)

    return desktop_path





def create_desktop_icon_launcher(
    name: str,
    executable_path: str,
    icon_path: str,
    launcher_type: str,
    wine_settings: dict | None = None,
    demo: bool = False,
) -> Path:
    """
    .desktop indító létrehozása a felhasználó Asztal mappájába.
    """

    desktop_dir = Path.home() / "Asztal"

    if not desktop_dir.exists():
        desktop_dir = Path.home() / "Desktop"

    desktop_dir.mkdir(parents=True, exist_ok=True)

    clean_name = name.strip()
    clean_icon = icon_path.strip()
    exec_command = build_exec_command(
        executable_path, launcher_type, name=clean_name, wine_settings=wine_settings, demo=demo
    )

    desktop_filename = _desktop_filename(clean_name, demo)
    desktop_path = desktop_dir / desktop_filename

    desktop_lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={_shown_name(clean_name, demo)}{DISPLAY_SUFFIX}",
        f"Exec={exec_command}",
        f"Path={Path(executable_path).parent}",
        "Terminal=false",
        "NoDisplay=false",
        "StartupNotify=true",
    ]

    if clean_icon:
        desktop_lines.append(f"Icon={clean_icon}")

    desktop_content = "\n".join(desktop_lines) + "\n"

    desktop_path.write_text(desktop_content, encoding="utf-8")
    os.chmod(desktop_path, 0o755)

    return desktop_path
