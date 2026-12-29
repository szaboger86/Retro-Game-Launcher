"""
Retro Game Launcher - játékmentések és játékbeállítások biztonsági mentése / betöltése

Két fajtát kezelünk:
  saves   a játékmentések (pl. Crysis: Documents/My Games/Crysis/SaveGames)
  config  a játék beállításai (pl. Crysis: game.cfg és a Profiles mappa)

A helyek forrása:
  1. a játék bejegyzésének "save_locations" kulcsa ({"saves": [...], "config": [...]}),
     ha a felhasználó kézzel megadta;
  2. különben a Wine-profil "saves" kulcsa (apps/core/wine_profiles.py).

Az útvonalak jelölése a keep_paths-é (apps/core/game_files.py): Wine-os játéknál a
prefix felhasználói mappájához viszonyítva (Documents/...), "C:/" előtaggal a drive_c-hez;
"/" vagy "~" kezdetű útvonal abszolút. Nem Wine-os játéknál a relatív útvonal a játék
(indítófájl) mappájához viszonyít.

Biztonsági mentés szerkezete (a választott mappán belül):
  <cél>/<játék slug>/<ÉÉÉÉ-HH-NN_óó-pp-mm>/
      backup.json          leíró: játék, időpont, a tételek eredeti helye
      saves/<név>          a mentések (mappa vagy fájl)
      config/<név>         a beállítások

Betöltéskor a cél helyen lévő meglévő fájlok nem vesznek el: ugyanilyen szerkezetű
"félretett" mentésbe kerülnek az adatmappa felretett-mentesek/ könyvtárába, ahonnan
ugyanígy visszatölthetők.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from apps.core.game_files import DRIVE_PREFIX, _normalize, _user_dir
from apps.core.game_store import APP_DATA_DIR
from apps.core.logger import get_logger
from apps.core.wine_profiles import save_locations_for_profile
from apps.core.wine_settings import game_slug, wine_prefix_path


logger = get_logger(__name__)

KINDS = ("saves", "config")
KIND_LABELS = {"saves": "mentések", "config": "beállítások"}

MANIFEST_NAME = "backup.json"
MANIFEST_APP = "retro-game-launcher"

# Betöltés előtt ide kerülnek a cél helyen talált (felülírandó) fájlok.
ASIDE_DIR = APP_DATA_DIR / "felretett-mentesek"

GAME_KEY = "save_locations"


class SaveError(Exception):
    """A mentés / betöltés nem hajtható végre (érthető üzenettel)."""


# --- helyek ------------------------------------------------------------------


def _is_wine(game: dict) -> bool:
    return str(game.get("type", "")).lower() == "wine"


def profile_location_specs(game: dict) -> dict[str, list[str]]:
    """A játék Wine-profiljában ismert helyek (kézi megadás nélkül ezek érvényesek)."""

    profile = (game.get("wine_settings") or {}).get("profile") if _is_wine(game) else None
    return save_locations_for_profile(profile)


def location_specs(game: dict) -> dict[str, list[str]]:
    """A játék mentés- és beállításhelyei (jelölés szerint, még nem feloldva)."""

    specs = profile_location_specs(game)
    own = game.get(GAME_KEY)

    if isinstance(own, dict):
        for kind in KINDS:
            if kind in own:
                specs[kind] = [str(path) for path in own.get(kind) or [] if str(path).strip()]

    return specs


def has_known_locations(game: dict) -> bool:
    return any(location_specs(game).values())


def _game_folder(game: dict) -> Path | None:
    executable = str(game.get("executable_path", "") or "").strip()

    if not executable:
        return None

    path = Path(executable).expanduser()
    return path if path.is_dir() else path.parent


def resolve(game: dict, spec: str) -> Path | None:
    """Egy hely tényleges útvonala (akkor is, ha még nem létezik)."""

    text = str(spec).strip()

    if not text:
        return None

    if text.startswith(("/", "~")):
        return Path(text).expanduser()

    if not _is_wine(game):
        folder = _game_folder(game)
        return folder / text if folder is not None else None

    normalized = _normalize(text)

    if ".." in Path(normalized).parts:
        return None

    prefix = wine_prefix_path(game)

    if normalized.upper().startswith(DRIVE_PREFIX):
        return prefix / "drive_c" / normalized[len(DRIVE_PREFIX):]

    user_dir = _user_dir(prefix) or prefix / "drive_c" / "users" / getpass.getuser()
    return user_dir / normalized


def locations(game: dict) -> dict[str, list[Path]]:
    """{fajta: [feloldott útvonalak]}; a fel nem oldható helyek kimaradnak."""

    result: dict[str, list[Path]] = {}

    for kind, specs in location_specs(game).items():
        paths = (resolve(game, spec) for spec in specs)
        result[kind] = [path for path in paths if path is not None]

    return result


def size_of(paths: list[Path]) -> tuple[int, int]:
    """(bájt, fájlok száma) a megadott fájlokra / mappákra."""

    total = 0
    count = 0

    for path in paths:
        if path.is_file():
            files = [path]
        elif path.is_dir():
            files = (
                Path(root) / name
                for root, _dirs, names in os.walk(path)
                for name in names
            )
        else:
            continue

        for file in files:
            try:
                total += file.stat().st_size
                count += 1
            except OSError:
                pass

    return total, count


# --- biztonsági mentés -------------------------------------------------------


@dataclass
class BackupInfo:
    folder: Path
    game: str
    created: str
    kinds: list[str] = field(default_factory=list)
    aside: bool = False

    def label(self) -> str:
        kinds = " és ".join(KIND_LABELS[kind] for kind in self.kinds) or "üres"
        text = f"{self.created}  ({kinds})"
        return f"{text} – félretett" if self.aside else text


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def _new_folder(root: Path) -> Path:
    base = root / _timestamp()
    folder = base
    number = 2

    while folder.exists():
        folder = base.with_name(f"{base.name}-{number}")
        number += 1

    folder.mkdir(parents=True)
    return folder


def _item_names(paths: list[Path]) -> list[str]:
    """Egyedi, egyszerű nevek a tételeknek (a hely utolsó tagja)."""

    names: list[str] = []

    for index, path in enumerate(paths):
        name = path.name or f"tetel-{index}"

        if name in names:
            name = f"{index}-{name}"

        names.append(name)

    return names


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)

    if source.is_dir():
        shutil.copytree(source, target)
    else:
        shutil.copy2(source, target)


def _write_manifest(folder: Path, game: dict, items: dict) -> None:
    manifest = {
        "app": MANIFEST_APP,
        "game": game.get("name", ""),
        "slug": game_slug(game),
        "created": datetime.now().isoformat(timespec="seconds"),
        "items": items,
    }
    (folder / MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _copy_locations(game: dict, kinds: list[str], folder: Path) -> dict:
    """A játék helyeiről a mentésbe másol; a manifest tételeit adja vissza."""

    specs = location_specs(game)
    items: dict[str, list[dict]] = {}

    for kind in kinds:
        pairs = [(spec, resolve(game, spec)) for spec in specs.get(kind, [])]
        pairs = [(spec, path) for spec, path in pairs if path is not None and path.exists()]

        for (spec, path), name in zip(pairs, _item_names([path for _, path in pairs])):
            target = folder / kind / name

            _copy(path, target)

            items.setdefault(kind, []).append(
                {"spec": spec, "name": name, "is_dir": target.is_dir()}
            )

    return items


def create_backup(game: dict, target_root: Path, kinds: list[str]) -> Path:
    """
    A kiválasztott fajták (mentések / beállítások) másolata a célmappába, időbélyeges
    almappába. Visszaadja a létrehozott mappát.
    """

    kinds = [kind for kind in KINDS if kind in kinds]
    existing = [path for kind in kinds for path in locations(game).get(kind, []) if path.exists()]

    if not existing:
        raise SaveError("A kiválasztott helyeken nincs menthető fájl.")

    target_root = Path(target_root).expanduser()

    if not target_root.is_dir():
        raise SaveError(f"A célmappa nem létezik:\n{target_root}")

    folder = _new_folder(target_root / game_slug(game))

    try:
        items = _copy_locations(game, kinds, folder)
        _write_manifest(folder, game, items)
    except OSError:
        shutil.rmtree(folder, ignore_errors=True)
        raise

    logger.info("Biztonsági mentés kész: %s (%s)", folder, ", ".join(kinds))
    return folder


def read_backup(folder: Path) -> BackupInfo | None:
    try:
        data = json.loads((Path(folder) / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict) or data.get("app") != MANIFEST_APP:
        return None

    created = str(data.get("created", "")).replace("T", " ")
    kinds = [kind for kind in KINDS if (data.get("items") or {}).get(kind)]
    aside = Path(folder).resolve().is_relative_to(ASIDE_DIR.resolve())

    return BackupInfo(Path(folder), str(data.get("game", "")), created, kinds, aside)


def list_backups(game: dict, root: Path) -> list[BackupInfo]:
    """A <root>/<slug> alatti mentések, a legújabb elöl."""

    base = Path(root).expanduser() / game_slug(game)

    try:
        folders = [path for path in base.iterdir() if path.is_dir()]
    except OSError:
        return []

    backups = [info for info in map(read_backup, folders) if info is not None]
    return sorted(backups, key=lambda info: info.folder.name, reverse=True)


# --- betöltés ----------------------------------------------------------------


@dataclass
class RestoreItem:
    kind: str
    spec: str
    source: Path  # a mentésben
    target: Path  # a játék helyén


@dataclass
class RestorePlan:
    """Mi hova kerül a mentésből, és mely tételeknek nincs megfelelő helye."""

    items: list[RestoreItem] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def existing(self) -> list[RestoreItem]:
        return [item for item in self.items if item.target.exists() or item.target.is_symlink()]


def plan_restore(game: dict, folder: Path, kinds: list[str]) -> RestorePlan:
    """
    A mentés tételeit a játék jelenlegi helyeihez rendeli: először a hely jelölése,
    utána a név (a hely utolsó tagja) szerint.
    """

    try:
        data = json.loads((Path(folder) / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SaveError(f"A mentés leírója nem olvasható:\n{error}") from error

    specs = location_specs(game)
    plan = RestorePlan()

    for kind in KINDS:
        if kind not in kinds:
            continue

        current = [(spec, resolve(game, spec)) for spec in specs.get(kind, [])]
        current = [(spec, path) for spec, path in current if path is not None]

        for entry in (data.get("items") or {}).get(kind) or []:
            name = str(entry.get("name", ""))

            if not name or "/" in name or "\\" in name or name in (".", ".."):
                continue

            source = Path(folder) / kind / name
            match = next((pair for pair in current if pair[0] == entry.get("spec")), None)
            match = match or next((pair for pair in current if pair[1].name == name), None)

            if not source.exists() or match is None:
                plan.skipped.append(name)
            else:
                plan.items.append(RestoreItem(kind, match[0], source, match[1]))

    return plan


def restore_backup(game: dict, folder: Path, kinds: list[str]) -> tuple[int, Path | None, list[str]]:
    """
    Visszamásolja a mentést a játék helyeire. A cél helyen lévő fájlokat előbb
    félreteszi (ASIDE_DIR alá, betölthető mentésként).
    Visszaadja: (visszamásolt tételek, félretett mentés mappája vagy None, kihagyott tételek).
    """

    plan = plan_restore(game, folder, kinds)

    if not plan.items:
        raise SaveError("A mentésben nincs a játék jelenlegi helyeihez illő tétel.")

    aside = None
    existing = plan.existing()

    if existing:
        aside = _new_folder(ASIDE_DIR / game_slug(game))
        items: dict[str, list[dict]] = {}

        for item, name in zip(existing, _item_names([item.target for item in existing])):
            target = aside / item.kind / name
            target.parent.mkdir(parents=True, exist_ok=True)
            is_dir = item.target.is_dir()
            shutil.move(str(item.target), str(target))
            items.setdefault(item.kind, []).append(
                {"spec": item.spec, "name": name, "is_dir": is_dir}
            )

        _write_manifest(aside, game, items)
        logger.info("A meglévő fájlok félretéve: %s", aside)

    for item in plan.items:
        _copy(item.source, item.target)

    logger.info("Mentés betöltve: %s -> %d tétel", folder, len(plan.items))
    return len(plan.items), aside, plan.skipped
