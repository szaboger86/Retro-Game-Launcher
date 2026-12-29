"""
Retro Game Launcher - DOS-os játék mappájának és indítófájljának megkeresése név alapján

A DOS-os játékok többnyire egy gyűjtőmappában vannak (pl. ~/Games/DOS/Doom/DOOM.EXE).
A játék neve alapján megkeresi a játék mappáját, a mappában pedig a valódi
indítófájlt (.exe / .com / .bat), a segédprogramokat (SETUP, INSTALL, DOS4GW ...)
kihagyva.

A névegyezés pontozása (példák a valós gyűjteményből):
  "Doom 2"          -> Doom2/DOOM2.EXE     (azonos kulcs)
  "Shadow Warrior"  -> SW/SW.EXE           (kezdőbetűk)
  "Dyna Blaster"    -> DYNA/DYNA.EXE       (a név eleje)
  "Duke Nukem 3D"   -> DUKE3D/DUKE3D.EXE   (a név betűi sorrendben)
  "Prehistorik 2"   -> Prehistorik/PRE2.EXE
"""

from __future__ import annotations

import re
from pathlib import Path

from apps.core.logger import get_logger


logger = get_logger(__name__)

DOS_EXECUTABLE_SUFFIXES = (".exe", ".com", ".bat")

# A szokásos DOS-gyűjtőmappák, ha a beállításokban még nincs megadva.
DEFAULT_DOS_DIRS = (
    Path.home() / "Games" / "DOS",
    Path.home() / "Retro-jatekok" / "DOS",
    Path.home() / "DOS",
)

# Ezek nem a játékot indítják (telepítő, beállító, DOS-extender, súgó ...).
_HELPER_STEMS = {
    "setup", "install", "instal", "installer", "config", "configur", "setsound", "setsnd",
    "sndsetup", "soundset", "sersetup", "ipxsetup", "modem", "dwango", "dos4gw", "dos32a",
    "pmodew", "cwsdpmi", "readme", "read", "help", "helpme", "manual", "commit", "setmain",
    "uninstal", "uninstall", "crack", "patch", "update", "progtalk", "uvconfig", "compfx",
    "catalog", "order", "vendor", "info", "license", "register", "loadfix", "mouse", "unpack",
    "pkunzip", "unzip", "unarj", "lha", "exe2bin", "debug",
}
_HELPER_PARTS = ("setup", "help", "edit", "install", "config", "cfg")

# Általános indító-batch nevek: ha nincs jobb, ezek jó jelöltek.
_GENERIC_START_STEMS = {"start", "game", "run", "play", "go", "jatek"}

_MAX_DEPTH = 3


def _key(text: str) -> str:
    """Összehasonlító kulcs: kisbetűs, csak betűk és számok ("Doom 2" -> "doom2")."""

    return re.sub(r"[^0-9a-z]", "", str(text).lower())


def _initials(name: str) -> str:
    """Kezdőbetűk, a számok egészben ("Prince of Persia 2" -> "pop2", "Shadow Warrior" -> "sw")."""

    words = re.findall(r"[0-9]+|[a-z]+", str(name).lower())
    return "".join(word if word.isdigit() else word[0] for word in words)


def _is_subsequence(short: str, long: str) -> bool:
    letters = iter(long)
    return all(char in letters for char in short)


_ROMAN_NUMERALS = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6"}
_ARTICLES = ("the", "a", "az", "an")


def _name_variants(name: str) -> list[str]:
    """A név változatai: római szám arabbal ("Doom II" -> "Doom 2"), névelő nélkül."""

    words = str(name).split()
    numbered = [_ROMAN_NUMERALS.get(word.lower(), word) if index else word for index, word in enumerate(words)]
    variants = [str(name), " ".join(numbered)]

    for current in list(variants):
        parts = current.split()

        if len(parts) > 1 and parts[0].lower() in _ARTICLES:
            variants.append(" ".join(parts[1:]))

    return list(dict.fromkeys(variants))


def name_match_score(candidate: str, name: str) -> int:
    """Mennyire illik egy mappa- vagy fájlnév a játék nevéhez (0: egyáltalán nem)."""

    return max(_variant_score(candidate, variant) for variant in _name_variants(name))


def _variant_score(candidate: str, name: str) -> int:
    key = _key(candidate)
    name_key = _key(name)

    if not key or not name_key:
        return 0

    if key == name_key:
        score = 100
    elif len(key) >= 2 and key == _initials(name):
        score = 80
    elif len(key) >= 2 and name_key.startswith(key):
        score = 60
    elif len(name_key) >= 3 and key.startswith(name_key):
        score = 55
    elif len(key) >= 2 and key[0] == name_key[0] and _is_subsequence(key, name_key):
        score = 40
    else:
        return 0

    # A számok (folytatások) egyezzenek: "Doom 2" ne a Doom mappát kapja.
    key_digits = "".join(re.findall(r"[0-9]+", key))
    name_digits = "".join(re.findall(r"[0-9]+", name_key))

    if score < 100:
        if key_digits and key_digits == name_digits:
            score += 15
        elif name_digits and key_digits:
            score -= 40
        elif name_digits:
            score -= 10
        elif key_digits and key_digits != "1":
            # Az első rész gyakran "1"-es sorszámot kap (terep1 = "Terep").
            score -= 20

    return max(score, 0)


