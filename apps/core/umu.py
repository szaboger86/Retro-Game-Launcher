"""
Retro Game Launcher - Windows-os játékok indítása umu-launcherrel (UMU-Proton)

A umu (https://github.com/Open-Wine-Components/umu-launcher) a Steam Protonját és a
Steam Linux Runtime-ot teszi elérhetővé Steam nélkül. A launcher ezzel a Steam mintáját
követi (docs/STEAM_MINTA_TERV.md): a Wine-verziót, a DXVK-t és a játékonkénti javításokat
(protonfixes) a Proton hozza, így a játékokhoz többnyire nem kell külön profil.

- A Protont a umu tölti le és frissíti (~/.local/share/Steam/compatibilitytools.d).
- A játék azonosítója (GAMEID) a Proton umu-database.csv-jéből jön (indítófájl vagy cím
  alapján); a protonfixes ez alapján alkalmazza a játék javításait. Ha nincs találat,
  "umu-default" (javítás nélkül, sima Proton).
- A prefixet a umu hozza létre (`umu-run ""`), a prefix gyökerében "pfx" link mutat önmagára.

A umu opcionális (2026-12-16 óta): az új játékok Wine-nal (rendszer-Wine / ~/Games/runners)
futnak, a umu-t a "umu": True kéri. A már Protonnal létrehozott prefixek umu-val futnak tovább.
"""

from __future__ import annotations

import csv
import os
import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path

from apps.core.logger import get_logger


logger = get_logger(__name__)

DEFAULT_GAME_ID = "umu-default"

_DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
STEAM_COMPAT_DIR = _DATA_HOME / "Steam" / "compatibilitytools.d"
# Az újabb umu-k a "UMU-Latest" Protont ide teszik.
UMU_COMPAT_DIR = _DATA_HOME / "umu" / "compatibilitytools"

# A umu-run indítása előtt kiírt tipp, ha a csomag beépített pyzstd-je nem a rendszer
# Pythonjához készült (Debian 13, python3-umu-launcher 1.4.4-1; 2026-12-15).
PYZSTD_HINT = (
    "Ismert hiba (Debian, python3-umu-launcher 1.4.4): a csomagba épített pyzstd Python 3.11-re "
    "készült. Megoldás: sudo apt install python3-pyzstd, majd\n"
    "sudo mv /usr/lib/python3/dist-packages/umu/_vendor/pyzstd "
    "/usr/lib/python3/dist-packages/umu/_vendor/pyzstd.off"
)

INSTALL_HINT = (
    "A umu-launcher nincs telepítve. Letöltés (Debian/Ubuntu .deb): "
    "https://github.com/Open-Wine-Components/umu-launcher/releases"
)

# Ezeket a Proton magától hozza, a winetricks-szel feltelepítve csak elrontanák.
PROTON_BUILTIN_VERBS = {"dxvk", "vkd3d", "d3dx12"}


def umu_binary() -> str | None:
    return shutil.which("umu-run")


@lru_cache(maxsize=1)
def _check() -> tuple[bool, str]:
    """(működik-e, hibaüzenet). A --version a umu összes moduljét betölti (pyzstd is)."""

    binary = umu_binary()

    if binary is None:
        return False, INSTALL_HINT

    try:
        result = subprocess.run(
            [binary, "--version"], capture_output=True, text=True, timeout=30, errors="replace"
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, f"A umu-run nem indítható: {error}"

    if result.returncode == 0:
        logger.info("umu elérhető: %s", result.stdout.strip())
        return True, ""

    output = (result.stderr or result.stdout).strip().splitlines()
    detail = "\n".join(output[-4:])
    hint = f"\n\n{PYZSTD_HINT}" if "zstd" in detail.lower() else ""
    logger.warning("A umu-run hibával állt le (%s): %s", result.returncode, detail)
    return False, f"A umu-run hibával állt le:\n{detail}{hint}"


def available() -> bool:
    """Igaz, ha a umu-run telepítve van és el is indul."""

    return _check()[0]


def unavailable_reason() -> str:
    return _check()[1]


def reset_cache() -> None:
    """A umu telepítése / javítása után újraellenőrzéshez (pl. a varázslóból)."""

    _check.cache_clear()


def is_proton_prefix(prefix: Path) -> bool:
    """A prefixet a Proton / umu hozta létre (a "pfx" link és a "version" fájl alapján)."""

    return (prefix / "pfx").is_symlink() and (prefix / "version").is_file()


def _version_key(path: Path) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]


