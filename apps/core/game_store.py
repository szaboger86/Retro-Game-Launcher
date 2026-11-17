"""
Retro Game Launcher - játékadatok tárolása

Ez a modul kezeli a launcher saját játéklistáját.
Első körben egyszerű JSON fájlba mentünk, mert ehhez a projekthez most bőven elég.
"""

import json
import os
from pathlib import Path


# A telepített program (.deb) adatmappája. A forráskódból futtatott (fejlesztői)
# példány a projektmappán belüli "dev-data" mappát használja (a .gitignore-ban van),
# így a kettő nem írja egymás játéklistáját, prefixeit.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

from apps.channel import (  # noqa: E402
    CHANNEL_PREVIEW,
    CHANNEL_STABLE,
    PACKAGE_NAME,
    package_name,
)

_SHARE_DIR = Path.home() / ".local" / "share"

# A stabil és az előzetes (preview) csomag külön adatmappát használ.
STABLE_DATA_DIR = _SHARE_DIR / package_name(CHANNEL_STABLE)
PREVIEW_DATA_DIR = _SHARE_DIR / package_name(CHANNEL_PREVIEW)

# Ennek a példánynak a "telepített" adatmappája (preview csomagban a preview-é).
INSTALLED_DATA_DIR = _SHARE_DIR / PACKAGE_NAME
DEV_DATA_DIR = PROJECT_ROOT / "dev-data"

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

# Melyik telepített csomag adatait használja ez a példány (forráskódból a --data
# installed / preview kapcsolóval is lehet); None, ha egyikét sem (dev-data, egyedi mappa).
if APP_DATA_DIR == STABLE_DATA_DIR:
    DATA_PACKAGE: str | None = package_name(CHANNEL_STABLE)
elif APP_DATA_DIR == PREVIEW_DATA_DIR:
    DATA_PACKAGE = package_name(CHANNEL_PREVIEW)
else:
    DATA_PACKAGE = None

# Igaz, ha a telepített program (stabil vagy preview) adatait használja.
USES_INSTALLED_DATA = DATA_PACKAGE is not None

# Igaz, ha ez nem egy telepített csomag adataival futó példány (dev-data vagy egyedi mappa).
IS_DEV_INSTANCE = not USES_INSTALLED_DATA

# Igaz, ha a program a forráskódból fut (nem a rendszerbe telepítve).
IS_SOURCE_RUN = not _running_installed()

# Ebben lesznek a felvett játékok.
GAMES_FILE = APP_DATA_DIR / "games.json"


# Kiadás: ugyanaz a játék felvehető teljes és demó változatban is (pl. Shadow Warrior).
# Az "edition" kulcs hiánya teljes verziót jelent, így a régi bejegyzések változatlanok.
EDITION_KEY = "edition"
EDITION_DEMO = "demo"
DEMO_LABEL = "Demó"


def is_demo(game: dict) -> bool:
    """Igaz, ha a bejegyzés a játék demó változata."""

    return str(game.get(EDITION_KEY, "") or "").strip().lower() == EDITION_DEMO


def set_demo(game: dict, demo: bool) -> None:
    """Beállítja (vagy törli) a demó jelölést a bejegyzésen."""

    if demo:
        game[EDITION_KEY] = EDITION_DEMO
    else:
        game.pop(EDITION_KEY, None)


def display_name(game: dict, default: str = "Névtelen játék") -> str:
    """A felületen és a parancsikonokon mutatott név: demónál "(Demó)" utótaggal."""

    name = str(game.get("name", "") or "").strip() or default
    return f"{name} ({DEMO_LABEL})" if is_demo(game) else name


def same_identity(first: dict, second: dict) -> bool:
    """Igaz, ha a két bejegyzés neve (kis-nagybetűtől függetlenül) és kiadása is egyezik."""

    first_name = str(first.get("name", "") or "").strip().casefold()
    second_name = str(second.get("name", "") or "").strip().casefold()

    return bool(first_name) and first_name == second_name and is_demo(first) == is_demo(second)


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

    from apps.core.game_files import collect_files

    games = []

    for game in load_games():
        game = dict(game)

        # A profil szerinti beállítófájlok (pl. Crysis game.cfg) beágyazva kerülnek az exportba.
        files = collect_files(game)

        if files:
            game["saved_files"] = files

        games.append(game)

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

    from apps.core.game_files import store_imported

    for game in data:
        if isinstance(game, dict):
            store_imported(game, game.pop("saved_files", None))

    save_games(data)

