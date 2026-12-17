"""
Retro Game Launcher - cnc-ddraw (DirectDraw-csere) a régi 2D-s játékokhoz

A cnc-ddraw (https://github.com/FunkyFr3sh/cnc-ddraw, MIT licenc) egy ddraw.dll,
ami a játék DirectDraw-képét OpenGL-lel / Direct3D-vel a teljes képernyőre
skálázza (képarány megtartva). Waylanden ez kell a régi, 640x400-640x480-as
játékokhoz: az XWayland nem vált felbontást, így cnc-ddraw nélkül a kép a
sarokba kerülne. A gamescope-pal szemben a launcher felbontás-beállításától
függetlenül mindig kitölti a képernyőt.

Amelyik profil kéri ("cnc_ddraw": True, vagy egy szótár a ddraw.ini [ddraw]
kulcsaival), annál:
  - a prefix előkészítésekor a launcher letölti a csomagot a gyorsítótárba
    (~/.cache/retro-game-launcher/cnc-ddraw/<verzió>/);
  - indításkor a ddraw.dll, a ddraw.ini és a Shaders mappa a játék .exe-je mellé
    kerül (ha még nincs ott), és a Wine a natív ddraw.dll-t tölti be (ddraw=n,b).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from apps.core.logger import get_logger


logger = get_logger(__name__)

VERSION = "7.1.0.0"
URL = f"https://github.com/FunkyFr3sh/cnc-ddraw/releases/download/v{VERSION}/cnc-ddraw.zip"
SHA256 = "0b13ab89a64c9918189b1dadd449ef6ed3cb3b7b19cabd96d8adbd95505bb908"
CACHE_DIR = Path.home() / ".cache" / "retro-game-launcher" / "cnc-ddraw" / VERSION

# Teljes képernyő az asztal felbontásában (width/height=0, nincs felbontásváltás),
# képarány megtartva. A keret nélküli ablakos mód (windowed=true) KDE Waylanden
# visszaugrott kis ablakra (2026-11-19). A savesettings=0 miatt a cnc-ddraw nem
# írja felül a launcher beállításait.
DEFAULT_INI = {
    "fullscreen": "true",
    "windowed": "false",
    "maintas": "true",
    "boxing": "false",
    "adjmouse": "true",
    "renderer": "auto",
    "savesettings": "0",
}


class CncDdrawError(Exception):
    pass


def enabled(settings: dict) -> bool:
    return bool(settings.get("cnc_ddraw"))


def ini_values(settings: dict) -> dict[str, str]:
    values = dict(DEFAULT_INI)

    # Gamescope-on belül a valódi teljes képernyő felbontást váltana, a gamescope belső
    # képernyője viszont rögzített (pl. 800x600), így a kép a sarokba kerülne (Time
    # Commando a DCCD002 menüjéből, 2026-11-20). Ott a keret nélküli mód a jó: a gamescope
    # teljes képére skáláz (a KDE-s visszaugrás gamescope-on belül nem jön elő).
    from apps.core.display_session import gamescope_enabled

    if gamescope_enabled(settings):
        values["windowed"] = "true"

    custom = settings.get("cnc_ddraw")

    if isinstance(custom, dict):
        values.update({str(key): str(value) for key, value in custom.items()})

    return values


def is_cached() -> bool:
    return (CACHE_DIR / "ddraw.dll").is_file() and (CACHE_DIR / "ddraw.ini").is_file()


def download(output: Callable[[str], None] | None = None) -> Path:
    """Letölti és kicsomagolja a cnc-ddraw-t a gyorsítótárba (ha még nincs ott)."""

    if is_cached():
        return CACHE_DIR

    CACHE_DIR.parent.mkdir(parents=True, exist_ok=True)
    archive = CACHE_DIR.parent / f"cnc-ddraw-{VERSION}.zip.part"

    if output:
        output(f"[cnc-ddraw letöltése: {URL}]")

    request = urllib.request.Request(URL, headers={"User-Agent": "retro-game-launcher"})

    try:
        with urllib.request.urlopen(request, timeout=30) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out, 1024 * 1024)

        digest = hashlib.sha256(archive.read_bytes()).hexdigest()

        if digest != SHA256:
            raise CncDdrawError(
                f"A letöltött cnc-ddraw ellenőrzőösszege nem egyezik ({digest}), nem használom."
            )

        staging = CACHE_DIR.with_name(CACHE_DIR.name + ".tmp")
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)

        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                name = member.filename

                # Csak a futáshoz kellő fájlok (a Windowsos beállítóprogram nem).
                if name in ("ddraw.dll", "ddraw.ini") or name.startswith("Shaders/"):
                    target = (staging / name).resolve()

                    if not target.is_relative_to(staging.resolve()):
                        continue

                    if member.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(bundle.read(member))

        shutil.rmtree(CACHE_DIR, ignore_errors=True)
        staging.replace(CACHE_DIR)
    except (OSError, zipfile.BadZipFile) as error:
        raise CncDdrawError(f"A cnc-ddraw letöltése nem sikerült: {error}") from error
    finally:
        archive.unlink(missing_ok=True)

    logger.info("cnc-ddraw %s letöltve: %s", VERSION, CACHE_DIR)
    return CACHE_DIR


def _write_ini(template: Path, target: Path, values: dict[str, str]) -> None:
    """A minta ddraw.ini [ddraw] szakaszának kulcsait lecseréli (a játékonkénti szakaszok maradnak)."""

    lines = template.read_text(encoding="utf-8", errors="replace").splitlines()
    remaining = dict(values)
    section = ""
    result: list[str] = []

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("[") and stripped.endswith("]"):
            if section == "ddraw":
                result.extend(f"{key}={value}" for key, value in remaining.items())
                remaining = {}

            section = stripped[1:-1].strip().lower()
        elif section == "ddraw" and "=" in stripped and not stripped.startswith(";"):
            key = stripped.split("=", 1)[0].strip()

            if key in remaining:
                result.append(f"{key}={remaining.pop(key)}")
                continue

        result.append(line)

    result.extend(f"{key}={value}" for key, value in remaining.items())
    target.write_text("\n".join(result) + "\n", encoding="utf-8")


def _update_ini(path: Path, values: dict[str, str]) -> None:
    """A meglévő ddraw.ini [ddraw] szakaszának értékeit a kívántakra állítja (ha eltérnek)."""

    try:
        before = path.read_text(encoding="utf-8", errors="replace")
        _write_ini(path, path, values)

        if path.read_text(encoding="utf-8", errors="replace") != before:
            logger.info("A cnc-ddraw beállítása frissítve: %s", path)
    except OSError as error:
        logger.warning("A ddraw.ini nem frissíthető (%s): %s", path, error)


def install_into(game_dir: Path, settings: dict) -> None:
    """A cnc-ddraw fájljait a játék mappájába másolja (a gyorsítótárból, szükség esetén letöltve)."""

    source = download()

    shutil.copy2(source / "ddraw.dll", game_dir / "ddraw.dll")
    _write_ini(source / "ddraw.ini", game_dir / "ddraw.ini", ini_values(settings))

    if (source / "Shaders").is_dir():
        shutil.copytree(source / "Shaders", game_dir / "Shaders", dirs_exist_ok=True)

    logger.info("cnc-ddraw a játék mappájába másolva: %s", game_dir)


def disc_paths(game: dict) -> list[str]:
    """
    A lemezen azok a mappák (a lemez gyökeréhez képest), ahová a profil szerint
    cnc-ddraw kell, pl. egy demólemez egyes demóinál (a profil "cnc_ddraw_paths"
    kulcsa; a "settings" mellett van, így a régebben felvett játékra is érvényes).
    """

    from apps.core.wine_profiles import PROFILES

    profile_id = (game.get("wine_settings") or {}).get("profile") or ""
    return [str(path) for path in (PROFILES.get(profile_id) or {}).get("cnc_ddraw_paths") or []]


def wanted(game: dict) -> bool:
    return enabled(game.get("wine_settings") or {}) or bool(disc_paths(game))


def _ensure_in(folder: Path, settings: dict) -> None:
    if (folder / "ddraw.dll").is_file() and (folder / "ddraw.ini").is_file():
        # A beállítás változhatott (pl. gamescope be/ki): a ddraw.ini igazítása.
        _update_ini(folder / "ddraw.ini", ini_values(settings))
        return

    # Írható réteg nélkül felcsatolt lemezen a mappa csak olvasható.
    if not os.access(folder, os.W_OK):
        logger.warning("A cnc-ddraw kimarad, a mappa nem írható: %s", folder)
        return

    install_into(folder, settings)


def ensure_for_game(game: dict, executable_path: str, disc_root: Path | None = None) -> None:
    """
    Indítás előtt: ha a profil kéri, és még nincs ott, bemásolja a cnc-ddraw-t a játék
    mappájába, illetve a lemez profilban megadott mappáiba (az írható rétegbe).
    """

    settings = game.get("wine_settings") or {}

    if enabled(settings):
        _ensure_in(Path(executable_path).parent, settings)

    if disc_root is None:
        return

    for relative in disc_paths(game):
        # A mappa kis-nagybetűtől függetlenül (a lemezen nagybetűs lehet).
        folder = _resolve_folder(Path(disc_root), relative)

        if folder is None:
            logger.warning("A cnc-ddraw mappája nincs a lemezen: %s", relative)
            continue

        _ensure_in(folder, settings)


def _resolve_folder(root: Path, relative: str) -> Path | None:
    current = root

    for part in (part for part in relative.replace("\\", "/").split("/") if part):
        try:
            current = next(child for child in current.iterdir() if child.is_dir() and child.name.lower() == part.lower())
        except (StopIteration, OSError):
            return None

    return current
