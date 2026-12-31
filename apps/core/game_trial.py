"""
Retro Game Launcher - ismeretlen játék kipróbálása

A kipróbált játék még nem része a gyűjteménynek: a data mappa trials.json fájljában
él, ugyanolyan szerkezetű bejegyzésként, mint a games.json játékai (plusz egy
"trial" kulcs), így a telepítés és az indítás a meglévő kódot használja.

A Wine-prefix rögtön a végleges helyén (a játék neve szerint) jön létre, mert egy
kész prefix átmozgatása elrontaná a benne tárolt útvonalakat. Ezért a tesztnek
nem lehet olyan neve, aminek a prefixe már foglalt.

Nincs benne UI (a felület: apps/ui/trial_dialog.py).
"""

from __future__ import annotations

import copy
import json
import re
import struct
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from apps.core import iso_mount
from apps.core.game_store import APP_DATA_DIR, load_games
from apps.core.logger import get_logger
from apps.core.wine_profiles import (
    DEFAULT_PROFILE_ID,
    settings_for_profile,
    suggest_profile,
)
from apps.core.wine_settings import WINE_RUNNERS_DIR, game_slug, wine_prefix_path

logger = get_logger(__name__)

TRIALS_FILE = APP_DATA_DIR / "trials.json"
TRIAL_KEY = "trial"

# A telepítőre utaló fájlnevek (egyetlen .exe forrásnál).
_INSTALLER_NAME = re.compile(r"(setup|install|telep)", re.IGNORECASE)

# Próbák: (azonosító, felirat, magyarázat).
WINDOWS_VERSIONS = [
    ("win10", "Windows 10"),
    ("win7", "Windows 7"),
    ("winxp", "Windows XP"),
    ("win98", "Windows 98"),
    ("win95", "Windows 95"),
]

COMPONENTS = [
    (
        "d3dx9",
        "DirectX 9.0c (d3dx9 könyvtárak)",
        "Ha a játék DirectX 9.0c-t kér, vagy hiányzó d3dx9_*.dll miatt nem indul.",
    ),
    ("dxvk", "DXVK (DirectX → Vulkan)", "Lassú vagy hibás 3D-s kép újabb videokártyán."),
    ("vcrun6", "Visual C++ 6 futtatókörnyezet", "Régi játékoknál hiányzó MFC42 / MSVC*.dll."),
    ("directplay", "DirectPlay", "Régi játékok, amik induláskor DirectPlay-t kérnek."),
]


# --- A forrás vizsgálata -----------------------------------------------------


@dataclass
class Inspection:
    source: Path
    kind: str  # "iso", "folder" vagy "exe"
    name: str = ""
    label: str = ""
    installer: str = ""  # a lemez / mappa gyökeréhez viszonyítva
    bits: int | None = None
    dos: bool = False
    protection: str = ""
    warnings: list[str] = field(default_factory=list)


def volume_label(iso: Path) -> str:
    """Az ISO 9660 kötetcímke közvetlenül a lemezképből (felcsatolás nélkül)."""

    try:
        with Path(iso).open("rb") as handle:
            handle.seek(0x8000)
            header = handle.read(72)
    except OSError:
        return ""

    if header[1:6] != b"CD001":
        return ""

    return header[40:72].decode("ascii", errors="replace").strip()


def executable_kind(path: Path) -> tuple[int | None, bool]:
    """(bitszám, DOS-os-e) a .exe fejléce alapján; (None, False), ha nem állapítható meg."""

    try:
        with Path(path).open("rb") as handle:
            head = handle.read(64)

            if len(head) < 64 or head[:2] != b"MZ":
                return None, False

            handle.seek(struct.unpack_from("<I", head, 0x3C)[0])
            pe = handle.read(6)
    except (OSError, ValueError):
        return None, False

    if pe[:4] != b"PE\x00\x00":
        # Sima MZ: DOS-os program (vagy 16 bites windowsos).
        return None, True

    machine = struct.unpack_from("<H", pe, 4)[0]
    return {0x14C: 32, 0x8664: 64}.get(machine), False


def protection_hint(root: Path) -> str:
    """A lemez gyökerének fájljai alapján gyanús lemezvédelem neve, vagy üres."""

    try:
        names = {child.name.lower() for child in Path(root).iterdir()}
    except OSError:
        return ""

    if {"00000001.tmp", "secdrv.sys"} & names or "clcd32.dll" in names:
        return "SafeDisc"

    if {"cms16.dll", "cms_95.dll", "cms_nt.dll", "cms32_95.dll", "cms32_nt.dll"} & names:
        return "SecuROM"

    return ""


def clean_name(text: str) -> str:
    return re.sub(r"[_\.\s]+", " ", text).strip()


def _inspect_tree(result: Inspection, root: Path) -> None:
    installer = iso_mount.find_installer(root)

    if installer is not None:
        result.installer = installer.relative_to(root).as_posix()
        result.bits, result.dos = executable_kind(installer)

    result.protection = protection_hint(root)


