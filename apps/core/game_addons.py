"""
Retro Game Launcher - kiegészítők (javítócsomagok, modok) az alapjáték után

A profil "addons" kulcsa (apps/core/wine_profiles.py) sorolja fel, mit kell az
alapjáték után ugyanabba a prefixbe telepíteni (pl. Worms 2 -> Worms2 Plus). A
telepítő fájlját a játék telepítőjének (ISO-jának) mappájában keressük, a profil
fájlnévmintája alapján; ha nincs ott, a felhasználó tallózza be.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Addon:
    label: str
    pattern: str
    description: str = ""


def addons_for(settings: dict | None) -> list[Addon]:
    result = []

    for entry in (settings or {}).get("addons") or []:
        if isinstance(entry, dict) and entry.get("label") and entry.get("pattern"):
            result.append(
                Addon(str(entry["label"]), str(entry["pattern"]), str(entry.get("description") or ""))
            )

    return result


def search_dirs(game: dict, installer_path: str | None) -> list[Path]:
    """A telepítő (ISO) és a játék lemezképeinek mappái, ismétlés nélkül."""

    paths = [installer_path, game.get("iso_path"), *(game.get("iso_paths") or [])]
    dirs: list[Path] = []

    for path in paths:
        if not path:
            continue

        folder = Path(str(path)).expanduser().parent

        if folder.is_dir() and folder not in dirs:
            dirs.append(folder)

    return dirs


def find_addon_file(addon: Addon, dirs: list[Path]) -> Path | None:
    """A mintának megfelelő fájl (kis-nagybetűtől függetlenül); több találatnál a legújabb nevű."""

    pattern = addon.pattern.lower()

    for folder in dirs:
        try:
            matches = [
                child for child in folder.iterdir()
                if child.is_file() and fnmatch.fnmatch(child.name.lower(), pattern)
            ]
        except OSError:
            continue

        if matches:
            # Név szerint a legnagyobb verziószám (pl. Worms2_Plus_1.7.1.exe > _1.6.exe).
            return sorted(matches, key=lambda path: path.name.lower())[-1]

    return None
