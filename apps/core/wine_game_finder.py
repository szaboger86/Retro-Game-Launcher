"""
Retro Game Launcher - a telepített Windows-os játék .exe fájljának megkeresése

Ha a felhasználó telepítőt tallózott be, a telepítés után nem a telepítő,
hanem a valódi játék .exe-je kell a játéklistába. Ez a modul megkeresi a
jelölteket a játék Wine-prefixében. Nincs benne UI, ezért a varázsló és a
Tulajdonságok ablak is használhatja.

Keresési sorrend:
  1. A prefixen belüli .lnk parancsikonok (Start menü, Asztal) kiolvasása.
  2. Tartalék: a telepítés előtti és utáni .exe fájllista különbsége,
     feketelistával szűrve.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from apps.core.logger import get_logger


logger = get_logger(__name__)


@dataclass(frozen=True)
class GameCandidate:
    path: Path
    name: str
    source: str  # "lnk" vagy "diff"


# Ezek a fájlnevek biztosan nem játékindítók (parancsikonból és különbségből is kiszűrjük).
_ALWAYS_BLACKLIST = re.compile(
    r"(unins|uninst|unwise|unvise|remove|eltavolit|vcredist|vc_redist|"
    r"dxsetup|dxwebsetup|directx|dotnet|ndp\d|oalinst|redist|crashreport|"
    r"crashhandler|updater|iexplore|wineboot|winecfg|notepad|wordpad)",
    re.IGNORECASE,
)

# Csak a fájllista-különbségnél szűrjük, mert a parancsikonoknál a beállítóprogram
# (pl. "Configure") jogos jelölt, amit a felhasználó dönthet el.
_DIFF_ONLY_BLACKLIST = re.compile(
    r"(setup|install|telep|config|settings|readme|launcher_update|patch)",
    re.IGNORECASE,
)

# Wine saját, a prefix létrehozásakor keletkező mappái - ezek sosem a játék.
_IGNORED_DIRS = (
    "windows",
    "program files/internet explorer",
    "program files (x86)/internet explorer",
    "program files/windows media player",
    "program files (x86)/windows media player",
    "program files/windows nt",
    "program files (x86)/windows nt",
    "program files/common files",
    "program files (x86)/common files",
    "program files/wine",
    "program files (x86)/wine",
    "users",
    "programdata",
)


def drive_c(prefix: Path) -> Path:
    return Path(prefix) / "drive_c"


def _is_ignored_dir(prefix: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(drive_c(prefix)).as_posix().lower()
    except ValueError:
        return False

    return any(
        relative == ignored or relative.startswith(ignored + "/")
        for ignored in _IGNORED_DIRS
    )


def _resolve_case_insensitive(base: Path, parts: list[str]) -> Path | None:
    current = base

    for part in parts:
        if not part:
            continue

        candidate = current / part

        if candidate.exists():
            current = candidate
            continue

        try:
            match = next(
                child for child in current.iterdir()
                if child.name.lower() == part.lower()
            )
        except (StopIteration, OSError):
            return None

        current = match

    return current


def wine_path_to_unix(prefix: Path, windows_path: str) -> Path | None:
    """
    Windows-os útvonalat (pl. C:\\Program Files\\Game\\game.exe) alakít a
    prefixen belüli valódi Linuxos útvonallá. Ha a fájl nem létezik, None.
    """

    cleaned = windows_path.replace("\x00", "").strip()

    match = re.match(r"^([A-Za-z]):[\\/]*(.*)$", cleaned)

    if not match:
        return None

    letter, rest = match.group(1).lower(), match.group(2)
    parts = [part for part in re.split(r"[\\/]+", rest) if part]

    if letter == "c":
        base = drive_c(prefix)
    else:
        base = Path(prefix) / "dosdevices" / f"{letter}:"

    resolved = _resolve_case_insensitive(base, parts)

    if resolved is None or not resolved.is_file():
        return None

    return resolved


def _lnk_target(lnk_file: Path) -> str:
    """
    Visszaadja a .lnk cél Windows-os útvonalát (üres szöveg, ha nem sikerült).

    A Wine által generált .lnk-ben a pylnk3 `path` tulajdonsága csak a
    meghajtót adja ("C:"), a teljes útvonal a LinkInfo-ban van.
    """

    import pylnk3

    lnk = pylnk3.parse(str(lnk_file))

    link_info = getattr(lnk, "_link_info", None)
    base = getattr(link_info, "local_base_path", None) if link_info else None

    if base:
        suffix = getattr(link_info, "common_path_suffix", None) or ""
        return str(base) + str(suffix)

    return str(getattr(lnk, "path", "") or "")


def _shortcut_dirs(prefix: Path) -> list[Path]:
    root = drive_c(prefix)
    dirs = [
        root / "ProgramData" / "Microsoft" / "Windows" / "Start Menu",
        root / "users" / "Public" / "Desktop",
    ]

    users = root / "users"

    if users.is_dir():
        for user_dir in users.iterdir():
            if user_dir.is_symlink() or not user_dir.is_dir():
                continue

            dirs.extend([
                user_dir / "Desktop",
                user_dir / "Start Menu",
                user_dir / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu",
            ])

    return dirs


def _iter_lnk_files(prefix: Path):
    seen: set[Path] = set()

    for directory in _shortcut_dirs(prefix):
        # A prefix Desktop mappája gyakran a valódi asztalra mutató symlink,
        # azt nem szabad követni.
        if directory.is_symlink() or not directory.is_dir():
            continue

        for current, subdirs, files in os.walk(directory, followlinks=False):
            subdirs[:] = [
                d for d in subdirs if not (Path(current) / d).is_symlink()
            ]

            for filename in files:
                if filename.lower().endswith(".lnk"):
                    lnk_file = Path(current) / filename

                    if lnk_file not in seen and not lnk_file.is_symlink():
                        seen.add(lnk_file)
                        yield lnk_file


def candidates_from_shortcuts(prefix: Path) -> list[GameCandidate]:
    try:
        import pylnk3  # noqa: F401
    except ImportError:
        logger.warning("A pylnk3 nincs telepítve, a parancsikonok nem olvashatók.")
        return []

    results: dict[Path, GameCandidate] = {}

    for lnk_file in _iter_lnk_files(Path(prefix)):
        try:
            target = _lnk_target(lnk_file)
        except Exception as error:  # sérült vagy szokatlan .lnk
            logger.debug("A parancsikon nem olvasható (%s): %s", lnk_file, error)
            continue

        exe_path = wine_path_to_unix(Path(prefix), target)

        if exe_path is None or exe_path.suffix.lower() != ".exe":
            continue

        if _ALWAYS_BLACKLIST.search(exe_path.name) or _ALWAYS_BLACKLIST.search(lnk_file.stem):
            continue

        if _is_ignored_dir(Path(prefix), exe_path):
            continue

        results.setdefault(
            exe_path,
            GameCandidate(path=exe_path, name=lnk_file.stem, source="lnk"),
        )

    return list(results.values())


def snapshot_exe_files(prefix: Path) -> set[Path]:
    """A prefix összes .exe fájlja (a telepítés előtt és után is meg kell hívni)."""

    found: set[Path] = set()
    root = drive_c(prefix)

    if not root.is_dir():
        return found

    for current, subdirs, files in os.walk(root, followlinks=False):
        subdirs[:] = [d for d in subdirs if not (Path(current) / d).is_symlink()]

        for filename in files:
            if filename.lower().endswith(".exe"):
                found.add(Path(current) / filename)

    return found


def candidates_from_diff(
    prefix: Path,
    files_before: set[Path],
    installer_path: str | Path | None = None,
) -> list[GameCandidate]:
    installer = Path(installer_path).resolve() if installer_path else None
    results = []

    for exe_path in sorted(snapshot_exe_files(prefix) - files_before):
        if installer is not None and exe_path.resolve() == installer:
            continue

        if _is_ignored_dir(Path(prefix), exe_path):
            continue

        if _ALWAYS_BLACKLIST.search(exe_path.name) or _DIFF_ONLY_BLACKLIST.search(exe_path.name):
            continue

        results.append(GameCandidate(path=exe_path, name=exe_path.stem, source="diff"))

    return results


def find_game_candidates(
    prefix: Path,
    files_before: set[Path] | None = None,
    installer_path: str | Path | None = None,
) -> list[GameCandidate]:
    """
    Megkeresi a telepített játék lehetséges indítófájljait.

    Először a parancsikonokból dolgozik; ha azok nem adnak eredményt és van
    "előtte" fájllista, akkor a fájllista-különbséget használja.
    """

    candidates = candidates_from_shortcuts(prefix)

    if candidates:
        return candidates

    if files_before is not None:
        return candidates_from_diff(prefix, files_before, installer_path)

    return []
