"""
Retro Game Launcher - játékadatok tárolása

Ez a modul kezeli a launcher saját játéklistáját.
Első körben egyszerű JSON fájlba mentünk, mert ehhez a projekthez most bőven elég.
"""

import json
import os
from pathlib import Path


# A telepített program (.deb) adatmappája. A forráskódból futtatott (fejlesztői)
# példány külön mappát kap, hogy a kettő ne írja egymás játéklistáját, prefixeit.
INSTALLED_DATA_DIR = Path.home() / ".local" / "share" / "retro-game-launcher"
DEV_DATA_DIR = Path.home() / ".local" / "share" / "retro-game-launcher-dev"

DATA_DIR_ENV = "RETRO_GAME_LAUNCHER_DATA_DIR"


def _running_installed() -> bool:
    """Igaz, ha a kód a rendszerbe telepítve fut (pl. /usr/share/retro-game-launcher)."""

    return str(Path(__file__).resolve()).startswith("/usr/")


def _resolve_data_dir() -> Path:
    override = os.environ.get(DATA_DIR_ENV, "").strip()

    if override:
        return Path(override).expanduser()

    return INSTALLED_DATA_DIR if _running_installed() else DEV_DATA_DIR


# A felhasználó saját app-adat könyvtára.
APP_DATA_DIR = _resolve_data_dir()

# Igaz, ha ez nem a telepített, hanem a fejlesztői példány.
IS_DEV_INSTANCE = APP_DATA_DIR != INSTALLED_DATA_DIR

# Ebben lesznek a felvett játékok.
GAMES_FILE = APP_DATA_DIR / "games.json"


def load_games() -> list[dict]:
    """
    Betölti a felvett játékokat.

    Ha még nincs games.json, akkor üres listát ad vissza.
    Ha a fájl sérült vagy nem lista van benne, szintén üres listát ad vissza.
    """

    if not GAMES_FILE.exists():
        return []

    try:
        content = GAMES_FILE.read_text(encoding="utf-8")
        data = json.loads(content)

    except (OSError, json.JSONDecodeError):
        return []

    if not isinstance(data, list):
        return []

    return data


def save_games(games: list[dict]) -> None:
    """
    Elmenti a teljes játéklistát.
    """

    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

    content = json.dumps(games, ensure_ascii=False, indent=4)
    GAMES_FILE.write_text(content, encoding="utf-8")


def add_game(game: dict) -> None:
    """
    Hozzáad egy játékot a játéklistához.
    """

    games = load_games()
    games.append(game)
    save_games(games)


def delete_game_by_index(index: int) -> None:
    """
    Töröl egy játékot a játéklistából listaindex alapján.
    """

    games = load_games()

    if index < 0 or index >= len(games):
        return

    del games[index]
    save_games(games)



# Import / Export funkció (Játéklista Mentése / Betöltése):

def export_games_to_file(target_path: str | Path) -> None:
    """
    Exportálja a jelenlegi játéklistát egy kiválasztott JSON fájlba.
    """

    games = load_games()

    target_file = Path(target_path)
    target_file.parent.mkdir(parents=True, exist_ok=True)

    content = json.dumps(games, ensure_ascii=False, indent=4)
    target_file.write_text(content, encoding="utf-8")


def import_games_from_file(source_path: str | Path) -> None:
    """
    Importál egy játéklistát egy kiválasztott JSON fájlból,
    majd elmenti az alkalmazás saját games.json fájljába.
    """

    source_file = Path(source_path)

    content = source_file.read_text(encoding="utf-8")
    data = json.loads(content)

    if not isinstance(data, list):
        raise ValueError("A kiválasztott fájl nem érvényes játéklista.")

    save_games(data)


def migrate_from_installed_data() -> bool:
    """
    A fejlesztői példány első indításakor átmásolja a telepített program játéklistáját
    és beállításait, hogy ne üres listával induljon. A telepített adatokhoz nem nyúl.

    - Csak a játéklista, a beállítások és az ikonok másolódnak; a Wine-prefixek és
      az ISO-csatolások nem (ezek az első indításkor újra létrejönnek).
    - A mappa útvonalai átíródnak az új adatmappára.
    - A parancsikon-útvonalak törlődnek, hogy a fejlesztői példány ne kezelje
      (ne törölje) a telepített program ikonjait.

    Igazat ad vissza, ha történt másolás.
    """

    if not IS_DEV_INSTANCE or APP_DATA_DIR != DEV_DATA_DIR:
        return False

    source_games = INSTALLED_DATA_DIR / "games.json"

    if GAMES_FILE.exists() or not source_games.is_file():
        return False

    try:
        games = json.loads(source_games.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    if not isinstance(games, list):
        return False

    old, new = str(INSTALLED_DATA_DIR), str(DEV_DATA_DIR)

    for game in games:
        if not isinstance(game, dict):
            continue

        for key, value in list(game.items()):
            if isinstance(value, str):
                game[key] = value.replace(old, new)

        game["desktop_path"] = ""
        game.pop("desktop_icon_path", None)

    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    GAMES_FILE.write_text(json.dumps(games, ensure_ascii=False, indent=4), encoding="utf-8")

    settings_file = INSTALLED_DATA_DIR / "settings.json"

    if settings_file.is_file():
        (APP_DATA_DIR / "settings.json").write_text(
            settings_file.read_text(encoding="utf-8"), encoding="utf-8"
        )

    icons = INSTALLED_DATA_DIR / "icons"

    if icons.is_dir():
        import shutil

        shutil.copytree(icons, APP_DATA_DIR / "icons", dirs_exist_ok=True)

    return True
