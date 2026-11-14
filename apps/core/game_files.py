"""
Retro Game Launcher - a játékok beállítófájljai (pl. Crysis game.cfg és profilok)

A Wine-profil `keep_paths` kulcsa fájlokat / mappákat sorol fel: alapból a prefix
felhasználói mappájához (drive_c/users/<név>) viszonyítva (pl. Documents/My Games/...),
a "C:/" előtagúak pedig a drive_c-hez (pl. a játék mappájában módosított .cfg fájl). Ezeket a "Játéklista mentése" exportba
beágyazzuk (base64), betöltéskor az adatmappa game-settings/ könyvtárába tesszük, és
egy új prefix létrehozásakor visszamásoljuk, így a felbontás stb. nem vész el.
A játékmentések (SaveGames) szándékosan nincsenek benne: azok nagyok.

Megjegyzés: a launcher az új prefixek Dokumentumok, Asztal stb. mappáit elszigeteli
(prefix_isolation.py), így ezek a fájlok a prefixben vannak, és a prefix törlésével
elvesznek: ezért fontos a beágyazás (újratelepítés, gépek közötti átvitel).
"""

from __future__ import annotations

import base64
import getpass
import shutil
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger
from apps.core.wine_profiles import settings_for_profile
from apps.core.wine_settings import _slugify, wine_prefix_path


logger = get_logger(__name__)

SETTINGS_STORE_DIR = APP_DATA_DIR / "game-settings"

DRIVE_PREFIX = "C:/"

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024


def keep_paths_for(game: dict) -> list[str]:
    """A játék megőrzendő útvonalai: a saját beállításából, hiányában a profiljából."""

    settings = game.get("wine_settings") or {}
    paths = settings.get("keep_paths")

    if paths is None and settings.get("profile"):
        paths = settings_for_profile(settings["profile"]).get("keep_paths")

    return [_normalize(path) for path in paths or [] if str(path).strip("/\\ ")]


# A drive_c közvetlen almappái, amiket előtag nélkül is a drive_c-hez viszonyítunk.
_DRIVE_FOLDERS = ("program files", "program files (x86)", "programdata", "windows")


def _normalize(path: str) -> str:
    """Egységes alak: a "C:/" előtag a drive_c-hez, minden más a felhasználói mappához viszonyít."""

    text = str(path).strip().replace("\\", "/").strip("/")

    if text.upper().startswith(DRIVE_PREFIX):
        return DRIVE_PREFIX + text[len(DRIVE_PREFIX):].lstrip("/")

    if text.split("/", 1)[0].lower() in _DRIVE_FOLDERS:
        return DRIVE_PREFIX + text

    return text


def _user_dir(prefix: Path) -> Path | None:
    users = prefix / "drive_c" / "users"
    candidate = users / getpass.getuser()

    if candidate.is_dir():
        return candidate

    try:
        others = [d for d in sorted(users.iterdir()) if d.is_dir() and d.name.lower() != "public"]
    except OSError:
        return None

    return others[0] if others else None


def store_dir(game: dict) -> Path:
    return SETTINGS_STORE_DIR / _slugify(game.get("name", "game"))


def collect_files(game: dict) -> dict[str, str]:
    """A megőrzendő fájlok a prefixből: {relatív útvonal: base64}."""

    if str(game.get("type", "")).lower() != "wine":
        return {}

    paths = keep_paths_for(game)
    prefix = wine_prefix_path(game)
    user_dir = _user_dir(prefix) if paths else None
    drive_c = prefix / "drive_c"

    files: dict[str, str] = {}
    total = 0

    for relative in paths:
        is_drive = relative.upper().startswith(DRIVE_PREFIX)
        root = drive_c if is_drive else user_dir

        if root is None:
            continue

        if is_drive:
            relative = relative[len(DRIVE_PREFIX):]

        # A Wine a Documents stb. mappákat a valódi home-mappákra köti (symlink), ezért
        # itt nem oldjuk fel a symlinkeket; csak a "../" kiugrást tiltjuk.
        if ".." in Path(relative).parts:
            continue

        base = root / relative

        candidates = [base] if base.is_file() else sorted(base.rglob("*")) if base.is_dir() else []

        for path in candidates:
            if not path.is_file():
                continue

            size = path.stat().st_size

            if size > MAX_FILE_BYTES or total + size > MAX_TOTAL_BYTES:
                logger.warning("A beállítófájl túl nagy, kimarad a mentésből: %s", path)
                continue

            total += size
            key = path.relative_to(root).as_posix()
            key = DRIVE_PREFIX + key if is_drive else key
            files[key] = base64.b64encode(path.read_bytes()).decode("ascii")

    return files


def store_imported(game: dict, files: dict) -> None:
    """Betöltéskor: a beágyazott fájlokat az adatmappa game-settings/ könyvtárába írja."""

    root = store_dir(game).resolve()

    for relative, encoded in (files or {}).items():
        target = (root / str(relative)).resolve()

        if not target.is_relative_to(root):  # nem írhatunk a mappán kívülre
            logger.warning("Érvénytelen beállítófájl-útvonal, kihagyva: %s", relative)
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(encoded))


def restore_into_prefix(game: dict) -> int:
    """
    Új prefixbe visszamásolja a mentett beállítófájlokat (meglévő fájlt nem ír felül).
    Visszaadja a visszamásolt fájlok számát.
    """

    source = store_dir(game)

    if not source.is_dir():
        return 0

    user_dir = _user_dir(wine_prefix_path(game))

    if user_dir is None:
        return 0

    count = 0

    for path in sorted(p for p in source.rglob("*") if p.is_file()):
        relative = path.relative_to(source)

        if relative.parts[0].upper() == DRIVE_PREFIX.rstrip("/").upper():
            continue  # a játék mappájának fájljai: telepítés után, restore_game_folder_files

        target = user_dir / relative

        if target.exists():
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        count += 1

    return count


def restore_game_folder_files(game: dict) -> int:
    """
    Telepítés után visszamásolja a játék mappájába a mentett fájlokat (pl. módosított
    .cfg). A telepítő által létrehozott eredeti fájlról egyszer `.orig` másolat készül.
    Visszaadja a visszamásolt fájlok számát.
    """

    source = store_dir(game) / DRIVE_PREFIX.rstrip("/")

    if not source.is_dir():
        return 0

    drive_c = wine_prefix_path(game) / "drive_c"
    count = 0

    for path in sorted(p for p in source.rglob("*") if p.is_file()):
        relative = path.relative_to(source)

        # Csak telepített játék mappájába írunk (Program Files/<kiadó>/<játék> megléte kell).
        top = drive_c.joinpath(*relative.parts[:3]) if len(relative.parts) > 3 else None

        if top is None or not top.is_dir():
            logger.warning("A játék mappája nem létezik, a fájl kimarad: %s", relative)
            continue

        target = drive_c / relative

        if target.is_file() and target.read_bytes() == path.read_bytes():
            continue

        target.parent.mkdir(parents=True, exist_ok=True)

        if target.is_file():
            backup = target.with_name(target.name + ".orig")

            if not backup.exists():
                shutil.copy2(target, backup)

        shutil.copy2(path, target)
        count += 1

    return count
