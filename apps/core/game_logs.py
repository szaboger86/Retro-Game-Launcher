"""
Retro Game Launcher - a játékok saját naplói

Minden játéknak saját naplómappája van (logs/games/<játék>), és minden telepítés,
illetve indítás külön, időbélyeges fájlba kerül, így a korábbiak nem vesznek el.
A naplózás játékonként kikapcsolható (a Wine kimenete nagy lehet), és a játék
eltávolításakor a naplói is törlődnek.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger
from apps.core.wine_settings import _slugify


logger = get_logger(__name__)

GAME_LOGS_DIR = APP_DATA_DIR / "logs" / "games"

# A játék adataiban: igaz/hamis, alapból igaz.
LOGGING_KEY = "logging_enabled"

# A játék adataiban: igaz, ha a DXVK minden információs sort is naplóz (alapból csak
# a figyelmeztetéseket és a hibákat, mert az eszközleírás indításonként több száz sor).
DXVK_VERBOSE_KEY = "dxvk_verbose_log"


def dxvk_log_level(game: dict) -> str:
    return "info" if game.get(DXVK_VERBOSE_KEY) else "warn"

KIND_INSTALL = "telepites"
KIND_LAUNCH = "inditas"
KIND_LABELS = {KIND_INSTALL: "Telepítés", KIND_LAUNCH: "Indítás"}

_TIME_FORMAT = "%Y-%m-%d_%H-%M-%S"


@dataclass(frozen=True)
class GameLog:
    path: Path
    kind: str
    started: datetime | None

    @property
    def label(self) -> str:
        kind = KIND_LABELS.get(self.kind, self.kind)
        when = self.started.strftime("%Y-%m-%d %H:%M:%S") if self.started else self.path.name
        return f"{kind} – {when}"


def logging_enabled(game: dict) -> bool:
    return bool(game.get(LOGGING_KEY, True))


def game_log_dir(game: dict) -> Path:
    return GAME_LOGS_DIR / _slugify(game.get("name", "game"))


def new_log_path(game: dict, kind: str) -> Path | None:
    """Új, időbélyeges naplófájl útvonala; None, ha a játéknál ki van kapcsolva a naplózás."""

    if not logging_enabled(game):
        return None

    folder = game_log_dir(game)

    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        logger.warning("A játék naplómappája nem hozható létre: %s", error)
        return None

    path = folder / f"{kind}-{datetime.now().strftime(_TIME_FORMAT)}.log"
    counter = 2

    # Egy másodpercen belüli második indítás se írja felül az elsőt.
    while path.exists():
        path = folder / f"{kind}-{datetime.now().strftime(_TIME_FORMAT)}-{counter}.log"
        counter += 1

    return path


def _parse(path: Path) -> GameLog:
    kind, _, rest = path.stem.partition("-")

    try:
        started = datetime.strptime(rest[: len("0000-00-00_00-00-00")], _TIME_FORMAT)
    except ValueError:
        started = None

    return GameLog(path=path, kind=kind, started=started)


def list_logs(game: dict) -> list[GameLog]:
    """A játék naplói, a legfrissebb elöl."""

    try:
        files = [path for path in game_log_dir(game).glob("*.log") if path.is_file()]
    except OSError:
        return []

    def sort_key(log: GameLog) -> tuple:
        # Ugyanabban a másodpercben indult naplóknál a később létrehozott (módosított) az újabb.
        try:
            modified = log.path.stat().st_mtime_ns
        except OSError:
            modified = 0

        return (log.started or datetime.min, modified)

    return sorted((_parse(path) for path in files), key=sort_key, reverse=True)


def delete_log(log_path: Path) -> None:
    try:
        Path(log_path).unlink(missing_ok=True)
    except OSError as error:
        logger.warning("A napló törlése nem sikerült: %s", error)


def delete_game_logs(game: dict) -> None:
    """A játék összes naplója (a játék eltávolításakor)."""

    folder = game_log_dir(game)

    if not folder.is_dir():
        return

    try:
        shutil.rmtree(folder)
    except OSError as error:
        logger.warning("A játék naplóinak törlése nem sikerült: %s", error)


def move_game_logs(old_game: dict, new_game: dict) -> None:
    """Átnevezéskor a naplómappa is a játék új nevét követi."""

    old_dir, new_dir = game_log_dir(old_game), game_log_dir(new_game)

    if old_dir == new_dir or not old_dir.is_dir() or new_dir.exists():
        return

    try:
        old_dir.rename(new_dir)
    except OSError as error:
        logger.warning("A játék naplómappájának átnevezése nem sikerült: %s", error)


def logs_size(game: dict) -> int:
    return sum(log.path.stat().st_size for log in list_logs(game) if log.path.exists())
