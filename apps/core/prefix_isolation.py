"""
Retro Game Launcher - a Wine-prefix elszigetelése a saját mappáidtól

A Wine a prefix felhasználói mappáit (Dokumentumok, Asztal, Letöltések, Zene, Képek,
Videók, Sablonok) alapból szimbolikus linkkel a valódi saját mappáidra köti. Emiatt
a játékok beállításai és mentései (pl. Documents/My Games/Crysis) a ~/Dokumentumok
alá kerülnek, a prefix törlése után ott maradnak (egy újratelepítés a régit kapja),
és a telepítők a valódi asztalodra is tehetnek parancsikont.

Elszigetelve ezek a mappák a prefixen belüli, valódi mappák: minden a prefixben marad.
"""

from __future__ import annotations

import getpass
import shutil
from pathlib import Path

from apps.core.logger import get_logger


logger = get_logger(__name__)

# A drive_c/users/<név> alatti mappák, amiket a Wine a saját mappáidra köt.
USER_FOLDERS = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos", "Templates")

# A Wine a prefix frissítésekor (pl. másik Wine-verzió) egy ÜRES felhasználói mappát
# újra linkre cserélne; ez a jelzőfájl megakadályozza, és jelöli az elszigetelést.
MARKER_NAME = ".retro-game-launcher-isolated"


def user_dir(prefix: Path) -> Path | None:
    users = Path(prefix) / "drive_c" / "users"
    candidate = users / getpass.getuser()

    if candidate.is_dir():
        return candidate

    try:
        others = [d for d in sorted(users.iterdir()) if d.is_dir() and d.name.lower() != "public"]
    except OSError:
        return None

    return others[0] if others else None


def linked_folders(prefix: Path) -> dict[str, Path]:
    """A prefixen kívülre mutató felhasználói mappák: {mappanév: a link célja}."""

    folder = user_dir(prefix)

    if folder is None:
        return {}

    root = Path(prefix).resolve()
    links: dict[str, Path] = {}

    for name in USER_FOLDERS:
        path = folder / name

        if not path.is_symlink():
            continue

        target = path.resolve()

        if not target.is_relative_to(root):
            links[name] = target

    return links


def is_isolated(prefix: Path) -> bool:
    return user_dir(prefix) is not None and not linked_folders(prefix)


def _copy_into(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def isolate_prefix(prefix: Path, migrate_paths: list[str] | tuple[str, ...] = ()) -> list[str]:
    """
    A prefixen kívülre mutató felhasználói mappák linkjét valódi mappára cseréli.

    `migrate_paths`: a felhasználói mappához viszonyított útvonalak (pl. a profil
    keep_paths-a: "Documents/My Games/Crysis/game.cfg"), amiket a link céljából
    átmásol az új mappába, hogy egy meglévő játék beállításai ne vesszenek el.
    A valódi saját mappáidból semmi nem törlődik. Visszatérés: az elszigetelt mappák.
    """

    folder = user_dir(prefix)

    if folder is None:
        return []

    isolated: list[str] = []

    for name, target in linked_folders(prefix).items():
        path = folder / name

        try:
            path.unlink()
            path.mkdir()
            (path / MARKER_NAME).write_text(
                "A Retro Game Launcher elszigetelte ezt a mappát (nem a saját mappádra mutat).\n",
                encoding="utf-8",
            )
        except OSError as error:
            logger.warning("A(z) %s mappa elszigetelése nem sikerült: %s", path, error)
            continue

        isolated.append(name)

        for relative in migrate_paths:
            parts = Path(str(relative).replace("\\", "/").strip("/")).parts

            if len(parts) < 2 or parts[0].lower() != name.lower():
                continue

            source = target.joinpath(*parts[1:])

            if not source.exists():
                continue

            try:
                _copy_into(source, path.joinpath(*parts[1:]))
            except OSError as error:
                logger.warning("Az átmásolás nem sikerült (%s): %s", source, error)

    if isolated:
        logger.info("Elszigetelt prefix-mappák (%s): %s", prefix, ", ".join(isolated))

    return isolated
