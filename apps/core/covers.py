"""
Retro Game Launcher - a programmal együtt szállított borító- és ikonképek

A cover/ (játékonként egy mappa: cover/<Játék neve>/) és az icons/ mappa a
program része: a .deb-csomagba is bekerül (/usr/share/<csomag>/cover), így egy
üres játéklistával telepített programban is megvan az ismert játékok képe, nem
kell külön letölteni vagy tallózni.

Egy játék képe, ebben a sorrendben:
  1. a játék saját icon_path-ja, ha a fájl létezik;
  2. ha az icon_path egy másik példány cover/ vagy icons/ mappájára mutat
     (pl. fejlesztői játéklista a telepített programban), ennek a programnak
     ugyanott lévő képe;
  3. a Wine-profil "cover" kulcsa (a program mappájához viszonyított útvonal);
  4. a cover/<a játék neve>/ mappa képe (a "cover" nevű előnyben), vagy az
     icons/<a játék neve>.<kiterjesztés> fájl;
  5. DOS-os (DOSBox) játéknál az általános DOS-ikon (icons/MS-DOS-logo.png).
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from apps.core.logger import get_logger


logger = get_logger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COVER_DIR = PROJECT_ROOT / "cover"
ICONS_DIR = PROJECT_ROOT / "icons"
BUNDLED_DIRS = (COVER_DIR, ICONS_DIR)

# A DOS-os játékok alapértelmezett ikonja, ha nincs saját képük.
DOS_DEFAULT_ICON = ICONS_DIR / "MS-DOS-logo.png"

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".svg", ".ico", ".bmp", ".webp"}


def _key(text: str) -> str:
    """Összehasonlító kulcs: kisbetűs, csak betűk és számok ("Duke Nukem 3D" -> "dukenukem3d")."""

    return re.sub(r"[^0-9a-z]", "", str(text).lower())


def _images(folder: Path) -> list[Path]:
    try:
        return sorted(
            (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
            key=lambda path: path.name.lower(),
        )
    except OSError:
        return []


def _relocated(icon_path: str) -> Path | None:
    """Egy másik példány cover/ vagy icons/ mappájára mutató útvonal ennek a programnak a képére."""

    parts = Path(icon_path).parts

    for folder in BUNDLED_DIRS:
        if folder.name in parts:
            index = len(parts) - 1 - parts[::-1].index(folder.name)
            candidate = folder.joinpath(*parts[index + 1:])

            if candidate.is_file():
                return candidate

    return None


def _by_name(name: str) -> Path | None:
    key = _key(name)

    if not key:
        return None

    try:
        folders = [path for path in COVER_DIR.iterdir() if path.is_dir()]
    except OSError:
        folders = []

    for folder in folders:
        if _key(folder.name) == key:
            images = _images(folder)
            preferred = [path for path in images if "cover" in path.stem.lower()]

            if preferred or images:
                return (preferred or images)[0]

    for path in _images(ICONS_DIR):
        if _key(path.stem) == key:
            return path

    return None


def bundled_cover(game: dict) -> Path | None:
    """A programmal szállított kép a játékhoz (profil, majd név alapján), ha van."""

    from apps.core.wine_profiles import PROFILES

    profile_id = (game.get("wine_settings") or {}).get("profile")
    relative = (PROFILES.get(profile_id or "") or {}).get("cover")

    if relative:
        candidate = PROJECT_ROOT / relative

        if candidate.is_file():
            return candidate

    # A demó a teljes verzió képét kapja ("Shadow Warrior" demó -> cover/Shadow Warrior).
    return _by_name(str(game.get("name", "")))


def effective_icon(game: dict) -> str:
    """A játékhoz megjelenítendő kép útvonala, vagy üres szöveg (ilyenkor monogram)."""

    icon_path = str(game.get("icon_path", "") or "").strip()

    if icon_path:
        if Path(icon_path).is_file():
            return icon_path

        relocated = _relocated(icon_path)

        if relocated is not None:
            return str(relocated)

    found = bundled_cover(game)

    if found is None and str(game.get("type", "")).lower() == "dosbox" and DOS_DEFAULT_ICON.is_file():
        found = DOS_DEFAULT_ICON

    return str(found) if found is not None else ""


def can_adopt() -> bool:
    """Igaz, ha a program a saját mappájába menthet képet (fejlesztői példány, nem a .deb)."""

    from apps.channel import CHANNEL, CHANNEL_DEV

    return CHANNEL == CHANNEL_DEV and os.access(PROJECT_ROOT, os.W_OK)


def is_bundled(path: str | Path) -> bool:
    resolved = Path(path).resolve()
    return any(resolved.is_relative_to(folder.resolve()) for folder in BUNDLED_DIRS)


def adopt_image(path: str | Path, game_name: str) -> Path:
    """
    Bemásolja a képet a program cover/<játék neve>/ mappájába (ha még nincs a program
    mappáiban), és visszaadja az új útvonalát. Így a kép a következő .deb-be is bekerül.
    """

    source = Path(path)

    if is_bundled(source) or not can_adopt():
        return source

    folder_name = re.sub(r'[\\/:*?"<>|]', "", str(game_name)).strip() or "Egyéb"
    target_dir = COVER_DIR / folder_name
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / source.name

    if not target.exists():
        shutil.copy2(source, target)
        logger.info("Borítókép a programba másolva: %s", target)

    return target
