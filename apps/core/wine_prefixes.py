"""
Retro Game Launcher - a meglévő Wine-prefixek kezelése

A prefixek a WINE_PREFIXES_DIR alatt vannak, játékonként egy (a mappa neve a játék
"slug"-ja). Ez a modul felsorolja őket, megmondja a tulajdonságaikat (játék,
architektúra, méret), és a szokásos műveleteket végzi rajtuk: winecfg, regedit,
winetricks, folyamatok leállítása, Windows-verzió átállítása, törlés.

A felület az apps/ui/wine_prefix_page.py-ban van.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from apps.core.game_store import display_name, load_games, save_games
from apps.core.logger import get_logger
from apps.core import umu
from apps.core.wine_settings import (
    PREFIX_KEY,
    WINE_PREFIXES_DIR,
    _set_windows_version,
    uses_umu,
    wine_extra_env,
    wine_launcher,
    wine_prefix_path,
)


logger = get_logger(__name__)


# A winecfg "Windows version" legördülőjében szereplő szokásos értékek.
WINDOWS_VERSIONS = [
    ("win95", "Windows 95"),
    ("win98", "Windows 98"),
    ("winme", "Windows ME"),
    ("win2k", "Windows 2000"),
    ("winxp", "Windows XP"),
    ("winxp64", "Windows XP (64 bit)"),
    ("win7", "Windows 7"),
    ("win10", "Windows 10"),
]


class PrefixError(Exception):
    pass


@dataclass
class PrefixInfo:
    path: Path
    game: dict | None = None
    arch: str = "?"           # "win32" / "win64" / "?" (még nincs inicializálva)
    initialized: bool = False
    size_bytes: int | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def game_name(self) -> str:
        return display_name(self.game) if self.game else ""


def _read_arch(prefix: Path) -> str:
    """A prefix architektúrája a system.reg első soraiból ("#arch=win64")."""

    try:
        with open(prefix / "system.reg", encoding="utf-8", errors="replace") as registry:
            for _ in range(8):
                line = registry.readline()

                if line.startswith("#arch="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass

    return "?"


def list_prefixes() -> list[PrefixInfo]:
    """A WINE_PREFIXES_DIR alatti prefixek, a hozzájuk tartozó játékkal (ha van)."""

    if not WINE_PREFIXES_DIR.is_dir():
        return []

    games_by_prefix: dict[str, dict] = {}

    try:
        for game in load_games():
            if str(game.get("type", "")).lower() == "wine":
                games_by_prefix.setdefault(wine_prefix_path(game).name, game)
    except Exception as error:  # a lista betöltési hibája ne vigye el a prefixlistát
        logger.warning("A játéklista nem olvasható a prefixekhez: %s", error)

    prefixes = []

    for entry in sorted(WINE_PREFIXES_DIR.iterdir(), key=lambda item: item.name.lower()):
        if not entry.is_dir():
            continue

        info = PrefixInfo(
            path=entry,
            game=games_by_prefix.get(entry.name),
            arch=_read_arch(entry),
            initialized=(entry / "system.reg").is_file(),
        )

        if not info.initialized:
            info.notes.append("nincs inicializálva")
        elif umu.is_proton_prefix(entry):
            info.notes.append("Proton (umu)")

        if info.game is None:
            info.notes.append("nincs hozzá játék")

        prefixes.append(info)

    return prefixes


def prefix_size(prefix: Path) -> int:
    """A prefix mérete bájtban (szimbolikus linkeket nem követ: a dosdevices ne vigyen ki a lemezre)."""

    total = 0

    for root, _dirs, files in os.walk(prefix, followlinks=False):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                continue

    return total


def prefix_env(info: PrefixInfo) -> dict:
    """A prefix környezete; ha van hozzá játék, annak runnerével / extra változóival."""

    env = os.environ.copy()
    env["WINEPREFIX"] = str(info.path)

    if info.game is not None:
        env.update(wine_extra_env(info.game))
    elif umu.is_proton_prefix(info.path):
        env["GAMEID"] = umu.DEFAULT_GAME_ID
        proton_bin = umu.proton_bin()

        if proton_bin is not None:
            env["PATH"] = f"{proton_bin}{os.pathsep}{env.get('PATH', '')}"

    if is_umu_prefix(info):
        # A kézzel megnyitott eszköz ne várja meg, hogy a prefixben futó játék kilépjen.
        env["PROTON_VERB"] = "runinprefix"

    return env


def is_umu_prefix(info: PrefixInfo) -> bool:
    """A prefix umu-val (Proton) fut: a játék szerint, vagy ha nincs játék, a prefix alapján."""

    if info.game is not None:
        return uses_umu(info.game)

    return umu.is_proton_prefix(info.path)


def _launcher(info: PrefixInfo) -> list[str]:
    if info.game is not None:
        return wine_launcher(info.game)

    return [umu.umu_binary() or "umu-run"] if umu.is_proton_prefix(info.path) else ["wine"]


def _spawn(command: list[str], info: PrefixInfo) -> None:
    if not info.initialized:
        raise PrefixError(
            "A prefix még nincs inicializálva (nincs system.reg). Indítsd el a játékot vagy a "
            "telepítőt, hogy létrejöjjön."
        )

    try:
        subprocess.Popen(command, env=prefix_env(info), cwd=str(info.path))
    except OSError as error:
        raise PrefixError(f"A(z) {command[0]} nem indítható (a Wine telepítve van?): {error}") from error


def open_winecfg(info: PrefixInfo) -> None:
    _spawn([*_launcher(info), "winecfg"], info)


def open_regedit(info: PrefixInfo) -> None:
    _spawn([*_launcher(info), "regedit"], info)


def open_winetricks(info: PrefixInfo) -> None:
    # umu alatt a Proton saját winetricks-e fut (a protonfixes mappájából).
    if is_umu_prefix(info):
        _spawn([*_launcher(info), "winetricks", "--gui"], info)
        return

    if shutil.which("winetricks") is None:
        raise PrefixError("A winetricks nincs telepítve (sudo apt install winetricks).")

    _spawn(["winetricks", "--gui"], info)


def kill_processes(info: PrefixInfo) -> None:
    """Leállítja a prefix Wine-folyamatait (wineserver -k)."""

    try:
        subprocess.run(
            ["wineserver", "-k"],
            env=prefix_env(info),
            check=False,
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PrefixError(f"A Wine-folyamatok leállítása nem sikerült: {error}") from error


def set_windows_version(info: PrefixInfo, windows_version: str) -> None:
    """A prefix Windows-verziója (winecfg -v); a prefix 64/32 bites típusa nem változik."""

    if not info.initialized:
        raise PrefixError("A prefix még nincs inicializálva.")

    if windows_version not in dict(WINDOWS_VERSIONS):
        raise PrefixError(f"Ismeretlen Windows-verzió: {windows_version}")

    _set_windows_version(prefix_env(info), windows_version, _launcher(info))


def is_inside_prefixes_dir(path: Path) -> bool:
    try:
        path.resolve().relative_to(WINE_PREFIXES_DIR.resolve())
    except (ValueError, OSError):
        return False

    return path.resolve() != WINE_PREFIXES_DIR.resolve()


def _slug_prefix_name(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in name.strip().lower()).strip("-_")


def _rewrite_paths(value, old: str, new: str):
    """A játékbejegyzés szövegeiben az `old` mappa alatti útvonalakat `new` alá írja át."""

    if isinstance(value, str):
        if value == old or value.startswith(old + os.sep):
            return new + value[len(old):]

        return value

    if isinstance(value, list):
        return [_rewrite_paths(item, old, new) for item in value]

    if isinstance(value, dict):
        return {key: _rewrite_paths(item, old, new) for key, item in value.items()}

    return value


def rename_prefix(info: PrefixInfo, new_name: str) -> str:
    """
    Átnevezi a prefix mappáját, és a hozzá tartozó játék bejegyzését vele együtt javítja:
    a prefixen belüli útvonalak (indítófájl stb.) az új mappára mutatnak, a játék a PREFIX_KEY
    alapján az új mappát használja. A játék többi adata (mentések, naplók, lemezek) nem változik.
    Visszaadja az új mappanevet.
    """

    if info.game is None:
        raise PrefixError("Csak olyan prefix nevezhető át, amelyhez tartozik játék.")

    if not is_inside_prefixes_dir(info.path):
        raise PrefixError("A mappa nem a Wine-prefixek mappájában van.")

    name = _slug_prefix_name(new_name)

    if not name:
        raise PrefixError("Adj meg egy nevet (betűk, számok, kötőjel).")

    if name == info.path.name:
        return name

    target = WINE_PREFIXES_DIR / name

    if target.exists():
        raise PrefixError(f"Már van \"{name}\" nevű prefix.")

    # Futó Wine-folyamat mellett nem szabad mozgatni a mappát.
    try:
        kill_processes(info)
    except PrefixError:
        pass

    games = load_games()
    index = next(
        (i for i, game in enumerate(games)
         if str(game.get("type", "")).lower() == "wine" and wine_prefix_path(game) == info.path),
        None,
    )

    if index is None:
        raise PrefixError("A prefixhez tartozó játék nem található a listában.")

    try:
        info.path.rename(target)
    except OSError as error:
        raise PrefixError(f"Az átnevezés nem sikerült: {error}") from error

    updated = _rewrite_paths(games[index], str(info.path), str(target))
    updated[PREFIX_KEY] = name
    games[index] = updated

    try:
        save_games(games)
    except OSError as error:
        target.rename(info.path)  # ne maradjon a mappa és a játék bejegyzése eltérő állapotban
        raise PrefixError(f"A játéklista mentése nem sikerült: {error}") from error

    logger.info("Wine-prefix átnevezve: %s -> %s", info.path.name, name)
    return name


def delete_prefix(info: PrefixInfo) -> None:
    """
    Törli a prefixet (a játék telepített fájljaival, mentéseivel és a beállításaival együtt).
    A játék bejegyzése megmarad: következő indításkor a launcher újra létrehozza a prefixet.
    A szimbolikus linkeket (dosdevices: lemezek, külső meghajtók) nem követi.
    """

    if not is_inside_prefixes_dir(info.path):
        raise PrefixError("A mappa nem a Wine-prefixek mappájában van, nem törlöm.")

    # Futó Wine-folyamatok nélkül törlünk, különben a wineserver újra létrehozná a fájlokat.
    try:
        kill_processes(info)
    except PrefixError:
        pass

    try:
        shutil.rmtree(info.path)
    except OSError as error:
        raise PrefixError(f"A prefix törlése nem sikerült: {error}") from error

    logger.info("Wine-prefix törölve: %s", info.path)