def _is_helper(stem: str) -> bool:
    stem = stem.lower()

    if stem in _HELPER_STEMS:
        return True

    return any(part in stem for part in _HELPER_PARTS)


def _iter_executables(folder: Path):
    """A mappa DOS-os indítófájljai, legfeljebb _MAX_DEPTH mélységig; (fájl, mélység)."""

    pending = [(folder, 0)]

    while pending:
        current, depth = pending.pop()

        try:
            entries = list(current.iterdir())
        except OSError:
            continue

        for entry in entries:
            try:
                if entry.is_dir():
                    if depth + 1 < _MAX_DEPTH:
                        pending.append((entry, depth + 1))
                elif entry.is_file() and entry.suffix.lower() in DOS_EXECUTABLE_SUFFIXES:
                    yield entry, depth
            except OSError:
                continue


def find_dos_executable(folder: str | Path, game_name: str = "") -> Path | None:
    """
    A játék mappájában a legvalószínűbb indítófájl, vagy None, ha nincs DOS-os program.

    A fájl neve a játék nevéhez és a mappa nevéhez is hasonlíthat (DUKE3D mappa ->
    DUKE3D.EXE). Ha semmi sem illik, a legfelső szinten lévő legnagyobb program nyer
    (többnyire az a játék, a segédprogramok kicsik).
    """

    folder = Path(folder)

    if not folder.is_dir():
        return None

    best: tuple | None = None
    best_path: Path | None = None

    for path, depth in _iter_executables(folder):
        stem = path.stem
        suffix = path.suffix.lower()

        score = max(name_match_score(stem, game_name), name_match_score(stem, folder.name))

        if _is_helper(stem):
            score -= 200

        if suffix == ".bat":
            score += 10 if stem.lower() in _GENERIC_START_STEMS else -5

        score -= depth * 5

        try:
            size = path.stat().st_size if suffix != ".bat" else 0
        except OSError:
            size = 0

        rank = (score, size, -len(str(path)))

        if best is None or rank > best:
            best, best_path = rank, path

    return best_path


def dos_game_dirs(extra: str | Path | None = None) -> list[Path]:
    """A létező DOS-gyűjtőmappák (a beállításokban megadott elöl)."""

    dirs: list[Path] = []

    for candidate in ([Path(extra)] if extra else []) + list(DEFAULT_DOS_DIRS):
        if candidate.is_dir() and candidate not in dirs:
            dirs.append(candidate)

    return dirs


def find_dos_game_folder(game_name: str, roots: list[Path]) -> Path | None:
    """A gyűjtőmappák alatt a játék nevéhez legjobban illő mappa, vagy None."""

    best_score = 0
    best_path: Path | None = None

    for root in roots:
        try:
            folders = [path for path in root.iterdir() if path.is_dir()]
        except OSError:
            continue

        for folder in folders:
            score = name_match_score(folder.name, game_name)

            if score > best_score:
                best_score, best_path = score, folder

    # A gyenge (csak betűsorrend szerinti, számeltéréses) egyezés inkább ne töltsön ki semmit.
    return best_path if best_score >= 40 else None


def find_dos_game(game_name: str, extra_dir: str | Path | None = None) -> tuple[Path, Path] | None:
    """A név alapján a játék mappája és indítófájlja, vagy None."""

    folder = find_dos_game_folder(game_name, dos_game_dirs(extra_dir))

    if folder is None:
        return None

    executable = find_dos_executable(folder, game_name)

    if executable is None:
        return None

    logger.info("DOS-os játék megtalálva név alapján (%s): %s", game_name, executable)
    return folder, executable


def display_name_from_folder(folder_name: str) -> str:
    """
    Játéknév a mappa nevéből, a felvételkor szerkeszthető kiindulásként:
    "lionking" -> "Lionking", "gta" -> "GTA", "Prince2" -> "Prince 2", "DUKE3D" marad.
    """

    name = re.sub(r"[_.]+", " ", str(folder_name)).strip()

    if name.islower():
        # A rövid nevek többnyire rövidítések ("gta" -> "GTA").
        name = name.upper() if len(name) <= 3 else name[:1].upper() + name[1:]

    # Szóköz a betűk és a záró sorszám közé ("Doom2" -> "Doom 2"), a csupa nagybetűs
    # rövidítéseket (DUKE3D, F22) nem bontja.
    if not name.isupper():
        name = re.sub(r"(?<=[a-z])(?=[0-9]+$)", " ", name)

    return name or str(folder_name)


def scan_dos_collection(root: str | Path) -> list[tuple[Path, Path | None]]:
    """
    A gyűjtőmappa minden almappája egy játék: (mappa, indítófájl vagy None) párok,
    a mappák neve szerint ABC-sorrendben. A gyűjtőmappa saját fájljai nem számítanak.
    """

    root = Path(root)

    try:
        folders = sorted((path for path in root.iterdir() if path.is_dir()), key=lambda path: path.name.casefold())
    except OSError as error:
        logger.warning("A DOS-gyűjtőmappa nem olvasható (%s): %s", root, error)
        return []

    return [
        (folder, find_dos_executable(folder, display_name_from_folder(folder.name)))
        for folder in folders
        if not folder.name.startswith(".")
    ]
