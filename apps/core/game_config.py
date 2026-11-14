"""
Retro Game Launcher - a játék beállítófájljainak értékei a profil szerint

A Wine-profil `config_values` kulcsa a játék saját beállítófájljaiba ír értékeket,
minden indítás előtt. Pl. a Crysis-nál a felbontás a kijelző natív felbontása, mert
Waylandon a Wine nem vált felbontást, csak skáláz, és az egér nem követi a skálázást:

    "config_values": {
        "Documents/My Games/Crysis/game.cfg": {
            "r_Width": "{screen_width}",
            "r_Height": "{screen_height}",
        },
    }

Az útvonal (mint a keep_paths-nál) a prefix felhasználói mappájához viszonyít, a
"C:/" előtagú a drive_c-hez. A fájl "kulcs = érték" soros (Crysis / CryEngine cvar):
a meglévő sort átírja, a hiányzót hozzáfűzi, a nem létező fájlt létrehozza.
"""

from __future__ import annotations

import re
from pathlib import Path

from apps.core.logger import get_logger
from apps.core.prefix_isolation import user_dir
from apps.core.wine_profiles import settings_for_profile
from apps.core.wine_settings import _screen_size, wine_prefix_path


logger = get_logger(__name__)

DRIVE_PREFIX = "C:/"


def config_values_for(game: dict) -> dict:
    """
    A profil config_values-a, a játék saját értékeivel felülírva. A profilé az alap,
    hogy egy profil-javítás (pl. új kulcs) a korábban felvett játékokra is érvényes legyen.
    """

    settings = game.get("wine_settings") or {}
    merged: dict[str, dict] = {}

    if settings.get("profile"):
        for path, values in (settings_for_profile(settings["profile"]).get("config_values") or {}).items():
            merged[path] = dict(values)

    for path, values in (settings.get("config_values") or {}).items():
        merged.setdefault(path, {}).update(values or {})

    return merged


def _target_path(prefix: Path, relative: str) -> Path | None:
    text = str(relative).strip().replace("\\", "/").strip("/")

    if text.upper().startswith(DRIVE_PREFIX):
        root = prefix / "drive_c"
        text = text[len(DRIVE_PREFIX):].lstrip("/")
    else:
        root = user_dir(prefix)

        if root is None:
            return None

    target = (root / text).resolve()
    return target if target.is_relative_to(Path(prefix).resolve()) else None


def _fill(value: object, placeholders: dict[str, str]) -> str:
    text = str(value)

    for name, replacement in placeholders.items():
        text = text.replace("{" + name + "}", replacement)

    return text


def set_values(path: Path, values: dict[str, str]) -> bool:
    """A "kulcs = érték" sorok beállítása; igaz, ha a fájl változott."""

    try:
        original = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    except OSError as error:
        logger.warning("A beállítófájl nem olvasható (%s): %s", path, error)
        return False

    lines = original.splitlines()
    remaining = dict(values)

    for index, line in enumerate(lines):
        for key in list(remaining):
            if re.match(rf"^\s*{re.escape(key)}\s*=", line, flags=re.IGNORECASE):
                lines[index] = f"{key} = {remaining.pop(key)}"
                break

    lines.extend(f"{key} = {value}" for key, value in remaining.items())
    updated = "\n".join(lines) + "\n"

    if updated == original:
        return False

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(updated, encoding="utf-8")
    except OSError as error:
        logger.warning("A beállítófájl nem írható (%s): %s", path, error)
        return False

    return True


def apply_config_values(game: dict) -> int:
    """Indítás előtt beírja a profil értékeit; visszatérés: a módosított fájlok száma."""

    entries = config_values_for(game)

    if not entries:
        return 0

    prefix = wine_prefix_path(game)
    width, height = _screen_size()
    placeholders = {"screen_width": str(width), "screen_height": str(height)}
    changed = 0

    for relative, values in entries.items():
        target = _target_path(prefix, relative)

        if target is None or not isinstance(values, dict):
            continue

        if set_values(target, {str(k): _fill(v, placeholders) for k, v in values.items()}):
            changed += 1
            logger.info("Beállítófájl frissítve a profil szerint: %s", target)

    return changed