def inspect(source: str | Path) -> Inspection:
    """Megvizsgálja az ISO-t / mappát / .exe-t. ISO-nál felcsatolja, majd leválasztja."""

    source = Path(source)

    if source.is_dir():
        result = Inspection(source, "folder", name=clean_name(source.name))
        _inspect_tree(result, source)
    elif source.suffix.lower() in (".iso", ".img"):
        result = Inspection(source, "iso", name=clean_name(source.stem), label=volume_label(source))
        mount_point = iso_mount.mount_point_for("trial-inspect")

        try:
            root = iso_mount.mount_iso(source, mount_point)

            try:
                _inspect_tree(result, root)
            finally:
                iso_mount.unmount_iso(mount_point)
        except (iso_mount.IsoMountError, OSError) as error:
            logger.warning("A lemezkép vizsgálata nem sikerült: %s", error)
            result.warnings.append(f"A lemezképet nem sikerült felcsatolni: {error}")
    else:
        result = Inspection(source, "exe", name=clean_name(source.stem))
        result.bits, result.dos = executable_kind(source)

        if _INSTALLER_NAME.search(source.name):
            result.installer = source.name

    if result.dos:
        result.warnings.append(
            "Ez DOS-os (vagy 16 bites) programnak látszik; lehet, hogy DOSBox kell hozzá."
        )

    if result.protection:
        result.warnings.append(
            f"A lemezen {result.protection} lemezvédelem nyomai vannak; ez Wine alatt "
            "gyakran nem működik."
        )

    return result


# --- Tesztbejegyzés ----------------------------------------------------------


def available_runners() -> list[str]:
    """A ~/Games/runners alatti Wine-ok neve."""

    try:
        return sorted(
            child.name for child in WINE_RUNNERS_DIR.iterdir()
            if (child / "bin" / "wine").is_file() or (child / "files" / "bin" / "wine").is_file()
        )
    except OSError:
        return []


def new_trial(name: str, arch: str = "") -> dict:
    """Új tesztbejegyzés; ha a név egy ismert profilra illik, annak a beállításaival."""

    settings = settings_for_profile(suggest_profile(name))

    if arch:
        settings["arch"] = arch

    return {
        "name": name.strip(),
        "type": "wine",
        "executable_path": "",
        "wine_settings": settings,
        TRIAL_KEY: {
            "created": datetime.now().isoformat(timespec="seconds"),
            "attempts": [],
            "applied": None,
        },
    }


def name_conflict(name: str) -> str:
    """Miért nem lehet ezzel a névvel tesztet indítani (üres: szabad)."""

    if not name.strip():
        return "Adj nevet a játéknak."

    slug = game_slug({"name": name})

    if any(game_slug(game) == slug for game in [*load_games(), *load_trials()]):
        return "Ilyen nevű játék vagy teszt már van."

    if wine_prefix_path({"name": name}).exists():
        return "Ehhez a névhez már tartozik Wine-prefix (Beállítások > Wine)."

    return ""


def is_in_collection(trial: dict) -> bool:
    """Igaz, ha a gyűjtemény egyik játéka ugyanazt a prefixet használja."""

    return any(wine_prefix_path(game) == wine_prefix_path(trial) for game in load_games())


def applied_state(trial: dict) -> dict:
    """A prefixbe beírandó beállítások; ha változik, újra alkalmazni kell őket."""

    settings = trial.get("wine_settings") or {}

    return {
        "windows_version": settings.get("windows_version"),
        "winetricks": list(settings.get("winetricks") or []),
        "wine_runner": settings.get("wine_runner") or "",
    }


def describe_settings(trial: dict) -> str:
    """Egy próbálkozás beállításai egy sorban."""

    settings = trial.get("wine_settings") or {}
    versions = dict(WINDOWS_VERSIONS)
    parts = [versions.get(settings.get("windows_version"), str(settings.get("windows_version")))]
    parts.append("teljes képernyő" if settings.get("fullscreen") else "virtuális asztal")
    parts.extend(settings.get("winetricks") or [])

    if settings.get("wine_runner"):
        parts.append(Path(str(settings["wine_runner"])).name)

    return ", ".join(parts)


def add_attempt(trial: dict, worked: bool) -> None:
    trial[TRIAL_KEY]["attempts"].append({
        "date": datetime.now().isoformat(timespec="seconds"),
        "settings": describe_settings(trial),
        "worked": worked,
    })


def as_game(trial: dict) -> dict:
    """A gyűjteménybe kerülő bejegyzés: a teszt adatai nélkül."""

    game = copy.deepcopy(trial)
    game.pop(TRIAL_KEY, None)

    if game.get("wine_settings", {}).get("profile") is None:
        game["wine_settings"]["profile"] = DEFAULT_PROFILE_ID

    return game


# --- Tárolás ----------------------------------------------------------------


def load_trials() -> list[dict]:
    try:
        data = json.loads(TRIALS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, json.JSONDecodeError) as error:
        logger.warning("A tesztlista nem olvasható (%s): %s", TRIALS_FILE, error)
        return []

    if not isinstance(data, list):
        return []

    return [item for item in data if isinstance(item, dict) and TRIAL_KEY in item]


def _save(trials: list[dict]) -> None:
    TRIALS_FILE.parent.mkdir(parents=True, exist_ok=True)
    TRIALS_FILE.write_text(json.dumps(trials, ensure_ascii=False, indent=4), encoding="utf-8")


def save_trial(trial: dict) -> None:
    trials = load_trials()

    for index, existing in enumerate(trials):
        if game_slug(existing) == game_slug(trial):
            trials[index] = trial
            break
    else:
        trials.append(trial)

    _save(trials)


def remove_trial(trial: dict) -> None:
    _save([item for item in load_trials() if game_slug(item) != game_slug(trial)])