def proton_dirs() -> list[Path]:
    """A telepített UMU-/GE-Proton mappák, a legfrissebb elöl."""

    found: list[Path] = []
    latest = UMU_COMPAT_DIR / "UMU-Latest"

    if (latest / "proton").is_file():
        found.append(latest)

    try:
        candidates = [
            path for path in STEAM_COMPAT_DIR.iterdir()
            if path.name.startswith(("UMU-Proton", "GE-Proton")) and (path / "proton").is_file()
        ]
    except OSError:
        candidates = []

    # Azonos verziónál a UMU-Proton előbb: a umu alapból azt használja.
    umu_first = sorted(candidates, key=lambda p: (_version_key(p), p.name.startswith("UMU")), reverse=True)
    return found + umu_first


def proton_dir(name: str | None = None) -> Path | None:
    """
    A használt Proton mappája: a megnevezett (a compatibilitytools.d alatt, vagy abszolút
    útvonal), különben a legfrissebb telepített. None, ha még nincs (a umu az első
    indításkor tölti le).
    """

    if name:
        path = Path(name).expanduser()
        path = path if path.is_absolute() else STEAM_COMPAT_DIR / path
        return path if (path / "proton").is_file() else None

    dirs = proton_dirs()
    return dirs[0] if dirs else None


def proton_bin(name: str | None = None) -> Path | None:
    """A Proton Wine-jának bin mappája (wineserver -w / -k a prefixhez illő verzióval)."""

    root = proton_dir(name)

    if root is None or not (root / "files" / "bin" / "wineserver").is_file():
        return None

    return root / "files" / "bin"


def database_path() -> Path | None:
    for root in proton_dirs():
        path = root / "protonfixes" / "umu-database.csv"

        if path.is_file():
            return path

    return None


def _normalize_title(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


@lru_cache(maxsize=4)
def _load_database(path: str, _mtime: float) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """({normalizált cím: UMU_ID}, [(indítófájl-végződés, UMU_ID)])."""

    titles: dict[str, str] = {}
    executables: list[tuple[str, str]] = []

    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            for row in csv.DictReader(handle):
                umu_id = (row.get("UMU_ID") or "").strip()

                if not umu_id:
                    continue

                title = _normalize_title(row.get("TITLE") or "")

                # A "none" (nem bolti, pl. lemezes) sor elsőbbséget kap, de minden bolté
                # ugyanarra az UMU_ID-ra mutat, így bármelyik jó.
                if title and (title not in titles or (row.get("STORE") or "") == "none"):
                    titles[title] = umu_id

                exe = (row.get("EXE_STRINGS (Optional)") or "").strip()

                if exe:
                    executables.append((exe.replace("\\", "/").lower(), umu_id))
    except OSError as error:
        logger.warning("A umu-adatbázis nem olvasható (%s): %s", path, error)

    return titles, executables


def lookup_game_id(name: str, executable_path: str | None = None) -> str:
    """
    A játék UMU_ID-je a umu-database.csv-ből: előbb az indítófájl (az adatbázis
    EXE_STRINGS oszlopa, pl. "speed2.exe"), aztán a játék neve alapján. Nincs találat
    (vagy még nincs Proton letöltve): "umu-default".
    """

    path = database_path()

    if path is None:
        return DEFAULT_GAME_ID

    try:
        titles, executables = _load_database(str(path), path.stat().st_mtime)
    except OSError:
        return DEFAULT_GAME_ID

    if executable_path:
        exe = str(executable_path).replace("\\", "/").lower()

        for ending, umu_id in executables:
            if exe == ending or exe.endswith("/" + ending):
                return umu_id

    return titles.get(_normalize_title(name), DEFAULT_GAME_ID)
